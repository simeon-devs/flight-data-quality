# Databricks notebook source
# MAGIC %md
# MAGIC # 02 Data quality checks (silver and gold)
# MAGIC
# MAGIC Runs the same rule engine as the local DuckDB version (`src/dq/engine.py`) with the same
# MAGIC rule file (`config/rules.yaml`) and SQL (`sql/`). Creates:
# MAGIC
# MAGIC | Table | Content |
# MAGIC |---|---|
# MAGIC | `flights_staged` | typed copy of `flights_raw` |
# MAGIC | `flights_clean` | rows with no critical failure, plus `dq_warnings` |
# MAGIC | `flights_quarantine` | rows with a critical failure, with the failed rule ids |
# MAGIC | `dq_scorecard` | rows checked, failed, pass rate and status per rule |
# MAGIC | `dq_dimension_scores` | score per dimension and the Overall score |
# MAGIC | `dq_daily_trend` | flights, quarantined and warned rows per day |
# MAGIC | `dq_run_summary` | one row with the headline numbers |
# MAGIC | `rda_otp_daily` | curated reporting table: on-time performance per day and airline |

# COMMAND ----------

# MAGIC %pip install -q pyyaml

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "flight_dq")
dbutils.widgets.text("period", "2026-09")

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

spark.sql(f"USE CATALOG {dbutils.widgets.get('catalog')}")
spark.sql(f"USE SCHEMA {dbutils.widgets.get('schema')}")

# COMMAND ----------

from dq import engine
from dq.backends import SparkBackend
from dq.cli_common import period_params
from dq.rules import load_rules

rules, params = load_rules(os.path.join(REPO_ROOT, "config", "rules.yaml"),
                           period_params(dbutils.widgets.get("period")))
backend = SparkBackend(spark)
summary = engine.run_pipeline(backend, rules, params)
summary

# COMMAND ----------

display(spark.table("dq_dimension_scores"))

# COMMAND ----------

display(spark.sql("""
  SELECT rule_id, dimension, severity, rows_checked, rows_failed,
         ROUND(pass_rate * 100, 3) AS pass_rate_pct, status, description
  FROM dq_scorecard
  ORDER BY rows_failed DESC, rule_id
"""))

# COMMAND ----------

display(spark.table("dq_daily_trend").orderBy("flight_date"))

# COMMAND ----------

# MAGIC %md
# MAGIC Rows kept with warnings, grouped by rule (the clean table keeps them, the ids are in `dq_warnings`).

# COMMAND ----------

display(spark.sql("""
  SELECT dq_warnings, COUNT(*) AS rows
  FROM flights_clean
  WHERE dq_warnings IS NOT NULL
  GROUP BY dq_warnings
  ORDER BY rows DESC
"""))

# COMMAND ----------

display(spark.sql("SELECT failed_rules, COUNT(*) AS rows FROM flights_quarantine GROUP BY failed_rules ORDER BY rows DESC"))
