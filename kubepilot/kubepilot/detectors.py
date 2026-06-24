"""Deterministic incident detectors — pure functions over Kubernetes object dicts.

These take the exact shape returned by ``kubectl get pod -o json`` (and the live
client's ``to_dict()``), so the same code powers the live path and the offline
simulator. Detection is cheap and deterministic; *diagnosis* (the why + the fix)
is what the skills engine / LLM does.

Ported from the DevForge operator, kept as the testable core of KubePilot.
"""

from __future__ import annotations

from typing import Any

# Reason -> default severity
SEVERITY = {
    "CrashLoopBackOff": "critical",
    "OOMKilled": "high",
    "ImagePullBackOff": "high",
    "ErrImagePull": "high",
    "CreateContainerConfigError": "high",
    "ProbeFailure": "medium",
    "StuckRollout": "high",
    "Unschedulable": "medium",
    "MissingLimits": "low",
    "OverProvisioned": "low",
    "PrivilegedPod": "high",
    "HighRestarts": "high",
    "HPAMisconfigured": "medium",
}

HIGH_RESTART_THRESHOLD = 5


def workload_name(name: str, kind: str = "Pod") -> str:
    """Best-effort owning Deployment name (strips ReplicaSet + Pod hash suffixes)."""
    if kind.lower() == "deployment":
        return name
    parts = name.split("-")
    if len(parts) > 2:
        return "-".join(parts[:-2])
    return name


def _waiting_reason(cs: dict[str, Any]) -> str | None:
    return ((cs.get("state") or {}).get("waiting") or {}).get("reason")


def _last_terminated_reason(cs: dict[str, Any]) -> str | None:
    return ((cs.get("lastState") or {}).get("terminated") or {}).get("reason")


def _spec_excerpt(spec: dict[str, Any]) -> dict[str, Any]:
    containers = []
    for c in spec.get("containers", []) or []:
        containers.append(
            {
                "name": c.get("name"),
                "image": c.get("image"),
                "resources": c.get("resources", {}),
                "securityContext": c.get("securityContext", {}),
                "readinessProbe": c.get("readinessProbe"),
                "livenessProbe": c.get("livenessProbe"),
            }
        )
    return {
        "containers": containers,
        "volumes": [
            {"name": v.get("name"), "hostPath": v.get("hostPath")}
            for v in spec.get("volumes", []) or []
            if v.get("hostPath")
        ],
    }


def _mk(pod: dict[str, Any], reason: str, message: str = "") -> dict[str, Any]:
    meta = pod.get("metadata", {}) or {}
    spec = pod.get("spec", {}) or {}
    status = pod.get("status", {}) or {}
    name = meta.get("name", "unknown")
    return {
        "namespace": meta.get("namespace", "default"),
        "kind": "Pod",
        "name": name,
        "workload": workload_name(name, "Pod"),
        "reason": reason,
        "severity": SEVERITY.get(reason, "medium"),
        "message": message,
        "container_statuses": status.get("containerStatuses", []) or [],
        "spec_excerpt": _spec_excerpt(spec),
    }


def scan_pod(pod: dict[str, Any]) -> list[dict[str, Any]]:
    """Return incident-context dicts for everything wrong with this pod."""
    incidents: list[dict[str, Any]] = []
    spec = pod.get("spec", {}) or {}
    status = pod.get("status", {}) or {}
    container_statuses = status.get("containerStatuses", []) or []
    containers = spec.get("containers", []) or []

    seen: set[str] = set()

    def add(reason: str, message: str = "") -> None:
        if reason in seen:
            return
        seen.add(reason)
        incidents.append(_mk(pod, reason, message))

    for cs in container_statuses:
        waiting = _waiting_reason(cs)
        terminated = _last_terminated_reason(cs)
        restarts = cs.get("restartCount", 0) or 0

        if terminated == "OOMKilled":
            add("OOMKilled", f"Container {cs.get('name')} was OOMKilled")
        if waiting in ("ImagePullBackOff", "ErrImagePull"):
            add(waiting, f"Cannot pull image for {cs.get('name')}")
        if waiting == "CreateContainerConfigError":
            add("CreateContainerConfigError", f"Missing config/secret for {cs.get('name')}")
        if waiting == "CrashLoopBackOff":
            add("CrashLoopBackOff", f"Container {cs.get('name')} is crash-looping")
        elif restarts >= HIGH_RESTART_THRESHOLD and "CrashLoopBackOff" not in seen:
            add("HighRestarts", f"Container {cs.get('name')} restarted {restarts} times")

    if status.get("phase") == "Pending":
        for cond in status.get("conditions", []) or []:
            if cond.get("reason") == "Unschedulable":
                add("Unschedulable", cond.get("message", "Pod is unschedulable"))

    # Config / cost (advisory; only when no acute runtime fault present)
    if not incidents:
        for c in containers:
            if not ((c.get("resources") or {}).get("limits") or {}):
                add("MissingLimits", f"Container {c.get('name')} has no resource limits")
                break

    # Security smells — always reported
    for c in containers:
        sec = c.get("securityContext") or {}
        if sec.get("privileged") is True or sec.get("runAsUser") == 0:
            add("PrivilegedPod", f"Container {c.get('name')} runs privileged/root")
            break
    if any(v.get("hostPath") for v in (spec.get("volumes") or [])):
        add("PrivilegedPod", "Pod mounts a hostPath volume")

    return incidents


def scan_hpa(hpa: dict[str, Any]) -> list[dict[str, Any]]:
    """Detect a HorizontalPodAutoscaler that cannot scale the workload."""
    meta = hpa.get("metadata", {}) or {}
    spec = hpa.get("spec", {}) or {}
    status = hpa.get("status", {}) or {}
    name = meta.get("name", "unknown")
    target = (spec.get("scaleTargetRef") or {}).get("name") or name
    min_r, max_r = spec.get("minReplicas"), spec.get("maxReplicas")

    message: str | None = None
    for cond in status.get("conditions", []) or []:
        if cond.get("type") == "ScalingActive" and cond.get("status") == "False":
            message = cond.get("message") or cond.get("reason") or "HPA cannot read metrics"
            break
    if message is None and isinstance(min_r, int) and isinstance(max_r, int) and min_r > max_r:
        message = f"minReplicas ({min_r}) is greater than maxReplicas ({max_r})"
    if message is None and not max_r:
        message = "maxReplicas is unset or zero"
    if message is None:
        return []
    return [
        {
            "namespace": meta.get("namespace", "default"),
            "kind": "HorizontalPodAutoscaler",
            "name": name,
            "workload": target,
            "reason": "HPAMisconfigured",
            "severity": SEVERITY["HPAMisconfigured"],
            "message": message,
            "container_statuses": [],
            "spec_excerpt": {},
        }
    ]


def scan_deployment_rollout(deployment: dict[str, Any]) -> list[dict[str, Any]]:
    """Detect a stuck rollout from a Deployment's status conditions."""
    meta = deployment.get("metadata", {}) or {}
    status = deployment.get("status", {}) or {}
    for cond in status.get("conditions", []) or []:
        if cond.get("type") == "Progressing" and cond.get("reason") == "ProgressDeadlineExceeded":
            name = meta.get("name", "unknown")
            tmpl_spec = (deployment.get("spec", {}).get("template", {}) or {}).get("spec", {}) or {}
            return [
                {
                    "namespace": meta.get("namespace", "default"),
                    "kind": "Deployment",
                    "name": name,
                    "workload": name,
                    "reason": "StuckRollout",
                    "severity": SEVERITY["StuckRollout"],
                    "message": cond.get("message", "Rollout exceeded its progress deadline"),
                    "container_statuses": [],
                    "spec_excerpt": _spec_excerpt(tmpl_spec),
                }
            ]
    return []
