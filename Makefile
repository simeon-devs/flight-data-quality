PY        := .venv/bin/python
FLIGHTS   := data/raw/bts/On_Time_Reporting_Carrier_On_Time_Performance_(1987_present)_2026_9.csv
AIRPORTS  := data/raw/openflights/airports.dat
BTS_URL   := https://transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2026_9.zip
OF_URL    := https://raw.githubusercontent.com/jpatokal/openflights/master/data/airports.dat
DB        := data/out/flight_dq.duckdb

.PHONY: setup data run first-run faults pii uat monitor dashboard test all

setup:
	python3 -m venv .venv
	$(PY) -m pip install -r requirements.txt

data:
	mkdir -p data/raw/bts data/raw/openflights
	curl -L -o data/raw/bts/bts_2026_09.zip "$(BTS_URL)"
	unzip -o data/raw/bts/bts_2026_09.zip -d data/raw/bts
	curl -L -o $(AIRPORTS) "$(OF_URL)"

run:
	$(PY) -I src/run_pipeline.py --flights "$(FLIGHTS)" --airports $(AIRPORTS)

faults:
	$(PY) -I src/inject_faults.py --flights "$(FLIGHTS)" --airports $(AIRPORTS)

pii:
	$(PY) -I src/run_pii.py --db $(DB)

uat:
	$(PY) -I src/run_uat.py --db $(DB) --spec config/uat/rda_otp_daily.yaml --out reports/uat_rda_otp_daily.txt
	$(PY) -I src/run_uat.py --db $(DB) --spec config/uat/flights_clean.yaml --out reports/uat_flights_clean.txt

monitor:
	$(PY) -I src/simulate_bi.py --db $(DB)
	-$(PY) -I src/run_monitor.py --db $(DB) --out reports/report_health.md

dashboard:
	$(PY) -I src/build_dashboard.py

test:
	$(PY) -m pytest

all: run pii uat faults monitor dashboard test

# First run with the OpenFlights reference only (shows the airport code finding)
first-run:
	$(PY) -I src/run_pipeline.py --flights "$(FLIGHTS)" --airports $(AIRPORTS) --no-overrides \
		--db data/out/first_run.duckdb --export-dir "" --no-chart \
		--report reports/dq_report_without_overrides.md \
		--title "First run, OpenFlights reference only (no airport overrides)"
