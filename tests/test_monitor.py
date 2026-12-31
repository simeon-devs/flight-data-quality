"""Unit tests for the report monitor checks. No database needed."""

import datetime as dt
import os

import pytest

from dq.monitor import (CheckResult, check_freshness, check_kpi, check_refresh,
                        check_source_quality, load_catalogue, overall_status)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AS_OF = dt.datetime(2026, 10, 1, 7, 0)
D = dt.date


def T(h, m, day=1):
    return dt.datetime(2026, 10, day, h, m)


# ---------- check_refresh ----------

def test_refresh_on_time_passes():
    assert check_refresh([(T(5, 42), "Completed", "")], AS_OF, "06:00").status == "PASS"


def test_refresh_failed_fails_with_the_error_message():
    r = check_refresh([(T(5, 30), "Failed", "Data source credentials expired")], AS_OF, "06:00")
    assert r.status == "FAIL" and "credentials expired" in r.detail


def test_refresh_late_warns():
    assert check_refresh([(T(6, 40), "Completed", "")], AS_OF, "06:00").status == "WARN"


def test_successful_retry_after_a_failure_passes():
    rows = [(T(5, 30), "Failed", "timeout"), (T(5, 50), "Completed", "")]
    assert check_refresh(rows, AS_OF, "06:00").status == "PASS"


def test_no_refresh_today_fails_and_says_when_it_last_ran():
    r = check_refresh([(dt.datetime(2026, 9, 30, 5, 45), "Completed", "")], AS_OF, "06:00")
    assert r.status == "FAIL" and "2026-09-30" in r.detail


def test_refresh_not_due_yet_passes():
    assert check_refresh([], dt.datetime(2026, 10, 1, 5, 0), "06:00").status == "PASS"


# ---------- check_source_quality ----------

def test_source_quality():
    assert check_source_quality(0.9998, 0.99).status == "PASS"
    assert check_source_quality(0.95, 0.99).status == "WARN"
    assert check_source_quality(None, 0.99).status == "WARN"


# ---------- check_freshness ----------

def test_freshness_passes_when_data_is_one_day_old():
    r = check_freshness(D(2026, 9, 30), D(2026, 10, 1), max_lag_days=1)
    assert r.check == "freshness" and r.status == "PASS"
    assert "2026-09-30" in r.detail


def test_freshness_fails_when_data_is_too_old():
    r = check_freshness(D(2026, 9, 28), D(2026, 10, 1), max_lag_days=1)
    assert r.status == "FAIL"
    assert "3 days" in r.detail


def test_freshness_fails_when_there_is_no_data():
    assert check_freshness(None, D(2026, 10, 1), max_lag_days=1).status == "FAIL"


# ---------- check_kpi ----------

def test_kpi_passes_inside_tolerance():
    r = check_kpi("otp", 0.8273, 0.8272, tolerance=0.001)
    assert r.check == "kpi:otp" and r.status == "PASS"


def test_kpi_fails_outside_tolerance_and_shows_both_numbers():
    r = check_kpi("otp", 0.8391, 0.8272, tolerance=0.001)
    assert r.status == "FAIL"
    assert "0.8391" in r.detail and "0.8272" in r.detail


def test_kpi_needs_an_exact_match_when_tolerance_is_zero():
    assert check_kpi("flights", 18529, 18529, tolerance=0).status == "PASS"
    assert check_kpi("flights", 18528, 18529, tolerance=0).status == "FAIL"


def test_kpi_uses_the_absolute_difference_when_the_source_is_zero():
    assert check_kpi("cancelled", 0, 0, tolerance=0).status == "PASS"
    assert check_kpi("cancelled", 2, 0, tolerance=0.5).status == "FAIL"


def test_kpi_fails_when_a_value_is_missing():
    assert check_kpi("otp", None, 0.8272, tolerance=0.001).status == "FAIL"


# ---------- overall_status ----------

def _results(*statuses):
    return [CheckResult(f"check{i}", s, "") for i, s in enumerate(statuses)]


def test_all_checks_passing_is_green():
    assert overall_status(_results("PASS", "PASS"), critical=True) == "GREEN"


def test_a_warning_is_amber():
    assert overall_status(_results("PASS", "WARN"), critical=True) == "AMBER"


def test_a_failure_on_a_critical_report_is_red():
    assert overall_status(_results("PASS", "FAIL"), critical=True) == "RED"


def test_a_failure_on_a_normal_report_is_amber():
    assert overall_status(_results("FAIL", "WARN"), critical=False) == "AMBER"


def test_no_checks_at_all_is_amber():
    assert overall_status([], critical=False) == "AMBER"


# ---------- catalogue ----------

def test_project_catalogue_has_the_four_reports():
    cat = load_catalogue(os.path.join(ROOT, "config", "reports.yaml"))
    ids = {r["id"] for r in cat["reports"]}
    assert ids == {"OPS_OTP_DAILY", "OPS_CANCELLATIONS", "OPS_DELAY_CAUSES", "DQ_SCORECARD"}
    for rep in cat["reports"]:
        assert rep["kpis"], f"{rep['id']} needs at least one KPI"


def test_catalogue_rejects_an_entry_with_missing_fields(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("reports:\n  - id: X\n    name: X\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing"):
        load_catalogue(str(p))
