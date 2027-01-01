import io
import math
import re
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request, send_file
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sklearn.ensemble import RandomForestClassifier


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

FEATURES = ["temperature", "vibration", "pressure", "runtime_hours"]
FEATURE_LABELS = {
    "temperature": "Temperature",
    "vibration": "Vibration",
    "pressure": "Pressure",
    "runtime_hours": "Runtime",
}
MACHINE_SEED = [
    {"id": "CNC-204", "name": "CNC Mill 04", "location": "Line A", "temperature": 82.4, "vibration": 7.8, "pressure": 6.2, "runtime_hours": 8420, "last_service": "2026-12-12"},
    {"id": "PRESS-012", "name": "Hydraulic Press 12", "location": "Line B", "temperature": 68.1, "vibration": 3.2, "pressure": 5.1, "runtime_hours": 6210, "last_service": "2026-11-28"},
    {"id": "ROBOT-07", "name": "Assembly Robot 07", "location": "Line C", "temperature": 54.8, "vibration": 1.6, "pressure": 7.0, "runtime_hours": 2890, "last_service": "2026-12-20"},
    {"id": "PUMP-031", "name": "Coolant Pump 31", "location": "Utilities", "temperature": 73.5, "vibration": 5.9, "pressure": 8.7, "runtime_hours": 9940, "last_service": "2026-10-30"},
    {"id": "LATHE-008", "name": "CNC Lathe 08", "location": "Line A", "temperature": 61.2, "vibration": 2.4, "pressure": 7.2, "runtime_hours": 4390, "last_service": "2026-12-05"},
]
MACHINES = [machine.copy() for machine in MACHINE_SEED]
SETTINGS = {"downtime_cost_per_hour": 1500.0}
TECHNICIANS = ["A. Patel", "M. Chen", "S. Rivera"]


def _risk_score(values):
    temperature = max(0, (values["temperature"] - 65) / 30)
    vibration = max(0, (values["vibration"] - 3) / 8)
    pressure = max(0, (abs(values["pressure"] - 7) - 1.5) / 4)
    runtime = max(0, (values["runtime_hours"] - 5000) / 15000)
    return 0.36 * temperature + 0.30 * vibration + 0.20 * pressure + 0.14 * runtime


def _train_model():
    rng = np.random.default_rng(42)
    samples = pd.DataFrame(
        {
            "temperature": rng.uniform(25, 115, 5000),
            "vibration": rng.uniform(0.2, 14, 5000),
            "pressure": rng.uniform(4, 10, 5000),
            "runtime_hours": rng.uniform(0, 15000, 5000),
        }
    )
    scores = samples.apply(lambda row: _risk_score(row), axis=1)
    labels = np.where(scores >= 0.88, 2, np.where(scores >= 0.38, 1, 0))
    model = RandomForestClassifier(
        n_estimators=120, max_depth=9, min_samples_leaf=3, random_state=42, n_jobs=1
    )
    model.fit(samples[FEATURES], labels)
    return model


RISK_MODEL = _train_model()


def _prediction(machine):
    values = {feature: float(machine[feature]) for feature in FEATURES}
    probabilities = RISK_MODEL.predict_proba(pd.DataFrame([values]))[0]
    class_probabilities = dict(zip(RISK_MODEL.classes_, probabilities))
    risk_48 = round(float(class_probabilities.get(2, 0)) * 100)
    risk_72 = round(
        min(100, (float(class_probabilities.get(1, 0)) + float(class_probabilities.get(2, 0))) * 100)
    )
    level = "High" if risk_72 >= 65 else "Medium" if risk_72 >= 35 else "Low"
    factors = []
    thresholds = {
        "temperature": (65, "°C"),
        "vibration": (3, " mm/s"),
        "pressure": (None, " bar"),
        "runtime_hours": (5000, " h"),
    }
    for feature, weight in zip(FEATURES, RISK_MODEL.feature_importances_):
        reading = values[feature]
        threshold, unit = thresholds[feature]
        abnormal = (
            abs(reading - 7) > 1.5
            if feature == "pressure"
            else reading > threshold
        )
        factors.append(
            {
                "name": FEATURE_LABELS[feature],
                "value": round(reading, 1),
                "unit": unit,
                "impact": "Elevated" if abnormal else "Normal",
                "importance": round(float(weight) * 100),
            }
        )
    factors.sort(key=lambda factor: (factor["impact"] != "Elevated", -factor["importance"]))
    return {
        "risk_48h": risk_48,
        "risk_72h": risk_72,
        "level": level,
        "factors": factors,
        "model": "Random Forest",
    }


def _schedule(machines):
    predicted = [(machine, _prediction(machine)) for machine in machines]
    priority = {"High": 0, "Medium": 1, "Low": 2}
    predicted.sort(key=lambda item: (priority[item[1]["level"]], -item[1]["risk_72h"]))
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    schedule = []
    for index, (machine, prediction) in enumerate(predicted):
        if prediction["level"] == "Low":
            continue
        start = now + timedelta(hours=index * 4)
        schedule.append(
            {
                "machine_id": machine["id"],
                "machine_name": machine["name"],
                "location": machine["location"],
                "risk": prediction["risk_72h"],
                "level": prediction["level"],
                "task": "Urgent inspection & component check"
                if prediction["level"] == "High"
                else "Preventive inspection",
                "technician": TECHNICIANS[index % len(TECHNICIANS)],
                "start": start.isoformat(),
                "duration_hours": 3 if prediction["level"] == "High" else 2,
            }
        )
    return schedule


def _dashboard():
    machines = []
    for item in MACHINES:
        machine = item.copy()
        machine.update(_prediction(item))
        machines.append(machine)
    high_risk = sum(machine["level"] == "High" for machine in machines)
    medium_risk = sum(machine["level"] == "Medium" for machine in machines)
    savings = round(
        sum(machine["risk_72h"] for machine in machines)
        / 100
        * 8
        * SETTINGS["downtime_cost_per_hour"]
    )
    return {
        "machines": machines,
        "schedule": _schedule(MACHINES),
        "summary": {
            "fleet_size": len(machines),
            "high_risk": high_risk,
            "medium_risk": medium_risk,
            "estimated_savings": savings,
            "downtime_cost_per_hour": SETTINGS["downtime_cost_per_hour"],
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/dashboard")
def dashboard():
    return jsonify(_dashboard())


@app.post("/api/telemetry")
def update_telemetry():
    payload = request.get_json(silent=True) or {}
    machine = next((item for item in MACHINES if item["id"] == payload.get("id")), None)
    if machine is None:
        return jsonify({"error": "Machine not found"}), 404
    try:
        updates = {feature: float(payload[feature]) for feature in FEATURES if feature in payload}
    except (TypeError, ValueError):
        return jsonify({"error": "Telemetry values must be numbers"}), 400
    if not updates or not all(math.isfinite(value) for value in updates.values()):
        return jsonify({"error": "Provide at least one finite telemetry value"}), 400
    if any(value < 0 for value in updates.values()):
        return jsonify({"error": "Telemetry values cannot be negative"}), 400
    machine.update(updates)
    return jsonify(_dashboard())


def _column_name(value):
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def _machine_from_row(row, row_number):
    aliases = {
        "id": ("id", "machine_id", "machine", "asset_id", "asset"),
        "name": ("name", "machine_name", "asset_name"),
        "location": ("location", "line", "area"),
        "temperature": ("temperature", "temp", "temperature_c", "temp_c"),
        "vibration": ("vibration", "vibration_mm_s", "vibration_mms"),
        "pressure": ("pressure", "pressure_bar"),
        "runtime_hours": ("runtime_hours", "runtime", "hours", "operating_hours"),
    }
    normalized = {_column_name(key): value for key, value in row.items()}
    result = {}
    for field, names in aliases.items():
        result[field] = next((normalized[name] for name in names if name in normalized), None)
    if result["id"] is None or pd.isna(result["id"]):
        raise ValueError(f"Row {row_number}: machine_id is required")
    machine = {
        "id": str(result["id"]).strip(),
        "name": str(result["name"]).strip() if pd.notna(result["name"]) else str(result["id"]).strip(),
        "location": str(result["location"]).strip() if pd.notna(result["location"]) else "Imported",
        "last_service": datetime.now(timezone.utc).date().isoformat(),
    }
    if not machine["id"]:
        raise ValueError(f"Row {row_number}: machine_id is required")
    for feature in FEATURES:
        try:
            value = float(result[feature])
        except (TypeError, ValueError):
            raise ValueError(f"Row {row_number}: {feature} must be a number") from None
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"Row {row_number}: {feature} must be a finite non-negative number")
        machine[feature] = value
    return machine


def _machines_from_pdf(stream):
    text = "\n".join(page.extract_text() or "" for page in PdfReader(stream).pages)
    id_pattern = re.compile(r"(?im)^\s*(?:machine(?:_id|\s+id)?|asset(?:_id|\s+id)?)\s*[:=]\s*([\w.-]+)")
    matches = list(id_pattern.finditer(text))
    imported = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        section = text[match.start():end]
        fields = {
            "temperature": r"temperature(?:_c)?\s*[:=]\s*([-+]?\d+(?:\.\d+)?)",
            "vibration": r"vibration(?:_mm_s)?\s*[:=]\s*([-+]?\d+(?:\.\d+)?)",
            "pressure": r"pressure(?:_bar)?\s*[:=]\s*([-+]?\d+(?:\.\d+)?)",
            "runtime_hours": r"(?:runtime(?:[_\s]+hours?)?|operating[_\s]+hours)\s*[:=]\s*([-+]?\d+(?:\.\d+)?)",
        }
        row = {"machine_id": match.group(1)}
        for name, pattern in fields.items():
            value = re.search(pattern, section, re.IGNORECASE)
            if value:
                row[name] = value.group(1)
        imported.append(_machine_from_row(row, index + 1))
    if not imported:
        raise ValueError("No structured machine telemetry found in the PDF")
    return imported


@app.post("/api/import")
def import_logs():
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return jsonify({"error": "Choose a CSV, Excel, or PDF log file"}), 400
    extension = upload.filename.rsplit(".", 1)[-1].lower()
    try:
        if extension == "csv":
            frame = pd.read_csv(upload, nrows=501)
            rows = frame.to_dict(orient="records")
        elif extension in ("xlsx", "xls"):
            frame = pd.read_excel(upload, nrows=501)
            rows = frame.to_dict(orient="records")
        elif extension == "pdf":
            rows = _machines_from_pdf(upload.stream)
        else:
            return jsonify({"error": "Supported formats are CSV, XLSX, XLS, and PDF"}), 400
        if not rows:
            return jsonify({"error": "The selected file contains no machine records"}), 400
        if len(rows) > 500:
            return jsonify({"error": "A maximum of 500 records can be imported at once"}), 400
        imported = [_machine_from_row(row, index + 1) for index, row in enumerate(rows)] if extension != "pdf" else rows
        for machine in imported:
            existing = next((item for item in MACHINES if item["id"] == machine["id"]), None)
            if existing:
                existing.update(machine)
            else:
                MACHINES.append(machine)
    except (ValueError, pd.errors.ParserError, pd.errors.EmptyDataError):
        return jsonify({"error": "Invalid machine log: check the required fields and telemetry values"}), 400
    except Exception:
        app.logger.warning("Unable to parse uploaded maintenance log")
        return jsonify({"error": "Could not read the selected file"}), 400
    return jsonify({"message": f"Imported {len(imported)} machine record(s)", **_dashboard()})


@app.post("/api/settings")
def update_settings():
    payload = request.get_json(silent=True) or {}
    try:
        cost = float(payload.get("downtime_cost_per_hour"))
    except (TypeError, ValueError):
        return jsonify({"error": "Enter a valid downtime cost"}), 400
    if not math.isfinite(cost) or not 0 <= cost <= 1_000_000:
        return jsonify({"error": "Downtime cost must be between $0 and $1,000,000 per hour"}), 400
    SETTINGS["downtime_cost_per_hour"] = cost
    return jsonify(_dashboard())


@app.post("/api/assistant")
def assistant():
    payload = request.get_json(silent=True) or {}
    question = str(payload.get("message", "")).strip()
    if not question or len(question) > 500:
        return jsonify({"error": "Enter a question of up to 500 characters"}), 400
    dashboard_data = _dashboard()
    target = next(
        (machine for machine in dashboard_data["machines"] if machine["id"].lower() in question.lower() or machine["name"].lower() in question.lower()),
        None,
    )
    if target:
        elevated = [factor["name"].lower() for factor in target["factors"] if factor["impact"] == "Elevated"]
        drivers = ", ".join(elevated) if elevated else "no elevated telemetry factors"
        answer = (
            f"{target['name']} ({target['id']}) has a {target['risk_72h']}% estimated failure risk "
            f"within 72 hours ({target['level'].lower()} priority). The main signals are {drivers}. "
            "Schedule an inspection and verify the latest sensor readings."
        )
    else:
        highest = max(dashboard_data["machines"], key=lambda machine: machine["risk_72h"], default=None)
        if highest:
            answer = (
                f"{highest['name']} is currently the fleet's highest-priority asset at "
                f"{highest['risk_72h']}% estimated 72-hour risk. "
                f"{dashboard_data['summary']['high_risk']} machine(s) are in the high-risk tier. "
                "Use the maintenance queue to assign an inspection."
            )
        else:
            answer = "No machines are registered yet. Import a CSV, Excel, or structured PDF telemetry log to get started."
    return jsonify({"answer": answer})


@app.get("/reports/excel")
def excel_report():
    data = _dashboard()
    rows = []
    for machine in data["machines"]:
        row = {
            "Machine ID": machine["id"],
            "Machine": machine["name"],
            "Location": machine["location"],
            "Temperature (°C)": machine["temperature"],
            "Vibration (mm/s)": machine["vibration"],
            "Pressure (bar)": machine["pressure"],
            "Runtime (hours)": machine["runtime_hours"],
            "48h risk (%)": machine["risk_48h"],
            "72h risk (%)": machine["risk_72h"],
            "Risk level": machine["level"],
            "Risk factors": ", ".join(factor["name"] for factor in machine["factors"] if factor["impact"] == "Elevated"),
        }
        rows.append(row)
    frame = pd.DataFrame(rows)
    for column in frame.columns:
        if any(isinstance(value, str) for value in frame[column]):
            frame[column] = frame[column].map(
                lambda value: f"'{value}" if str(value).startswith(("=", "+", "-", "@")) else value
            )
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name="Fleet risk")
        pd.DataFrame(data["schedule"]).to_excel(writer, index=False, sheet_name="Maintenance schedule")
        pd.DataFrame([data["summary"]]).to_excel(writer, index=False, sheet_name="Cost summary")
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name="predifix-maintenance-report.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/reports/pdf")
def pdf_report():
    data = _dashboard()
    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=letter, title="Predifix AI Maintenance Report")
    styles = getSampleStyleSheet()
    content = [
        Paragraph("Predifix AI — Fleet Health Report", styles["Title"]),
        Paragraph(
            f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · "
            f"Estimated avoided downtime value: ${data['summary']['estimated_savings']:,.0f}",
            styles["Normal"],
        ),
        Spacer(1, 16),
    ]
    table_rows = [["Asset", "Location", "Temp °C", "Vibration", "Pressure", "48h", "72h", "Priority"]]
    for machine in data["machines"]:
        table_rows.append(
            [
                machine["name"],
                machine["location"],
                f"{machine['temperature']:.1f}",
                f"{machine['vibration']:.1f}",
                f"{machine['pressure']:.1f}",
                f"{machine['risk_48h']}%",
                f"{machine['risk_72h']}%",
                machine["level"],
            ]
        )
    table = Table(table_rows, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#172b42")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d8e0e8")),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f6fa")]),
            ]
        )
    )
    content.extend([table, Spacer(1, 16), Paragraph("Maintenance schedule", styles["Heading2"])])
    for item in data["schedule"]:
        content.append(
            Paragraph(
                f"{item['machine_name']} · {item['task']} · {item['technician']} · "
                f"{datetime.fromisoformat(item['start']).strftime('%b %d, %H:%M UTC')}",
                styles["BodyText"],
            )
        )
    document.build(content)
    output.seek(0)
    return send_file(output, as_attachment=True, download_name="predifix-maintenance-report.pdf", mimetype="application/pdf")


if __name__ == "__main__":
    app.run()
