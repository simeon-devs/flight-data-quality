"""Run the data quality pipeline locally with DuckDB.

Example (from the project root):
  .venv/bin/python -I src/run_pipeline.py \
      --flights "data/raw/bts/On_Time_Reporting_Carrier_On_Time_Performance_(1987_present)_2026_9.csv" \
      --airports data/raw/openflights/airports.dat
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import duckdb  # noqa: E402

from dq import engine, load, report  # noqa: E402
from dq.backends import DuckDBBackend  # noqa: E402
from dq.cli_common import export_parquet, path_in_root, period_params  # noqa: E402
from dq.rules import load_rules  # noqa: E402

EXPORT_TABLES = ["flights_clean", "flights_quarantine", "dq_scorecard", "dq_dimension_scores",
                 "dq_daily_trend", "dq_run_summary", "rda_otp_daily"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--flights", required=True, help="BTS on-time CSV file")
    ap.add_argument("--airports", required=True, help="OpenFlights airports.dat")
    ap.add_argument("--overrides", default=path_in_root("config", "airport_overrides.csv"),
                    help="reviewed airport codes missing from OpenFlights")
    ap.add_argument("--no-overrides", action="store_true", help="use the OpenFlights list only")
    ap.add_argument("--rules", default=path_in_root("config", "rules.yaml"))
    ap.add_argument("--period", help="YYYY-MM, overrides the period in the rules file")
    ap.add_argument("--db", default=path_in_root("data", "out", "flight_dq.duckdb"))
    ap.add_argument("--export-dir", default=path_in_root("data", "out"),
                    help="where to write Parquet copies of the output tables")
    ap.add_argument("--report", default=path_in_root("reports", "dq_report.md"),
                    help="markdown report path ('' to skip)")
    ap.add_argument("--no-chart", action="store_true", help="skip the chart image")
    ap.add_argument("--title", help="report title")
    args = ap.parse_args(argv)

    params_override = period_params(args.period) if args.period else {}
    rules, params = load_rules(args.rules, params_override)
    overrides = "" if args.no_overrides else args.overrides
    month = dt.date.fromisoformat(str(params["period_start"])).strftime("%B %Y")
    title = args.title or f"Flight data quality report: US domestic flights (BTS), {month}"

    os.makedirs(os.path.dirname(os.path.abspath(args.db)), exist_ok=True)
    if os.path.exists(args.db):
        os.remove(args.db)  # every run starts from the raw file
    backend = DuckDBBackend(duckdb.connect(args.db))

    t0 = time.time()
    load.load_duckdb(backend, args.flights, args.airports, overrides)
    print(f"Loaded {backend.query('SELECT COUNT(*) FROM flights_raw')[0][0]:,} raw rows "
          f"in {time.time() - t0:.1f}s")
    summary = engine.run_pipeline(backend, rules, params)
    print(f"Pipeline finished in {time.time() - t0:.1f}s")

    if args.export_dir:
        export_parquet(backend, EXPORT_TABLES, args.export_dir)
    if args.report:
        os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
        chart = None
        if not args.no_chart:
            chart = os.path.splitext(args.report)[0] + "_daily.png"
            report.write_chart(backend, chart, float(params.get("min_daily_volume_ratio", 0.8)))
        report.write_report(backend, args.report, title, load.read_overrides(overrides),
                            os.path.basename(chart) if chart else None)
        print(f"Report: {args.report}")

    print()
    print(f"Rows checked:      {summary['rows_total']:,}")
    print(f"Overall score:     {summary['overall_score'] * 100:.3f}%")
    print(f"Clean rows:        {summary['rows_clean']:,}")
    print(f"Quarantined rows:  {summary['rows_quarantined']:,}")
    print(f"Rows w/ warnings:  {summary['rows_with_warnings']:,}")
    print(f"Days flagged:      {summary['days_flagged']}")
    print()
    for r in backend.query("SELECT rule_id, severity, rows_failed, rows_checked, status FROM dq_scorecard "
                           "WHERE rows_failed > 0 ORDER BY rows_failed DESC"):
        print(f"  {r[4]:<5} {r[0]:<24} {r[2]:>8,} of {r[3]:,}")
    backend.con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
