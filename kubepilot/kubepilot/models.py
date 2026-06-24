"""Shared dataclasses passed between detect -> diagnose -> plan -> remediate."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, asdict
from typing import Any

# Incident lifecycle
OPEN = "open"
DIAGNOSED = "diagnosed"
AWAITING_APPROVAL = "awaiting_approval"
REMEDIATING = "remediating"
RESOLVED = "resolved"
FAILED = "failed"


@dataclass
class Incident:
    namespace: str
    kind: str
    name: str
    workload: str
    reason: str
    severity: str
    message: str = ""
    container_statuses: list[dict[str, Any]] = field(default_factory=list)
    spec_excerpt: dict[str, Any] = field(default_factory=dict)
    status: str = OPEN
    id: str = ""

    def __post_init__(self) -> None:
        if not self.id:
            raw = f"{self.namespace}/{self.kind}/{self.name}/{self.reason}"
            self.id = hashlib.sha1(raw.encode()).hexdigest()[:10]

    @property
    def target(self) -> str:
        return f"{self.namespace}/{self.kind}/{self.name}"

    @classmethod
    def from_context(cls, ctx: dict[str, Any]) -> "Incident":
        return cls(
            namespace=ctx.get("namespace", "default"),
            kind=ctx.get("kind", "Pod"),
            name=ctx.get("name", "unknown"),
            workload=ctx.get("workload") or ctx.get("name", "unknown"),
            reason=ctx.get("reason", "Unknown"),
            severity=ctx.get("severity", "medium"),
            message=ctx.get("message", ""),
            container_statuses=ctx.get("container_statuses", []) or [],
            spec_excerpt=ctx.get("spec_excerpt", {}) or {},
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Plan:
    """A remediation plan: the matched skill resolved against a concrete incident."""

    skill: str
    action: str
    summary: str
    root_cause: str
    risk: str            # low | medium | high
    auto: bool           # skill is eligible for auto-remediation
    commands: list[str] = field(default_factory=list)
    verify: list[str] = field(default_factory=list)
    rollback: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    confidence: float = 0.75
    source: str = "skill"  # skill | llm | fallback

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Snapshot:
    pods_total: int = 0
    pods_healthy: int = 0
    monthly_cost_usd: float = 0.0
    monthly_waste_usd: float = 0.0
    security_findings: int = 0

    @property
    def health_score(self) -> float:
        if self.pods_total == 0:
            return 100.0
        return 100.0 * self.pods_healthy / self.pods_total

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["health_score"] = round(self.health_score, 1)
        return d
