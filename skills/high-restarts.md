---
name: high-restarts
title: "HighRestarts — pod restart count climbing without a hard crash loop"
reasons: [HighRestarts]
severity: high
risk: low
auto: true
summary: "Trigger a rolling restart of the workload to clear transient state and reset the restart count."
action: restart-workload
commands:
  - kubectl -n {namespace} rollout restart deployment/{workload}
verify:
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=120s
  - kubectl -n {namespace} get pods -l app={workload}
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
  - https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/
---

## Symptoms
One or more pods show a steadily increasing `RESTARTS` count in `kubectl get pods`, yet the workload still serves traffic and is not pinned in CrashLoopBackOff. Restarts may correlate with intermittent probe failures, transient downstream timeouts, or a slow resource leak.

## Root cause
The container is being killed and recreated periodically — often a liveness probe firing on a temporarily unresponsive process, a brief OOM near the limit, a flapping dependency, or accumulated in-process state (stale connections, leaked file descriptors) that degrades the instance over time. The pod recovers each time, so it is a reliability symptom rather than a hard outage.

## Diagnosis
- `kubectl -n {namespace} describe pod {pod}` to see `Last State` and the reason for each restart (Error, OOMKilled, liveness probe failure).
- `kubectl -n {namespace} logs {pod} --previous` to inspect what the instance was doing just before it died.
- Check whether restarts cluster on a single node (node-level issue) or spread across the workload (app-level issue).

## Remediation
KubePilot classifies a rolling restart as LOW risk and may auto-apply it under an approve-only + auto-low-risk policy. `rollout restart` replaces pods gracefully, respecting maxUnavailable, to clear transient or accumulated state without downtime. If the restart count starts climbing again afterward, this is not a transient blip — escalate to root-cause the underlying probe, leak, or dependency.

## Prevention
Tune liveness probes so they tolerate brief stalls (adequate `timeoutSeconds`/`failureThreshold`), separate readiness from liveness, fix connection/FD leaks, and alert on restart-rate (`rate(kube_pod_container_status_restarts_total[15m])`) so creeping instability is caught before it becomes a crash loop.
