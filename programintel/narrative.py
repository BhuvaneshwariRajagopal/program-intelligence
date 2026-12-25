"""Executive narrative. Template-based by default; optionally rewritten by an LLM.

Privacy: the LLM receives only aggregated program metrics (no item titles, no people names).
"""
from __future__ import annotations
import json, os
from datetime import date
from .model import DependencyRisk, OwnerLoad, ProgramMetrics


def template_summary(metrics: list[ProgramMetrics], deps: list[DependencyRisk], loads: list[OwnerLoad], as_of: date) -> str:
    counts = {r: sum(1 for m in metrics if m.rag == r) for r in ("Red", "Amber", "Green")}
    top = metrics[0]
    lines = [
        f"As of {as_of:%d %b %Y}, {len(metrics)} programs: {counts['Red']} Red, {counts['Amber']} Amber, {counts['Green']} Green.",
        f"Highest risk: {top.program.name} (score {top.risk_score}). " + ("; ".join(top.drivers[:3]) + "." if top.drivers else ""),
    ]
    cross = [d for d in deps if d.cross_program]
    if cross:
        lines.append(f"{len(cross)} cross-program dependencies are late or blocked; the largest delay is {cross[0].days_late} days on {cross[0].target.key} ({cross[0].target.title}), which holds up {cross[0].dependent.key}.")
    over = [l for l in loads if l.utilisation > 1.0]
    if over:
        lines.append(f"{len(over)} people are loaded above capacity for the next two weeks; the busiest is at {over[0].utilisation:.0%}.")
    return " ".join(lines)


def llm_summary(metrics: list[ProgramMetrics], deps: list[DependencyRisk], loads: list[OwnerLoad], as_of: date, model: str = "claude-sonnet-5-5") -> str:
    """Rewrite the facts as a short executive briefing. Needs ANTHROPIC_API_KEY and `pip install anthropic`."""
    import anthropic  # imported lazily so the rest works offline
    facts = {
        "as_of": str(as_of),
        "programs": [{"name": m.program.name, "rag": m.rag, "risk_score": m.risk_score, "percent_complete": round(m.done_pct * 100),
                      "percent_time_elapsed": round(m.planned_pct * 100), "slip_days": m.slip_days, "cpi": None if m.cpi is None else round(m.cpi, 2),
                      "drivers": m.drivers} for m in metrics],
        "late_or_blocked_dependencies": len(deps),
        "people_over_capacity": sum(1 for l in loads if l.utilisation > 1.0),
    }
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    msg = client.messages.create(
        model=model, max_tokens=500,
        system="You write concise executive program briefings. Use only the facts provided. Never invent numbers, names or causes. 120 words maximum, plain prose, end with the two decisions leadership should take.",
        messages=[{"role": "user", "content": json.dumps(facts)}],
    )
    return "".join(b.text for b in msg.content if b.type == "text").strip()


def answer(question: str, metrics: list[ProgramMetrics], deps: list[DependencyRisk], loads: list[OwnerLoad]) -> str:
    """Offline decision-support Q&A over the computed facts (keyword intents, no LLM)."""
    q = question.lower()
    if any(w in q for w in ("risk", "worst", "red", "trouble")):
        m = metrics[0]
        return f"{m.program.name} is the highest risk (score {m.risk_score}, {m.rag}). Drivers: " + "; ".join(m.drivers or ["none"]) + "."
    if any(w in q for w in ("depend", "block", "waiting")):
        if not deps:
            return "No late or blocked dependencies."
        return "Late or blocked dependencies: " + "; ".join(f"{d.dependent.key} ({d.dependent.program_id}) waits on {d.target.key} ({d.target.program_id}), {d.reason}" + (f" {d.days_late}d" if d.days_late else "") for d in deps[:6]) + "."
    if any(w in q for w in ("budget", "cost", "spend", "cpi")):
        parts = [f"{m.program.name}: CPI {m.cpi:.2f}, forecast {m.eac:,.0f} vs budget {m.program.budget:,.0f}" for m in metrics if m.cpi is not None]
        return "; ".join(parts) + "."
    if any(w in q for w in ("capacity", "overload", "people", "resource")):
        over = [l for l in loads if l.utilisation > 1.0]
        return ("Over capacity next 14 days: " + "; ".join(f"{l.owner} {l.utilisation:.0%} across {', '.join(l.programs)}" for l in over) + ".") if over else "Nobody is above capacity in the next 14 days."
    if any(w in q for w in ("late", "slip", "delay", "forecast", "finish")):
        return "; ".join(f"{m.program.name}: {'on track' if not m.slip_days else f'{m.slip_days} days late'}" + (f" (forecast {m.forecast_finish:%d %b %Y})" if m.forecast_finish else "") for m in metrics) + "."
    return "Try asking about: risk, dependencies, budget, capacity, or schedule slip."
