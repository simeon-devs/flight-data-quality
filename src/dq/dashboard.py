"""One-page HTML dashboard of the data quality results, for presenting the project.

collect() reads the result tables. A section whose tables are missing comes back
as None and the page says what to run first. render() turns the result into one
self-contained HTML file: no internet connection and no extra packages needed.
"""

from __future__ import annotations

import datetime as dt
import html
from typing import Dict, List, Optional, Sequence

from . import pii as pii_mod
from . import uat as uat_mod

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

TREATMENTS = {
    "drop": "Removed",
    "hash": "Replaced by a salted hash",
    "mask": "Masked",
    "generalise": "Generalised",
    "keep": "Kept",
}

HEALTH_COLUMNS = [("refresh", "Refresh"), ("freshness", "Freshness"),
                  ("kpi", "Numbers match"), ("source_quality", "Source quality")]
SEVERITY = {"PASS": 0, "MANUAL": 1, "WARN": 2, "FAIL": 3}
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
    }


# ---------------------------------------------------------------- formatting


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def num(n) -> str:
    return f"{int(n):,}"


def pct(v: float, digits: int = 2) -> str:
    return f"{v * 100:.{digits}f}%"


def day_short(d: dt.date) -> str:
    return f"{d.day} {d:%b}"


def day_long(d: dt.date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def when(t: dt.datetime) -> str:
    return f"{t:%H:%M} on {t.day} {t:%B %Y}"


def period(start: dt.date, end: dt.date) -> str:
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day} to {end.day} {end:%B %Y}"
    return f"{start.day} {start:%B %Y} to {end.day} {end:%B %Y}"


def first_sentence(text: str) -> str:
    text = (text or "").strip()
    cut = text.find(". ")
    return text if cut < 0 else text[:cut + 1]


ICONS = {
    "good": ('<svg class="ic" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7.5" '
             'fill="#0aac23"/><path d="M4.7 8.3l2.2 2.2 4.4-4.7" fill="none" stroke="#fff" '
             'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'),
    "warning": ('<svg class="ic" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7.5" '
                'fill="#fbb315"/><path d="M8 4.2v4.9" stroke="#0b0b0b" stroke-width="1.8" '
                'stroke-linecap="round"/><circle cx="8" cy="11.6" r="1.05" fill="#0b0b0b"/></svg>'),
    "critical": ('<svg class="ic" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7.5" '
                 'fill="#dc3c3d"/><path d="M5.5 5.5l5 5M10.5 5.5l-5 5" stroke="#fff" '
                 'stroke-width="1.8" stroke-linecap="round"/></svg>'),
    "manual": ('<svg class="ic" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.6" '
               'fill="none" stroke="#666" stroke-width="1.6"/><circle cx="8" cy="8" r="1.6" '
               'fill="#666"/></svg>'),
}
STATUS = {
    "PASS": ("good", "Pass"), "WARN": ("warning", "Warning"), "FAIL": ("critical", "Fail"),
    "MANUAL": ("manual", "Needs a person"),
    "GREEN": ("good", "Green"), "AMBER": ("warning", "Amber"), "RED": ("critical", "Red"),
}


def badge(status: str, label: Optional[str] = None) -> str:
    kind, word = STATUS.get(status, ("manual", str(status).title()))
    return f'<span class="st">{ICONS[kind]}<span>{esc(label or word)}</span></span>'


def status_line(status: str, text: str, label: Optional[str] = None) -> str:
    """An icon, a status word and a sentence, laid out so long text wraps under itself."""
    kind, word = STATUS.get(status, ("manual", str(status).title()))
    return (f'<p class="line">{ICONS[kind]}<span><b>{esc(label or word)}.</b> {esc(text)}</span></p>')


def sentence(text: str) -> str:
    text = (text or "").strip()
    return text[:1].upper() + text[1:]


def worst(statuses: Sequence[str]) -> Optional[str]:
    return max(statuses, key=lambda s: SEVERITY.get(s, 0)) if statuses else None


# ---------------------------------------------------------------- sections


def section(sid: str, title: str, question: str, keywords: Sequence[tuple], body: str) -> str:
    kws = "".join(f'<li><span class="kw">{esc(k)}</span><span class="kw-def">{esc(d)}</span></li>'
                  for k, d in keywords)
    return (f'<section id="{sid}" class="sec" aria-labelledby="{sid}-h">'
            f'<div class="rail"><h2 id="{sid}-h">{esc(title)}</h2><p class="q">{esc(question)}</p>'
            f'<p class="kw-title">Keywords</p><ul class="kws">{kws}</ul></div>'
            f'<div class="body">{body}</div></section>')


def missing(text: str, command: str) -> str:
    return f'<p class="missing">{esc(text)} Run <code>{esc(command)}</code> first.</p>'


def sec_summary(d: dict) -> str:
    kw = [("Data quality score", "The average pass rate of the rules, grouped by dimension."),
          ("Quarantine", "Rows that break a critical rule are held back from reports until fixed."),
          ("Warning", "A row that breaks a softer rule stays in, but is counted and tracked.")]
    s = d["summary"]
    if not s:
        return section("summary", "Summary", "How good is the data, in one look?", kw,
                       missing("No pipeline results yet.", "make run"))
    rules = d["rules"] or []
    n = {k: sum(1 for r in rules if r["status"] == k) for k in ("PASS", "WARN", "FAIL")}
    health = d["health"]
    if health and health["reports"]:
        counts = {k: sum(1 for r in health["reports"] if r["status"] == k) for k in REPORT_ORDER}
        bad = counts["RED"] + counts["AMBER"]
        reports_val = f"{bad} of {len(health['reports'])}"
        reports_note = f"{counts['RED']} red, {counts['AMBER']} amber"
    else:
        reports_val, reports_note = "Not run", "Run make monitor"
    warned = int(s["rows_with_warnings"] or 0)
    total = int(s["rows_total"] or 0)
    tiles = [
        ("Flights checked", num(total), period(s["period_start"], s["period_end"])),
        ("Rules passing", f"{n['PASS']} of {len(rules)}",
         f"{n['WARN']} warning{'s' if n['WARN'] != 1 else ''}, {n['FAIL']} failing"),
        ("Rows quarantined", num(s["rows_quarantined"] or 0),
         f"{num(warned)} kept with a warning ({pct(warned / total) if total else '0%'})"),
        ("Reports needing attention", reports_val, reports_note),
    ]
    tile_html = "".join(f'<div class="tile"><p class="tile-label">{esc(a)}</p>'
                        f'<p class="tile-val">{esc(b)}</p><p class="tile-note">{esc(c)}</p></div>'
                        for a, b, c in tiles)
    score = s["overall_score"]
    body = (f'<div class="hero"><p class="hero-val">{pct(score) if score is not None else "n/a"}</p>'
            f'<div><p class="hero-label">Overall data quality score</p>'
            f'<p class="hero-note">The average pass rate of the {len(rules)} rules across '
            f'{len(DIMENSIONS)} dimensions. Last run at {when(s["run_ts"])}.</p></div></div>'
            f'<div class="tiles">{tile_html}</div>')
    return section("summary", "Summary", "How good is the data, in one look?", kw, body)


def sec_health(d: dict) -> str:
    kw = [("Refresh", "Did the dashboard reload its data on schedule?"),
          ("Freshness", "How old is the newest data behind the report?"),
          ("Critical report", "Used by leaders to decide. Any failure turns it red."),
          ("Red, amber, green", "A traffic light status, so the worst reports get fixed first.")]
    q = "Is every Ops report refreshed, up to date and showing the right numbers?"
    h = d["health"]
    if not h or not h["reports"]:
        return section("health", "Report health", q, kw,
                       missing("No report monitor results in the database yet.", "make monitor"))
    head = "".join(f"<th>{esc(label)}</th>" for _, label in HEALTH_COLUMNS)
    rows = []
    for r in h["reports"]:
        cells = []
        for key, _ in HEALTH_COLUMNS:
            sts = [c["status"] for c in r["checks"]
                   if c["check_name"] == key or (key == "kpi" and c["check_name"].startswith("kpi:"))]
            cells.append(f"<td>{badge(worst(sts)) if sts else '<span class=note>Not checked</span>'}</td>")
        issues = [c["detail"] for c in r["checks"] if c["status"] != "PASS"]
        attention = (f'<p class="attn">{esc(". ".join(sentence(i) for i in issues))}.</p>' if issues
                     else '<p class="attn ok">All checks passed</p>')
        crit = "Critical report" if r["critical"] else "Standard report"
        rows.append(f'<tr><td>{badge(r["status"])}</td>'
                    f'<td class="rep"><b>{esc(r["name"])}</b>'
                    f'<span class="note">{esc(r["owner"])}. {crit}.</span>{attention}</td>'
                    f'{"".join(cells)}</tr>')
    body = (f'<p class="lead">Checked at {when(h["as_of"])}. A critical report turns red on any '
            f'failure; any other report turns amber.</p>'
            f'<div class="scroll"><table class="t health"><thead><tr><th>Status</th><th>Report</th>'
            f'{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            f'<p class="note">Refresh times and dashboard values are simulated, because there is no '
            f'Power BI service here. The source data and the checks are real.</p>')
    return section("health", "Report health", q, kw, body)


def sec_recon(d: dict) -> str:
    kw = [("Reconciliation", "Calculating the same number a second way and comparing the two."),
          ("Tolerance", "How far apart two numbers may be before it counts as a mismatch."),
          ("KPI definition", "The agreed formula for a number, including what it divides by."),
          ("Root cause", "Why the number is wrong, not only that it is wrong.")]
    q = "Does the dashboard show the same number as the source data?"
    r = d["recon"]
    if not r:
        return section("recon", "Reconciliation", q, kw,
                       missing("No dashboard values to compare yet.", "make monitor"))
    day = r["day"]
    gap = abs(r["shown"] - r["source"]) * 100
    verdict = (badge("PASS", "Within tolerance") if r["ok"] else badge("FAIL", "Outside tolerance"))
    pair = (f'<div class="pair">'
            f'<div class="num shown"><span class="lbl">Dashboard shows</span>'
            f'<span class="big">{pct(r["shown"])}</span>{verdict}</div>'
            f'<div class="num source"><span class="lbl">Source data gives</span>'
            f'<span class="big">{pct(r["source"])}</span>'
            f'<span class="note">Recalculated from {num(day["scheduled"])} flights</span></div></div>'
            f'<p class="gap">{esc(r["report"]["name"])}, {day_long(day["flight_date"])} '
            f'{day["flight_date"].year}. The two numbers are {gap:.2f} points apart, which is '
            f'{pct(r["rel"])} off. The tolerance is {pct(r["tolerance"])}.</p>')
    if r["ok"]:
        return section("recon", "Reconciliation", q, kw, pair)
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
        tag = (' <span class="tag">Reproduces the dashboard</span>' if key == r["cause"] else "")
        trs.append(f'<tr{mark}><td>{esc(formula)}</td>'
                   f'<td class="n">{pct(value) if value is not None else "n/a"}</td>'
                   f'<td>{esc(meaning)}{tag}</td></tr>')
    if r["cause"] == "completed":
        cause = (f'<p><b>Root cause:</b> the dashboard divides by completed flights. The '
                 f'{num(day["cancelled"])} cancelled and {num(day["diverted"])} diverted flights '
                 f'drop out of the denominator, so on-time performance looks better than it is.</p>'
                 f'<p><b>Fix:</b> correct the measure, write the definition in the KPI glossary, '
                 f'and keep this check running every morning so it cannot come back unnoticed.</p>')
    else:
        cause = ('<p><b>Next step:</b> neither denominator reproduces the dashboard value, so the '
                 'measure itself needs to be opened and checked.</p>')
    body = (pair + '<h3>Reproducing the wrong number</h3>'
            f'<table class="t frac"><tbody>{"".join(trs)}</tbody></table>{cause}')
    return section("recon", "Reconciliation", q, kw, body)


def sec_dimensions(d: dict) -> str:
    kw = [("Data quality dimensions", "The standard way to group quality checks, used in DAMA's "
                                      "data management framework."),
          ("Dimension score", "The average pass rate of the rules in that dimension."),
          ("Accuracy", "Not scored here. It needs a trusted outside source to compare with.")]
    q = "Which kind of quality problem do we have?"
    dims = {x["dimension"]: x for x in (d["dimensions"] or [])}
    if not dims:
        return section("dimensions", "Quality dimensions", q, kw,
                       missing("No dimension scores yet.", "make run"))
    rows = []
    for name in DIMENSIONS:
        x = dims.get(name)
        if not x:
            continue
        status = "PASS" if int(x["rules_failing"]) == 0 else "WARN"
        rows.append(f'<tr><td>{badge(status, name)}</td><td>{esc(DIMENSION_QUESTIONS[name])}</td>'
                    f'<td class="n">{num(x["rules"])}</td><td class="n">{num(x["rules_failing"])}</td>'
                    f'<td class="n">{num(x["rows_failed"])}</td><td class="n">{pct(x["score"], 3)}</td></tr>')
    body = ('<table class="t"><thead><tr><th>Dimension</th><th>The question it answers</th>'
            '<th class="n">Rules</th><th class="n">With issues</th><th class="n">Rows flagged</th>'
            f'<th class="n">Score</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')
    return section("dimensions", "Quality dimensions", q, kw, body)


def _rule_rows(rules: Sequence[dict]) -> str:
    return "".join(
        f'<tr><td>{badge(r["status"])}</td><td><b>{esc(r["rule_id"])}</b>'
        f'<span class="note">{esc(first_sentence(r["description"]))}</span></td>'
        f'<td>{esc(r["dimension"])}</td><td>{esc(r["severity"].title())}</td>'
        f'<td class="n">{num(r["rows_failed"])}</td><td class="n">{pct(r["pass_rate"], 3)}</td></tr>'
        for r in rules)


def sec_rules(d: dict) -> str:
    kw = [("Business rule", "A check written from how the operation works, such as: a cancelled "
                            "flight has no arrival time."),
          ("Severity", "Critical rules quarantine the row. Warning rules keep it and track it."),
          ("Pass rate", "The share of checked rows that pass the rule."),
          ("Data owner", "The person who fixes the data at the source.")]
    q = "Which checks run on every flight, and which ones need attention?"
    rules = d["rules"]
    if not rules:
        return section("rules", "Rules", q, kw, missing("No rule results yet.", "make run"))
    crit = sum(1 for r in rules if r["severity"] == "critical")
    head = ('<thead><tr><th>Status</th><th>Rule</th><th>Dimension</th><th>Severity</th>'
            '<th class="n">Rows flagged</th><th class="n">Pass rate</th></tr></thead>')
    open_rules = [r for r in rules if r["status"] != "PASS"]
    open_rules.sort(key=lambda r: (-SEVERITY.get(r["status"], 0), -int(r["rows_failed"])))
    attention = (f'<h3>Needs attention</h3><div class="scroll"><table class="t">{head}<tbody>'
                 f'{_rule_rows(open_rules)}</tbody></table></div>' if open_rules
                 else '<p>Every rule passes.</p>')
    body = (f'<p class="lead">{len(rules)} rules run on every load: {crit} critical and '
            f'{len(rules) - crit} warning. A row that breaks a critical rule is quarantined. '
            f'A row that breaks a warning rule stays in reports and is counted.</p>{attention}'
            f'<details><summary>Show all {len(rules)} rules</summary><div class="scroll">'
            f'<table class="t">{head}<tbody>{_rule_rows(rules)}</tbody></table></div></details>')
    return section("rules", "Rules", q, kw, body)


def sec_faults(d: dict) -> str:
    kw = [("Fault injection", "Breaking data on purpose to prove each rule catches what it should."),
          ("Detection rate", "Faults caught divided by faults injected."),
          ("Regression test", "Running the same test again after every change to the rules.")]
    q = "How do we know the rules actually work?"
    f = d["faults"]
    if not f:
        return section("faults", "Rule testing", q, kw,
                       missing("No fault injection results yet.", "make faults"))
    injected = sum(x[2] for x in f["rows"])
    caught = sum(x[3] for x in f["rows"])
    rate = caught / injected if injected else 0
    trs = "".join(
        f'<tr><td>{badge("PASS" if c == i else "FAIL", FAULT_NAMES.get(name, name))}</td>'
        f'<td>{esc(rule)}</td><td class="n">{num(i)}</td><td class="n">{num(c)}</td></tr>'
        for name, rule, i, c in f["rows"])
    days = "".join(
        status_line("PASS", f"{day_long(dd)} was cut to {num(fl)} flights against a usual "
                            f"{num(med)}. The volume check flagged the day.", "Partial load caught")
        for dd, fl, med in f["days"])
    body = (f'<p class="stat"><span class="stat-val">{num(caught)} of {num(injected)}</span> '
            f'injected faults caught, a detection rate of {pct(rate, 0)}.</p>'
            '<table class="t"><thead><tr><th>Fault put into the data</th><th>Rule that should catch it</th>'
            f'<th class="n">Injected</th><th class="n">Caught</th></tr></thead><tbody>{trs}</tbody></table>'
            f'{days}<p class="note">The faults are synthetic, injected with a fixed seed into a sample '
            f'of real rows. They are test data, not findings about the real flights.</p>')
    return section("faults", "Rule testing", q, kw, body)


def trend_svg(trend: Sequence[dict], floor: float) -> str:
    pts = [(t["flight_date"], int(t["flights"]), float(t["weekday_median_flights"] or 0),
            t.get("day_failures")) for t in trend]
    ratios = [fl / med if med else 0.0 for _, fl, med, _ in pts]
    W, H, L, R, T, B = 760, 270, 46, 112, 16, 34
    pw, ph = W - L - R, H - T - B
    lo = min(0.7, floor - 0.1, min(ratios) - 0.05)
    hi = max(1.1, max(ratios) + 0.05)
    lo, hi = int(lo * 10) / 10, -(-int(hi * 100) // 10) / 10
    n = len(pts)

    def x(i):
        return L + (pw * i / (n - 1) if n > 1 else pw / 2)

    def y(v):
        return T + ph * (hi - v) / (hi - lo)

    out = [f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-label="Flights per day as a '
           f'share of the usual volume for that weekday. The table below lists every day.">']
    tick = lo
    while tick <= hi + 1e-9:
        yy = y(tick)
        out.append(f'<line class="grid" x1="{L}" x2="{L + pw}" y1="{yy:.1f}" y2="{yy:.1f}"/>'
                   f'<text x="{L - 8}" y="{yy + 4:.1f}" text-anchor="end">{tick * 100:.0f}%</text>')
        tick = round(tick + 0.1, 10)
    for i, (dd, *_rest) in enumerate(pts):
        if dd.day in (1, 8, 15, 22, 29):
            out.append(f'<text x="{x(i):.1f}" y="{H - 10}" text-anchor="middle">{day_short(dd)}</text>')
    fy = y(floor)
    out.append(f'<line class="ref" x1="{L}" x2="{L + pw}" y1="{fy:.1f}" y2="{fy:.1f}"/>'
               f'<text class="ref-label" x="{L + pw + 8}" y="{fy - 4:.1f}">Flag below</text>'
               f'<text class="ref-label" x="{L + pw + 8}" y="{fy + 11:.1f}">{floor * 100:.0f}% of usual</text>')
    path = " ".join(f'{"M" if i == 0 else "L"}{x(i):.1f},{y(v):.1f}' for i, v in enumerate(ratios))
    out.append(f'<path class="line" d="{path}"/>')
    low = min(range(n), key=lambda i: ratios[i])
    out.append(f'<circle class="dot" cx="{x(low):.1f}" cy="{y(ratios[low]):.1f}" r="4.5"/>'
               f'<text class="lab" x="{x(low):.1f}" y="{y(ratios[low]) + 20:.1f}" text-anchor="middle">'
               f'{day_short(pts[low][0])}, {ratios[low] * 100:.0f}%</text>')
    last = n - 1
    out.append(f'<circle class="dot" cx="{x(last):.1f}" cy="{y(ratios[last]):.1f}" r="4.5"/>'
               f'<text class="lab" x="{x(last) + 10:.1f}" y="{y(ratios[last]) + 4:.1f}">'
               f'{ratios[last] * 100:.0f}%</text>')
    for i, (dd, fl, med, fail) in enumerate(pts):
        if fail:
            out.append(f'<circle class="dot bad" cx="{x(i):.1f}" cy="{y(ratios[i]):.1f}" r="5"/>')
    out.append(f'<line id="cross" class="cross" x1="0" x2="0" y1="{T}" y2="{T + ph}" visibility="hidden"/>'
               '<circle id="hdot" class="dot" cx="0" cy="0" r="5" visibility="hidden"/>')
    step = pw / (n - 1) if n > 1 else pw
    for i, (dd, fl, med, fail) in enumerate(pts):
        tip = (f"{day_long(dd)}\n{num(fl)} flights\nUsual {dd:%A}: {num(round(med))}\n"
               f"{ratios[i] * 100:.0f}% of usual" + ("\nFlagged by the volume check" if fail else ""))
        out.append(f'<rect class="hit" x="{x(i) - step / 2:.1f}" y="{T}" width="{step:.1f}" '
                   f'height="{ph}" data-tip="{esc(tip)}" data-cx="{x(i):.1f}" data-cy="{y(ratios[i]):.1f}"/>')
    out.append("</svg>")
    return "".join(out)


def sec_volume(d: dict) -> str:
    kw = [("Volume check", "Comparing each day's row count with a normal day."),
          ("Threshold", "The line below which a day is flagged for review."),
          ("Partial load", "A day where only part of the data arrived, so every total for it is wrong.")]
    q = "Did every day arrive in full?"
    trend = d["trend"]
    if not trend:
        return section("volume", "Daily volume", q, kw, missing("No daily results yet.", "make run"))
    floor = d["volume_floor"]
    flagged = [t for t in trend if t.get("day_failures")]
    low = min(trend, key=lambda t: t["flights"] / t["weekday_median_flights"]
              if t["weekday_median_flights"] else 1)
    low_ratio = low["flights"] / low["weekday_median_flights"]
    explain = (f"Each day is compared with the median of the same weekday. The lowest day was "
               f"{day_long(low['flight_date'])} at {low_ratio * 100:.0f}% of a usual "
               f"{low['flight_date']:%A}, {'below' if low_ratio < floor else 'still above'} the "
               f"{floor * 100:.0f}% line.")
    verdict = (status_line("FAIL", explain, f"{len(flagged)} day{'s' if len(flagged) != 1 else ''} flagged")
               if flagged else status_line("PASS", explain, "No day flagged"))
    rows = "".join(
        f'<tr><td>{day_long(t["flight_date"])}</td><td class="n">{num(t["flights"])}</td>'
        f'<td class="n">{num(round(t["weekday_median_flights"] or 0))}</td>'
        f'<td class="n">{(t["flights"] / t["weekday_median_flights"] * 100 if t["weekday_median_flights"] else 0):.0f}%</td>'
        f'<td>{"Flagged" if t.get("day_failures") else ""}</td></tr>' for t in trend)
    body = (f'{verdict}{trend_svg(trend, floor)}'
            f'<details><summary>Show the numbers for every day</summary><div class="scroll">'
            f'<table class="t"><thead><tr><th>Day</th><th class="n">Flights</th>'
            f'<th class="n">Usual for the weekday</th><th class="n">Share</th><th>Result</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div></details>')
    return section("volume", "Daily volume", q, kw, body)


def sec_uat(d: dict) -> str:
    kw = [("UAT", "User acceptance testing: the business checks a new table before it goes live."),
          ("Acceptance criteria", "The written conditions the table must meet, agreed in advance."),
          ("Sign-off", "A named person accepts the table, with a date and a decision.")]
    q = "Is a new table from IT fit for business use?"
    results = d["uat"]
    if not results:
        return section("uat", "UAT", q, kw, missing("No tables to test yet.", "make run"))
    blocks = []
    for table, res in results:
        groups: Dict[str, List] = {}
        for r in res:
            groups.setdefault(r.item, []).append(r)
        counts = {k: sum(1 for r in res if r.status == k) for k in ("PASS", "FAIL", "MANUAL")}
        trs = []
        for item, rs in groups.items():
            st = worst([r.status for r in rs])
            done = sum(1 for r in rs if r.status == "PASS")
            label = UAT_ITEMS.get(item, rs[0].check)
            if st == "MANUAL":
                result = f'{len(rs)} to confirm'
            else:
                result = f'{done} of {len(rs)} pass'
            tip = "\n".join(f"{r.check}: {r.detail}" for r in rs)
            trs.append(f'<tr data-tip="{esc(tip)}"><td>{badge(st, label)}</td>'
                       f'<td class="n">{esc(result)}</td></tr>')
        verdict = ("Automated checks pass, waiting for business sign-off" if counts["FAIL"] == 0
                   else f'{counts["FAIL"]} automated check{"s" if counts["FAIL"] != 1 else ""} failing')
        blocks.append(f'<div class="uat"><h3><code>{esc(table)}</code></h3>'
                      f'<p class="note">{counts["PASS"]} passed, {counts["FAIL"]} failed, '
                      f'{counts["MANUAL"]} for a person to confirm. {esc(verdict)}.</p>'
                      f'<table class="t"><tbody>{"".join(trs)}</tbody></table></div>')
    body = (f'<p class="lead">The same checklist runs on every new or changed table. Automated '
            f'checks come first; the last step is always a person.</p><div class="two">{"".join(blocks)}</div>'
            '<p class="note">Hover a row to see each check and its result.</p>')
    return section("uat", "UAT", q, kw, body)


def sec_pii(d: dict) -> str:
    kw = [("PII", "Personally identifiable information: data that can point to one person."),
          ("Masking", "Hiding part of a value, such as s***@example.com."),
          ("Hashing", "Replacing a value with a code that cannot be reversed. Still personal data, "
                      "so access stays limited."),
          ("Data classification", "Public, Internal, Confidential or Restricted, set per column."),
          ("Least privilege", "Analysts get only the columns they need.")]
    q = "How is passenger data protected before analysts see it?"
    p = d["pii"]
    if not p:
        return section("pii", "Personal data", q, kw,
                       missing("No passenger data to check yet.", "make pii"))
    changed = [c for c in p["columns"] if c[2] != "keep"]
    kept = [c[0] for c in p["columns"] if c[2] == "keep"]
    cols = "".join(
        f'<tr><td><code>{esc(name)}</code></td><td>{esc(cls)}</td>'
        f'<td>{esc(TREATMENTS.get(treat, treat.title()))}</td></tr>'
        for name, cls, treat, _ in changed)
    if kept:
        cols += (f'<tr><td colspan="3"><span class="note">Kept as they are: '
                 f'{esc(", ".join(kept))}.</span></td></tr>')
    sample_head = "".join(f"<th>{esc(c)}</th>" for c in p["sample_cols"])
    sample_rows = "".join(
        "<tr>" + "".join(f"<td>{esc(str(v)[:10] + '…' if len(str(v)) > 20 else v)}</td>" for v in row)
        + "</tr>" for row in p["sample"])
    checks = "".join(status_line("PASS" if ok else "FAIL", name) for name, ok, _ in p["checks"])
    body = (f'<p class="lead">{num(p["passengers"])} synthetic passengers: generated names, '
            f'example.com emails and fake passport numbers. No real person is in this data.</p>'
            f'<div class="two"><div><h3>Restricted table <code>passenger_manifest</code></h3>'
            f'<div class="scroll"><table class="t"><thead><tr><th>Column</th><th>Class</th>'
            f'<th>In the analyst view</th></tr></thead><tbody>{cols}</tbody></table></div></div>'
            f'<div><h3>What an analyst sees <code>manifest_analyst_v</code></h3>'
            f'<div class="scroll"><table class="t small"><thead><tr>{sample_head}</tr></thead>'
            f'<tbody>{sample_rows}</tbody></table></div>'
            f'<h3>Automatic checks</h3>{checks}</div></div>')
    return section("pii", "Personal data", q, kw, body)


# ---------------------------------------------------------------- page

NAV = [("summary", "Summary"), ("health", "Report health"), ("recon", "Reconciliation"),
       ("dimensions", "Dimensions"), ("rules", "Rules"), ("faults", "Rule testing"),
       ("volume", "Daily volume"), ("uat", "UAT"), ("pii", "Personal data")]

CSS = """
:root{color-scheme:light;--plane:#f6f7f9;--surface:#fff;--ink:#191919;--ink2:#666;--hair:#e7e7e7;
--axis:#c2c2c2;--accent:#257de0;--accent-ink:#1b64be;--accent-wash:#eaf2fd;--critical:#dc3c3d}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:60px}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
body{margin:0;background:var(--surface);color:var(--ink);
font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--accent-ink)}
p{margin:0 0 12px}
code{font:13px ui-monospace,SFMono-Regular,Menlo,monospace;background:var(--plane);padding:1px 5px;border-radius:4px}
a:focus-visible,button:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.top{background:var(--plane);border-bottom:1px solid var(--hair)}
.wrap{max-width:1240px;margin:0 auto;padding:0 32px}
.top .wrap{padding-top:44px;padding-bottom:30px}
h1{font-size:34px;line-height:1.15;margin:0 0 10px;font-weight:650;letter-spacing:-.015em}
.lede{font-size:17px;color:var(--ink2);margin:0;max-width:68ch}
.scope{display:flex;flex-wrap:wrap;gap:6px 28px;margin:20px 0 0;padding:0;list-style:none;font-size:14px;color:var(--ink2)}
.scope b{color:var(--ink);font-weight:600}
.nav{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.97);border-bottom:1px solid var(--hair)}
.nav .wrap{display:flex;align-items:center;gap:2px;overflow-x:auto}
.nav a{padding:15px 10px 13px;color:var(--ink2);text-decoration:none;font-size:14px;white-space:nowrap;border-bottom:2px solid transparent}
.nav a:hover{color:var(--ink)}
.nav a.on{color:var(--ink);border-bottom-color:var(--accent)}
.nav button{margin-left:auto;flex:none;font:inherit;font-size:13px;color:var(--ink);background:var(--surface);
border:1px solid var(--axis);border-radius:6px;padding:6px 10px;cursor:pointer}
.nav button:hover{background:var(--plane)}
.sec{display:grid;grid-template-columns:240px minmax(0,1fr);gap:56px;padding:48px 0;border-bottom:1px solid var(--hair)}
.rail{position:sticky;top:76px;align-self:start}
.rail h2{font-size:22px;line-height:1.25;margin:0 0 8px;font-weight:650}
.rail .q{color:var(--ink2);margin:0 0 22px}
.kw-title{font-size:13px;font-weight:600;margin:0 0 4px}
.kws{list-style:none;margin:0;padding:0}
.kws li{padding:9px 0;border-top:1px solid var(--hair)}
.kw{display:block;font-weight:600;font-size:14px}
.kw-def{display:block;font-size:13px;line-height:1.45;color:var(--ink2);margin-top:2px}
.no-notes .kw-def{display:none}
.body{min-width:0}
.lead{font-size:16px;max-width:72ch}
.note{font-size:13px;color:var(--ink2)}
td .note{display:block;margin-top:2px}
h3{font-size:16px;font-weight:600;margin:28px 0 10px}
.body>h3:first-child,.uat>h3:first-child,.two>div>h3:first-child{margin-top:0}
.missing{background:var(--plane);border-radius:8px;padding:14px 16px;color:var(--ink2)}
.st{display:inline-flex;align-items:center;gap:7px;white-space:nowrap}
.ic{width:16px;height:16px;flex:none}
.t{width:100%;border-collapse:collapse;font-size:14px}
.t th{text-align:left;font-weight:600;font-size:13px;color:var(--ink2);padding:8px 14px 8px 0;border-bottom:1px solid var(--axis);vertical-align:bottom}
.t td{padding:11px 14px 11px 0;border-bottom:1px solid var(--hair);vertical-align:top}
.t .n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.t.small{font-size:13px}
.scroll{overflow-x:auto}
.hero{display:flex;align-items:center;gap:28px;padding-bottom:28px;border-bottom:1px solid var(--hair)}
.hero-val{font-size:72px;font-weight:650;line-height:1;letter-spacing:-.03em;margin:0}
.hero-label{font-size:18px;font-weight:600;margin:0 0 4px}
.hero-note{color:var(--ink2);margin:0;max-width:46ch}
.tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))}
.tile{padding:22px 20px 0;border-left:1px solid var(--hair)}
.tile:first-child{padding-left:0;border-left:0}
.tile-label{font-size:13px;color:var(--ink2);margin:0}
.tile-val{font-size:28px;font-weight:650;line-height:1.2;margin:6px 0 4px}
.tile-note{font-size:13px;color:var(--ink2);margin:0}
.health .rep b{display:block}
.attn{margin:6px 0 0;font-size:13px}
.attn.ok{color:var(--ink2)}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;margin-bottom:18px}
.num{padding:4px 0 4px 18px;border-left:4px solid var(--accent);display:flex;flex-direction:column;gap:6px;align-items:flex-start}
.num.shown{border-left-color:var(--critical)}
.num .lbl{font-size:14px;color:var(--ink2)}
.num .big{font-size:52px;font-weight:650;line-height:1;letter-spacing:-.02em}
.gap{font-size:16px;max-width:72ch}
.frac td:first-child{font-variant-numeric:tabular-nums}
.hit-row td{font-weight:600}
.tag{display:inline-block;margin-left:8px;font-size:12px;font-weight:600;color:var(--accent-ink);background:var(--accent-wash);border-radius:4px;padding:1px 6px}
.stat{font-size:16px}
.stat-val{font-size:28px;font-weight:650;margin-right:4px}
.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:40px}
.uat tr[data-tip]{cursor:default}
.line{display:flex;gap:8px;align-items:flex-start;max-width:76ch}
.line .ic{margin-top:3px}
.lead+.line,.line+.chart{margin-top:4px}
details{margin-top:18px}
summary{cursor:pointer;color:var(--accent-ink);font-weight:500;font-size:14px}
details[open] summary{margin-bottom:8px}
.chart{display:block;width:100%;height:auto;margin:8px 0 4px}
.chart text{font-size:12px;fill:var(--ink2);font-family:system-ui,-apple-system,"Segoe UI",sans-serif}
.chart .grid{stroke:var(--hair);stroke-width:1}
.chart .ref{stroke:var(--ink2);stroke-width:1.5;stroke-dasharray:6 4}
.chart .ref-label{fill:var(--ink2)}
.chart .lab{fill:var(--ink);font-weight:600}
.chart .line{fill:none;stroke:var(--accent);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.chart .dot{fill:var(--accent);stroke:#fff;stroke-width:2}
.chart .dot.bad{fill:var(--critical)}
.chart .hit{fill:transparent}
.chart .cross{stroke:var(--axis);stroke-width:1}
#tip{position:fixed;z-index:20;pointer-events:none;background:#191919;color:#fff;font-size:13px;line-height:1.45;
padding:8px 10px;border-radius:6px;white-space:pre-line;max-width:320px;box-shadow:0 6px 18px rgba(0,0,0,.18)}
footer{padding:36px 0 56px;font-size:13px;color:var(--ink2)}
footer p{max-width:90ch}
@media (max-width:1000px){.sec{grid-template-columns:1fr;gap:22px}.rail{position:static}
.two{grid-template-columns:1fr}.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}
.tile:nth-child(3){padding-left:0;border-left:0}.hero{flex-direction:column;align-items:flex-start;gap:10px}}
@media (max-width:600px){.wrap{padding:0 18px}.pair{grid-template-columns:1fr}.hero-val{font-size:56px}}
@media print{.nav,#tip{display:none}.sec{break-inside:avoid}.rail{position:static}details{display:none}}
"""

JS = """
(function(){
var tip=document.getElementById('tip'),cross=document.getElementById('cross'),hdot=document.getElementById('hdot');
function place(x,y){var w=tip.offsetWidth,h=tip.offsetHeight,l=x+14,t=y+14;
if(l+w>innerWidth-8)l=x-w-14;if(t+h>innerHeight-8)t=y-h-14;tip.style.left=l+'px';tip.style.top=t+'px';}
document.querySelectorAll('[data-tip]').forEach(function(el){
el.addEventListener('mouseenter',function(e){tip.textContent=el.getAttribute('data-tip');tip.hidden=false;place(e.clientX,e.clientY);
if(el.hasAttribute('data-cx')&&cross){cross.setAttribute('x1',el.dataset.cx);cross.setAttribute('x2',el.dataset.cx);
cross.setAttribute('visibility','visible');hdot.setAttribute('cx',el.dataset.cx);hdot.setAttribute('cy',el.dataset.cy);
hdot.setAttribute('visibility','visible');}});
el.addEventListener('mousemove',function(e){place(e.clientX,e.clientY);});
el.addEventListener('mouseleave',function(){tip.hidden=true;if(cross){cross.setAttribute('visibility','hidden');
hdot.setAttribute('visibility','hidden');}});});
var btn=document.getElementById('notes');
btn.addEventListener('click',function(){var off=document.body.classList.toggle('no-notes');
btn.setAttribute('aria-pressed',String(!off));btn.textContent=off?'Show keyword notes':'Hide keyword notes';});
var links={};document.querySelectorAll('.nav a').forEach(function(a){links[a.getAttribute('href').slice(1)]=a;});
if('IntersectionObserver' in window){var io=new IntersectionObserver(function(es){es.forEach(function(e){
if(e.isIntersecting){Object.keys(links).forEach(function(k){links[k].classList.toggle('on',k===e.target.id);});}});},
{rootMargin:'-45% 0px -50% 0px'});document.querySelectorAll('.sec').forEach(function(s){io.observe(s);});}
})();
"""


def render(d: dict, repo_url: str = "") -> str:
    s = d["summary"]
    scope_period = period(s["period_start"], s["period_end"]) if s else "no run yet"
    flights = f'{num(s["rows_total"])} real US flights' if s else "Real US flights"
    nav = "".join(f'<a href="#{sid}">{esc(label)}</a>' for sid, label in NAV)
    sections = "".join(fn(d) for fn in (sec_summary, sec_health, sec_recon, sec_dimensions,
                                        sec_rules, sec_faults, sec_volume, sec_uat, sec_pii))
    repo = f' Code: <a href="{esc(repo_url)}">{esc(repo_url)}</a>.' if repo_url else ""
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Flight data quality dashboard</title>'
        f'<style>{CSS}</style></head><body>'
        '<header class="top"><div class="wrap"><h1>Flight data quality</h1>'
        f'<p class="lede">{esc(flights)} from {esc(scope_period)}, checked by automated rules before '
        'they reach any report. This page shows what was checked, what was found and what happens next.</p>'
        '<ul class="scope"><li><b>Real:</b> flights from the US Bureau of Transportation Statistics</li>'
        '<li><b>Simulated:</b> Power BI refresh log and dashboard values</li>'
        '<li><b>Synthetic:</b> passenger data and injected faults</li></ul></div></header>'
        f'<nav class="nav" aria-label="Sections"><div class="wrap">{nav}'
        '<button id="notes" type="button" aria-pressed="true">Hide keyword notes</button></div></nav>'
        f'<main class="wrap">{sections}</main>'
        '<footer class="wrap"><p>Real: the flight records (BTS On-Time Performance) and every check on '
        'them. Simulated: the Power BI refresh history and the values the dashboards show, because '
        'there is no Power BI service in this project. Synthetic: the passenger manifest and the '
        f'injected faults.{repo}</p>'
        f'<p>Built from <code>data/out/flight_dq.duckdb</code> at {when(d["built_at"])}.</p></footer>'
        f'<div id="tip" role="tooltip" hidden></div><script>{JS}</script></body></html>'
    )
