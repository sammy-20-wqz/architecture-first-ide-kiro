---
name: unschedulable-pod
title: "Unschedulable — pod stuck Pending, scheduler cannot place it"
reasons: [Unschedulable]
severity: medium
risk: high
auto: false
summary: "Resolve scheduling constraints by scaling nodes, adjusting requests, or relaxing taints/affinity."
action: resolve-scheduling
commands:
  - kubectl -n {namespace} describe pod {pod}
  - kubectl -n {namespace} set resources deployment/{workload} --requests=cpu=100m,memory=128Mi
verify:
  - kubectl -n {namespace} get pods -l app={workload} -o wide
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=180s
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/concepts/scheduling-eviction/
  - https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/
---

## Symptoms
The pod stays `Pending` indefinitely and `kubectl describe` shows a `FailedScheduling` event such as `0/N nodes are available: insufficient cpu`, `insufficient memory`, `had taint {…} that the pod didn't tolerate`, `node(s) didn't match node affinity`, or `had volume node affinity conflict`.

## Root cause
No node satisfies the pod's constraints. The constraint can be capacity (requests exceed any node's allocatable headroom), taints the pod has no toleration for, node affinity / nodeSelector that matches no node, anti-affinity spreading rules, topology spread constraints, or a PersistentVolume pinned to a zone with no schedulable node. The pod is correct; the cluster cannot currently accommodate it.

## Diagnosis
- `kubectl -n {namespace} describe pod {pod}` — the `Events` line enumerates exactly why each node was rejected.
- `kubectl describe nodes` (or `kubectl top nodes`) to see allocatable vs requested capacity.
- Inspect the pod's `nodeSelector`, `affinity`, `tolerations`, and resource `requests` to see which constraint is binding.

## Remediation
KubePilot classifies this as HIGH risk and always requires human approval — the right fix depends on intent and may cost money. Options, chosen from the describe output: add nodes / let the cluster autoscaler provision capacity, lower the pod's resource requests if they were inflated, add a matching toleration, or relax an over-strict affinity/nodeSelector. Prefer the least-privilege change (fix the requests) over broadly removing scheduling guardrails.

## Prevention
Right-size requests against real usage so pods fit, run the cluster autoscaler with sensible min/max, keep taints/affinity rules intentional and documented, and alert on pods Pending beyond a threshold so capacity gaps surface before they block a deploy.
