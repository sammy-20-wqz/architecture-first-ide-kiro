"""Applies a remediation Plan — for real (live), as a no-op preview (dry-run), or
as a narrated simulation (``--sim``).

Returns ``(ok, log_lines)``. The caller owns status transitions and audit
records so it can attach who approved the action.
"""

from __future__ import annotations

from . import cluster
from .models import Plan


def apply(
    plan: Plan,
    *,
    sim: bool,
    dry_run: bool,
    context: str | None = None,
) -> tuple[bool, list[str]]:
    if not plan.commands:
        return False, ["No commands to run for this plan."]

    if dry_run:
        return True, [f"DRY RUN — would execute: {c}" for c in plan.commands]

    if sim:
        log = [f"$ {c}" for c in plan.commands]
        log.append("[sim] commands accepted by the API server (simulated).")
        if plan.verify:
            log.append(f"[sim] verified: {plan.verify[0]}")
        return True, log

    # Live execution.
    log: list[str] = []
    ok = True
    for cmd in plan.commands:
        log.append(f"$ {cmd}")
        success, out = cluster.run_command(cmd, context=context)
        if out:
            log.append(out)
        if not success:
            ok = False
            log.append("command failed — aborting remaining steps")
            break
    if ok and plan.verify:
        log.append("— verifying —")
        for cmd in plan.verify:
            log.append(f"$ {cmd}")
            success, out = cluster.run_command(cmd, context=context, timeout=120)
            if out:
                log.append(out)
    return ok, log
