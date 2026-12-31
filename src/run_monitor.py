"""Check every report in the catalogue: refreshed, fresh, numbers matching the source.

Example (from the project root):
  .venv/bin/python -I src/simulate_bi.py
  .venv/bin/python -I src/run_monitor.py
Writes the report_health and report_status tables, parquet copies and reports/report_health.md.
Exit code 1 when any report is RED, so a scheduler can raise an alert.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from decimal import Decimal
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import duckdb  # noqa: E402

from dq import monitor  # noqa: E402
from dq.backends import DuckDBBackend  # noqa: E402
from dq.cli_common import export_parquet, path_in_root  # noqa: E402
from dq.health_page import render  # noqa: E402


def _num(value) -> Optional[float]:
    return float(value) if isinstance(value, (int, float, Decimal)) else None


def latest_dq_score(backend) -> Optional[float]:
    try:
        rows = backend.query("SELECT overall_score FROM dq_run_summary ORDER BY run_ts DESC LIMIT 1")
    except Exception:
        return None
    return _num(rows[0][0]) if rows else None


def check_report(backend, rep: dict, as_of: dt.datetime, dq_score: Optional[float],
                 min_dq_score: float) -> monitor.ReportHealth:
    rid = rep["id"]  # validated as UPPER_SNAKE_CASE by load_catalogue, safe inside SQL
    results = []
    refreshes = backend.query(
        f"SELECT refreshed_at, status, message FROM bi_refresh_log WHERE report_id = '{rid}'")
    results.append(monitor.check_refresh(refreshes, as_of, rep["refresh_by"]))

    fresh = rep["freshness"]
    latest = backend.query(f"SELECT MAX({fresh['date_column']}) FROM {fresh['table']}")[0][0]
    if isinstance(latest, dt.datetime):
        latest = latest.date()
    results.append(monitor.check_freshness(latest, as_of.date(), fresh["max_lag_days"]))

    for kpi in rep["kpis"]:
        shown = backend.query(f"SELECT value FROM bi_dashboard_values "
                              f"WHERE report_id = '{rid}' AND kpi = '{kpi['name']}'")
        source = backend.query(kpi["source_sql"])[0][0]
        results.append(monitor.check_kpi(kpi["name"], _num(shown[0][0]) if shown else None,
                                         _num(source), kpi["tolerance"]))

    results.append(monitor.check_source_quality(dq_score, min_dq_score))
    return monitor.ReportHealth(rep, results, monitor.overall_status(results, rep["critical"]))


def run_all(backend, catalogue: dict, as_of: dt.datetime,
            min_dq_score: float = 0.99) -> List[monitor.ReportHealth]:
    dq_score = latest_dq_score(backend)
    return [check_report(backend, rep, as_of, dq_score, min_dq_score) for rep in catalogue["reports"]]


def save(backend, health: List[monitor.ReportHealth], as_of: dt.datetime) -> None:
    backend.write_rows(
        "report_health",
        [("as_of", "TIMESTAMP"), ("report_id", "STRING"), ("check_name", "STRING"),
         ("status", "STRING"), ("detail", "STRING")],
        [(as_of, h.report["id"], r.check, r.status, r.detail) for h in health for r in h.results])
    backend.write_rows(
        "report_status",
        [("as_of", "TIMESTAMP"), ("report_id", "STRING"), ("name", "STRING"), ("owner", "STRING"),
         ("critical", "BOOLEAN"), ("status", "STRING")],
        [(as_of, h.report["id"], h.report["name"], h.report["owner"], bool(h.report["critical"]),
          h.status) for h in health])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=path_in_root("data", "out", "flight_dq.duckdb"))
    ap.add_argument("--catalogue", default=path_in_root("config", "reports.yaml"))
    ap.add_argument("--as-of", default="2026-10-01T07:00", help="when the monitor runs (ISO time)")
    ap.add_argument("--min-dq-score", type=float, default=0.99)
    ap.add_argument("--out", default=path_in_root("reports", "report_health.md"))
    ap.add_argument("--export-dir", default=path_in_root("data", "out"), help="'' to skip parquet")
    args = ap.parse_args(argv)

    as_of = dt.datetime.fromisoformat(args.as_of)
    backend = DuckDBBackend(duckdb.connect(args.db))
    health = run_all(backend, monitor.load_catalogue(args.catalogue), as_of, args.min_dq_score)
    save(backend, health, as_of)
    if args.export_dir:
        export_parquet(backend, ["report_health", "report_status"], args.export_dir)
    page = render(health, as_of)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(page)
    print(page)
    backend.con.close()
    return 1 if any(h.status == "RED" for h in health) else 0


if __name__ == "__main__":
    sys.exit(main())
