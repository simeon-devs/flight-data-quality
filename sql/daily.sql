-- One row per calendar day of the period (ref_calendar), so a day with no flights
-- at all shows up as 0 instead of disappearing. Each day is compared with the
-- median of the same weekday, because Saturdays are always quieter.

CREATE OR REPLACE VIEW flights_daily AS
WITH counts AS (
  SELECT FlightDate, COUNT(*) AS flights
  FROM flights_staged
  GROUP BY FlightDate
),
daily AS (
  SELECT c.flight_date, c.day_of_week, COALESCE(n.flights, 0) AS flights
  FROM ref_calendar c
  LEFT JOIN counts n ON n.FlightDate = c.flight_date
),
weekday AS (
  SELECT day_of_week, median(flights) AS weekday_median_flights
  FROM daily
  GROUP BY day_of_week
)
SELECT d.flight_date, d.day_of_week, d.flights, w.weekday_median_flights
FROM daily d
JOIN weekday w ON d.day_of_week = w.day_of_week;
