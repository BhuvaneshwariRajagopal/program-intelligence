"""Generate fully synthetic sample data in the native shapes of Jira, Azure DevOps and ServiceNow.

Nothing here is real: program names, people and numbers are invented. Deterministic (seeded).
Run:  python generate_sample_data.py
"""
import csv, json, random
from datetime import date, timedelta
from pathlib import Path

R = random.Random(42)
AS_OF = date(2026, 12, 15)
OUT = Path(__file__).parent / "data"
OUT.mkdir(exist_ok=True)

PROGRAMS = [
    # id, name, sponsor, start, end, budget, spent, sources
    ("BIL", "Billing Modernization", "Maria Lopez (CFO)", date(2026, 6, 1), date(2027, 3, 31), 2_400_000, 1_450_000, ["jira"]),
    ("NET", "Network Provisioning Automation", "James Okafor (COO)", date(2026, 7, 1), date(2027, 2, 28), 1_800_000, 1_090_000, ["ado"]),
    ("POR", "Customer Portal Revamp", "Elena Petrova (CMO)", date(2026, 8, 1), date(2027, 2, 15), 1_200_000, 880_000, ["jira", "servicenow"]),
    ("CLD", "Cloud Migration Wave 2", "Tom Becker (CIO)", date(2026, 9, 1), date(2027, 4, 30), 2_000_000, 1_450_000, ["ado", "servicenow"]),
]
# (program, source, count, share of effort done, overdue chance, blocked chance)
PLAN = [("BIL", "jira", 28, 0.66, 0.10, 0.04), ("NET", "ado", 26, 0.57, 0.28, 0.18), ("POR", "jira", 22, 0.40, 0.32, 0.14),
        ("POR", "servicenow", 8, 0.30, 0.30, 0.12), ("CLD", "ado", 24, 0.42, 0.12, 0.06), ("CLD", "servicenow", 8, 0.45, 0.10, 0.0)]
OWNERS = {"BIL": ["Asha Rao", "Ben Ortiz", "Chen Li", "Dana Webb", "Priya Nair"], "NET": ["Priya Nair", "Omar Haddad", "Lena Fischer", "Raj Mehta", "Sofia Marin"],
          "POR": ["Priya Nair", "Kai Nakamura", "Zoe Adams", "Ivan Petrov", "Nina Costa"], "CLD": ["Hugo Silva", "Mei Tan", "Luca Romano", "Ana Duarte", "Sam Okoye"]}
TITLES = {"BIL": ["Rating engine", "Invoice service", "Tax calculation", "Dunning workflow", "Usage mediation", "Payment gateway adapter", "Billing audit log", "Credit note API"],
          "NET": ["Provisioning API", "Order orchestration", "Device inventory sync", "Activation workflow", "Fallout handling", "Number management", "Service qualification", "Topology discovery"],
          "POR": ["Login and SSO", "Account dashboard", "Bill view", "Order tracking", "Self-service upgrade", "Notification centre", "Accessibility fixes", "Analytics events"],
          "CLD": ["Landing zone", "Database migration", "Identity federation", "Observability stack", "Cutover runbook", "Network peering", "Backup policy", "Cost tagging"]}
PTS = [1, 2, 3, 3, 5, 5, 8]

rows = []
counters = {"BIL": 100, "NET": 2100, "POR": 300, "CLD": 4100, "CHG": 30}
for pid, source, n, done_share, p_over, p_block in PLAN:
    prog = next(p for p in PROGRAMS if p[0] == pid)
    start, end = prog[3], prog[4]
    batch = []
    for _ in range(n):
        counters[pid if source != "servicenow" else "CHG"] += R.randint(1, 4)
        key = {"jira": f"{pid}-{counters[pid]}", "ado": str(counters[pid]), "servicenow": f"CHG{counters['CHG']:07d}"}[source]
        batch.append(dict(program=pid, source=source, key=key, title=f"{R.choice(TITLES[pid])} {R.choice(['phase 1', 'phase 2', 'hardening', 'integration', 'rollout', 'testing'])}",
                          owner=R.choice(OWNERS[pid]), points=R.choice(PTS), status="done", due=None, blocked=False, deps=[]))
    total = sum(b["points"] for b in batch)
    R.shuffle(batch)
    done = 0
    for b in batch:
        if done / total < done_share:
            b["status"] = "done"; done += b["points"]
            b["due"] = start + timedelta(days=R.randint(14, (AS_OF - start).days - 3))
        else:
            b["status"] = R.choice(["in_progress", "in_progress", "todo"])
            if R.random() < p_over:
                b["due"] = AS_OF - timedelta(days=R.randint(2, 16))
            else:
                b["due"] = AS_OF + timedelta(days=R.randint(5, max(10, (end - AS_OF).days - 5)))
            b["blocked"] = R.random() < p_block
    rows += batch

by = {}
for r in rows:
    by.setdefault(r["program"], []).append(r)

def open_items(pid):
    return [r for r in by[pid] if r["status"] != "done"]

# A shared, over-loaded person (a classic hidden resource conflict).
for r in [r for r in open_items("NET") + open_items("POR") if r["owner"] != "Priya Nair"][:5]:
    r["owner"] = "Priya Nair"; r["due"] = AS_OF + timedelta(days=R.randint(3, 12)); r["points"] = max(r["points"], 5)

# Two upstream items that are late/blocked, and downstream items that depend on them.
net_target = next(r for r in open_items("NET") if r["source"] == "ado")
net_target.update(title="Provisioning API v2 contract", status="in_progress", due=AS_OF - timedelta(days=18), blocked=False)
bil_target = next(r for r in open_items("BIL"))
bil_target.update(title="Invoice service data export", status="in_progress", blocked=True, due=AS_OF + timedelta(days=6))
por_open = [r for r in open_items("POR") if r["source"] == "jira"]
por_open[0]["deps"] = [net_target["key"]]; por_open[1]["deps"] = [bil_target["key"]]; por_open[2]["deps"] = [net_target["key"]]
cld_open = [r for r in open_items("CLD") if r["source"] == "ado"]
cld_open[0]["deps"] = [next(r for r in open_items("POR") if r["source"] == "servicenow")["key"]]

# --- write native shapes ---
(OUT / "programs.json").write_text(json.dumps({"as_of": str(AS_OF), "programs": [
    dict(id=p[0], name=p[1], sponsor=p[2], start=str(p[3]), end=str(p[4]), budget=p[5], spent=p[6], sources=p[7]) for p in PROGRAMS]}, indent=2), encoding="utf-8")

JS = {"todo": "To Do", "in_progress": "In Progress", "done": "Done"}
issues = [{"key": r["key"], "fields": {
    "project": {"key": r["program"]}, "summary": r["title"],
    "status": {"name": "Blocked" if r["blocked"] else JS[r["status"]]}, "assignee": {"displayName": r["owner"]},
    "story_points": r["points"], "duedate": str(r["due"]), "labels": [],
    "issuelinks": [{"type": {"name": "Depends"}, "inwardIssue": {"key": k}} for k in r["deps"]]}} for r in rows if r["source"] == "jira"]
(OUT / "jira_issues.json").write_text(json.dumps({"issues": issues}, indent=2), encoding="utf-8")

AS = {"todo": "New", "in_progress": "Active", "done": "Closed"}
with (OUT / "ado_workitems.csv").open("w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(["ID", "Title", "State", "Assigned To", "Area Path", "Story Points", "Target Date", "Blocked", "Predecessors"])
    for r in rows:
        if r["source"] == "ado":
            w.writerow([r["key"], r["title"], AS[r["status"]], r["owner"], f"{r['program']}\\Delivery", r["points"], r["due"], "Yes" if r["blocked"] else "No", ";".join(r["deps"])])

SS = {"todo": "Scheduled", "in_progress": "Implement", "done": "Closed"}
with (OUT / "servicenow_changes.csv").open("w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(["number", "short_description", "state", "assigned_to", "business_service", "effort_points", "end_date", "on_hold", "depends_on"])
    for r in rows:
        if r["source"] == "servicenow":
            w.writerow([r["key"], r["title"], SS[r["status"]], r["owner"], r["program"], r["points"], r["due"], str(r["blocked"]).lower(), ";".join(r["deps"])])
print(f"wrote {len(rows)} synthetic items to {OUT}")
