"""Configuration + state directory resolution.

Config precedence (low -> high): defaults < ~/.kubepilot/config.toml < env vars.
Everything is optional: with no config KubePilot runs fully offline against the
deterministic skills engine.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


def home_dir() -> Path:
    override = os.environ.get("KUBEPILOT_HOME")
    base = Path(override) if override else Path.home() / ".kubepilot"
    base.mkdir(parents=True, exist_ok=True)
    return base


def skills_dir() -> Path:
    """Resolve the skills library directory.

    1. ``KUBEPILOT_SKILLS_DIR`` env override
    2. the repo-root ``skills/`` folder (monorepo layout)
    3. ``~/.kubepilot/skills``
    """
    env = os.environ.get("KUBEPILOT_SKILLS_DIR")
    if env:
        return Path(env)
    repo_skills = Path(__file__).resolve().parents[2] / "skills"
    if repo_skills.is_dir():
        return repo_skills
    # Packaged wheel: skills are force-included alongside the package.
    bundled = Path(__file__).resolve().parent / "_skills"
    if bundled.is_dir():
        return bundled
    return home_dir() / "skills"


@dataclass
class Config:
    api_url: str = ""
    api_key: str = ""
    tenant_id: str = "default"
    model: str = ""
    use_llm: bool = False

    @classmethod
    def load(cls) -> "Config":
        cfg = cls()
        toml_path = home_dir() / "config.toml"
        if toml_path.is_file():
            try:
                data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
                cfg.api_url = str(data.get("api_url", cfg.api_url))
                cfg.api_key = str(data.get("api_key", cfg.api_key))
                cfg.tenant_id = str(data.get("tenant_id", cfg.tenant_id))
                cfg.model = str(data.get("model", cfg.model))
                cfg.use_llm = bool(data.get("use_llm", cfg.use_llm))
            except Exception:
                pass
        cfg.api_url = os.environ.get("KUBEPILOT_API_URL", cfg.api_url)
        cfg.api_key = os.environ.get("KUBEPILOT_API_KEY", cfg.api_key)
        cfg.tenant_id = os.environ.get("KUBEPILOT_TENANT", cfg.tenant_id)
        cfg.model = os.environ.get("KUBEPILOT_MODEL", cfg.model)
        if os.environ.get("KUBEPILOT_USE_LLM"):
            cfg.use_llm = os.environ["KUBEPILOT_USE_LLM"].lower() in ("1", "true", "yes")
        # Having an API URL configured implies the LLM path is desired.
        if cfg.api_url and not os.environ.get("KUBEPILOT_USE_LLM"):
            cfg.use_llm = True
        return cfg

    def redacted_key(self) -> str:
        if len(self.api_key) > 8:
            return f"{self.api_key[:4]}...{self.api_key[-4:]}"
        return "****" if self.api_key else "(unset)"
