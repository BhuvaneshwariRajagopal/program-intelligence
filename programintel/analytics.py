"""Transparent, rule-based analytics. Every number can be traced to the inputs.

These are heuristics, not trained models: the point of the prototype is the pipeline
and the decision support, and a production version would calibrate them on real history.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import date, timedelta
from .model import DONE, DependencyRisk, OwnerLoad, Program, ProgramMetrics, WorkItem

CAPACITY_PER_OWNER_14D = 20.0   # story points one person can deliver in two weeks (assumption)
AMBER_AT, RED_AT = 35, 60       # risk score thresholds


def _clip(x: float) -> float:
    return max(0.0, min(1.0, x))


def find_dependency_risks(items: list[WorkItem], as_of: date) -> list[DependencyRisk]:
    by_key = {i.key: i for i in items}
    risks = []
    for it in items:
        if it.status == DONE:
            continue
        for k in it.depends_on:
            t = by_key.get(k)
            if t is None or t.status == DONE:
                continue
            if t.due and t.due < as_of:
                risks.append(DependencyRisk(it, t, "overdue", (as_of - t.due).days))
            elif t.blocked:
                risks.append(DependencyRisk(it, t, "blocked", 0))
    return sorted(risks, key=lambda r: (-r.days_late, r.dependent.key))


def owner_loads(items: list[WorkItem], as_of: date) -> list[OwnerLoad]:
    horizon = as_of + timedelta(days=14)
    pts: dict[str, float] = defaultdict(float)
    progs: dict[str, set[str]] = defaultdict(set)
    for i in items:
        if i.status != DONE and i.owner != "Unassigned" and (i.due is None or i.due <= horizon):
            pts[i.owner] += i.points
            progs[i.owner].add(i.program_id)
    loads = [OwnerLoad(o, p, CAPACITY_PER_OWNER_14D, sorted(progs[o])) for o, p in pts.items()]
    return sorted(loads, key=lambda l: -l.utilisation)


def program_metrics(program: Program, items: list[WorkItem], deps: list[DependencyRisk], as_of: date) -> ProgramMetrics:
    mine = [i for i in items if i.program_id == program.id]
    total = sum(i.points for i in mine)
    done = sum(i.points for i in mine if i.status == DONE)
    open_items = [i for i in mine if i.status != DONE]
    done_pct = done / total if total else 0.0

    duration = max((program.end - program.start).days, 1)
    elapsed = (min(as_of, program.end) - program.start).days
    planned_pct = _clip(elapsed / duration)
    spi = done_pct / planned_pct if planned_pct else 1.0

    forecast, slip = None, 0
    if done_pct > 0 and elapsed > 0:
        forecast = program.start + timedelta(days=round(elapsed / done_pct))
        slip = max((forecast - program.end).days, 0)

    cpi = eac = None
    earned = program.budget * done_pct
    if program.spent > 0 and done_pct > 0:
        cpi = earned / program.spent
        eac = program.budget / cpi

    blocked = [i for i in open_items if i.blocked]
    overdue = [i for i in open_items if i.due and i.due < as_of]
    open_pts = sum(i.points for i in open_items) or 1.0
    blocked_ratio = sum(i.points for i in blocked) / open_pts
    overdue_share = len(overdue) / (len(open_items) or 1)
    exposed = sum(1 for d in deps if d.dependent.program_id == program.id)
    causing = sum(1 for d in deps if d.target.program_id == program.id and d.cross_program)

    score = (
        30 * _clip((1 - spi) / 0.4)          # behind plan
        + 15 * _clip(slip / 60)              # forecast finish beyond planned end (60+ days = full weight)
        + 15 * _clip(blocked_ratio / 0.25)   # remaining effort that is blocked
        + 10 * _clip(overdue_share / 0.3)    # open items already past due
        + 15 * _clip(exposed / 3)            # waiting on late/blocked dependencies
        + 15 * _clip((1 - (cpi if cpi is not None else 1)) / 0.3)  # cost efficiency
    )
    score = round(score)
    rag = "Red" if score >= RED_AT else "Amber" if score >= AMBER_AT else "Green"

    drivers = []
    if spi < 0.9:
        drivers.append(f"Behind plan: {done_pct:.0%} complete vs {planned_pct:.0%} of timeline elapsed (SPI {spi:.2f})")
    if slip:
        drivers.append(f"Forecast finish {forecast:%d %b %Y}, {slip} days after the planned end")
    if blocked:
        drivers.append(f"{len(blocked)} blocked item(s), {blocked_ratio:.0%} of remaining effort")
    if overdue:
        drivers.append(f"{len(overdue)} open item(s) already past due")
    if exposed:
        drivers.append(f"Waiting on {exposed} late or blocked dependenc{'y' if exposed == 1 else 'ies'}")
    if cpi is not None and cpi < 0.95:
        drivers.append(f"Cost efficiency below plan (CPI {cpi:.2f}); forecast cost {eac:,.0f} vs budget {program.budget:,.0f}")

    return ProgramMetrics(program, total, done, done_pct, planned_pct, spi, forecast, slip, cpi, eac,
                          sum(i.points for i in blocked), len(blocked), len(overdue), len(open_items),
                          exposed, causing, score, rag, drivers)


def analyse(programs: list[Program], items: list[WorkItem], as_of: date):
    deps = find_dependency_risks(items, as_of)
    metrics = sorted((program_metrics(p, items, deps, as_of) for p in programs), key=lambda m: -m.risk_score)
    return metrics, deps, owner_loads(items, as_of)
