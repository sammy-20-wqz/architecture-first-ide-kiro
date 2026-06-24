from kubepilot import rca
from kubepilot.models import Incident
from kubepilot.skills import SkillRegistry


def _oom_incident():
    return Incident(
        namespace="shop", kind="Pod", name="cart-7c5d-x2k9p", workload="cart",
        reason="OOMKilled", severity="high",
        spec_excerpt={"containers": [{"name": "cart", "resources": {"limits": {"memory": "256Mi"}}}]},
    )


def test_offline_diagnose_uses_matching_skill():
    reg = SkillRegistry.load()
    plan = rca.diagnose(_oom_incident(), reg, use_llm=False)
    assert plan.source == "skill"
    assert plan.skill == "oomkilled"
    assert plan.risk == "low" and plan.auto is True
    assert plan.commands, "skill should yield concrete commands"


def test_placeholders_are_filled():
    reg = SkillRegistry.load()
    plan = rca.diagnose(_oom_incident(), reg, use_llm=False)
    joined = " ".join(plan.commands)
    assert "{namespace}" not in joined and "{workload}" not in joined
    assert "shop" in joined          # namespace substituted
    assert "cart" in joined          # workload substituted
    assert "384Mi" in joined         # 256Mi * 1.5 bump computed


def test_memory_bump():
    inc = _oom_incident()
    assert rca.bumped_mem(inc) == "384Mi"


def test_unknown_reason_falls_back():
    reg = SkillRegistry.load()
    inc = Incident(namespace="x", kind="Pod", name="p", workload="p",
                   reason="TotallyUnknown", severity="low")
    plan = rca.diagnose(inc, reg, use_llm=False)
    assert plan.source == "fallback"
    assert plan.auto is False
