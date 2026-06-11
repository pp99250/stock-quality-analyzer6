"""
SEC helpers for retained earnings and share repurchase add-ons.

AI EDITING GUIDE:
- If ticker-to-CIK lookup fails, inspect load_ticker_cik_map().
- If retained earnings fails, check SEC_RETAINED_EARNINGS_TAGS in config.py.
- If share repurchase fails, check SEC_BUYBACK_TAGS in config.py.
"""

import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import requests

from .config import (
    SEC_BUYBACK_TAGS,
    SEC_COMPANYFACTS_URL,
    SEC_HEADERS,
    SEC_RETAINED_EARNINGS_TAGS,
    SEC_TICKER_CIK_URL,
)

_SEC_TICKER_MAP_CACHE: Optional[Dict[str, str]] = None
_SEC_TICKER_MAP_CACHE_TIME: Optional[float] = None
_SEC_COMPANYFACTS_CACHE: Dict[str, dict] = {}
_CACHE_MAX_AGE_SECONDS = 60 * 60 * 6


def parse_date(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d")
    except Exception:
        return None


def sec_get_json(url: str, timeout: int = 25, max_retries: int = 5, base_sleep: float = 0.4):
    last_status = 0
    last_err = ""
    for attempt in range(max_retries):
        try:
            r = requests.get(url, headers=SEC_HEADERS, timeout=timeout)
            last_status = r.status_code
            time.sleep(0.20)

            if r.status_code == 429:
                time.sleep(base_sleep * (2 ** attempt))
                continue

            if not (200 <= r.status_code < 300):
                last_err = (r.text or "")[:400]
                if r.status_code in (403, 500, 502, 503, 504):
                    time.sleep(base_sleep * (2 ** attempt))
                    continue
                return None, r.status_code, last_err

            return r.json(), r.status_code, ""
        except Exception as exc:
            last_err = str(exc)[:400]
            time.sleep(base_sleep * (2 ** attempt))
    return None, last_status, last_err


def load_ticker_cik_map():
    global _SEC_TICKER_MAP_CACHE, _SEC_TICKER_MAP_CACHE_TIME

    now = time.time()
    if _SEC_TICKER_MAP_CACHE is not None and _SEC_TICKER_MAP_CACHE_TIME:
        if now - _SEC_TICKER_MAP_CACHE_TIME < _CACHE_MAX_AGE_SECONDS:
            return _SEC_TICKER_MAP_CACHE, "ticker_map_cache(memory)"

    data, status, err = sec_get_json(SEC_TICKER_CIK_URL, timeout=25)
    if not data:
        _SEC_TICKER_MAP_CACHE = {}
        _SEC_TICKER_MAP_CACHE_TIME = now
        return {}, f"ticker_map_failed status={status} err={err}"

    mapping: Dict[str, str] = {}
    for _, obj in data.items():
        t = str(obj.get("ticker", "")).upper().strip()
        cik = str(obj.get("cik_str", "")).strip()
        if t and cik.isdigit():
            mapping[t] = cik.zfill(10)

    _SEC_TICKER_MAP_CACHE = mapping
    _SEC_TICKER_MAP_CACHE_TIME = now
    return mapping, "ticker_map_ok(fresh)"


def get_companyfacts(ticker: str):
    t = ticker.upper().strip()
    if t in _SEC_COMPANYFACTS_CACHE:
        return _SEC_COMPANYFACTS_CACHE[t], "companyfacts_cache"

    mapping, map_dbg = load_ticker_cik_map()
    cik10 = mapping.get(t)
    if not cik10:
        return None, f"{map_dbg} | CIK_not_found_for={t}"

    url = SEC_COMPANYFACTS_URL.format(cik10=cik10)
    data, status, err = sec_get_json(url, timeout=25)
    if not data:
        return None, f"{map_dbg} | companyfacts_failed status={status} err={err}"

    _SEC_COMPANYFACTS_CACHE[t] = data
    return data, f"{map_dbg} | companyfacts_ok CIK={cik10}"


def extract_fact_series_usd(companyfacts: dict, taxonomy: str, tag: str) -> List[dict]:
    try:
        facts = companyfacts["facts"][taxonomy][tag]["units"]
    except Exception:
        return []
    return list(facts.get("USD", []))


def discrete_quarter_facts(series: List[dict]) -> List[Tuple[datetime, float, str]]:
    out = []
    for f in series:
        val = f.get("val")
        end = parse_date(f.get("end"))
        start = parse_date(f.get("start"))
        if val is None or end is None or start is None:
            continue
        days = (end - start).days
        if 70 <= days <= 120:
            fy = f.get("fy")
            fp = str(f.get("fp", "")).strip().upper()
            label = f.get("frame") or f"FY{fy} {fp} {end.strftime('%Y-%m-%d')}"
            out.append((end, float(val), str(label)))
    out.sort(key=lambda x: x[0])
    return out


def quarters_from_ytd(series: List[dict]) -> List[Tuple[datetime, float, str]]:
    by_fy: Dict[int, Dict[str, Tuple[datetime, float]]] = {}
    for f in series:
        val = f.get("val")
        end = parse_date(f.get("end"))
        start = parse_date(f.get("start"))
        fy = f.get("fy")
        fp = str(f.get("fp", "")).strip().upper()
        if val is None or end is None or start is None or fy is None:
            continue
        days = (end - start).days
        if days <= 120:
            continue
        if fp not in {"Q1", "Q2", "Q3", "Q4", "FY"}:
            continue
        by_fy.setdefault(int(fy), {})[fp] = (end, float(val))

    derived: List[Tuple[datetime, float, str]] = []
    for fy, d in by_fy.items():
        if "Q1" not in d:
            continue
        q1_end, q1_val = d["Q1"]
        derived.append((q1_end, q1_val, f"FY{fy} Q1 (derived)"))
        if "Q2" in d:
            q2_end, q2_ytd = d["Q2"]
            derived.append((q2_end, q2_ytd - q1_val, f"FY{fy} Q2 (derived)"))
        if "Q3" in d and "Q2" in d:
            q3_end, q3_ytd = d["Q3"]
            _, q2_ytd = d["Q2"]
            derived.append((q3_end, q3_ytd - q2_ytd, f"FY{fy} Q3 (derived)"))
        if ("FY" in d or "Q4" in d) and "Q3" in d:
            _, q3_ytd = d["Q3"]
            if "FY" in d:
                fy_end, fy_total = d["FY"]
                derived.append((fy_end, fy_total - q3_ytd, f"FY{fy} Q4 (derived FY-YTDQ3)"))
            elif "Q4" in d:
                q4_end, q4_ytd = d["Q4"]
                derived.append((q4_end, q4_ytd - q3_ytd, f"FY{fy} Q4 (derived)"))

    derived.sort(key=lambda x: x[0])
    return derived


def ttm_quarters(series: List[dict]):
    q = discrete_quarter_facts(series)
    method = "discrete"
    if len(q) < 4:
        q = quarters_from_ytd(series)
        method = "derived_ytd"
    if len(q) < 4:
        return None, [], method
    last4 = q[-4:]
    ttm = sum(v for _, v, _ in last4)
    labels = [lbl for _, _, lbl in last4]
    return ttm, labels, method


def retained_earnings_points(companyfacts: dict):
    for tax, tag in SEC_RETAINED_EARNINGS_TAGS:
        re_series = extract_fact_series_usd(companyfacts, tax, tag)

        pts = []
        for f in re_series:
            end_dt = parse_date(f.get("end"))
            val = f.get("val")
            if end_dt is None or val is None:
                continue
            pts.append((end_dt, float(val), f.get("end"), f.get("form"), f.get("filed"), tax, tag))
        pts.sort(key=lambda x: x[0])

        if pts:
            return pts, tax, tag
    return [], None, None


def buyback_ttm(companyfacts: dict):
    for tax, tag in SEC_BUYBACK_TAGS:
        s = extract_fact_series_usd(companyfacts, tax, tag)
        ttm_val, labels, method = ttm_quarters(s)
        if ttm_val is not None:
            return ttm_val, labels, method, f"{tax}:{tag}"
    return None, [], None, None


def source_check(ticker: str):
    mapping, map_dbg = load_ticker_cik_map()
    cik = mapping.get(ticker.upper().strip())
    if not cik:
        return {"ok": False, "debug": f"{map_dbg} | CIK not found", "cik": None}

    data, dbg = get_companyfacts(ticker)
    return {"ok": data is not None, "debug": dbg, "cik": cik}
