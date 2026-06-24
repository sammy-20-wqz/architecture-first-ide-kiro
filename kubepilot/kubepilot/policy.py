"""RemediationPolicy — the approve-only safety gate.

The product promise: *engineers only approve actions; KubePilot runs the loop.*
The policy decides, per plan, whether a fix may auto-apply or must wait for a
human. Default posture: **approve-only + auto-apply low-risk**.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass

from . import config
from .models import Plan

_RISK_RANK = {"low": 1, "medium": 2, "high": 3}

AUTO = "auto"
APPROVE = "approve"


@dataclass
class RemediationPolicy:
    auto_remediate: bool = True
    # Highest risk class eligible for hands-off auto-remediation.
    auto_max_risk: str = "low"
    # Hard kill-switch: when True, nothing is ever applied automatically.
    require_approval_all: bool = False

    @classmethod
    def load(cls) -> "RemediationPolicy":
        pol = cls()
        path = config.home_dir() / "policy.toml"
        if path.is_file():
            try:
                data = tomllib.loads(path.read_text(encoding="utf-8"))
                pol.auto_remediate = bool(data.get("auto_remediate", pol.auto_remediate))
                pol.auto_max_risk = str(data.get("auto_max_risk", pol.auto_max_risk))
                pol.require_approval_all = bool(
                    data.get("require_approval_all", pol.require_approval_all)
                )
            except Exception:
                pass
        return pol

    def save(self) -> None:
        path = config.home_dir() / "policy.toml"
        lines = [
            "# KubePilot RemediationPolicy",
            f"auto_remediate = {str(self.auto_remediate).lower()}",
            f'auto_max_risk = "{self.auto_max_risk}"',
            f"require_approval_all = {str(self.require_approval_all).lower()}",
            "",
        ]
        path.write_text("\n".join(lines), encoding="utf-8")

    def decision(self, plan: Plan) -> str:
        """Return AUTO if the plan may auto-apply, else APPROVE."""
        if self.require_approval_all or not self.auto_remediate:
            return APPROVE
        if not plan.auto:
            return APPROVE
        if not plan.commands:
            return APPROVE
        plan_rank = _RISK_RANK.get(plan.risk, 3)
        max_rank = _RISK_RANK.get(self.auto_max_risk, 1)
        return AUTO if plan_rank <= max_rank else APPROVE

    def set_kv(self, key: str, value: str) -> None:
        key = key.strip()
        value = value.strip()
        if key == "auto_remediate":
            self.auto_remediate = value.lower() in ("1", "true", "yes", "on")
        elif key == "auto_max_risk":
            if value not in _RISK_RANK:
                raise ValueError("auto_max_risk must be one of: low, medium, high")
            self.auto_max_risk = value
        elif key == "require_approval_all":
            self.require_approval_all = value.lower() in ("1", "true", "yes", "on")
        else:
            raise ValueError(f"unknown policy key: {key}")
