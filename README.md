# Stock Quality Analyzer - Vercel v5

This version serves the frontend directly from `app.py`, so it does not rely on Vercel finding `public/index.html` inside the Python function bundle.

## Required root files/folders

Upload these to the root of your GitHub repository:

- `app.py`
- `vercel.json`
- `requirements.txt`
- `analyzer/`
- `public/` optional but included for readability
- `README.md`
- `AI_FIX_GUIDE.md`

## Test order

1. `/api/health`
2. `/`
3. `/api/source-check?ticker=AAPL`
4. `/api/analyze?ticker=AAPL&debug=true`

If `/api/health` works but `/` shows a JSON message, you are not using v5.
