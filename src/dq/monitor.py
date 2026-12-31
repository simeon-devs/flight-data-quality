"""Report health checks: is each dashboard refreshed, fresh and showing the right numbers?

Every check returns a CheckResult with a status:
  PASS  the check is fine
  WARN  something to look at, the report is still usable
  FAIL  the report should not be trusted until it is fixed

overall_status() turns the checks of one report into GREEN, AMBER or RED.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence

import yaml


@dataclass
class CheckResult:
    check: str
    status: str  # PASS | WARN | FAIL
    detail: str


@dataclass
class ReportHealth:
    report: dict
    results: List[CheckResult]
    status: str  # GREEN | AMBER | RED


REQUIRED_FIELDS = ("id", "name", "owner", "critical", "refresh_by", "freshness", "kpis")
REPORT_ID = re.compile(r"^[A-Z][A-Z0-9_]*$")
KPI_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


def load_catalogue(path: str) -> dict:
    """Read config/reports.yaml and check each entry has what the monitor needs."""
    with open(path, encoding="utf-8") as fh:
        catalogue = yaml.safe_load(fh)
    seen = set()
    for rep in catalogue.get("reports", []):
        rid = rep.get("id", "?")
        missing = [k for k in REQUIRED_FIELDS if k not in rep]
        if missing:
            raise ValueError(f"report {rid} is missing: {', '.join(missing)}")
        if not REPORT_ID.match(rid) or rid in seen:
            raise ValueError(f"report id {rid!r} must be unique and UPPER_SNAKE_CASE")
        seen.add(rid)
        for kpi in rep["kpis"]:
            if not KPI_NAME.match(kpi.get("name", "")) or "source_sql" not in kpi or "tolerance" not in kpi:
                raise ValueError(f"report {rid}: each KPI needs a lower_snake name, source_sql and tolerance")
    return catalogue


def check_refresh(refreshes: Sequence[tuple], as_of: dt.datetime, refresh_by: str) -> CheckResult:
    """Did the report refresh today, successfully and on time?

    refreshes: (refreshed_at, status, message) rows for one report, in any order.
    The latest refresh of the day counts, so a successful retry clears a failure.
    """
    hh, mm = (int(x) for x in refresh_by.split(":"))
    deadline = dt.datetime.combine(as_of.date(), dt.time(hh, mm))
    past = [r for r in refreshes if r[0] <= as_of]
    today = [r for r in past if r[0].date() == as_of.date()]
    if not today:
        if as_of < deadline:
            return CheckResult("refresh", "PASS", f"not due yet (due by {refresh_by})")
        last = max((r[0] for r in past), default=None)
        since = f"last refresh {last:%Y-%m-%d %H:%M}" if last else "never refreshed"
        return CheckResult("refresh", "FAIL", f"no refresh today ({since})")
    refreshed_at, status, message = max(today, key=lambda r: r[0])
    if status != "Completed":
        return CheckResult("refresh", "FAIL", f"refresh {status.lower()} at {refreshed_at:%H:%M}: {message}")
    if refreshed_at > deadline:
        return CheckResult("refresh", "WARN", f"refreshed late at {refreshed_at:%H:%M} (due by {refresh_by})")
    return CheckResult("refresh", "PASS", f"refreshed at {refreshed_at:%H:%M}")


def check_source_quality(overall_score: Optional[float], min_score: float) -> CheckResult:
    """A report is only as good as its data: warn when the source quality score is low."""
    if overall_score is None:
        return CheckResult("source_quality", "WARN", "no data quality run found for the sources")
    if overall_score < min_score:
        return CheckResult("source_quality", "WARN",
                           f"source data quality {overall_score:.2%} is below {min_score:.0%}")
    return CheckResult("source_quality", "PASS", f"source data quality {overall_score:.3%}")


def check_freshness(latest_date: Optional[dt.date], as_of_date: dt.date, max_lag_days: int) -> CheckResult:
    """Is the newest data recent enough?

    PASS when latest_date is at most max_lag_days before as_of_date.
    FAIL when it is older, or when there is no data at all (latest_date is None).
    The check name is "freshness". The detail says the newest date and how many days old it is,
    for example "newest data is 2026-09-28 (3 days old, max 1)".

    Hint: subtracting two dates gives a timedelta; its .days is a number. Handle None first.
    """
    raise NotImplementedError("Simeon writes this (step 1)")


def check_kpi(name: str, dashboard_value: Optional[float], source_value: Optional[float],
              tolerance: float) -> CheckResult:
    """Does the number on the dashboard match the same number recomputed from the source?

    relative difference = |dashboard_value - source_value| / |source_value|
    PASS when it is at most tolerance (0.001 means 0.1%). When source_value is 0, use the
    absolute difference instead (you can't divide by zero).
    FAIL when either value is missing (None).
    The check name is f"kpi:{name}". The detail shows both numbers.

    Hint: abs(); f"{0.8391:g}" prints 0.8391 and f"{0.0144:.2%}" prints 1.44%.
    """
    raise NotImplementedError("Simeon writes this (step 2)")


def overall_status(results: Sequence[CheckResult], critical: bool) -> str:
    """GREEN, AMBER or RED for one report.

    No checks at all: AMBER (nothing checked is not the same as healthy).
    Any FAIL: RED for a critical report, AMBER for the others.
    Otherwise any WARN: AMBER.
    Otherwise: GREEN.

    Hint: put the statuses in a set: {r.status for r in results}.
    """
    raise NotImplementedError("Simeon writes this (step 3)")
