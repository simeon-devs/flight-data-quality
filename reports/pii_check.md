# PII governance check (SYNTHETIC passenger data)

- Synthetic manifest: 1,184 passengers on 60 real flights of 2026-09-15 (seed 7). Names, emails (example.com/.org/.net), phones (+1-555-01xx) and passport numbers (ZX...) are fake.
- Restricted table `passenger_manifest`: passenger_id, booking_ref, first_name, last_name, date_of_birth, nationality, passport_number, email, phone, frequent_flyer_number, seat, cabin_class, flight_date, airline, flight_number, origin, dest, record_source
- Analyst view `manifest_analyst_v`: passenger_key, email_masked, age_band, nationality, cabin_class, flight_date, airline, flight_number, origin, dest, record_source
- Hash salt: demo value (set DQ_HASH_SALT in real use)

## Checks

| Check | Result | Detail |
|---|---|---|
| manifest_analyst_v: all columns classified, no raw PII columns | PASS | ok |
| flights_clean: all columns classified, no raw PII columns | PASS | ok |
| rda_otp_daily: all columns classified, no raw PII columns | PASS | ok |
| manifest_analyst_v: no raw PII values from passenger_manifest | PASS | ok |

## Sample of the analyst view

| passenger_key | email_masked | age_band | nationality | cabin_class | flight_date | airline | flight_number | origin | dest | record_source |
|---|---|---|---|---|---|---|---|---|---|---|
| 1165d2b8495d6464... | a***@example.net | 55+ | IN | Business | 2026-09-15 | AA | 1 | JFK | LAX | SYNTHETIC |
| 707196d42ba35dc4... | h***@example.org | 18-34 | CA | Economy | 2026-09-15 | AA | 1 | JFK | LAX | SYNTHETIC |
| 715ad465b0e04049... | o***@example.net | 0-17 | NG | Economy | 2026-09-15 | AA | 1 | JFK | LAX | SYNTHETIC |
