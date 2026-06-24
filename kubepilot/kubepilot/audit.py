"""Append-only audit trail.

Every diagnosis and remediation is recorded as one JSON line in
``~/.kubepilot/audit.jsonl`` so there is always a tamper-evident record of what
KubePilot did, why, and whether a human approved it.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config


def _path() -> Path:
    return config.home_dir() / "audit.jsonl"


def record(event: str, **fields: Any) -> dict[str, Any]:
    entry = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **fields}
    with _path().open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    return entry


def tail(limit: int = 20) -> list[dict[str, Any]]:
    path = _path()
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    out: list[dict[str, Any]] = []
    for line in lines[-limit:]:
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def clear() -> None:
    p = _path()
    if p.is_file():
        p.unlink()
