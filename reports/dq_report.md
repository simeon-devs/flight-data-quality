# Flight data quality report: US domestic flights (BTS), September 2026

Run: 2026-12-30 11:29:28 UTC. Period: 2026-09-01 to 2026-09-30.

## Summary

- Rows checked: **570,266**
- Overall quality score: **99.981%** (average of the dimension scores)
- Clean rows: **570,266** (100.00%)
- Quarantined rows (failed a critical rule): **0**
- Rows kept with a warning: **4,309**
- Days with low flight volume: **0 of 30**
- Rules with at least one failure: **3 of 22**

## Scores by dimension

| Dimension | Rules | Rules failing | Rows failed | Score |
|---|---|---|---|---|
| Completeness | 4 | 0 | 0 | 100.000% |
| Consistency | 7 | 1 | 12 | 99.999% |
| Timeliness | 2 | 0 | 0 | 100.000% |
| Uniqueness | 1 | 0 | 0 | 100.000% |
| Validity | 8 | 2 | 4,298 | 99.906% |
| Overall | 22 | 3 | 4,310 | 99.981% |

## Issues found

| Rule | Severity | Rows failed | Rows checked | Pass rate | What it means |
|---|---|---|---|---|---|
| VAL_AIRPORT_MANUAL_REF | warning | 4,252 | 570,266 | 99.254% | Origin or destination is only known through the manual override list (config/airport_overrides.csv), not the OpenFlights reference. Kept, but tracked until the reference source is updated. |
| VAL_DELAY_RANGE | warning | 46 | 570,266 | 99.992% | Departure and arrival delays are within a plausible range (-120 to 1440 minutes). Longer delays can be real, so they are flagged for review, not removed. |
| CON_DELAY_CAUSE_SUM | warning | 12 | 128,833 | 99.991% | When delay causes are reported, the five cause minutes add up to ArrDelayMinutes. |

## Reference data adjustments

These airport codes are not in the OpenFlights list. They were checked and added to `config/airport_overrides.csv`; rule VAL_AIRPORT_MANUAL_REF keeps them visible.

| Code | Airport | DOT airport ID | Reason |
|---|---|---|---|
| DJT | West Palm Beach airport (BTS code DJT) | 14027 | BTS reports DOT airport ID 14027 (West Palm Beach) as DJT; OpenFlights still lists this airport as PBI |
| XWA | Williston Basin International Airport | 16869 | Newer airport that replaced Sloulin Field (ISN); OpenFlights only lists ISN |
| EAR | Kearney Regional Airport | 11468 | Valid US airport missing from the OpenFlights list |
| HEZ | Natchez-Adams County Airport | 12106 | Valid US airport missing from the OpenFlights list |

## Daily trend

![Daily flight volume and flagged rows](dq_report_daily.png)

## All rules

| Rule | Dimension | Severity | Checked | Failed | Pass rate | Status |
|---|---|---|---|---|---|---|
| COM_ACTUAL_TIMES | Completeness | critical | 565,402 | 0 | 100.000% | PASS |
| COM_DELAY_CAUSES | Completeness | warning | 128,833 | 0 | 100.000% | PASS |
| COM_REQUIRED_FIELDS | Completeness | critical | 570,266 | 0 | 100.000% | PASS |
| COM_TAIL_NUMBER | Completeness | warning | 565,402 | 0 | 100.000% | PASS |
| CON_AIRPORT_ID_CODE | Consistency | warning | 570,266 | 0 | 100.000% | PASS |
| CON_ARR_DELAY_FLAG | Consistency | critical | 563,591 | 0 | 100.000% | PASS |
| CON_CANCELLED_NO_ARRIVAL | Consistency | critical | 4,864 | 0 | 100.000% | PASS |
| CON_DATE_PARTS | Consistency | critical | 570,266 | 0 | 100.000% | PASS |
| CON_DELAY_CAUSE_SUM | Consistency | warning | 128,833 | 12 | 99.991% | WARN |
| CON_DEP_DELAY_FLAG | Consistency | critical | 565,614 | 0 | 100.000% | PASS |
| CON_ORIGIN_NOT_DEST | Consistency | critical | 570,266 | 0 | 100.000% | PASS |
| TIM_DATE_IN_PERIOD | Timeliness | critical | 570,266 | 0 | 100.000% | PASS |
| VOL_DAILY_COUNT | Timeliness | critical | 30 days | 0 | 100.000% | PASS |
| UNI_FLIGHT_KEY | Uniqueness | critical | 570,266 | 0 | 100.000% | PASS |
| VAL_AIRPORT_MANUAL_REF | Validity | warning | 570,266 | 4,252 | 99.254% | WARN |
| VAL_BINARY_FLAGS | Validity | critical | 570,266 | 0 | 100.000% | PASS |
| VAL_CANCELLATION_CODE | Validity | warning | 4,864 | 0 | 100.000% | PASS |
| VAL_DELAY_RANGE | Validity | warning | 570,266 | 46 | 99.992% | WARN |
| VAL_DEST_AIRPORT | Validity | critical | 570,266 | 0 | 100.000% | PASS |
| VAL_DISTANCE_POSITIVE | Validity | critical | 570,266 | 0 | 100.000% | PASS |
| VAL_ORIGIN_AIRPORT | Validity | critical | 570,266 | 0 | 100.000% | PASS |
| VAL_TIME_HHMM | Validity | critical | 570,266 | 0 | 100.000% | PASS |

## How to read this

- Critical rules protect the numbers on the dashboards: a row that fails one is moved to the quarantine table and left out of reporting tables until it is fixed.
- Warning rules point at values that look unusual but can be real. The row stays in the clean table and the rule ids are stored in its `dq_warnings` column.
- Pass rate = 1 - rows failed / rows checked. A rule only checks the rows it applies to (for example, cancellation codes are only checked on cancelled flights).
- Rule definitions: `config/rules.yaml`.
