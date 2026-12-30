# Databricks notebook source
# MAGIC %md
# MAGIC # 01 Setup and ingest (bronze)
# MAGIC
# MAGIC Creates a schema and a Unity Catalog volume, then loads the raw files into Delta tables:
# MAGIC
# MAGIC | Table | Content |
# MAGIC |---|---|
# MAGIC | `flights_raw` | BTS on-time CSV, every column as text, plus `row_id` |
# MAGIC | `ref_openflights_airports` | OpenFlights `airports.dat` |
# MAGIC | `ref_airport_overrides` | reviewed airport codes from `config/airport_overrides.csv` |
# MAGIC
# MAGIC Run it from the repo's Git folder so that `src/` and `config/` are available.
# MAGIC
# MAGIC **First run:** run cells 1 to 3, upload the two files to the volume path that cell 3 prints, then run the rest.

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "flight_dq")
dbutils.widgets.text("volume", "raw")
dbutils.widgets.text("bts_file", "On_Time_Reporting_Carrier_On_Time_Performance_(1987_present)_2026_9.csv")
dbutils.widgets.text("airports_file", "airports.dat")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
volume = dbutils.widgets.get("volume")

# COMMAND ----------

import os
import sys


def find_repo_root():
    """The repo root holds src/dq. Notebooks run with the notebook folder as working directory."""
    cwd = os.getcwd()
    for cand in (os.path.dirname(cwd), cwd):
        if os.path.isdir(os.path.join(cand, "src", "dq")):
            return cand
    nb = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
    cand = "/Workspace" + os.path.dirname(os.path.dirname(nb))
    if os.path.isdir(os.path.join(cand, "src", "dq")):
        return cand
    raise RuntimeError("src/dq not found. Open this notebook from the repo Git folder.")


REPO_ROOT = find_repo_root()
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

# COMMAND ----------

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalog}.{schema}.{volume}")
spark.sql(f"USE CATALOG {catalog}")
spark.sql(f"USE SCHEMA {schema}")

volume_path = f"/Volumes/{catalog}/{schema}/{volume}"
print("Upload the BTS CSV (or its .zip) and airports.dat to:", volume_path)
print("Files there now:", [f.name for f in dbutils.fs.ls(volume_path)])

# COMMAND ----------

# MAGIC %md
# MAGIC Optional: if you uploaded the 28 MB BTS `.zip` instead of the 246 MB CSV, set the `bts_file`
# MAGIC widget to the zip name. This cell extracts the CSV next to it.

# COMMAND ----------

import zipfile

bts_file = dbutils.widgets.get("bts_file")
if bts_file.lower().endswith(".zip"):
    with zipfile.ZipFile(f"{volume_path}/{bts_file}") as zf:
        csv_name = [n for n in zf.namelist() if n.lower().endswith(".csv")][0]
        zf.extract(csv_name, volume_path)
    bts_file = csv_name
    print("Extracted", bts_file)

# COMMAND ----------

from dq import load
from dq.backends import SparkBackend

backend = SparkBackend(spark)
load.load_spark(
    backend,
    flights_csv=f"{volume_path}/{bts_file}",
    airports_dat=f"{volume_path}/{dbutils.widgets.get('airports_file')}",
    overrides_csv=os.path.join(REPO_ROOT, "config", "airport_overrides.csv"),
)

# COMMAND ----------

display(spark.sql("""
  SELECT 'flights_raw' AS table_name, COUNT(*) AS row_count FROM flights_raw
  UNION ALL SELECT 'ref_openflights_airports', COUNT(*) FROM ref_openflights_airports
  UNION ALL SELECT 'ref_airport_overrides', COUNT(*) FROM ref_airport_overrides
"""))
# Expected for September 2026: 570,266 flights, 7,698 airports, 4 overrides.
