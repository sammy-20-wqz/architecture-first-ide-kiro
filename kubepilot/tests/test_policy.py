from kubepilot.models import Plan
from kubepilot.policy import APPROVE, AUTO, RemediationPolicy


def _plan(risk, auto, commands=("kubectl get po",)):
    return Plan(skill="s", action="a", summary="", root_cause="", risk=risk,
                auto=auto, commands=list(commands))


def test_low_risk_auto_eligible_auto_applies():
    pol = RemediationPolicy()  # defaults: auto_remediate, auto_max_risk=low
    assert pol.decision(_plan("low", True)) == AUTO


def test_medium_and_high_require_approval_by_default():
    pol = RemediationPolicy()
    assert pol.decision(_plan("medium", False)) == APPROVE
    assert pol.decision(_plan("high", False)) == APPROVE
    # even if a low-risk-classed plan is not auto-eligible, it needs approval
    assert pol.decision(_plan("low", False)) == APPROVE


def test_raising_threshold_allows_medium():
    pol = RemediationPolicy(auto_max_risk="medium")
    assert pol.decision(_plan("medium", True)) == AUTO
    assert pol.decision(_plan("high", True)) == APPROVE


def test_kill_switch_blocks_everything():
    pol = RemediationPolicy(require_approval_all=True)
    assert pol.decision(_plan("low", True)) == APPROVE


def test_no_commands_never_auto():
    pol = RemediationPolicy()
    assert pol.decision(_plan("low", True, commands=())) == APPROVE


def test_set_kv_validates():
    pol = RemediationPolicy()
    pol.set_kv("auto_max_risk", "high")
    assert pol.auto_max_risk == "high"
    pol.set_kv("auto_remediate", "false")
    assert pol.auto_remediate is False
    try:
        pol.set_kv("auto_max_risk", "bogus")
        assert False, "expected ValueError"
    except ValueError:
        pass
