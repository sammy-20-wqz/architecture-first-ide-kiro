from kubepilot import detectors


def _cs(**kw):
    return {"name": "app", "restartCount": 0, "state": {}, "lastState": {}, **kw}


def test_oomkilled_detected():
    pod = {
        "metadata": {"name": "cart-7c5d-x2k9p", "namespace": "shop"},
        "spec": {"containers": [{"name": "cart", "resources": {"limits": {"memory": "256Mi"}}}]},
        "status": {"phase": "Running", "containerStatuses": [
            _cs(lastState={"terminated": {"reason": "OOMKilled", "exitCode": 137}}, restartCount=4)
        ]},
    }
    found = detectors.scan_pod(pod)
    reasons = {i["reason"] for i in found}
    assert "OOMKilled" in reasons
    inc = next(i for i in found if i["reason"] == "OOMKilled")
    assert inc["severity"] == "high"
    assert inc["workload"] == "cart"  # hash suffix stripped


def test_crashloop_and_imagepull():
    crash = {"metadata": {"name": "a-1-2", "namespace": "x"},
             "spec": {"containers": [{"name": "a"}]},
             "status": {"containerStatuses": [_cs(state={"waiting": {"reason": "CrashLoopBackOff"}})]}}
    pull = {"metadata": {"name": "b-1-2", "namespace": "x"},
            "spec": {"containers": [{"name": "b"}]},
            "status": {"containerStatuses": [_cs(state={"waiting": {"reason": "ImagePullBackOff"}})]}}
    assert detectors.scan_pod(crash)[0]["reason"] == "CrashLoopBackOff"
    assert detectors.scan_pod(pull)[0]["reason"] == "ImagePullBackOff"


def test_unschedulable():
    pod = {"metadata": {"name": "p-1-2", "namespace": "x"}, "spec": {"containers": [{"name": "p"}]},
           "status": {"phase": "Pending",
                      "conditions": [{"reason": "Unschedulable", "message": "no nodes"}]}}
    assert any(i["reason"] == "Unschedulable" for i in detectors.scan_pod(pod))


def test_missing_limits_and_privileged():
    pod = {"metadata": {"name": "c-1-2", "namespace": "x"},
           "spec": {"containers": [{"name": "c", "securityContext": {"privileged": True}}]},
           "status": {"phase": "Running", "containerStatuses": []}}
    reasons = {i["reason"] for i in detectors.scan_pod(pod)}
    assert "MissingLimits" in reasons
    assert "PrivilegedPod" in reasons


def test_stuck_rollout():
    dep = {"metadata": {"name": "web", "namespace": "x"}, "spec": {"template": {"spec": {}}},
           "status": {"conditions": [{"type": "Progressing", "reason": "ProgressDeadlineExceeded"}]}}
    out = detectors.scan_deployment_rollout(dep)
    assert out and out[0]["reason"] == "StuckRollout" and out[0]["kind"] == "Deployment"
