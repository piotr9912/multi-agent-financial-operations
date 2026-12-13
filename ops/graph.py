"""A supervisor dispatches four specialist nodes and stops at human review."""

from collections import Counter
from decimal import Decimal
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import matching, model, policy


class State(TypedDict, total=False):
    bank: str
    ledger: str
    cloud: bool
    route: str
    report: dict
    trace: list
    risks: dict
    counts: dict
    checked: bool
    summary: str
    draft: str


def step(s, name, detail):
    return s.get("trace", []) + [{"name": name, "detail": detail}]


def supervisor(s):
    if "report" not in s:
        route = "Reconciliation"
    elif "risks" not in s:
        route = "Risk"
    elif s["counts"] and not s.get("checked"):
        route = "Investigation"
    elif "summary" not in s:
        route = "Reporting"
    else:
        route = END
    return {
        "route": route,
        "trace": step(
            s,
            "Supervisor",
            "Awaiting human review" if route == END else "Dispatch → " + route,
        ),
    }


def reconcile(s):
    report = matching.reconcile(
        matching.parse(s["bank"], "Bank"), matching.parse(s["ledger"], "Ledger")
    )
    counts = Counter(c["reason"] for c in report["cases"] if c["reason"] != "Matched")
    return {
        "report": report,
        "counts": dict(counts),
        "trace": step(
            s,
            "Reconciliation",
            f"{len(report['cases'])} keys · {sum(counts.values())} exceptions",
        ),
    }


def risk(s):
    cases = []
    for c in s["report"]["cases"]:
        reason = c["reason"]
        if reason == "Matched":
            level, why = "Clear", "Identical date and amount"
        elif reason == "Repeated key":
            level, why = "P1", "Ambiguous allocation"
        elif abs(Decimal(c["delta"])) >= 2000:
            level, why = "P1", "Absolute gap ≥ 2,000 in this currency"
        elif reason == "Date":
            level, why = "P3", "Date mismatch only"
        else:
            level, why = "P2", "Unexplained cash difference"
        cases.append(dict(c, priority=level, rationale=why))
    cases.sort(key=lambda c: ("P1", "P2", "P3", "Clear").index(c["priority"]))
    levels = Counter(c["priority"] for c in cases if c["priority"] != "Clear")
    return {
        "report": dict(s["report"], cases=cases),
        "risks": dict(levels),
        "trace": step(s, "Risk", f"{levels['P1']} urgent · policy v1"),
    }


def investigate(s):
    options, source = policy.checks(sorted(s["counts"]))
    picks = model.choose(options, s["counts"]) if s["cloud"] else None
    cases = []
    for c in s["report"]["cases"]:
        key = c["reason"]
        if key in options:
            index = picks[key] if picks else 0
            c = dict(c, check=options[key][index], alternative=options[key][1 - index])
        cases.append(c)
    mode = (
        "AI selection"
        if picks
        else ("AI unavailable · default checks" if s["cloud"] else "default checks")
    )
    return {
        "checked": True,
        "report": dict(s["report"], cases=cases),
        "trace": step(s, "Investigation", source + " · " + mode),
    }


def reporting(s):
    n = sum(s["counts"].values())
    text = f"{n} exceptions across {len(s['report']['cases'])} keys. "
    text += "Review P1 cases first. " if s["risks"].get("P1") else ""
    text += (
        ", ".join(f"{key} ({value})" for key, value in sorted(s["counts"].items()))
        or "All pairs match."
    )
    draft = model.summarize(s["counts"], s["risks"]) if n and s["cloud"] else None
    detail = (
        "AI draft · verify"
        if draft
        else ("AI unavailable · local report" if s["cloud"] and n else "Local report")
    )
    return {
        "summary": text,
        "draft": draft or "",
        "trace": step(s, "Reporting", detail),
    }


builder = StateGraph(State)
builder.add_node("Supervisor", supervisor)
builder.add_edge(START, "Supervisor")
workers = {
    "Reconciliation": reconcile,
    "Risk": risk,
    "Investigation": investigate,
    "Reporting": reporting,
}
for name, fn in workers.items():
    builder.add_node(name, fn)
    builder.add_edge(name, "Supervisor")
builder.add_conditional_edges("Supervisor", lambda s: s["route"], [*workers, END])
workflow = builder.compile()


def run(bank, ledger, cloud=False):
    result = workflow.invoke({"bank": bank, "ledger": ledger, "cloud": cloud})
    return {
        key: result[key]
        for key in ("report", "risks", "counts", "trace", "summary", "draft")
    }
