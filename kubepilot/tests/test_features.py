from kubepilot import detectors, state
from kubepilot.cli import main


# ── HPA detector ─────────────────────────────────────────────────────────────
def test_hpa_cannot_read_metrics():
    hpa = {"metadata": {"name": "fe", "namespace": "web"},
           "spec": {"scaleTargetRef": {"name": "fe"}, "minReplicas": 2, "maxReplicas": 10},
           "status": {"conditions": [{"type": "ScalingActive", "status": "False",
                                      "reason": "FailedGetResourceMetric"}]}}
    out = detectors.scan_hpa(hpa)
    assert out and out[0]["reason"] == "HPAMisconfigured"
    assert out[0]["workload"] == "fe"


def test_hpa_min_greater_than_max():
    hpa = {"metadata": {"name": "x", "namespace": "y"},
           "spec": {"minReplicas": 5, "maxReplicas": 2}, "status": {}}
    assert detectors.scan_hpa(hpa)[0]["reason"] == "HPAMisconfigured"


def test_hpa_healthy_is_silent():
    hpa = {"metadata": {"name": "x", "namespace": "y"},
           "spec": {"minReplicas": 1, "maxReplicas": 5},
           "status": {"conditions": [{"type": "ScalingActive", "status": "True"}]}}
    assert detectors.scan_hpa(hpa) == []


def test_sim_surfaces_hpa_and_configerror():
    assert main(["scan", "--sim"]) == 0
    reasons = {i["reason"] for i in state.all_incidents()}
    assert "HPAMisconfigured" in reasons
    assert "CreateContainerConfigError" in reasons


# ── CI gate ──────────────────────────────────────────────────────────────────
def test_check_fails_on_high(capsys):
    assert main(["check", "--sim", "--fail-on", "high"]) == 1
    assert "check failed" in capsys.readouterr().out


def test_check_critical_still_fails(capsys):
    # the sim has a CrashLoopBackOff (critical)
    assert main(["check", "--sim", "--fail-on", "critical"]) == 1
    capsys.readouterr()


# ── init ─────────────────────────────────────────────────────────────────────
def test_init_scaffolds_config_and_policy(capsys):
    from kubepilot import config
    assert main(["init"]) == 0
    assert "initialised" in capsys.readouterr().out
    assert (config.home_dir() / "config.toml").exists()
    assert (config.home_dir() / "policy.toml").exists()


# ── audit ────────────────────────────────────────────────────────────────────
def test_audit_records_remediations(capsys):
    main(["fix", "--sim", "--yes"])
    capsys.readouterr()
    assert main(["audit"]) == 0
    assert "REMEDIATE" in capsys.readouterr().out


# ── rollback ─────────────────────────────────────────────────────────────────
def test_rollback_reverts_and_reopens(capsys):
    main(["fix", "--sim", "--yes", "--auto"])
    capsys.readouterr()
    rec = next((i for i in state.all_incidents() if i.get("plan", {}).get("rollback")), None)
    assert rec is not None, "expected a remediated incident with rollback steps"
    assert main(["rollback", "--sim", rec["id"], "--yes"]) == 0
    assert "rolled back" in capsys.readouterr().out
    assert state.get(rec["id"])["status"] == "open"


def test_rollback_unknown_incident_errors(capsys):
    assert main(["rollback", "--sim", "nonexistent-id", "--yes"]) == 1
