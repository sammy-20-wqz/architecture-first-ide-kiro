"""KubePilot command-line interface.

    kubepilot status | scan | diagnose | plan | fix | loop | watch
             | incidents | skills | policy | config | demo

Global flags (accepted in any position): --sim, -n/--namespace, --context, --json
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, replace
from typing import Any

from . import __version__, audit, cluster, colors, config as cfgmod, rca, state
from .config import Config
from .models import Incident, Plan
from .policy import APPROVE, AUTO, RemediationPolicy
from .remediator import apply as apply_plan
from .skills import SkillRegistry

GLOBAL_FLAGS = {"--sim", "--json"}
GLOBAL_VALUE_FLAGS = {"-n", "--namespace", "--context"}

_SEV_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}

_CONFIG_TEMPLATE = """\
# KubePilot configuration  (~/.kubepilot/config.toml)
# Everything here is optional — with no config KubePilot runs fully offline
# against the deterministic skills engine.

# Point at a DevForge control plane to enable GPT-powered root-cause analysis.
# api_url = "http://localhost:8000"
# api_key = ""
tenant_id = "default"

# Force the LLM path on/off (defaults on when api_url is set).
# use_llm = false
"""


# ── runtime context ──────────────────────────────────────────────────────────
@dataclass
class Ctx:
    sim: bool = False
    json_out: bool = False
    namespace: str | None = None
    context: str | None = None
    cfg: Config = None  # type: ignore[assignment]
    registry: SkillRegistry = None  # type: ignore[assignment]
    policy: RemediationPolicy = None  # type: ignore[assignment]


def _emit_json(obj: Any) -> None:
    import json

    print(json.dumps(obj, indent=2, default=str))


# ── helpers ──────────────────────────────────────────────────────────────────
def _diagnose(ctx: Ctx, inc: Incident) -> Plan:
    return rca.diagnose(
        inc,
        ctx.registry,
        use_llm=ctx.cfg.use_llm,
        api_url=ctx.cfg.api_url,
        api_key=ctx.cfg.api_key,
        tenant=ctx.cfg.tenant_id,
    )


def _print_incident_line(inc: Incident, plan: Plan | None = None) -> None:
    dot = colors.severity(inc.severity, "●")
    head = f"  {dot} [{colors.severity(inc.severity)}] {inc.namespace}/{inc.name}"
    head += f"  {colors.dim(inc.reason)}  ({colors.dim(inc.id)})"
    print(head)
    if plan:
        gate = colors.risk(plan.risk, f"{plan.risk} risk")
        print(f"      → {colors.cyan(plan.action)}  ·  {gate}  ·  {plan.summary}")


def _print_plan(inc: Incident, plan: Plan) -> None:
    print(colors.bold(f"\n  {inc.reason} — {inc.namespace}/{inc.name}  ({inc.id})"))
    print(f"  {colors.dim('skill')}      {plan.skill}  ({plan.source})")
    print(f"  {colors.dim('risk')}       {colors.risk(plan.risk)}   "
          f"confidence {plan.confidence * 100:.0f}%   auto-eligible: {plan.auto}")
    print(f"  {colors.dim('summary')}    {plan.summary}")
    print(f"  {colors.dim('root cause')} {plan.root_cause}")
    if plan.commands:
        print(f"  {colors.dim('remediation')}")
        for c in plan.commands:
            print(f"      {colors.green('$ ' + c)}")
    if plan.verify:
        print(f"  {colors.dim('verify')}")
        for c in plan.verify:
            print(f"      {colors.dim('$ ' + c)}")


def _open_incidents(ctx: Ctx) -> list[Incident]:
    incidents, _ = cluster.scan(ctx.sim, ctx.namespace, ctx.context)
    for inc in incidents:
        state.upsert(inc)
    return incidents


def _select(ctx: Ctx, selector: str | None) -> list[Incident]:
    incidents = _open_incidents(ctx)
    if not selector:
        return incidents
    matches = [i for i in incidents if i.id.startswith(selector) or selector in i.name
               or i.reason.lower() == selector.lower()]
    return matches


# ── command handlers ─────────────────────────────────────────────────────────
def cmd_status(ctx: Ctx, args: argparse.Namespace) -> int:
    incidents, snap = cluster.scan(ctx.sim, ctx.namespace, ctx.context)
    for inc in incidents:
        state.upsert(inc)
    open_now = [i for i in state.all_incidents() if i.get("status") != "resolved"]

    if ctx.json_out:
        _emit_json({"snapshot": snap.to_dict(), "incidents": open_now})
        return 0

    mode = colors.dim("[sim]") if ctx.sim else colors.dim("[live]")
    print(colors.bold(f"🛰  KubePilot — Cluster Status  {mode}"))
    print(f"   Health:   {colors.health(snap.health_score)}  "
          f"({snap.pods_healthy}/{snap.pods_total} pods healthy)")
    print(f"   Cost:     ${snap.monthly_cost_usd:,.0f}/mo   "
          f"(${snap.monthly_waste_usd:,.0f} waste detected)")
    print(f"   Security: {snap.security_findings} "
          f"finding{'' if snap.security_findings == 1 else 's'}")
    resolved = sum(1 for i in state.all_incidents() if i.get("status") == "resolved")
    print(f"   Incidents: {len(state.all_incidents())} total · "
          f"{colors.yellow(str(len(open_now)))} open · {colors.green(str(resolved))} resolved")

    if not open_now:
        print(colors.green("\n   ✓ No active incidents — cluster healthy."))
        return 0
    print(colors.bold("\n   Active incidents:"))
    for rec in open_now[:15]:
        inc = Incident(**{k: rec[k] for k in (
            "namespace", "kind", "name", "workload", "reason", "severity",
            "message", "container_statuses", "spec_excerpt", "status", "id")
            if k in rec})
        plan = Plan(**rec["plan"]) if rec.get("plan") else None
        _print_incident_line(inc, plan)
    return 0


def cmd_scan(ctx: Ctx, args: argparse.Namespace) -> int:
    incidents = _open_incidents(ctx)
    if ctx.json_out:
        _emit_json([i.to_dict() for i in incidents])
        return 0
    if not incidents:
        print(colors.green("✓ Scan complete — no incidents detected."))
        return 0
    print(colors.bold(f"Detected {len(incidents)} incident(s):"))
    for inc in incidents:
        _print_incident_line(inc)
    print(colors.dim("\nNext: kubepilot diagnose   ·   kubepilot loop --auto"))
    return 0


def cmd_diagnose(ctx: Ctx, args: argparse.Namespace) -> int:
    incidents = _select(ctx, args.incident)
    if not incidents:
        print(colors.yellow("No matching incidents."))
        return 0
    results = []
    for inc in incidents:
        plan = _diagnose(ctx, inc)
        state.upsert(inc, plan.to_dict())
        audit.record("diagnose", incident=inc.id, reason=inc.reason,
                     skill=plan.skill, risk=plan.risk, source=plan.source)
        results.append((inc, plan))
    if ctx.json_out:
        _emit_json([{"incident": i.to_dict(), "plan": p.to_dict()} for i, p in results])
        return 0
    for inc, plan in results:
        _print_plan(inc, plan)
    return 0


def cmd_plan(ctx: Ctx, args: argparse.Namespace) -> int:
    incidents = _select(ctx, args.incident)
    if not incidents:
        print(colors.yellow("No matching incidents."))
        return 0
    for inc in incidents:
        plan = _diagnose(ctx, inc)
        state.upsert(inc, plan.to_dict())
        if ctx.json_out:
            _emit_json({"incident": inc.to_dict(), "plan": plan.to_dict()})
        else:
            _print_plan(inc, plan)
            decision = ctx.policy.decision(plan)
            tag = (colors.green("auto-apply (low risk)") if decision == AUTO
                   else colors.yellow("requires approval"))
            print(f"  {colors.dim('policy')}     {tag}")
    return 0


def _remediate(ctx: Ctx, inc: Incident, plan: Plan, *, approved_by: str,
               dry_run: bool) -> bool:
    ok, log = apply_plan(plan, sim=ctx.sim, dry_run=dry_run, context=ctx.context)
    for line in log:
        print(f"      {line}")
    if dry_run:
        return True
    new_status = "resolved" if ok else "failed"
    state.set_status(inc.id, new_status)
    audit.record("remediate", incident=inc.id, reason=inc.reason, skill=plan.skill,
                 action=plan.action, risk=plan.risk, approved_by=approved_by,
                 result=new_status, commands=plan.commands)
    return ok


def cmd_fix(ctx: Ctx, args: argparse.Namespace) -> int:
    incidents = _select(ctx, args.incident)
    if not incidents:
        print(colors.yellow("No matching incidents."))
        return 0
    for inc in incidents:
        plan = _diagnose(ctx, inc)
        state.upsert(inc, plan.to_dict())
        _print_plan(inc, plan)
        decision = ctx.policy.decision(plan)

        if args.dry_run:
            print(colors.dim("\n  -- dry run --"))
            _remediate(ctx, inc, plan, approved_by="dry-run", dry_run=True)
            continue

        approved_by = "human"
        if decision == AUTO and args.auto:
            print(colors.green("\n  ✓ low-risk — auto-applying under policy"))
            approved_by = "policy:auto"
        elif args.yes:
            print(colors.cyan("\n  ✓ approved (--yes)"))
        elif not sys.stdin.isatty():
            print(colors.yellow("\n  ⏸ requires approval — re-run with --yes "
                                "(non-interactive shell)."))
            state.set_status(inc.id, "awaiting_approval")
            continue
        else:
            ans = input(colors.bold("\n  Apply this remediation? [y/N] ")).strip().lower()
            if ans not in ("y", "yes"):
                print(colors.dim("  skipped."))
                state.set_status(inc.id, "awaiting_approval")
                continue

        ok = _remediate(ctx, inc, plan, approved_by=approved_by, dry_run=False)
        print(colors.green("  ✓ remediated.") if ok else colors.red("  ✗ remediation failed."))
    return 0


def _loop_pass(ctx: Ctx, auto: bool) -> dict[str, int]:
    incidents = _open_incidents(ctx)
    counts = {"auto": 0, "awaiting": 0, "resolved_already": 0}
    for inc in incidents:
        rec = state.get(inc.id)
        if rec and rec.get("status") == "resolved":
            counts["resolved_already"] += 1
            continue
        plan = _diagnose(ctx, inc)
        state.upsert(inc, plan.to_dict())
        decision = ctx.policy.decision(plan)
        _print_incident_line(inc, plan)
        if decision == AUTO and auto:
            print(colors.green("      ↳ auto-remediating (low risk, policy-approved)…"))
            ok = _remediate(ctx, inc, plan, approved_by="policy:auto", dry_run=False)
            print(colors.green("      ✓ healed") if ok else colors.red("      ✗ failed"))
            counts["auto"] += 1
        else:
            reason = "needs approval" if decision == APPROVE else "preview only (no --auto)"
            print(colors.yellow(f"      ⏸ awaiting human approval — {reason}"))
            state.set_status(inc.id, "awaiting_approval")
            counts["awaiting"] += 1
    return counts


def cmd_loop(ctx: Ctx, args: argparse.Namespace) -> int:
    header = colors.bold("🛰  KubePilot autonomous loop")
    mode = "auto-remediate low-risk" if args.auto else "preview (read-only)"
    while True:
        print(f"\n{header}  ·  {colors.dim(mode)}")
        counts = _loop_pass(ctx, args.auto)
        print(colors.dim(f"\n  pass complete — {counts['auto']} auto-healed, "
                         f"{counts['awaiting']} awaiting approval, "
                         f"{counts['resolved_already']} already resolved"))
        if counts["awaiting"]:
            print(colors.dim("  approve with:  kubepilot fix <id> --yes"))
        if args.once:
            return 0
        try:
            time.sleep(args.interval)
        except KeyboardInterrupt:
            print(colors.dim("\nstopped."))
            return 0


def cmd_watch(ctx: Ctx, args: argparse.Namespace) -> int:
    print(colors.dim(f"Watching every {args.interval}s (Ctrl+C to stop)…"))
    try:
        while True:
            sys.stdout.write("\x1b[2J\x1b[H")
            cmd_status(ctx, args)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print(colors.dim("\nstopped."))
        return 0


def cmd_incidents(ctx: Ctx, args: argparse.Namespace) -> int:
    records = state.all_incidents()[: args.limit]
    if ctx.json_out:
        _emit_json(records)
        return 0
    if not records:
        print(colors.green("No incidents recorded. Run: kubepilot scan"))
        return 0
    for rec in records:
        status = rec.get("status", "open")
        scolor = (colors.green if status == "resolved"
                  else colors.yellow if status == "awaiting_approval"
                  else colors.red)
        print(f"\n{colors.bold(rec.get('reason', '?'))} "
              f"[{colors.severity(rec.get('severity', 'medium'))}] "
              f"{rec.get('namespace')}/{rec.get('name')}  ({rec.get('id')})")
        print(f"   status: {scolor(status)}")
        plan = rec.get("plan")
        if plan:
            print(f"   fix:    {colors.cyan(plan.get('action', '?'))} "
                  f"({plan.get('risk')} risk) — {plan.get('summary', '')}")
    return 0


def cmd_skills(ctx: Ctx, args: argparse.Namespace) -> int:
    if args.skill_action == "show":
        skill = ctx.registry.get(args.name)
        if not skill:
            print(colors.red(f"No skill named '{args.name}'."))
            return 1
        if ctx.json_out:
            _emit_json({k: getattr(skill, k) for k in (
                "name", "title", "reasons", "severity", "risk", "auto",
                "summary", "action", "commands", "verify", "rollback", "references")})
            return 0
        print(colors.bold(f"\n{skill.title}"))
        print(f"  {colors.dim('name')}     {skill.name}")
        print(f"  {colors.dim('handles')}  {', '.join(skill.reasons)}")
        print(f"  {colors.dim('risk')}     {colors.risk(skill.risk)}   "
              f"auto: {skill.auto}   severity: {colors.severity(skill.severity)}")
        print(f"  {colors.dim('action')}   {skill.action}")
        print(f"\n{skill.body.strip()}")
        return 0

    # list
    if ctx.json_out:
        _emit_json([{"name": s.name, "reasons": s.reasons, "risk": s.risk,
                     "auto": s.auto, "severity": s.severity} for s in ctx.registry.skills])
        return 0
    if not len(ctx.registry):
        print(colors.yellow(f"No skills found in {ctx.registry and 'skills dir'}. "
                            "Set KUBEPILOT_SKILLS_DIR."))
        return 0
    print(colors.bold(f"KubePilot skills library ({len(ctx.registry)} skills)\n"))
    print(f"  {'SKILL':<24}{'RISK':<8}{'AUTO':<6}REASONS")
    for s in ctx.registry.skills:
        auto = colors.green("yes") if s.auto else colors.dim("no ")
        print(f"  {s.name:<24}{colors.risk(s.risk):<8}{auto:<6}{colors.dim(', '.join(s.reasons))}")
    print(colors.dim("\n  kubepilot skills show <name>   ·   add your own in ./skills/*.md"))
    return 0


def cmd_policy(ctx: Ctx, args: argparse.Namespace) -> int:
    pol = ctx.policy
    if args.policy_action == "set":
        try:
            key, value = args.kv.split("=", 1)
            pol.set_kv(key, value)
            pol.save()
        except ValueError as exc:
            print(colors.red(f"error: {exc}"))
            return 1
        print(colors.green(f"policy updated: {args.kv}"))
    if ctx.json_out:
        _emit_json({"auto_remediate": pol.auto_remediate, "auto_max_risk": pol.auto_max_risk,
                    "require_approval_all": pol.require_approval_all})
        return 0
    print(colors.bold("RemediationPolicy"))
    print(f"  auto_remediate        {pol.auto_remediate}")
    print(f"  auto_max_risk         {colors.risk(pol.auto_max_risk)}")
    print(f"  require_approval_all   {pol.require_approval_all}")
    print(colors.dim("\n  Fixes at or below auto_max_risk auto-apply; everything else "
                     "waits for human approval."))
    print(colors.dim("  set:  kubepilot policy set auto_max_risk=medium"))
    return 0


def cmd_config(ctx: Ctx, args: argparse.Namespace) -> int:
    from . import config as cfgmod

    cfg = ctx.cfg
    if ctx.json_out:
        _emit_json({"api_url": cfg.api_url, "tenant_id": cfg.tenant_id, "model": cfg.model,
                    "use_llm": cfg.use_llm, "skills_dir": str(cfgmod.skills_dir()),
                    "home": str(cfgmod.home_dir())})
        return 0
    print(colors.bold("KubePilot configuration"))
    print(f"  mode        {'LLM (control-plane)' if cfg.use_llm and cfg.api_url else 'offline (skills engine)'}")
    print(f"  api_url     {cfg.api_url or colors.dim('(unset — offline)')}")
    print(f"  tenant_id   {cfg.tenant_id}")
    print(f"  api_key     {cfg.redacted_key()}")
    print(f"  model       {cfg.model or colors.dim('(control-plane default)')}")
    print(f"  skills_dir  {cfgmod.skills_dir()}")
    print(f"  home        {cfgmod.home_dir()}")
    return 0


def cmd_audit(ctx: Ctx, args: argparse.Namespace) -> int:
    entries = audit.tail(args.limit)
    if ctx.json_out:
        _emit_json(entries)
        return 0
    if not entries:
        print(colors.green("Audit trail is empty — actions are recorded as KubePilot acts."))
        return 0
    print(colors.bold(f"Audit trail — last {len(entries)} event(s)  "
                      f"{colors.dim(str(cfgmod.home_dir() / 'audit.jsonl'))}"))
    for e in entries:
        ts = e.get("ts", "")[:19].replace("T", " ")
        event = e.get("event", "?")
        ecolor = {"remediate": colors.green, "rollback": colors.yellow,
                  "diagnose": colors.cyan}.get(event, lambda s: s)
        if event == "diagnose":
            detail = f"{e.get('reason', '')} → skill:{e.get('skill', '')} ({e.get('source', '')})"
        elif event == "remediate":
            detail = (f"{e.get('action', '')} [{e.get('risk', '')}] "
                      f"by {e.get('approved_by', '')} → {e.get('result', '')}")
        elif event == "rollback":
            detail = f"{e.get('action', '')} reverted by {e.get('approved_by', '')} → {e.get('result', '')}"
        else:
            detail = ""
        print(f"  {colors.dim(ts)}  {ecolor(event.upper().ljust(10))}  "
              f"{colors.dim((e.get('incident', '') or '').ljust(10))}  {detail}")
    return 0


def cmd_rollback(ctx: Ctx, args: argparse.Namespace) -> int:
    rec = state.find(args.incident)
    if not rec:
        print(colors.red(f"No incident matching '{args.incident}'. Run: kubepilot incidents"))
        return 1
    plan_d = rec.get("plan")
    if not plan_d:
        print(colors.yellow("That incident has no remediation plan yet. Run: kubepilot diagnose"))
        return 1
    plan = Plan(**plan_d)
    if not plan.rollback:
        print(colors.yellow(f"Skill '{plan.skill}' defines no rollback steps."))
        return 1

    target = f"{rec.get('namespace')}/{rec.get('name')}"
    print(colors.bold(f"\n  Rollback — {plan.skill} on {target}  ({rec.get('id')})"))
    for c in plan.rollback:
        print(f"      {colors.yellow('$ ' + c)}")
    rb = replace(plan, commands=plan.rollback, verify=[])

    if args.dry_run:
        _, log = apply_plan(rb, sim=ctx.sim, dry_run=True, context=ctx.context)
        for line in log:
            print(f"      {line}")
        return 0
    if not args.yes:
        if not sys.stdin.isatty():
            print(colors.yellow("\n  rollback requires --yes in a non-interactive shell."))
            return 1
        if input(colors.bold("\n  Execute rollback? [y/N] ")).strip().lower() not in ("y", "yes"):
            print(colors.dim("  cancelled."))
            return 0

    ok, log = apply_plan(rb, sim=ctx.sim, dry_run=False, context=ctx.context)
    for line in log:
        print(f"      {line}")
    state.set_status(rec["id"], "open")
    audit.record("rollback", incident=rec["id"], reason=rec.get("reason"), skill=plan.skill,
                 action=plan.action, approved_by="human", result="ok" if ok else "failed",
                 commands=plan.rollback)
    print(colors.green("  ✓ rolled back.") if ok else colors.red("  ✗ rollback failed."))
    return 0 if ok else 1


def cmd_init(ctx: Ctx, args: argparse.Namespace) -> int:
    home = cfgmod.home_dir()
    cfg_path, pol_path = home / "config.toml", home / "policy.toml"
    created: list = []
    if not cfg_path.exists() or args.force:
        cfg_path.write_text(_CONFIG_TEMPLATE, encoding="utf-8")
        created.append(cfg_path)
    if not pol_path.exists() or args.force:
        RemediationPolicy().save()
        created.append(pol_path)
    print(colors.bold("KubePilot initialised."))
    print(f"  home        {home}")
    print(f"  config      {cfg_path}  {colors.green('(created)') if cfg_path in created else colors.dim('(exists)')}")
    print(f"  policy      {pol_path}  {colors.green('(created)') if pol_path in created else colors.dim('(exists)')}")
    print(f"  skills      {cfgmod.skills_dir()}")
    print(colors.dim("\n  Point config.toml at a control plane for GPT-powered RCA, or stay "
                     "offline.\n  Try:  kubepilot demo"))
    return 0


def cmd_check(ctx: Ctx, args: argparse.Namespace) -> int:
    """CI gate — exit non-zero when incidents at/above --fail-on are present."""
    incidents, snap = cluster.scan(ctx.sim, ctx.namespace, ctx.context)
    threshold = _SEV_RANK.get(args.fail_on, 3)
    failing = [i for i in incidents if _SEV_RANK.get(i.severity, 2) >= threshold]
    if ctx.json_out:
        _emit_json({"total": len(incidents), "fail_on": args.fail_on, "failing": len(failing),
                    "health": snap.health_score, "incidents": [i.to_dict() for i in failing]})
        return 1 if failing else 0
    if not incidents:
        print(colors.green("✓ check passed — no incidents detected."))
        return 0
    print(f"Detected {len(incidents)} incident(s); {len(failing)} at or above "
          f"'{args.fail_on}' (health {snap.health_score:.0f}%).")
    for i in failing:
        _print_incident_line(i)
    if failing:
        print(colors.red(f"\n✗ check failed — {len(failing)} incident(s) >= {args.fail_on}."))
        return 1
    print(colors.green(f"\n✓ check passed — nothing >= {args.fail_on}."))
    return 0


def cmd_demo(ctx: Ctx, args: argparse.Namespace) -> int:
    ctx.sim = True
    state.clear()
    audit.clear()
    print(colors.bold("━━━ KubePilot demo (simulated cluster, no creds needed) ━━━\n"))
    print(colors.dim("1) A cluster with several broken workloads:\n"))
    cmd_status(ctx, args)
    time.sleep(0.4)
    print(colors.dim("\n2) Running the autonomous loop — low-risk fixes auto-heal, "
                     "risky ones wait for you:\n"))
    loop_args = argparse.Namespace(auto=True, once=True, interval=5)
    cmd_loop(ctx, loop_args)
    time.sleep(0.4)
    print(colors.dim("\n3) Final state — engineers only had to approve the risky few:\n"))
    cmd_status(ctx, args)
    print(colors.dim("\n   Full audit trail:  kubepilot incidents   ·   "
                     "approve remaining:  kubepilot fix <id> --yes"))
    return 0


# ── argv parsing ─────────────────────────────────────────────────────────────
def _extract_globals(argv: list[str]) -> tuple[dict[str, Any], list[str]]:
    g: dict[str, Any] = {"sim": False, "json": False, "namespace": None, "context": None}
    rest: list[str] = []
    it = iter(argv)
    for a in it:
        if a == "--sim":
            g["sim"] = True
        elif a == "--json":
            g["json"] = True
        elif a in ("-n", "--namespace"):
            g["namespace"] = next(it, None)
        elif a.startswith("--namespace="):
            g["namespace"] = a.split("=", 1)[1]
        elif a == "--context":
            g["context"] = next(it, None)
        elif a.startswith("--context="):
            g["context"] = a.split("=", 1)[1]
        else:
            rest.append(a)
    return g, rest


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kubepilot",
        description="An AI Kubernetes SRE in your terminal. Engineers approve; "
                    "KubePilot runs the loop.",
        epilog="Global flags (any position): --sim  -n/--namespace NS  --context CTX  --json",
    )
    p.add_argument("--version", action="version", version=f"kubepilot {__version__}")
    sub = p.add_subparsers(dest="command", metavar="<command>")

    sub.add_parser("status", help="cluster health, cost, security, open incidents")
    sub.add_parser("scan", help="run one detection pass")

    d = sub.add_parser("diagnose", help="AI root-cause analysis for incidents")
    d.add_argument("incident", nargs="?", help="incident id/name (default: all)")

    pl = sub.add_parser("plan", help="show the remediation plan without applying")
    pl.add_argument("incident", nargs="?", help="incident id/name (default: all)")

    f = sub.add_parser("fix", help="approve & execute a remediation")
    f.add_argument("incident", nargs="?", help="incident id/name (default: all)")
    f.add_argument("--auto", action="store_true", help="auto-apply if policy allows (low risk)")
    f.add_argument("--yes", action="store_true", help="skip the approval prompt")
    f.add_argument("--dry-run", action="store_true", help="show commands; change nothing")

    lp = sub.add_parser("loop", help="autonomous loop: detect→diagnose→plan→(auto|approve)→verify")
    lp.add_argument("--auto", action="store_true", help="auto-apply low-risk fixes")
    lp.add_argument("--once", action="store_true", help="single pass then exit")
    lp.add_argument("--interval", type=int, default=15, help="seconds between passes (default 15)")

    w = sub.add_parser("watch", help="live terminal dashboard")
    w.add_argument("--interval", type=int, default=5, help="refresh seconds (default 5)")

    inc = sub.add_parser("incidents", help="list recent incidents + remediations")
    inc.add_argument("--limit", type=int, default=20)

    au = sub.add_parser("audit", help="view the remediation audit trail")
    au.add_argument("--limit", type=int, default=20)

    rb = sub.add_parser("rollback", help="revert a remediation via its skill's rollback steps")
    rb.add_argument("incident", help="incident id/name")
    rb.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    rb.add_argument("--dry-run", action="store_true", help="show rollback commands; change nothing")

    ini = sub.add_parser("init", help="scaffold ~/.kubepilot config + policy")
    ini.add_argument("--force", action="store_true", help="overwrite existing files")

    ck = sub.add_parser("check", help="CI gate: exit non-zero on incidents at/above --fail-on")
    ck.add_argument("--fail-on", choices=["low", "medium", "high", "critical"], default="high")

    sk = sub.add_parser("skills", help="browse the remediation skills library")
    sksub = sk.add_subparsers(dest="skill_action")
    sksub.add_parser("list", help="list all skills")
    sksh = sksub.add_parser("show", help="show one skill")
    sksh.add_argument("name", help="skill name")

    po = sub.add_parser("policy", help="view/edit the RemediationPolicy")
    posub = po.add_subparsers(dest="policy_action")
    posub.add_parser("show", help="show current policy")
    post = posub.add_parser("set", help="set KEY=VALUE")
    post.add_argument("kv", metavar="KEY=VALUE")

    sub.add_parser("config", help="show configuration")
    sub.add_parser("demo", help="scripted end-to-end demo (no cluster needed)")
    return p


_HANDLERS = {
    "status": cmd_status, "scan": cmd_scan, "diagnose": cmd_diagnose, "plan": cmd_plan,
    "fix": cmd_fix, "loop": cmd_loop, "watch": cmd_watch, "incidents": cmd_incidents,
    "audit": cmd_audit, "rollback": cmd_rollback, "init": cmd_init, "check": cmd_check,
    "skills": cmd_skills, "policy": cmd_policy, "config": cmd_config, "demo": cmd_demo,
}


def main(argv: list[str] | None = None) -> int:
    # Windows consoles default to cp1252; make Unicode output safe everywhere.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass

    argv = list(sys.argv[1:] if argv is None else argv)
    globals_, rest = _extract_globals(argv)
    parser = build_parser()
    args = parser.parse_args(rest)

    if not args.command:
        parser.print_help()
        return 0

    # default sub-actions
    if args.command == "skills" and not getattr(args, "skill_action", None):
        args.skill_action = "list"
    if args.command == "policy" and not getattr(args, "policy_action", None):
        args.policy_action = "show"

    ctx = Ctx(
        sim=globals_["sim"],
        json_out=globals_["json"],
        namespace=globals_["namespace"],
        context=globals_["context"],
        cfg=Config.load(),
        registry=SkillRegistry.load(),
        policy=RemediationPolicy.load(),
    )
    if ctx.json_out:
        colors.set_enabled(False)

    try:
        return _HANDLERS[args.command](ctx, args)
    except cluster.ClusterError as exc:
        print(colors.red(f"cluster error: {exc}"), file=sys.stderr)
        print(colors.dim("tip: run with --sim to use the bundled demo cluster."), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
