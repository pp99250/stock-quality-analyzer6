# AI Fix Guide

Use this file when asking AI to fix the app.

## First diagnostic steps

1. Open `/api/health`
2. Open `/api/source-check?ticker=AAPL`
3. Open `/api/raw-table?ticker=AAPL&source=income`
4. Open `/api/analyze?ticker=AAPL&debug=true`

Copy the error output and paste it into AI.

## Which file to edit

| Problem | File to edit |
|---|---|
| StockAnalysis row name changed | `analyzer/config.py` |
| StockAnalysis table cannot be parsed | `analyzer/stockanalysis.py` |
| SEC ticker-to-CIK lookup fails | `analyzer/sec.py` |
| SEC retained earnings fails | `analyzer/sec.py` or `analyzer/config.py` |
| SEC buybacks fail | `analyzer/sec.py` or `analyzer/config.py` |
| Scoring threshold should change | `analyzer/scoring.py` |
| Output rows are wrong | `analyzer/core.py` |
| Website design should change | `public/styles.css` |
| Button/input/table display bug | `public/app.js` |
| API route bug | `app.py` |

## Prompt to use with AI

```text
I have a Vercel FastAPI stock analyzer.

This endpoint is failing:
[paste URL]

This is the output:
[paste output]

File structure:
app.py
analyzer/core.py
analyzer/stockanalysis.py
analyzer/sec.py
analyzer/scoring.py
analyzer/config.py
public/index.html
public/styles.css
public/app.js

Tell me exactly which file to edit and the exact replacement code.
```

## Common fixes

### If a metric says "Info not available"

First open `/api/raw-table?ticker=AAPL&source=income` or the relevant source. Look at the row names. If the row name changed, add that row name to `ROW_LABELS` in `analyzer/config.py`.

### If source-check returns a StockAnalysis 403/429 error

The host may be blocking automated requests. Paste the full error into AI. The likely file to edit is `analyzer/stockanalysis.py`.

### If source-check returns SEC 403/429 error

Check the SEC user agent in `analyzer/config.py`. SEC expects a descriptive User-Agent with contact details.


## First deployment checks

Before testing the visual website, open these URLs in order:

1. `/api/health` — confirms the FastAPI backend is deployed.
2. `/api/source-check?ticker=AAPL` — confirms StockAnalysis and SEC can be reached.
3. `/api/raw-table?ticker=AAPL&source=income` — confirms StockAnalysis rows are parsed.
4. `/api/analyze?ticker=AAPL&debug=true` — confirms the full scoring model runs.

If `/api/health` fails, check `requirements.txt`, `app.py`, and the Vercel build log.
If `/api/health` works but `/api/source-check` fails, check `analyzer/stockanalysis.py` and `analyzer/sec.py`.
If `/api/source-check` works but `/api/analyze` fails, check `analyzer/core.py` and `analyzer/scoring.py`.
