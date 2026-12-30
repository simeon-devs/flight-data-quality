"""Small in-memory fixtures. No real data is used in the tests."""

from __future__ import annotations

import os

import duckdb
import pytest

from dq import engine, load
from dq.backends import DuckDBBackend
from dq.rules import load_rules

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES_PATH = os.path.join(ROOT, "config", "rules.yaml")
CLASSIFICATION_PATH = os.path.join(ROOT, "config", "data_classification.yaml")

RAW_COLUMNS = [
    "Year", "Month", "DayofMonth", "DayOfWeek", "FlightDate", "Reporting_Airline", "Tail_Number",
    "Flight_Number_Reporting_Airline", "OriginAirportID", "Origin", "OriginCityName", "OriginState",
    "DestAirportID", "Dest", "DestCityName", "DestState", "CRSDepTime", "DepTime", "DepDelay",
    "DepDelayMinutes", "DepDel15", "TaxiOut", "WheelsOff", "WheelsOn", "TaxiIn", "CRSArrTime",
    "ArrTime", "ArrDelay", "ArrDelayMinutes", "ArrDel15", "Cancelled", "CancellationCode",
    "Diverted", "CRSElapsedTime", "ActualElapsedTime", "AirTime", "Distance", "CarrierDelay",
    "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay",
]

AIRPORT_IDS = {"ATL": "10397", "LAX": "12892", "JFK": "12478", "ORD": "13930", "ATX": "99999", "DJT": "14027"}

# A valid, on-time flight on Thursday 2026-09-10. Values are text, like the raw CSV.
BASE = {
    "Year": "2026", "Month": "9", "DayofMonth": "10", "DayOfWeek": "4", "FlightDate": "2026-09-10",
    "Reporting_Airline": "DL", "Tail_Number": "N100DL", "Flight_Number_Reporting_Airline": "100",
    "OriginAirportID": "10397", "Origin": "ATL", "OriginCityName": "Atlanta, GA", "OriginState": "GA",
    "DestAirportID": "12892", "Dest": "LAX", "DestCityName": "Los Angeles, CA", "DestState": "CA",
    "CRSDepTime": "0900", "DepTime": "0905", "DepDelay": "5.00", "DepDelayMinutes": "5.00",
    "DepDel15": "0.00", "TaxiOut": "15.00", "WheelsOff": "0920", "WheelsOn": "1040", "TaxiIn": "10.00",
    "CRSArrTime": "1100", "ArrTime": "1050", "ArrDelay": "-10.00", "ArrDelayMinutes": "0.00",
    "ArrDel15": "0.00", "Cancelled": "0.00", "CancellationCode": None, "Diverted": "0.00",
    "CRSElapsedTime": "300.00", "ActualElapsedTime": "285.00", "AirTime": "260.00",
    "Distance": "1947.00", "CarrierDelay": None, "WeatherDelay": None, "NASDelay": None,
    "SecurityDelay": None, "LateAircraftDelay": None,
}

AIRPORTS = [
    # airport_id, name, city, country, iata, icao, lat, lon, alt, utc, dst, tz, type, source
    ("1", "Atlanta", "Atlanta", "United States", "ATL", "KATL", None, None, None, None, None, None, "airport", "test"),
    ("2", "Los Angeles", "Los Angeles", "United States", "LAX", "KLAX", None, None, None, None, None, None, "airport", "test"),
    ("3", "New York JFK", "New York", "United States", "JFK", "KJFK", None, None, None, None, None, None, "airport", "test"),
    ("4", "Chicago O'Hare", "Chicago", "United States", "ORD", "KORD", None, None, None, None, None, None, "airport", "test"),
    ("5", "Test field", "Testville", "United States", "ATX", "KATX", None, None, None, None, None, None, "airport", "test"),
]
OVERRIDES = [("DJT", "West Palm Beach airport", "West Palm Beach", "United States", "14027", "test")]


def flight(**changes):
    """BASE with some fields changed. Airport IDs follow the codes unless given."""
    row = dict(BASE)
    row.update(changes)
    for code_col, id_col in (("Origin", "OriginAirportID"), ("Dest", "DestAirportID")):
        if code_col in changes and id_col not in changes:
            row[id_col] = AIRPORT_IDS.get(changes[code_col] or "", "55555")
    return row


def run_pipeline(rows, period=("2026-09-10", "2026-09-10"), rules_path=RULES_PATH):
    """Load fixture rows into an in-memory DuckDB and run the full pipeline."""
    backend = DuckDBBackend(duckdb.connect())
    backend.write_rows(
        "flights_raw",
        [("row_id", "BIGINT")] + [(c, "STRING") for c in RAW_COLUMNS],
        [(i + 1,) + tuple(r.get(c) for c in RAW_COLUMNS) for i, r in enumerate(rows)],
    )
    backend.write_rows("ref_openflights_airports",
                       [(c, "STRING") for c in load.OPENFLIGHTS_COLUMNS], AIRPORTS)
    backend.write_rows("ref_airport_overrides", load.OVERRIDE_COLUMNS, OVERRIDES)
    rules, params = load_rules(rules_path, {"period_start": period[0], "period_end": period[1]})
    summary = engine.run_pipeline(backend, rules, params)
    return backend, summary


def failures(backend):
    """row_id -> (set of critical rule ids, set of warning rule ids)"""
    out = {}
    for row_id, crit, warn in backend.query(
            "SELECT row_id, critical_failures, warnings FROM dq_row_results ORDER BY row_id"):
        out[row_id] = (set(crit.split(",")) if crit else set(), set(warn.split(",")) if warn else set())
    return out


def scorecard(backend):
    return {r[0]: r[1:] for r in backend.query(
        "SELECT rule_id, rows_checked, rows_failed, pass_rate, status FROM dq_scorecard")}


@pytest.fixture
def duck():
    return DuckDBBackend(duckdb.connect())
