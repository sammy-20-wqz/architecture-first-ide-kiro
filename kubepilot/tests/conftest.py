import pytest

from kubepilot import colors


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    """Isolate state/audit/policy into a throwaway home; disable colour."""
    monkeypatch.setenv("KUBEPILOT_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("KUBEPILOT_API_URL", raising=False)
    monkeypatch.delenv("KUBEPILOT_USE_LLM", raising=False)
    monkeypatch.delenv("KUBEPILOT_SKILLS_DIR", raising=False)
    colors.set_enabled(False)
    yield
