# Enterprise Program Intelligence (working prototype)

A runnable prototype of the pipeline behind *AI-Powered Enterprise Program Intelligence*:

```
Data sources -> Connectors -> Unified data model -> Analytics -> LLM narrative -> Executive dashboard
```

It answers the questions a program director asks across many programs and tools:
which programs are in trouble and why, what is late or blocked across programs,
who is overloaded, and what will it cost and when will it finish.

> **Prototype on synthetic data.** The sample programs, people and figures are invented
> (see `generate_sample_data.py`). Nothing here is client data or a validated production result.
> The risk score is a transparent rule-based heuristic, not a trained or validated model.

## Run it

```powershell
python generate_sample_data.py                       # optional: regenerate the synthetic data
python -m programintel                               # writes reports/dashboard.html
python -m programintel --ask "which program is most at risk"
python -m programintel --ask "dependencies"           # also: budget, capacity, schedule
python -m unittest discover -s tests -v              # tests
```

Open `reports/dashboard.html` in a browser. The core pipeline needs only Python 3.10+.

Optional Excel input (needs `pip install openpyxl`): copy [docs/excel_template.xlsx](docs/excel_template.xlsx) to `data/excel_items.xlsx` and add one work item per row on the first sheet.
Required columns: `program` (an ID from `programs.json`), `key` (unique across all sources), `title`, `status` (To Do, In Progress, Blocked or Done).
Optional: `owner`, `points`, `due` (a date cell or YYYY-MM-DD), `blocked` (yes/no), `depends_on` (keys separated by `;`).

Optional LLM briefing (needs `pip install anthropic` and `ANTHROPIC_API_KEY`):

```powershell
python -m programintel --llm
```

Power BI / Excel: `python -m programintel --export-csv reports/csv` writes `programs.csv`, `dependencies.csv` and `capacity.csv`.
Install as a command with `pip install -e .` and run `programintel`. Architecture and the production path: [docs/architecture.md](docs/architecture.md).

Only aggregated program metrics are sent (no item titles, no people names). Without a key, or if the call fails,
it falls back to the built-in template summary.

## What it does

| Capability | Where |
|---|---|
| Ingest Jira (JSON), Azure DevOps (CSV), ServiceNow (CSV), plus optional Excel, into one model | `programintel/connectors.py` |
| Centralised dashboard with RAG, progress vs time, forecast finish | `report.py` |
| Predictive delivery risk (0-100) with named drivers | `analytics.py` |
| Cross-tool dependency intelligence (late or blocked upstream work) | `find_dependency_risks` |
| Resource capacity forecast, next 14 days | `owner_loads` |
| Schedule forecast (velocity-based) and budget forecast (earned value: CPI, EAC) | `program_metrics` |
| Executive summary, optionally written by an LLM | `narrative.py` |
| Decision-support Q&A over the computed facts | `narrative.answer` |

### How the risk score works

Weights sum to 100: behind plan (SPI) 30, forecast slip 15, blocked effort 15, overdue items 10,
late/blocked dependencies 15, cost efficiency (CPI) 15. Amber from 35, Red from 60.
Every driver shown on the dashboard is computed from the inputs, so the number can be audited.

## Limits (and what production would add)

- Connectors read local files shaped like each tool's export. Production needs live API calls, auth, paging and incremental sync.
- Story points are the common effort unit; real estates need mapping rules per team.
- Weights and the 20-point capacity assumption are untuned. They should be calibrated on historical program data before anyone relies on them.
- The Q&A assistant is keyword-based. A production assistant would use an LLM with tool access to the data layer and source citations.
- No authentication, row-level security or audit trail yet.
