# Requirements: on-time performance by departure station

## 1. The request, in the requester's words

"We want to see which airports cause our delays. Give us on-time performance per station, every day."

Requester: Head of Network Operations Control (example).

## 2. The decision it supports

Which stations to review in the weekly operations meeting, and whether a station's performance
is getting better after an action (more ground staff, a new turnaround process).

## 3. Definitions (agreed with the owner before anything is built)

<!-- YOUR PART. Answer each question in one or two sentences, with the reason:
1. What counts as "on time": departure or arrival, and how many minutes?
2. Which flights are in the denominator?
3. What happens to cancelled flights?
4. What happens to diverted flights?
5. Which date and time zone?
Then delete this comment. -->

## 4. Grain and fields

One row per departure station per day.

| Field | Type | Meaning | From `flights_clean` |
|---|---|---|---|
| flight_date | date | local date of the scheduled departure | `FlightDate` |
| station | string | IATA code of the departure airport | `Origin` |
| scheduled_departures | integer | flights scheduled to leave the station | count of rows |
| cancelled_departures | integer | of which cancelled | `Cancelled = 1` |
| operated_departures | integer | scheduled minus cancelled | |
| on_time_departures | integer | operated flights that left less than 15 minutes late | `DepDel15 = 0` |
| otp_d15 | decimal | on_time_departures / operated_departures | |
| avg_dep_delay_minutes | decimal | average departure delay of operated flights | `DepDelay` |

## 5. Source and lineage

`flights_clean` (rows that passed the critical rules) → new table `rda_otp_station_daily` →
Power BI report "Station on-time performance".

## 6. Data quality rules for the new table

- The key (flight_date, station) is unique.
- otp_d15 is between 0 and 1.
- on_time_departures ≤ operated_departures ≤ scheduled_departures.
- Every station exists in the airport reference list.
- Reconciliation: the sum of scheduled_departures equals the rows in `flights_clean` for the period.
- Freshness: by 06:00, the newest flight_date is yesterday.

## 7. Acceptance criteria

1. The table has one row per station per day, for every day of the period.
2. All rules in section 6 pass.
3. For three sample days, otp_d15 for the five busiest stations matches a manual calculation
   from `flights_clean` exactly.
4. The owner confirms the numbers for two stations they know well look right.
5. No personal data in the table.

## 8. UAT test cases

| # | Test | Steps | Expected |
|---|---|---|---|
| 1 | Schema | Compare the columns and types with section 4 | Exact match |
| 2 | Volume | Sum scheduled_departures for the month | Equals the rows in `flights_clean` |
| 3 | Key | Count duplicate (flight_date, station) pairs | 0 |
| 4 | Cancelled flights | Pick a day with many cancellations and check one station by hand | Handled as section 3 says |
| 5 | Diverted flights | Find a diverted flight and check its station and day | Handled as section 3 says |
| 6 | Small station | Check a station with 1 to 3 flights a day | No division by zero, otp_d15 present |
| 7 | Sign-off | Owner reviews tests 1 to 6 | Signed with name, date and decision |

## 9. Open questions for the owner

- Should regional partner flights count for the station?
- Is a daily view enough, or do you need it by hour of the day?
- Who may see it: all station managers, or each manager their own station only (row-level security)?

## 10. Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Business owner | | | |
| Data Quality Analyst | | | |
| DTI developer | | | |
