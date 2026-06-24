---
name: probe-failure
title: "ProbeFailure — readiness or liveness probe failing"
reasons: [ProbeFailure]
severity: medium
risk: medium
auto: false
summary: "Correct the probe path, port, or timing so a healthy container is not marked unready or killed."
action: tune-probes
commands:
  - kubectl -n {namespace} patch deployment/{workload} --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/readinessProbe","value":{"httpGet":{"path":"/healthz","port":8080},"initialDelaySeconds":10,"periodSeconds":10,"timeoutSeconds":3,"failureThreshold":3}}]'
  - kubectl -n {namespace} rollout restart deployment/{workload}
verify:
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=120s
  - kubectl -n {namespace} get pods -l app={workload}
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/
  - https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#container-probes
---

## Symptoms
Events show `Readiness probe failed` or `Liveness probe failed` with HTTP 404/connection-refused or timeouts. Readiness failures keep pods out of the Service endpoints (no traffic, looks like an outage); liveness failures restart the container and can manufacture a crash loop on an otherwise-healthy process.

## Root cause
The probe is misconfigured rather than the app being broken: a wrong `path` (endpoint moved or doesn't exist), wrong `port` (probing the wrong container port), or timing that is too aggressive — `initialDelaySeconds` shorter than the app's real startup, or `timeoutSeconds`/`failureThreshold` too tight for a service that occasionally takes longer to answer.

## Diagnosis
- `kubectl -n {namespace} describe pod {pod}` shows which probe failed and the exact error (404 vs timeout vs refused).
- `kubectl -n {namespace} exec {pod} -c {container} -- wget -qO- localhost:PORT/PATH` (or curl) to confirm the endpoint actually responds and on which port.
- Check whether failures happen only at startup (use a `startupProbe`) versus steady-state (timing or endpoint problem).

## Remediation
KubePilot classifies this as MEDIUM risk and requires approval, since loosening a liveness probe can mask a genuinely hung process. Point the probe at the correct path/port and relax timing to match real behaviour: add a `startupProbe` for slow boots, give adequate `initialDelaySeconds`, and set `failureThreshold`/`timeoutSeconds` with margin. Roll the change and confirm pods reach Ready and stay there.

## Prevention
Keep a dedicated lightweight `/healthz` (liveness) and `/ready` (readiness) endpoint, use `startupProbe` for slow-starting apps so liveness doesn't fire early, and load-test probe latency so thresholds reflect P99 response time, not the happy path.
