"""Incident state store.

Persists incidents (and their plans/status) to ``~/.kubepilot/incidents.json`` so
that ``scan`` -> ``incidents`` -> ``fix`` work across separate CLI invocations.
Keyed by incident id; re-scanning updates in place rather than duplicating.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import config
from .models import Incident


def _path() -> Path:
    return config.home_dir() / "incidents.json"


def _load_raw() -> dict[str, dict[str, Any]]:
    path = _path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def _save_raw(data: dict[str, dict[str, Any]]) -> None:
    _path().write_text(json.dumps(data, indent=2), encoding="utf-8")


def upsert(incident: Incident, plan: dict[str, Any] | None = None) -> None:
    data = _load_raw()
    existing = data.get(incident.id, {})
    record = incident.to_dict()
    # Preserve a previously stored plan / resolved status across re-scans.
    if plan is not None:
        record["plan"] = plan
    elif "plan" in existing:
        record["plan"] = existing["plan"]
    if existing.get("status") in ("resolved", "remediating") and incident.status == "open":
        record["status"] = existing["status"]
    data[incident.id] = record
    _save_raw(data)


def set_status(incident_id: str, status: str, **extra: Any) -> None:
    data = _load_raw()
    if incident_id in data:
        data[incident_id]["status"] = status
        data[incident_id].update(extra)
        _save_raw(data)


def set_plan(incident_id: str, plan: dict[str, Any]) -> None:
    data = _load_raw()
    if incident_id in data:
        data[incident_id]["plan"] = plan
        _save_raw(data)


def all_incidents() -> list[dict[str, Any]]:
    return list(_load_raw().values())


def get(incident_id: str) -> dict[str, Any] | None:
    return _load_raw().get(incident_id)


def find(prefix: str) -> dict[str, Any] | None:
    """Look up an incident by id prefix or by name substring."""
    data = _load_raw()
    if prefix in data:
        return data[prefix]
    for rec in data.values():
        if rec.get("id", "").startswith(prefix):
            return rec
    for rec in data.values():
        if prefix in rec.get("name", ""):
            return rec
    return None


def clear() -> None:
    p = _path()
    if p.is_file():
        p.unlink()
