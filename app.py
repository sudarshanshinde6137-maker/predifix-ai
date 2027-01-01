"""Predifix AI — AI-Powered Predictive Maintenance System (Flask Backend)."""
from calendar import monthrange
from datetime import datetime, timedelta
from io import BytesIO
import json
import os
from pathlib import Path
import time
import uuid

from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
import joblib
import numpy as np
import openpyxl
from openpyxl.styles import Font, PatternFill
import pandas as pd
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from chatbot import answer_question

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
UPLOAD_DIR = ROOT / "uploads"
MODEL_PATH = ROOT / "models" / "maintenance_model.joblib"
MACHINE_PATH = DATA_DIR / "machines.csv"
LOG_PATH = DATA_DIR / "maintenance_logs.csv"
TASK_PATH = DATA_DIR / "maintenance_tasks.csv"
HISTORY_PATH = DATA_DIR / "sensor_history.csv"
COST_CONFIG_PATH = DATA_DIR / "cost_config.json"
DOCS_PATH = DATA_DIR / "uploaded_docs.json"

UPLOAD_DIR.mkdir(exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "predifix-ai-demo-secret-key")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB max upload

FEATURES = ["temperature", "vibration", "pressure", "runtime_hours"]
ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".pdf"}

BASELINE_MACHINES = [
    {"machine_id": "CNC001", "machine_name": "CNC Milling Machine 01", "department": "Precision Machining", "temperature": 94.0, "vibration": 8.4, "pressure": 4.8, "runtime_hours": 3850, "last_service": "2026-11-15"},
    {"machine_id": "PMP002", "machine_name": "Hydraulic Pump 02", "department": "Fluid Systems", "temperature": 74.5, "vibration": 5.2, "pressure": 6.3, "runtime_hours": 2180, "last_service": "2026-12-01"},
    {"machine_id": "MTR003", "machine_name": "Industrial Motor 03", "department": "Drive Assembly", "temperature": 58.2, "vibration": 2.7, "pressure": 8.2, "runtime_hours": 920, "last_service": "2026-12-18"},
    {"machine_id": "CMP004", "machine_name": "Air Compressor 04", "department": "Pneumatics", "temperature": 83.0, "vibration": 6.8, "pressure": 5.5, "runtime_hours": 2940, "last_service": "2026-11-28"},
    {"machine_id": "CNV005", "machine_name": "Conveyor Belt 05", "department": "Material Handling", "temperature": 63.4, "vibration": 3.1, "pressure": 7.9, "runtime_hours": 1340, "last_service": "2026-12-10"},
    {"machine_id": "LAT006", "machine_name": "CNC Turning Lathe 06", "department": "Precision Machining", "temperature": 71.0, "vibration": 4.6, "pressure": 6.8, "runtime_hours": 2050, "last_service": "2026-12-05"},
    {"machine_id": "WLD007", "machine_name": "Robotic Welder 07", "department": "Fabrication", "temperature": 61.5, "vibration": 2.4, "pressure": 8.4, "runtime_hours": 1120, "last_service": "2026-12-20"},
    {"machine_id": "PRS008", "machine_name": "Stamping Press 08", "department": "Forming Line", "temperature": 86.5, "vibration": 7.4, "pressure": 5.2, "runtime_hours": 3410, "last_service": "2026-11-22"},
]


def load_model_bundle():
    if MODEL_PATH.exists():
        return joblib.load(MODEL_PATH)
    return None


model_bundle = load_model_bundle()


def load_machines():
    df = pd.read_csv(MACHINE_PATH)
    if "last_service" not in df:
        df["last_service"] = "Not recorded"
    if "department" not in df:
        df["department"] = "Manufacturing"
    return df


def load_logs():
    df = pd.read_csv(LOG_PATH)
    for col, default in [("downtime_hours", 0.0), ("maintenance_cost_inr", 0.0)]:
        if col not in df:
            df[col] = default
    return df


def load_tasks():
    if TASK_PATH.exists():
        return pd.read_csv(TASK_PATH)
    return pd.DataFrame(
        columns=["task_id", "machine_id", "title", "priority", "due_date", "technician", "status", "notes"]
    )


def load_history():
    if HISTORY_PATH.exists():
        return pd.read_csv(HISTORY_PATH)
    return pd.DataFrame(columns=["machine_id", "timestamp", "temperature", "vibration", "pressure", "runtime_hours"])


def load_cost_config():
    defaults = {
        "currency_symbol": "₹",
        "downtime_cost_per_hour_inr": 45000,
        "avg_unplanned_downtime_hours": 14,
        "preventive_maintenance_cost_inr": 25000,
        "baseline_unplanned_failures_per_year": 12,
        "estimated_avoidable_failure_share_pct": 65,
        "note": "Configurable planning assumptions for academic demonstration; not audited financial outcomes.",
    }
    if COST_CONFIG_PATH.exists():
        try:
            saved = json.loads(COST_CONFIG_PATH.read_text(encoding="utf-8"))
            defaults.update(saved)
        except Exception:
            pass
    return defaults


def load_uploaded_docs():
    if DOCS_PATH.exists():
        try:
            return json.loads(DOCS_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return []


def save_uploaded_docs(docs):
    DOCS_PATH.write_text(json.dumps(docs, indent=2), encoding="utf-8")


def explain_factors(row):
    """Return structured, transparent feature explanations grounded in training stats & RF importances."""
    importances = (
        model_bundle.get("feature_importances", {})
        if model_bundle
        else {"temperature": 25.0, "vibration": 25.0, "pressure": 25.0, "runtime_hours": 25.0}
    )
    stats = model_bundle.get("feature_stats", {}) if model_bundle else {}

    meta = {
        "temperature": {"label": "Temperature", "unit": "°C", "high_is_bad": True},
        "vibration": {"label": "Vibration", "unit": "mm/s", "high_is_bad": True},
        "pressure": {"label": "Pressure", "unit": "bar", "high_is_bad": False},
        "runtime_hours": {"label": "Runtime Hours", "unit": "hrs", "high_is_bad": True},
    }

    factors = []
    for feat in FEATURES:
        val = float(row[feat])
        info = meta[feat]
        fstat = stats.get(feat, {"healthy_mean": val, "failing_mean": val, "overall_std": 1.0})
        healthy_mean = fstat["healthy_mean"]
        std = fstat["overall_std"] or 1.0
        direction = (val - healthy_mean) / std if info["high_is_bad"] else (healthy_mean - val) / std

        if direction >= 0.8:
            impact = "High Risk Driver"
            status = "Elevated risk" if info["high_is_bad"] else "Pressure drop"
        elif direction >= 0.2:
            impact = "Moderate Driver"
            status = "Trending above baseline" if info["high_is_bad"] else "Slightly below baseline"
        else:
            impact = "Normal"
            status = "Within healthy range"

        factors.append({
            "feature": feat,
            "label": info["label"],
            "value": f"{val:.1f} {info['unit']}" if feat != "runtime_hours" else f"{int(round(val))} {info['unit']}",
            "importance": importances.get(feat, 25.0),
            "healthy_mean": healthy_mean,
            "impact": impact,
            "status": status,
            "score": round(float(direction) * importances.get(feat, 25.0), 2),
        })

    factors.sort(key=lambda x: (x["score"], x["importance"]), reverse=True)
    return factors


def recommended_action_for(risk, factors):
    top = factors[0]["label"] if factors else "sensor readings"
    if risk == "High":
        return f"Immediate inspection within 48 hours; prioritise {top.lower()} diagnostics and schedule preventive overhaul."
    if risk == "Medium":
        return f"Schedule preventive inspection within 72 hours; monitor {top.lower()} trends closely."
    return "Continue routine automated monitoring and standard preventive service schedule."


def predict_machine(row):
    values = pd.DataFrame([{feat: float(row[feat]) for feat in FEATURES}], columns=FEATURES)
    if model_bundle:
        probability = float(model_bundle["model"].predict_proba(values)[0][1])
    else:
        score = (
            max(0, values.iloc[0]["temperature"] - 65) / 35
            + max(0, values.iloc[0]["vibration"] - 4) / 8
            + max(0, 7 - values.iloc[0]["pressure"]) / 7
            + max(0, values.iloc[0]["runtime_hours"] - 1500) / 2500
        ) / 4
        probability = float(np.clip(score, 0.02, 0.98))

    risk = "High" if probability >= 0.60 else ("Medium" if probability >= 0.35 else "Low")
    window = "48 hours" if risk == "High" else "72 hours"
    factors = explain_factors(row)
    return probability, risk, window, factors, recommended_action_for(risk, factors)


def dashboard_data():
    machines = load_machines()
    results = []
    for _, row in machines.iterrows():
        probability, risk, window, factors, action = predict_machine(row)
        item = row.to_dict()
        item["risk_probability"] = round(probability * 100, 1)
        item["risk"] = risk
        item["prediction_window"] = window
        item["factors"] = factors
        item["recommended_action"] = action
        results.append(item)
    return results


def compute_cost_summary(machines, logs, cfg):
    currency = cfg.get("currency_symbol", "₹")
    dt_rate = float(cfg.get("downtime_cost_per_hour_inr", 45000))
    avg_dt_hrs = float(cfg.get("avg_unplanned_downtime_hours", 14))
    pm_cost = float(cfg.get("preventive_maintenance_cost_inr", 25000))
    baseline_failures = int(cfg.get("baseline_unplanned_failures_per_year", 12))
    avoidable_pct = float(cfg.get("estimated_avoidable_failure_share_pct", 65))

    logged_downtime = round(float(logs["downtime_hours"].fillna(0).sum()), 1) if not logs.empty else 0.0
    logged_spend = round(float(logs["maintenance_cost_inr"].fillna(0).sum()), 0) if not logs.empty else 0.0
    logged_downtime_cost = round(logged_downtime * dt_rate, 0)

    cost_per_unplanned_failure = dt_rate * avg_dt_hrs
    baseline_annual_cost = round(baseline_failures * cost_per_unplanned_failure, 0)
    avoided_failures = baseline_failures * (avoidable_pct / 100.0)
    preventive_annual_cost = round(avoided_failures * pm_cost, 0)
    remaining_unplanned_cost = round((baseline_failures - avoided_failures) * cost_per_unplanned_failure, 0)
    projected_annual_cost = preventive_annual_cost + remaining_unplanned_cost
    estimated_annual_savings = max(0.0, round(baseline_annual_cost - projected_annual_cost, 0))

    high_risk_count = sum(1 for m in machines if m["risk"] == "High")
    at_risk_exposure = round(high_risk_count * cost_per_unplanned_failure, 0)

    return {
        "currency": currency,
        "downtime_cost_per_hour": dt_rate,
        "avg_unplanned_downtime_hours": avg_dt_hrs,
        "preventive_maintenance_cost": pm_cost,
        "baseline_failures": baseline_failures,
        "avoidable_share_pct": avoidable_pct,
        "logged_downtime_hours": logged_downtime,
        "logged_maintenance_spend": logged_spend,
        "logged_downtime_cost": logged_downtime_cost,
        "baseline_annual_cost": baseline_annual_cost,
        "preventive_annual_cost": preventive_annual_cost,
        "projected_annual_cost": projected_annual_cost,
        "estimated_annual_savings": estimated_annual_savings,
        "at_risk_exposure": at_risk_exposure,
        "note": cfg.get("note", ""),
    }


def get_model_metrics():
    if model_bundle and "metrics" in model_bundle:
        return {
            **model_bundle["metrics"],
            "feature_importances": model_bundle.get("feature_importances", {}),
            "trained_at": model_bundle.get("trained_at", "Unknown"),
        }
    return {
        "model_name": "Fallback Heuristic (Run train_model.py)",
        "accuracy": 0.0,
        "precision": 0.0,
        "recall": 0.0,
        "f1_score": 0.0,
        "roc_auc": 0.0,
        "train_samples": 0,
        "test_samples": 0,
        "confusion_matrix": {"tn": 0, "fp": 0, "fn": 0, "tp": 0},
        "target_accuracy": 95.0,
        "feature_importances": {f: 25.0 for f in FEATURES},
        "trained_at": "Not trained",
    }


def build_calendar_cells(tasks_df, year=2027, month=1):
    first_weekday, days_in_month = monthrange(year, month)
    # Sunday=0 shift for clean Sun-Sat grid
    leading_blanks = (first_weekday + 1) % 7
    tasks_by_day = {}
    for _, t in tasks_df.iterrows():
        due = str(t["due_date"])
        if due.startswith(f"{year:04d}-{month:02d}-"):
            day = int(due.split("-")[2])
            tasks_by_day.setdefault(day, []).append(t.to_dict())

    cells = [{"day": None, "tasks": []} for _ in range(leading_blanks)]
    for day in range(1, days_in_month + 1):
        cells.append({"day": day, "tasks": tasks_by_day.get(day, [])})
    while len(cells) % 7 != 0:
        cells.append({"day": None, "tasks": []})
    return cells


@app.route("/")
def index():
    machines = dashboard_data()
    counts = {level: sum(m["risk"] == level for m in machines) for level in ["High", "Medium", "Low"]}
    tasks = load_tasks()
    logs = load_logs()
    history = load_history()
    cfg = load_cost_config()
    cost_summary = compute_cost_summary(machines, logs, cfg)

    upcoming_tasks = tasks[tasks["status"] != "Completed"].sort_values("due_date").head(5).to_dict("records")
    alerts = [m for m in sorted(machines, key=lambda x: x["risk_probability"], reverse=True) if m["risk"] in ("High", "Medium")]
    recent_logs = logs.sort_values("date", ascending=False).head(5).to_dict("records")

    # Fleet daily average trend from sample sensor_history.csv
    trend_labels, trend_temp, trend_vib = [], [], []
    if not history.empty:
        grouped = history.groupby("timestamp", as_index=False)[["temperature", "vibration"]].mean().sort_values("timestamp")
        trend_labels = grouped["timestamp"].tolist()
        trend_temp = [round(v, 1) for v in grouped["temperature"].tolist()]
        trend_vib = [round(v, 1) for v in grouped["vibration"].tolist()]

    return render_template(
        "index.html",
        active_page="dashboard",
        machines=machines,
        counts=counts,
        predicted_failures=counts["High"],
        upcoming_count=len(tasks[tasks["status"] != "Completed"]),
        upcoming_tasks=upcoming_tasks,
        alerts=alerts,
        recent_logs=recent_logs,
        cost_summary=cost_summary,
        model_metrics=get_model_metrics(),
        chart_data={
            "risk_counts": [counts["Low"], counts["Medium"], counts["High"]],
            "trend_labels": trend_labels,
            "trend_temp": trend_temp,
            "trend_vib": trend_vib,
        },
        now=datetime.now(),
    )


@app.route("/monitoring")
def monitoring():
    machines = dashboard_data()
    history = load_history()
    selected_id = request.args.get("machine_id", machines[0]["machine_id"] if machines else "CNC001")
    machine_hist = history[history["machine_id"] == selected_id].sort_values("timestamp")
    return render_template(
        "monitoring.html",
        active_page="monitoring",
        machines=machines,
        selected_id=selected_id,
        history_json={
            mid: history[history["machine_id"] == mid].sort_values("timestamp").to_dict("records")
            for mid in [m["machine_id"] for m in machines]
        },
        selected_history=machine_hist.to_dict("records"),
    )


@app.route("/machine/<machine_id>")
def machine_detail(machine_id):
    machines = dashboard_data()
    machine = next((m for m in machines if str(m["machine_id"]) == machine_id), None)
    if not machine:
        flash("Machine not found.", "error")
        return redirect(url_for("monitoring"))
    logs = load_logs()
    m_logs = logs[logs["machine_id"].astype(str) == machine_id].sort_values("date", ascending=False).head(12).to_dict("records")
    history = load_history()
    m_hist = history[history["machine_id"].astype(str) == machine_id].sort_values("timestamp").to_dict("records")
    return render_template(
        "machine.html",
        active_page="monitoring",
        machine=machine,
        logs=m_logs,
        history=m_hist,
    )


@app.route("/predictions")
def predictions():
    machines = sorted(dashboard_data(), key=lambda x: x["risk_probability"], reverse=True)
    return render_template(
        "predictions.html",
        active_page="predictions",
        machines=machines,
        model_metrics=get_model_metrics(),
    )


@app.route("/api/predict", methods=["POST"])
def api_predict():
    started = time.perf_counter()
    payload = request.get_json(silent=True) or request.form
    try:
        row = {feature: float(payload[feature]) for feature in FEATURES}
        probability, risk, window, factors, action = predict_machine(row)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        return jsonify({
            "risk_probability": round(probability * 100, 1),
            "risk": risk,
            "prediction_window": window,
            "factors": factors,
            "recommended_action": action,
            "response_time_ms": elapsed_ms,
        })
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Provide numeric temperature, vibration, pressure and runtime_hours."}), 400


@app.route("/schedule")
def schedule():
    machines = dashboard_data()
    tasks_df = load_tasks()
    priority_order = {"High": 0, "Medium": 1, "Low": 2}
    tasks_df["prio_rank"] = tasks_df["priority"].map(lambda p: priority_order.get(p, 3))
    tasks_df = tasks_df.sort_values(["prio_rank", "due_date"]).drop(columns=["prio_rank"])

    status_filter = request.args.get("status", "All")
    filtered = tasks_df if status_filter == "All" else tasks_df[tasks_df["status"] == status_filter]

    calendar_cells = build_calendar_cells(tasks_df, year=2027, month=1)
    return render_template(
        "schedule.html",
        active_page="schedule",
        machines=machines,
        tasks=filtered.to_dict("records"),
        all_tasks_count=len(tasks_df),
        pending_count=int((tasks_df["status"] == "Pending").sum()),
        in_progress_count=int((tasks_df["status"] == "In Progress").sum()),
        completed_count=int((tasks_df["status"] == "Completed").sum()),
        status_filter=status_filter,
        calendar_cells=calendar_cells,
        calendar_month="January 2027",
    )


@app.route("/schedule/update", methods=["POST"])
def update_task_status():
    task_id = request.form.get("task_id", "").strip()
    new_status = request.form.get("status", "").strip()
    if new_status not in ("Pending", "In Progress", "Completed"):
        flash("Invalid task status selected.", "error")
        return redirect(url_for("schedule"))
    tasks_df = load_tasks()
    if task_id not in tasks_df["task_id"].values:
        flash("Maintenance task not found.", "error")
        return redirect(url_for("schedule"))
    tasks_df.loc[tasks_df["task_id"] == task_id, "status"] = new_status
    tasks_df.to_csv(TASK_PATH, index=False)
    flash(f"Task {task_id} updated to '{new_status}'.", "success")
    return redirect(url_for("schedule"))


@app.route("/schedule/add", methods=["POST"])
def add_task():
    tasks_df = load_tasks()
    machine_id = request.form.get("machine_id", "").strip()
    title = request.form.get("title", "").strip()
    priority = request.form.get("priority", "Medium").strip()
    due_date = request.form.get("due_date", "").strip()
    technician = request.form.get("technician", "").strip()
    notes = request.form.get("notes", "").strip()
    if not all([machine_id, title, due_date, technician]) or priority not in ("High", "Medium", "Low"):
        flash("Please complete all required task fields.", "error")
        return redirect(url_for("schedule"))
    new_id = f"TSK-{101 + len(tasks_df) + int(uuid.uuid4().hex[:2], 16) % 90}"
    new_row = pd.DataFrame([{
        "task_id": new_id,
        "machine_id": machine_id,
        "title": title,
        "priority": priority,
        "due_date": due_date,
        "technician": technician,
        "status": "Pending",
        "notes": notes or "Created from smart scheduler.",
    }])
    pd.concat([tasks_df, new_row], ignore_index=True).to_csv(TASK_PATH, index=False)
    flash(f"Scheduled new task {new_id} for {machine_id}.", "success")
    return redirect(url_for("schedule"))


@app.route("/schedule/auto-generate", methods=["POST"])
def auto_generate_tasks():
    """Automatically schedule preventive maintenance tasks for High/Medium risk machines without open tasks."""
    machines = dashboard_data()
    tasks_df = load_tasks()
    open_machines = set(tasks_df[tasks_df["status"] != "Completed"]["machine_id"].astype(str))
    created = 0
    for m in sorted(machines, key=lambda x: x["risk_probability"], reverse=True):
        if m["risk"] in ("High", "Medium") and m["machine_id"] not in open_machines:
            days = 1 if m["risk"] == "High" else 3
            new_id = f"TSK-{101 + len(tasks_df) + created + int(uuid.uuid4().hex[:2], 16) % 50}"
            new_row = pd.DataFrame([{
                "task_id": new_id,
                "machine_id": m["machine_id"],
                "title": f"AI-recommended {m['risk'].lower()}-risk preventive check",
                "priority": m["risk"],
                "due_date": (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d"),
                "technician": "Priya Nair" if m["risk"] == "High" else "Rohan Kulkarni",
                "status": "Pending",
                "notes": m["recommended_action"],
            }])
            tasks_df = pd.concat([tasks_df, new_row], ignore_index=True)
            created += 1
    if created:
        tasks_df.to_csv(TASK_PATH, index=False)
        flash(f"Auto-scheduled {created} risk-prioritised maintenance task(s).", "success")
    else:
        flash("All High and Medium risk machines already have open scheduled tasks.", "success")
    return redirect(url_for("schedule"))


@app.route("/assistant")
def assistant():
    machines = dashboard_data()
    docs = load_uploaded_docs()
    llm_configured = bool(os.environ.get("OPENAI_API_KEY") or os.environ.get("GEMINI_API_KEY"))
    return render_template(
        "assistant.html",
        active_page="assistant",
        machines=machines,
        uploaded_docs=docs,
        llm_configured=llm_configured,
    )


@app.route("/api/chat", methods=["POST"])
def chat():
    started = time.perf_counter()
    payload = request.get_json(silent=True) or {}
    question = str(payload.get("message", "")).strip()
    if not question:
        return jsonify({"answer": "Please enter a question."}), 400
    machines = dashboard_data()
    logs = load_logs()
    tasks = load_tasks()
    docs = load_uploaded_docs()
    cost_summary = compute_cost_summary(machines, logs, load_cost_config())
    answer, engine = answer_question(question, machines, logs, tasks, docs, cost_summary)
    return jsonify({
        "answer": answer,
        "engine": engine,
        "response_time_ms": round((time.perf_counter() - started) * 1000, 1),
    })


@app.route("/logs", methods=["GET", "POST"])
def logs():
    if request.method == "POST":
        try:
            entry = {
                "date": request.form["date"],
                "machine_id": request.form["machine_id"].strip(),
                "event": request.form["event"].strip(),
                "action_taken": request.form["action_taken"].strip(),
                "technician": request.form["technician"].strip(),
                "downtime_hours": float(request.form.get("downtime_hours") or 0),
                "maintenance_cost_inr": float(request.form.get("maintenance_cost_inr") or 0),
            }
            if not all([entry["date"], entry["machine_id"], entry["event"], entry["action_taken"], entry["technician"]]):
                raise ValueError("All required text fields must be filled.")
            existing = load_logs()
            pd.concat([existing, pd.DataFrame([entry])], ignore_index=True).to_csv(LOG_PATH, index=False)
            flash("Maintenance log added.", "success")
        except (KeyError, ValueError) as exc:
            flash(str(exc) or "Invalid form.", "error")
        return redirect(url_for("logs"))

    data = load_logs().sort_values("date", ascending=False).to_dict("records")
    return render_template(
        "logs.html",
        active_page="logs",
        logs=data,
        machines=load_machines().to_dict("records"),
    )


@app.route("/reports")
def reports():
    machines = dashboard_data()
    logs = load_logs()
    tasks = load_tasks()
    cfg = load_cost_config()
    cost_summary = compute_cost_summary(machines, logs, cfg)
    docs = load_uploaded_docs()

    # Chart.js breakdown by machine spend & downtime
    by_machine = {}
    for _, r in logs.iterrows():
        mid = str(r["machine_id"])
        by_machine.setdefault(mid, {"downtime": 0.0, "cost": 0.0})
        by_machine[mid]["downtime"] += float(r.get("downtime_hours") or 0)
        by_machine[mid]["cost"] += float(r.get("maintenance_cost_inr") or 0)

    return render_template(
        "reports.html",
        active_page="reports",
        machines=machines,
        logs=logs.sort_values("date", ascending=False).to_dict("records"),
        tasks=tasks.to_dict("records"),
        cost_config=cfg,
        cost_summary=cost_summary,
        model_metrics=get_model_metrics(),
        uploaded_docs=list(reversed(docs)),
        chart_data={
            "machine_ids": list(by_machine.keys()),
            "downtime_hours": [round(v["downtime"], 1) for v in by_machine.values()],
            "spend_inr": [round(v["cost"], 0) for v in by_machine.values()],
        },
    )


@app.route("/cost-config", methods=["POST"])
def update_cost_config():
    cfg = load_cost_config()
    try:
        cfg["downtime_cost_per_hour_inr"] = max(0.0, float(request.form["downtime_cost_per_hour_inr"]))
        cfg["avg_unplanned_downtime_hours"] = max(1.0, float(request.form["avg_unplanned_downtime_hours"]))
        cfg["preventive_maintenance_cost_inr"] = max(0.0, float(request.form["preventive_maintenance_cost_inr"]))
        cfg["baseline_unplanned_failures_per_year"] = max(1, int(float(request.form["baseline_unplanned_failures_per_year"])))
        cfg["estimated_avoidable_failure_share_pct"] = min(100.0, max(0.0, float(request.form["estimated_avoidable_failure_share_pct"])))
        COST_CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        flash("Cost & downtime assumptions updated.", "success")
    except (KeyError, ValueError):
        flash("Please provide valid numeric values for all cost assumptions.", "error")
    return redirect(url_for("reports"))


@app.route("/upload", methods=["POST"])
def upload_file():
    file = request.files.get("document")
    if not file or not file.filename:
        flash("Please choose a CSV, Excel (.xlsx/.xls), or PDF file to upload.", "error")
        return redirect(url_for("reports"))

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        flash(f"Unsupported file type '{ext}'. Allowed: .csv, .xlsx, .xls, .pdf.", "error")
        return redirect(url_for("reports"))

    safe_name = f"{uuid.uuid4().hex[:8]}_{Path(file.filename).name}"
    dest = UPLOAD_DIR / safe_name
    file.save(dest)

    docs = load_uploaded_docs()
    try:
        if ext == ".pdf":
            reader = PdfReader(str(dest))
            extracted_text = "\n".join((page.extract_text() or "") for page in reader.pages).strip()
            if not extracted_text:
                raise ValueError("The uploaded PDF contains no extractable text (it may be a scanned image).")
            machines_known = [m["machine_id"] for m in load_machines().to_dict("records")]
            mentioned = [mid for mid in machines_known if mid.lower() in extracted_text.lower()]
            snippet = " ".join(extracted_text.split())[:260]
            summary = f"{len(reader.pages)} page(s), {len(extracted_text)} chars. Machines mentioned: {', '.join(mentioned) or 'None'}. Excerpt: {snippet}..."
            docs.append({
                "doc_id": uuid.uuid4().hex[:8],
                "filename": file.filename,
                "file_type": "pdf",
                "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "records_extracted": len(reader.pages),
                "summary": summary,
            })
            save_uploaded_docs(docs)
            flash(f"Processed PDF '{file.filename}' ({len(reader.pages)} page(s)). Ask the AI Assistant about it!", "success")
            return redirect(url_for("reports"))

        # Tabular file (.csv, .xlsx, .xls)
        df = pd.read_csv(dest) if ext == ".csv" else pd.read_excel(dest)
        df.columns = [str(c).strip().lower() for c in df.columns]

        log_cols = {"date", "machine_id", "event", "action_taken", "technician"}
        sensor_cols = {"machine_id", "temperature", "vibration", "pressure", "runtime_hours"}

        if log_cols.issubset(set(df.columns)):
            for col in ("downtime_hours", "maintenance_cost_inr"):
                if col not in df.columns:
                    df[col] = 0
            clean = df[["date", "machine_id", "event", "action_taken", "technician", "downtime_hours", "maintenance_cost_inr"]].dropna(subset=["date", "machine_id", "event"])
            if clean.empty:
                raise ValueError("No valid maintenance log rows found after validation.")
            existing = load_logs()
            pd.concat([existing, clean], ignore_index=True).to_csv(LOG_PATH, index=False)
            summary = f"Imported {len(clean)} maintenance log row(s) into active records."
            count = len(clean)
        elif sensor_cols.issubset(set(df.columns)):
            existing_m = load_machines()
            clean = df.dropna(subset=["machine_id", "temperature", "vibration", "pressure", "runtime_hours"]).copy()
            for col in ("temperature", "vibration", "pressure", "runtime_hours"):
                clean[col] = pd.to_numeric(clean[col], errors="raise")
            if "machine_name" not in clean.columns:
                clean["machine_name"] = clean["machine_id"].astype(str) + " Asset"
            if "department" not in clean.columns:
                clean["department"] = "Uploaded Line"
            if "last_service" not in clean.columns:
                clean["last_service"] = datetime.now().strftime("%Y-%m-%d")
            clean = clean[["machine_id", "machine_name", "department", "temperature", "vibration", "pressure", "runtime_hours", "last_service"]]
            merged = pd.concat([existing_m[~existing_m["machine_id"].isin(clean["machine_id"])], clean], ignore_index=True)
            merged.to_csv(MACHINE_PATH, index=False)
            summary = f"Updated/added {len(clean)} machine sensor record(s) and refreshed risk predictions."
            count = len(clean)
        else:
            raise ValueError(
                "Unrecognized column schema. Expected maintenance logs (date, machine_id, event, action_taken, technician) "
                "or machine sensors (machine_id, temperature, vibration, pressure, runtime_hours)."
            )

        docs.append({
            "doc_id": uuid.uuid4().hex[:8],
            "filename": file.filename,
            "file_type": ext.lstrip("."),
            "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "records_extracted": count,
            "summary": summary,
        })
        save_uploaded_docs(docs)
        flash(f"Uploaded '{file.filename}': {summary}", "success")
    except Exception as exc:
        flash(f"Validation error in '{file.filename}': {exc}", "error")

    return redirect(url_for("reports"))


@app.route("/api/sample-data/reload", methods=["POST"])
def reload_sample_data():
    """Apply a realistic bounded demonstration jitter to sample sensor readings for live-dashboard demo."""
    action = (request.get_json(silent=True) or {}).get("mode", "jitter")
    if action == "reset":
        pd.DataFrame(BASELINE_MACHINES).to_csv(MACHINE_PATH, index=False)
        return jsonify({"status": "reset", "message": "Restored baseline demonstration dataset."})

    rng = np.random.default_rng()
    df = load_machines()
    df["temperature"] = np.clip((df["temperature"] + rng.normal(0, 2.2, len(df))).round(1), 45.0, 102.0)
    df["vibration"] = np.clip((df["vibration"] + rng.normal(0, 0.4, len(df))).round(2), 1.5, 10.5)
    df["pressure"] = np.clip((df["pressure"] + rng.normal(0, 0.25, len(df))).round(2), 4.0, 9.8)
    df["runtime_hours"] = (df["runtime_hours"] + rng.integers(8, 24, len(df))).astype(int)
    df.to_csv(MACHINE_PATH, index=False)
    return jsonify({"status": "updated", "message": "Loaded simulated demonstration telemetry batch."})


@app.route("/api/export/excel")
def export_excel():
    machines = dashboard_data()
    logs = load_logs()
    tasks = load_tasks()
    cfg = load_cost_config()
    cost_summary = compute_cost_summary(machines, logs, cfg)

    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="0F243E", end_color="0F243E", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    ws1 = wb.active
    ws1.title = "Machine Health & Risk"
    cols1 = ["Machine ID", "Name", "Department", "Temp (C)", "Vibration (mm/s)", "Pressure (bar)", "Runtime (hrs)", "Failure Risk (%)", "Risk Level", "Window", "Recommended Action"]
    ws1.append(cols1)
    for cell in ws1[1]:
        cell.fill = header_fill
        cell.font = header_font
    for m in machines:
        ws1.append([
            m["machine_id"], m["machine_name"], m.get("department", ""),
            m["temperature"], m["vibration"], m["pressure"], m["runtime_hours"],
            m["risk_probability"], m["risk"], m["prediction_window"], m["recommended_action"],
        ])

    ws2 = wb.create_sheet("Maintenance Schedule")
    cols2 = ["Task ID", "Machine ID", "Title", "Priority", "Due Date", "Technician", "Status", "Notes"]
    ws2.append(cols2)
    for cell in ws2[1]:
        cell.fill = header_fill
        cell.font = header_font
    for _, t in tasks.iterrows():
        ws2.append([t["task_id"], t["machine_id"], t["title"], t["priority"], t["due_date"], t["technician"], t["status"], t["notes"]])

    ws3 = wb.create_sheet("Maintenance Logs")
    cols3 = ["Date", "Machine ID", "Event", "Action Taken", "Technician", "Downtime (hrs)", "Cost (INR)"]
    ws3.append(cols3)
    for cell in ws3[1]:
        cell.fill = header_fill
        cell.font = header_font
    for _, l in logs.iterrows():
        ws3.append([l["date"], l["machine_id"], l["event"], l["action_taken"], l["technician"], l["downtime_hours"], l["maintenance_cost_inr"]])

    ws4 = wb.create_sheet("Cost Estimates")
    ws4.append(["Metric (Planning Estimate)", "Value"])
    for cell in ws4[1]:
        cell.fill = header_fill
        cell.font = header_font
    ws4.append(["Logged Downtime (hrs)", cost_summary["logged_downtime_hours"]])
    ws4.append(["Logged Maintenance Spend (INR)", cost_summary["logged_maintenance_spend"]])
    ws4.append(["Baseline Annual Unplanned Downtime Cost (INR)", cost_summary["baseline_annual_cost"]])
    ws4.append(["Projected Annual Cost w/ Predictive Maintenance (INR)", cost_summary["projected_annual_cost"]])
    ws4.append(["Estimated Annual Savings (INR)", cost_summary["estimated_annual_savings"]])
    ws4.append(["Disclaimer", cost_summary["note"]])

    out = BytesIO()
    wb.save(out)
    out.seek(0)
    return send_file(
        out,
        as_attachment=True,
        download_name=f"predifix_ai_report_{datetime.now().strftime('%Y%m%d')}.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.route("/api/sample-template/<kind>")
def sample_template(kind):
    if kind == "logs":
        csv_text = (
            "date,machine_id,event,action_taken,technician,downtime_hours,maintenance_cost_inr\n"
            "2027-01-02,CNC001,Spindle thermal inspection,Coolant nozzle flushed,Priya Nair,1.0,5500\n"
        )
        filename = "sample_maintenance_logs_template.csv"
    elif kind == "sensors":
        csv_text = (
            "machine_id,machine_name,department,temperature,vibration,pressure,runtime_hours,last_service\n"
            "CNC001,CNC Milling Machine 01,Precision Machining,91.2,7.9,5.0,3870,2026-11-15\n"
        )
        filename = "sample_machine_sensors_template.csv"
    else:
        return jsonify({"error": "Unknown template"}), 404
    return send_file(BytesIO(csv_text.encode("utf-8")), as_attachment=True, download_name=filename, mimetype="text/csv")


@app.route("/api/export/pdf")
def export_pdf():
    machines = sorted(dashboard_data(), key=lambda x: x["risk_probability"], reverse=True)
    logs = load_logs()
    tasks = load_tasks()
    cost_summary = compute_cost_summary(machines, logs, load_cost_config())
    metrics = get_model_metrics()

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36,
        title="Predifix AI Executive Maintenance Report"
    )
    styles = getSampleStyleSheet()

    banner = Table(
        [[Paragraph("<b>PREDIFIX AI</b> — Predictive Maintenance &amp; Cost Executive Report", styles["Title"])],
         [Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} | Navonmesh'26 TCS Track | Synthetic Demonstration Data", styles["Normal"])]],
        colWidths=[540],
    )
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0c182c")),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))

    kpi_tbl = Table([
        ["Assets Monitored", "High-Risk Alerts", "Open Tasks", "Eval. Accuracy", "Est. Annual Savings*"],
        [
            str(len(machines)),
            str(sum(1 for m in machines if m["risk"] == "High")),
            str(int((tasks["status"] != "Completed").sum())),
            f"{metrics['accuracy']}% (AUC {metrics['roc_auc']}%)",
            f"INR {cost_summary['estimated_annual_savings']:,.0f}",
        ],
    ], colWidths=[100, 95, 85, 130, 130])
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#152540")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#2de2d6")),
        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 1), (-1, 1), 10.5),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))

    elements = [
        banner,
        Spacer(1, 14),
        kpi_tbl,
        Spacer(1, 16),
        Paragraph("1. Fleet Health &amp; 48–72 Hour Failure Risk Assessment", styles["Heading2"]),
    ]

    table_data = [["ID", "Machine Name", "Temp", "Vib", "Press", "Runtime", "Risk %", "Level"]]
    for m in machines:
        table_data.append([
            m["machine_id"],
            m["machine_name"][:24],
            f"{m['temperature']} C",
            f"{m['vibration']} mm/s",
            f"{m['pressure']} bar",
            f"{m['runtime_hours']} h",
            f"{m['risk_probability']}%",
            m["risk"],
        ])

    tbl = Table(table_data, repeatRows=1, colWidths=[56, 154, 52, 58, 55, 55, 55, 55])
    tbl_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f243e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]
    for idx, m in enumerate(machines, start=1):
        color = "#dc2626" if m["risk"] == "High" else ("#d97706" if m["risk"] == "Medium" else "#059669")
        tbl_style.append(("TEXTCOLOR", (7, idx), (7, idx), colors.HexColor(color)))
        tbl_style.append(("FONTNAME", (7, idx), (7, idx), "Helvetica-Bold"))
    tbl.setStyle(TableStyle(tbl_style))

    elements.extend([
        tbl,
        Spacer(1, 14),
        Paragraph("2. Cost &amp; Downtime Planning Estimates (Configurable Assumptions)", styles["Heading2"]),
        Paragraph(
            f"Logged Downtime: {cost_summary['logged_downtime_hours']} hrs | "
            f"Logged Spend: INR {cost_summary['logged_maintenance_spend']:,.0f} | "
            f"Baseline Annual Unplanned Downtime Estimate: INR {cost_summary['baseline_annual_cost']:,.0f} | "
            f"Projected Annual Cost: INR {cost_summary['projected_annual_cost']:,.0f}",
            styles["Normal"],
        ),
        Spacer(1, 6),
        Paragraph(f"*Disclaimer: {cost_summary['note']}", styles["Italic"]),
    ])

    doc.build(elements)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"predifix_ai_report_{datetime.now().strftime('%Y%m%d')}.pdf",
        mimetype="application/pdf",
    )


if __name__ == "__main__":
    app.run(debug=True)
