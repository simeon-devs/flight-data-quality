-- Analyst view of the SYNTHETIC passenger manifest.
-- Direct identifiers are removed or replaced; quasi identifiers are generalised.
--   passenger_key : salted SHA-256 of the passport number (lets analysts count
--                   and join passengers without seeing who they are)
--   email_masked  : first letter + domain only
--   age_band      : instead of date of birth
-- Names, passport, phone, frequent flyer number, booking reference and seat are not exposed.
-- In production the salt comes from a secret store, and access is controlled with grants:
--   GRANT SELECT ON VIEW manifest_analyst_v TO `analysts`;   (no grant on passenger_manifest)

CREATE OR REPLACE VIEW manifest_analyst_v AS
SELECT
  sha2(concat('{{hash_salt}}', passport_number), 256)       AS passenger_key,
  concat(substr(email, 1, 1), '***@', split_part(email, '@', 2)) AS email_masked,
  CASE
    WHEN year(flight_date) - year(date_of_birth) < 18 THEN '0-17'
    WHEN year(flight_date) - year(date_of_birth) < 35 THEN '18-34'
    WHEN year(flight_date) - year(date_of_birth) < 55 THEN '35-54'
    ELSE '55+'
  END                                                        AS age_band,
  nationality,
  cabin_class,
  flight_date,
  airline,
  flight_number,
  origin,
  dest,
  record_source
FROM passenger_manifest;
