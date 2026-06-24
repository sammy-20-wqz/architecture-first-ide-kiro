# KubePilot

**An AI Kubernetes SRE that lives in your terminal.** It watches your cluster,
detects incidents, finds the root cause with an LLM, maps each one to a
remediation skill, and either auto-applies the low-risk fix or asks you to
approve the risky one.

> Your engineers approve the actions. KubePilot runs the rest of the Kubernetes loop.

```console
$ kubepilot loop --sim --auto
KubePilot loop · sim fixtures · auto-apply: low-risk · policy: risk<=low
────────────────────────────────────────────────────────────────────────
[watch]    snapshot taken — 6 workloads, 2 unhealthy
[detect]   2 incidents
           INC-1042  OOMKilled         payments/cart-api        high
           INC-1043  CrashLoopBackOff  payments/checkout-api    high

[INC-1042] OOMKilled · payments/cart-api
  diagnose  container working set (212Mi) exceeded limits.memory (128Mi);
            kernel OOM-killer reaped it (exit 137). Steady overage, not a leak.
            root-cause confidence 0.91  (gpt · control-plane)
  plan      skill: oomkilled → bump-memory-limit
            kubectl -n payments set resources deploy/cart-api \
              --limits=memory=192Mi --requests=memory=160Mi
  policy    risk=low → AUTO-APPLY
  apply     ✓ resources patched
  verify    ✓ rollout complete · 1/1 ready · no OOM in 30s
  audit     logged remediation REM-2087 (auto)
  → resolved

[INC-1043] CrashLoopBackOff · payments/checkout-api
  diagnose  bad rollout: revision 7 image checkout:v2.3.1 exits 1 on boot
            (missing DB_DSN env). Previous revision 6 was healthy.
            root-cause confidence 0.88  (gpt · control-plane)
  plan      skill: crashloopbackoff → restart-and-inspect
            kubectl -n payments rollout undo deploy/checkout-api --to-revision=6
  policy    risk=medium → APPROVAL REQUIRED
  ⏸ waiting for approval — run:  kubepilot fix INC-1043

1 auto-healed · 1 awaiting approval · health 83% → 92%
```

> *Illustrative formatting. Run `kubepilot demo` for the real, runnable end-to-end output (no cluster or API key required).*

---

## Why KubePilot

It is 2 a.m. The pager goes off. You open three Grafana tabs, tail logs in a
fourth, `kubectl describe` a pod, and try to remember which dashboard shows
restart counts. Twenty minutes later you find it: the memory limit was 128Mi
and the working set is 212Mi. The fix is one line. You knew that ten minutes ago.

KubePilot does the staring for you. It watches continuously, detects the
incident the moment it happens, explains the root cause in plain English, and
shows you the exact one-line fix — already applied if it is low-risk, or queued
for your approval if it is not. The boring incidents heal themselves. The
judgement calls come to you with the analysis already done.

## Install

From inside this monorepo (editable, recommended while developing):

```bash
pip install -e kubepilot
```

The published package (when available):

```bash
pipx install kubepilot      # isolated, recommended for a CLI
# or
pip install kubepilot
```

KubePilot's core is **stdlib-only** — no required third-party Python packages.
It reaches a cluster through your existing `kubectl` config when one is present,
and needs nothing at all to run in `--sim` mode.

## Quickstart

Try it with no cluster and no API key:

```bash
kubepilot demo            # scripted end-to-end run against bundled fixtures
```

Then drive the loop yourself against the same fixtures:

```bash
kubepilot --sim loop      # detect → diagnose → plan → gate → apply/approve → verify
```

When you are ready, point it at a real cluster (drops `--sim`):

```bash
kubepilot status                       # current context
kubepilot --namespace payments scan    # one detection pass, scoped to a namespace
```

## Commands

| Command | What it does |
| --- | --- |
| `kubepilot status` | Cluster health, cost waste, security findings, open incidents |
| `kubepilot scan` | Run one detection pass; list the incidents found |
| `kubepilot diagnose [INCIDENT]` | AI root-cause analysis for one or all open incidents |
| `kubepilot plan [INCIDENT]` | Show the remediation plan from the matching skill — without applying |
| `kubepilot fix [INCIDENT] [--auto] [--yes] [--dry-run]` | Approve and execute a remediation |
| `kubepilot loop [--once] [--auto] [--interval N]` | The full autonomous loop: detect → diagnose → plan → (auto low-risk \| request approval) → execute → verify |
| `kubepilot watch [--interval N]` | Live dashboard-in-terminal of cluster health + incidents |
| `kubepilot incidents` | List recent incidents and their remediations |
| `kubepilot audit [--limit N]` | View the append-only remediation audit trail |
| `kubepilot rollback INCIDENT [--yes] [--dry-run]` | Revert a remediation using its skill's rollback steps |
| `kubepilot init [--force]` | Scaffold `~/.kubepilot/config.toml` + `policy.toml` |
| `kubepilot check [--fail-on low\|medium\|high\|critical]` | CI gate — exit non-zero if incidents at/above the threshold exist |
| `kubepilot skills [list \| show NAME]` | Browse the remediation skills library |
| `kubepilot policy [show \| set KEY=VALUE]` | View or edit the RemediationPolicy (risk threshold, auto-remediation toggle) |
| `kubepilot config` | Show the resolved configuration |
| `kubepilot demo` | Run a scripted end-to-end demo against bundled broken-workload fixtures (no cluster) |

**Global flags** (work on any command):

| Flag | Effect |
| --- | --- |
| `--sim` | Use bundled fixtures instead of a real cluster — instant, offline, no creds |
| `--namespace NS` | Scope the operation to a namespace |
| `--context CTX` | Use a specific kubeconfig context |
| `--json` | Emit machine-readable JSON instead of the human view |

`fix` flags: `--auto` execute without the interactive prompt (subject to policy),
`--yes` skip the confirmation, `--dry-run` print what would run and touch nothing.
`loop` flags: `--once` a single pass then exit, `--auto` auto-apply low-risk
fixes, `--interval N` seconds between passes in continuous mode.

## Skills

A **skill** is a remediation playbook written as a Markdown file with YAML
frontmatter. The frontmatter declares which incident reasons it handles, its
risk class, whether it may auto-apply, and the exact `kubectl` commands to
remediate, verify, and roll back. The prose body documents symptoms, root
cause, diagnosis, remediation, and prevention.

Skills are how KubePilot turns a diagnosis into an action: each detected
incident is matched to a skill by its `reason`, and the skill's risk class is
what the policy gate evaluates. They are open files — read them, audit them,
and extend them. The library lives in [`../skills/`](../skills/); start with
[`../skills/README.md`](../skills/README.md).

Browse them from the CLI:

```bash
kubepilot skills list
kubepilot skills show oomkilled
```

**Add your own** by dropping a new `.md` file in `skills/`. A minimal skill:

```markdown
---
name: imagepull-bad-tag
title: "ImagePullBackOff — tag does not exist in the registry"
reasons: [ImagePullBackOff, ErrImagePull]
severity: high
risk: medium          # medium/high → approval required
auto: false
summary: "Roll the deployment back to the last image that pulled cleanly."
action: rollback-deployment
commands:
  - kubectl -n {namespace} rollout undo deployment/{workload}
verify:
  - kubectl -n {namespace} rollout status deployment/{workload} --timeout=120s
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/concepts/containers/images/
---

## Symptoms
...

## Root cause
...

## Remediation
...
```

Set `risk: low` and `auto: true` only for fixes that are safe to apply
unattended (a memory bump, a rolling restart, default resource limits, cost
rightsizing). Anything that changes behaviour — a rollback, an image swap, a
privilege drop, relieving node pressure — should be `medium`/`high` with
`auto: false` so it routes to a human.

## Autonomy & safety

KubePilot's autonomy model is **approve-only with auto-apply for low-risk**:

- **Low-risk fixes auto-apply** under the active `RemediationPolicy` — bump a
  memory limit after OOMKilled, rolling restart, set default resource limits,
  rightsize for cost.
- **Medium- and high-risk fixes require explicit human approval** in the CLI —
  rolling back a deployment, changing an image reference, dropping privileges,
  relieving node pressure. KubePilot does the diagnosis and stages the plan; you
  type `kubepilot fix INC-…` to execute it.

Guardrails:

- **RemediationPolicy** — the risk threshold and the auto-remediation toggle.
  View and change it with `kubepilot policy show` / `kubepilot policy set`.
- **Dry-run everything** — `kubepilot fix … --dry-run` prints the exact commands
  and changes nothing. `--sim` makes the whole loop side-effect-free.
- **Full audit log** — every detection, diagnosis, plan, approval, and applied
  command is recorded, whether auto or human-approved. `kubepilot incidents`
  surfaces it.
- **Least-privilege** — KubePilot acts through scoped RBAC: it gets only the
  verbs the skills it runs actually need, never cluster-admin.

## How it works

```
   ┌───────┐   ┌────────┐   ┌──────────────┐   ┌────────────┐
   │ watch │──▶│ detect │──▶│ diagnose(LLM)│──▶│ match skill│
   └───────┘   └────────┘   └──────────────┘   └─────┬──────┘
       ▲                                             │
       │                                             ▼
       │                                      ┌─────────────┐
       │                                      │ policy gate  │
       │                                      └──┬───────┬──┘
       │                              risk<=low  │       │ risk>low
       │                                  auto   ▼       ▼ approve
       │                               ┌────────────┐ ┌──────────────┐
       │                               │   apply    │ │ await human  │
       │                               └─────┬──────┘ └──────┬───────┘
       │                                     │               │
       │                                     ▼               ▼
       │                                  ┌────────┐    ┌────────┐
       └──────────────────────────────── │ verify │───▶│ audit  │
                                          └────────┘    └────────┘
```

`watch` takes a cluster snapshot. `detect` runs pure-function detectors over it
and emits incidents. `diagnose` asks the LLM (OpenAI GPT, via the control-plane
service) for a root cause — falling back to a deterministic engine when no key
is set. `match skill` keys the incident's reason to a playbook. The **policy
gate** routes by risk: low-risk auto-applies, everything else waits for your
approval. `apply` runs the skill's commands, `verify` confirms the workload
recovered, `audit` records it — and the loop watches again.

## Configuration

KubePilot resolves configuration from environment variables and
`~/.kubepilot/config.toml`. The LLM is never called directly — diagnosis goes
through the control-plane service, so the OpenAI key lives there, not in your
shell.

| Variable | Purpose |
| --- | --- |
| `KUBEPILOT_API_URL` | Base URL of the control-plane service (default `http://localhost:8000`) |
| `KUBEPILOT_CONFIG` | Override the config file path (default `~/.kubepilot/config.toml`) |
| `KUBEPILOT_NAMESPACE` | Default namespace when `--namespace` is not given |
| `KUBEPILOT_CONTEXT` | Default kubeconfig context |

OpenAI is configured **on the control plane**, not in the CLI — set
`OPENAI_API_KEY` (and optionally `OPENAI_MODEL`) in the control-plane
environment. With no key, the control plane uses its deterministic offline
engine and KubePilot still diagnoses and remediates — the demo runs identically.

`~/.kubepilot/config.toml`:

```toml
[api]
url = "http://localhost:8000"

[defaults]
namespace = "default"
context   = ""

[policy]
# Mirrors the active RemediationPolicy; `kubepilot policy set` edits it.
auto_remediation   = true
max_auto_risk      = "low"    # low | medium | high
verify_timeout_sec = 120
```

Inspect the resolved configuration any time with `kubepilot config`.
