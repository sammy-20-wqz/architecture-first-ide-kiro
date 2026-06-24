# KubePilot — Demo Script (recordable)

A tight, ~10-beat terminal walkthrough for screen-recording into a launch GIF.
Every command uses `--sim`, so it needs **no cluster, no API key** — it runs the
full loop against bundled broken-workload fixtures.

**Setup (off-camera):** install once and clear the screen.

```bash
pip install -e kubepilot
clear
```

Type each command, let the output land, then move on. Keep the terminal wide
enough that the tables don't wrap. Total runtime: about 60–75 seconds.

---

**Beat 1 — A cluster in trouble.**

```bash
kubepilot status --sim
```

Health is degraded (~83%), with open incidents, cost waste, and a security
finding. The audience sees a system that is clearly unhealthy — the hook.

**Beat 2 — Find out what's wrong.**

```bash
kubepilot scan --sim
```

One detection pass lists the incidents: an OOMKilled cart-api, a
CrashLoopBackOff checkout-api, plus cost/security findings. Each has a severity
and the offending workload.

**Beat 3 — Ask why.**

```bash
kubepilot diagnose INC-1042 --sim
```

The AI root-cause analysis for the OOMKilled incident: working set exceeded
`limits.memory`, exit 137, a steady overage rather than a leak — with a
confidence score. Not "pod is down," but *why*.

**Beat 4 — Show the playbook.**

```bash
kubepilot skills show oomkilled
```

The matching skill appears — a readable Markdown playbook with risk `low`,
`auto: true`, and the exact `kubectl set resources` command. The fix is a known,
auditable recipe, not a black box.

**Beat 5 — Preview the plan, change nothing.**

```bash
kubepilot plan INC-1042 --sim
```

The concrete remediation plan for this incident: the resolved command, the risk
class, and the policy verdict (low → auto-apply). Nothing is applied yet.

**Beat 6 — Run the loop and let it heal.**

```bash
kubepilot loop --sim --auto --once
```

The full loop runs. The OOMKilled incident auto-applies its low-risk fix and
flips to **resolved** before your eyes — while the CrashLoopBackOff incident is
diagnosed as a bad rollout, classified **medium risk**, and **pauses for
approval**. The split is the whole story: routine heals itself, risky waits.

**Beat 7 — A risky fix waits for a human.**

```bash
kubepilot incidents --sim
```

The list shows INC-1042 resolved (auto) and INC-1043 awaiting approval, with its
proposed rollback plan. This is the approve-only gate in action.

**Beat 8 — Approve it.**

```bash
kubepilot fix INC-1043 --sim --yes
```

The human approves the rollback. KubePilot rolls the deployment back to the last
good revision, verifies the rollout, and marks the incident resolved.

**Beat 9 — Show the receipts.**

```bash
kubepilot incidents --sim
```

Both incidents are now resolved — one auto, one human-approved — each with its
remediation and an audit entry. Nothing happened that isn't on the record.

**Beat 10 — Land on green.**

```bash
kubepilot status --sim
```

Health is back to ~100%, incidents cleared. The cluster that was on fire in Beat
1 is calm. End the recording here.

---

**The 10-second pitch to caption the GIF:** KubePilot watched a broken cluster,
diagnosed the root cause of each incident, auto-healed the low-risk one, and
waited for a human to approve the risky one — fully audited, no cluster required.
