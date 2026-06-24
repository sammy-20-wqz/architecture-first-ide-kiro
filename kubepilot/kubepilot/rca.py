"""Root-cause analysis: turn a detected incident into a concrete remediation Plan.

Offline (default): match the incident ``reason`` to a skill and resolve the
skill's templated commands against the concrete incident. Zero dependencies, no
network, fully deterministic — ideal for ``--sim`` demos and air-gapped clusters.

Online (optional): if a control-plane API URL is configured, ask it for an
LLM-authored RCA (OpenAI GPT) and fall back to the skill on any failure.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from .models import Incident, Plan
from .skills import Skill, SkillRegistry

_MEM_RE = re.compile(r"(\d+)\s*(Mi|Gi|M|G)?", re.IGNORECASE)


def _current_mem_limit(inc: Incident) -> str | None:
    for c in inc.spec_excerpt.get("containers") or []:
        lim = (c.get("resources") or {}).get("limits") or {}
        if lim.get("memory"):
            return str(lim["memory"])
    return None


def bumped_mem(inc: Incident, factor: float = 1.5) -> str:
    current = _current_mem_limit(inc) or "256Mi"
    m = _MEM_RE.match(current.strip())
    if not m:
        return "512Mi"
    value = int(m.group(1))
    unit = (m.group(2) or "Mi").rstrip("iI").upper()
    return f"{int(value * factor)}{'Gi' if unit == 'G' else 'Mi'}"


def _container(inc: Incident) -> str:
    containers = inc.spec_excerpt.get("containers") or []
    if containers and containers[0].get("name"):
        return str(containers[0]["name"])
    if inc.container_statuses and inc.container_statuses[0].get("name"):
        return str(inc.container_statuses[0]["name"])
    return inc.workload


def _placeholders(inc: Incident) -> dict[str, str]:
    new_mem = bumped_mem(inc)
    return {
        "namespace": inc.namespace,
        "workload": inc.workload,
        "pod": inc.name,
        "container": _container(inc),
        "new_limit": new_mem,
        "new_value": new_mem,
    }


def _fill(template: str, values: dict[str, str]) -> str:
    """Replace {key} placeholders; leave unknown ones untouched."""

    def repl(m: re.Match) -> str:
        key = m.group(1)
        return values.get(key, m.group(0))

    return re.sub(r"\{([a-z_]+)\}", repl, template)


def plan_from_skill(inc: Incident, skill: Skill) -> Plan:
    values = _placeholders(inc)
    return Plan(
        skill=skill.name,
        action=skill.action,
        summary=skill.summary or f"Remediate {inc.reason} on {inc.target}",
        root_cause=skill.root_cause,
        risk=skill.risk,
        auto=skill.auto,
        commands=[_fill(c, values) for c in skill.commands],
        verify=[_fill(c, values) for c in skill.verify],
        rollback=[_fill(c, values) for c in skill.rollback],
        references=list(skill.references),
        confidence=0.8,
        source="skill",
    )


def _fallback_plan(inc: Incident) -> Plan:
    return Plan(
        skill="(none)",
        action="manual-review",
        summary=f"{inc.reason} on {inc.name} — no skill matched; manual review recommended.",
        root_cause=(
            f"Unclassified incident ({inc.reason}) on {inc.target}. No remediation "
            "skill is registered for this reason."
        ),
        risk="high",
        auto=False,
        commands=[f"kubectl -n {inc.namespace} describe pod {inc.name}"],
        verify=[f"kubectl -n {inc.namespace} get pod {inc.name}"],
        rollback=[],
        references=[],
        confidence=0.4,
        source="fallback",
    )


def _llm_plan(inc: Incident, api_url: str, api_key: str, tenant: str) -> Plan | None:
    """Best-effort RCA from the control-plane (OpenAI). Returns None on any failure."""
    payload = json.dumps(
        {
            "namespace": inc.namespace,
            "kind": inc.kind,
            "name": inc.name,
            "reason": inc.reason,
            "severity": inc.severity,
            "message": inc.message,
            "events": [],
            "container_statuses": inc.container_statuses,
            "spec_excerpt": inc.spec_excerpt,
            "metrics": {},
        }
    ).encode()
    req = urllib.request.Request(
        api_url.rstrip("/") + "/v1/k8s/diagnose",
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Tenant-Id": tenant,
            **({"Authorization": f"Bearer {api_key}"} if api_key else {}),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return None
    rca = data.get("rca", data) if isinstance(data, dict) else None
    if not isinstance(rca, dict) or "root_cause" not in rca:
        return None
    rem = rca.get("remediation") or {}
    risk = rem.get("risk") if rem.get("risk") in ("low", "medium", "high") else "medium"
    return Plan(
        skill="llm",
        action=str(rem.get("action") or "remediate"),
        summary=str(rca.get("summary") or "").strip() or f"{inc.reason} diagnosed",
        root_cause=str(rca.get("root_cause") or "").strip(),
        risk=risk,
        auto=(risk == "low"),
        commands=[str(c) for c in (rem.get("commands") or [])][:8],
        verify=[],
        rollback=[],
        references=[],
        confidence=float(rca.get("confidence") or 0.7),
        source="llm",
    )


def diagnose(
    inc: Incident,
    registry: SkillRegistry,
    *,
    use_llm: bool = False,
    api_url: str = "",
    api_key: str = "",
    tenant: str = "default",
) -> Plan:
    """Diagnose an incident -> Plan. LLM path is attempted first when enabled,
    then we always have the deterministic skill path as a floor."""
    if use_llm and api_url:
        llm = _llm_plan(inc, api_url, api_key, tenant)
        if llm is not None:
            # Enrich verify/rollback from a matching skill if the LLM omitted them.
            skill = registry.for_reason(inc.reason)
            if skill and not llm.verify:
                values = _placeholders(inc)
                llm.verify = [_fill(c, values) for c in skill.verify]
                llm.rollback = llm.rollback or [_fill(c, values) for c in skill.rollback]
            return llm

    skill = registry.for_reason(inc.reason)
    if skill:
        return plan_from_skill(inc, skill)
    return _fallback_plan(inc)
