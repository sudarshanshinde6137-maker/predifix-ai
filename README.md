# Predifix AI — AI-Powered Predictive Maintenance System

An industrial predictive maintenance platform built for smart manufacturing (**Navonmesh'26 Hackathon · TCS Track**). It analyses machine sensor readings and maintenance records, predicts 48–72 hour failure risk using Random Forest, explains contributing risk factors, schedules preventive tasks, processes Excel/CSV/PDF uploads, models configurable cost & downtime estimates, and exports PDF and Excel reports.

## Screenshots
| Main Dashboard | AI Prediction | Machine Monitoring |
| --- | --- | --- |
| ![Predifix AI main dashboard](docs/screenshots/dashboard.png) | ![Predifix AI prediction and explainability page](docs/screenshots/predictions.png) | ![Predifix AI machine monitoring page](docs/screenshots/monitoring.png) |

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

## How It Works
1. **Training**: `train_model.py` reads `data/training_data.csv`, trains a Random Forest classifier, evaluates it on a stratified 25% holdout set, and saves the model bundle to `models/maintenance_model.joblib`.
2. **Prediction**: The model uses temperature (°C), vibration (mm/s), pressure (bar), and runtime hours to estimate the chance of failure within 72 hours. Risk is classified as High at 60% or above, Medium at 35–59.9%, and Low below 35%.
3. **Explainability**: Predictions include feature-level risk drivers, using the trained model's feature importance and healthy sensor baselines when a model bundle is available.
4. **Maintenance workflow**: Risk levels inform recommended inspection windows and actions. Users can record maintenance events, assign tasks, and review cost and downtime estimates.
5. **Assistant**: The assistant answers using current app data. It can optionally use OpenAI or Gemini for response synthesis; without a key, it uses a local evidence-based response engine.

If the model bundle is not present, the app uses a simple sensor-threshold heuristic until `python train_model.py` is run. The generated model file is intentionally excluded from Git; retrain it locally or in your deployment environment.

## Pages and API
| Path | Method | Purpose |
| --- | --- | --- |
| `/` | GET | Fleet dashboard and alerts |
| `/monitoring` | GET | Fleet sensor readings |
| `/machine/<machine_id>` | GET | Machine details and history |
| `/predictions` | GET | Prediction simulator and model metrics |
| `/api/predict` | POST | Predict failure risk from sensor values |
| `/schedule` | GET | Maintenance task queue and calendar |
| `/api/chat` | POST | Ask the maintenance assistant |
| `/logs` | GET, POST | View and record maintenance logs |
| `/reports` | GET | Cost, downtime, and report dashboard |
| `/upload` | POST | Upload CSV, Excel, or PDF maintenance documents |
| `/api/export/pdf` | GET | Download a PDF fleet report |
| `/api/export/excel` | GET | Download an Excel fleet report |

### Prediction API
Send JSON with numeric values for all four sensor fields:
```json
{
  "temperature": 94.0,
  "vibration": 8.4,
  "pressure": 4.8,
  "runtime_hours": 3850
}
```

`POST /api/predict` returns `risk_probability` (percentage), `risk`, `prediction_window`, `factors`, `recommended_action`, and `response_time_ms`. Missing or non-numeric sensor values return HTTP 400.

### Assistant API
Send `POST /api/chat` with `{"message": "Which machines are at high risk?"}`. The response includes `answer`, the selected `engine`, and `response_time_ms`. Empty messages return HTTP 400.

## Sample Data and Persistence
- `data/machines.csv`: machine IDs, departments, latest sample sensor readings, and service dates.
- `data/training_data.csv`: synthetic training examples and the `failure_within_72h` target label.
- `data/maintenance_logs.csv` and `data/maintenance_tasks.csv`: example maintenance history and scheduled work.
- `data/sensor_history.csv`: sample telemetry history used by machine detail views.
- `data/cost_config.json`: editable planning assumptions for downtime and maintenance costs.
- `data/uploaded_docs.json` and `uploads/`: uploaded document summaries and files.

The demo app reads and writes its working data as local CSV and JSON files. `database/schema.sql` is a reference schema; a MySQL connection is not configured in the Flask app. On hosting platforms with temporary filesystems, user changes and uploaded files may be lost on restart unless persistent storage is configured.

## Configuration and Deployment
Optional environment variables:
| Variable | Purpose |
| --- | --- |
| `FLASK_SECRET_KEY` | Flask session signing key; set a strong unique value when deploying |
| `OPENAI_API_KEY` | Enables optional OpenAI assistant responses |
| `OPENAI_MODEL` | Overrides the OpenAI model (default: `gpt-4o-mini`) |
| `GEMINI_API_KEY` | Enables optional Gemini assistant responses |
| `GEMINI_MODEL` | Overrides the Gemini model (default: `gemini-2.0-flash`) |

Uploads are limited to 10 MB. The built-in Flask server is intended for local development and demos; use a production WSGI server and configure persistent storage before hosting this app for ongoing use. Never commit API keys or other secrets.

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
├── docs/
│   └── screenshots/
│       ├── dashboard.png
│       ├── predictions.png
│       └── monitoring.png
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

## Clone the Repository
```bash
git clone https://github.com/sudarshanshinde6137-maker/predifix-ai.git
cd predifix-ai
```
