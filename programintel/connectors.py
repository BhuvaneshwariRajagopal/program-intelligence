"""Connectors: read each tool's native export shape and map it to the unified WorkItem.

The prototype reads local files shaped like each tool's API/export. In production
each function would call the live API (Jira REST, Azure DevOps REST, ServiceNow Table API).
"""
from __future__ import annotations
import csv, json
from datetime import date, datetime
from pathlib import Path
from .model import DONE, IN_PROGRESS, TODO, Program, WorkItem

JIRA_STATUS = {"To Do": TODO, "Backlog": TODO, "In Progress": IN_PROGRESS, "In Review": IN_PROGRESS, "Blocked": IN_PROGRESS, "Done": DONE}
ADO_STATE = {"New": TODO, "Active": IN_PROGRESS, "Resolved": IN_PROGRESS, "Closed": DONE, "Removed": DONE}
SNOW_STATE = {"New": TODO, "Assess": TODO, "Authorize": TODO, "Scheduled": TODO, "Implement": IN_PROGRESS, "Review": IN_PROGRESS, "Closed": DONE}


def _d(s: str | None) -> date | None:
    return datetime.strptime(s, "%Y-%m-%d").date() if s else None


def _split(s: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in s.split(";") if x.strip())


def load_programs(path: Path) -> tuple[list[Program], date]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    progs = [Program(p["id"], p["name"], p["sponsor"], _d(p["start"]), _d(p["end"]), float(p["budget"]), float(p["spent"]), tuple(p["sources"])) for p in raw["programs"]]
    return progs, _d(raw["as_of"])


def load_jira(path: Path) -> list[WorkItem]:
    out = []
    for i in json.loads(path.read_text(encoding="utf-8"))["issues"]:
        f = i["fields"]
        out.append(WorkItem(
            program_id=f["project"]["key"], source="jira", key=i["key"], title=f["summary"],
            status=JIRA_STATUS[f["status"]["name"]], owner=(f.get("assignee") or {}).get("displayName", "Unassigned"),
            points=float(f.get("story_points") or 0), due=_d(f.get("duedate")),
            blocked=f["status"]["name"] == "Blocked" or "blocked" in f.get("labels", []),
            depends_on=tuple(l["inwardIssue"]["key"] for l in f.get("issuelinks", []) if l["type"]["name"] == "Depends"),
        ))
    return out


def load_ado(path: Path) -> list[WorkItem]:
    out = []
    with path.open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            out.append(WorkItem(
                program_id=r["Area Path"].split("\\")[0], source="ado", key=r["ID"], title=r["Title"],
                status=ADO_STATE[r["State"]], owner=r["Assigned To"] or "Unassigned",
                points=float(r["Story Points"] or 0), due=_d(r["Target Date"]),
                blocked=r["Blocked"].lower() == "yes", depends_on=_split(r["Predecessors"]),
            ))
    return out


def load_servicenow(path: Path) -> list[WorkItem]:
    out = []
    with path.open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            out.append(WorkItem(
                program_id=r["business_service"], source="servicenow", key=r["number"], title=r["short_description"],
                status=SNOW_STATE[r["state"]], owner=r["assigned_to"] or "Unassigned",
                points=float(r["effort_points"] or 0), due=_d(r["end_date"]),
                blocked=r["on_hold"].lower() == "true", depends_on=_split(r["depends_on"]),
            ))
    return out


EXCEL_FILE = "excel_items.xlsx"
EXCEL_REQUIRED = ("program", "key", "title", "status")
EXCEL_STATUS = {"to do": TODO, "todo": TODO, "not started": TODO, "in progress": IN_PROGRESS, "done": DONE, "complete": DONE, "completed": DONE}


def load_excel(path: Path) -> list[WorkItem]:
    """First worksheet, header row first. Columns: program, key, title, status, and optionally
    owner, points, due, blocked, depends_on (keys separated by ";"). Header case is ignored."""
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise RuntimeError(f"{path.name} found, but reading Excel needs openpyxl: pip install openpyxl") from None

    wb = load_workbook(path, data_only=True)
    try:
        rows = wb.worksheets[0].iter_rows(values_only=True)
        header = [str(h or "").strip().lower() for h in next(rows, ())]
        missing = [c for c in EXCEL_REQUIRED if c not in header]
        if missing:
            raise ValueError(f"{path.name}: missing column(s): {', '.join(missing)}")
        out = []
        for n, values in enumerate(rows, start=2):
            r = {h: v for h, v in zip(header, values) if v is not None and str(v).strip() != ""}
            if not r:
                continue
            try:
                empty = [c for c in EXCEL_REQUIRED if c not in r]
                if empty:
                    raise ValueError(f"empty {', '.join(empty)}")
                status = str(r["status"]).strip()
                if status.lower() not in EXCEL_STATUS and status.lower() != "blocked":
                    raise ValueError(f"unknown status {status!r}")
                due = r.get("due")
                if isinstance(due, datetime):
                    due = due.date()
                elif not isinstance(due, date):
                    due = _d(str(due).strip() if due else None)
                out.append(WorkItem(
                    program_id=str(r["program"]).strip(), source="excel", key=str(r["key"]).strip(), title=str(r["title"]).strip(),
                    status=EXCEL_STATUS.get(status.lower(), IN_PROGRESS), owner=str(r.get("owner", "Unassigned")).strip(),
                    points=float(r.get("points", 0)), due=due,
                    blocked=status.lower() == "blocked" or str(r.get("blocked", "")).strip().lower() in ("yes", "true", "1"),
                    depends_on=_split(str(r.get("depends_on", ""))),
                ))
            except ValueError as ex:
                raise ValueError(f"{path.name} row {n}: {ex}") from None
        return out
    finally:
        wb.close()


def load_all(data_dir: Path) -> tuple[list[Program], list[WorkItem], date]:
    programs, as_of = load_programs(data_dir / "programs.json")
    items = load_jira(data_dir / "jira_issues.json") + load_ado(data_dir / "ado_workitems.csv") + load_servicenow(data_dir / "servicenow_changes.csv")
    if (data_dir / EXCEL_FILE).exists():  # optional source
        items += load_excel(data_dir / EXCEL_FILE)
    known = {p.id for p in programs}
    bad = [i.key for i in items if i.program_id not in known]
    if bad:
        raise ValueError(f"Items reference unknown programs: {bad[:5]}")
    keys = [i.key for i in items]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate work item keys across sources")
    return programs, items, as_of
