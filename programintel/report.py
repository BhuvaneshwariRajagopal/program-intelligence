"""Self-contained executive dashboard (one HTML file, no external requests)."""
from __future__ import annotations
from datetime import date
from html import escape as e
from .model import DependencyRisk, OwnerLoad, ProgramMetrics

CSS = """
:root{--bg:#0d0b0f;--card:#1b161d;--line:#2a232d;--tx:#e6e1e8;--mut:#9a92a0;--acc:#d4788f;--g:#3fa66b;--a:#d99a2b;--r:#d9534f}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.5 system-ui,Segoe UI,sans-serif}
main{max-width:1100px;margin:0 auto;padding:32px 20px 64px}h1{font:600 30px Georgia,serif;margin:0}h2{font:600 20px Georgia,serif;margin:36px 0 12px}
.sub{color:var(--mut);margin:4px 0 24px}.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.kpi,.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px}.kpi b{display:block;font:600 30px Georgia,serif}.kpi span{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.08em}
.badge{display:inline-block;padding:2px 10px;border-radius:99px;font-size:12px;font-weight:600;color:#111}.Red{background:var(--r)}.Amber{background:var(--a)}.Green{background:var(--g)}
.prog{margin-bottom:12px}.row{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:center}.name{font-weight:600;font-size:17px}
.bar{position:relative;height:10px;background:#2a232d;border-radius:5px;margin:10px 0 4px;overflow:hidden}.bar i{position:absolute;left:0;top:0;bottom:0;background:var(--acc)}.bar u{position:absolute;top:-2px;bottom:-2px;width:2px;background:#fff}
.meta{color:var(--mut);font-size:13px;display:flex;gap:18px;flex-wrap:wrap}ul{margin:8px 0 0;padding-left:18px;color:var(--mut);font-size:14px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:8px 10px;border-top:1px solid var(--line)}th{color:var(--mut);font-weight:500}
.note{background:#241a21;border:1px solid #4a2a36;border-radius:8px;padding:12px 14px;color:#e8c9d1;font-size:13px;margin-top:28px}
"""


def render(metrics: list[ProgramMetrics], deps: list[DependencyRisk], loads: list[OwnerLoad], summary: str, as_of: date, synthetic: bool = True) -> str:
    c = {r: sum(1 for m in metrics if m.rag == r) for r in ("Red", "Amber", "Green")}
    over = [l for l in loads if l.utilisation > 1.0]
    kpis = [(len(metrics), "Programs"), (c["Red"], "Red"), (c["Amber"], "Amber"), (c["Green"], "Green"),
            (len(deps), "Late / blocked dependencies"), (len(over), "People over capacity")]
    out = [f"<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Program Intelligence Dashboard</title><style>{CSS}</style><main>",
           f"<h1>Program Intelligence Dashboard</h1><p class='sub'>Status as of {as_of:%d %B %Y}</p>",
           "<div class='kpis'>" + "".join(f"<div class='kpi'><b>{n}</b><span>{e(l)}</span></div>" for n, l in kpis) + "</div>",
           f"<h2>Executive summary</h2><div class='card'>{e(summary)}</div><h2>Programs by risk</h2>"]
    for m in metrics:
        p = m.program
        cpi = f"CPI {m.cpi:.2f}" if m.cpi is not None else "CPI n/a"
        fin = f"Forecast finish {m.forecast_finish:%d %b %Y}" if m.forecast_finish else "No forecast yet"
        out.append(
            f"<div class='card prog'><div class='row'><span class='name'>{e(p.name)}</span><span><span class='badge {m.rag}'>{m.rag}</span> &nbsp;risk {m.risk_score}/100</span></div>"
            f"<div class='bar' role='img' aria-label='{m.done_pct:.0%} complete, {m.planned_pct:.0%} of timeline elapsed'><i style='width:{m.done_pct*100:.0f}%'></i><u style='left:{m.planned_pct*100:.0f}%'></u></div>"
            f"<div class='meta'><span>{m.done_pct:.0%} complete</span><span>{m.planned_pct:.0%} of time elapsed (marker)</span><span>SPI {m.spi:.2f}</span><span>{cpi}</span><span>{fin}</span><span>Sponsor: {e(p.sponsor)}</span></div>"
            + ("<ul>" + "".join(f"<li>{e(d)}</li>" for d in m.drivers) + "</ul>" if m.drivers else "") + "</div>")
    out.append("<h2>Dependency intelligence</h2>")
    if deps:
        out.append("<div class='card'><table><tr><th>Waiting item</th><th>Program</th><th>Depends on</th><th>Program</th><th>Issue</th></tr>" + "".join(
            f"<tr><td>{e(d.dependent.key)} {e(d.dependent.title)}</td><td>{e(d.dependent.program_id)}</td><td>{e(d.target.key)} {e(d.target.title)}</td><td>{e(d.target.program_id)}</td>"
            f"<td>{'Overdue ' + str(d.days_late) + ' d' if d.reason == 'overdue' else 'Blocked'}</td></tr>" for d in deps) + "</table></div>")
    else:
        out.append("<div class='card'>No late or blocked dependencies.</div>")
    out.append("<h2>Resource capacity, next 14 days</h2><div class='card'><table><tr><th>Person</th><th>Open points due</th><th>Capacity</th><th>Utilisation</th><th>Programs</th></tr>" + "".join(
        f"<tr><td>{e(l.owner)}</td><td>{l.open_points_next_14d:.0f}</td><td>{l.capacity:.0f}</td><td>{l.utilisation:.0%}</td><td>{e(', '.join(l.programs))}</td></tr>" for l in loads[:8]) + "</table></div>")
    if synthetic:
        out.append("<p class='note'>Prototype running on synthetic sample data. Names, figures and programs are fictional. Risk scores are transparent rule-based heuristics, not validated predictions.</p>")
    out.append("</main></html>")
    return "".join(out)
