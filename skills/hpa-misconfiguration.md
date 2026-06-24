---
name: hpa-misconfiguration
title: "HPAMisconfigured — HorizontalPodAutoscaler cannot scale the workload"
reasons: [HPAMisconfigured]
severity: medium
risk: medium
auto: false
summary: "Fix the HPA so it can read metrics and scale: ensure resource requests, valid min/max, and a sane target."
action: fix-hpa
commands:
  - kubectl -n {namespace} describe hpa {workload}
  - kubectl -n {namespace} set resources deployment/{workload} --requests=cpu=100m,memory=128Mi
  - kubectl -n {namespace} patch hpa {workload} --type=merge -p='{"spec":{"minReplicas":1,"maxReplicas":10}}'
verify:
  - kubectl -n {namespace} get hpa {workload}
  - kubectl -n {namespace} describe hpa {workload}
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/
  - https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale-walkthrough/
---

## Symptoms
The HPA shows `<unknown>/<target>` for the current metric, `ScalingActive: False`, or it never adjusts replica count under load. Events may read `failed to get cpu utilization: missing request for cpu`, `unable to fetch metrics from resource metrics API`, or the HPA is pinned because `minReplicas == maxReplicas`.

## Root cause
The autoscaler cannot compute or act on a desired replica count. Common faults: the metrics-server (or custom-metrics adapter) is not installed/healthy so no metrics arrive; the target containers have no CPU/memory `requests`, so utilization-percentage targets are undefined; `minReplicas > maxReplicas` or they are equal; or the target utilization is set so low/high that it thrashes or never triggers.

## Diagnosis
- `kubectl -n {namespace} describe hpa {workload}` — the `Conditions` and `Events` state exactly why scaling is inactive.
- `kubectl top pods -n {namespace}` — if this fails cluster-wide, metrics-server is the problem, not the HPA.
- Confirm the scale-target's containers declare resource `requests`, and sanity-check `minReplicas`/`maxReplicas`/target.

## Remediation
KubePilot classifies this as MEDIUM risk and requires approval. Fix the specific cause from the describe output: ensure metrics-server is running, add CPU/memory `requests` to the target deployment (utilization targets are meaningless without them), correct `minReplicas`/`maxReplicas` so min < max, and set a target utilization (~50-70% CPU is a common starting point). Re-check that the HPA reports a real current/target ratio and `ScalingActive: True`.

## Prevention
Install and monitor metrics-server (or your custom-metrics pipeline) as a cluster prerequisite, require resource requests on any HPA target via policy, validate HPA specs in CI (min < max, target in range), and alert on `ScalingActive: False` so a silently broken autoscaler is caught before a load spike.
