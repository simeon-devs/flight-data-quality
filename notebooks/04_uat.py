# Databricks notebook source
# MAGIC %md
# MAGIC # 04 UAT for new tables
# MAGIC
# MAGIC Runs the automatable items of `docs/UAT_CHECKLIST.md` (schema, row count reconciliation,
# MAGIC key uniqueness, null thresholds, business rules, PII classification) against a table,
# MAGIC using a spec from `config/uat/`. Manual items (sign-off) are listed as MANUAL.

# COMMAND ----------

# MAGIC %pip install -q pyyaml

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "flight_dq")
dbutils.widgets.text("spec", "rda_otp_daily.yaml")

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

from dq import pii, uat
from dq.backends import SparkBackend

backend = SparkBackend(spark)
spec = uat.load_spec(os.path.join(REPO_ROOT, "config", "uat", dbutils.widgets.get("spec")))
classification = pii.load_classification(os.path.join(REPO_ROOT, "config", "data_classification.yaml"))
results = uat.run_uat(backend, spec, classification)
print(uat.format_results(spec["table"], results))

# COMMAND ----------

display(spark.createDataFrame([(r.item, r.check, r.status, r.detail) for r in results],
                              "item STRING, check_name STRING, status STRING, detail STRING"))
