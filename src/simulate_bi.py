"""Simulate what Power BI would report about each dashboard on the morning of a run.

For real, the monitor reads each report's refresh history and the value of each KPI visual
through the Power BI REST API ("Get Refresh History" and "Execute Queries"). Here both are
simulated so the monitor can run end to end:

  bi_refresh_log       report_id, refreshed_at, status, message
  bi_dashboard_values  report_id, kpi, value, captured_at

Dashboard values are computed from the real tables with each KPI's own SQL, so they match,
except for the planted defects in DEFECTS.

Example (from the project root):
  .venv/bin/python -I src/simulate_bi.py --db data/out/flight_dq.duckdb
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import duckdb  # noqa: E402

from dq import monitor  # noqa: E402
from dq.backends import DuckDBBackend  # noqa: E402
from dq.cli_common import path_in_root  # noqa: E402

# Refreshes on the morning of the run, per report: (time, status, message).
# Reports not listed refresh on time. Every report also refreshed fine the day before.
REFRESH_SCENARIO = {
    "OPS_OTP_DAILY": [("05:42", "Completed", "")],
    "OPS_CANCELLATIONS": [("05:30", "Failed", "Data source credentials expired")],
    "OPS_DELAY_CAUSES": [("06:40", "Completed", "")],
}
DEFAULT_REFRESH = [("05:45", "Completed", "")]

# Planted defect: the dashboard's OTP measure divides by completed flights
# (cancelled and diverted removed) instead of scheduled flights.
DEFECTS = {
    ("OPS_OTP_DAILY", "network_otp_latest_day"): """
        SELECT SUM(on_time_arrivals) * 1.0
               / SUM(scheduled_flights - cancelled_flights - diverted_flights)
        FROM rda_otp_daily
        WHERE flight_date = (SELECT MAX(flight_date) FROM rda_otp_daily)
    """,
}


def at(day: dt.date, hhmm: str) -> dt.datetime:
    hh, mm = (int(x) for x in hhmm.split(":"))
    return dt.datetime.combine(day, dt.time(hh, mm))


def simulate(backend, catalogue: dict, as_of: dt.datetime) -> None:
    today, yesterday = as_of.date(), as_of.date() - dt.timedelta(days=1)
    refresh_rows, value_rows = [], []
    for rep in catalogue["reports"]:
        rid = rep["id"]
        refresh_rows.append((rid, at(yesterday, "05:40"), "Completed", ""))
        for hhmm, status, message in REFRESH_SCENARIO.get(rid, DEFAULT_REFRESH):
            refresh_rows.append((rid, at(today, hhmm), status, message))
        for kpi in rep["kpis"]:
            sql = DEFECTS.get((rid, kpi["name"]), kpi["source_sql"])
            value = backend.query(sql)[0][0]
            value_rows.append((rid, kpi["name"], None if value is None else float(value), as_of))
    backend.write_rows("bi_refresh_log", [("report_id", "STRING"), ("refreshed_at", "TIMESTAMP"),
                                          ("status", "STRING"), ("message", "STRING")], refresh_rows)
    backend.write_rows("bi_dashboard_values", [("report_id", "STRING"), ("kpi", "STRING"),
                                               ("value", "DOUBLE"), ("captured_at", "TIMESTAMP")],
                       value_rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=path_in_root("data", "out", "flight_dq.duckdb"))
    ap.add_argument("--catalogue", default=path_in_root("config", "reports.yaml"))
    ap.add_argument("--as-of", default="2026-10-01T07:00", help="when the monitor runs (ISO time)")
    args = ap.parse_args(argv)
    backend = DuckDBBackend(duckdb.connect(args.db))
    catalogue = monitor.load_catalogue(args.catalogue)
    simulate(backend, catalogue, dt.datetime.fromisoformat(args.as_of))
    print(f"Simulated Power BI refresh log and dashboard values for {len(catalogue['reports'])} reports.")
    backend.con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
