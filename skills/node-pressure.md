---
name: node-pressure
title: "NodePressure — node evicting pods under disk or memory pressure"
reasons: [NodePressure, DiskPressure, MemoryPressure]
severity: high
risk: high
auto: false
summary: "Relieve node pressure by reclaiming disk/memory, adding capacity, and cordoning/draining the affected node."
action: relieve-node-pressure
commands:
  - kubectl describe node {workload}
  - kubectl cordon {workload}
  - kubectl drain {workload} --ignore-daemonsets --delete-emptydir-data
verify:
  - kubectl get node {workload}
  - kubectl describe node {workload}
rollback:
  - kubectl uncordon {workload}
references:
  - https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/
  - https://kubernetes.io/docs/concepts/architecture/nodes/#condition
---

## Symptoms
A node reports a condition of `MemoryPressure=True` or `DiskPressure=True`, the kubelet begins evicting pods (`The node was low on resource: …`), pods on that node show `Evicted` status, and new pods avoid the node. In severe disk cases image pulls and writes fail and the node may go `NotReady`.

## Root cause
The kubelet has crossed an eviction threshold for a node-level resource. DiskPressure usually comes from full image/container layers, runaway container logs, or growing `emptyDir`/ephemeral storage; MemoryPressure comes from total pod working sets plus system daemons exceeding allocatable memory. The kubelet protects the node by reclaiming resources and evicting the lowest-QoS pods first — a node-scoped problem, not a single workload's fault.

## Diagnosis
- `kubectl describe node {workload}` — read the `Conditions` and recent eviction `Events`.
- Identify the consumer: `kubectl top pods --all-namespaces --sort-by=memory`, and on disk pressure check image/log/ephemeral usage on the node.
- Distinguish a one-off (a fat batch job) from chronic under-capacity before deciding to clean up vs. scale.

## Remediation
KubePilot classifies this as HIGH risk and always requires human approval — `drain` moves live workloads and can affect availability. Relieve the resource first (prune dead images/logs, evict or rightsize the offending pod, expand ephemeral storage); add node capacity or let the autoscaler provision it; then `cordon` and `drain` the affected node so it can be recycled or repaired, respecting PodDisruptionBudgets. Uncordon once healthy.

## Prevention
Set eviction thresholds and reserve system resources (`--system-reserved`/`--kube-reserved`), cap container log size and rotate, bound `emptyDir`/ephemeral-storage requests, run the cluster autoscaler with headroom, and alert on node `MemoryPressure`/`DiskPressure` and falling allocatable so pressure is caught before evictions begin.
