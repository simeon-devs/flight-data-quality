import pytest

from conftest import failures, flight, run_pipeline, scorecard


def clean_ids(backend):
    return {r[0] for r in backend.query("SELECT row_id FROM flights_clean")}


def test_valid_flight_passes_every_rule():
    backend, summary = run_pipeline([flight()])
    assert failures(backend)[1] == (set(), set())
    assert summary["rows_clean"] == 1 and summary["rows_quarantined"] == 0
    assert summary["overall_score"] == pytest.approx(1.0)


def test_cancelled_flight_without_actual_times_is_not_flagged():
    # Business aware completeness: a cancelled flight has no actual times or aircraft.
    cancelled = flight(Cancelled="1.00", CancellationCode="B", DepTime=None, DepDelay=None,
                       DepDelayMinutes=None, DepDel15=None, WheelsOff=None, WheelsOn=None,
                       ArrTime=None, ArrDelay=None, ArrDelayMinutes=None, ArrDel15=None,
                       TaxiOut=None, TaxiIn=None, Tail_Number=None, ActualElapsedTime=None,
                       AirTime=None)
    backend, _ = run_pipeline([cancelled])
    assert failures(backend)[1] == (set(), set())


def test_cancelled_flight_with_arrival_data_is_quarantined():
    backend, _ = run_pipeline([flight(Cancelled="1.00", CancellationCode="A")])
    crit, _ = failures(backend)[1]
    assert crit == {"CON_CANCELLED_NO_ARRIVAL"}
    assert backend.query("SELECT failed_rules FROM flights_quarantine")[0][0] == "CON_CANCELLED_NO_ARRIVAL"


def test_operated_flight_missing_arrival_is_incomplete_but_diverted_is_not():
    missing = flight(ArrTime=None, ArrDelay=None, ArrDelayMinutes=None, ArrDel15=None)
    diverted = flight(Flight_Number_Reporting_Airline="200", Diverted="1.00", ArrDelay=None,
                      ArrDelayMinutes=None, ArrDel15=None)
    backend, _ = run_pipeline([missing, diverted])
    f = failures(backend)
    assert "COM_ACTUAL_TIMES" in f[1][0]
    assert f[2] == (set(), set())


@pytest.mark.parametrize("value, valid", [
    ("2400", True), ("0000", True), ("2359", True), ("0005", True),
    ("2460", False), ("2575", False), ("960", False), ("24:0", False), ("9999", False),
])
def test_hhmm_times(value, valid):
    backend, _ = run_pipeline([flight(DepTime=value)])
    crit, _ = failures(backend)[1]
    assert ("VAL_TIME_HHMM" not in crit) == valid


def test_unknown_and_lower_case_airport_codes():
    rows = [flight(Origin="XQX"),
            flight(Flight_Number_Reporting_Airline="2", Dest="lax"),
            flight(Flight_Number_Reporting_Airline="3", Origin=None)]
    backend, _ = run_pipeline(rows)
    f = failures(backend)
    assert "VAL_ORIGIN_AIRPORT" in f[1][0]
    assert "VAL_DEST_AIRPORT" in f[2][0]
    # A missing code is reported once, as completeness, not again as validity.
    assert f[3][0] == {"COM_REQUIRED_FIELDS"}


def test_override_airport_is_a_warning_not_a_quarantine():
    backend, _ = run_pipeline([flight(Dest="DJT")])
    crit, warn = failures(backend)[1]
    assert crit == set() and warn == {"VAL_AIRPORT_MANUAL_REF"}
    assert clean_ids(backend) == {1}
    assert backend.query("SELECT dq_warnings FROM flights_clean")[0][0] == "VAL_AIRPORT_MANUAL_REF"


def test_duplicate_keeps_the_first_copy():
    backend, summary = run_pipeline([flight(), flight()])
    f = failures(backend)
    assert f[1][0] == set() and f[2][0] == {"UNI_FLIGHT_KEY"}
    assert clean_ids(backend) == {1}
    assert summary["rows_quarantined"] == 1


def test_delay_flag_must_match_delay_minutes():
    backend, _ = run_pipeline([flight(DepDelay="20.00", DepDelayMinutes="20.00", DepDel15="0.00")])
    assert failures(backend)[1][0] == {"CON_DEP_DELAY_FLAG"}


def test_delay_cause_mismatch_is_a_warning_and_row_stays_clean():
    late = flight(ArrTime="1130", ArrDelay="30.00", ArrDelayMinutes="30.00", ArrDel15="1.00",
                  CarrierDelay="10.00", WeatherDelay="0.00", NASDelay="0.00",
                  SecurityDelay="0.00", LateAircraftDelay="0.00")
    backend, _ = run_pipeline([late])
    assert failures(backend)[1] == (set(), {"CON_DELAY_CAUSE_SUM"})
    assert clean_ids(backend) == {1}


def test_date_outside_period_and_date_parts():
    backend, _ = run_pipeline([flight(FlightDate="2026-10-01")])
    crit, _ = failures(backend)[1]
    assert {"TIM_DATE_IN_PERIOD", "CON_DATE_PARTS"} <= crit


def test_binary_flags_distance_and_same_airports():
    rows = [flight(Diverted="2.00"),
            flight(Flight_Number_Reporting_Airline="2", Distance="0"),
            flight(Flight_Number_Reporting_Airline="3", Dest="ATL")]
    backend, _ = run_pipeline(rows)
    f = failures(backend)
    assert "VAL_BINARY_FLAGS" in f[1][0]
    assert "VAL_DISTANCE_POSITIVE" in f[2][0]
    assert "CON_ORIGIN_NOT_DEST" in f[3][0]


def test_unreadable_number_counts_as_missing():
    backend, _ = run_pipeline([flight(Distance="abc")])
    assert failures(backend)[1][0] == {"COM_REQUIRED_FIELDS"}


def test_row_failing_two_rules_lists_both_ids():
    backend, _ = run_pipeline([flight(Origin="XQX", Distance="-5")])
    failed = backend.query("SELECT failed_rules FROM flights_quarantine")[0][0]
    assert set(failed.split(",")) == {"VAL_ORIGIN_AIRPORT", "VAL_DISTANCE_POSITIVE"}


def test_airport_id_conflict_flags_only_the_odd_row():
    rows = [flight(), flight(Flight_Number_Reporting_Airline="2"),
            flight(Flight_Number_Reporting_Airline="3", Origin="ATX", OriginAirportID="10397")]
    backend, _ = run_pipeline(rows)
    f = failures(backend)
    assert f[1] == (set(), set()) and f[2] == (set(), set())
    assert f[3][1] == {"CON_AIRPORT_ID_CODE"}


def test_scorecard_counts_only_rows_in_scope():
    rows = [flight(),
            flight(Flight_Number_Reporting_Airline="2"),
            flight(Flight_Number_Reporting_Airline="3", Cancelled="1.00", CancellationCode=None,
                   DepTime=None, DepDelay=None, DepDel15=None, ArrTime=None, ArrDelay=None,
                   ArrDelayMinutes=None, ArrDel15=None, WheelsOff=None, WheelsOn=None)]
    backend, _ = run_pipeline(rows)
    card = scorecard(backend)
    assert card["VAL_CANCELLATION_CODE"][:3] == (1, 1, 0.0)
    assert card["VAL_CANCELLATION_CODE"][3] == "WARN"
    assert card["COM_ACTUAL_TIMES"][:2] == (2, 0)
    assert card["COM_REQUIRED_FIELDS"][:2] == (3, 0)


def test_clean_plus_quarantine_equals_total():
    rows = [flight(), flight(), flight(Flight_Number_Reporting_Airline="9", Origin="XQX")]
    backend, summary = run_pipeline(rows)
    n_clean = backend.query("SELECT COUNT(*) FROM flights_clean")[0][0]
    n_quar = backend.query("SELECT COUNT(*) FROM flights_quarantine")[0][0]
    assert n_clean + n_quar == 3 == summary["rows_total"]
    assert summary["rows_quarantined"] == 2


def test_daily_volume_flags_low_and_missing_days():
    rows, n = [], 0
    for day in range(1, 15):  # 2026-09-01 (Tuesday) to 2026-09-14
        count = 2 if day == 8 else 0 if day == 9 else 10
        for _ in range(count):
            n += 1
            rows.append(flight(FlightDate=f"2026-09-{day:02d}", DayofMonth=str(day),
                               Flight_Number_Reporting_Airline=str(n)))
    backend, summary = run_pipeline(rows, period=("2026-09-01", "2026-09-14"))
    flagged = {str(r[0]) for r in backend.query(
        "SELECT flight_date FROM dq_daily_trend WHERE day_failures IS NOT NULL")}
    assert flagged == {"2026-09-08", "2026-09-09"}
    assert scorecard(backend)["VOL_DAILY_COUNT"][:2] == (14, 2)
    assert summary["days_flagged"] == 2


def test_overall_score_is_mean_of_dimension_scores():
    rows = [flight(), flight(Flight_Number_Reporting_Airline="2", Distance="0")]
    backend, summary = run_pipeline(rows)
    dims = dict(backend.query("SELECT dimension, score FROM dq_dimension_scores"))
    overall = dims.pop("Overall")
    assert overall == pytest.approx(sum(dims.values()) / len(dims))
    assert summary["overall_score"] == pytest.approx(overall)
    # Validity has 8 rules. VAL_CANCELLATION_CODE checks no row here (no cancelled
    # flight), so it has no pass rate and is left out of the average. Of the other 7,
    # VAL_DISTANCE_POSITIVE passes 1 of 2 rows.
    assert scorecard(backend)["VAL_CANCELLATION_CODE"][3] == "NOT CHECKED"
    assert dims["Validity"] == pytest.approx((6 + 0.5) / 7)


def test_reporting_table_reconciles_with_clean_flights():
    rows = [flight(), flight(Flight_Number_Reporting_Airline="2", ArrTime="1130", ArrDelay="30.00",
                             ArrDelayMinutes="30.00", ArrDel15="1.00", CarrierDelay="30.00",
                             WeatherDelay="0.00", NASDelay="0.00", SecurityDelay="0.00",
                             LateAircraftDelay="0.00")]
    backend, _ = run_pipeline(rows)
    sched, on_time, otp = backend.query(
        "SELECT scheduled_flights, on_time_arrivals, otp_rate FROM rda_otp_daily")[0]
    assert (sched, on_time) == (2, 1) and otp == pytest.approx(0.5)
