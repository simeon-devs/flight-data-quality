"""The dashboard builds at any stage of the pipeline and shows the right numbers."""

import datetime as dt

from dq import dashboard

BUILT = dt.datetime(2026, 10, 1, 8, 0)

CATALOGUE = {"reports": [
    {"id": "OPS_OTP_DAILY", "name": "Daily on-time performance", "owner": "Ops", "critical": True,
     "refresh_by": "06:00", "freshness": {},
     "kpis": [{"name": "network_otp_latest_day", "source_sql": "SELECT 0.75", "tolerance": 0.001}]},
]}


def _otp_tables(duck, shown):
    # 100 scheduled, 4 cancelled, 2 diverted, 75 on time: 75/100 = 0.75, 75/94 = 0.798
    duck.write_rows("rda_otp_daily",
                    [("flight_date", "DATE"), ("airline", "STRING"), ("scheduled_flights", "BIGINT"),
                     ("cancelled_flights", "BIGINT"), ("diverted_flights", "BIGINT"),
                     ("on_time_arrivals", "BIGINT")],
                    [(dt.date(2026, 9, 30), "DL", 100, 4, 2, 75)])
    duck.write_rows("bi_dashboard_values",
                    [("report_id", "STRING"), ("kpi", "STRING"), ("value", "DOUBLE"),
                     ("captured_at", "TIMESTAMP")],
                    [("OPS_OTP_DAILY", "network_otp_latest_day", shown, BUILT)])


def test_an_empty_database_still_builds_a_page_that_says_what_to_run(duck):
    page = dashboard.render(dashboard.collect(duck, built_at=BUILT))
    assert page.startswith("<!DOCTYPE html>")
    assert "make run" in page
    assert "make monitor" in page


def test_reconciliation_finds_the_denominator_the_dashboard_used(duck):
    _otp_tables(duck, shown=75 / 94)
    recon = dashboard.load_recon(duck, CATALOGUE)
    assert not recon["ok"]
    assert recon["cause"] == "completed"
    assert "Reproduces the dashboard" in dashboard.sec_recon({"recon": recon})


def test_matching_numbers_pass_reconciliation(duck):
    _otp_tables(duck, shown=0.75)
    recon = dashboard.load_recon(duck, CATALOGUE)
    assert recon["ok"]
    assert recon["cause"] == "scheduled"


def test_report_health_lists_red_reports_first(duck):
    duck.write_rows("report_status",
                    [("as_of", "TIMESTAMP"), ("report_id", "STRING"), ("name", "STRING"),
                     ("owner", "STRING"), ("critical", "BOOLEAN"), ("status", "STRING")],
                    [(BUILT, "A", "Alpha report", "Ops", False, "GREEN"),
                     (BUILT, "B", "Bravo report", "Ops", True, "RED")])
    duck.write_rows("report_health",
                    [("as_of", "TIMESTAMP"), ("report_id", "STRING"), ("check_name", "STRING"),
                     ("status", "STRING"), ("detail", "STRING")],
                    [(BUILT, "B", "refresh", "FAIL", "refresh failed at 05:30: credentials expired"),
                     (BUILT, "A", "refresh", "PASS", "refreshed at 05:40")])
    html = dashboard.sec_health({"health": dashboard.load_health(duck)})
    assert html.index("Bravo report") < html.index("Alpha report")
    assert "Refresh failed at 05:30" in html


def test_text_from_the_data_is_escaped():
    rule = {"rule_id": "R1", "description": "<b>bad</b> value. More text.", "dimension": "Validity",
            "severity": "warning", "rows_failed": 1, "pass_rate": 0.9, "status": "WARN"}
    html = dashboard.sec_rules({"rules": [rule]})
    assert "<b>bad</b>" not in html
    assert "&lt;b&gt;bad&lt;/b&gt;" in html
