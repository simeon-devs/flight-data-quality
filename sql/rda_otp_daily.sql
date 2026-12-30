-- Curated reporting table (RDA style): daily on-time performance per airline,
-- built only from rows that passed the critical checks.
-- On-time definition: arrived less than 15 minutes late (ArrDel15 = 0).
-- otp_rate = on-time arrivals / scheduled flights, so cancelled and diverted
-- flights count as not on time (the same split BTS uses in its summaries).

CREATE OR REPLACE TABLE rda_otp_daily AS
SELECT
  flight_date,
  airline,
  scheduled_flights,
  cancelled_flights,
  diverted_flights,
  on_time_arrivals,
  ROUND(on_time_arrivals / NULLIF(scheduled_flights, 0), 4) AS otp_rate,
  avg_arr_delay_minutes
FROM (
  SELECT
    FlightDate        AS flight_date,
    Reporting_Airline AS airline,
    CAST(COUNT(*) AS BIGINT)                                                   AS scheduled_flights,
    CAST(SUM(CASE WHEN Cancelled = 1 THEN 1 ELSE 0 END) AS BIGINT)             AS cancelled_flights,
    CAST(SUM(CASE WHEN Diverted = 1 THEN 1 ELSE 0 END) AS BIGINT)              AS diverted_flights,
    CAST(SUM(CASE WHEN Cancelled = 0 AND Diverted = 0 AND ArrDel15 = 0
                  THEN 1 ELSE 0 END) AS BIGINT)                                AS on_time_arrivals,
    ROUND(AVG(CASE WHEN Cancelled = 0 AND Diverted = 0 THEN ArrDelay END), 2) AS avg_arr_delay_minutes
  FROM flights_clean
  GROUP BY FlightDate, Reporting_Airline
) t;
