-- Airport reference: OpenFlights list plus a small, reviewed override list.
-- ref_source says where each code came from, so overrides stay visible.

CREATE OR REPLACE TABLE ref_airports AS
SELECT iata, name, city, country, 'openflights' AS ref_source
FROM ref_openflights_airports
WHERE iata IS NOT NULL
UNION ALL
SELECT iata, name, city, country, 'manual_override' AS ref_source
FROM ref_airport_overrides;
