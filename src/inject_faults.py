"""Fault injection test: prove the rules catch known problems.

Takes a systematic sample of the real BTS file (every Nth row), injects
SYNTHETIC faults with a fixed seed, runs the same pipeline on the result and
reports how many injected faults each rule caught.

The output file is clearly labelled: its name starts with SYNTHETIC_ and two
extra columns (synthetic_fault, synthetic_expected_rule) mark every changed row.

Example (from the project root):
  .venv/bin/python -I src/inject_faults.py \
      --flights "data/raw/bts/On_Time_Reporting_Carrier_On_Time_Performance_(1987_present)_2026_9.csv" \
      --airports data/raw/openflights/airports.dat
"""

from __future__ import annotations

import argparse
import csv
import os
import random
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import duckdb  # noqa: E402

from dq import engine, load  # noqa: E402
from dq.backends import DuckDBBackend  # noqa: E402
from dq.cli_common import path_in_root  # noqa: E402
from dq.rules import load_rules  # noqa: E402

PARTIAL_LOAD_DAY = "2026-09-15"
PARTIAL_LOAD_DROP = 0.7

# fault type -> (rows to inject, expected rule)
FAULTS = {
    "null_required_field": (40, "COM_REQUIRED_FIELDS"),
    "unknown_airport_code": (40, None),  # VAL_ORIGIN_AIRPORT or VAL_DEST_AIRPORT, set per row
    "impossible_time": (40, "VAL_TIME_HHMM"),
    "cancelled_with_arrival": (20, "CON_CANCELLED_NO_ARRIVAL"),
    "delay_flag_mismatch": (20, "CON_DEP_DELAY_FLAG"),
    "non_positive_distance": (20, "VAL_DISTANCE_POSITIVE"),
    "date_outside_period": (20, "TIM_DATE_IN_PERIOD"),
    "origin_equals_dest": (10, "CON_ORIGIN_NOT_DEST"),
}
DUPLICATES = (40, "UNI_FLIGHT_KEY")


def read_sample(flights_csv: str, every: int):
    con = duckdb.connect()
    path = flights_csv.replace("'", "''")
    rel = con.execute(
        "SELECT * EXCLUDE (rn) FROM ("
        "  SELECT row_number() OVER () AS rn, * "
        f"  FROM read_csv('{path}', header = true, all_varchar = true)"
        f") WHERE rn % {int(every)} = 0 ORDER BY rn"
    )
    cols = [d[0] for d in rel.description]
    keep = [i for i, c in enumerate(cols) if not c.startswith("column")]  # drop empty trailing column
    rows = [[r[i] for i in keep] for r in rel.fetchall()]
    con.close()
    return [cols[i] for i in keep], rows


def inject(cols, rows, seed: int):
    rng = random.Random(seed)
    ix = {c: i for i, c in enumerate(cols)}
    fault = [None] * len(rows)
    expected = [None] * len(rows)

    def get(r, c):
        return rows[r][ix[c]]

    def put(r, c, v):
        rows[r][ix[c]] = v

    # Candidate rows: operated, not diverted, not on the partial load day.
    candidates = [i for i in range(len(rows))
                  if get(i, "FlightDate") != PARTIAL_LOAD_DAY
                  and get(i, "Cancelled") == "0.00" and get(i, "Diverted") == "0.00"]
    rng.shuffle(candidates)
    pool = iter(candidates)

    for name, (n, rule) in FAULTS.items():
        for _ in range(n):
            r = next(pool)
            fault[r], expected[r] = name, rule
            if name == "null_required_field":
                put(r, rng.choice(["Origin", "Dest", "CRSDepTime", "Distance",
                                   "Flight_Number_Reporting_Airline"]), None)
            elif name == "unknown_airport_code":
                col = rng.choice(["Origin", "Dest"])
                # a lower case code (a common load bug) or a code that does not exist
                bad = get(r, col).lower() if rng.random() < 0.5 else rng.choice(["ZZ9", "XQX", "Q1Q"])
                put(r, col, bad)
                expected[r] = "VAL_ORIGIN_AIRPORT" if col == "Origin" else "VAL_DEST_AIRPORT"
            elif name == "impossible_time":
                put(r, rng.choice(["CRSDepTime", "DepTime", "ArrTime"]),
                    rng.choice(["2575", "2460", "9999", "1290", "24:0", "7"]))
            elif name == "cancelled_with_arrival":
                put(r, "Cancelled", "1.00")
                put(r, "CancellationCode", "B")  # arrival fields are left in place
            elif name == "delay_flag_mismatch":
                put(r, "DepDel15", "0.00" if get(r, "DepDel15") == "1.00" else "1.00")
            elif name == "non_positive_distance":
                put(r, "Distance", rng.choice(["0.00", "-250.00"]))
            elif name == "date_outside_period":
                put(r, "FlightDate", rng.choice(["2026-08-31", "2026-10-01", "2025-09-15"]))
            elif name == "origin_equals_dest":
                put(r, "Dest", get(r, "Origin"))

    # Exact duplicates of untouched rows, appended at the end of the file.
    dup_sources = [next(pool) for _ in range(DUPLICATES[0])]
    extra = [list(rows[r]) for r in dup_sources]

    # Partial load: drop most rows of one day.
    day_rows = [i for i in range(len(rows)) if get(i, "FlightDate") == PARTIAL_LOAD_DAY]
    drop = set(rng.sample(day_rows, int(len(day_rows) * PARTIAL_LOAD_DROP)))

    out = [rows[i] + [fault[i], expected[i]] for i in range(len(rows)) if i not in drop]
    out += [r + ["duplicate", DUPLICATES[1]] for r in extra]
    return out, len(day_rows), len(drop)


def evaluate(backend):
    found = backend.query(
        "SELECT raw.synthetic_fault, raw.synthetic_expected_rule, r.critical_failures, r.warnings "
        "FROM flights_raw raw JOIN dq_row_results r ON raw.row_id = r.row_id")
    injected, caught, also = Counter(), Counter(), defaultdict(Counter)
    baseline = Counter()
    for fault, rule, crit, warn in found:
        failed = set((crit or "").split(",")) | set((warn or "").split(","))
        failed.discard("")
        if fault is None:
            for f in failed:
                baseline[f] += 1
            continue
        injected[fault] += 1
        if rule in failed:
            caught[fault] += 1
        for f in failed - {rule}:
            also[fault][f] += 1
    return injected, caught, also, baseline


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--flights", required=True)
    ap.add_argument("--airports", required=True)
    ap.add_argument("--overrides", default=path_in_root("config", "airport_overrides.csv"))
    ap.add_argument("--rules", default=path_in_root("config", "rules.yaml"))
    ap.add_argument("--every", type=int, default=25, help="keep every Nth row of the real file")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out-dir", default=path_in_root("data", "out", "synthetic"))
    ap.add_argument("--report", default=path_in_root("reports", "fault_injection.md"))
    args = ap.parse_args(argv)

    cols, rows = read_sample(args.flights, args.every)
    sample_size = len(rows)
    out_rows, day_total, day_dropped = inject(cols, rows, args.seed)

    os.makedirs(args.out_dir, exist_ok=True)
    csv_path = os.path.join(args.out_dir, "SYNTHETIC_bts_sample_with_faults.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, quoting=csv.QUOTE_MINIMAL)
        w.writerow(cols + ["synthetic_fault", "synthetic_expected_rule"])
        w.writerows([["" if v is None else v for v in r] for r in out_rows])

    db = os.path.join(args.out_dir, "fault_test.duckdb")
    if os.path.exists(db):
        os.remove(db)
    backend = DuckDBBackend(duckdb.connect(db))
    rules, params = load_rules(args.rules)
    load.load_duckdb(backend, csv_path, args.airports, args.overrides)
    summary = engine.run_pipeline(backend, rules, params)

    injected, caught, also, baseline = evaluate(backend)
    day_flag = backend.query(
        f"SELECT flights, weekday_median_flights, day_failures FROM dq_daily_trend "
        f"WHERE flight_date = DATE '{PARTIAL_LOAD_DAY}'")[0]
    other_days_flagged = backend.query(
        f"SELECT COUNT(*) FROM dq_daily_trend WHERE day_failures IS NOT NULL "
        f"AND flight_date <> DATE '{PARTIAL_LOAD_DAY}'")[0][0]

    names = list(FAULTS) + ["duplicate"]
    expected_rule = {k: v[1] or "VAL_ORIGIN_AIRPORT / VAL_DEST_AIRPORT" for k, v in FAULTS.items()}
    expected_rule["duplicate"] = DUPLICATES[1]
    total_inj, total_caught = sum(injected.values()), sum(caught.values())

    md = ["# Fault injection test (SYNTHETIC faults)", "",
          "All faults below were injected on purpose into a sample of the real file to test the rules. "
          "They are not findings about the real data.", "",
          f"- Sample: every {args.every}th row of the September 2026 BTS file = {sample_size:,} real rows",
          f"- Seed: {args.seed} (same seed, same faults)",
          f"- Synthetic file: `data/out/synthetic/{os.path.basename(csv_path)}` ({len(out_rows):,} rows)",
          f"- Rows quarantined in the test run: {summary['rows_quarantined']:,}", "",
          "## Row level faults", "",
          "| Fault | Expected rule | Injected | Caught | Detection rate | Other rules also triggered |",
          "|---|---|---|---|---|---|"]
    for k in names:
        others = ", ".join(f"{r} ({n})" for r, n in also[k].most_common()) or "none"
        rate = caught[k] / injected[k] if injected[k] else 0
        md.append(f"| {k} | {expected_rule[k]} | {injected[k]} | {caught[k]} | {rate:.0%} | {others} |")
    md.append(f"| **Total** | | **{total_inj}** | **{total_caught}** | "
              f"**{(total_caught / total_inj if total_inj else 0):.0%}** | |")
    md += ["", "## Day level fault", "",
           f"- Partial load: {day_dropped} of {day_total} rows for {PARTIAL_LOAD_DAY} were removed.",
           f"- That day now has {day_flag[0]} flights against a weekday median of {day_flag[1]:.0f}.",
           f"- Flagged by VOL_DAILY_COUNT: **{'yes' if day_flag[2] and 'VOL_DAILY_COUNT' in day_flag[2] else 'NO'}**",
           f"- Other days flagged: {other_days_flagged}", "",
           "## Untouched rows that were flagged", "",
           "Real issues already present in the sample (the same kinds found in the full file):", ""]
    if baseline:
        md += [f"- {r}: {n}" for r, n in baseline.most_common()]
    else:
        md.append("- none")
    md += ["", "Notes:",
           "- Some faults trigger more than one rule by design. For example, a date moved to October "
           "also breaks CON_DATE_PARTS, because Month still says 9.",
           "- A NULL value is reported once, by the completeness rule. Other rules skip NULLs so the "
           "same problem is not counted several times.",
           "- VAL_AIRPORT_MANUAL_REF on a faulty row is the real airport warning that row already had "
           "(it uses one of the override airports).",
           "- 100% here means each rule catches the faults it was written for. It does not mean every "
           "possible real problem would be caught: that depends on which rules exist.", ""]

    os.makedirs(os.path.dirname(args.report), exist_ok=True)
    with open(args.report, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))
    print("\n".join(md))
    backend.con.close()
    missed = total_inj - total_caught
    return 0 if missed == 0 and day_flag[2] else 1


if __name__ == "__main__":
    sys.exit(main())
