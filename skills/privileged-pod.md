---
name: privileged-pod
title: "PrivilegedPod — container runs privileged, as root, or mounts the host"
reasons: [PrivilegedPod]
severity: high
risk: high
auto: false
summary: "Drop privileged mode, run as non-root, and remove hostPath/host-namespace access via the security context."
action: drop-privileges
commands:
  - kubectl -n {namespace} patch deployment/{workload} --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/securityContext","value":{"privileged":false,"allowPrivilegeEscalation":false,"runAsNonRoot":true,"readOnlyRootFilesystem":true,"capabilities":{"drop":["ALL"]}}}]'
  - kubectl -n {namespace} rollout restart deployment/{workload}
verify:
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=120s
  - kubectl -n {namespace} get deployment/{workload} -o jsonpath='{.spec.template.spec.containers[0].securityContext}'
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/tasks/configure-pod-container/security-context/
  - https://kubernetes.io/docs/concepts/security/pod-security-standards/
---

## Symptoms
A workload runs with `securityContext.privileged: true`, as UID 0, with `allowPrivilegeEscalation`, extra Linux capabilities (e.g. `SYS_ADMIN`, `NET_ADMIN`), `hostPath` volumes, or host namespaces (`hostNetwork`/`hostPID`). Pod Security Admission or a policy engine flags it as violating the `restricted` or `baseline` profile.

## Root cause
The container has been granted host-level power it almost never needs. A privileged container effectively has root on the node: it can access host devices, escape the container boundary, and tamper with other workloads. This is a misconfiguration / supply-chain risk, not a crash, but it dramatically widens the blast radius of any compromise.

## Diagnosis
- `kubectl -n {namespace} get pod {pod} -o jsonpath='{.spec.containers[*].securityContext}'` to inspect privileged/capabilities/runAsUser.
- Check pod-level `spec.securityContext`, `hostPath` volumes, and `hostNetwork`/`hostPID`/`hostIPC` flags.
- Determine whether the elevation is actually required (CNI/CSI/agent daemonsets sometimes legitimately need it) before stripping it.

## Remediation
KubePilot classifies this as HIGH risk and always requires human approval — removing privileges can break a workload that genuinely depends on them. Set a hardened security context: `privileged: false`, `allowPrivilegeEscalation: false`, `runAsNonRoot: true`, drop all capabilities and add back only what is needed, and remove unnecessary `hostPath`/host namespaces. Roll the change behind approval and watch for permission errors that reveal a real dependency to grant narrowly instead.

## Prevention
Enforce the `restricted` Pod Security Standard via Pod Security Admission, gate manifests with Kyverno/Gatekeeper policies that reject privileged or root containers, scan images and IaC in CI, and keep node-level agents (CNI/CSI) in tightly-scoped namespaces exempt from the global policy.
