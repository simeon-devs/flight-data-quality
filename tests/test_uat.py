import datetime as dt

from dq.uat import run_uat, type_family

CLASSIFICATION = {"daily_report": {"analyst_facing": True,
                                   "default": {"classification": "Internal", "raw_pii": False}}}

SPEC = {
    "table": "daily_report",
    "schema": {"day": "date", "airline": "string", "flights": "integer", "otp": "decimal"},
    "min_rows": 1,
    "reconciliation": [{"name": "flights match source",
                        "target_sql": "SELECT SUM(flights) FROM daily_report",
                        "source_sql": "SELECT COUNT(*) FROM source_flights"}],
    "key": ["day", "airline"],
    "null_thresholds": {"otp": 0},
    "business_rules": [{"name": "otp between 0 and 1", "fail_if": "otp < 0 OR otp > 1"}],
    "manual": ["Sign-off recorded"],
}


def _setup(duck, rows, source_rows=3):
    duck.write_rows("daily_report", [("day", "DATE"), ("airline", "STRING"),
                                     ("flights", "BIGINT"), ("otp", "DOUBLE")], rows)
    duck.write_rows("source_flights", [("id", "BIGINT")], [(i,) for i in range(source_rows)])


def by_item(results):
    out = {}
    for r in results:
        out.setdefault(r.item, []).append(r.status)
    return out


def test_good_table_passes(duck):
    d = dt.date(2026, 9, 1)
    _setup(duck, [(d, "DL", 2, 0.5), (d, "AA", 1, 1.0)])
    results = run_uat(duck, SPEC, CLASSIFICATION)
    assert all(r.status in ("PASS", "MANUAL") for r in results), results
    assert by_item(results)["7"] == ["MANUAL"]


def test_bad_table_fails_the_right_items(duck):
    d = dt.date(2026, 9, 1)
    # duplicate key, null otp, otp out of range, totals do not match source (4 vs 3)
    _setup(duck, [(d, "DL", 2, 1.5), (d, "DL", 1, None), (d, "AA", 1, 0.9)])
    items = by_item(run_uat(duck, SPEC, CLASSIFICATION))
    assert items["2b"] == ["FAIL"]
    assert items["3"] == ["FAIL"]
    assert items["4"] == ["FAIL"]
    assert items["5"] == ["FAIL"]
    assert items["1"] == ["PASS"] and items["6"] == ["PASS"]


def test_schema_and_pii_problems_are_reported(duck):
    duck.write_rows("daily_report", [("day", "STRING"), ("airline", "STRING"), ("flights", "BIGINT"),
                                     ("otp", "DOUBLE"), ("email", "STRING")],
                    [("2026-09-01", "DL", 3, 0.5, "a@example.com")])
    duck.write_rows("source_flights", [("id", "BIGINT")], [(i,) for i in range(3)])
    classification = {"daily_report": {"columns": {c: {"raw_pii": False} for c in
                                                   ("day", "airline", "flights", "otp")}}}
    results = {r.item: r for r in run_uat(duck, SPEC, classification)}
    assert results["1"].status == "FAIL" and "day is string" in results["1"].detail
    assert "unexpected: email" in results["1"].detail
    assert results["6"].status == "FAIL" and "email" in results["6"].detail


def test_type_families_cover_both_engines():
    assert type_family("VARCHAR") == type_family("string") == "string"
    assert type_family("BIGINT") == type_family("bigint") == type_family("HUGEINT") == "integer"
    assert type_family("DOUBLE") == type_family("decimal(10,2)") == "decimal"
    assert type_family("DATE") == "date"
