"""End-to-end test of the monitor on a tiny in-memory database."""

import datetime as dt

from dq.health_page import render
from run_monitor import run_all

AS_OF = dt.datetime(2026, 10, 1, 7, 0)
FRESH = {"table": "flights_clean", "date_column": "FlightDate", "max_lag_days": 1}
CATALOGUE = {"reports": [
    {"id": "OTP", "name": "OTP", "owner": "Ops", "critical": True, "refresh_by": "06:00",
     "freshness": FRESH,
     "kpis": [{"name": "flights", "source_sql": "SELECT COUNT(*) FROM flights_clean", "tolerance": 0}]},
    {"id": "CANX", "name": "Cancellations", "owner": "Ops", "critical": False, "refresh_by": "06:00",
     "freshness": FRESH, "kpis": []},
]}


def _setup(duck, shown_flights):
    duck.write_rows("flights_clean", [("FlightDate", "DATE")], [(dt.date(2026, 9, 30),)] * 3)
    duck.write_rows("bi_refresh_log", [("report_id", "STRING"), ("refreshed_at", "TIMESTAMP"),
                                       ("status", "STRING"), ("message", "STRING")],
                    [("OTP", dt.datetime(2026, 10, 1, 5, 40), "Completed", ""),
                     ("CANX", dt.datetime(2026, 10, 1, 5, 30), "Failed", "credentials expired")])
    duck.write_rows("bi_dashboard_values", [("report_id", "STRING"), ("kpi", "STRING"),
                                            ("value", "DOUBLE"), ("captured_at", "TIMESTAMP")],
                    [("OTP", "flights", shown_flights, AS_OF)])
    duck.write_rows("dq_run_summary", [("run_ts", "TIMESTAMP"), ("overall_score", "DOUBLE")],
                    [(AS_OF, 0.9998)])


def status_of(health):
    return {h.report["id"]: h.status for h in health}


def test_matching_numbers_are_green_and_a_failed_refresh_is_amber(duck):
    _setup(duck, shown_flights=3)
    assert status_of(run_all(duck, CATALOGUE, AS_OF)) == {"OTP": "GREEN", "CANX": "AMBER"}


def test_a_wrong_number_on_a_critical_report_is_red(duck):
    _setup(duck, shown_flights=4)
    health = run_all(duck, CATALOGUE, AS_OF)
    assert status_of(health)["OTP"] == "RED"
    kpi = next(r for r in health[0].results if r.check == "kpi:flights")
    assert kpi.status == "FAIL"


def test_the_page_lists_red_reports_first_and_says_what_is_simulated(duck):
    _setup(duck, shown_flights=4)
    page = render(run_all(duck, CATALOGUE, AS_OF), AS_OF)
    assert page.index("| RED |") < page.index("| AMBER |")
    assert "simulated" in page
