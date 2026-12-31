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


SUMMARY = {"run_ts": BUILT, "period_start": dt.date(2026, 9, 1), "period_end": dt.date(2026, 9, 30),
           "rows_total": 1000, "rows_clean": 1000, "rows_quarantined": 0, "rows_with_warnings": 5,
           "overall_score": 0.999}


def _rule(rule_id, status, rows_failed=0, severity="critical", dimension="Validity"):
    return {"rule_id": rule_id, "description": "A check. More text.", "dimension": dimension,
            "severity": severity, "rows_checked": 1000, "rows_failed": rows_failed,
            "pass_rate": 1 - rows_failed / 1000, "status": status}


def test_axis_scales_are_round_and_start_at_zero():
    from dq.dashboard_charts import nice_scale
    assert nice_scale(4298) == (5000, 1000)
    assert nice_scale(40) == (40, 10)
    assert nice_scale(12) == (15, 5)
    assert nice_scale(0) == (1.0, 1.0)


def test_the_headline_names_the_wrong_number_when_the_data_is_sound(duck):
    _otp_tables(duck, shown=75 / 94)
    d = {"summary": SUMMARY, "rules": [_rule("R1", "PASS"), _rule("R2", "WARN", 5, "warning")],
         "health": None, "recon": dashboard.load_recon(duck, CATALOGUE)}
    head, text = dashboard.verdict(d)
    assert head == "The flight data is sound. A dashboard shows the wrong number."
    assert "79.79%" in text and "75.00%" in text
    assert "completed flights" in text


def test_the_headline_leads_with_failing_critical_rules():
    d = {"summary": SUMMARY, "rules": [_rule("R1", "FAIL", 3), _rule("R2", "FAIL", 1)],
         "health": None, "recon": None}
    head, _ = dashboard.verdict(d)
    assert head.startswith("2 critical rules failing")
    assert dashboard.verdict({"summary": None})[0] == "No results yet."


def test_bars_are_drawn_from_zero_and_an_empty_value_draws_no_bar():
    from dq.dashboard_charts import bar_chart
    html = bar_chart([{"label": "A", "value": 4298, "text": "4,298", "tip": "A"},
                      {"label": "B", "value": 0, "text": "0", "tip": "B"}],
                     "Name", "Rows flagged")
    assert 'class="fill " style="width:85.9600%"' in html
    assert html.count('class="fill') == 1
    assert ">0</span>" in html and ">5,000</span>" in html


def test_dimension_scores_are_listed_as_numbers_not_drawn_as_bars():
    dims = [{"dimension": "Validity", "rules": 2, "rules_failing": 1, "rows_failed": 40, "score": 0.996},
            {"dimension": "Completeness", "rules": 1, "rules_failing": 0, "rows_failed": 0, "score": 1.0}]
    html = dashboard.sec_dimensions({"dimensions": dims})
    assert "99.600%" in html and "100.000%" in html
    assert html.count('class="fill') == 1
    assert html.index("Validity") < html.index("Completeness")
    assert "Bars start at zero" in html


def test_reconciliation_chart_says_its_scale_is_zoomed(duck):
    _otp_tables(duck, shown=75 / 94)
    html = dashboard.sec_recon({"recon": dashboard.load_recon(duck, CATALOGUE)})
    assert "Zoomed scale" in html
    assert "Completed: 94 flights. The dashboard divides by this" in html
    assert "Scheduled: 100 flights" in html


def test_a_missed_fault_shows_as_a_failure_with_the_gap_visible():
    faults = {"rows": [("duplicate", "UNI_FLIGHT_KEY", 40, 38), ("impossible_time", "VAL_TIME_HHMM", 20, 20)],
              "days": []}
    html = dashboard.sec_faults({"faults": faults})
    assert "58 of 60" in html
    assert "38 of 40" in html
    assert 'class="track"' in html
    assert "2 missed" in html
    assert html.index("Duplicate flight") < html.index("Impossible clock time")


def test_the_report_panel_lists_the_catalogue_before_the_monitor_has_run(duck):
    page = dashboard.render(dashboard.collect(duck, catalogue=CATALOGUE, built_at=BUILT))
    assert "make monitor" in page
    assert "1 report in the catalogue, waiting for their first check" in page
    assert page.count("Not run</td>") == 8


def test_report_names_are_escaped_inside_tooltips():
    health = {"as_of": BUILT, "reports": [
        {"report_id": "X", "name": "<script>x</script>", "owner": "Ops", "critical": True, "status": "RED",
         "checks": [{"report_id": "X", "check_name": "refresh", "status": "FAIL", "detail": "late <b>"}]}]}
    html = dashboard.sec_health({"health": health})
    assert "<script>x" not in html
    assert "&lt;script&gt;x&lt;/script&gt;" in html


def test_the_full_page_has_no_long_dashes_and_keeps_the_honesty_labels(duck):
    _otp_tables(duck, shown=75 / 94)
    duck.write_rows("dq_scorecard",
                    [("rule_id", "STRING"), ("description", "STRING"), ("dimension", "STRING"),
                     ("severity", "STRING"), ("rows_checked", "BIGINT"), ("rows_failed", "BIGINT"),
                     ("pass_rate", "DOUBLE"), ("status", "STRING")],
                    [("R1", "A check.", "Validity", "warning", 10, 1, 0.9, "WARN")])
    page = dashboard.render(dashboard.collect(duck, catalogue=CATALOGUE, built_at=BUILT))
    assert "\u2014" not in page
    for label in ("Real", "Simulated", "Synthetic"):
        assert f">{label}</span>" in page
    assert "Hide keyword notes" in page
