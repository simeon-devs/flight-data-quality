"""Build the one-page data quality dashboard: reports/dashboard.html.

Example (from the project root):
  .venv/bin/python -I src/build_dashboard.py
Opens the database read only. Sections whose tables are missing say which make
target to run first, so the page can be built at any stage.
"""

from __future__ import annotations

import argparse
import datetime as dt
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import duckdb  # noqa: E402

from dq import dashboard, monitor, pii, uat  # noqa: E402
from dq.backends import DuckDBBackend  # noqa: E402
from dq.cli_common import path_in_root  # noqa: E402
from dq.rules import load_rules  # noqa: E402

REPO_URL = "https://github.com/simeon-devs/flight-data-quality"


def fault_results(path: str):
    """Injected and caught counts per fault type from the fault injection database."""
    if not os.path.exists(path):
        return None
    from inject_faults import DUPLICATES, FAULTS, evaluate

    backend = DuckDBBackend(duckdb.connect(path, read_only=True), create_macros=False)
    try:
        injected, caught, _also, _baseline = evaluate(backend)
        days = backend.query(
            "SELECT flight_date, flights, weekday_median_flights FROM dq_daily_flags "
            "WHERE f_VOL_DAILY_COUNT = 1 ORDER BY flight_date")
    finally:
        backend.con.close()
    expected = {k: v[1] or "VAL_ORIGIN_AIRPORT / VAL_DEST_AIRPORT" for k, v in FAULTS.items()}
    expected["duplicate"] = DUPLICATES[1]
    rows = [(name, expected[name], injected[name], caught[name]) for name in expected if injected[name]]
    return {"rows": rows, "days": days}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=path_in_root("data", "out", "flight_dq.duckdb"))
    ap.add_argument("--fault-db", default=path_in_root("data", "out", "synthetic", "fault_test.duckdb"))
    ap.add_argument("--catalogue", default=path_in_root("config", "reports.yaml"))
    ap.add_argument("--classification", default=path_in_root("config", "data_classification.yaml"))
    ap.add_argument("--rules", default=path_in_root("config", "rules.yaml"))
    ap.add_argument("--uat-dir", default=path_in_root("config", "uat"))
    ap.add_argument("--out", default=path_in_root("reports", "dashboard.html"))
    args = ap.parse_args(argv)

    _, params = load_rules(args.rules)
    specs = [uat.load_spec(p) for p in sorted(glob.glob(os.path.join(args.uat_dir, "*.yaml")))]
    backend = DuckDBBackend(duckdb.connect(args.db, read_only=True), create_macros=False)
    try:
        data = dashboard.collect(
            backend,
            catalogue=monitor.load_catalogue(args.catalogue),
            classification=pii.load_classification(args.classification),
            uat_specs=specs,
            faults=fault_results(args.fault_db),
            volume_floor=float(params.get("min_daily_volume_ratio", 0.8)),
            built_at=dt.datetime.now().replace(microsecond=0),
        )
    finally:
        backend.con.close()

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(dashboard.render(data, REPO_URL))
    print(f"Dashboard written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
