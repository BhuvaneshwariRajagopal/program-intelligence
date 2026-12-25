# Architecture

```mermaid
flowchart LR
    J[Jira] --> C
    A[Azure DevOps] --> C
    S[ServiceNow] --> C
    X[Excel<br/>optional] --> C
    C[Connectors<br/>normalise status, owner, effort, dates, links] --> M[Unified data model<br/>Program, WorkItem]
    M --> AN[Analytics<br/>SPI/CPI, forecast, risk score,<br/>dependencies, capacity]
    AN --> N[Narrative<br/>template or LLM]
    AN --> Q[Decision-support Q&A]
    AN --> D[HTML executive dashboard]
    AN --> P[CSV export for Power BI]
    N --> D
```

| Stage | Module | Notes |
|---|---|---|
| Data sources | `data/` | Synthetic files in each tool's native shape |
| API integration | `connectors.py` | File readers here; live API clients in production |
| Enterprise data layer | `model.py` | One vocabulary: todo / in progress / done, one key space |
| AI analytics | `analytics.py` | Rule-based, auditable; calibrate on history before relying on it |
| LLM intelligence | `narrative.py` | Optional Claude rewrite; only aggregated metrics leave the machine |
| Dashboard | `report.py`, `export.py` | Standalone HTML; CSVs for Power BI |

## Design decisions

- **Transparent before clever.** A leader must be able to ask "why is this Red?" and get inputs, not a black box.
- **The LLM never computes.** Numbers come from code; the model only words the briefing, from facts it is given.
- **Privacy by aggregation.** No item titles or people names are sent to the model.
- **Sources stay the system of record.** The platform reads; it never writes back.

## Production path

1. Live connectors (Jira REST, Azure DevOps REST, ServiceNow Table API) with incremental sync.
2. A warehouse or lake as the data layer, with data-quality checks per source.
3. Calibrate risk weights on historical programs; add trained models only where they beat the rules.
4. Authenticated, role-based dashboard (Power BI) with an audit trail.
5. LLM assistant with tool access to the data layer and citations to source items.
