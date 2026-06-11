const tickerInput = document.getElementById("tickerInput");
const analyzeBtn = document.getElementById("analyzeBtn");
const sourceCheckBtn = document.getElementById("sourceCheckBtn");
const messageBox = document.getElementById("messageBox");
const apiStatus = document.getElementById("apiStatus");
const totalScore = document.getElementById("totalScore");
const scoreHint = document.getElementById("scoreHint");
const metricCards = document.getElementById("metricCards");
const resultsHead = document.getElementById("resultsHead");
const resultsBody = document.getElementById("resultsBody");
const copyBtn = document.getElementById("copyBtn");
const debugOutput = document.getElementById("debugOutput");

let lastResult = null;

function cleanTicker(value) {
  return String(value || "").trim().replaceAll('"', "").replaceAll("'", "").toUpperCase();
}

function setMessage(text, type = "info") {
  if (!text) {
    messageBox.className = "message hidden";
    messageBox.textContent = "";
    return;
  }
  messageBox.className = `message ${type}`;
  messageBox.textContent = text;
}

async function fetchJson(path) {
  const res = await fetch(path);
  const text = await res.text();

  let data;
  try {
    data = JSON.parse(text);
  } catch (err) {
    throw new Error(`Expected JSON but received non-JSON response. HTTP ${res.status}. Body preview: ${text.slice(0, 300)}`);
  }

  if (!res.ok || data.ok === false) {
    throw new Error(data.message || data.error || `HTTP ${res.status}`);
  }

  return data;
}

function scoreClass(score) {
  if (score === "" || score === null || score === undefined) return "na";
  const n = Number(score);
  if (Number.isNaN(n)) return "na";
  if (n >= 2) return "good";
  if (n === 1) return "warn";
  return "bad";
}

function renderCards(rows) {
  const display = rows.filter(r => r.Metric !== "TOTAL SCORE").slice(0, 12);
  metricCards.innerHTML = display.map(row => {
    const cls = scoreClass(row.Score);
    const category = row.Category || "N/A";
    return `
      <article class="metric-card">
        <div class="metric-name">${escapeHtml(row.Metric)}</div>
        <div class="metric-value">${escapeHtml(row.Value || "—")}</div>
        <span class="badge ${cls}">Score: ${escapeHtml(String(row.Score === "" ? "N/A" : row.Score))} · ${escapeHtml(category)}</span>
      </article>
    `;
  }).join("");
}

function renderTable(rows) {
  const columns = ["Metric", "Value", "Category", "Score", "Rule/Notes", "Source Link"];
  resultsHead.innerHTML = `<tr>${columns.map(c => `<th>${escapeHtml(c)}</th>`).join("")}</tr>`;
  resultsBody.innerHTML = rows.map(row => {
    return `
      <tr>
        ${columns.map(col => {
          const value = row[col] ?? "";
          if (col === "Source Link" && value) {
            return `<td><a href="${escapeAttr(value)}" target="_blank" rel="noreferrer">Open source</a></td>`;
          }
          if (col === "Score") {
            return `<td><span class="badge ${scoreClass(value)}">${escapeHtml(String(value))}</span></td>`;
          }
          return `<td>${escapeHtml(String(value))}</td>`;
        }).join("")}
      </tr>
    `;
  }).join("");
}

function renderResult(data) {
  lastResult = data;
  const rows = data.rows || [];
  const total = data.total_score ?? "—";
  const max = data.max_score_estimate ?? "—";
  totalScore.textContent = `${total} / ${max}`;
  scoreHint.textContent = `${data.ticker} · ${new Date().toLocaleString()}`;
  renderCards(rows);
  renderTable(rows);
  debugOutput.textContent = JSON.stringify(data, null, 2);

  const t = encodeURIComponent(data.ticker || cleanTicker(tickerInput.value));
  document.getElementById("sourceLink").href = `/api/source-check?ticker=${t}`;
  document.getElementById("rawIncomeLink").href = `/api/raw-table?ticker=${t}&source=income`;
  document.getElementById("debugAnalyzeLink").href = `/api/analyze?ticker=${t}&debug=true`;
}

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function escapeAttr(str) {
  return escapeHtml(str);
}

async function analyze() {
  const ticker = cleanTicker(tickerInput.value);
  if (!ticker) {
    setMessage("Please enter a ticker, e.g. AAPL.", "error");
    return;
  }

  tickerInput.value = ticker;
  analyzeBtn.disabled = true;
  analyzeBtn.textContent = "Analyzing…";
  setMessage("Fetching StockAnalysis and SEC data. This may take a few seconds.", "info");

  try {
    const data = await fetchJson(`/api/analyze?ticker=${encodeURIComponent(ticker)}`);
    renderResult(data);
    setMessage("");
  } catch (err) {
    setMessage(`Analysis failed: ${err.message}\n\nNext step: open /api/source-check?ticker=${ticker} and paste the output into AI.`, "error");
    debugOutput.textContent = String(err.stack || err.message || err);
  } finally {
    analyzeBtn.disabled = false;
    analyzeBtn.textContent = "Analyze";
  }
}

async function runSourceCheck() {
  const ticker = cleanTicker(tickerInput.value || "AAPL");
  sourceCheckBtn.disabled = true;
  sourceCheckBtn.textContent = "Checking…";
  setMessage("Running source check…", "info");

  try {
    const data = await fetchJson(`/api/source-check?ticker=${encodeURIComponent(ticker)}`);
    debugOutput.textContent = JSON.stringify(data, null, 2);
    setMessage("Source check completed. Open the Debug panel below to view the full output.", data.ok ? "info" : "error");
  } catch (err) {
    setMessage(`Source check failed: ${err.message}`, "error");
    debugOutput.textContent = String(err.stack || err.message || err);
  } finally {
    sourceCheckBtn.disabled = false;
    sourceCheckBtn.textContent = "Run source check";
  }
}

async function checkApi() {
  document.getElementById("healthLink").href = "/api/health";
  try {
    const data = await fetchJson("/api/health");
    apiStatus.textContent = "API online";
    apiStatus.style.color = "#137333";
    debugOutput.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    apiStatus.textContent = "API issue";
    apiStatus.style.color = "#b42318";
    setMessage(`API health check failed: ${err.message}`, "error");
  }
}

analyzeBtn.addEventListener("click", analyze);
tickerInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") analyze();
});
sourceCheckBtn.addEventListener("click", runSourceCheck);

document.querySelectorAll("[data-ticker]").forEach(btn => {
  btn.addEventListener("click", () => {
    tickerInput.value = btn.dataset.ticker;
    analyze();
  });
});

copyBtn.addEventListener("click", async () => {
  if (!lastResult) {
    setMessage("No result to copy yet.", "error");
    return;
  }
  const lines = [
    `Stock Quality Analyzer - ${lastResult.ticker}`,
    `Total Score: ${lastResult.total_score} / ${lastResult.max_score_estimate}`,
    "",
    ...(lastResult.rows || []).map(r => `${r.Metric}: ${r.Value} | ${r.Category} | Score ${r.Score}`)
  ];
  await navigator.clipboard.writeText(lines.join("\n"));
  setMessage("Summary copied.", "info");
});

checkApi();
