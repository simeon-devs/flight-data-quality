"""Small helpers shared by the command line scripts."""

from __future__ import annotations

import calendar
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def period_params(period: str) -> dict:
    """'2026-09' -> {'period_start': '2026-09-01', 'period_end': '2026-09-30'}"""
    year, month = (int(x) for x in period.split("-"))
    last = calendar.monthrange(year, month)[1]
    return {"period_start": f"{year:04d}-{month:02d}-01", "period_end": f"{year:04d}-{month:02d}-{last:02d}"}


def path_in_root(*parts: str) -> str:
    return os.path.join(ROOT, *parts)


def export_parquet(backend, tables, out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    for t in tables:
        target = os.path.join(out_dir, f"{t}.parquet").replace("'", "''")
        backend.execute(f"COPY (SELECT * FROM {t}) TO '{target}' (FORMAT parquet)")
