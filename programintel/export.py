"""Flat CSV exports so the analysed data can be loaded into Power BI (or Excel) as three tables."""
from __future__ import annotations
import csv
from datetime import date
from pathlib import Path
from .model import DependencyRisk, OwnerLoad, ProgramMetrics


def _write(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def write_csvs(metrics: list[ProgramMetrics], deps: list[DependencyRisk], loads: list[OwnerLoad], as_of: date, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    f = lambda x, n=3: "" if x is None else round(x, n)
    programs = out_dir / "programs.csv"
    _write(programs, ["as_of", "program_id", "program", "sponsor", "rag", "risk_score", "percent_complete", "percent_time_elapsed", "spi", "cpi",
                      "forecast_finish", "slip_days", "budget", "spent", "forecast_cost", "open_items", "blocked_items", "overdue_items", "dependencies_exposed", "dependencies_causing"],
           [[as_of, m.program.id, m.program.name, m.program.sponsor, m.rag, m.risk_score, f(m.done_pct), f(m.planned_pct), f(m.spi), f(m.cpi),
             m.forecast_finish or "", m.slip_days, m.program.budget, m.program.spent, f(m.eac, 0), m.open_items, m.blocked_items, m.overdue_items,
             m.deps_exposed, m.deps_causing] for m in metrics])
    dependencies = out_dir / "dependencies.csv"
    _write(dependencies, ["as_of", "dependent_key", "dependent_program", "target_key", "target_program", "reason", "days_late", "cross_program"],
           [[as_of, d.dependent.key, d.dependent.program_id, d.target.key, d.target.program_id, d.reason, d.days_late, d.cross_program] for d in deps])
    capacity = out_dir / "capacity.csv"
    _write(capacity, ["as_of", "owner", "open_points_next_14d", "capacity", "utilisation", "programs"],
           [[as_of, l.owner, l.open_points_next_14d, l.capacity, f(l.utilisation), ";".join(l.programs)] for l in loads])
    return [programs, dependencies, capacity]
