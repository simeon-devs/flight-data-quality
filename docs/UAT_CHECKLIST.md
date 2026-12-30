# UAT checklist: accepting a new table from IT

Use this when IT or data engineering delivers a new or changed table (for example a
reporting table behind an Ops dashboard). The data quality analyst tests it; the
business owner signs it off.

## Before testing

Ask for the specification. Testing without one only tells you that the table exists.

- Purpose and users of the table
- Source system(s) and the transformation logic
- Grain: what one row means (for example one row per day and airline)
- Key columns
- Columns with type, definition and allowed values or ranges
- Metric definitions (for example: on time = arrived less than 15 minutes late)
- Refresh schedule and expected row volume
- Whether any column holds personal data

## Checklist

| # | Check | Pass when | How |
|---|---|---|---|
| 1 | Schema | Every column in the spec exists with the agreed type; no unexpected columns | Automated |
| 2 | Row count and reconciliation | Table is not empty; row counts and key totals match the source (overall and per day) | Automated |
| 3 | Key uniqueness | The key is unique and never null, so the grain is right | Automated |
| 4 | Null thresholds | Each column stays under its agreed share of nulls | Automated |
| 5 | Business rules | Cross field rules and ranges hold (for example cancelled <= scheduled, rates between 0 and 1) | Automated |
| 6 | PII classification | Every column is classified; no raw PII in an analyst facing table; masking applied where needed | Automated (columns), manual (access grants) |
| 7 | Spot check against source | 10 to 20 records traced end to end match the source system or an existing trusted report | Manual |
| 8 | Refresh and timeliness | The table refreshes on schedule; the latest load date is as expected | Manual or monitored |
| 9 | Dashboard fit | The dashboard reads the table correctly and fast enough | Manual |
| 10 | Documentation | Column descriptions, owner and lineage are in the catalog | Manual |
| 11 | Sign-off | Name, role, date and decision: accept, accept with known issues, or reject. Open defects listed | Manual |

## Running the automated items

Items 1 to 6 are driven by a YAML spec in `config/uat/`:

```bash
.venv/bin/python -I src/run_uat.py --db data/out/flight_dq.duckdb --spec config/uat/rda_otp_daily.yaml
```

On Databricks, run `notebooks/04_uat.py` with the `spec` widget set to the spec file name.

The script prints PASS, FAIL or MANUAL for each item and exits with code 1 if any
automated item fails, so it can also run in a scheduled job. Example output:
`reports/uat_rda_otp_daily.txt`.

A spec looks like this (shortened):

```yaml
table: rda_otp_daily
schema: {flight_date: date, airline: string, scheduled_flights: integer, otp_rate: decimal}
reconciliation:
  - name: scheduled flights add up to the rows in flights_clean
    target_sql: SELECT SUM(scheduled_flights) FROM rda_otp_daily
    source_sql: SELECT COUNT(*) FROM flights_clean
key: [flight_date, airline]
null_thresholds: {otp_rate: 0}
business_rules:
  - name: otp_rate is between 0 and 1
    fail_if: otp_rate < 0 OR otp_rate > 1
manual:
  - Sign-off recorded with name, date and decision
```

## When a check fails

1. Log a defect: table, check, number of rows affected, 3 to 5 example rows, severity.
2. Agree with IT whether it blocks go-live (wrong numbers on a dashboard usually do).
3. After the fix, rerun the whole checklist, not only the failed item.
4. Record the final result and the sign-off next to the spec.
