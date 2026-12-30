"""User acceptance test (UAT) for a new table delivered by IT.

Runs the automatable items of docs/UAT_CHECKLIST.md against a table, driven by a
YAML spec in config/uat/. Each item gives PASS, FAIL or MANUAL (needs a person).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

import yaml

from .pii import column_findings

TYPE_FAMILIES = {
    "string": {"string", "varchar", "text", "char"},
    "integer": {"tinyint", "smallint", "int", "integer", "bigint", "hugeint", "long", "short", "byte"},
    "decimal": {"double", "float", "real", "decimal", "numeric"},
    "date": {"date"},
    "timestamp": {"timestamp", "timestamp_ntz", "timestamp with time zone", "datetime"},
    "boolean": {"boolean", "bool"},
}


def type_family(db_type: str) -> str:
    base = db_type.lower().split("(")[0].strip()
    for family, names in TYPE_FAMILIES.items():
        if base in names:
            return family
    return base


@dataclass
class Result:
    item: str
    check: str
    status: str  # PASS | FAIL | MANUAL
    detail: str


def load_spec(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def run_uat(backend, spec: dict, classification: Dict[str, dict] = None) -> List[Result]:
    t = spec["table"]
    out: List[Result] = []

    def add(item, check, ok, detail):
        out.append(Result(item, check, "PASS" if ok else "FAIL", detail))

    # 1. Schema: expected columns exist with the expected type family.
    actual = {n.lower(): type_family(ty) for n, ty in backend.columns(t)}
    expected = {k.lower(): v for k, v in spec.get("schema", {}).items()}
    missing = [c for c in expected if c not in actual]
    wrong = [f"{c} is {actual[c]}, expected {v}" for c, v in expected.items()
             if c in actual and actual[c] != v]
    extra = [c for c in actual if c not in expected]
    problems = ([f"missing: {', '.join(missing)}"] if missing else []) + wrong
    if extra and not spec.get("allow_extra_columns", False):
        problems.append(f"unexpected: {', '.join(extra)}")
    add("1", "Schema matches the specification", not problems, "; ".join(problems) or
        f"{len(expected)} columns checked")

    # 2. Row count and reconciliation against the source.
    n = int(backend.query(f"SELECT COUNT(*) FROM {t}")[0][0])
    min_rows = int(spec.get("min_rows", 1))
    add("2a", f"Row count at least {min_rows}", n >= min_rows, f"{n:,} rows")
    for rec in spec.get("reconciliation", []):
        target = backend.query(rec["target_sql"])[0][0] or 0
        source = backend.query(rec["source_sql"])[0][0] or 0
        diff = float(target) - float(source)
        tol = float(rec.get("tolerance", 0))
        add("2b", f"Reconciliation: {rec['name']}", abs(diff) <= tol,
            f"table {float(target):,.0f} vs source {float(source):,.0f} (difference {diff:,.0f})")

    # 3. Key uniqueness.
    key = spec.get("key")
    if key:
        cols = ", ".join(key)
        dups = int(backend.query(
            f"SELECT COUNT(*) FROM (SELECT {cols} FROM {t} GROUP BY {cols} HAVING COUNT(*) > 1) d")[0][0])
        nulls = int(backend.query(
            f"SELECT COUNT(*) FROM {t} WHERE " + " OR ".join(f"{c} IS NULL" for c in key))[0][0])
        add("3", f"Key is unique and not null ({cols})", dups == 0 and nulls == 0,
            f"{dups} duplicate keys, {nulls} rows with a null key part")

    # 4. Null thresholds (maximum share of NULLs per column).
    for col, max_share in (spec.get("null_thresholds") or {}).items():
        nulls = int(backend.query(
            f"SELECT COALESCE(SUM(CASE WHEN {col} IS NULL THEN 1 ELSE 0 END), 0) FROM {t}")[0][0])
        share = nulls / n if n else 0.0
        add("4", f"Nulls in {col} at most {float(max_share):.1%}", share <= float(max_share),
            f"{nulls:,} nulls ({share:.2%})")

    # 5. Business rules: no row may match fail_if.
    for rule in spec.get("business_rules", []):
        bad = int(backend.query(
            f"SELECT COUNT(*) FROM {t} WHERE {rule['fail_if']}")[0][0])
        add("5", f"Business rule: {rule['name']}", bad == 0, f"{bad:,} rows break the rule")

    # 6. PII classification.
    if spec.get("pii_check", True):
        if classification is None:
            out.append(Result("6", "PII classification", "FAIL", "no classification file given"))
        else:
            problems = column_findings(backend, t, classification)
            add("6", "All columns classified, no raw PII", not problems,
                "; ".join(problems) or "ok")

    # 7. Items that need a person.
    for text in spec.get("manual", []):
        out.append(Result("7", text, "MANUAL", "to be confirmed by a person"))
    return out


def format_results(table: str, results: List[Result]) -> str:
    width = max(len(r.check) for r in results) if results else 10
    lines = [f"UAT for table: {table}", ""]
    for r in results:
        lines.append(f"[{r.status:<6}] {r.item:<3} {r.check:<{width}}  {r.detail}")
    fails = sum(r.status == "FAIL" for r in results)
    manual = sum(r.status == "MANUAL" for r in results)
    passed = sum(r.status == "PASS" for r in results)
    lines += ["", f"{passed} passed, {fails} failed, {manual} manual."]
    lines.append("Result: NOT READY for sign-off" if fails else
                 "Result: automated checks passed; ready for manual review and sign-off")
    return "\n".join(lines)
