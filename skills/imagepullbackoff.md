---
name: imagepullbackoff
title: "ImagePullBackOff — kubelet cannot pull the container image"
reasons: [ImagePullBackOff, ErrImagePull]
severity: high
risk: medium
auto: false
summary: "Correct the image reference or attach a valid registry pull secret, then roll the workload."
action: fix-image-ref
commands:
  - kubectl -n {namespace} set image deployment/{workload} {container}=<registry>/<image>:<known-good-tag>
  - kubectl -n {namespace} rollout restart deployment/{workload}
verify:
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=120s
  - kubectl -n {namespace} get pods -l app={workload}
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/concepts/containers/images/
  - https://kubernetes.io/docs/tasks/configure-pod-container/pull-image-private-registry/
---

## Symptoms
Pods sit in `ImagePullBackOff` or transiently `ErrImagePull` and never start. Events show `Failed to pull image … manifest unknown`, `not found`, `unauthorized`, or `no basic auth credentials`. Restart count stays at 0 because the container is never created.

## Root cause
The kubelet cannot obtain the image. Typical causes: a misspelled repository or a tag that does not exist (a stale or rolled-back tag), the wrong registry host, a private registry with no `imagePullSecret` attached to the pod or service account, an expired/rotated credential, or rate-limiting from the upstream registry (e.g. Docker Hub anonymous pulls).

## Diagnosis
- `kubectl -n {namespace} describe pod {pod}` and read the `Events` — the exact pull error (`not found` vs `unauthorized`) tells you whether it is a reference problem or a credentials problem.
- Verify the tag exists in the registry independently (`docker manifest inspect` or the registry UI).
- For private registries, confirm the secret exists and is linked: `kubectl -n {namespace} get secret` and check the pod spec's `imagePullSecrets`.

## Remediation
KubePilot classifies this as MEDIUM risk and requires approval because choosing the correct image/tag is a judgement call. If the tag is wrong, `set image` to a valid, existing reference. If it is an auth failure, create or refresh a `docker-registry` secret and attach it to the workload's service account, then `rollout restart`. Avoid pinning to `:latest`, which makes this class of failure recur silently.

## Prevention
Pin images to immutable digests or versioned tags, run an admission policy that rejects unknown registries, mirror critical images into a private registry to dodge upstream rate limits, and validate that referenced tags exist in CI before the manifest is applied.
