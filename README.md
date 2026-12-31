# Flight data quality checks

Rule based data quality checks for airline operations data, run on one month of
real US flight records (US DOT BTS on-time performance, September 2026, 570,266 flights).

Operations dashboards (on-time performance, delays, cancellations) are only as good as the
tables behind them. This project shows the routine work of keeping those tables trustworthy:

- assess and audit a table against written rules (completeness, validity, uniqueness,
  consistency, timeliness)
- split the data into a **clean** table and a **quarantine** table that records why each row failed
- publish a **scorecard** per rule and per dimension, an overall score and a **daily trend**
- build a curated reporting table only from clean rows, and **UAT test** it like a new table from IT
- handle **personal data** safely: classification, a masked analyst view and automatic leak checks
- prove the rules work with a seeded **fault injection** test

The same SQL and the same rule file run locally on DuckDB and on Databricks (Delta tables,
Unity Catalog).

## What it checks

22 rules in one file, [`config/rules.yaml`](config/rules.yaml). Each rule has an id, a
dimension, a severity, a description, an optional scope and a SQL condition.

| Dimension | Rules | Examples |
|---|---|---|
| Completeness | 4 | Required fields present. Business aware: cancelled flights are allowed to have no departure, arrival or tail number |
| Validity | 8 | Airport codes exist in the OpenFlights list; HHMM times valid (BTS uses 2400 for midnight); Cancelled/Diverted in {0,1}; cancellation code A to D; distance > 0; delays in a plausible range |
| Uniqueness | 1 | One row per flight key (date, airline, flight number, origin, destination, scheduled departure) |
| Consistency | 7 | Cancelled flights have no arrival data; DepDel15/ArrDel15 agree with the delay minutes; delay causes add up to the arrival delay; origin differs from destination; Year/Month/Day match FlightDate; one code per DOT airport ID |
| Timeliness | 2 | Every date is inside the reporting month; no day has less than 80% of the usual flight count for that weekday |

Severity decides what happens to a row:

- **critical**: the row goes to `flights_quarantine` with the ids of the rules it failed,
  and is left out of reporting tables
- **warning**: the row stays in `flights_clean`; the rule ids are kept in its `dq_warnings` column

A rule only checks the rows in its scope. For example, the cancellation code rule only
looks at cancelled flights, so its pass rate is measured on 4,864 rows, not 570,266.

## Results on September 2026

Full report: [`reports/dq_report.md`](reports/dq_report.md).

| | |
|---|---|
| Rows checked | 570,266 |
| Overall quality score | 99.981% (average of the five dimension scores) |
| Clean rows | 570,266 (100%) |
| Quarantined rows | 0 |
| Rows kept with a warning | 4,309 |
| Days with low volume | 0 of 30 |

The BTS file is published after validation, so it is mostly clean. What the checks found:

1. **Airport reference gaps (4,252 flights).** On the first run, using the OpenFlights list
   only, 4,252 flights (0.75%) were quarantined because four airport codes were unknown:
   DJT (3,777 flight ends), XWA (271), EAR (160) and HEZ (44). Investigation showed the
   flights were right and the reference list was out of date: BTS reports DOT airport
   ID 14027 (West Palm Beach) as DJT while OpenFlights still lists it as PBI; XWA is the
   newer Williston airport, while OpenFlights only has the old ISN; EAR and HEZ are small
   airports missing from OpenFlights. The four codes were added to a reviewed override
   list ([`config/airport_overrides.csv`](config/airport_overrides.csv)) with the reason for
   each. A warning rule (`VAL_AIRPORT_MANUAL_REF`) keeps these flights visible until the
   reference source is fixed. First run report:
   [`reports/dq_report_without_overrides.md`](reports/dq_report_without_overrides.md).
2. **Extreme delays (46 flights).** Departure or arrival delay over 24 hours, up to 2,537
   minutes (about 42 hours); 34 of them are American Airlines. They can be real, so they are
   flagged for review, not removed.
3. **Delay causes that do not add up (12 flights).** All 12 are Southwest flights that
   arrived 124 to 284 minutes late but have all five delay cause fields set to 0. On-time
   numbers are fine; delay cause analysis would be wrong for these flights.

Things that look wrong but are not, and are handled by scope instead of being flagged:
607 cancelled flights have no tail number, 228 cancelled flights have a departure time
(they left the gate before being cancelled), and 1,620 diverted flights have an arrival
time but no arrival delay (BTS leaves ArrDelay empty for all diverted flights).

The curated table `rda_otp_daily` (360 rows: 30 days x 12 airlines) reconciles exactly
with `flights_clean` (570,266 scheduled, 4,864 cancelled) and passes every automated UAT
item ([`reports/uat_rda_otp_daily.txt`](reports/uat_rda_otp_daily.txt)). On-time arrival rate
for the month: 76.2% (on-time arrivals / scheduled flights).

**Fault injection** ([`reports/fault_injection.md`](reports/fault_injection.md)): on a 22,810 row
sample with 250 injected faults (duplicates, nulls, unknown and lower case airport codes,
impossible times, cancelled flights with arrival data, flag mismatches, bad distances,
out of period dates, origin = destination), every fault was caught by the intended rule. A
simulated partial load (70% of one day's rows removed) was flagged by `VOL_DAILY_COUNT`.
These faults are synthetic and labelled as such.

**PII** ([`reports/pii_check.md`](reports/pii_check.md)): all checks pass on the synthetic
manifest (1,184 fake passengers on 60 real flights).

## Power BI report

[`powerbi/`](powerbi/) holds a three page Power BI report on the pipeline outputs: on-time
performance, data quality, and a reconciliation page that proves the report matches the SQL
(82.72% on 30 Sep in both). It is saved as a Power BI project, so the star schema model,
the DAX measures, a row-level security role and every visual are text files in Git.
Details and how to open it: [`powerbi/README.md`](powerbi/README.md).

![On-time performance page](powerbi/screenshots/1-on-time-performance.png)

## How it works

```
raw CSV --> flights_raw (all text, as received)
              |  sql/staging.sql: trim, empty -> NULL, TRY_CAST to types
              v
           flights_staged --> flights_enriched (helper columns: airport lookups, duplicate rank)
              |  one 1/0/NULL flag per rule and row (NULL = rule does not apply)
              v
           dq_row_flags --> dq_row_results (failed rule ids per row)
              |
              |-- flights_clean        (no critical failure, keeps warning ids)
              |-- flights_quarantine   (critical failures, with rule ids)
              |-- dq_scorecard, dq_dimension_scores, dq_daily_trend, dq_run_summary
              `-- rda_otp_daily        (reporting table built from flights_clean)
```

- A row fails a rule when the condition is TRUE. A NULL result counts as not failed,
  because missing values are reported once, by the completeness rules.
- Pass rate = 1 - failed / checked. Dimension score = average pass rate of its rules.
  Overall score = average of the dimension scores.
- Engine specific code is limited to loading files (`src/dq/load.py`) and a thin backend
  wrapper (`src/dq/backends.py`). DuckDB gets two small macros (`regexp_like`, `sha2`) so the
  rule SQL is identical on both engines.

## Run locally

Needs Python 3.9 or newer.

```bash
cd flight-data-quality
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# download the data (about 28 MB zipped); raw data is never committed
make data

# pipeline: writes data/out/flight_dq.duckdb, Parquet files and reports/dq_report.md
.venv/bin/python -I src/run_pipeline.py \
  --flights "data/raw/bts/On_Time_Reporting_Carrier_On_Time_Performance_(1987_present)_2026_9.csv" \
  --airports data/raw/openflights/airports.dat

.venv/bin/python -I src/run_pii.py --db data/out/flight_dq.duckdb
.venv/bin/python -I src/run_uat.py --db data/out/flight_dq.duckdb --spec config/uat/rda_otp_daily.yaml
.venv/bin/python -I src/inject_faults.py \
  --flights "data/raw/bts/On_Time_Reporting_Carrier_On_Time_Performance_(1987_present)_2026_9.csv" \
  --airports data/raw/openflights/airports.dat
.venv/bin/python -m pytest
```

Or `make setup data all`. The full run takes under a minute on a laptop.

Other month: download it, then pass `--period YYYY-MM` to `run_pipeline.py`.

## Run on Databricks Free Edition

The notebooks in `notebooks/` use the same `src/`, `sql/` and `config/` files, so the repo
must be opened as a Git folder.

1. Sign up for Databricks Free Edition and open the workspace.
2. Push this repo to GitHub. In Databricks go to **Workspace > Create > Git folder**, paste
   the repo URL and create it.
3. Open `notebooks/01_setup_and_ingest`, attach **Serverless** compute and run the first three
   cells. They create the schema `workspace.flight_dq` and the volume `raw`, and print the
   volume path `/Volumes/workspace/flight_dq/raw`.
4. Upload the data: **Catalog > workspace > flight_dq > Volumes > raw > Upload to this volume**.
   Upload `airports.dat` and either the BTS CSV (246 MB) or the BTS zip (28 MB; then set the
   `bts_file` widget to the zip name and the notebook extracts it).
5. Run the rest of notebook 01. It loads `flights_raw`, `ref_openflights_airports` and
   `ref_airport_overrides` as Delta tables. Expected: 570,266 flights.
6. Run `02_data_quality`. It creates the clean, quarantine, scorecard, trend and reporting
   tables and shows the scorecard.
7. Run `03_pii_governance` (synthetic manifest, masked view, PII checks) and `04_uat`
   (UAT on `rda_otp_daily`; set the `spec` widget to `flights_clean.yaml` for the other table).
8. Optional dashboard: **New > Dashboard**. Add datasets `SELECT * FROM workspace.flight_dq.dq_dimension_scores`,
   `... dq_scorecard` and `... dq_daily_trend`. Add a counter for the Overall score, a bar
   chart of `rows_failed` by `rule_id`, and a line chart of `flights` and `rows_with_warnings`
   by `flight_date`.

Notes: the notebooks were written for Databricks serverless compute and use only Delta
tables, views, volumes and standard SQL functions (`try_cast`, `regexp_like`, `sha2`,
`median`). Masking uses a view, not column mask policies. Each notebook starts with
`%pip install pyyaml`, which does nothing if PyYAML is already installed.

## Project structure

```
config/
  rules.yaml                 the 22 rules and their parameters
  airport_overrides.csv      reviewed airport codes missing from OpenFlights
  data_classification.yaml   classification of every column (PII or not, and why)
  uat/                       UAT specs for rda_otp_daily and flights_clean
sql/                         shared SQL: staging, reference data, helper views, reporting table, masked view
src/
  dq/                        rules loader, engine, loaders, PII, UAT, report
  run_pipeline.py            local pipeline (DuckDB)
  inject_faults.py           seeded fault injection test
  run_pii.py                 synthetic manifest, masked view, PII checks
  run_uat.py                 UAT runner
notebooks/                   Databricks notebooks 01 to 04
powerbi/                     Power BI project: semantic model (TMDL) and report pages
tests/                       pytest on small in-memory fixtures
docs/UAT_CHECKLIST.md        checklist for accepting a new table from IT
reports/                     generated reports (committed)
data/raw/, data/out/         downloaded data and outputs (not committed)
```

## Design choices

- **Rules as data.** Adding or changing a check means editing `rules.yaml`, not code. Each
  rule is one SQL expression that a reviewer can read.
- **Raw kept as text.** The bronze table stores the file exactly as received; typing happens in
  one SQL step, and a value that cannot be read becomes NULL and is caught as missing.
- **Quarantine, not delete.** Bad rows are kept with the reason, so they can be fixed and
  reloaded, and nothing disappears silently. `clean + quarantine = raw` is checked in UAT.
- **Fix the cause.** The airport finding was a reference data problem. The fix was a reviewed,
  documented override list and a rule that keeps it visible, not a looser rule.
- **Synthetic personal data.** BTS has no PII, so the governance part uses a generated manifest.
  Emails use reserved example domains and phones use the fictional 555-01xx range.

## Data sources and credits

- **US DOT Bureau of Transportation Statistics (BTS)**, Reporting Carrier On-Time Performance
  (1987 to present), September 2026. TranStats: https://www.transtats.bts.gov/ . Direct file:
  `https://transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2026_9.zip`.
  US government data.
- **OpenFlights** airport database (`airports.dat`), https://openflights.org/data.php . Made
  available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/);
  rights in individual contents under the [Database Contents License](https://opendatacommons.org/licenses/dbcl/1-0/).
  OpenFlights notes that its airport data derived from OurAirports and DAFIF is in the public
  domain. The file is downloaded at run time and not redistributed here.
- The passenger manifest used in the PII part is synthetic. It describes no real person.
