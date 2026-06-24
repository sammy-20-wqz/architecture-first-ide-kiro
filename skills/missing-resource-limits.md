---
name: missing-resource-limits
title: "MissingLimits — workload has no resource requests or limits"
reasons: [MissingLimits]
severity: low
risk: low
auto: true
summary: "Apply sane default CPU and memory requests and limits so the scheduler and QoS behave predictably."
action: set-default-limits
commands:
  - kubectl -n {namespace} set resources deployment/{workload} --requests=cpu=100m,memory=128Mi --limits=cpu=500m,memory=512Mi
verify:
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=120s
  - kubectl -n {namespace} get pods -l app={workload}
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
  - https://kubernetes.io/docs/tasks/administer-cluster/manage-resources/quota-memory-cpu-namespace/
---

## Symptoms
The workload's containers declare no `resources.requests` or `resources.limits`. Pods land in the `BestEffort` QoS class, are first to be evicted under node pressure, and can starve neighbours of CPU/memory because the scheduler treats their request as zero.

## Root cause
The manifest simply omits the `resources` block. Without requests the scheduler cannot bin-pack accurately (it assumes the pod needs nothing), and without limits a single container can consume an entire node. This is a configuration-hygiene gap rather than a runtime failure.

## Diagnosis
- `kubectl -n {namespace} get pod {pod} -o jsonpath='{.status.qosClass}'` returns `BestEffort` when nothing is set.
- `kubectl -n {namespace} describe pod {pod}` shows empty `Requests`/`Limits`.
- Sample real usage with `kubectl top pod {pod}` to pick defaults that reflect actual consumption.

## Remediation
KubePilot classifies this as LOW risk and may auto-apply it under an approve-only + auto-low-risk policy. Set modest default requests (so the scheduler reserves room) and limits (so the container cannot run away), derived from observed usage where available. This moves the pod into the `Burstable` QoS class and makes scheduling and eviction deterministic. Re-tune once a few days of usage data accumulate.

## Prevention
Enforce a `LimitRange` per namespace to inject defaults automatically, add a policy (e.g. Kyverno/Gatekeeper) that rejects pods without resources, and bake requests/limits into Helm chart values so new workloads ship with them from day one.
