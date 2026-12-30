# Fault injection test (SYNTHETIC faults)

All faults below were injected on purpose into a sample of the real file to test the rules. They are not findings about the real data.

- Sample: every 25th row of the September 2026 BTS file = 22,810 real rows
- Seed: 42 (same seed, same faults)
- Synthetic file: `data/out/synthetic/SYNTHETIC_bts_sample_with_faults.csv` (22,329 rows)
- Rows quarantined in the test run: 250

## Row level faults

| Fault | Expected rule | Injected | Caught | Detection rate | Other rules also triggered |
|---|---|---|---|---|---|
| null_required_field | COM_REQUIRED_FIELDS | 40 | 40 | 100% | none |
| unknown_airport_code | VAL_ORIGIN_AIRPORT / VAL_DEST_AIRPORT | 40 | 40 | 100% | CON_AIRPORT_ID_CODE (40) |
| impossible_time | VAL_TIME_HHMM | 40 | 40 | 100% | VAL_AIRPORT_MANUAL_REF (2) |
| cancelled_with_arrival | CON_CANCELLED_NO_ARRIVAL | 20 | 20 | 100% | none |
| delay_flag_mismatch | CON_DEP_DELAY_FLAG | 20 | 20 | 100% | none |
| non_positive_distance | VAL_DISTANCE_POSITIVE | 20 | 20 | 100% | none |
| date_outside_period | TIM_DATE_IN_PERIOD | 20 | 20 | 100% | CON_DATE_PARTS (20) |
| origin_equals_dest | CON_ORIGIN_NOT_DEST | 10 | 10 | 100% | CON_AIRPORT_ID_CODE (10) |
| duplicate | UNI_FLIGHT_KEY | 40 | 40 | 100% | none |
| **Total** | | **250** | **250** | **100%** | |

## Day level fault

- Partial load: 521 of 745 rows for 2026-09-15 were removed.
- That day now has 224 flights against a weekday median of 707.
- Flagged by VOL_DAILY_COUNT: **yes**
- Other days flagged: 0

## Untouched rows that were flagged

Real issues already present in the sample (the same kinds found in the full file):

- VAL_AIRPORT_MANUAL_REF: 168
- VAL_DELAY_RANGE: 1

Notes:
- Some faults trigger more than one rule by design. For example, a date moved to October also breaks CON_DATE_PARTS, because Month still says 9.
- A NULL value is reported once, by the completeness rule. Other rules skip NULLs so the same problem is not counted several times.
- VAL_AIRPORT_MANUAL_REF on a faulty row is the real airport warning that row already had (it uses one of the override airports).
- 100% here means each rule catches the faults it was written for. It does not mean every possible real problem would be caught: that depends on which rules exist.
