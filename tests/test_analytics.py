import importlib.util
import tempfile
import unittest
from datetime import date
from pathlib import Path
from programintel import analytics, connectors, narrative
from programintel.model import DONE, IN_PROGRESS, TODO, Program, WorkItem

AS_OF = date(2026, 12, 15)
P = Program("X", "Test", "Sponsor", date(2026, 12, 1), date(2027, 1, 1), 1000.0, 500.0, ("jira",))   # 31 days, 14 elapsed


def item(key, status=TODO, points=5.0, due=None, blocked=False, deps=(), prog="X", owner="A"):
    return WorkItem(prog, "jira", key, key, status, owner, points, due, blocked, tuple(deps))


class Metrics(unittest.TestCase):
    def test_spi_and_forecast(self):
        items = [item("1", DONE, 5), item("2", TODO, 5)]          # 50% done
        m = analytics.program_metrics(P, items, [], AS_OF)
        self.assertAlmostEqual(m.done_pct, 0.5)
        self.assertAlmostEqual(m.planned_pct, 14 / 31)
        self.assertAlmostEqual(m.spi, 0.5 / (14 / 31))
        self.assertEqual(m.slip_days, 0)                           # ahead of plan: forecast finishes early

    def test_forecast_slip(self):
        items = [item("1", DONE, 1), item("2", TODO, 9)]          # 10% done after 14 days -> ~140 days total
        m = analytics.program_metrics(P, items, [], AS_OF)
        self.assertEqual(m.forecast_finish, date(2026, 12, 1) + (date(2026, 12, 15) - date(2026, 12, 1)) * 10)
        self.assertGreater(m.slip_days, 90)
        self.assertEqual(m.rag, "Red")

    def test_cost_performance(self):
        items = [item("1", DONE, 5), item("2", TODO, 5)]
        m = analytics.program_metrics(P, items, [], AS_OF)
        self.assertAlmostEqual(m.cpi, 500 / 500)                   # earned 500 vs spent 500
        self.assertAlmostEqual(m.eac, 1000)

    def test_empty_program_does_not_crash(self):
        m = analytics.program_metrics(P, [], [], AS_OF)
        self.assertEqual(m.total_points, 0)
        self.assertEqual(m.rag, "Red" if m.risk_score >= analytics.RED_AT else m.rag)


class Dependencies(unittest.TestCase):
    def test_overdue_and_blocked_targets_flagged(self):
        t_late = item("T1", IN_PROGRESS, due=date(2026, 12, 1), prog="Y")
        t_blocked = item("T2", IN_PROGRESS, due=date(2027, 1, 1), blocked=True, prog="Y")
        t_ok = item("T3", IN_PROGRESS, due=date(2027, 1, 1), prog="Y")
        t_done = item("T4", DONE, due=date(2026, 11, 1), prog="Y")
        d1, d2, d3, d4 = (item(f"D{i}", deps=[f"T{i}"]) for i in (1, 2, 3, 4))
        risks = analytics.find_dependency_risks([t_late, t_blocked, t_ok, t_done, d1, d2, d3, d4], AS_OF)
        self.assertEqual({(r.dependent.key, r.reason) for r in risks}, {("D1", "overdue"), ("D2", "blocked")})
        self.assertEqual(risks[0].days_late, 14)
        self.assertTrue(all(r.cross_program for r in risks))

    def test_done_dependents_ignored(self):
        t = item("T", IN_PROGRESS, due=date(2026, 12, 1))
        d = item("D", DONE, deps=["T"])
        self.assertEqual(analytics.find_dependency_risks([t, d], AS_OF), [])


class Capacity(unittest.TestCase):
    def test_over_capacity_owner(self):
        items = [item(str(i), TODO, 5, date(2026, 12, 20), owner="Busy") for i in range(5)] + [item("z", TODO, 5, date(2026, 12, 20), owner="Calm")]
        loads = {l.owner: l for l in analytics.owner_loads(items, AS_OF)}
        self.assertAlmostEqual(loads["Busy"].utilisation, 25 / 20)
        self.assertLess(loads["Calm"].utilisation, 1)

    def test_items_beyond_14_days_excluded(self):
        loads = analytics.owner_loads([item("1", TODO, 8, date(2027, 3, 1))], AS_OF)
        self.assertEqual(loads, [])


class SampleDataEndToEnd(unittest.TestCase):
    def setUp(self):
        self.programs, self.items, self.as_of = connectors.load_all(Path(__file__).parent.parent / "data")

    def test_all_three_sources_load_and_normalise(self):
        self.assertEqual({i.source for i in self.items}, {"jira", "ado", "servicenow"})
        self.assertTrue({i.status for i in self.items} <= {TODO, IN_PROGRESS, DONE})

    def test_pipeline_runs_and_sorts_by_risk(self):
        metrics, deps, loads = analytics.analyse(self.programs, self.items, self.as_of)
        scores = [m.risk_score for m in metrics]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(any(d.cross_program for d in deps))
        self.assertTrue(narrative.template_summary(metrics, deps, loads, self.as_of))
        self.assertIn("risk", narrative.answer("what is most at risk?", metrics, deps, loads).lower())


@unittest.skipUnless(importlib.util.find_spec("openpyxl"), "openpyxl not installed")
class Excel(unittest.TestCase):
    def load(self, *rows):
        from openpyxl import Workbook
        with tempfile.TemporaryDirectory() as d:
            wb = Workbook()
            for row in rows:
                wb.active.append(row)
            path = Path(d) / "excel_items.xlsx"
            wb.save(path)
            return connectors.load_excel(path)

    def test_rows_normalise(self):
        a, b = self.load(["Program", "Key", "Title", "Status", "Points", "Due", "Depends_On"],
                         ["BIL", "XL-1", "One", "Blocked", 3, date(2027, 1, 5), "A; B"],
                         [None] * 7,
                         ["BIL", "XL-2", "Two", "done", None, "2027-02-01", None])
        self.assertEqual((a.status, a.blocked, a.points, a.due, a.depends_on), (IN_PROGRESS, True, 3.0, date(2027, 1, 5), ("A", "B")))
        self.assertEqual((b.status, b.owner, b.points, b.due), (DONE, "Unassigned", 0.0, date(2027, 2, 1)))

    def test_errors_name_the_problem(self):
        with self.assertRaisesRegex(ValueError, "missing column"):
            self.load(["program", "key"])
        with self.assertRaisesRegex(ValueError, "row 2: unknown status"):
            self.load(["program", "key", "title", "status"], ["BIL", "XL-1", "One", "Maybe"])


class Export(unittest.TestCase):
    def test_csv_export_round_trip(self):
        import csv, tempfile
        from programintel import export
        programs, items, as_of = connectors.load_all(Path(__file__).parent.parent / "data")
        metrics, deps, loads = analytics.analyse(programs, items, as_of)
        with tempfile.TemporaryDirectory() as d:
            paths = export.write_csvs(metrics, deps, loads, as_of, Path(d))
            rows = list(csv.DictReader(paths[0].open(encoding="utf-8")))
        self.assertEqual(len(rows), len(programs))
        self.assertEqual(rows[0]["program"], metrics[0].program.name)


if __name__ == "__main__":
    unittest.main()
