"""Load and validate the rule file (config/rules.yaml)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional

import yaml

DIMENSIONS = ("Completeness", "Validity", "Uniqueness", "Consistency", "Timeliness")
SEVERITIES = ("critical", "warning")
TARGETS = ("flights", "daily")

_ID_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
_PARAM_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")


class RuleError(ValueError):
    pass


@dataclass(frozen=True)
class Rule:
    id: str
    dimension: str
    severity: str
    description: str
    fail_if: str
    scope: str = "TRUE"
    target: str = "flights"

    @property
    def flag_col(self) -> str:
        return f"f_{self.id}"


def render(text: str, params: Dict[str, object]) -> str:
    """Replace {{name}} with params[name]; unknown names are an error."""

    def sub(m):
        key = m.group(1)
        if key not in params:
            raise RuleError(f"unknown parameter {{{{{key}}}}}")
        return str(params[key])

    return _PARAM_RE.sub(sub, text)


def parse_rules(doc: dict, overrides: Optional[Dict[str, object]] = None) -> List[Rule]:
    params = dict(doc.get("params") or {})
    params.update(overrides or {})
    raw_rules = doc.get("rules") or []
    if not raw_rules:
        raise RuleError("no rules defined")

    rules, seen = [], set()
    for i, r in enumerate(raw_rules):
        rid = r.get("id")
        where = f"rule #{i + 1} ({rid})"
        if not rid or not _ID_RE.match(rid):
            raise RuleError(f"{where}: id must be UPPER_SNAKE_CASE")
        if rid in seen:
            raise RuleError(f"{where}: duplicate id")
        seen.add(rid)
        for field in ("dimension", "severity", "description", "fail_if"):
            if not r.get(field):
                raise RuleError(f"{where}: missing '{field}'")
        if r["dimension"] not in DIMENSIONS:
            raise RuleError(f"{where}: dimension must be one of {DIMENSIONS}")
        if r["severity"] not in SEVERITIES:
            raise RuleError(f"{where}: severity must be one of {SEVERITIES}")
        target = r.get("target", "flights")
        if target not in TARGETS:
            raise RuleError(f"{where}: target must be one of {TARGETS}")

        fail_if = render(str(r["fail_if"]).strip(), params)
        scope = render(str(r.get("scope") or "TRUE").strip(), params)
        for sql in (fail_if, scope):
            if ";" in sql:
                raise RuleError(f"{where}: SQL must be a single expression (no ';')")
        rules.append(
            Rule(
                id=rid,
                dimension=r["dimension"],
                severity=r["severity"],
                description=render(" ".join(str(r["description"]).split()), params),
                fail_if=fail_if,
                scope=scope,
                target=target,
            )
        )
    return rules


def load_rules(path: str, overrides: Optional[Dict[str, object]] = None):
    """Return (rules, params) from a YAML rule file. `overrides` replaces params."""
    with open(path, encoding="utf-8") as fh:
        doc = yaml.safe_load(fh)
    params = dict(doc.get("params") or {})
    params.update(overrides or {})
    return parse_rules(doc, overrides), params
