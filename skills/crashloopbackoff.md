---
name: crashloopbackoff
title: "CrashLoopBackOff — container keeps crashing on start"
reasons: [CrashLoopBackOff]
severity: critical
risk: medium
auto: false
summary: "Inspect logs, restart the workload, and roll back to the last known-good image if startup keeps failing."
action: restart-and-inspect
commands:
  - kubectl -n {namespace} logs {pod} --previous --tail=200
  - kubectl -n {namespace} rollout restart deployment/{workload}
  - kubectl -n {namespace} rollout undo deployment/{workload}
verify:
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=180s
  - kubectl -n {namespace} get pods -l app={workload}
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/
  - https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
---

## Symptoms
Pods cycle through `Running` and `CrashLoopBackOff`, the restart count climbs steadily, and kubelet applies an exponential back-off (capped at 5 minutes) between restart attempts. The workload never reaches a stable Ready state.

## Root cause
The container's main process exits soon after start. Common causes are an application bug or unhandled exception on boot, a missing or malformed config/env var, a failed dependency (database, downstream service), a bad entrypoint/command, or a non-zero exit from a liveness-driven kill. Because it can be a genuine code defect, a blind restart often will not fix it.

## Diagnosis
- `kubectl -n {namespace} logs {pod} --previous` shows the output of the crashed instance — the most important signal.
- `kubectl -n {namespace} describe pod {pod}` reveals the last exit code (1 = app error, 137 = OOM/SIGKILL, 139 = segfault) and recent events.
- Confirm whether the crash started after a recent image or config change with `kubectl -n {namespace} rollout history deployment/{workload}`.

## Remediation
KubePilot classifies this as MEDIUM risk and requires human approval — a restart cannot fix a deterministic code bug. First read the previous-container logs to understand the failure. If it correlates with a recent rollout, `rollout undo` to the last known-good revision; otherwise a `rollout restart` clears transient state (e.g. a one-off bad node or stale connection). Escalate to engineering if the crash reproduces after rollback.

## Prevention
Add startup/readiness probes so bad revisions fail their rollout instead of taking traffic, gate deploys behind a canary, validate config at build time, and ensure the app exits non-zero only on truly fatal conditions so kubelet back-off semantics stay meaningful.
