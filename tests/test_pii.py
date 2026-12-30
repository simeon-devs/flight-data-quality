import datetime as dt
import re

import pytest

from conftest import CLASSIFICATION_PATH
from dq import pii

FLIGHTS = [(dt.date(2026, 9, 15), "DL", "100", "ATL", "LAX"),
           (dt.date(2026, 9, 15), "AA", "1", "JFK", "LAX")]


def _manifest(duck):
    duck.write_rows("passenger_manifest", pii.MANIFEST_COLUMNS, pii.generate_manifest(FLIGHTS, seed=1))


def test_manifest_is_deterministic_and_clearly_synthetic():
    a = pii.generate_manifest(FLIGHTS, seed=3)
    b = pii.generate_manifest(FLIGHTS, seed=3)
    assert a == b and len(a) >= 16
    idx = {name: i for i, (name, _) in enumerate(pii.MANIFEST_COLUMNS)}
    for row in a:
        assert row[idx["email"]].split("@")[1] in pii.EMAIL_DOMAINS
        assert row[idx["phone"]].startswith("+1-555-01")
        assert re.match(r"^ZX\d{7}$", row[idx["passport_number"]])
        assert row[idx["record_source"]] == "SYNTHETIC"
    seats = [(r[idx["flight_number"]], r[idx["seat"]]) for r in a]
    assert len(seats) == len(set(seats))  # no seat sold twice on a flight


def test_masked_view_passes_all_checks(duck):
    _manifest(duck)
    pii.create_analyst_view(duck, "test-salt-123")
    results = pii.run_pii_checks(duck, pii.load_classification(CLASSIFICATION_PATH),
                                 analyst_tables=("manifest_analyst_v",))
    assert all(ok for _, ok, _ in results), results
    key, email = duck.query("SELECT passenger_key, email_masked FROM manifest_analyst_v LIMIT 1")[0]
    assert re.match(r"^[0-9a-f]{64}$", key)
    assert re.match(r"^[a-z]\*\*\*@example\.(com|org|net)$", email)


def test_same_passport_gives_same_key_and_salt_matters(duck):
    _manifest(duck)
    pii.create_analyst_view(duck, "salt-one-111")
    first = duck.query("SELECT passenger_key FROM manifest_analyst_v ORDER BY passenger_key")
    pii.create_analyst_view(duck, "salt-one-111")
    assert duck.query("SELECT passenger_key FROM manifest_analyst_v ORDER BY passenger_key") == first
    pii.create_analyst_view(duck, "salt-two-222")
    assert duck.query("SELECT passenger_key FROM manifest_analyst_v ORDER BY passenger_key") != first


def test_leaky_views_are_caught(duck):
    _manifest(duck)
    classification = pii.load_classification(CLASSIFICATION_PATH)
    # 1. A raw PII column left in the view.
    duck.execute("CREATE OR REPLACE VIEW manifest_analyst_v AS SELECT email, airline FROM passenger_manifest")
    results = pii.run_pii_checks(duck, classification, analyst_tables=("manifest_analyst_v",))
    assert not any(ok for _, ok, _ in results)
    # 2. A renamed column: the name looks harmless, the values are passport numbers.
    duck.execute("CREATE OR REPLACE VIEW manifest_analyst_v AS "
                 "SELECT passport_number AS ref_code, airline FROM passenger_manifest")
    leaks = pii.value_leaks(duck, "passenger_manifest",
                            pii.raw_pii_columns(classification["passenger_manifest"]), "manifest_analyst_v")
    assert [c for c, _ in leaks] == ["ref_code"]
    problems = pii.column_findings(duck, "manifest_analyst_v", classification)
    assert any("ref_code" in p and "not classified" in p for p in problems)


def test_weak_salt_is_rejected(duck):
    with pytest.raises(ValueError):
        pii.create_analyst_view(duck, "x'; DROP")
