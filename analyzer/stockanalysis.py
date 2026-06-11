"""
StockAnalysis.com fetching and table parsing.

AI EDITING GUIDE:
- If StockAnalysis blocks requests, check fetch_html().
- If tables parse wrongly, check parse_primary_table().
- If a row cannot be found, update ROW_LABELS in config.py first.
"""

import math
import re
import time
from io import StringIO
from typing import Any, List, Optional, Tuple

import pandas as pd
import requests

from .config import INFO_NA, STOCKANALYSIS_HEADERS, URLS


def sanitize_ticker(ticker: str) -> str:
    t = str(ticker or "").strip().upper().replace('"', "").replace("'", "")
    t = re.sub(r"[^A-Z0-9.\-]", "", t)
    return t


def fetch_html(url: str, timeout: int = 25, sleep_s: float = 0.15) -> str:
    last_err = None
    for attempt in range(3):
        try:
            r = requests.get(url, headers=STOCKANALYSIS_HEADERS, timeout=timeout)
            if r.status_code == 429:
                time.sleep(1.0 + attempt)
                continue
            r.raise_for_status()
            if sleep_s:
                time.sleep(sleep_s)
            return r.text
        except Exception as exc:
            last_err = exc
            time.sleep(0.5 + attempt)
    raise RuntimeError(f"Failed to fetch StockAnalysis URL: {url}. Last error: {last_err}")


def flatten_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [
            " ".join([str(x).strip() for x in tup if str(x).strip() and str(x).strip() != "nan"]).strip()
            for tup in df.columns.values
        ]
    else:
        df.columns = [str(c).strip() for c in df.columns]
    return df


def parse_primary_table(html: str) -> pd.DataFrame:
    try:
        tables = pd.read_html(StringIO(html))
    except Exception as exc:
        raise RuntimeError(f"pandas.read_html could not parse tables: {exc}")

    if not tables:
        raise RuntimeError("No tables found in StockAnalysis HTML.")

    best = None
    best_score = -1
    for t in tables:
        if t is None or t.empty:
            continue
        t2 = flatten_columns(t)

        score = 0
        if t2.shape[1] >= 4:
            score += 2

        first_col = t2.columns[0]
        try:
            if first_col and t2[first_col].astype(str).str.len().mean() > 3:
                score += 2
        except Exception:
            pass

        for c in t2.columns[1:]:
            if re.search(r"(TTM|FY|20\d{2}|Current)", str(c), re.IGNORECASE):
                score += 1

        if score > best_score:
            best = t2
            best_score = score

    if best is None:
        raise RuntimeError("No usable table found in StockAnalysis HTML.")

    return best


def index_by_line_item(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        raise RuntimeError("Cannot index empty table.")

    df = flatten_columns(df)
    first_col = df.columns[0]
    df = df.copy()
    df.rename(columns={first_col: "Line Item"}, inplace=True)

    if "Line Item" not in df.columns:
        df.insert(0, "Line Item", df.iloc[:, 0].astype(str).str.strip())
        df.drop(df.columns[1], axis=1, inplace=True)
    else:
        df["Line Item"] = df["Line Item"].astype(str).str.strip()

    df.set_index("Line Item", inplace=True)
    return df


def fetch_table_by_source(ticker: str, source: str) -> Tuple[pd.DataFrame, str]:
    t = sanitize_ticker(ticker).lower()
    if source not in URLS:
        raise ValueError(f"Invalid source '{source}'. Use income, cashflow, or ratios.")
    url = URLS[source].format(ticker=t)
    html = fetch_html(url)
    raw = parse_primary_table(html)
    return index_by_line_item(raw), url


def fetch_all_tables(ticker: str):
    income_df, income_url = fetch_table_by_source(ticker, "income")
    cash_df, cash_url = fetch_table_by_source(ticker, "cashflow")
    ratios_df, ratios_url = fetch_table_by_source(ticker, "ratios")
    return {
        "income": {"df": income_df, "url": income_url},
        "cashflow": {"df": cash_df, "url": cash_url},
        "ratios": {"df": ratios_df, "url": ratios_url},
    }


def to_number(x: Any) -> Optional[float]:
    if x is None:
        return None
    if isinstance(x, (int, float)) and not (isinstance(x, float) and math.isnan(x)):
        return float(x)

    s = str(x).strip()
    if s in {"", "—", "-", "N/A", "NA", "nan", "None"}:
        return None

    s = s.replace(",", "").strip()

    if s.endswith("%"):
        s = s[:-1].strip()

    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]

    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)([KMBT])", s, flags=re.IGNORECASE)
    if m:
        num_str, suf = m.group(1), m.group(2).upper()
        mult = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}[suf]
        try:
            return float(num_str) * mult
        except ValueError:
            return None

    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
        return None
    return float(s)


def fmt_number(x: Optional[float]) -> str:
    if x is None:
        return INFO_NA
    absx = abs(x)
    if absx >= 1e12:
        return f"{x/1e12:.2f}T"
    if absx >= 1e9:
        return f"{x/1e9:.2f}B"
    if absx >= 1e6:
        return f"{x/1e6:.2f}M"
    if absx >= 1e3:
        return f"{x:,.0f}"
    return f"{x:.4g}"


def extract_year_from_colname(colname: str) -> Optional[int]:
    s = str(colname).strip()
    m4 = re.search(r"(20\d{2})", s)
    if m4:
        return int(m4.group(1))
    m2 = re.search(r"'\s*(\d{2})\b", s)
    if m2:
        return 2000 + int(m2.group(1))
    return None


def find_best_row(df: Optional[pd.DataFrame], candidates: List[str]) -> Optional[str]:
    if df is None:
        return None
    for c in candidates:
        if c in df.index:
            return c
    norm_map = {str(x).strip().lower(): x for x in df.index}
    for c in candidates:
        key = str(c).strip().lower()
        if key in norm_map:
            return norm_map[key]
    return None


def extract_series_statement(
    df: Optional[pd.DataFrame],
    row_label_candidates: List[str],
) -> Tuple[Optional[List[float]], Optional[List[str]]]:
    if df is None:
        return None, None

    label = find_best_row(df, row_label_candidates)
    if label is None:
        return None, None

    row = df.loc[label]
    if isinstance(row, pd.DataFrame):
        row = row.iloc[0]

    cols = list(row.index)
    ttm_col = None
    year_col_pairs = []

    for c in cols:
        c_str = str(c).strip()
        c_up = c_str.upper()
        if c_up == "TTM" or c_up.startswith("TTM"):
            ttm_col = c
            continue
        y = extract_year_from_colname(c_str)
        if y is not None:
            year_col_pairs.append((y, c))

    year_col_pairs.sort(key=lambda x: x[0])

    seen_years = set()
    ordered_year_cols = []
    for y, c in year_col_pairs:
        if y in seen_years:
            continue
        seen_years.add(y)
        ordered_year_cols.append(c)

    ordered_cols = ordered_year_cols + ([ttm_col] if ttm_col is not None else [])

    values = []
    labels = []
    for c in ordered_cols:
        v = to_number(row[c])
        if v is None:
            continue
        values.append(v)
        labels.append(str(c))

    if not values:
        return None, None
    return values, labels


def extract_value_prefer_cols(
    df: Optional[pd.DataFrame],
    row_label_candidates: List[str],
    preferred_cols: Tuple[str, ...],
) -> Optional[Any]:
    if df is None:
        return None

    label = find_best_row(df, row_label_candidates)
    if label is None:
        return None

    row = df.loc[label]
    if isinstance(row, pd.DataFrame):
        row = row.iloc[0]

    for pref in preferred_cols:
        pref_low = pref.strip().lower()
        for c in row.index:
            c_low = str(c).strip().lower()
            if c_low == pref_low or c_low.startswith(pref_low):
                return row[c]

    for c in row.index:
        if pd.notna(row[c]):
            return row[c]
    return None


def table_diagnostic(df: pd.DataFrame):
    return {
        "columns": [str(c) for c in df.columns],
        "row_count": int(df.shape[0]),
        "column_count": int(df.shape[1]),
        "sample_rows": [str(x) for x in list(df.index[:50])],
    }


def table_to_records(df: pd.DataFrame, max_rows: int = 80):
    out = df.reset_index()
    out = out.head(max_rows)
    return out.where(pd.notnull(out), None).to_dict(orient="records")
