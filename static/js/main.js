function toggleSidebar() {
  const sidebar = document.getElementById("sidebar");
  if (sidebar) sidebar.classList.toggle("open");
}

function jumpToMachine(machineId) {
  if (machineId) {
    window.location.href = `/machine/${encodeURIComponent(machineId)}`;
  }
}

function showToast(msg) {
  const toast = document.getElementById("app-toast");
  if (!toast) return;
  toast.textContent = msg;
  toast.classList.add("show");
  setTimeout(() => toast.classList.remove("show"), 3000);
}

async function reloadSampleData(mode = "jitter") {
  const btn = document.getElementById("reload-sample-btn");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Syncing...";
  }
  try {
    const res = await fetch("/api/sample-data/reload", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode }),
    });
    if (res.ok) window.location.reload();
  } finally {
    if (btn) btn.disabled = false;
  }
}

let demoStreamTimer = null;
function toggleDemoStream(enabled) {
  if (demoStreamTimer) {
    clearInterval(demoStreamTimer);
    demoStreamTimer = null;
  }
  localStorage.setItem("predifix_stream", enabled ? "1" : "0");
  if (enabled) {
    showToast("Simulated demo telemetry stream active (updates every 8s)");
    demoStreamTimer = setInterval(() => reloadSampleData("jitter"), 8000);
  } else {
    showToast("Demo auto-refresh paused");
  }
}

function filterMachines(riskLevel, btnEl) {
  if (btnEl) {
    document.querySelectorAll(".filter-pill").forEach((b) => b.classList.remove("active"));
    btnEl.classList.add("active");
  }
  const query = (document.getElementById("machine-search")?.value || "").toLowerCase().trim();
  const activeRisk = riskLevel || document.querySelector(".filter-pill.active")?.dataset.risk || "ALL";

  document.querySelectorAll("[data-machine-card]").forEach((card) => {
    const risk = card.dataset.risk;
    const text = card.dataset.search.toLowerCase();
    const matchRisk = activeRisk === "ALL" || risk === activeRisk;
    const matchQuery = !query || text.includes(query);
    card.style.display = matchRisk && matchQuery ? "" : "none";
  });
}

async function sendAssistantMessage(customPrompt) {
  const input = document.getElementById("chat-input");
  const box = document.getElementById("chat-box");
  const meta = document.getElementById("chat-meta");
  const message = (customPrompt || (input ? input.value : "")).trim();
  if (!message) return;

  if (box) {
    const u = document.createElement("div");
    u.className = "msg user";
    u.textContent = message;
    box.appendChild(u);

    const b = document.createElement("div");
    b.className = "msg bot";
    b.textContent = "Analysing machine telemetry, predictions & records...";
    box.appendChild(b);
    box.scrollTop = box.scrollHeight;
    if (input && !customPrompt) input.value = "";

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message }),
      });
      const data = await res.json();
      b.textContent = data.answer || data.error || "No response received.";
      if (meta && data.engine) {
        meta.textContent = `Engine: ${data.engine} · ${data.response_time_ms} ms`;
      }
    } catch (err) {
      b.textContent = "Unable to reach the Predifix AI server.";
    }
    box.scrollTop = box.scrollHeight;
    return;
  }

  const output = document.getElementById("chat-answer");
  if (!output) return;
  output.textContent = "Analysing maintenance data...";
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
    });
    const data = await res.json();
    output.textContent = data.answer || data.error || "No response.";
  } catch (err) {
    output.textContent = "Unable to reach the server.";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll('input[type="date"]').forEach((el) => {
    if (!el.value) el.value = new Date().toISOString().slice(0, 10);
  });

  const streamCheckbox = document.getElementById("demo-stream-toggle");
  if (streamCheckbox && localStorage.getItem("predifix_stream") === "1") {
    streamCheckbox.checked = true;
    demoStreamTimer = setInterval(() => reloadSampleData("jitter"), 8000);
  }

  const chatInput = document.getElementById("chat-input");
  if (chatInput) {
    chatInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendAssistantMessage();
      }
    });
  }
});
