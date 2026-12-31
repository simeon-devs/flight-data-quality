"""Markdown status page for the report monitor, worst reports first."""

from __future__ import annotations

import datetime as dt
from typing import List

from .monitor import ReportHealth

ORDER = {"RED": 0, "AMBER": 1, "GREEN": 2}


def render(health: List[ReportHealth], as_of: dt.datetime) -> str:
    rows = sorted(health, key=lambda h: (ORDER[h.status], h.report["id"]))
    counts = {s: sum(1 for h in health if h.status == s) for s in ORDER}
    out = [
        f"# Report health, {as_of:%Y-%m-%d %H:%M}",
        "",
        "Refresh history and dashboard values are simulated (src/simulate_bi.py). "
        "The source data and the checks are real.",
        "",
        f"**{counts['RED']} red, {counts['AMBER']} amber, {counts['GREEN']} green** "
        f"out of {len(health)} reports.",
        "",
        "| Status | Report | Owner | Needs attention |",
        "|---|---|---|---|",
    ]
    for h in rows:
        issues = "; ".join(f"{r.check}: {r.detail}" for r in h.results if r.status != "PASS")
        out.append(f"| {h.status} | {h.report['name']} ({h.report['id']}) | {h.report['owner']} "
                   f"| {issues or 'nothing'} |")
    for h in rows:
        out += ["", f"## {h.report['id']}: {h.report['name']} ({h.status})", "",
                "| Check | Status | Detail |", "|---|---|---|"]
        out += [f"| {r.check} | {r.status} | {r.detail} |" for r in h.results]
    return "\n".join(out) + "\n"
