# KubePilot — Launch Kit

Copy for Product Hunt, Show HN, and the launch tweet. KubePilot is an AI
Kubernetes SRE you run from the terminal: it watches a cluster, detects
incidents, finds the root cause with an LLM, maps each one to a remediation
skill, and either auto-applies the low-risk fix or asks a human to approve the
risky one.

---

## Taglines

1. **Your engineers approve the actions. KubePilot runs the rest of the Kubernetes loop.**
2. **The AI SRE that lives in your terminal — it finds the root cause and fixes it, or asks first.**
3. **Stop staring at Grafana at 2 a.m. KubePilot watches, diagnoses, and heals — under your policy.**

## One-sentence pitch

KubePilot is a terminal-first AI SRE that continuously watches your Kubernetes
cluster, diagnoses each incident's root cause with an LLM, and closes the loop —
auto-applying low-risk fixes and routing the risky ones to a human for approval,
fully dry-runnable and audited.

## Tweet (280 chars)

> Meet KubePilot: an AI SRE in your terminal. It watches your k8s cluster, finds
> the root cause of every incident with an LLM, auto-fixes the low-risk stuff,
> and asks you to approve the rest. Works with zero cluster (`--sim`) and zero
> API key. Open skills. `pip install kubepilot`

## The problem

It is 2 a.m. and an engineer is staring at Grafana with six tabs open, trying to
turn graphs into a root cause and a one-line fix. The same handful of failures,
over and over:

- **Pods crashing** — CrashLoopBackOff with no obvious cause
- **OOMKilled** — a memory limit set lower than the working set
- **Resource tuning** — guessing requests/limits, then re-guessing
- **HPA misconfiguration** — autoscaling that does not scale, or thrashes
- **Failed deploys** — a bad rollout that needs rolling back to the last good revision
- **Log analysis** — grepping pod logs to reconstruct what happened
- **Incident response** — manual triage, manual remediation, manual write-up
- **Cost** — over-provisioned workloads burning money nobody is watching
- **Security patching** — privileged pods and missing limits that linger for weeks

The knowledge to fix all of these exists. It is just locked in tribal memory and
scattered dashboards, and it always seems to be needed at the worst hour.

## The solution

KubePilot runs the loop a good SRE runs — continuously, and from the terminal.

1. **Watch** the cluster and take snapshots.
2. **Detect** incidents with pure-function detectors (CrashLoopBackOff,
   OOMKilled, ImagePullBackOff, bad rollouts, unschedulable pods, cost waste,
   security misconfig).
3. **Diagnose** the root cause with an LLM (OpenAI GPT via a control-plane
   service), with a deterministic offline fallback so it works with no key.
4. **Match a skill** — an open Markdown playbook that maps the incident to an
   exact remediation.
5. **Gate on policy** — low-risk fixes auto-apply; medium/high-risk fixes wait
   for explicit human approval in the CLI.
6. **Execute, verify, audit** — apply the fix, confirm recovery, log everything.

Everything is dry-runnable, every action is audited, and KubePilot acts through
least-privilege RBAC. Try the whole thing with `--sim` — no cluster required.

## How it's different

| | Root-cause diagnosis | Closes the loop (remediates) | Human-in-the-loop gate | Extensible playbooks | Offline / no-cluster mode |
| --- | --- | --- | --- | --- | --- |
| **KubePilot** | LLM + deterministic fallback | **Yes** — approve-only + auto-low-risk | **Yes** — risk-gated approvals in the CLI | **Yes** — open Markdown skills | **Yes** — `--sim`, no key needed |
| k8sgpt | LLM diagnosis | No — diagnosis only | n/a | Limited | No |
| Robusta | Rule/runbook driven | Partial — automation rules | Limited | Playbooks (YAML, code) | No |
| Komodor | Heuristics + timelines | Partial — guided/manual | Manual mostly | No | No |
| Prometheus + Grafana + Argo | No (you read graphs) | No — you write/trigger it | n/a | n/a | No |

The short version: k8sgpt tells you what's wrong but stops there; Robusta and
Komodor help you act but lean on hosted platforms and pre-wired automation;
Prometheus/Grafana/Argo are the dashboards and the deploy tool, not the SRE.
KubePilot is the only one that **closes the loop with an approve-only gate**,
ships **open Markdown skills anyone can extend**, and **runs fully offline in
`--sim`** so you can evaluate it in 60 seconds with no cluster and no API key.

## Show HN draft

**Title:** Show HN: KubePilot – an AI SRE in your terminal that diagnoses and fixes k8s incidents

**First comment:**

> I kept doing the same thing at 2 a.m.: open Grafana, describe a pod, read
> logs, realize the memory limit was below the working set, and apply a one-line
> fix I already knew. KubePilot automates that loop. It watches a cluster,
> detects incidents (CrashLoopBackOff, OOMKilled, ImagePullBackOff, bad
> rollouts, unschedulable pods, cost waste, security misconfig), asks an LLM for
> the root cause, matches the incident to a remediation "skill" (a Markdown
> playbook with the exact kubectl commands), and then either auto-applies it if
> it's low-risk or waits for me to approve it if it isn't.
>
> What's actually working today: the detectors, the diagnosis path (OpenAI GPT
> through a small control-plane service, with a deterministic offline engine when
> there's no API key), skill matching, the policy gate, dry-run, and the audit
> log. You can run the whole loop with `--sim` against bundled broken-workload
> fixtures — no cluster, no key — which is the fastest way to see what it does:
> `pip install -e kubepilot && kubepilot demo`.
>
> What's still rough / roadmap: the live-cluster apply path is least-privilege
> RBAC but I've only exercised it on kind and small clusters; the skills library
> is small and I want more contributed playbooks; HPA/VPA remediation is
> shallow; and there's no hosted control plane — you run it yourself. The skills
> are plain Markdown with YAML frontmatter precisely so you can read exactly what
> it would run before it runs, and override it.
>
> Design choices I'd push back on myself: the core is stdlib-only on purpose
> (easy to install, easy to audit), and the LLM never runs commands directly —
> it only produces a diagnosis; the action always comes from a skill that a human
> can read. Curious what people think about the approve-only-plus-auto-low-risk
> autonomy model vs. fully manual or fully autonomous. Happy to answer anything.

## Product Hunt

**Tagline:** Your AI Kubernetes SRE — in the terminal. It diagnoses and fixes, or asks first.

**Description:**

KubePilot is an AI SRE you run from your terminal. It continuously watches your
Kubernetes cluster, detects incidents, and uses an LLM to find each one's root
cause — then maps it to an open remediation playbook and closes the loop:
low-risk fixes auto-apply under your policy, risky ones wait for your approval.
Everything is dry-runnable and fully audited, and it runs through least-privilege
RBAC. Try the entire loop with `--sim` — no cluster, no API key, 60 seconds.

**Feature bullets:**

- **Closed-loop, not just diagnosis** — detect → diagnose → plan → gate → fix → verify, end to end.
- **Approve-only + auto-low-risk** — boring fixes heal themselves; judgement calls come to you.
- **Open Markdown skills** — every remediation is a playbook you can read, audit, and extend.
- **Offline & sim mode** — deterministic fallback means no OpenAI key needed; `--sim` needs no cluster.
- **Safe by design** — dry-run anything, full audit log, least-privilege RBAC, policy-controlled.

## FAQ

**Is it safe?**
The autonomy model is approve-only with auto-apply limited to low-risk fixes
(memory bumps, rolling restarts, default limits, cost rightsizing). Anything that
changes behaviour — rollbacks, image changes, privilege drops, relieving node
pressure — requires explicit human approval in the CLI. Every action is
dry-runnable, runs through least-privilege RBAC, and lands in an audit log. The
risk threshold and the auto-remediation toggle are controlled by a
RemediationPolicy you set.

**What if the AI is wrong?**
The LLM only produces a *diagnosis* — it never runs commands. The action always
comes from a skill (a Markdown playbook with the exact kubectl commands), which
you can read before it runs and `--dry-run` to preview. Low-risk skills are the
only ones that auto-apply, every skill ships a verify step that confirms recovery
and a rollback step if it doesn't, and a bad diagnosis on a risky incident still
stops at the approval gate.

**Does it need my cluster credentials?**
For a real cluster, it uses your existing kubectl context and acts through
scoped, least-privilege RBAC — never cluster-admin. To evaluate it, you need no
credentials at all: `--sim` runs the full loop against bundled fixtures.

**Does it work without an OpenAI key?**
Yes. Diagnosis goes through a control-plane service that uses OpenAI GPT when a
key is configured and a deterministic offline engine when it isn't. The loop,
the skills, and the demo all work with no key.

**How do I add a fix it doesn't know?**
Drop a new Markdown file in `skills/`. The YAML frontmatter declares which
incident reasons it handles, its risk class, whether it may auto-apply, and the
remediate/verify/rollback commands; the body documents the root cause and
remediation. KubePilot matches it by reason on the next pass. Browse the library
with `kubepilot skills list`.
