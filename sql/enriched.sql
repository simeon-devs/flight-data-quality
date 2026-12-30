-- Helper columns that the rules use. Computing them once here keeps rule SQL short
-- and avoids subqueries inside expressions (Databricks does not allow IN-subqueries
-- in a SELECT list, so lookups are LEFT JOINs instead).

CREATE OR REPLACE VIEW ref_airport_codes AS
SELECT iata,
       MAX(CASE WHEN ref_source = 'openflights' THEN 1 ELSE 0 END) AS in_openflights
FROM ref_airports
GROUP BY iata;

-- The usual airport code for each DOT airport ID: the most common code for that ID
-- in this load (origin and destination together). A row whose code differs from
-- the usual one for its ID is inconsistent.
CREATE OR REPLACE VIEW airport_id_main_code AS
SELECT airport_id, code
FROM (
  SELECT airport_id, code,
         ROW_NUMBER() OVER (PARTITION BY airport_id ORDER BY n DESC, code) AS rk
  FROM (
    SELECT airport_id, code, COUNT(*) AS n
    FROM (
      SELECT OriginAirportID AS airport_id, Origin AS code FROM flights_staged
      UNION ALL
      SELECT DestAirportID AS airport_id, Dest AS code FROM flights_staged
    ) ids
    WHERE airport_id IS NOT NULL AND code IS NOT NULL
    GROUP BY airport_id, code
  ) counts
) ranked
WHERE rk = 1;

CREATE OR REPLACE VIEW flights_enriched AS
SELECT
  s.*,
  o.iata IS NOT NULL                    AS origin_known,
  d.iata IS NOT NULL                    AS dest_known,
  COALESCE(o.in_openflights = 0, FALSE) AS origin_manual_ref,
  COALESCE(d.in_openflights = 0, FALSE) AS dest_manual_ref,
  COALESCE(s.Origin <> om.code, FALSE)  AS origin_id_conflict,
  COALESCE(s.Dest <> dm.code, FALSE)    AS dest_id_conflict,
  ROW_NUMBER() OVER (
    PARTITION BY s.FlightDate, s.Reporting_Airline, s.Flight_Number_Reporting_Airline,
                 s.Origin, s.Dest, s.CRSDepTime
    ORDER BY s.row_id
  )                                     AS key_seq
FROM flights_staged s
LEFT JOIN ref_airport_codes o     ON s.Origin = o.iata
LEFT JOIN ref_airport_codes d     ON s.Dest = d.iata
LEFT JOIN airport_id_main_code om ON s.OriginAirportID = om.airport_id
LEFT JOIN airport_id_main_code dm ON s.DestAirportID = dm.airport_id;
