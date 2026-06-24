---
name: config-error
title: "CreateContainerConfigError — missing or wrong ConfigMap/Secret reference"
reasons: [CreateContainerConfigError]
severity: high
risk: medium
auto: false
summary: "Create or correct the referenced ConfigMap/Secret (or fix the reference) so the container can be created."
action: fix-config-ref
commands:
  - kubectl -n {namespace} get configmap,secret
  - kubectl -n {namespace} describe pod {pod}
  - kubectl -n {namespace} rollout restart deployment/{workload}
verify:
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=120s
  - kubectl -n {namespace} get pods -l app={workload}
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/concepts/configuration/configmap/
  - https://kubernetes.io/docs/concepts/configuration/secret/
---

## Symptoms
Pods are stuck in `CreateContainerConfigError` (or `CreateContainerError`) and never start. `describe pod` shows `configmap "…" not found`, `secret "…" not found`, or `couldn't find key … in ConfigMap/Secret`. Restart count stays at 0 because the container is never created.

## Root cause
The pod spec references a ConfigMap or Secret — via `envFrom`, `valueFrom.configMapKeyRef`/`secretKeyRef`, or a projected volume — that does not exist in the namespace, exists but lacks the named key, or lives in a different namespace (objects are namespace-scoped and cannot be referenced across namespaces). The kubelet refuses to materialize the container until the reference resolves.

## Diagnosis
- `kubectl -n {namespace} describe pod {pod}` — the event names the exact missing object or key.
- `kubectl -n {namespace} get configmap,secret` to confirm whether it exists and is in the right namespace.
- Cross-check the pod spec's `env`/`envFrom`/`volumes` references against the actual object name and keys (`kubectl -n {namespace} get configmap NAME -o yaml`).

## Remediation
KubePilot classifies this as MEDIUM risk and requires approval, since Secret contents and config values are environment-specific and cannot be invented. Either create/restore the missing ConfigMap/Secret with the expected keys in the correct namespace, or correct the reference in the pod spec to point at the object that does exist. Then `rollout restart` so new pods pick up the resolved reference. Never log Secret values during diagnosis.

## Prevention
Manage config and the workloads that consume it together (same Helm release / kustomization) so references stay in sync, validate references in CI before apply, use checksum annotations to roll pods when config changes, and keep Secrets in the same namespace as their consumers.
