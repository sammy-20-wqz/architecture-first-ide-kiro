from kubepilot import skills

SAMPLE = '''---
name: demo-skill
title: "Demo — a test skill"
reasons: [OOMKilled, ErrImagePull]
severity: high
risk: low
auto: true
summary: "Bump the memory limit"
action: bump-memory-limit
commands:
  - kubectl -n {namespace} set resources deployment/{workload} --limits=memory={new_limit}
verify:
  - kubectl -n {namespace} rollout status deployment/{workload}
rollback:
  - kubectl -n {namespace} rollout undo deployment/{workload}
references:
  - https://kubernetes.io/docs/
---

## Symptoms
Pod restarts.

## Root cause
The container exceeded its memory limit and was OOM-killed.

## Remediation
Raise the limit.
'''


def test_parse_frontmatter_forms():
    fm, body = skills.split_skill(SAMPLE)
    assert fm["name"] == "demo-skill"
    assert fm["title"] == "Demo — a test skill"
    assert fm["reasons"] == ["OOMKilled", "ErrImagePull"]
    assert fm["auto"] is True            # bool coercion
    assert fm["risk"] == "low"
    assert isinstance(fm["commands"], list) and len(fm["commands"]) == 1
    assert "## Root cause" in body


def test_skill_from_text(tmp_path):
    p = tmp_path / "demo-skill.md"
    p.write_text(SAMPLE, encoding="utf-8")
    sk = skills.Skill.from_file(p)
    assert sk is not None
    assert sk.reasons == ["OOMKilled", "ErrImagePull"]
    assert sk.auto is True
    assert "OOM-killed" in sk.root_cause          # extracted from body section


def test_registry_loads_real_library():
    reg = skills.SkillRegistry.load()
    assert len(reg) >= 10, "expected the bundled skills library to load"
    oom = reg.for_reason("OOMKilled")
    assert oom is not None
    assert oom.risk == "low" and oom.auto is True
    # multi-reason skills index under each reason
    assert reg.for_reason("ErrImagePull") is not None
    assert reg.for_reason("ImagePullBackOff") is not None
