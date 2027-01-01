"""Predifix AI maintenance assistant with optional LLM API integration and local evidence-based fallback."""
import os
import requests


def _format_machine_brief(m):
    top_factors = ", ".join(
        f"{f['label']} ({f['value']})" for f in m.get("factors", [])[:2]
    )
    return (
        f"{m['machine_id']} ({m['machine_name']}): {m['risk']} risk "
        f"({m['risk_probability']}% within {m['prediction_window']}). "
        f"Sensors — Temp: {m['temperature']} °C, Vib: {m['vibration']} mm/s, "
        f"Pressure: {m['pressure']} bar, Runtime: {m['runtime_hours']} hrs. "
        f"Key drivers: {top_factors or 'sensor thresholds'}. "
        f"Recommended action: {m['recommended_action']}"
    )


def _local_evidence_answer(question, machines, logs, tasks, uploaded_docs, cost_summary):
    q = question.lower()

    # Check if user asked about a specific machine ID
    for m in machines:
        if m["machine_id"].lower() in q or m["machine_name"].lower() in q:
            m_logs = logs[logs["machine_id"].astype(str).str.upper() == m["machine_id"].upper()]
            log_summary = "No maintenance logs recorded yet."
            if not m_logs.empty:
                latest = m_logs.sort_values("date", ascending=False).head(3)
                log_summary = "\n".join(
                    f"  • {r['date']}: {r['event']} → {r['action_taken']} ({r['technician']})"
                    for _, r in latest.iterrows()
                )
            return (
                f"Machine Health & Prediction Analysis — {m['machine_id']}\n"
                f"{_format_machine_brief(m)}\n\n"
                f"Recent Maintenance Records:\n{log_summary}"
            )

    if any(w in q for w in ["upload", "pdf", "excel", "document", "file", "report"]):
        if not uploaded_docs:
            return (
                "No external maintenance documents have been uploaded yet. "
                "Go to Reports & Uploads to upload an Excel (.xlsx/.xls), CSV, or PDF maintenance report."
            )
        lines = [
            f"• {d['filename']} ({d['file_type'].upper()}, {d['uploaded_at']}): {d['summary']}"
            for d in uploaded_docs[-5:]
        ]
        return "Uploaded Maintenance Documents Summary:\n" + "\n".join(lines)

    if any(w in q for w in ["cost", "saving", "downtime", "budget", "rupee", "inr", "financial"]):
        return (
            "Estimated Cost & Downtime Analysis (Configurable Planning Assumptions):\n"
            f"• Logged historical downtime: {cost_summary['logged_downtime_hours']} hrs "
            f"(logged maintenance spend: {cost_summary['currency']}{cost_summary['logged_maintenance_spend']:,.0f})\n"
            f"• Baseline annual unplanned downtime cost estimate: "
            f"{cost_summary['currency']}{cost_summary['baseline_annual_cost']:,.0f}\n"
            f"• Projected annual savings estimate (at {cost_summary['avoidable_share_pct']}% avoidable failure share): "
            f"{cost_summary['currency']}{cost_summary['estimated_annual_savings']:,.0f}\n"
            "Note: Adjust assumptions anytime on the Reports & Analytics page."
        )

    if any(w in q for w in ["schedule", "plan", "task", "pending", "calendar", "technician"]):
        if tasks.empty:
            return "No maintenance tasks are scheduled yet."
        open_tasks = tasks[tasks["status"] != "Completed"]
        lines = [
            f"• [{r['priority']}] {r['machine_id']} — {r['title']} (Due: {r['due_date']}, {r['technician']}, Status: {r['status']})"
            for _, r in open_tasks.head(5).iterrows()
        ]
        return (
            f"There are {len(open_tasks)} open maintenance task(s) "
            f"({len(tasks[tasks['status'] == 'Completed'])} completed):\n" + "\n".join(lines)
        )

    if any(w in q for w in ["why", "explain", "high risk", "at risk", "predict", "failure", "alert"]):
        risky = sorted(
            [m for m in machines if m["risk"] in ("High", "Medium")],
            key=lambda x: x["risk_probability"],
            reverse=True,
        )
        if not risky:
            return "All monitored machines are currently classified as Low risk."
        lines = [_format_machine_brief(m) for m in risky[:4]]
        return "Machines Currently Showing Elevated Failure Risk (48–72h Window):\n\n" + "\n\n".join(lines)

    if any(w in q for w in ["recent", "latest", "last", "summary", "log", "history"]):
        if logs.empty:
            return "There are no maintenance logs yet."
        recent = logs.sort_values("date", ascending=False).head(5)
        lines = [
            f"• {r['date']} | {r['machine_id']} | {r['event']} — {r['action_taken']} ({r['technician']})"
            for _, r in recent.iterrows()
        ]
        return f"Summary of {len(logs)} Maintenance Records (Latest 5):\n" + "\n".join(lines)

    if any(w in q for w in ["count", "how many", "overview", "status", "health"]):
        high = sum(1 for m in machines if m["risk"] == "High")
        med = sum(1 for m in machines if m["risk"] == "Medium")
        low = sum(1 for m in machines if m["risk"] == "Low")
        top = max(machines, key=lambda m: m["risk_probability"]) if machines else None
        top_line = f" Highest risk asset: {top['machine_id']} ({top['risk_probability']}%)." if top else ""
        return (
            f"Fleet Overview: {len(machines)} machines monitored — "
            f"{high} High risk, {med} Medium risk, {low} Healthy/Low risk.{top_line} "
            f"{len(logs)} maintenance logs and {len(tasks)} scheduled tasks on record."
        )

    return (
        "I am the Predifix AI Maintenance Assistant. You can ask me about:\n"
        "• A specific machine (e.g., 'Explain CNC001 risk and maintenance history')\n"
        "• High-risk alerts ('Which machines are at high risk?')\n"
        "• Maintenance logs ('Summarize recent maintenance logs')\n"
        "• Smart scheduling ('Show pending maintenance tasks')\n"
        "• Uploaded documents ('Summarize uploaded maintenance files')\n"
        "• Cost analytics ('Show downtime cost and savings estimate')"
    )


def _try_llm_api(question, context_text):
    """Optionally call OpenAI-compatible or Gemini API if an API key is configured in environment."""
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if openai_key:
        try:
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
                json={
                    "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are Predifix AI, an industrial predictive maintenance assistant. "
                                "Answer strictly from the provided machine, ML, log, task, and document context. "
                                "Never invent sensor readings or guarantees."
                            ),
                        },
                        {"role": "user", "content": f"Context:\n{context_text}\n\nQuestion: {question}"},
                    ],
                    "temperature": 0.2,
                },
                timeout=8,
            )
            if resp.ok:
                data = resp.json()
                return data["choices"][0]["message"]["content"].strip(), "OpenAI LLM API"
        except Exception:
            pass

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            model = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            resp = requests.post(
                url,
                json={
                    "contents": [
                        {
                            "parts": [
                                {
                                    "text": (
                                        "You are Predifix AI, an industrial predictive maintenance assistant. "
                                        "Answer strictly using the provided context without fabricating readings.\n\n"
                                        f"Context:\n{context_text}\n\nQuestion: {question}"
                                    )
                                }
                            ]
                        }
                    ]
                },
                timeout=8,
            )
            if resp.ok:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                return text, "Gemini LLM API"
        except Exception:
            pass

    return None, "Local Evidence-Based Engine"


def answer_question(question, machines, logs, tasks, uploaded_docs, cost_summary):
    """Return (answer_text, engine_label) using LLM API if configured, otherwise deterministic local analysis."""
    context_lines = [
        "Machines: "
        + "; ".join(
            f"{m['machine_id']} ({m['machine_name']}): {m['risk_probability']}% {m['risk']}, "
            f"T={m['temperature']}C, V={m['vibration']}mm/s, P={m['pressure']}bar, H={m['runtime_hours']}"
            for m in machines
        ),
        "Recent Logs: "
        + "; ".join(
            f"{r['date']} {r['machine_id']} {r['event']} -> {r['action_taken']}"
            for _, r in logs.sort_values("date", ascending=False).head(8).iterrows()
        ),
        "Uploaded Docs: "
        + ("; ".join(f"{d['filename']}: {d['summary']}" for d in uploaded_docs[-5:]) or "None"),
    ]
    llm_answer, engine = _try_llm_api(question, "\n".join(context_lines))
    if llm_answer:
        return llm_answer, engine
    return _local_evidence_answer(question, machines, logs, tasks, uploaded_docs, cost_summary), engine
