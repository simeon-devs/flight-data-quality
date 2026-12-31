# Power BI report: flight operations

A three page Power BI report on top of the pipeline outputs. It is saved as a Power BI
project (PBIP), so the semantic model and every visual are plain text files that can be
reviewed and versioned in Git like the rest of the code.

## Pages

**1. On-time performance.** On-time rate, scheduled flights and cancellation rate for
September 2026, the on-time rate by day and by airline, and an airline filter.

![On-time performance](screenshots/1-on-time-performance.png)

**2. Data quality.** The overall quality score, rules passing and failing, the result of
each of the 22 rules, the score per dimension, and the daily flight volume compared with a
usual day for that weekday.

![Data quality](screenshots/2-data-quality.png)

**3. Reconciliation.** The agreed on-time definition next to two common wrong ones. The
30 Sep row shows 82.72%, the same number as the SQL check below.

![Reconciliation](screenshots/3-reconciliation.png)

## Semantic model

A star schema:

| Table | Role | Grain |
|---|---|---|
| `rda_otp_daily` | fact | one row per airline per day (360 rows) |
| `Date` | dimension, marked as date table | one row per day, built from the first and last flight date |
| `Airline` | dimension | one row per airline code, with the airline name |
| `dq_scorecard`, `dq_dimension_scores`, `dq_daily_trend` | data quality results | one row per rule, per dimension, per day |

Relationships are many to one with single direction filtering:
`rda_otp_daily[flight_date]` to `Date[Date]`, `rda_otp_daily[airline]` to `Airline[airline]`
and `dq_daily_trend[flight_date]` to `Date[Date]`. Filtering an airline or a date on the
dimension flows to the fact table.

Main measures:

| Measure | DAX | Why |
|---|---|---|
| `OTP %` | `DIVIDE([On-time Arrivals], [Scheduled Flights])` | the agreed definition |
| `OTP % (completed flights)` | `DIVIDE([On-time Arrivals], [Scheduled Flights] - [Cancelled Flights] - [Diverted Flights])` | wrong on purpose: leaves cancelled and diverted flights out, so it looks better |
| `OTP % (average of daily rates)` | `AVERAGE(rda_otp_daily[otp_rate])` | wrong on purpose: a small airline weighs as much as a big one |
| `OTP % Delta` | `CALCULATE([OTP %], Airline[airline] = "DL")` | shows how CALCULATE replaces the filter context |
| `Quality score` | `CALCULATE(MAX(dq_dimension_scores[score]), dq_dimension_scores[dimension] = "Overall")` | the overall score from the pipeline |

Row-level security: the role `Delta only` filters the `Airline` table to `DL`. In Power BI
Desktop, **Modeling > View as > Delta only** shows the report as a Delta user would see it.

## Reconciliation with SQL

The report must give the same number as the source. For 30 September 2026, on the
pipeline output:

```sql
SELECT SUM(on_time_arrivals) * 1.0 / SUM(scheduled_flights) AS otp
FROM rda_otp_daily
WHERE flight_date = DATE '2026-09-30';
-- 0.8272  (15,328 on time / 18,529 scheduled)
```

The reconciliation page shows 82.72% on that row. The month total is 76.24% in both.

## Open it

Power BI Desktop runs on Windows (on a Mac, use a Windows virtual machine).

1. Run the pipeline (`make setup data run`). It writes the Parquet files to `data/out/`.
2. Copy `rda_otp_daily.parquet`, `dq_scorecard.parquet`, `dq_dimension_scores.parquet` and
   `dq_daily_trend.parquet` to a folder on the Windows machine, for example `C:\FlightData\`.
3. Open `flightops.pbip`. If the folder is different, go to
   **Transform data > Edit parameters** and set `DataFolder` (keep the trailing backslash).
4. Click **Refresh**.

## Files

```
flightops.pbip                       opens the project in Power BI Desktop
flightops.SemanticModel/definition/  the model in TMDL: tables, measures, relationships, role
flightops.Report/definition/pages/   one folder per page, one visual.json per visual
screenshots/                         the three pages
```
