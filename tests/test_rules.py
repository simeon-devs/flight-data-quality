import pytest
import yaml

from conftest import RULES_PATH
from dq.rules import DIMENSIONS, RuleError, load_rules, parse_rules


def test_project_rule_file_loads_and_covers_every_dimension():
    rules, params = load_rules(RULES_PATH)
    ids = [r.id for r in rules]
    assert len(ids) == len(set(ids))
    assert {r.dimension for r in rules} == set(DIMENSIONS)
    assert {r.severity for r in rules} == {"critical", "warning"}


def test_params_are_substituted_everywhere():
    rules, _ = load_rules(RULES_PATH)
    for r in rules:
        for text in (r.fail_if, r.scope, r.description):
            assert "{{" not in text, r.id


def test_period_override_changes_the_sql():
    rules, params = load_rules(RULES_PATH, {"period_start": "2026-10-01", "period_end": "2026-10-31"})
    rule = next(r for r in rules if r.id == "TIM_DATE_IN_PERIOD")
    assert "DATE '2026-10-01'" in rule.fail_if and "DATE '2026-10-31'" in rule.fail_if
    assert params["period_start"] == "2026-10-01"


def _doc(**changes):
    rule = {"id": "VAL_X", "dimension": "Validity", "severity": "critical",
            "description": "x", "fail_if": "Distance <= 0"}
    rule.update(changes)
    return {"params": {"a": 1}, "rules": [rule]}


@pytest.mark.parametrize("changes, message", [
    ({"severity": "high"}, "severity"),
    ({"dimension": "Accuracy"}, "dimension"),
    ({"id": "val_x"}, "UPPER_SNAKE_CASE"),
    ({"fail_if": "1 = 1; DROP TABLE flights_raw"}, "single expression"),
    ({"fail_if": "Distance > {{missing}}"}, "unknown parameter"),
    ({"target": "airports"}, "target"),
    ({"fail_if": ""}, "missing"),
])
def test_invalid_rules_are_rejected(changes, message):
    with pytest.raises(RuleError, match=message):
        parse_rules(_doc(**changes))


def test_duplicate_ids_are_rejected():
    doc = _doc()
    doc["rules"].append(dict(doc["rules"][0]))
    with pytest.raises(RuleError, match="duplicate"):
        parse_rules(doc)


def test_rule_file_is_plain_yaml():
    with open(RULES_PATH, encoding="utf-8") as fh:
        doc = yaml.safe_load(fh)
    assert set(doc) == {"params", "rules"}
