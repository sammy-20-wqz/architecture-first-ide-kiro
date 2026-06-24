# KubePilot Skills Library

A **skill** is a remediation playbook for one class of Kubernetes incident. Each skill is a single
Markdown file with a YAML frontmatter block (the machine-readable contract the KubePilot engine
parses) followed by a human-readable body. When a detector emits an incident `reason`, KubePilot
matches it to the skill whose `reasons` list contains that reason, then uses the frontmatter to
decide whether to apply the fix automatically or request human approval.

## Frontmatter schema

The frontmatter is read by a deliberately simple parser. Every skill MUST declare these 12 keys,
**in this exact order**:

| Key | Form | Meaning |
| --- | --- | --- |
| `name` | scalar | kebab-case id; MUST equal the filename without `.md`. |
| `title` | quoted scalar | Human-readable title. |
| `reasons` | inline list | Detector reason strings this skill handles, e.g. `[OOMKilled]`. |
| `severity` | scalar | `critical` \| `high` \| `medium` \| `low`. |
| `risk` | scalar | `low` \| `medium` \| `high` — drives auto vs. approve. |
| `auto` | scalar | `true` \| `false` — eligible for auto-remediation. |
| `summary` | quoted scalar | One line describing the fix. |
| `action` | scalar | Short kebab action id, e.g. `bump-memory-limit`. |
| `commands` | block list | Templated `kubectl` commands that apply the fix. |
| `verify` | block list | Commands that confirm the fix worked. |
| `rollback` | block list | Commands that undo the fix. |
| `references` | block list | Official kubernetes.io (or relevant) doc URLs. |

### Allowed value forms

The parser supports only three shapes — no nested maps, no folded (`>`) or literal (`|`) blocks:

- **Scalar on one line:** `risk: low`
- **Inline list:** `reasons: [OOMKilled, ErrImagePull]`
- **Block list** (each item on its own line, indented two spaces, prefixed with `- `):

  ```yaml
  commands:
    - kubectl -n {namespace} set resources deployment/{workload} --limits=memory={new_limit}
    - kubectl -n {namespace} rollout restart deployment/{workload}
  ```

Any string containing a `:` or other special characters MUST be wrapped in double quotes, e.g.
`summary: "Increase memory limit by 50%"`.

The frontmatter is delimited by `---` on its own line at the very top of the file and a closing
`---`. After the closing delimiter, the body has exactly these H2 sections:
`## Symptoms`, `## Root cause`, `## Diagnosis`, `## Remediation`, `## Prevention`.

## Placeholder conventions

Commands, verify, and rollback steps use literal templated placeholders that the engine substitutes
at remediation time. Leave them literal in the skill file:

| Placeholder | Substituted with |
| --- | --- |
| `{namespace}` | The incident's namespace. |
| `{workload}` | The Deployment/StatefulSet/DaemonSet name (or node name for node-scoped skills). |
| `{pod}` | The affected pod name. |
| `{container}` | The affected container name. |
| `{new_limit}` | A computed resource limit (e.g. memory/CPU ceiling). |
| `{new_value}` | A computed value (request, replica count, port, image ref, etc.). |

## Autonomy and risk model

KubePilot runs under an **approve-only + auto-low-risk** policy:

- A skill is auto-applied **only** when `risk: low` **and** `auto: true`. These are reversible,
  low-blast-radius fixes (rolling restarts, bumping a memory limit, setting default requests,
  rightsizing down) where the rollback step is cheap and safe.
- **Everything else requires human approval** before KubePilot acts — any `medium`/`high` risk, or
  any skill with `auto: false`. These touch security posture, discard in-flight changes, move live
  workloads, or depend on judgement/environment-specific values that cannot be inferred safely.

`severity` describes how urgent the incident is; `risk` describes how dangerous the *fix* is. A
critical incident can still have a non-auto fix (e.g. CrashLoopBackOff), and a low-severity issue
can be safely automated (e.g. MissingLimits). The two are independent.

## Adding your own skill

1. Create `E:\Forge\skills\<name>.md` where `<name>` is kebab-case and matches the `name` key.
2. Copy the 12-key frontmatter block above, keeping the keys in order and respecting the three
   allowed value forms.
3. Set `reasons` to the detector reason string(s) your skill handles, pick `severity`/`risk`/`auto`
   honestly against the autonomy model (default to `auto: false` unless the fix is truly low-risk
   and reversible), and write templated `commands`/`verify`/`rollback` using only the placeholders
   above.
4. Add the five H2 body sections with accurate, specific Kubernetes guidance.
5. Add a row to the table below.

## Skill catalog

| Skill | Reasons | Severity | Risk | Auto |
| --- | --- | --- | --- | --- |
| oomkilled | OOMKilled | high | low | true |
| crashloopbackoff | CrashLoopBackOff | critical | medium | false |
| imagepullbackoff | ImagePullBackOff, ErrImagePull | high | medium | false |
| high-restarts | HighRestarts | high | low | true |
| missing-resource-limits | MissingLimits | low | low | true |
| overprovisioned | OverProvisioned | low | low | true |
| privileged-pod | PrivilegedPod | high | high | false |
| probe-failure | ProbeFailure | medium | medium | false |
| stuck-rollout | StuckRollout | high | medium | false |
| unschedulable-pod | Unschedulable | medium | high | false |
| hpa-misconfiguration | HPAMisconfigured | medium | medium | false |
| config-error | CreateContainerConfigError | high | medium | false |
| node-pressure | NodePressure, DiskPressure, MemoryPressure | high | high | false |
| dns-failure | DNSFailure | medium | medium | false |
