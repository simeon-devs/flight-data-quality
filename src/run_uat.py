"""Run the automatable UAT checklist items against a table.

Example (from the project root):
  .venv/bin/python -I src/run_uat.py --db data/out/flight_dq.duckdb --spec config/uat/rda_otp_daily.yaml
Exit code 0 when every automated item passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import duckdb  # noqa: E402

from dq import pii, uat  # noqa: E402
from dq.backends import DuckDBBackend  # noqa: E402
from dq.cli_common import path_in_root  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=path_in_root("data", "out", "flight_dq.duckdb"))
    ap.add_argument("--spec", required=True, help="UAT spec YAML (config/uat/...)")
    ap.add_argument("--classification", default=path_in_root("config", "data_classification.yaml"))
    ap.add_argument("--out", help="also write the result to this text file")
    args = ap.parse_args(argv)

    backend = DuckDBBackend(duckdb.connect(args.db))
    spec = uat.load_spec(args.spec)
    results = uat.run_uat(backend, spec, pii.load_classification(args.classification))
    text = uat.format_results(spec["table"], results)
    print(text)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    backend.con.close()
    return 1 if any(r.status == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
