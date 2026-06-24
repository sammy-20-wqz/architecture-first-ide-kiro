---
name: dns-failure
title: "DNSFailure — in-cluster name resolution failing"
reasons: [DNSFailure]
severity: medium
risk: medium
auto: false
summary: "Restore cluster DNS by recovering CoreDNS and correcting resolution config (ndots, NXDOMAIN)."
action: fix-dns
commands:
  - kubectl -n kube-system get pods -l k8s-app=kube-dns
  - kubectl -n kube-system logs -l k8s-app=kube-dns --tail=100
  - kubectl -n kube-system rollout restart deployment/coredns
verify:
  - kubectl -n kube-system rollout status deployment/coredns --timeout=120s
  - kubectl -n {namespace} run dns-probe --image=busybox:1.36 --restart=Never --rm -it --command -- nslookup kubernetes.default.svc.cluster.local
rollback:
  - kubectl -n kube-system rollout undo deployment/coredns
references:
  - https://kubernetes.io/docs/tasks/administer-cluster/dns-debugging-resolution/
  - https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/
---

## Symptoms
Applications fail with `no such host`, `Name or service not known`, or `Temporary failure in name resolution`. Pods cannot reach Services by name (or external hosts), connections time out, and `nslookup kubernetes.default` from a debug pod returns SERVFAIL/NXDOMAIN or hangs.

## Root cause
Cluster DNS is unhealthy or misconfigured. Common causes: CoreDNS pods crashing, under-replicated, or rate-limited; an unhealthy upstream resolver in the Corefile `forward` block; a NetworkPolicy or node firewall blocking UDP/TCP 53 to kube-dns; or the classic `ndots:5` search-domain issue where short external names get expanded through every cluster search suffix, multiplying queries and causing slow lookups / spurious NXDOMAIN.

## Diagnosis
- `kubectl -n kube-system get pods -l k8s-app=kube-dns` — confirm CoreDNS is Running and Ready, not crash-looping.
- `kubectl -n kube-system logs -l k8s-app=kube-dns` for SERVFAIL/forward errors; run a `busybox` `nslookup` for both an internal (`kubernetes.default`) and external name.
- Inspect the CoreDNS Corefile (`kubectl -n kube-system get configmap coredns -o yaml`) and the pod's `/etc/resolv.conf` (`ndots`, search domains).

## Remediation
KubePilot classifies this as MEDIUM risk and requires approval because DNS is cluster-wide and changes have broad blast radius. If CoreDNS is unhealthy, `rollout restart deployment/coredns` and scale to at least two replicas; if a NetworkPolicy blocks port 53, allow egress to kube-dns; fix a bad upstream in the Corefile `forward` directive; and for the ndots problem, set `dnsConfig` with a lower `ndots` or use fully-qualified names for hot external lookups. Verify with an internal and external resolution probe.

## Prevention
Run CoreDNS with multiple replicas and a PodDisruptionBudget, enable node-local DNS cache to cut load and latency, keep NetworkPolicies allowing DNS egress, monitor CoreDNS error/latency metrics and SERVFAIL rate, and prefer FQDNs for frequent external lookups to sidestep ndots expansion.
