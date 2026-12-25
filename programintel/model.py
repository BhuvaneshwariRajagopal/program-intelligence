from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date

# Unified status vocabulary every connector maps into.
TODO, IN_PROGRESS, DONE = "todo", "in_progress", "done"


@dataclass(frozen=True)
class Program:
    id: str
    name: str
    sponsor: str
    start: date
    end: date
    budget: float
    spent: float
    sources: tuple[str, ...]


@dataclass(frozen=True)
class WorkItem:
    program_id: str
    source: str            # jira | ado | servicenow | excel
    key: str
    title: str
    status: str            # todo | in_progress | done
    owner: str
    points: float
    due: date | None
    blocked: bool = False
    depends_on: tuple[str, ...] = ()


@dataclass
class DependencyRisk:
    dependent: WorkItem
    target: WorkItem
    reason: str            # "overdue" | "blocked"
    days_late: int

    @property
    def cross_program(self) -> bool:
        return self.dependent.program_id != self.target.program_id


@dataclass
class OwnerLoad:
    owner: str
    open_points_next_14d: float
    capacity: float
    programs: list[str] = field(default_factory=list)

    @property
    def utilisation(self) -> float:
        return self.open_points_next_14d / self.capacity if self.capacity else 0.0


@dataclass
class ProgramMetrics:
    program: Program
    total_points: float
    done_points: float
    done_pct: float
    planned_pct: float
    spi: float
    forecast_finish: date | None
    slip_days: int
    cpi: float | None
    eac: float | None
    blocked_points: float
    blocked_items: int
    overdue_items: int
    open_items: int
    deps_exposed: int       # this program waits on late/blocked work
    deps_causing: int       # this program's late/blocked work holds others up
    risk_score: int
    rag: str                # Green | Amber | Red
    drivers: list[str] = field(default_factory=list)
