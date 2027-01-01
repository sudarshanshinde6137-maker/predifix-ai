# Predifix AI

Predifix AI is a predictive-maintenance dashboard for monitoring machine telemetry, prioritizing inspections, and estimating the value of avoided downtime.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>. The demo starts with sample machine telemetry and keeps imported changes in memory for the current server process.

## Features

- A scikit-learn Random Forest estimates machine failure risk over 48 and 72 hours and reports elevated telemetry factors.
- The dashboard visualizes fleet health, lets operators update telemetry, and creates a risk-prioritized technician schedule.
- Import CSV, Excel (`.xlsx`/`.xls`), and structured PDF logs. Tabular files require `machine_id`, `temperature`, `vibration`, `pressure`, and `runtime_hours`; `name` and `location` are optional. PDF records use labeled lines such as `Machine ID: CNC-01` and `Temperature: 72`.
- Configure the hourly downtime cost and view estimated avoided downtime value.
- Use the maintenance copilot for fleet and asset-level recommendations; export PDF and Excel fleet reports.

The included sample data and model are intended as a hackathon/demo baseline, not as a substitute for validating predictions against a plant's maintenance history or safety procedures.
