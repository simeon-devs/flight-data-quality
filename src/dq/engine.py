"""The data quality pipeline. Runs the same SQL on DuckDB or Databricks.

Steps (after load.py has created the bronze tables):
  1. stage    flights_raw -> flights_staged (typed), ref_airports, helper views
  2. check    one 0/1/NULL flag per rule and row -> dq_row_flags, dq_daily_flags
  3. split    flights_clean (no critical failure) and flights_quarantine (with rule ids)
  4. score    dq_scorecard (per rule), dq_dimension_scores (per dimension + Overall),
              dq_daily_trend, dq_run_summary
  5. publish  rda_otp_daily, a curated reporting table built from flights_clean
"""

from __future__ import annotations

import datetime as dt
import os
from typing import Dict, List

from .backends import run_script
from .rules import Rule, render

SQL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "sql")


def read_sql(name: str, params: Dict[str, object] = None, sql_dir: str = SQL_DIR) -> str:
    with open(os.path.join(sql_dir, name), encoding="utf-8") as fh:
        text = fh.read()
    return render(text, params or {})


def _date(value) -> dt.date:
    return value if isinstance(value, dt.date) else dt.date.fromisoformat(str(value))


def write_calendar(backend, period_start, period_end) -> None:
    start, end = _date(period_start), _date(period_end)
    days = [(start + dt.timedelta(days=i)) for i in range((end - start).days + 1)]
    # isoweekday(): Monday = 1 ... Sunday = 7, the same coding as BTS DayOfWeek.
    backend.write_rows(
        "ref_calendar",
        [("flight_date", "DATE"), ("day_of_week", "INT")],
        [(d, d.isoweekday()) for d in days],
    )


def flag_expr(rule: Rule) -> str:
    """1 = failed, 0 = passed, NULL = out of scope (not checked)."""
    return (
        f"CASE WHEN ({rule.scope}) THEN "
        f"(CASE WHEN ({rule.fail_if}) THEN 1 ELSE 0 END) END AS {rule.flag_col}"
    )


def failed_list_expr(rules: List[Rule]) -> str:
    """Comma separated ids of the failed rules, NULL when none failed."""
    if not rules:
        return "CAST(NULL AS STRING)"
    parts = ", ".join(f"CASE WHEN {r.flag_col} = 1 THEN '{r.id}' END" for r in rules)
    return f"NULLIF(concat_ws(',', {parts}), '')"


def stage(backend, params: Dict[str, object], sql_dir: str = SQL_DIR) -> None:
    run_script(backend, read_sql("staging.sql", params, sql_dir))
    run_script(backend, read_sql("ref_airports.sql", params, sql_dir))
    run_script(backend, read_sql("enriched.sql", params, sql_dir))
    write_calendar(backend, params["period_start"], params["period_end"])
    run_script(backend, read_sql("daily.sql", params, sql_dir))


def check(backend, rules: List[Rule]) -> None:
    flight_rules = [r for r in rules if r.target == "flights"]
    daily_rules = [r for r in rules if r.target == "daily"]

    flags = ",\n  ".join(flag_expr(r) for r in flight_rules)
    backend.execute(
        f"CREATE OR REPLACE TABLE dq_row_flags AS\nSELECT row_id, FlightDate,\n  {flags}\nFROM flights_enriched"
    )
    crit = [r for r in flight_rules if r.severity == "critical"]
    warn = [r for r in flight_rules if r.severity == "warning"]
    backend.execute(
        "CREATE OR REPLACE TABLE dq_row_results AS\n"
        f"SELECT row_id, FlightDate,\n  {failed_list_expr(crit)} AS critical_failures,\n"
        f"  {failed_list_expr(warn)} AS warnings\nFROM dq_row_flags"
    )

    daily_flags = ",\n  ".join(flag_expr(r) for r in daily_rules)
    select_daily = f"flight_date, flights, weekday_median_flights{',' if daily_rules else ''}\n  {daily_flags}"
    backend.execute(f"CREATE OR REPLACE TABLE dq_daily_flags AS\nSELECT {select_daily}\nFROM flights_daily")


def split(backend) -> None:
    backend.execute(
        "CREATE OR REPLACE TABLE flights_clean AS "
        "SELECT s.*, r.warnings AS dq_warnings "
        "FROM flights_staged s JOIN dq_row_results r ON s.row_id = r.row_id "
        "WHERE r.critical_failures IS NULL"
    )
    backend.execute(
        "CREATE OR REPLACE TABLE flights_quarantine AS "
        "SELECT r.critical_failures AS failed_rules, r.warnings AS warning_rules, s.* "
        "FROM flights_staged s JOIN dq_row_results r ON s.row_id = r.row_id "
        "WHERE r.critical_failures IS NOT NULL"
    )


SCORECARD_COLUMNS = [
    ("run_ts", "TIMESTAMP"), ("period_start", "DATE"), ("period_end", "DATE"),
    ("rule_id", "STRING"), ("dimension", "STRING"), ("severity", "STRING"),
    ("target", "STRING"), ("description", "STRING"),
    ("rows_checked", "BIGINT"), ("rows_failed", "BIGINT"), ("pass_rate", "DOUBLE"),
    ("status", "STRING"),
]

SUMMARY_COLUMNS = [
    ("run_ts", "TIMESTAMP"), ("period_start", "DATE"), ("period_end", "DATE"),
    ("rows_total", "BIGINT"), ("rows_clean", "BIGINT"), ("rows_quarantined", "BIGINT"),
    ("rows_with_warnings", "BIGINT"), ("days_flagged", "BIGINT"),
    ("rules_total", "BIGINT"), ("rules_failing", "BIGINT"), ("overall_score", "DOUBLE"),
]


def _counts(backend, table: str, rules: List[Rule]) -> Dict[str, tuple]:
    if not rules:
        return {}
    exprs = ", ".join(
        f"COUNT({r.flag_col}), COALESCE(SUM({r.flag_col}), 0)" for r in rules
    )
    row = backend.query(f"SELECT {exprs} FROM {table}")[0]
    return {r.id: (int(row[2 * i]), int(row[2 * i + 1])) for i, r in enumerate(rules)}


def status_of(severity: str, checked: int, failed: int) -> str:
    if checked == 0:
        return "NOT CHECKED"
    if failed == 0:
        return "PASS"
    return "FAIL" if severity == "critical" else "WARN"


def score(backend, rules: List[Rule], params: Dict[str, object], run_ts: dt.datetime = None) -> dict:
    run_ts = run_ts or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, microsecond=0)
    p_start, p_end = _date(params["period_start"]), _date(params["period_end"])

    counts = _counts(backend, "dq_row_flags", [r for r in rules if r.target == "flights"])
    counts.update(_counts(backend, "dq_daily_flags", [r for r in rules if r.target == "daily"]))

    rows = []
    for r in rules:
        checked, failed = counts[r.id]
        pass_rate = (1.0 - failed / checked) if checked else None
        rows.append((run_ts, p_start, p_end, r.id, r.dimension, r.severity, r.target,
                     r.description, checked, failed, pass_rate,
                     status_of(r.severity, checked, failed)))
    backend.write_rows("dq_scorecard", SCORECARD_COLUMNS, rows)

    # Dimension score = average pass rate of its rules; Overall = average of dimensions.
    backend.execute(
        "CREATE OR REPLACE TABLE dq_dimension_scores AS "
        "WITH d AS ("
        "  SELECT dimension, CAST(COUNT(*) AS BIGINT) AS rules, "
        "         CAST(SUM(CASE WHEN rows_failed > 0 THEN 1 ELSE 0 END) AS BIGINT) AS rules_failing, "
        "         CAST(SUM(rows_failed) AS BIGINT) AS rows_failed, AVG(pass_rate) AS score "
        "  FROM dq_scorecard GROUP BY dimension"
        ") "
        "SELECT dimension, rules, rules_failing, rows_failed, score FROM d "
        "UNION ALL "
        "SELECT 'Overall', CAST(SUM(rules) AS BIGINT), CAST(SUM(rules_failing) AS BIGINT), "
        "       CAST(SUM(rows_failed) AS BIGINT), AVG(score) FROM d"
    )

    backend.execute(
        "CREATE OR REPLACE TABLE dq_daily_trend AS "
        "SELECT d.flight_date, d.flights, d.weekday_median_flights, "
        "       CAST(COALESCE(r.rows_quarantined, 0) AS BIGINT) AS rows_quarantined, "
        "       CAST(COALESCE(r.rows_with_warnings, 0) AS BIGINT) AS rows_with_warnings, "
        "       CASE WHEN d.flights > 0 THEN 1 - COALESCE(r.rows_quarantined, 0) / d.flights END AS clean_rate, "
        f"      {failed_list_expr([r for r in rules if r.target == 'daily'])} AS day_failures "
        "FROM dq_daily_flags d "
        "LEFT JOIN ("
        "  SELECT FlightDate, "
        "         SUM(CASE WHEN critical_failures IS NOT NULL THEN 1 ELSE 0 END) AS rows_quarantined, "
        "         SUM(CASE WHEN warnings IS NOT NULL THEN 1 ELSE 0 END) AS rows_with_warnings "
        "  FROM dq_row_results GROUP BY FlightDate"
        ") r ON r.FlightDate = d.flight_date"
    )

    total, quarantined, warned = backend.query(
        "SELECT COUNT(*), "
        "SUM(CASE WHEN critical_failures IS NOT NULL THEN 1 ELSE 0 END), "
        "SUM(CASE WHEN warnings IS NOT NULL THEN 1 ELSE 0 END) FROM dq_row_results"
    )[0]
    total, quarantined, warned = int(total), int(quarantined or 0), int(warned or 0)
    days_flagged = int(backend.query(
        "SELECT COUNT(*) FROM dq_daily_trend WHERE day_failures IS NOT NULL")[0][0])
    overall = backend.query("SELECT score FROM dq_dimension_scores WHERE dimension = 'Overall'")[0][0]
    summary = {
        "run_ts": run_ts, "period_start": p_start, "period_end": p_end,
        "rows_total": total, "rows_clean": total - quarantined,
        "rows_quarantined": quarantined, "rows_with_warnings": warned,
        "days_flagged": days_flagged, "rules_total": len(rules),
        "rules_failing": sum(1 for x in rows if x[9] > 0),
        "overall_score": float(overall) if overall is not None else None,
    }
    backend.write_rows("dq_run_summary", SUMMARY_COLUMNS, [tuple(summary[c] for c, _ in SUMMARY_COLUMNS)])
    return summary


def publish(backend, params: Dict[str, object], sql_dir: str = SQL_DIR) -> None:
    run_script(backend, read_sql("rda_otp_daily.sql", params, sql_dir))


def run_pipeline(backend, rules: List[Rule], params: Dict[str, object], sql_dir: str = SQL_DIR) -> dict:
    """Run every step after loading. Returns the run summary."""
    stage(backend, params, sql_dir)
    check(backend, rules)
    split(backend)
    summary = score(backend, rules, params)
    publish(backend, params, sql_dir)
    return summary
