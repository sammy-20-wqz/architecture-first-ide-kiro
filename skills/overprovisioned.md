---
name: overprovisioned
title: "OverProvisioned — workload reserves far more than it uses"
reasons: [OverProvisioned]
severity: low
risk: low
auto: true
summary: "Rightsize requests and limits downward toward observed P95 usage to reclaim wasted capacity."
action: rightsize-down
commands:
  - kubectl -n {namespace} set resources deployment/{workload} --requests=cpu=100m,memory=128Mi --limits=cpu=250m,memory=256Mi
verify:
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=120s
  - kubectl -n {namespace} top pods -l app={workload}
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
  - https://kubernetes.io/docs/tasks/run-application/vertical-pod-autoscaler/
---

## Symptoms
The workload's CPU and/or memory requests are many times its actual usage. `kubectl top` shows utilization well below the request, nodes report high reservation but low real load, and the cluster autoscaler keeps nodes warm to satisfy reservations that are never used — driving up cost.

## Root cause
Requests were set conservatively (copied from another service, padded "just in case", or sized for a peak that never materialized). Because the scheduler reserves capacity based on requests, over-large requests fragment nodes and force the cluster to run more (or larger) nodes than the real workload demands.

## Diagnosis
- Compare request vs usage: `kubectl -n {namespace} top pods -l app={workload}` against the configured `resources.requests`.
- Look at a few days of P95/P99 from your metrics stack, not a single snapshot, before cutting.
- Confirm headroom: leave margin above P95 so the rightsize does not cause throttling or OOM.

## Remediation
KubePilot classifies this as LOW risk and may auto-apply it under an approve-only + auto-low-risk policy. Lower requests (and limits) toward observed P95 plus a safety margin, replacing pods via a rolling update. The freed reservation lets the scheduler bin-pack more densely and lets the cluster autoscaler retire idle nodes. Make incremental cuts and re-measure rather than slashing to the bone in one step.

## Prevention
Run the Vertical Pod Autoscaler in recommendation mode to surface right-sized values, review requests against usage on a regular cadence, and treat requests as a budget that must be justified by real telemetry rather than guesswork.
