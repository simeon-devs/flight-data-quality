"""Load raw files into the bronze tables. This is the only engine specific step.

Tables created:
  flights_raw               every CSV column as text, plus row_id (bronze, as received)
  ref_openflights_airports  OpenFlights airports.dat with a header applied
  ref_airport_overrides     reviewed codes missing from OpenFlights (config/airport_overrides.csv)
"""

from __future__ import annotations

import csv
from typing import List

OPENFLIGHTS_COLUMNS = [
    "airport_id", "name", "city", "country", "iata", "icao", "latitude", "longitude",
    "altitude", "utc_offset", "dst", "tz_name", "type", "source",
]

OVERRIDE_COLUMNS = [
    ("iata", "STRING"), ("name", "STRING"), ("city", "STRING"), ("country", "STRING"),
    ("dot_airport_id", "STRING"), ("reason", "STRING"),
]


def read_overrides(path: str) -> List[tuple]:
    if not path:
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return [tuple(r[c] for c, _ in OVERRIDE_COLUMNS) for r in csv.DictReader(fh)]


def _sql_str(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def load_duckdb(backend, flights_csv: str, airports_dat: str, overrides_csv: str = "") -> None:
    con = backend.con
    # all_varchar keeps the file exactly as received; typing happens in sql/staging.sql.
    # DuckDB keeps file order, so row_id is the data row number in the file.
    con.execute(
        "CREATE OR REPLACE TABLE flights_raw AS "
        "SELECT CAST(row_number() OVER () AS BIGINT) AS row_id, * "
        f"FROM read_csv({_sql_str(flights_csv)}, header = true, all_varchar = true)"
    )
    cols = ", ".join(f"'{c}': 'VARCHAR'" for c in OPENFLIGHTS_COLUMNS)
    con.execute(
        "CREATE OR REPLACE TABLE ref_openflights_airports AS "
        f"SELECT * FROM read_csv({_sql_str(airports_dat)}, header = false, "
        f"nullstr = '\\N', columns = {{{cols}}})"
    )
    backend.write_rows("ref_airport_overrides", OVERRIDE_COLUMNS, read_overrides(overrides_csv))


def load_spark(backend, flights_csv: str, airports_dat: str, overrides_csv: str = "") -> None:
    """Databricks version. Paths are Unity Catalog Volume paths (/Volumes/...)."""
    from pyspark.sql import functions as F
    from pyspark.sql.types import StringType, StructField, StructType

    spark = backend.spark
    df = spark.read.option("header", True).csv(flights_csv)  # every column is a string
    # The BTS header ends with a comma, which creates an empty trailing column (_c109).
    df = df.select([c for c in df.columns if not c.startswith("_c")])
    df = df.withColumn("row_id", F.monotonically_increasing_id())
    df = df.select(["row_id"] + [c for c in df.columns if c != "row_id"])
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("flights_raw")

    schema = StructType([StructField(c, StringType(), True) for c in OPENFLIGHTS_COLUMNS])
    ap = spark.read.csv(airports_dat, schema=schema, header=False, nullValue="\\N")
    ap.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("ref_openflights_airports")

    backend.write_rows("ref_airport_overrides", OVERRIDE_COLUMNS, read_overrides(overrides_csv))
