"""
Vercel FastAPI entrypoint.

Routes:
/api/health
/api/source-check?ticker=AAPL
/api/raw-table?ticker=AAPL&source=income
/api/analyze?ticker=AAPL&debug=true

Also defines non-/api aliases so local testing works even if a platform strips the /api prefix.
"""

from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from analyzer.core import analyze_ticker
from analyzer.sec import source_check as sec_source_check
from analyzer.stockanalysis import fetch_table_by_source, sanitize_ticker, table_diagnostic, table_to_records

app = FastAPI(title="Stock Quality Analyzer", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _error_response(exc: Exception, status_code: int = 500):
    return JSONResponse(
        status_code=status_code,
        content={
            "ok": False,
            "error_type": exc.__class__.__name__,
            "message": str(exc),
            "hint": "Open /api/source-check?ticker=AAPL and paste the output into AI if you need help fixing this.",
        },
    )


async def health_handler():
    return {
        "ok": True,
        "message": "API is working",
        "service": "Stock Quality Analyzer",
    }


async def analyze_handler(ticker: str = Query(..., description="Ticker e.g. AAPL"), debug: bool = False):
    try:
        result = analyze_ticker(ticker)
        if not debug:
            # Keep debug available in backend, but hide from normal UI calls.
            result["rows"] = [
                {k: v for k, v in row.items() if k != "Debug"}
                for row in result["rows"]
            ]
        return result
    except Exception as exc:
        return _error_response(exc)


async def source_check_handler(ticker: str = Query("AAPL", description="Ticker e.g. AAPL")):
    clean = sanitize_ticker(ticker)
    out = {"ok": True, "ticker": clean, "stockanalysis": {}, "sec": {}}

    for source in ["income", "cashflow", "ratios"]:
        try:
            df, url = fetch_table_by_source(clean, source)
            diag = table_diagnostic(df)
            out["stockanalysis"][source] = {
                "ok": True,
                "url": url,
                **diag,
            }
        except Exception as exc:
            out["ok"] = False
            out["stockanalysis"][source] = {
                "ok": False,
                "error_type": exc.__class__.__name__,
                "message": str(exc),
            }

    try:
        out["sec"] = sec_source_check(clean)
        if not out["sec"].get("ok"):
            out["ok"] = False
    except Exception as exc:
        out["ok"] = False
        out["sec"] = {
            "ok": False,
            "error_type": exc.__class__.__name__,
            "message": str(exc),
        }

    return out


async def raw_table_handler(
    ticker: str = Query("AAPL", description="Ticker e.g. AAPL"),
    source: str = Query("income", description="income, cashflow, or ratios"),
):
    try:
        clean = sanitize_ticker(ticker)
        df, url = fetch_table_by_source(clean, source)
        return {
            "ok": True,
            "ticker": clean,
            "source": source,
            "url": url,
            "diagnostic": table_diagnostic(df),
            "records": table_to_records(df, max_rows=120),
        }
    except Exception as exc:
        return _error_response(exc)


# /api routes for Vercel.
app.get("/api/health")(health_handler)
app.get("/api/analyze")(analyze_handler)
app.get("/api/source-check")(source_check_handler)
app.get("/api/raw-table")(raw_table_handler)

# Aliases for local testing or hosts that strip the /api prefix.
app.get("/health")(health_handler)
app.get("/analyze")(analyze_handler)
app.get("/source-check")(source_check_handler)
app.get("/raw-table")(raw_table_handler)

# Embedded frontend fallback.
# This avoids Vercel packaging/routing issues where the Python function can run but public/index.html is unavailable inside the function bundle.
# The public/ folder is still included for readability, but app.py can serve the UI even if public/ is missing.
EMBEDDED_INDEX_HTML = '<!doctype html>\n<html lang="en">\n<head>\n  <meta charset="utf-8" />\n  <meta name="viewport" content="width=device-width, initial-scale=1" />\n  <title>Stock Quality Analyzer</title>\n  <link rel="stylesheet" href="/styles.css" />\n</head>\n<body>\n  <main class="app-shell">\n    <section class="hero">\n      <div>\n        <p class="eyebrow">StockAnalysis + SEC scoring model</p>\n        <h1>Stock Quality Analyzer</h1>\n        <p class="subtitle">A cleaner web version of your original Python stock analysis script.</p>\n      </div>\n      <div class="status-pill" id="apiStatus">Checking API…</div>\n    </section>\n\n    <section class="search-card">\n      <div class="input-row">\n        <label for="tickerInput">Ticker</label>\n        <div class="search-box">\n          <input id="tickerInput" type="text" value="AAPL" placeholder="AAPL, TSLA, MSFT…" autocomplete="off" />\n          <button id="analyzeBtn">Analyze</button>\n        </div>\n      </div>\n      <div class="quick-actions">\n        <button class="ghost" data-ticker="AAPL">AAPL</button>\n        <button class="ghost" data-ticker="MSFT">MSFT</button>\n        <button class="ghost" data-ticker="TSLA">TSLA</button>\n        <button class="ghost" data-ticker="META">META</button>\n        <button class="ghost" id="sourceCheckBtn">Run source check</button>\n      </div>\n    </section>\n\n    <section id="messageBox" class="message hidden"></section>\n\n    <section class="score-grid">\n      <div class="score-card">\n        <p>Total Score</p>\n        <h2 id="totalScore">—</h2>\n        <span id="scoreHint">Run an analysis to begin</span>\n      </div>\n      <div class="mini-card">\n        <p>Source</p>\n        <h3>StockAnalysis</h3>\n        <span>Income, Cash Flow, Ratios</span>\n      </div>\n      <div class="mini-card">\n        <p>Add-ons</p>\n        <h3>SEC</h3>\n        <span>Retained earnings, buybacks</span>\n      </div>\n    </section>\n\n    <section id="metricCards" class="metric-cards"></section>\n\n    <section class="table-card">\n      <div class="table-header">\n        <div>\n          <h2>Scoring Table</h2>\n          <p>Same output structure as your original notebook.</p>\n        </div>\n        <button class="ghost" id="copyBtn">Copy summary</button>\n      </div>\n      <div class="table-wrap">\n        <table>\n          <thead id="resultsHead"></thead>\n          <tbody id="resultsBody">\n            <tr><td class="empty" colspan="6">No results yet.</td></tr>\n          </tbody>\n        </table>\n      </div>\n    </section>\n\n    <details class="debug-panel">\n      <summary>Debug / AI fixing tools</summary>\n      <p>Use these when something breaks. Paste the output into AI and ask which file to edit.</p>\n      <div class="debug-links">\n        <a id="healthLink" target="_blank" rel="noreferrer">/api/health</a>\n        <a id="sourceLink" target="_blank" rel="noreferrer">/api/source-check?ticker=AAPL</a>\n        <a id="rawIncomeLink" target="_blank" rel="noreferrer">/api/raw-table?ticker=AAPL&source=income</a>\n        <a id="debugAnalyzeLink" target="_blank" rel="noreferrer">/api/analyze?ticker=AAPL&debug=true</a>\n      </div>\n      <pre id="debugOutput">Debug output will appear here.</pre>\n    </details>\n  </main>\n\n  <script src="/app.js"></script>\n</body>\n</html>\n'
EMBEDDED_STYLES_CSS = ':root {\n  --bg: #f5f7fb;\n  --card: #ffffff;\n  --text: #14213d;\n  --muted: #6b7280;\n  --line: #e5e7eb;\n  --accent: #1f4fff;\n  --accent-dark: #173bcc;\n  --good-bg: #eaf8ef;\n  --good-text: #137333;\n  --warn-bg: #fff7e6;\n  --warn-text: #9a5b00;\n  --bad-bg: #fdecec;\n  --bad-text: #b42318;\n  --shadow: 0 18px 45px rgba(20, 33, 61, 0.08);\n}\n\n* { box-sizing: border-box; }\n\nbody {\n  margin: 0;\n  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;\n  background: radial-gradient(circle at top left, rgba(31, 79, 255, 0.12), transparent 34rem), var(--bg);\n  color: var(--text);\n}\n\n.app-shell {\n  width: min(1180px, calc(100% - 32px));\n  margin: 0 auto;\n  padding: 40px 0;\n}\n\n.hero {\n  display: flex;\n  justify-content: space-between;\n  gap: 24px;\n  align-items: flex-start;\n  margin-bottom: 24px;\n}\n\n.eyebrow {\n  margin: 0 0 8px;\n  color: var(--accent);\n  font-weight: 700;\n  letter-spacing: .08em;\n  text-transform: uppercase;\n  font-size: 12px;\n}\n\nh1 {\n  margin: 0;\n  font-size: clamp(32px, 5vw, 56px);\n  letter-spacing: -0.05em;\n  line-height: 0.95;\n}\n\n.subtitle {\n  margin: 14px 0 0;\n  color: var(--muted);\n  font-size: 17px;\n}\n\n.status-pill {\n  padding: 10px 14px;\n  border-radius: 999px;\n  background: var(--card);\n  box-shadow: var(--shadow);\n  color: var(--muted);\n  font-size: 14px;\n  white-space: nowrap;\n}\n\n.search-card, .score-card, .mini-card, .table-card, .debug-panel {\n  background: rgba(255, 255, 255, 0.92);\n  border: 1px solid rgba(229, 231, 235, 0.8);\n  border-radius: 24px;\n  box-shadow: var(--shadow);\n}\n\n.search-card {\n  padding: 22px;\n  margin-bottom: 18px;\n}\n\nlabel {\n  display: block;\n  font-weight: 750;\n  margin-bottom: 10px;\n}\n\n.search-box {\n  display: flex;\n  gap: 10px;\n}\n\ninput {\n  flex: 1;\n  border: 1px solid var(--line);\n  border-radius: 16px;\n  padding: 16px 18px;\n  font-size: 18px;\n  color: var(--text);\n  background: #fff;\n  outline: none;\n  text-transform: uppercase;\n}\n\ninput:focus {\n  border-color: var(--accent);\n  box-shadow: 0 0 0 4px rgba(31, 79, 255, 0.11);\n}\n\nbutton {\n  border: 0;\n  border-radius: 16px;\n  padding: 0 22px;\n  background: var(--accent);\n  color: #fff;\n  font-weight: 800;\n  font-size: 15px;\n  cursor: pointer;\n  transition: transform .08s ease, background .15s ease, opacity .15s ease;\n}\n\nbutton:hover { background: var(--accent-dark); }\nbutton:active { transform: translateY(1px); }\nbutton:disabled { opacity: .6; cursor: not-allowed; }\n\n.quick-actions {\n  display: flex;\n  flex-wrap: wrap;\n  gap: 8px;\n  margin-top: 14px;\n}\n\nbutton.ghost {\n  background: #eef2ff;\n  color: var(--accent-dark);\n  padding: 10px 14px;\n  border-radius: 999px;\n}\n\nbutton.ghost:hover { background: #e0e7ff; }\n\n.message {\n  padding: 14px 16px;\n  border-radius: 18px;\n  margin-bottom: 18px;\n  white-space: pre-wrap;\n}\n\n.message.error { background: var(--bad-bg); color: var(--bad-text); border: 1px solid rgba(180, 35, 24, .18); }\n.message.info { background: #eef4ff; color: #143c9e; border: 1px solid rgba(20, 60, 158, .12); }\n.hidden { display: none; }\n\n.score-grid {\n  display: grid;\n  grid-template-columns: 1.4fr 1fr 1fr;\n  gap: 16px;\n  margin-bottom: 18px;\n}\n\n.score-card, .mini-card { padding: 22px; }\n\n.score-card p, .mini-card p {\n  margin: 0 0 8px;\n  color: var(--muted);\n  font-weight: 700;\n  font-size: 13px;\n  text-transform: uppercase;\n  letter-spacing: .06em;\n}\n\n.score-card h2 {\n  margin: 0;\n  font-size: 48px;\n  letter-spacing: -0.05em;\n}\n\n.score-card span, .mini-card span { display: block; margin-top: 6px; color: var(--muted); font-size: 14px; }\n.mini-card h3 { margin: 0; font-size: 24px; letter-spacing: -0.03em; }\n\n.metric-cards {\n  display: grid;\n  grid-template-columns: repeat(4, 1fr);\n  gap: 14px;\n  margin-bottom: 18px;\n}\n\n.metric-card {\n  padding: 18px;\n  background: var(--card);\n  border: 1px solid var(--line);\n  border-radius: 20px;\n  box-shadow: 0 12px 30px rgba(20, 33, 61, 0.05);\n}\n\n.metric-card .metric-name { font-weight: 800; margin-bottom: 8px; }\n.metric-card .metric-value { font-size: 22px; font-weight: 850; margin-bottom: 10px; letter-spacing: -0.03em; }\n\n.badge {\n  display: inline-flex;\n  align-items: center;\n  gap: 6px;\n  padding: 6px 10px;\n  border-radius: 999px;\n  font-size: 12px;\n  font-weight: 800;\n}\n\n.badge.good { background: var(--good-bg); color: var(--good-text); }\n.badge.warn { background: var(--warn-bg); color: var(--warn-text); }\n.badge.bad { background: var(--bad-bg); color: var(--bad-text); }\n.badge.na { background: #f3f4f6; color: var(--muted); }\n\n.table-card { padding: 0; overflow: hidden; margin-bottom: 18px; }\n.table-header { display: flex; justify-content: space-between; gap: 16px; align-items: center; padding: 22px; border-bottom: 1px solid var(--line); }\n.table-header h2 { margin: 0; letter-spacing: -0.03em; }\n.table-header p { margin: 6px 0 0; color: var(--muted); }\n.table-wrap { overflow-x: auto; }\n\ntable { border-collapse: collapse; width: 100%; min-width: 920px; font-size: 14px; }\nth, td { padding: 14px 16px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }\nth { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .06em; background: #fafafa; }\ntbody tr:hover { background: #fafcff; }\ntd.empty { text-align: center; color: var(--muted); padding: 30px; }\n\na { color: var(--accent); font-weight: 700; text-decoration: none; }\na:hover { text-decoration: underline; }\n\n.debug-panel { padding: 18px 22px; }\n.debug-panel summary { cursor: pointer; font-weight: 850; }\n.debug-panel p { color: var(--muted); }\n.debug-links { display: flex; flex-wrap: wrap; gap: 10px; margin: 14px 0; }\n.debug-links a { background: #eef2ff; border-radius: 999px; padding: 8px 12px; }\npre { margin: 0; background: #0b1020; color: #dbeafe; padding: 16px; border-radius: 16px; overflow: auto; max-height: 360px; font-size: 12px; }\n\n@media (max-width: 900px) {\n  .hero, .table-header { flex-direction: column; align-items: stretch; }\n  .score-grid { grid-template-columns: 1fr; }\n  .metric-cards { grid-template-columns: 1fr 1fr; }\n}\n\n@media (max-width: 600px) {\n  .app-shell { width: min(100% - 20px, 1180px); padding: 24px 0; }\n  .search-box { flex-direction: column; }\n  button { padding: 14px 18px; }\n  .metric-cards { grid-template-columns: 1fr; }\n}\n'
EMBEDDED_APP_JS = 'const tickerInput = document.getElementById("tickerInput");\nconst analyzeBtn = document.getElementById("analyzeBtn");\nconst sourceCheckBtn = document.getElementById("sourceCheckBtn");\nconst messageBox = document.getElementById("messageBox");\nconst apiStatus = document.getElementById("apiStatus");\nconst totalScore = document.getElementById("totalScore");\nconst scoreHint = document.getElementById("scoreHint");\nconst metricCards = document.getElementById("metricCards");\nconst resultsHead = document.getElementById("resultsHead");\nconst resultsBody = document.getElementById("resultsBody");\nconst copyBtn = document.getElementById("copyBtn");\nconst debugOutput = document.getElementById("debugOutput");\n\nlet lastResult = null;\n\nfunction cleanTicker(value) {\n  return String(value || "").trim().replaceAll(\'"\', "").replaceAll("\'", "").toUpperCase();\n}\n\nfunction setMessage(text, type = "info") {\n  if (!text) {\n    messageBox.className = "message hidden";\n    messageBox.textContent = "";\n    return;\n  }\n  messageBox.className = `message ${type}`;\n  messageBox.textContent = text;\n}\n\nasync function fetchJson(path) {\n  const res = await fetch(path);\n  const text = await res.text();\n\n  let data;\n  try {\n    data = JSON.parse(text);\n  } catch (err) {\n    throw new Error(`Expected JSON but received non-JSON response. HTTP ${res.status}. Body preview: ${text.slice(0, 300)}`);\n  }\n\n  if (!res.ok || data.ok === false) {\n    throw new Error(data.message || data.error || `HTTP ${res.status}`);\n  }\n\n  return data;\n}\n\nfunction scoreClass(score) {\n  if (score === "" || score === null || score === undefined) return "na";\n  const n = Number(score);\n  if (Number.isNaN(n)) return "na";\n  if (n >= 2) return "good";\n  if (n === 1) return "warn";\n  return "bad";\n}\n\nfunction renderCards(rows) {\n  const display = rows.filter(r => r.Metric !== "TOTAL SCORE").slice(0, 12);\n  metricCards.innerHTML = display.map(row => {\n    const cls = scoreClass(row.Score);\n    const category = row.Category || "N/A";\n    return `\n      <article class="metric-card">\n        <div class="metric-name">${escapeHtml(row.Metric)}</div>\n        <div class="metric-value">${escapeHtml(row.Value || "—")}</div>\n        <span class="badge ${cls}">Score: ${escapeHtml(String(row.Score === "" ? "N/A" : row.Score))} · ${escapeHtml(category)}</span>\n      </article>\n    `;\n  }).join("");\n}\n\nfunction renderTable(rows) {\n  const columns = ["Metric", "Value", "Category", "Score", "Rule/Notes", "Source Link"];\n  resultsHead.innerHTML = `<tr>${columns.map(c => `<th>${escapeHtml(c)}</th>`).join("")}</tr>`;\n  resultsBody.innerHTML = rows.map(row => {\n    return `\n      <tr>\n        ${columns.map(col => {\n          const value = row[col] ?? "";\n          if (col === "Source Link" && value) {\n            return `<td><a href="${escapeAttr(value)}" target="_blank" rel="noreferrer">Open source</a></td>`;\n          }\n          if (col === "Score") {\n            return `<td><span class="badge ${scoreClass(value)}">${escapeHtml(String(value))}</span></td>`;\n          }\n          return `<td>${escapeHtml(String(value))}</td>`;\n        }).join("")}\n      </tr>\n    `;\n  }).join("");\n}\n\nfunction renderResult(data) {\n  lastResult = data;\n  const rows = data.rows || [];\n  const total = data.total_score ?? "—";\n  const max = data.max_score_estimate ?? "—";\n  totalScore.textContent = `${total} / ${max}`;\n  scoreHint.textContent = `${data.ticker} · ${new Date().toLocaleString()}`;\n  renderCards(rows);\n  renderTable(rows);\n  debugOutput.textContent = JSON.stringify(data, null, 2);\n\n  const t = encodeURIComponent(data.ticker || cleanTicker(tickerInput.value));\n  document.getElementById("sourceLink").href = `/api/source-check?ticker=${t}`;\n  document.getElementById("rawIncomeLink").href = `/api/raw-table?ticker=${t}&source=income`;\n  document.getElementById("debugAnalyzeLink").href = `/api/analyze?ticker=${t}&debug=true`;\n}\n\nfunction escapeHtml(str) {\n  return String(str)\n    .replaceAll("&", "&amp;")\n    .replaceAll("<", "&lt;")\n    .replaceAll(">", "&gt;")\n    .replaceAll(\'"\', "&quot;")\n    .replaceAll("\'", "&#039;");\n}\n\nfunction escapeAttr(str) {\n  return escapeHtml(str);\n}\n\nasync function analyze() {\n  const ticker = cleanTicker(tickerInput.value);\n  if (!ticker) {\n    setMessage("Please enter a ticker, e.g. AAPL.", "error");\n    return;\n  }\n\n  tickerInput.value = ticker;\n  analyzeBtn.disabled = true;\n  analyzeBtn.textContent = "Analyzing…";\n  setMessage("Fetching StockAnalysis and SEC data. This may take a few seconds.", "info");\n\n  try {\n    const data = await fetchJson(`/api/analyze?ticker=${encodeURIComponent(ticker)}`);\n    renderResult(data);\n    setMessage("");\n  } catch (err) {\n    setMessage(`Analysis failed: ${err.message}\\n\\nNext step: open /api/source-check?ticker=${ticker} and paste the output into AI.`, "error");\n    debugOutput.textContent = String(err.stack || err.message || err);\n  } finally {\n    analyzeBtn.disabled = false;\n    analyzeBtn.textContent = "Analyze";\n  }\n}\n\nasync function runSourceCheck() {\n  const ticker = cleanTicker(tickerInput.value || "AAPL");\n  sourceCheckBtn.disabled = true;\n  sourceCheckBtn.textContent = "Checking…";\n  setMessage("Running source check…", "info");\n\n  try {\n    const data = await fetchJson(`/api/source-check?ticker=${encodeURIComponent(ticker)}`);\n    debugOutput.textContent = JSON.stringify(data, null, 2);\n    setMessage("Source check completed. Open the Debug panel below to view the full output.", data.ok ? "info" : "error");\n  } catch (err) {\n    setMessage(`Source check failed: ${err.message}`, "error");\n    debugOutput.textContent = String(err.stack || err.message || err);\n  } finally {\n    sourceCheckBtn.disabled = false;\n    sourceCheckBtn.textContent = "Run source check";\n  }\n}\n\nasync function checkApi() {\n  document.getElementById("healthLink").href = "/api/health";\n  try {\n    const data = await fetchJson("/api/health");\n    apiStatus.textContent = "API online";\n    apiStatus.style.color = "#137333";\n    debugOutput.textContent = JSON.stringify(data, null, 2);\n  } catch (err) {\n    apiStatus.textContent = "API issue";\n    apiStatus.style.color = "#b42318";\n    setMessage(`API health check failed: ${err.message}`, "error");\n  }\n}\n\nanalyzeBtn.addEventListener("click", analyze);\ntickerInput.addEventListener("keydown", (event) => {\n  if (event.key === "Enter") analyze();\n});\nsourceCheckBtn.addEventListener("click", runSourceCheck);\n\ndocument.querySelectorAll("[data-ticker]").forEach(btn => {\n  btn.addEventListener("click", () => {\n    tickerInput.value = btn.dataset.ticker;\n    analyze();\n  });\n});\n\ncopyBtn.addEventListener("click", async () => {\n  if (!lastResult) {\n    setMessage("No result to copy yet.", "error");\n    return;\n  }\n  const lines = [\n    `Stock Quality Analyzer - ${lastResult.ticker}`,\n    `Total Score: ${lastResult.total_score} / ${lastResult.max_score_estimate}`,\n    "",\n    ...(lastResult.rows || []).map(r => `${r.Metric}: ${r.Value} | ${r.Category} | Score ${r.Score}`)\n  ];\n  await navigator.clipboard.writeText(lines.join("\\n"));\n  setMessage("Summary copied.", "info");\n});\n\ncheckApi();\n'

PUBLIC_DIR = Path(__file__).resolve().parent / "public"

@app.get("/")
async def root():
    # Serve embedded HTML first so the website works even if Vercel does not bundle the public/ folder into the Python function.
    return HTMLResponse(EMBEDDED_INDEX_HTML)


@app.get("/styles.css")
async def styles():
    return Response(EMBEDDED_STYLES_CSS, media_type="text/css")


@app.get("/app.js")
async def app_js():
    return Response(EMBEDDED_APP_JS, media_type="application/javascript")


@app.get("/favicon.ico")
async def favicon():
    return JSONResponse(status_code=204, content=None)

if PUBLIC_DIR.exists():
    app.mount("/assets", StaticFiles(directory=PUBLIC_DIR), name="assets")
