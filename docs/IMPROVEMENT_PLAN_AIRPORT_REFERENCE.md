# Data quality improvement plan: airport reference data

| Item | Detail |
|---|---|
| Issue | On the first run, 4,252 September flights (0.75%) failed the airport code rules: their origin or destination was not in the airport reference list (OpenFlights). |
| Where found | First pipeline run, `reports/dq_report_without_overrides.md`. Rules `VAL_ORIGIN_AIRPORT` and `VAL_DEST_AIRPORT` (critical). |
| Codes | DJT (West Palm Beach, DOT ID 14027), XWA (Williston Basin), EAR (Kearney), HEZ (Natchez). |
| Impact | The flights would have been quarantined and left out of every report. Four airports would have shown too few flights, and network on-time figures would have been computed on incomplete data. |
| Root cause | YOUR PART: was the rule wrong, the flight data, or the reference list? Why? |
| Fix now (done) | `config/airport_overrides.csv` adds the four codes, each with its DOT airport ID and the reason, reviewed against the BTS data. Rule `VAL_AIRPORT_MANUAL_REF` (warning) keeps these flights visible until the reference is fixed. |
| Prevent it coming back | YOUR PART: what would stop the next airport code change from causing the same problem? Who should own the list? |
| Owner | Reference data owner (in an airline: the Enterprise Data Management team). |
| Target | 0 flights quarantined for unknown airport codes. A new unknown code is seen within 1 day. The override list is empty within 3 months. |
| How it is monitored | The warning rule stays on and appears in the daily scorecard. |
| Status | Fixed in the pipeline. Prevention pending. |
