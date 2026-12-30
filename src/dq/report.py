"""Stakeholder report (markdown + chart) from the scorecard tables. Local only."""

from __future__ import annotations

import os
from typing import List, Optional


def _pct(x: Optional[float], digits: int = 2) -> str:
    return "n/a" if x is None else f"{x * 100:.{digits}f}%"


def _table(headers: List[str], rows: List[list]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def write_chart(backend, path: str, ratio: float = 0.8) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker  # noqa: F401

    rows = backend.query(
        "SELECT flight_date, flights, weekday_median_flights, rows_quarantined, "
        "rows_with_warnings, day_failures FROM dq_daily_trend ORDER BY flight_date")
    dates = [r[0] for r in rows]
    flights = [r[1] for r in rows]
    threshold = [ratio * float(r[2]) for r in rows]
    colors = ["#c0392b" if r[5] else "#5b7aa6" for r in rows]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True,
                                   gridspec_kw={"height_ratios": [2, 1]})
    ax1.bar(dates, flights, color=colors, width=0.8, label="Flights per day")
    ax1.step(dates, threshold, where="mid", color="#333333", linewidth=1,
             linestyle="--", label=f"Low volume threshold ({ratio:.0%} of weekday median)")
    ax1.set_ylabel("Flights")
    ax1.set_title("Daily flight volume and flagged rows")
    ax1.set_ylim(0, max(flights + [1]) * 1.25)
    ax1.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
    ax1.legend(loc="upper left", ncol=2, fontsize=8, frameon=False)
    ax1.spines[["top", "right"]].set_visible(False)

    ax2.bar(dates, [r[4] for r in rows], color="#e1a948", width=0.8, label="Rows with warnings")
    ax2.bar(dates, [r[3] for r in rows], bottom=[r[4] for r in rows], color="#c0392b",
            width=0.8, label="Rows quarantined")
    ax2.set_ylabel("Rows")
    flagged = [r[3] + r[4] for r in rows]
    ax2.set_ylim(0, max(flagged + [1]) * 1.4)
    ax2.legend(loc="upper left", ncol=2, fontsize=8, frameon=False)
    ax2.spines[["top", "right"]].set_visible(False)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def write_report(backend, path: str, title: str, overrides: List[tuple],
                 chart_name: Optional[str] = None) -> None:
    s = backend.query(
        "SELECT run_ts, period_start, period_end, rows_total, rows_clean, rows_quarantined, "
        "rows_with_warnings, days_flagged, rules_total, rules_failing, overall_score "
        "FROM dq_run_summary")[0]
    (run_ts, p_start, p_end, total, clean, quarantined, warned,
     days_flagged, rules_total, rules_failing, overall) = s
    days = backend.query("SELECT COUNT(*) FROM dq_daily_trend")[0][0]

    dims = backend.query(
        "SELECT dimension, rules, rules_failing, rows_failed, score FROM dq_dimension_scores "
        "ORDER BY CASE WHEN dimension = 'Overall' THEN 1 ELSE 0 END, dimension")
    card = backend.query(
        "SELECT rule_id, dimension, severity, target, rows_checked, rows_failed, pass_rate, "
        "status, description FROM dq_scorecard ORDER BY dimension, rule_id")
    issues = sorted([r for r in card if r[5] > 0], key=lambda r: -r[5])

    md = [f"# {title}", ""]
    md.append(f"Run: {run_ts} UTC. Period: {p_start} to {p_end}.")
    md += ["", "## Summary", ""]
    md.append(f"- Rows checked: **{total:,}**")
    md.append(f"- Overall quality score: **{_pct(overall, 3)}** (average of the dimension scores)")
    md.append(f"- Clean rows: **{clean:,}** ({_pct(clean / total if total else None)})")
    md.append(f"- Quarantined rows (failed a critical rule): **{quarantined:,}**")
    md.append(f"- Rows kept with a warning: **{warned:,}**")
    md.append(f"- Days with low flight volume: **{days_flagged} of {days}**")
    md.append(f"- Rules with at least one failure: **{rules_failing} of {rules_total}**")

    md += ["", "## Scores by dimension", ""]
    md.append(_table(["Dimension", "Rules", "Rules failing", "Rows failed", "Score"],
                     [[d[0], d[1], d[2], f"{d[3]:,}", _pct(d[4], 3)] for d in dims]))

    md += ["", "## Issues found", ""]
    if issues:
        md.append(_table(["Rule", "Severity", "Rows failed", "Rows checked", "Pass rate", "What it means"],
                         [[r[0], r[2], f"{r[5]:,}", f"{r[4]:,}", _pct(r[6], 3), r[8]] for r in issues]))
    else:
        md.append("No rule failed.")

    if overrides:
        md += ["", "## Reference data adjustments", "",
               "These airport codes are not in the OpenFlights list. They were checked and added "
               "to `config/airport_overrides.csv`; rule VAL_AIRPORT_MANUAL_REF keeps them visible.", ""]
        md.append(_table(["Code", "Airport", "DOT airport ID", "Reason"],
                         [[o[0], o[1], o[4], o[5]] for o in overrides]))

    if chart_name:
        md += ["", "## Daily trend", "", f"![Daily flight volume and flagged rows]({chart_name})"]

    md += ["", "## All rules", ""]
    md.append(_table(["Rule", "Dimension", "Severity", "Checked", "Failed", "Pass rate", "Status"],
                     [[r[0], r[1], r[2], f"{r[4]:,}" + (" days" if r[3] == "daily" else ""),
                       f"{r[5]:,}", _pct(r[6], 3), r[7]] for r in card]))

    md += ["", "## How to read this", "",
           "- Critical rules protect the numbers on the dashboards: a row that fails one is moved "
           "to the quarantine table and left out of reporting tables until it is fixed.",
           "- Warning rules point at values that look unusual but can be real. The row stays in the "
           "clean table and the rule ids are stored in its `dq_warnings` column.",
           "- Pass rate = 1 - rows failed / rows checked. A rule only checks the rows it applies to "
           "(for example, cancellation codes are only checked on cancelled flights).",
           "- Rule definitions: `config/rules.yaml`.", ""]

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))
