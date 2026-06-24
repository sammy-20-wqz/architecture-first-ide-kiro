from kubepilot import state
from kubepilot.cli import main


def test_status_sim(capsys):
    assert main(["status", "--sim"]) == 0
    out = capsys.readouterr().out
    assert "Cluster Status" in out
    assert "Active incidents" in out  # the sim fixtures are broken on purpose


def test_scan_then_incidents(capsys):
    assert main(["scan", "--sim"]) == 0
    assert "Detected" in capsys.readouterr().out
    assert main(["incidents"]) == 0
    assert state.all_incidents(), "scan should persist incidents to state"


def test_diagnose_sim_json(capsys):
    assert main(["diagnose", "--sim", "--json"]) == 0
    import json
    data = json.loads(capsys.readouterr().out)
    assert isinstance(data, list) and data
    assert all("plan" in row for row in data)


def test_loop_once_auto_heals_low_risk(capsys):
    assert main(["loop", "--sim", "--auto", "--once"]) == 0
    out = capsys.readouterr().out
    assert "autonomous loop" in out
    # the OOMKilled fixture is low-risk -> should auto-heal
    assert "auto-healed" in out
    resolved = [i for i in state.all_incidents() if i.get("status") == "resolved"]
    assert resolved, "at least one low-risk incident should auto-resolve"
    # a critical CrashLoopBackOff must NOT auto-resolve (awaits approval)
    awaiting = [i for i in state.all_incidents() if i.get("status") == "awaiting_approval"]
    assert awaiting, "risky incidents must wait for human approval"


def test_fix_yes_resolves(capsys):
    assert main(["fix", "--sim", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "remediated" in out


def test_skills_list_and_show(capsys):
    assert main(["skills", "list"]) == 0
    assert "skills library" in capsys.readouterr().out
    assert main(["skills", "show", "oomkilled"]) == 0
    assert "OOMKilled" in capsys.readouterr().out


def test_policy_show_and_set(capsys):
    assert main(["policy", "show"]) == 0
    assert "RemediationPolicy" in capsys.readouterr().out
    assert main(["policy", "set", "auto_max_risk=medium"]) == 0
    assert main(["config"]) == 0


def test_demo_runs(capsys):
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "KubePilot demo" in out
