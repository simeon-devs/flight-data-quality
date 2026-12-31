"""Thin wrappers so the same pipeline code runs on DuckDB (local) and Spark (Databricks).

Each backend offers four things:
  execute(sql)          run a statement
  query(sql)            run a query and return a list of tuples
  columns(table)        list of (column_name, type) pairs
  write_rows(...)       create or replace a small table from Python rows

All pipeline SQL is written in the subset both engines accept. The only
DuckDB gaps (regexp_like, sha2) are filled with macros below.
"""

from __future__ import annotations

from typing import Iterable, List, Sequence, Tuple

Column = Tuple[str, str]  # (name, portable type such as STRING, BIGINT, DOUBLE, DATE)


def split_statements(sql: str) -> List[str]:
    """Split a SQL script on semicolons. Our SQL files never put ';' inside strings."""
    lines = [ln for ln in sql.splitlines() if not ln.strip().startswith("--")]
    parts = "\n".join(lines).split(";")
    return [p.strip() for p in parts if p.strip()]


class DuckDBBackend:
    name = "duckdb"

    # Databricks SQL functions that DuckDB lacks, defined with the same signature.
    MACROS = [
        "CREATE OR REPLACE MACRO regexp_like(s, p) AS regexp_matches(s, p)",
        # Only SHA-256 is needed; the bit length argument is accepted for compatibility.
        "CREATE OR REPLACE MACRO sha2(s, bits) AS sha256(s)",
    ]

    def __init__(self, con, create_macros: bool = True):
        # A read-only connection cannot create macros. It still works on a database
        # file the pipeline built, because the macros are saved in the file.
        self.con = con
        if create_macros:
            for m in self.MACROS:
                self.con.execute(m)

    def execute(self, sql: str) -> None:
        self.con.execute(sql)

    def query(self, sql: str) -> List[tuple]:
        return self.con.execute(sql).fetchall()

    def columns(self, table: str) -> List[Column]:
        return [(r[0], r[1]) for r in self.con.execute(f"DESCRIBE {table}").fetchall()]

    def write_rows(self, table: str, columns: Sequence[Column], rows: Iterable[Sequence]) -> None:
        cols_ddl = ", ".join(f"{n} {t}" for n, t in columns)
        self.con.execute(f"CREATE OR REPLACE TABLE {table} ({cols_ddl})")
        rows = [tuple(r) for r in rows]
        if rows:
            marks = ", ".join("?" for _ in columns)
            self.con.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)


class SparkBackend:
    """Used from the Databricks notebooks. Tables are Delta tables in the current schema."""

    name = "spark"

    def __init__(self, spark):
        self.spark = spark

    def execute(self, sql: str) -> None:
        self.spark.sql(sql)

    def query(self, sql: str) -> List[tuple]:
        return [tuple(r) for r in self.spark.sql(sql).collect()]

    def columns(self, table: str) -> List[Column]:
        return [(f.name, f.dataType.simpleString()) for f in self.spark.table(table).schema.fields]

    def write_rows(self, table: str, columns: Sequence[Column], rows: Iterable[Sequence]) -> None:
        schema = ", ".join(f"{n} {t}" for n, t in columns)
        df = self.spark.createDataFrame([tuple(r) for r in rows], schema=schema)
        (df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(table))


def run_script(backend, sql: str) -> None:
    for stmt in split_statements(sql):
        backend.execute(stmt)
