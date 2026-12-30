"""PII governance demo on a SYNTHETIC passenger manifest.

BTS data has no personal data, so this module generates a small, seeded, clearly
synthetic manifest linked to real flights, then:
  1. builds a masked analyst view (sql/manifest_analyst_view.sql)
  2. checks that every analyst facing column is classified and none is raw PII
  3. checks that no raw PII value appears anywhere in the analyst view

Fake data rules: emails use the reserved example.com/.org/.net domains, phone
numbers use the fictional +1-555-01xx range, passport numbers start with ZX.
"""

from __future__ import annotations

import datetime as dt
import random
import re
from typing import Dict, List, Sequence, Tuple

import yaml

from .backends import run_script
from .engine import SQL_DIR, read_sql

FIRST_NAMES = [
    "Aisha", "Omar", "Fatima", "Yusuf", "Mariam", "Khalid", "Layla", "Hamad", "Noura", "Saeed",
    "Priya", "Arjun", "Ananya", "Rohan", "Meera", "Vikram", "Maria", "Jose", "Angelica", "Paolo",
    "Emma", "James", "Olivia", "Liam", "Sophie", "Lucas", "Chloe", "Noah", "Amara", "Kwame",
    "Chen", "Mei", "Hiro", "Yuki", "Elena", "Mateo", "Ines", "Karim", "Leila", "Daniel",
]
LAST_NAMES = [
    "Al Mansoori", "Al Hashimi", "Haddad", "Khan", "Rahman", "Sharma", "Patel", "Iyer", "Reddy",
    "Santos", "Reyes", "Cruz", "Smith", "Jones", "Brown", "Martin", "Dubois", "Muller", "Rossi",
    "Garcia", "Okafor", "Mensah", "Wang", "Li", "Tanaka", "Sato", "Ivanova", "Novak", "Silva",
    "Nasser", "Farouk", "Hassan", "Kowalski", "Andersson", "Byrne", "Costa", "Ahmed", "Ali",
]
NATIONALITIES = ["AE", "IN", "PK", "PH", "GB", "US", "EG", "JO", "FR", "DE", "AU", "CA",
                 "NG", "KE", "CN", "JP", "BR", "SA", "LB", "ZA"]
EMAIL_DOMAINS = ["example.com", "example.org", "example.net"]
CABINS = [("Economy", 0.82), ("Business", 0.15), ("First", 0.03)]
_REF_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

MANIFEST_COLUMNS = [
    ("passenger_id", "STRING"), ("booking_ref", "STRING"), ("first_name", "STRING"),
    ("last_name", "STRING"), ("date_of_birth", "DATE"), ("nationality", "STRING"),
    ("passport_number", "STRING"), ("email", "STRING"), ("phone", "STRING"),
    ("frequent_flyer_number", "STRING"), ("seat", "STRING"), ("cabin_class", "STRING"),
    ("flight_date", "DATE"), ("airline", "STRING"), ("flight_number", "STRING"),
    ("origin", "STRING"), ("dest", "STRING"), ("record_source", "STRING"),
]

SELECT_FLIGHTS_SQL = (
    "SELECT FlightDate, Reporting_Airline, Flight_Number_Reporting_Airline, Origin, Dest "
    "FROM flights_clean WHERE Cancelled = 0 AND FlightDate = DATE '{date}' "
    "ORDER BY Reporting_Airline, Flight_Number_Reporting_Airline, Origin, CRSDepTime "
    "LIMIT {limit}"
)


def _cabin(rng: random.Random) -> str:
    x, acc = rng.random(), 0.0
    for name, weight in CABINS:
        acc += weight
        if x < acc:
            return name
    return CABINS[-1][0]


def generate_manifest(flights: Sequence[tuple], seed: int = 7,
                      min_pax: int = 8, max_pax: int = 30) -> List[tuple]:
    """flights: (flight_date, airline, flight_number, origin, dest). Same seed, same output."""
    rng = random.Random(seed)
    rows, pid = [], 0
    for flight_date, airline, flight_number, origin, dest in flights:
        taken = set()
        for _ in range(rng.randint(min_pax, max_pax)):
            pid += 1
            first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
            dob = dt.date(1950, 1, 1) + dt.timedelta(days=rng.randint(0, 65 * 365))
            email_user = f"{first}.{last}".lower().replace(" ", "")
            while True:
                seat = f"{rng.randint(1, 40)}{rng.choice('ABCDEF')}"
                if seat not in taken:
                    taken.add(seat)
                    break
            rows.append((
                f"P{pid:06d}",
                "".join(rng.choice(_REF_CHARS) for _ in range(6)),
                first,
                last,
                dob,
                rng.choice(NATIONALITIES),
                f"ZX{rng.randint(0, 9_999_999):07d}",
                f"{email_user}{rng.randint(1, 99)}@{rng.choice(EMAIL_DOMAINS)}",
                f"+1-555-01{rng.randint(0, 99):02d}",
                f"FF{rng.randint(0, 999_999_999):09d}",
                seat,
                _cabin(rng),
                flight_date, airline, flight_number, origin, dest,
                "SYNTHETIC",
            ))
    return rows


def build_manifest(backend, flight_date: str = "2026-09-15", n_flights: int = 60, seed: int = 7) -> int:
    flights = backend.query(SELECT_FLIGHTS_SQL.format(date=flight_date, limit=int(n_flights)))
    rows = generate_manifest(flights, seed=seed)
    backend.write_rows("passenger_manifest", MANIFEST_COLUMNS, rows)
    return len(rows)


def create_analyst_view(backend, hash_salt: str, sql_dir: str = SQL_DIR) -> None:
    if not re.match(r"^[A-Za-z0-9_\-]{8,}$", hash_salt):
        raise ValueError("hash salt must be 8+ characters: letters, digits, '-' or '_'")
    run_script(backend, read_sql("manifest_analyst_view.sql", {"hash_salt": hash_salt}, sql_dir))


# ---------------------------------------------------------------- checks

def load_classification(path: str) -> Dict[str, dict]:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)["tables"]


def classify_columns(columns: Sequence[str], table_cfg: dict) -> Dict[str, dict]:
    """Classification of each column (None when not classified)."""
    listed = {k.lower(): v for k, v in (table_cfg.get("columns") or {}).items()}
    default = table_cfg.get("default")
    return {c: listed.get(c.lower(), default) for c in columns}


def raw_pii_columns(table_cfg: dict) -> List[str]:
    return [c for c, m in (table_cfg.get("columns") or {}).items() if m.get("raw_pii")]


def column_findings(backend, table: str, classification: Dict[str, dict]) -> List[str]:
    """Problems with an analyst facing table: not classified, or raw PII present."""
    cfg = classification.get(table)
    if cfg is None:
        return [f"{table}: table is not in the classification file"]
    problems = []
    all_raw_pii = {c.lower() for t in classification.values() for c in raw_pii_columns(t)}
    for col, meta in classify_columns([c for c, _ in backend.columns(table)], cfg).items():
        if meta is None:
            problems.append(f"{table}.{col}: column is not classified")
        elif meta.get("raw_pii") or col.lower() in all_raw_pii:
            problems.append(f"{table}.{col}: raw PII column in an analyst facing table")
    return problems


def value_leaks(backend, raw_table: str, pii_cols: Sequence[str], analyst_table: str) -> List[Tuple[str, int]]:
    """(analyst column, matches) for analyst columns that contain a raw PII value."""
    analyst_cols = [c for c, _ in backend.columns(analyst_table)]
    pii_values = " UNION ALL ".join(
        f"SELECT CAST({c} AS STRING) AS v FROM {raw_table}" for c in pii_cols)
    analyst_values = " UNION ALL ".join(
        f"SELECT '{c}' AS column_name, CAST({c} AS STRING) AS v FROM {analyst_table}"
        for c in analyst_cols)
    sql = (
        f"WITH p AS (SELECT DISTINCT v FROM ({pii_values}) x WHERE v IS NOT NULL), "
        f"a AS ({analyst_values}) "
        "SELECT a.column_name, COUNT(*) FROM a JOIN p ON a.v = p.v "
        "GROUP BY a.column_name ORDER BY a.column_name"
    )
    return [(r[0], int(r[1])) for r in backend.query(sql)]


def run_pii_checks(backend, classification: Dict[str, dict],
                   analyst_tables: Sequence[str] = ("manifest_analyst_v", "flights_clean", "rda_otp_daily"),
                   raw_table: str = "passenger_manifest",
                   masked_view: str = "manifest_analyst_v") -> List[Tuple[str, bool, str]]:
    """Return (check name, passed, detail) for each check."""
    results = []
    for table in analyst_tables:
        problems = column_findings(backend, table, classification)
        results.append((f"{table}: all columns classified, no raw PII columns",
                        not problems, "; ".join(problems) or "ok"))
    leaks = value_leaks(backend, raw_table, raw_pii_columns(classification[raw_table]), masked_view)
    results.append((f"{masked_view}: no raw PII values from {raw_table}",
                    not leaks,
                    "; ".join(f"{c}: {n} matching values" for c, n in leaks) or "ok"))
    return results
