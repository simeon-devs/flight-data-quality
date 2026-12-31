"""One-page HTML dashboard of the data quality results, for presenting the project.

collect() reads the result tables. A section whose tables are missing comes back
as None and the page says what to run first. render() turns the result into one
self-contained HTML file: no internet connection and no extra packages needed.

The page opens with an overview that fits one screen, then one section per topic.
Each section has a plain question and keyword notes on the left, and charts on the
right. Charts and status badges are built in dashboard_charts.py; styles and the
small page script live in dashboard_style.py.
"""

from __future__ import annotations

import datetime as dt
from typing import Dict, List, Optional, Sequence

from . import pii as pii_mod
from . import uat as uat_mod
from .dashboard_charts import (ICONS, SEVERITY, bar_chart, badge, column_chart, day_long,
                               day_short, denominator_bar, esc, figure, first_sentence, kind_of,
                               legend, line_chart, num, number_line, pct, period, plural,
                               segmented, sentence, status_line, when, word_of, worst)
from .dashboard_style import CSS, JS

RECON_REPORT = "OPS_OTP_DAILY"
RECON_KPI = "network_otp_latest_day"

DIMENSIONS = ["Completeness", "Validity", "Consistency", "Uniqueness", "Timeliness"]
DIMENSION_QUESTIONS = {
    "Completeness": "Is anything missing?",
    "Validity": "Are the values allowed?",
    "Consistency": "Do related fields agree with each other?",
    "Uniqueness": "Is each flight in the data once?",
    "Timeliness": "Is it the right period, with every day loaded?",
}

FAULT_NAMES = {
    "null_required_field": "A required field is empty",
    "unknown_airport_code": "Airport code that does not exist",
    "impossible_time": "Impossible clock time",
    "cancelled_with_arrival": "Cancelled flight with an arrival time",
    "delay_flag_mismatch": "Delay flag disagrees with the delay minutes",
    "non_positive_distance": "Distance of zero or less",
    "date_outside_period": "Date outside the month",
    "origin_equals_dest": "Same origin and destination",
    "duplicate": "Duplicate flight",
}

UAT_ITEMS = {
    "1": "Schema matches the specification",
    "2a": "Table has rows",
    "2b": "Totals reconcile with the source",
    "3": "Key is unique and never empty",
    "4": "Empty values within limits",
    "5": "Business rules hold",
    "6": "No raw personal data",
    "7": "Business review and sign-off",
}

# Treatments in order of how much of the raw value reaches the analyst: nothing first.
TREATMENTS = {
    "drop": "Removed",
    "hash": "Replaced by a salted hash",
    "mask": "Masked",
    "generalise": "Generalised",
    "keep": "Kept",
}
TREATMENT_SHORT = {"drop": "Removed", "hash": "Hashed", "mask": "Masked",
                   "generalise": "Generalised", "keep": "Kept"}
TREATMENT_COLOUR = {"drop": "c-o1", "hash": "c-o2", "mask": "c-o3", "generalise": "c-o4", "keep": "c-o5"}
TREATMENT_NOTE = {
    "drop": "Not in the analyst view",
    "hash": "Same passenger, same code. The value cannot be read back",
    "mask": "Only the first letter and the domain are left",
    "generalise": "A band instead of the exact value",
    "keep": "Same name, same value",
}
# Where a changed column shows up in the analyst view (manifest_analyst_v).
ANALYST_COLUMN = {"passport_number": "passenger_key", "email": "email_masked",
                  "date_of_birth": "age_band"}

HEALTH_COLUMNS = [("refresh", "Refresh"), ("freshness", "Freshness"),
                  ("kpi", "Numbers match"), ("source_quality", "Source quality")]
REPORT_ORDER = {"RED": 0, "AMBER": 1, "GREEN": 2}


# ---------------------------------------------------------------- reading


def has_table(backend, name: str) -> bool:
    safe = name.replace("'", "''")
    return bool(backend.query(
        f"SELECT 1 FROM information_schema.tables WHERE table_name = '{safe}'"))


def _dicts(backend, sql: str) -> List[dict]:
    cur = backend.con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def load_health(backend) -> Optional[dict]:
    if not (has_table(backend, "report_status") and has_table(backend, "report_health")):
        return None
    reports = _dicts(backend, "SELECT * FROM report_status")
    by_report: Dict[str, List[dict]] = {}
    for c in _dicts(backend, "SELECT report_id, check_name, status, detail FROM report_health"):
        by_report.setdefault(c["report_id"], []).append(c)
    reports.sort(key=lambda r: (REPORT_ORDER.get(r["status"], 3), r["report_id"]))
    for r in reports:
        r["checks"] = by_report.get(r["report_id"], [])
    return {"as_of": reports[0]["as_of"] if reports else None, "reports": reports}


def load_recon(backend, catalogue: Optional[dict]) -> Optional[dict]:
    """The dashboard value of one KPI, the same KPI recalculated from the source,
    and the two possible denominators, to show which one the dashboard used."""
    if catalogue is None:
        return None
    if not (has_table(backend, "bi_dashboard_values") and has_table(backend, "rda_otp_daily")):
        return None
    rep = next((r for r in catalogue["reports"] if r["id"] == RECON_REPORT), None)
    kpi = next((k for k in rep["kpis"] if k["name"] == RECON_KPI), None) if rep else None
    if kpi is None:
        return None
    shown = backend.query(
        f"SELECT value FROM bi_dashboard_values WHERE report_id = '{RECON_REPORT}' "
        f"AND kpi = '{RECON_KPI}' ORDER BY captured_at DESC LIMIT 1")
    if not shown or shown[0][0] is None:
        return None
    day = _dicts(backend,
                 "SELECT flight_date, SUM(scheduled_flights) AS scheduled, "
                 "SUM(cancelled_flights) AS cancelled, SUM(diverted_flights) AS diverted, "
                 "SUM(on_time_arrivals) AS on_time FROM rda_otp_daily "
                 "WHERE flight_date = (SELECT MAX(flight_date) FROM rda_otp_daily) "
                 "GROUP BY flight_date")
    if not day:
        return None
    day = {k: (int(v) if k != "flight_date" else v) for k, v in day[0].items()}
    shown_value = float(shown[0][0])
    source_value = float(backend.query(kpi["source_sql"])[0][0])
    completed = day["scheduled"] - day["cancelled"] - day["diverted"]
    ways = {
        "scheduled": day["on_time"] / day["scheduled"] if day["scheduled"] else None,
        "completed": day["on_time"] / completed if completed else None,
    }
    cause = next((k for k, v in ways.items() if v is not None and abs(v - shown_value) < 1e-6), None)
    tolerance = float(kpi.get("tolerance", 0))
    diff = abs(shown_value - source_value)
    rel = diff / abs(source_value) if source_value else diff
    return {"report": rep, "shown": shown_value, "source": source_value, "tolerance": tolerance,
            "rel": rel, "ok": rel <= tolerance, "day": day, "completed": completed,
            "ways": ways, "cause": cause}


def load_pii(backend, classification: Optional[dict]) -> Optional[dict]:
    if not classification or not (has_table(backend, "passenger_manifest")
                                  and has_table(backend, "manifest_analyst_v")):
        return None
    raw_cfg = classification.get("passenger_manifest", {}).get("columns", {})
    sample_cols = ["passenger_key", "email_masked", "age_band", "nationality"]
    sample = backend.query(
        f"SELECT {', '.join(sample_cols)} FROM manifest_analyst_v "
        "ORDER BY flight_number, passenger_key LIMIT 3")
    return {
        "columns": [(name, meta.get("classification", ""), meta.get("analyst_treatment", ""),
                     bool(meta.get("raw_pii"))) for name, meta in raw_cfg.items()],
        "analyst_columns": [c[0] for c in backend.columns("manifest_analyst_v")],
        "sample_cols": sample_cols,
        "sample": sample,
        "checks": pii_mod.run_pii_checks(backend, classification),
        "passengers": backend.query("SELECT COUNT(*) FROM passenger_manifest")[0][0],
    }


def collect(backend, catalogue: Optional[dict] = None, classification: Optional[dict] = None,
            uat_specs: Sequence[dict] = (), faults: Optional[dict] = None,
            volume_floor: float = 0.8, built_at: Optional[dt.datetime] = None) -> dict:
    summary = _dicts(backend, "SELECT * FROM dq_run_summary") if has_table(backend, "dq_run_summary") else []
    uat_results = [(spec["table"], uat_mod.run_uat(backend, spec, classification))
                   for spec in uat_specs if has_table(backend, spec["table"])]
    return {
        "built_at": built_at or dt.datetime.now(),
        "summary": summary[0] if summary else None,
        "dimensions": (_dicts(backend, "SELECT * FROM dq_dimension_scores")
                       if has_table(backend, "dq_dimension_scores") else None),
        "rules": (_dicts(backend, "SELECT * FROM dq_scorecard ORDER BY rule_id")
                  if has_table(backend, "dq_scorecard") else None),
        "trend": (_dicts(backend, "SELECT * FROM dq_daily_trend ORDER BY flight_date")
                  if has_table(backend, "dq_daily_trend") else None),
        "health": load_health(backend),
        "recon": load_recon(backend, catalogue),
        "uat": uat_results or None,
        "pii": load_pii(backend, classification),
        "faults": faults,
        "volume_floor": volume_floor,
        "catalogue": ([{k: r.get(k) for k in ("id", "name", "owner", "critical")}
                       for r in catalogue.get("reports", [])] if catalogue else None),
    }


# ---------------------------------------------------------------- derived numbers


def rule_counts(rules: Optional[Sequence[dict]]) -> Dict[str, int]:
    rules = rules or []
    return {k: sum(1 for r in rules if r["status"] == k) for k in ("PASS", "WARN", "FAIL")}


def report_counts(health: Optional[dict]) -> Optional[Dict[str, int]]:
    if not health or not health["reports"]:
        return None
    return {k: sum(1 for r in health["reports"] if r["status"] == k) for k in REPORT_ORDER}


def volume_ratio(t: dict) -> float:
    usual = t.get("weekday_median_flights")
    return t["flights"] / usual if usual else 1.0


def fault_totals(faults: Optional[dict]) -> Optional[tuple]:
    if not faults:
        return None
    injected = sum(x[2] for x in faults["rows"])
    caught = sum(x[3] for x in faults["rows"])
    return caught, injected


def verdict(d: dict) -> tuple:
    """The headline and the two or three sentences an interviewer reads first."""
    s = d.get("summary")
    if not s:
        return "No results yet.", "Run the pipeline to check the flights and fill this page."
    rules = d.get("rules") or []
    n = rule_counts(rules)
    counts = report_counts(d.get("health"))
    recon = d.get("recon")
    bad_reports = (counts["RED"] + counts["AMBER"]) if counts else 0
    data_ok = n["FAIL"] == 0
    if not data_ok:
        head = f"{plural(n['FAIL'], 'critical rule')} failing. The rows involved are quarantined."
    elif recon and not recon["ok"]:
        head = "The flight data is sound. A dashboard shows the wrong number."
    elif bad_reports:
        head = f"The flight data is sound. {bad_reports} of {len(d['health']['reports'])} reports need attention."
    elif counts:
        head = "The flight data is sound and every report agrees with it."
    else:
        head = "The flight data is sound."
    total = int(s["rows_total"] or 0)
    parts = [f"{num(total)} flights from {period(s['period_start'], s['period_end'])} pass "
             f"{n['PASS']} of {len(rules)} rules, with {num(s['rows_quarantined'] or 0)} rows quarantined."]
    if recon and not recon["ok"]:
        how = (" because it divides by completed flights, not scheduled ones" if recon["cause"] == "completed"
               else "")
        parts.append(f"{recon['report']['name']} shows {pct(recon['shown'])} for "
                     f"{day_short(recon['day']['flight_date'])}, but the source gives {pct(recon['source'])}{how}.")
    return head, " ".join(parts)


# ---------------------------------------------------------------- page parts

PROV = {"real": ("", "Real"), "sim": ("sim", "Simulated"), "syn": ("syn", "Synthetic")}


def prov(kind: str) -> str:
    cls, word = PROV[kind]
    return f'<span class="prov {cls}">{word}</span>'


def keyword_items(keywords: Sequence[tuple]) -> str:
    return "".join(f'<li><span class="kw">{esc(k)}</span><span class="kw-def">{esc(v)}</span></li>'
                   for k, v in keywords)


def section(sid: str, title: str, question: str, keywords: Sequence[tuple], body: str,
            source: str = "") -> str:
    src = f'<p class="src">{source}</p>' if source else ""
    return (f'<section id="{sid}" class="sec" data-nav aria-labelledby="{sid}-h">'
            f'<div class="rail"><h2 id="{sid}-h">{esc(title)}</h2><p class="q">{esc(question)}</p>{src}'
            f'<p class="kw-title">Keywords</p><ul class="kws">{keyword_items(keywords)}</ul></div>'
            f'<div class="body">{body}</div></section>')


def missing(text: str, command: str) -> str:
    return f'<p class="missing">{esc(text)} Run <code>{esc(command)}</code> first.</p>'


def check_cells(r: dict) -> List[str]:
    cells = []
    for key, label in HEALTH_COLUMNS:
        checks = [c for c in r["checks"]
                  if c["check_name"] == key or (key == "kpi" and c["check_name"].startswith("kpi:"))]
        if not checks:
            cells.append(f'<td class="cell s-manual" tabindex="0" data-tip="{esc(r["name"] + ": " + label)}'
                         f'&#10;Not checked">{badge("MANUAL", "Not checked")}</td>')
            continue
        st = worst([c["status"] for c in checks])
        tip = f"{r['name']}: {label}\n" + "\n".join(sentence(c["detail"]) for c in checks)
        cells.append(f'<td class="cell s-{kind_of(st)}" tabindex="0" data-tip="{esc(tip)}">{badge(st)}</td>')
    return cells


def health_matrix(health: dict, compact: bool = False) -> str:
    heads = "".join(f'<th scope="col">{esc(label)}</th>' for _, label in HEALTH_COLUMNS)
    rows = []
    for r in health["reports"]:
        crit = "critical report" if r["critical"] else "standard report"
        if compact:
            rep = (f'<td class="rep"><b>{esc(r["name"])}</b><span class="note">'
                   f'{badge(r["status"], word_of(r["status"]) + ", " + crit)}</span></td>')
        else:
            issues = [c["detail"] for c in r["checks"] if c["status"] != "PASS"]
            attn = (f'<span class="attn">{esc(". ".join(sentence(i) for i in issues))}.</span>' if issues
                    else '<span class="attn note">All checks passed.</span>')
            rep = (f'<td class="stat">{badge(r["status"])}</td><td class="rep"><b>{esc(r["name"])}</b>'
                   f'<span class="note">{esc(r["owner"])}. {sentence(crit)}.</span>{attn}</td>')
        rows.append(f'<tr>{rep}{"".join(check_cells(r))}</tr>')
    cls = "matrix compact" if compact else "matrix"
    first = "" if compact else '<th scope="col">Status</th>'
    return (f'<div class="scroll"><table class="{cls}"><thead><tr>{first}<th scope="col">Report</th>{heads}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def pending_matrix(d: dict, compact: bool = False) -> str:
    """The reports in the catalogue, waiting for their first check. Shown before the
    monitor has run, so the empty state still says what will be checked."""
    reports = d.get("catalogue") or []
    if not reports:
        return ""
    heads = "".join(f'<th scope="col">{esc(label)}</th>' for _, label in HEALTH_COLUMNS)
    rows = "".join(
        f'<tr><td class="rep"><b>{esc(r["name"])}</b><span class="note">'
        f'{"Critical" if r.get("critical") else "Standard"} report</span></td>'
        + '<td class="cell s-pending">Not run</td>' * len(HEALTH_COLUMNS) + '</tr>'
        for r in reports)
    cls = "matrix compact pending" if compact else "matrix pending"
    return (f'<p class="note" style="margin:12px 0 4px">{plural(len(reports), "report")} in the catalogue, '
            f'waiting for their first check:</p><div class="scroll"><table class="{cls}"><thead><tr>'
            f'<th scope="col">Report</th>{heads}</tr></thead><tbody>{rows}</tbody></table></div>')


def volume_points(trend: Sequence[dict]) -> list:
    pts = []
    for t in trend:
        usual = float(t["weekday_median_flights"] or 0)
        ratio = volume_ratio(t)
        flagged = bool(t.get("day_failures"))
        tip = (f"{day_long(t['flight_date'])}\n{num(t['flights'])} flights\n"
               f"Usual {t['flight_date']:%A}: {num(usual)}\n{ratio * 100:.0f}% of usual"
               + ("\nFlagged by the volume check" if flagged else ""))
        pts.append((t["flight_date"], ratio, tip, flagged, int(t["flights"]), usual))
    return pts


# ---------------------------------------------------------------- overview


def overview(d: dict) -> str:
    kw = [("Data quality score", "The average pass rate of the rules, grouped by dimension."),
          ("Quarantine", "Rows that break a critical rule are held back from reports until fixed."),
          ("Warning", "A row that breaks a softer rule stays in, but is counted and tracked."),
          ("Red, amber, green", "A traffic light per report, so the worst ones get fixed first.")]
    s = d.get("summary")
    rules = d.get("rules") or []
    n = rule_counts(rules)
    head, text = verdict(d)
    score = s["overall_score"] if s else None
    run = f'<p class="hero-note">Run at {when(s["run_ts"])}</p>' if s else ""
    hero = (f'<div class="hero"><p class="hero-val">{pct(score) if score is not None else "n/a"}</p>'
            f'<p class="hero-label">Overall data quality score</p>{run}</div>')
    top = (f'<div class="ov-top">{hero}<div class="verdict"><h2 id="overview-h">{esc(head)}</h2>'
           f'<p>{esc(text)}</p></div></div>')

    tiles = []
    if s:
        total = int(s["rows_total"] or 0)
        warned = int(s["rows_with_warnings"] or 0)
        trend = d.get("trend") or []
        flagged_days = sum(1 for t in trend if t.get("day_failures"))
        ft = fault_totals(d.get("faults"))
        tiles = [
            ("Flights checked", num(total), period(s["period_start"], s["period_end"])),
            ("Rules passing", f"{n['PASS']} of {len(rules)}",
             f"{plural(n['WARN'], 'warning')}, {n['FAIL']} failing"),
            ("Rows quarantined", num(s["rows_quarantined"] or 0), "Held back by critical rules"),
            ("Kept with a warning", num(warned), f"{pct(warned / total) if total else '0%'} of flights"),
            ("Days flagged", f"{flagged_days} of {len(trend)}",
             f"Below {d.get('volume_floor', 0.8) * 100:.0f}% of a usual day"),
            ("Test faults caught", f"{num(ft[0])} of {num(ft[1])}" if ft else "Not run",
             "Synthetic test data" if ft else "Run make faults"),
        ]
    kpis = ("<div class=\"kpis\">" + "".join(
        f'<div class="kpi"><p class="kpi-label">{esc(a)}</p><p class="kpi-val">{esc(b)}</p>'
        f'<p class="kpi-note">{esc(c)}</p></div>' for a, b, c in tiles) + "</div>") if tiles else ""

    # Panel 1: report health
    h = d.get("health")
    if h and h["reports"]:
        hp = (health_matrix(h, compact=True)
              + f'<p class="panel-foot">Checked at {when(h["as_of"])}. Hover a cell for the detail. '
                f'Refresh log and dashboard values are simulated.</p>')
    else:
        hp = missing("The report monitor has not run yet.", "make monitor") + pending_matrix(d, compact=True)
    p1 = (f'<div class="panel panel-health"><div class="panel-head"><h3>Report health</h3>'
          f'<a href="#health">Details</a></div>{hp}</div>')

    # Panel 2: reconciliation
    r = d.get("recon")
    if r:
        cause = (" It divides by completed flights, not scheduled ones." if (not r["ok"] and r["cause"] == "completed")
                 else "")
        ways = ""
        if not r["ok"]:
            day = r["day"]
            trs = []
            for key, n in (("completed", r["completed"]), ("scheduled", day["scheduled"])):
                hit = key == r["cause"]
                tag = ('<span class="tag">Reproduces the dashboard</span>' if hit
                       else ("Agreed definition" if key == "scheduled" else ""))
                trs.append(f'<tr{" class=" + chr(34) + "hit-row" + chr(34) if hit else ""}>'
                           f'<td>÷ {num(n)} {key}</td>'
                           f'<td class="n">{pct(r["ways"][key])}</td><td>{tag}</td></tr>')
            ways = (f'<p class="mini-head">{num(day["on_time"])} on-time flights divided by:</p>'
                    '<table class="mini" aria-label="The same on-time flights over two denominators">'
                    f'<tbody>{"".join(trs)}</tbody></table>')
        rp = (number_line(r["source"], r["shown"], r["tolerance"], r["ok"], width=355, compact=True) + ways
              + f'<p class="panel-foot">{esc(r["report"]["name"])}, {day_short(r["day"]["flight_date"])}: '
                f'{pct(r["rel"])} off, tolerance {pct(r["tolerance"])}.{esc(cause)} Zoomed scale.</p>')
    else:
        rp = missing("No dashboard values to compare yet.", "make monitor")
    p2 = (f'<div class="panel"><div class="panel-head"><h3>Does the dashboard match the source?</h3>'
          f'<a href="#recon">Details</a></div>{rp}</div>')

    # Panel 3: daily volume
    trend = d.get("trend")
    if trend:
        floor = d.get("volume_floor", 0.8)
        pts = volume_points(trend)
        low = min(trend, key=volume_ratio)
        flagged = [t for t in trend if t.get("day_failures")]
        vp = (line_chart([p[:4] for p in pts], floor, width=320, height=220, compact=True,
                         aria="Flights per day as a share of the usual for that weekday.")
              + f'<p class="panel-foot">Lowest: {day_long(low["flight_date"])} at '
                f'{volume_ratio(low) * 100:.0f}% of a usual {low["flight_date"]:%A}. '
                + (f'{plural(len(flagged), "day")} below the line.' if flagged
                   else f'No day below the {floor * 100:.0f}% line.') + '</p>')
    else:
        vp = missing("No daily results yet.", "make run")
    p3 = (f'<div class="panel"><div class="panel-head"><h3>Did every day arrive in full?</h3>'
          f'<a href="#volume">Details</a></div>{vp}</div>')

    kws = (f'<ul class="ov-kws"><li class="kw-title-inline">Keywords</li>{keyword_items(kw)}</ul>')
    return (f'<section id="overview" class="ov" data-nav aria-labelledby="overview-h"><div class="wrap">'
            f'{top}{kpis}<div class="panels">{p1}{p2}{p3}</div>{kws}</div></section>')


# ---------------------------------------------------------------- sections


def sec_health(d: dict) -> str:
    kw = [("Refresh", "Did the dashboard reload its data on schedule?"),
          ("Freshness", "How old is the newest data behind the report?"),
          ("Critical report", "Used by leaders to decide. Any failure turns it red."),
          ("Red, amber, green", "A traffic light status, so the worst reports get fixed first.")]
    q = "Is every Ops report refreshed, up to date and showing the right numbers?"
    src = f'{prov("sim")} refresh log and dashboard values, real checks'
    h = d.get("health")
    if not h or not h["reports"]:
        return section("health", "Report health", q, kw,
                       missing("No report monitor results in the database yet.", "make monitor")
                       + pending_matrix(d), src)
    counts = report_counts(h)
    summary = "".join(f'<li>{ICONS[kind_of(k)]} <span><b>{counts[k]}</b> {word_of(k).lower()}</span></li>'
                      for k in ("RED", "AMBER", "GREEN"))
    body = (f'<p class="lead">Checked at {when(h["as_of"])}. Each report gets four checks. A critical '
            f'report turns red on any failure; any other report turns amber.</p>'
            f'<ul class="counts" aria-label="Reports by status">{summary}</ul>'
            + figure("Reports and their checks", health_matrix(h),
                     sub="Red reports first. Hover or focus a cell to read the check result.",
                     legend_html=legend([("good", "", "Pass"), ("warning", "", "Warning"),
                                         ("critical", "", "Fail")]),
                     note="Refresh times and dashboard values are simulated, because there is no Power BI "
                          "service here. The source data and the checks are real."))
    return section("health", "Report health", q, kw, body, src)


def sec_recon(d: dict) -> str:
    kw = [("Reconciliation", "Calculating the same number a second way and comparing the two."),
          ("Tolerance", "How far apart two numbers may be before it counts as a mismatch."),
          ("KPI definition", "The agreed formula for a number, including what it divides by."),
          ("Root cause", "Why the number is wrong, not only that it is wrong.")]
    q = "Does the dashboard show the same number as the source data?"
    src = f'{prov("real")} flights, {prov("sim")} dashboard value'
    r = d.get("recon")
    if not r:
        return section("recon", "Reconciliation", q, kw,
                       missing("No dashboard values to compare yet.", "make monitor"), src)
    day = r["day"]
    gap = abs(r["shown"] - r["source"]) * 100
    verdict_badge = badge("PASS", "Within tolerance") if r["ok"] else badge("FAIL", "Outside tolerance")
    pair = (f'<div class="pair"><div class="num"><span class="lbl">Dashboard shows</span>'
            f'<span class="big">{pct(r["shown"])}</span>{verdict_badge}</div>'
            f'<div class="num"><span class="lbl">Source data gives</span>'
            f'<span class="big">{pct(r["source"])}</span>'
            f'<span class="note">From {num(day["scheduled"])} flights</span></div></div>')
    top = (pair
           + figure("Where the two numbers sit", number_line(r["source"], r["shown"], r["tolerance"], r["ok"],
                                                             width=1000),
                    sub="Zoomed scale: the axis covers about one point, not 0 to 100%. The grey band is the "
                        "tolerance around the source value.",
                    legend_html=legend([("dot", "c-ink", "Source data"),
                                        ("good" if r["ok"] else "critical", "",
                                         "Dashboard, " + ("within" if r["ok"] else "outside") + " tolerance"),
                                        ("rect", "c-band", "Tolerance band")])))
    lead = (f'<p class="lead">{esc(r["report"]["name"])}, {day_long(day["flight_date"])} '
            f'{day["flight_date"].year}. The two numbers are {gap:.2f} points apart, which is '
            f'{pct(r["rel"])} off. The tolerance is {pct(r["tolerance"])}.</p>')
    if r["ok"]:
        return section("recon", "Reconciliation", q, kw, top + lead, src)
    late = r["completed"] - day["on_time"]
    left_out = day["cancelled"] + day["diverted"]
    bar = figure("Reproducing the wrong number",
                 denominator_bar(day["on_time"], late, left_out, r["cause"]),
                 sub=f"One day of flights. On-time performance is on-time flights divided by a number of "
                     f"flights, and the {num(left_out)} cancelled or diverted flights decide which number.",
                 legend_html=legend([("rect", "c-blue", "On time"), ("rect", "c-context", "Late"),
                                     ("rect", "c-orange", "Cancelled or diverted")]))
    rows = [
        ("scheduled", f'{num(day["on_time"])} on time ÷ {num(day["scheduled"])} scheduled',
         "Agreed definition, matches the source"),
        ("completed", f'{num(day["on_time"])} on time ÷ {num(r["completed"])} completed',
         "Leaves out cancelled and diverted flights"),
    ]
    trs = []
    for key, formula, meaning in rows:
        value = r["ways"][key]
        mark = ' class="hit-row"' if key == r["cause"] else ""
        tag = ' <span class="tag">Reproduces the dashboard</span>' if key == r["cause"] else ""
        trs.append(f'<tr{mark}><td>{esc(formula)}</td>'
                   f'<td class="n">{pct(value) if value is not None else "n/a"}</td>'
                   f'<td>{esc(meaning)}{tag}</td></tr>')
    if r["cause"] == "completed":
        cause = (f'<div class="cause"><p><b>Root cause:</b> the dashboard divides by completed flights. The '
                 f'{num(day["cancelled"])} cancelled and {num(day["diverted"])} diverted flights drop out of '
                 f'the denominator, so on-time performance looks better than it is.</p>'
                 f'<p><b>Fix:</b> correct the measure, write the definition in the KPI glossary, and keep '
                 f'this check running every morning so it cannot come back unnoticed.</p></div>')
    else:
        cause = ('<div class="cause"><p><b>Next step:</b> neither denominator reproduces the dashboard '
                 'value, so the measure itself needs to be opened and checked.</p></div>')
    body = (top + lead + bar
            + f'<table class="t frac"><thead><tr><th>Calculation</th><th class="n">Result</th><th>Meaning</th>'
              f'</tr></thead><tbody>{"".join(trs)}</tbody></table>{cause}')
    return section("recon", "Reconciliation", q, kw, body, src)


def sec_dimensions(d: dict) -> str:
    kw = [("Data quality dimensions", "The standard way to group quality checks, used in DAMA's "
                                      "data management framework."),
          ("Dimension score", "The average pass rate of the rules in that dimension."),
          ("Rows flagged", "Rows that broke at least one rule in the dimension."),
          ("Accuracy", "Not scored here. It needs a trusted outside source to compare with.")]
    q = "Which kind of quality problem do we have?"
    src = f'{prov("real")} flights'
    dims = {x["dimension"]: x for x in (d.get("dimensions") or [])}
    present = [name for name in DIMENSIONS if name in dims]
    if not present:
        return section("dimensions", "Quality dimensions", q, kw,
                       missing("No dimension scores yet.", "make run"), src)
    order = sorted(present, key=lambda nm: (-int(dims[nm]["rows_failed"]), DIMENSIONS.index(nm)))
    rows = []
    for name in order:
        x = dims[name]
        status = "PASS" if int(x["rules_failing"]) == 0 else "WARN"
        rows.append({
            "label": f'{badge(status, name)}<span class="note">{esc(DIMENSION_QUESTIONS[name])}</span>',
            "value": int(x["rows_failed"]), "text": num(x["rows_failed"]),
            "extra": (f'<span>{pct(x["score"], 3)}</span><span class="note">'
                      f'{plural(int(x["rules"]), "rule")}, {num(x["rules_failing"])} with issues</span>'),
            "tip": (f"{name}\n{num(x['rows_failed'])} rows flagged\nScore {pct(x['score'], 3)}\n"
                    f"{plural(int(x['rules']), 'rule')}, {num(x['rules_failing'])} with issues"),
        })
    scores = [float(dims[nm]["score"]) for nm in present]
    chart = bar_chart(rows, "Dimension", "Rows flagged", "Score", aria="Rows flagged by dimension")
    body = figure("Rows flagged by dimension", chart, legend_html=legend([("good", "", "Pass"), ("warning", "", "Warning"), ("critical", "", "Fail")]),
                  sub=f"Bars start at zero. The scores run from {pct(min(scores), 3)} to {pct(max(scores), 3)}, "
                      f"so a bar of the score would look full every time. They are listed as numbers instead.",
                  note="A row flagged by a warning rule stays in reports and is counted. Nothing here was "
                       "quarantined.")
    return section("dimensions", "Quality dimensions", q, kw, body, src)


def _rule_rows(rules: Sequence[dict]) -> str:
    return "".join(
        f'<tr><td>{badge(r["status"])}</td><td><b>{esc(r["rule_id"])}</b>'
        f'<span class="note">{esc(first_sentence(r["description"]))}</span></td>'
        f'<td>{esc(r["dimension"])}</td><td>{esc(r["severity"].title())}</td>'
        f'<td class="n">{num(r["rows_failed"])}</td><td class="n">{pct(r["pass_rate"], 3)}</td></tr>'
        for r in rules)


def rule_map(rules: Sequence[dict]) -> str:
    cols = []
    names = DIMENSIONS + sorted({r["dimension"] for r in rules} - set(DIMENSIONS))
    for dim in names:
        rs = [r for r in rules if r["dimension"] == dim]
        if not rs:
            continue
        tiles = "".join(
            f'<div class="rtile s-{kind_of(r["status"])}" tabindex="0" data-tip="'
            f'{esc(r["rule_id"] + chr(10) + first_sentence(r["description"]) + chr(10) + num(r["rows_failed"]) + " rows flagged, pass rate " + pct(r["pass_rate"], 3))}">'
            f'{ICONS[kind_of(r["status"])]}<span><b>{esc(r["rule_id"]).replace("_", "_<wbr>")}</b>'
            f'<span class="note">{esc(word_of(r["status"]))}. Severity {esc(r["severity"])}.</span></span></div>'
            for r in rs)
        cols.append(f'<div><h3>{esc(dim)} <span>{len(rs)}</span></h3>{tiles}</div>')
    return f'<div class="rmap">{"".join(cols)}</div>'


def sec_rules(d: dict) -> str:
    kw = [("Business rule", "A check written from how the operation works, such as: a cancelled "
                            "flight has no arrival time."),
          ("Severity", "Critical rules quarantine the row. Warning rules keep it and track it."),
          ("Pass rate", "The share of checked rows that pass the rule."),
          ("Data owner", "The person who fixes the data at the source.")]
    q = "Which checks run on every flight, and which ones need attention?"
    src = f'{prov("real")} flights'
    rules = d.get("rules")
    if not rules:
        return section("rules", "Rules", q, kw, missing("No rule results yet.", "make run"), src)
    crit = sum(1 for r in rules if r["severity"] == "critical")
    open_rules = [r for r in rules if r["status"] != "PASS"]
    open_rules.sort(key=lambda r: (-SEVERITY.get(r["status"], 0), -int(r["rows_failed"])))
    lead = (f'<p class="lead">{len(rules)} rules run on every load: {crit} critical and '
            f'{len(rules) - crit} warning. A row that breaks a critical rule is quarantined. '
            f'A row that breaks a warning rule stays in reports and is counted.</p>')
    if open_rules:
        rows = [{
            "label": (f'{badge(r["status"], r["rule_id"])}<span class="note">'
                      f'{esc(first_sentence(r["description"]))}</span>'),
            "value": int(r["rows_failed"]), "text": num(r["rows_failed"]),
            "extra": f'<span>{pct(r["pass_rate"], 3)}</span><span class="note">{esc(r["dimension"])}, '
                     f'{esc(r["severity"])}</span>',
            "tip": (f"{r['rule_id']}\n{num(r['rows_failed'])} rows flagged"
                    + (f" of {num(r['rows_checked'])} checked" if r.get("rows_checked") is not None else "")
                    + f"\nPass rate {pct(r['pass_rate'], 3)}\n{r['dimension']}, {r['severity']} rule"),
        } for r in open_rules]
        attention = figure("Rules that need attention: rows flagged",
                           bar_chart(rows, "Rule", "Rows flagged", "Pass rate", aria="Rows flagged by rule"),
                           legend_html=legend([("good", "", "Pass"), ("warning", "", "Warning"), ("critical", "", "Fail")]),
                           sub="Bars start at zero. Worst status first, then most rows.")
    else:
        attention = status_line("PASS", "No rule flagged a row in this run.", "Every rule passes")
    n = rule_counts(rules)
    rmap = figure(f"All {len(rules)} rules by dimension", rule_map(rules),
                  sub=f"{n['PASS']} pass, {plural(n['WARN'], 'warning')}, {n['FAIL']} failing. "
                      f"Hover or focus a rule to read what it checks.",
                  legend_html=legend([("good", "", "Pass"), ("warning", "", "Warning"),
                                      ("critical", "", "Fail")]))
    head = ('<thead><tr><th>Status</th><th>Rule</th><th>Dimension</th><th>Severity</th>'
            '<th class="n">Rows flagged</th><th class="n">Pass rate</th></tr></thead>')
    table = (f'<details><summary>Show all {len(rules)} rules as a table</summary><div class="scroll">'
             f'<table class="t">{head}<tbody>{_rule_rows(rules)}</tbody></table></div></details>')
    return section("rules", "Rules", q, kw, lead + attention + rmap + table, src)


def sec_faults(d: dict) -> str:
    kw = [("Fault injection", "Breaking data on purpose to prove each rule catches what it should."),
          ("Detection rate", "Faults caught divided by faults injected."),
          ("Regression test", "Running the same test again after every change to the rules.")]
    q = "How do we know the rules actually work?"
    src = f'{prov("syn")} faults in a sample of real rows'
    f = d.get("faults")
    if not f:
        return section("faults", "Rule testing", q, kw,
                       missing("No fault injection results yet.", "make faults"), src)
    caught, injected = fault_totals(f)
    rate = caught / injected if injected else 0
    rows = []
    for name, rule, i, c in sorted(f["rows"], key=lambda x: -x[2]):
        ok = c == i
        rows.append({
            "label": (f'{badge("PASS" if ok else "FAIL", FAULT_NAMES.get(name, name))}'
                      f'<span class="note">{esc(rule)}</span>'),
            "value": c, "track": i, "text": f"{num(c)} of {num(i)}",
            "tip": (f"{FAULT_NAMES.get(name, name)}\n{num(i)} injected, {num(c)} caught\nRule: {rule}"
                    + ("" if ok else f"\n{num(i - c)} missed")),
        })
    chart = bar_chart(rows, "Fault put into the data, and the rule that should catch it",
                      "Faults", aria="Faults injected and caught, per fault type")
    days = "".join(
        status_line("PASS", f"{day_long(dd)} was cut to {num(fl)} flights against a usual "
                            f"{num(med)}. The volume check flagged the day.", "Partial load caught")
        for dd, fl, med in f["days"])
    body = (f'<p class="lead"><b>{num(caught)} of {num(injected)}</b> injected faults caught, a detection '
            f'rate of {pct(rate, 0)}.</p>'
            + figure("Injected and caught, per fault type", chart,
                     sub="The light bar is what was injected; the dark bar is what the rules caught. "
                         "A gap between them would be a missed fault.",
                     legend_html=legend([("rect", "c-track", "Injected"), ("rect", "c-blue", "Caught"),
                                         ("good", "", "All caught"), ("critical", "", "Some missed")]))
            + days
            + '<p class="note">The faults are synthetic, injected with a fixed seed into a sample of real '
              'rows. They are test data, not findings about the real flights.</p>')
    return section("faults", "Rule testing", q, kw, body, src)


def sec_volume(d: dict) -> str:
    kw = [("Volume check", "Comparing each day's row count with a normal day."),
          ("Threshold", "The line below which a day is flagged for review."),
          ("Partial load", "A day where only part of the data arrived, so every total for it is wrong.")]
    q = "Did every day arrive in full?"
    src = f'{prov("real")} flights'
    trend = d.get("trend")
    if not trend:
        return section("volume", "Daily volume", q, kw, missing("No daily results yet.", "make run"), src)
    floor = d.get("volume_floor", 0.8)
    flagged = [t for t in trend if t.get("day_failures")]
    low = min(trend, key=volume_ratio)
    low_ratio = volume_ratio(low)
    explain = (f"Each day is compared with the median of the same weekday. The lowest day was "
               f"{day_long(low['flight_date'])} at {low_ratio * 100:.0f}% of a usual "
               f"{low['flight_date']:%A}, {'below' if low_ratio < floor else 'still above'} the "
               f"{floor * 100:.0f}% line.")
    result = (status_line("FAIL", explain, f"{plural(len(flagged), 'day')} flagged") if flagged
              else status_line("PASS", explain, "No day flagged"))
    pts = volume_points(trend)
    share = figure("Flights per day, as a share of the usual for that weekday",
                   line_chart([p[:4] for p in pts], floor,
                              aria="Flights per day as a share of the usual for that weekday. "
                                   "Use the arrow keys to step through the days. The table below lists every day."),
                   sub="100% is a normal day. The y axis starts at the lowest gridline, not zero, because it "
                       "shows a share of normal. Hover, or focus the chart and use the arrow keys.",
                   legend_html=legend([("line", "c-blue", "Share of usual"),
                                       ("ref", "", f"Flag below {floor * 100:.0f}%")]
                                      + ([("critical", "", "Flagged day")] if flagged else [])))
    counts = figure("Flights per day, against the usual for that weekday",
                    column_chart([(p[0], p[4], p[5], p[2], p[3]) for p in pts],
                                 aria="Flights per day as columns from zero, with a mark for the usual "
                                      "count for that weekday."),
                    sub="Columns start at zero. The dark mark on each column is the median for that weekday.",
                    legend_html=legend([("rect", "c-o1", "Flights"), ("rect", "c-blue", "Lowest day against usual"),
                                        ("tick", "", "Usual for the weekday")]))
    rows = "".join(
        f'<tr><td>{day_long(t["flight_date"])}</td><td class="n">{num(t["flights"])}</td>'
        f'<td class="n">{num(t["weekday_median_flights"] or 0)}</td>'
        f'<td class="n">{volume_ratio(t) * 100:.0f}%</td>'
        f'<td>{badge("FAIL", "Flagged") if t.get("day_failures") else ""}</td></tr>' for t in trend)
    table = (f'<details><summary>Show the numbers for every day</summary><div class="scroll">'
             f'<table class="t"><thead><tr><th>Day</th><th class="n">Flights</th>'
             f'<th class="n">Usual for the weekday</th><th class="n">Share</th><th>Result</th></tr></thead>'
             f'<tbody>{rows}</tbody></table></div></details>')
    return section("volume", "Daily volume", q, kw, result + share + counts + table, src)


def sec_uat(d: dict) -> str:
    kw = [("UAT", "User acceptance testing: the business checks a new table before it goes live."),
          ("Acceptance criteria", "The written conditions the table must meet, agreed in advance."),
          ("Sign-off", "A named person accepts the table, with a date and a decision.")]
    q = "Is a new table from IT fit for business use?"
    src = f'{prov("real")} tables built from the flights'
    results = d.get("uat")
    if not results:
        return section("uat", "UAT", q, kw, missing("No tables to test yet.", "make run"), src)
    blocks = []
    for table, res in results:
        groups: Dict[str, List] = {}
        for r in res:
            groups.setdefault(r.item, []).append(r)
        counts = {k: sum(1 for r in res if r.status == k) for k in ("PASS", "FAIL", "MANUAL")}
        bar = segmented([("Pass", counts["PASS"], "c-good", f"{counts['PASS']} pass"),
                         ("Needs a person", counts["MANUAL"], "c-manual", str(counts["MANUAL"])),
                         ("Fail", counts["FAIL"], "c-crit", str(counts["FAIL"]))],
                        aria=f"{table}: {counts['PASS']} passed, {counts['MANUAL']} need a person, "
                             f"{counts['FAIL']} failed")
        steps = []
        for item, rs in groups.items():
            st = worst([r.status for r in rs])
            done = sum(1 for r in rs if r.status == "PASS")
            label = UAT_ITEMS.get(item, rs[0].check)
            result = f"{len(rs)} to confirm" if st == "MANUAL" else f"{done} of {len(rs)} pass"
            tip = "\n".join(f"{r.check}: {r.detail}" for r in rs)
            steps.append(f'<li tabindex="0" data-tip="{esc(tip)}"><span class="no">{esc(item)}</span>'
                         f'<span>{badge(st, label)}</span><span class="res">{esc(result)}</span></li>')
        verdict_text = ("Automated checks pass, waiting for business sign-off" if counts["FAIL"] == 0
                        else f'{plural(counts["FAIL"], "automated check")} failing')
        blocks.append(f'<div class="uat"><h3><code>{esc(table)}</code></h3>'
                      f'<p class="note">{counts["PASS"]} passed, {counts["FAIL"]} failed, '
                      f'{counts["MANUAL"]} for a person to confirm. {esc(verdict_text)}.</p>'
                      f'{bar}<ol class="steps" aria-label="Checklist for {esc(table)}">{"".join(steps)}</ol></div>')
    body = (f'<p class="lead">The same checklist runs on every new or changed table. Automated checks come '
            f'first; the last step is always a person.</p>'
            + legend([("good", "", "Pass"), ("manual", "", "Needs a person"), ("critical", "", "Fail")])
            + f'<div class="two">{"".join(blocks)}</div>'
            + '<p class="note" style="margin-top:12px">Hover or focus a step to see each check and its '
              'result. The numbers are the steps of the UAT checklist.</p>')
    return section("uat", "UAT", q, kw, body, src)


def pii_flow(p: dict) -> str:
    groups: Dict[str, List[tuple]] = {k: [] for k in TREATMENTS}
    for name, cls, treat, raw in p["columns"]:
        groups.setdefault(treat, []).append((name, cls, raw))
    analyst = set(p.get("analyst_columns") or [])
    example = dict(zip(p["sample_cols"], p["sample"][0])) if p.get("sample") else {}
    arrow = ('<svg viewBox="0 0 18 12" aria-hidden="true"><path d="M1 6h14M11 2l4 4-4 4" fill="none" '
             'stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    cells = ['<div class="fh">Treatment</div><div class="fh">Raw column in <code>passenger_manifest</code></div>'
             '<div class="fh" aria-hidden="true"></div><div class="fh">Column in <code>manifest_analyst_v</code></div>']
    for treat, cols in groups.items():
        if not cols:
            continue
        label = TREATMENTS.get(treat, treat.title())
        chips = " ".join(f'<code tabindex="0" data-tip="{esc(n + chr(10) + c + (", raw personal data" if raw else ""))}">'
                         f'{esc(n)}</code>' for n, c, raw in cols)
        if treat == "drop":
            out = f'<span class="gone">{esc(TREATMENT_NOTE[treat])}</span>'
        else:
            names = [(ANALYST_COLUMN.get(n, n) if treat != "keep" else n) for n, _, _ in cols]
            shown = [nm for nm in names if not analyst or nm in analyst]
            out = " ".join(f"<code>{esc(nm)}</code>" for nm in shown) or '<span class="gone">Not found</span>'
            if treat != "keep" and len(shown) == 1 and shown[0] in example:
                value = str(example[shown[0]])
                value = value[:12] + "..." if len(value) > 16 else value
                out += f'<span class="eg">For example {esc(value)}</span>'
            elif treat == "keep":
                out += f'<span class="eg">{esc(TREATMENT_NOTE[treat])}</span>'
        cells.append(f'<div class="tr"><span class="key key-rect {TREATMENT_COLOUR.get(treat, "")}" '
                     f'aria-hidden="true"></span><span><b>{esc(label)}</b>'
                     f'<span class="note">{plural(len(cols), "column")}</span></span></div>'
                     f'<div>{chips}</div><div class="arrow">{arrow}</div><div>{out}</div>')
    return f'<div class="flow">{"".join(cells)}</div>'


def sec_pii(d: dict) -> str:
    kw = [("PII", "Personally identifiable information: data that can point to one person."),
          ("Masking", "Hiding part of a value, such as s***@example.com."),
          ("Hashing", "Replacing a value with a code that cannot be reversed. Still personal data, "
                      "so access stays limited."),
          ("Data classification", "Public, Internal, Confidential or Restricted, set per column."),
          ("Least privilege", "Analysts get only the columns they need.")]
    q = "How is passenger data protected before analysts see it?"
    src = f'{prov("syn")} passengers, no real person'
    p = d.get("pii")
    if not p:
        return section("pii", "Personal data", q, kw,
                       missing("No passenger data to check yet.", "make pii"), src)
    by_treat: Dict[str, int] = {}
    for _, _, treat, _ in p["columns"]:
        by_treat[treat] = by_treat.get(treat, 0) + 1
    parts = [(TREATMENTS.get(t, t.title()), by_treat.get(t, 0), TREATMENT_COLOUR.get(t, ""),
              f"{by_treat.get(t, 0)} {TREATMENT_SHORT.get(t, t).lower()}") for t in TREATMENTS]
    raw_count = sum(1 for c in p["columns"] if c[3])
    split = figure(f"What happens to the {len(p['columns'])} raw columns",
                   segmented(parts, aria="Raw columns by treatment: " + ", ".join(
                       f"{n} {TREATMENT_SHORT.get(t, t).lower()}" for t, n in by_treat.items()))
                   + pii_flow(p),
                   sub=f"{raw_count} of them hold raw personal data. Ordered from removed (nothing reaches "
                       f"the analyst) to kept (the value reaches the analyst as it is).",
                   legend_html=legend([("rect", TREATMENT_COLOUR[t], TREATMENT_SHORT[t]) for t in TREATMENTS
                                       if by_treat.get(t)]))
    sample_head = "".join(f"<th>{esc(c)}</th>" for c in p["sample_cols"])
    sample_rows = "".join(
        "<tr>" + "".join(f"<td>{esc(str(v)[:10] + '...' if len(str(v)) > 20 else v)}</td>" for v in row)
        + "</tr>" for row in p["sample"])
    checks = "".join(status_line("PASS" if ok else "FAIL", name) for name, ok, _ in p["checks"])
    body = (f'<p class="lead">{num(p["passengers"])} synthetic passengers: generated names, example.com '
            f'emails and fake passport numbers. No real person is in this data.</p>{split}'
            f'<div class="two"><div><h3>What an analyst sees</h3>'
            f'<div class="scroll"><table class="t small"><thead><tr>{sample_head}</tr></thead>'
            f'<tbody>{sample_rows}</tbody></table></div></div>'
            f'<div><h3>Automatic checks</h3>{checks}</div></div>')
    return section("pii", "Personal data", q, kw, body, src)


# ---------------------------------------------------------------- page

NAV = [("overview", "Overview"), ("health", "Report health"), ("recon", "Reconciliation"),
       ("dimensions", "Dimensions"), ("rules", "Rules"), ("faults", "Rule testing"),
       ("volume", "Daily volume"), ("uat", "UAT"), ("pii", "Personal data")]


def render(d: dict, repo_url: str = "") -> str:
    s = d["summary"]
    scope_period = period(s["period_start"], s["period_end"]) if s else "no run yet"
    flights = f'{num(s["rows_total"])} real US flights' if s else "Real US flights"
    nav = "".join(f'<a href="#{sid}">{esc(label)}</a>' for sid, label in NAV)
    sections = "".join(fn(d) for fn in (sec_health, sec_recon, sec_dimensions, sec_rules,
                                        sec_faults, sec_volume, sec_uat, sec_pii))
    repo = f' Code: <a href="{esc(repo_url)}">{esc(repo_url)}</a>.' if repo_url else ""
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Flight data quality dashboard</title>'
        f'<style>{CSS}</style></head><body>'
        '<header class="top"><div class="wrap"><div><h1>Flight data quality</h1>'
        f'<p class="lede">{esc(flights)} from {esc(scope_period)}, checked by automated rules before they '
        f'reach any report.</p></div>'
        '<ul class="prov-list" aria-label="Where the data comes from">'
        f'<li>{prov("real")}<span>Flights from the US Bureau of Transportation Statistics</span></li>'
        f'<li>{prov("sim")}<span>Power BI refresh log and dashboard values</span></li>'
        f'<li>{prov("syn")}<span>Passenger data and injected faults</span></li></ul></div></header>'
        f'<nav class="nav" aria-label="Sections"><div class="wrap"><div class="nav-links">{nav}</div>'
        '<button id="notes" type="button" aria-pressed="true">Hide keyword notes</button></div></nav>'
        f'<main>{overview(d)}<div class="wrap">{sections}</div></main>'
        '<footer class="wrap"><p>Real: the flight records (BTS On-Time Performance) and every check on '
        'them. Simulated: the Power BI refresh history and the values the dashboards show, because '
        'there is no Power BI service in this project. Synthetic: the passenger manifest and the '
        f'injected faults.{repo}</p>'
        f'<p>Built from <code>data/out/flight_dq.duckdb</code> at {when(d["built_at"])}.</p></footer>'
        f'<div id="tip" role="tooltip" hidden></div><script>{JS}</script></body></html>'
    )
