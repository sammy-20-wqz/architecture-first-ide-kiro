"""Cluster source — where pod/deployment objects come from.

``--sim`` loads the bundled broken-workload fixtures (no cluster, no creds, runs
anywhere). Live mode shells out to ``kubectl ... -o json`` so KubePilot works
with any kubeconfig/context without a heavyweight client dependency.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from . import detectors
from .models import Incident, Snapshot

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "pods"
FIXTURES_HPA = Path(__file__).resolve().parent / "fixtures" / "hpa"

# Rough public-cloud on-demand pricing for cost estimates (clearly heuristic).
COST_PER_CPU_MONTH = 24.0
COST_PER_GB_MONTH = 3.2

_CPU_RE = re.compile(r"^(\d+)(m)?$")
_MEM_RE = re.compile(r"^(\d+)\s*(Mi|Gi|Ki|M|G|K)?$", re.IGNORECASE)


class ClusterError(RuntimeError):
    pass


def _cpu_cores(v: str | None) -> float:
    if not v:
        return 0.0
    m = _CPU_RE.match(str(v).strip())
    if not m:
        return 0.0
    return int(m.group(1)) / 1000.0 if m.group(2) else float(m.group(1))


def _mem_gb(v: str | None) -> float:
    if not v:
        return 0.0
    m = _MEM_RE.match(str(v).strip())
    if not m:
        return 0.0
    val = float(m.group(1))
    unit = (m.group(2) or "Mi").lower()
    factor = {"ki": 1 / 1024 / 1024, "mi": 1 / 1024, "gi": 1.0, "k": 1e-6, "m": 1e-3, "g": 1.0}
    return val * factor.get(unit, 1 / 1024)


def _kubectl_json(args: list[str], namespace: str | None, context: str | None) -> dict[str, Any]:
    cmd = ["kubectl", *args, "-o", "json"]
    if namespace:
        cmd += ["-n", namespace]
    else:
        cmd += ["-A"]
    if context:
        cmd += ["--context", context]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except FileNotFoundError as exc:
        raise ClusterError("kubectl not found on PATH. Use --sim, or install kubectl.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ClusterError("kubectl timed out talking to the cluster.") from exc
    if out.returncode != 0:
        raise ClusterError(out.stderr.strip() or "kubectl failed")
    return json.loads(out.stdout or "{}")


def load_pods(sim: bool, namespace: str | None = None, context: str | None = None) -> list[dict]:
    if sim:
        pods = []
        for path in sorted(FIXTURES.glob("*.json")):
            try:
                pods.append(json.loads(path.read_text(encoding="utf-8")))
            except ValueError:
                continue
        return pods
    return _kubectl_json(["get", "pods"], namespace, context).get("items", []) or []


def load_deployments(sim: bool, namespace: str | None = None, context: str | None = None) -> list[dict]:
    if sim:
        return []  # fixtures are pod-level; live mode surfaces stuck rollouts
    return _kubectl_json(["get", "deployments"], namespace, context).get("items", []) or []


def load_hpas(sim: bool, namespace: str | None = None, context: str | None = None) -> list[dict]:
    if sim:
        hpas = []
        for path in sorted(FIXTURES_HPA.glob("*.json")):
            try:
                hpas.append(json.loads(path.read_text(encoding="utf-8")))
            except ValueError:
                continue
        return hpas
    return _kubectl_json(["get", "hpa"], namespace, context).get("items", []) or []


def _pod_cost(pod: dict) -> float:
    total = 0.0
    for c in (pod.get("spec", {}) or {}).get("containers", []) or []:
        res = c.get("resources") or {}
        req = res.get("requests") or res.get("limits") or {}
        total += _cpu_cores(req.get("cpu")) * COST_PER_CPU_MONTH
        total += _mem_gb(req.get("memory")) * COST_PER_GB_MONTH
    return total


def scan(
    sim: bool, namespace: str | None = None, context: str | None = None
) -> tuple[list[Incident], Snapshot]:
    """Detect every incident across the cluster and compute a health snapshot."""
    pods = load_pods(sim, namespace, context)
    deployments = load_deployments(sim, namespace, context)
    hpas = load_hpas(sim, namespace, context)

    incidents: list[Incident] = []
    unhealthy_pods = 0
    security_findings = 0
    monthly_cost = 0.0
    monthly_waste = 0.0

    for pod in pods:
        cost = _pod_cost(pod)
        monthly_cost += cost
        found = detectors.scan_pod(pod)
        acute = False
        for ctx in found:
            inc = Incident.from_context(ctx)
            incidents.append(inc)
            if inc.reason == "PrivilegedPod":
                security_findings += 1
            if inc.severity in ("critical", "high"):
                acute = True
            if inc.reason in ("MissingLimits", "OverProvisioned"):
                monthly_waste += cost * 0.3
        if acute:
            unhealthy_pods += 1

    for dep in deployments:
        for ctx in detectors.scan_deployment_rollout(dep):
            incidents.append(Incident.from_context(ctx))

    for hpa in hpas:
        for ctx in detectors.scan_hpa(hpa):
            incidents.append(Incident.from_context(ctx))

    snap = Snapshot(
        pods_total=len(pods),
        pods_healthy=max(0, len(pods) - unhealthy_pods),
        monthly_cost_usd=round(monthly_cost, 2),
        monthly_waste_usd=round(monthly_waste, 2),
        security_findings=security_findings,
    )
    return incidents, snap


def run_command(command: str, context: str | None = None, timeout: int = 60) -> tuple[bool, str]:
    """Execute a single shell remediation command. Returns (ok, output)."""
    cmd = command
    if context and command.startswith("kubectl ") and "--context" not in command:
        cmd = command.replace("kubectl ", f"kubectl --context {context} ", 1)
    try:
        out = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"timed out after {timeout}s"
    ok = out.returncode == 0
    return ok, (out.stdout + out.stderr).strip()
