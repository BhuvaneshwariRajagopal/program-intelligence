from __future__ import annotations
import argparse, os, sys
from datetime import datetime
from pathlib import Path
from . import analytics, connectors, export, narrative, report

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="programintel", description="Enterprise program intelligence prototype")
    ap.add_argument("--data", type=Path, default=ROOT / "data")
    ap.add_argument("--as-of", help="YYYY-MM-DD (default: snapshot date in programs.json)")
    ap.add_argument("-o", "--output", type=Path, default=ROOT / "reports" / "dashboard.html")
    ap.add_argument("--llm", action="store_true", help="rewrite the summary with Claude (needs ANTHROPIC_API_KEY)")
    ap.add_argument("--export-csv", type=Path, metavar="DIR", help="also write programs/dependencies/capacity CSVs for Power BI or Excel")
    ap.add_argument("--ask", metavar="QUESTION", help="ask the decision-support assistant instead of writing a report")
    a = ap.parse_args(argv)

    programs, items, snapshot = connectors.load_all(a.data)
    as_of = datetime.strptime(a.as_of, "%Y-%m-%d").date() if a.as_of else snapshot
    metrics, deps, loads = analytics.analyse(programs, items, as_of)

    if a.ask:
        print(narrative.answer(a.ask, metrics, deps, loads))
        return 0

    summary = narrative.template_summary(metrics, deps, loads, as_of)
    if a.llm:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print("--llm needs ANTHROPIC_API_KEY; using the template summary.", file=sys.stderr)
        else:
            try:
                summary = narrative.llm_summary(metrics, deps, loads, as_of)
            except Exception as ex:  # keep the report usable if the API call fails
                print(f"LLM summary failed ({ex.__class__.__name__}); using the template summary.", file=sys.stderr)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(report.render(metrics, deps, loads, summary, as_of), encoding="utf-8")
    if a.export_csv:
        for p in export.write_csvs(metrics, deps, loads, as_of, a.export_csv):
            print(f"exported {p}")
    print(f"{len(items)} items from {len(programs)} programs -> {a.output}")
    for m in metrics:
        print(f"  {m.rag:<6} {m.risk_score:>3}  {m.program.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
