---
name: oomkilled
title: "OOMKilled — container exceeded its memory limit"
reasons: [OOMKilled]
severity: high
risk: low
auto: true
summary: "Raise the container memory limit by 50% (capped) and set a matching request floor."
action: bump-memory-limit
commands:
  - kubectl -n {namespace} set resources deployment/{workload} --limits=memory={new_limit} --requests=memory={new_value}
verify:
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=120s
  - kubectl -n {namespace} get pods -l app={workload}
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
  - https://kubernetes.io/docs/tasks/configure-pod-container/assign-memory-resource/
---

## Symptoms
The container's last terminated state shows `reason: OOMKilled` and exit code 137. Pods restart repeatedly and may enter CrashLoopBackOff if the limit is never raised.

## Root cause
The container's resident working set exceeded its `resources.limits.memory`, so the kernel cgroup OOM-killer terminated it. This is a capacity/config problem, not necessarily an application bug — though a genuine memory leak presents the same way and must be ruled out.

## Diagnosis
- `kubectl -n {namespace} describe pod {pod}` and look for `Last State: Terminated … Reason: OOMKilled`.
- Compare actual usage (`kubectl top pod {pod}`) against the configured limit.
- Check whether usage grows unbounded over time (leak) vs. a steady level just above the limit (under-provisioned).

## Remediation
Increase the memory limit by ~50% (bounded by a sane ceiling) and set the request to track it so the scheduler places the pod on a node with headroom. KubePilot classifies this as LOW risk and may auto-apply it under an approve-only + auto-low-risk policy. If usage keeps climbing after the bump, escalate as a suspected leak rather than bumping again.

## Prevention
Set requests/limits from observed P95 usage, add a memory-based HPA or VPA where appropriate, and alert on `container_memory_working_set_bytes / limit > 0.85` before the kill happens.
