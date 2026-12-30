# Databricks notebook source
# MAGIC %md
# MAGIC # 03 PII governance (SYNTHETIC passenger data)
# MAGIC
# MAGIC BTS data has no personal data, so this notebook generates a small **synthetic** passenger
# MAGIC manifest linked to real flights from `flights_clean` (fake names, example.com emails,
# MAGIC +1-555-01xx phones, ZX passport numbers), then:
# MAGIC
# MAGIC 1. writes the restricted table `passenger_manifest`
# MAGIC 2. creates the masked view `manifest_analyst_v` (salted `sha2()` key, masked email, age band)
# MAGIC 3. checks that analyst facing tables have every column classified and no raw PII
# MAGIC    (`config/data_classification.yaml`), and that no raw PII value appears in the view
# MAGIC
# MAGIC In a real workspace analysts get `SELECT` on the view only, never on the table.

# COMMAND ----------

# MAGIC %pip install -q pyyaml

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "flight_dq")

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

from dq import pii
from dq.backends import SparkBackend

backend = SparkBackend(spark)

# Salt from a secret scope if one exists, otherwise a demo value.
try:
    salt = dbutils.secrets.get("flight_dq", "hash_salt")
except Exception:
    salt = "demo-salt-change-me"

n = pii.build_manifest(backend, flight_date="2026-09-15", n_flights=60, seed=7)
pii.create_analyst_view(backend, salt)
print(f"{n} synthetic passengers written to passenger_manifest")

# COMMAND ----------

display(spark.table("manifest_analyst_v").limit(10))

# COMMAND ----------

classification = pii.load_classification(os.path.join(REPO_ROOT, "config", "data_classification.yaml"))
results = pii.run_pii_checks(backend, classification)
display(spark.createDataFrame(
    [(name, "PASS" if ok else "FAIL", detail) for name, ok, detail in results],
    "check_name STRING, result STRING, detail STRING"))
assert all(ok for _, ok, _ in results), "PII check failed"

# COMMAND ----------

# MAGIC %md
# MAGIC Access control example (needs a group called `analysts`; Free Edition may not have groups):
# MAGIC
# MAGIC ```sql
# MAGIC GRANT SELECT ON VIEW manifest_analyst_v TO `analysts`;
# MAGIC -- no grant on passenger_manifest
# MAGIC ```
