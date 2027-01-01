# Predifix AI — AI-Powered Predictive Maintenance System

An industrial predictive maintenance platform built for smart manufacturing (**Navonmesh'26 Hackathon · TCS Track**). It analyses machine sensor readings and maintenance records, predicts 48–72 hour failure risk using Random Forest, explains contributing risk factors, schedules preventive tasks, processes Excel/CSV/PDF uploads, models configurable cost & downtime estimates, and exports PDF and Excel reports.

## Features
- **Main Dashboard (`/`)**: KPI overview (total, healthy, medium-risk, high-risk, predicted failures, upcoming tasks), Chart.js fleet sensor trend & risk distribution charts, early-warning alerts, quick assistant, and simulated telemetry reload.
- **Machine Monitoring (`/monitoring`, `/machine/<id>`)**: Fleet telemetry table and 7-day sample sensor trend charts (temperature, vibration, pressure, operating hours, last service).
- **AI Prediction & Explainability (`/predictions`, `POST /api/predict`)**: Live sensor failure-risk simulator with < 10s response time, factor-level explanations, recommended preventive actions, and transparent evaluated test-set metrics.
- **Smart Maintenance Scheduling (`/schedule`)**: Risk-prioritised task queue, monthly calendar view, technician assignment, and inline status updates (`Pending` / `In Progress` / `Completed`).
- **AI Maintenance Assistant (`/assistant`, `POST /api/chat`)**: Answers questions about machine health, logs, schedules, uploaded documents, and cost estimates; supports optional `OPENAI_API_KEY` or `GEMINI_API_KEY` with a deterministic local evidence-based fallback.
- **Maintenance Logs (`/logs`)**: Record events, corrective actions, downtime hours, and maintenance expenditure.
- **Reports, File Upload & Cost Analytics (`/reports`, `/upload`, `/api/export/pdf`, `/api/export/excel`)**: Upload `.xlsx`, `.xls`, `.csv`, and `.pdf` maintenance files with validation, configure downtime/cost assumptions, and export PDF & Excel reports.

## Technology Stack
- **Frontend**: HTML, CSS, JavaScript, Chart.js
- **Backend**: Python, Flask
- **Machine Learning**: Scikit-learn (Random Forest), Pandas, NumPy, Joblib
- **Files & Reporting**: OpenPyXL, xlrd, pypdf, ReportLab
- **Database Schema**: MySQL (`database/schema.sql`)

## Project Structure
```text
predifix-ai/
├── app.py
├── chatbot.py
├── train_model.py
├── requirements.txt
├── README.md
├── data/
│   ├── machines.csv
│   ├── maintenance_logs.csv
│   ├── maintenance_tasks.csv
│   ├── sensor_history.csv
│   ├── training_data.csv
│   ├── cost_config.json
│   └── uploaded_docs.json
├── database/
│   └── schema.sql
├── models/
│   └── .gitkeep
├── uploads/
│   └── .gitkeep
├── static/
│   ├── css/style.css
│   └── js/main.js
└── templates/
    ├── base.html
    ├── index.html
    ├── monitoring.html
    ├── machine.html
    ├── predictions.html
    ├── schedule.html
    ├── assistant.html
    ├── logs.html
    └── reports.html
```

## Run Locally
1. Install Python 3.10 or newer.
2. Open a terminal in the project folder:
   ```bash
   py -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Train and evaluate the demonstration Random Forest model:
   ```bash
   python train_model.py
   ```
4. (Optional) Enable LLM synthesis for the AI Assistant:
   - Set `OPENAI_API_KEY` or `GEMINI_API_KEY` in your environment. Without a key, the assistant uses the built-in local evidence engine.
5. Start the application:
   ```bash
   python app.py
   ```
6. Open `http://127.0.0.1:5000`.

## API Example
```bash
curl -X POST http://127.0.0.1:5000/api/predict \
  -H "Content-Type: application/json" \
  -d '{"temperature": 94.0, "vibration": 8.4, "pressure": 4.8, "runtime_hours": 3850}'
```

## Dataset, Model & Financial Disclaimers
- The included CSV files are synthetic sample datasets for software demonstration and do not represent live factory telemetry.
- Evaluated model metrics displayed in the UI reflect actual performance on the holdout split of `data/training_data.csv` (a 95% accuracy goal requires validated industrial telemetry).
- Cost and savings figures are derived from user-configurable assumptions in `data/cost_config.json` and should not be treated as audited financial savings.

## Upload to GitHub
```bash
git init
git add .
git commit -m "Build complete Predifix AI predictive maintenance platform"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/predifix-ai.git
git push -u origin main
```
