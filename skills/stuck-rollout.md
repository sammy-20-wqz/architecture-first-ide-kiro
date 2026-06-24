---
name: stuck-rollout
title: "StuckRollout — deployment exceeded its progress deadline"
reasons: [StuckRollout]
severity: high
risk: medium
auto: false
summary: "Roll the deployment back to the last healthy revision after ProgressDeadlineExceeded."
action: rollback-deployment
commands:
  - kubectl -n {namespace} rollout history deployment/{workload}
  - kubectl -n {namespace} rollout undo deployment/{workload}
verify:
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=180s
  - kubectl -n {namespace} get pods -l app={workload}
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/concepts/workloads/controllers/deployment/#deployment-status
  - https://kubernetes.io/docs/concepts/workloads/controllers/deployment/#rolling-back-a-deployment
---

## Symptoms
`kubectl rollout status` hangs and the deployment reports `condition Progressing = False, reason: ProgressDeadlineExceeded`. New ReplicaSet pods never become available, while the old ReplicaSet is held back, so the rollout is stuck in a half-updated state.

## Root cause
The new revision cannot reach `availableReplicas` within `spec.progressDeadlineSeconds` (default 600s). Underlying reasons include a bad image (ImagePullBackOff), a crashing new version (CrashLoopBackOff), readiness probes that never pass, or unschedulable new pods due to insufficient resources or quota. The Deployment controller surfaces this as a stalled rollout rather than failing loudly.

## Diagnosis
- `kubectl -n {namespace} rollout status deployment/{workload}` confirms the stall.
- `kubectl -n {namespace} describe deployment/{workload}` shows the `Progressing` condition and reason.
- Inspect the new ReplicaSet's pods (`kubectl -n {namespace} get pods -l app={workload}`) to find the real underlying failure (pull, crash, probe, schedule).

## Remediation
KubePilot classifies this as MEDIUM risk and requires approval because rolling back discards the in-flight change. First identify why the new revision stalled. The fast, safe restore-of-service is `rollout undo` to the previous known-good revision; `rollout history` confirms the target. Once service is restored, fix the root cause (image/config/resources) in a fresh revision rather than retrying the same broken one.

## Prevention
Run canary or progressive delivery so a bad revision is caught at small scale, keep `progressDeadlineSeconds` tight enough to fail fast, ensure new pods have working probes and adequate resources/quota, and keep meaningful revision history so rollback always has a healthy target.
