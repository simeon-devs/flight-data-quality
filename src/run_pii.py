"""PII governance demo: synthetic manifest, masked analyst view, leak checks.

Needs the pipeline output first (flights_clean in the DuckDB file).
Example (from the project root):
  .venv/bin/python -I src/run_pii.py --db data/out/flight_dq.duckdb
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import duckdb  # noqa: E402

from dq import pii  # noqa: E402
from dq.backends import DuckDBBackend  # noqa: E402
from dq.cli_common import path_in_root  # noqa: E402

DEMO_SALT = "demo-salt-change-me"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=path_in_root("data", "out", "flight_dq.duckdb"))
    ap.add_argument("--classification", default=path_in_root("config", "data_classification.yaml"))
    ap.add_argument("--date", default="2026-09-15", help="flight date used for the manifest")
    ap.add_argument("--flights", type=int, default=60, help="number of flights to fill")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--report", default=path_in_root("reports", "pii_check.md"))
    args = ap.parse_args(argv)

    # The salt would come from a secret store in production.
    salt = os.environ.get("DQ_HASH_SALT", DEMO_SALT)
    backend = DuckDBBackend(duckdb.connect(args.db))
    n = pii.build_manifest(backend, args.date, args.flights, args.seed)
    pii.create_analyst_view(backend, salt)
    classification = pii.load_classification(args.classification)
    results = pii.run_pii_checks(backend, classification)

    sample = backend.query("SELECT * FROM manifest_analyst_v ORDER BY flight_number, passenger_key LIMIT 3")
    cols = [c for c, _ in backend.columns("manifest_analyst_v")]
    raw_cols = [c for c, _ in backend.columns("passenger_manifest")]

    md = ["# PII governance check (SYNTHETIC passenger data)", "",
          f"- Synthetic manifest: {n:,} passengers on {args.flights} real flights of {args.date} "
          f"(seed {args.seed}). Names, emails (example.com/.org/.net), phones (+1-555-01xx) and "
          "passport numbers (ZX...) are fake.",
          f"- Restricted table `passenger_manifest`: {', '.join(raw_cols)}",
          f"- Analyst view `manifest_analyst_v`: {', '.join(cols)}",
          f"- Hash salt: {'from DQ_HASH_SALT' if salt != DEMO_SALT else 'demo value (set DQ_HASH_SALT in real use)'}",
          "", "## Checks", "", "| Check | Result | Detail |", "|---|---|---|"]
    for name, ok, detail in results:
        md.append(f"| {name} | {'PASS' if ok else 'FAIL'} | {detail} |")
    md += ["", "## Sample of the analyst view", "", "| " + " | ".join(cols) + " |",
           "|" + "|".join("---" for _ in cols) + "|"]
    for r in sample:
        md.append("| " + " | ".join(str(v)[:16] + ("..." if len(str(v)) > 16 else "") for v in r) + " |")
    md.append("")

    os.makedirs(os.path.dirname(args.report), exist_ok=True)
    with open(args.report, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))
    print("\n".join(md))
    backend.con.close()
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
