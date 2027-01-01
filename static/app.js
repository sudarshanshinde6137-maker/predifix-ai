const state = { dashboard: null, chart: null };
const $ = (selector) => document.querySelector(selector);

function showNotice(message, type = "success") {
  const notice = $("#notice");
  notice.textContent = message;
  notice.className = `notice show ${type}`;
  window.setTimeout(() => notice.classList.remove("show"), 5000);
}

async function request(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed");
  return data;
}

function formatMoney(value) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(value);
}

function renderDashboard(data) {
  state.dashboard = data;
  const { machines, summary, schedule } = data;
  $("#current-date").textContent = new Date(data.generated_at).toLocaleDateString("en-US", {
    weekday: "long", month: "long", day: "2-digit", year: "numeric",
  }).toUpperCase();
  $("#fleet-size").textContent = summary.fleet_size;
  $("#nav-count").textContent = String(summary.fleet_size).padStart(2, "0");
  $("#monitored-foot").textContent = `${summary.fleet_size} assets reporting telemetry`;
  $("#at-risk").textContent = summary.high_risk + summary.medium_risk;
  $("#risk-foot").textContent = `${summary.high_risk} high · ${summary.medium_risk} moderate priority`;
  $("#savings").textContent = formatMoney(summary.estimated_savings);
  $("#downtime-cost").value = summary.downtime_cost_per_hour;
  const averageRisk = machines.length ? machines.reduce((total, machine) => total + machine.risk_72h, 0) / machines.length : 0;
  $("#fleet-health").innerHTML = `${Math.round(100 - averageRisk)}<small>%</small>`;
  $("#fleet-count").textContent = `Showing ${machines.length} of ${machines.length} fleet assets`;
  renderFleet();
  renderSchedule(schedule);
  renderChart(machines);
}

function renderFleet() {
  if (!state.dashboard) return;
  const query = $("#fleet-search").value.trim().toLowerCase();
  const filter = $("#risk-filter").value;
  const machines = state.dashboard.machines.filter((machine) => {
    const matchesQuery = `${machine.name} ${machine.id} ${machine.location}`.toLowerCase().includes(query);
    return matchesQuery && (filter === "all" || machine.level === filter);
  });
  $("#fleet-body").innerHTML = machines.length ? machines.map((machine, index) => {
    const status = machine.level.toLowerCase();
    const telemetry = (value, max, unit) => {
      const percent = Math.min(100, Math.round(value / max * 100));
      const tone = percent > 75 ? "critical" : percent > 55 ? "warn" : "";
      return `<div class="telemetry"><span>${Number(value).toFixed(1)}${unit}</span><span class="mini-bar"><i class="${tone}" style="width:${percent}%"></i></span></div>`;
    };
    return `<tr>
      <td><div class="machine-cell"><span class="machine-icon">${index % 2 ? "◈" : "⚙"}</span><span><span class="machine-name">${escapeHtml(machine.name)}</span><span class="machine-id">${escapeHtml(machine.id)}</span></span></div></td>
      <td>${escapeHtml(machine.location)}</td>
      <td>${telemetry(machine.temperature, 120, "°")}</td>
      <td>${telemetry(machine.vibration, 14, "")}</td>
      <td>${telemetry(machine.pressure, 12, "")}</td>
      <td><div class="risk-cell"><span class="risk-number">${machine.risk_72h}%</span><span class="risk-meter"><i class="${status}" style="width:${machine.risk_72h}%"></i></span><span class="risk-horizon">72h</span></div></td>
      <td><span class="badge ${machine.level}">${machine.level === "Low" ? "Healthy" : machine.level === "Medium" ? "Moderate" : "High risk"}</span></td>
      <td><button class="row-more" type="button" aria-label="Explain risk for ${escapeHtml(machine.name)}" data-question="Explain the risk for ${escapeHtml(machine.id)}">···</button></td>
    </tr>`;
  }).join("") : '<tr><td colspan="8" class="loading-cell">No machines match your filters.</td></tr>';
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function renderChart(machines) {
  const canvas = $("#risk-chart");
  if (typeof Chart === "undefined") {
    const context = canvas.getContext("2d");
    const ratio = window.devicePixelRatio || 1;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    context.scale(ratio, ratio);
    const left = 30;
    const right = 8;
    const top = 8;
    const bottom = 21;
    const chartWidth = width - left - right;
    const chartHeight = height - top - bottom;
    context.font = "8px DM Sans, sans-serif";
    context.textAlign = "right";
    context.textBaseline = "middle";
    for (let tick = 0; tick <= 100; tick += 25) {
      const y = top + chartHeight * (1 - tick / 100);
      context.strokeStyle = "rgba(117, 139, 161, .16)";
      context.beginPath();
      context.moveTo(left, y);
      context.lineTo(width - right, y);
      context.stroke();
      context.fillStyle = "#718398";
      context.fillText(`${tick}%`, left - 5, y);
    }
    const points = machines.map((machine, index) => ({
      x: left + (machines.length > 1 ? chartWidth * index / (machines.length - 1) : chartWidth / 2),
      y: top + chartHeight * (1 - machine.risk_72h / 100),
      machine,
      color: machine.level === "High" ? "#ff747a" : machine.level === "Medium" ? "#ffb45e" : "#48d8c3",
    }));
    if (points.length) {
      const baseline = top + chartHeight;
      const fill = context.createLinearGradient(0, top, 0, baseline);
      fill.addColorStop(0, "rgba(69, 208, 190, .20)");
      fill.addColorStop(1, "rgba(69, 208, 190, 0)");
      context.beginPath();
      context.moveTo(points[0].x, baseline);
      points.forEach((point) => context.lineTo(point.x, point.y));
      context.lineTo(points[points.length - 1].x, baseline);
      context.closePath();
      context.fillStyle = fill;
      context.fill();
      context.beginPath();
      points.forEach((point, index) => {
        if (index === 0) context.moveTo(point.x, point.y);
        else context.lineTo(point.x, point.y);
      });
      context.strokeStyle = "#46d5c1";
      context.lineWidth = 2;
      context.stroke();
      points.forEach((point) => {
        context.beginPath();
        context.arc(point.x, point.y, 3.5, 0, Math.PI * 2);
        context.fillStyle = point.color;
        context.fill();
      });
      context.textAlign = "center";
      context.textBaseline = "top";
      context.fillStyle = "#8293a5";
      points.forEach((point) => context.fillText(point.machine.id, point.x, baseline + 6));
    }
    return;
  }
  const context = canvas.getContext("2d");
  const gradient = context.createLinearGradient(0, 0, 0, 170);
  gradient.addColorStop(0, "rgba(69, 208, 190, .20)");
  gradient.addColorStop(1, "rgba(69, 208, 190, 0)");
  const pointColors = machines.map((machine) => machine.level === "High" ? "#ff747a" : machine.level === "Medium" ? "#ffb45e" : "#48d8c3");
  if (state.chart) state.chart.destroy();
  state.chart = new Chart(canvas, {
    type: "line",
    data: {
      labels: machines.map((machine) => machine.id),
      datasets: [{
        data: machines.map((machine) => machine.risk_72h),
        borderColor: "#46d5c1",
        backgroundColor: gradient,
        pointBackgroundColor: pointColors,
        pointBorderColor: "#102130",
        pointBorderWidth: 2,
        pointRadius: 4,
        pointHoverRadius: 6,
        borderWidth: 2,
        tension: 0.38,
        fill: true,
      }],
    },
    options: {
      maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (context) => ` ${context.parsed.y}% 72h failure risk` } } },
      scales: {
        x: { grid: { display: false }, ticks: { color: "#8293a5", font: { size: 8 } }, border: { color: "#26384b" } },
        y: { min: 0, max: 100, ticks: { color: "#718398", stepSize: 25, font: { size: 8 }, callback: (value) => `${value}%` }, grid: { color: "rgba(117, 139, 161, .12)" }, border: { display: false } },
      },
    },
  });
}

function renderSchedule(schedule) {
  const container = $("#schedule-list");
  if (!schedule.length) {
    container.innerHTML = '<p class="loading-cell">No inspections needed. The fleet is within its healthy operating range.</p>';
    return;
  }
  container.innerHTML = schedule.slice(0, 3).map((item) => {
    const date = new Date(item.start);
    return `<div class="schedule-item">
      <span class="schedule-date">${date.toLocaleString("en-US", { month: "short", timeZone: "UTC" }).toUpperCase()}<strong>${date.toLocaleString("en-US", { day: "2-digit", timeZone: "UTC" })}</strong></span>
      <span><strong>${escapeHtml(item.machine_name)}</strong><small>${escapeHtml(item.task)} · ${date.toLocaleString("en-US", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "UTC" })} UTC</small></span>
      <span class="schedule-tech">${escapeHtml(item.technician)}</span>
      <span class="schedule-risk">${item.risk}% risk</span>
    </div>`;
  }).join("");
}

function appendMessage(text, kind) {
  const container = $("#chat-content");
  const message = document.createElement("div");
  message.className = kind === "user" ? "user-message" : "assistant-message assistant-reply";
  if (kind === "assistant") {
    const icon = document.createElement("span");
    icon.className = "mini-spark";
    icon.textContent = "✦";
    message.append(icon);
  }
  const paragraph = document.createElement("p");
  paragraph.textContent = text;
  message.append(paragraph);
  container.append(message);
  container.scrollTop = container.scrollHeight;
}

async function askCopilot(question) {
  appendMessage(question, "user");
  try {
    const result = await request("/api/assistant", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: question }),
    });
    appendMessage(result.answer, "assistant");
  } catch (error) {
    appendMessage(error.message, "assistant");
  }
}

$("#fleet-search").addEventListener("input", renderFleet);
$("#risk-filter").addEventListener("change", renderFleet);
$("#file-input").addEventListener("change", async (event) => {
  const [file] = event.target.files;
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  try {
    const data = await request("/api/import", { method: "POST", body: form });
    renderDashboard(data);
    showNotice(data.message);
  } catch (error) {
    showNotice(error.message, "error");
  }
  event.target.value = "";
});
$("#settings-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const data = await request("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ downtime_cost_per_hour: $("#downtime-cost").value }),
    });
    renderDashboard(data);
    showNotice("Downtime cost model updated.");
  } catch (error) {
    showNotice(error.message, "error");
  }
});
$("#assistant-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = $("#assistant-input");
  const question = input.value.trim();
  if (question) {
    input.value = "";
    askCopilot(question);
  }
});
document.addEventListener("click", (event) => {
  const trigger = event.target.closest("[data-question]");
  if (trigger) askCopilot(trigger.dataset.question);
});

request("/api/dashboard").then(renderDashboard).catch((error) => showNotice(error.message, "error"));
