"""
Main stock analysis engine.

This intentionally keeps the output columns from the original notebook:
Metric, Value, Category, Score, Rule/Notes, Debug, Source Link.
"""

from typing import Any, Dict, List

import pandas as pd

from .config import INFO_NA, ROW_LABELS, SEC_BUYBACK_TAGS, SEC_RETAINED_EARNINGS_TAGS, SEC_SOURCE_LINK
from .scoring import (
    score_debt_to_equity,
    score_dividends,
    score_interest_coverage,
    score_margin,
    score_roe,
    score_shares_repurchase,
    trend_category_and_score,
)
from .sec import buyback_ttm, get_companyfacts, retained_earnings_points
from .stockanalysis import (
    extract_series_statement,
    extract_value_prefer_cols,
    fetch_all_tables,
    fmt_number,
    sanitize_ticker,
    to_number,
)


def _safe_score_sum(rows: List[Dict[str, Any]]) -> int:
    total = 0
    for row in rows:
        try:
            if row.get("Score") != "":
                total += int(float(row.get("Score")))
        except Exception:
            pass
    return total


def analyze_ticker(ticker: str) -> Dict[str, Any]:
    clean_ticker = sanitize_ticker(ticker)
    if not clean_ticker:
        raise ValueError("Please enter a valid ticker, e.g. AAPL.")

    tables = fetch_all_tables(clean_ticker)
    income_df = tables["income"]["df"]
    cash_df = tables["cashflow"]["df"]
    ratios_df = tables["ratios"]["df"]

    links = {
        "Income (TTM)": tables["income"]["url"],
        "Cash Flow (TTM)": tables["cashflow"]["url"],
        "Ratios (Current)": tables["ratios"]["url"],
        "Stock page": f"https://stockanalysis.com/stocks/{clean_ticker.lower()}/",
    }

    rows: List[Dict[str, Any]] = []

    def add_row(metric: str, value: Any, category: Any, score: Any, notes: str, source: str, debug: str = ""):
        rows.append({
            "Metric": metric,
            "Value": value,
            "Category": category,
            "Score": score,
            "Rule/Notes": notes,
            "Debug": debug,
            "Source Link": source,
        })

    trend_specs = [
        ("Revenue", income_df, ROW_LABELS["revenue"], links["Income (TTM)"]),
        ("EPS (Diluted)", income_df, ROW_LABELS["eps"], links["Income (TTM)"]),
        ("Operating Cash Flow", cash_df, ROW_LABELS["operating_cash_flow"], links["Cash Flow (TTM)"]),
        ("Free Cash Flow", cash_df, ROW_LABELS["free_cash_flow"], links["Cash Flow (TTM)"]),
    ]

    for metric_name, df, label_candidates, src in trend_specs:
        series, labels = extract_series_statement(df, label_candidates)
        if not series:
            add_row(metric_name, INFO_NA, INFO_NA, "", INFO_NA, src)
            continue

        series_used = series[-8:]
        labels_used = labels[-8:] if labels else []

        if metric_name.startswith("EPS"):
            cat, score = trend_category_and_score(
                series_used,
                growth_threshold=0.15,
                negative_threshold=-0.10,
                max_dips_for_growth=3,
                min_up_period_ratio=0.60,
                dip_ratio=0.25,
            )
        else:
            cat, score = trend_category_and_score(
                series_used,
                growth_threshold=0.10,
                negative_threshold=-0.05,
                max_dips_for_growth=3,
                min_up_period_ratio=0.60,
                dip_ratio=0.25,
            )

        add_row(metric_name, fmt_number(series_used[-1]), cat, score, f"Trend over {labels_used} (latest shown).", src)

    div_raw = extract_value_prefer_cols(income_df, ROW_LABELS["dividend_per_share"], ("TTM",))
    div_num = to_number(div_raw)
    if div_num is None:
        add_row("Dividends", INFO_NA, INFO_NA, "", INFO_NA, links["Income (TTM)"])
    else:
        yesno, score = score_dividends(div_num)
        add_row("Dividends", yesno, yesno, score, "Dividend Per Share (TTM) > 0.", links["Income (TTM)"])

    opm_raw = extract_value_prefer_cols(income_df, ROW_LABELS["operating_margin"], ("TTM",))
    opm = to_number(opm_raw)
    if opm is None:
        add_row("Operating Margin", INFO_NA, INFO_NA, "", INFO_NA, links["Income (TTM)"])
    else:
        rule, score = score_margin(opm)
        add_row("Operating Margin", f"{opm:.2f}%", rule, score, "TTM margin thresholds.", links["Income (TTM)"])

    pm_raw = extract_value_prefer_cols(income_df, ROW_LABELS["profit_margin"], ("TTM",))
    pm = to_number(pm_raw)
    if pm is None:
        add_row("Profit Margin", INFO_NA, INFO_NA, "", INFO_NA, links["Income (TTM)"])
    else:
        rule, score = score_margin(pm)
        add_row("Profit Margin", f"{pm:.2f}%", rule, score, "TTM margin thresholds.", links["Income (TTM)"])

    roe_raw = extract_value_prefer_cols(ratios_df, ROW_LABELS["roe"], ("Current",))
    roe = to_number(roe_raw)
    if roe is None:
        add_row("Return on Equity", INFO_NA, INFO_NA, "", INFO_NA, links["Ratios (Current)"])
    else:
        rule, score = score_roe(roe)
        add_row("Return on Equity", f"{roe:.2f}%", rule, score, "Current ROE thresholds.", links["Ratios (Current)"])

    de_raw = extract_value_prefer_cols(ratios_df, ROW_LABELS["debt_to_equity"], ("Current",))
    de = to_number(de_raw)
    if de is None:
        add_row("Debt to Equity Ratio", INFO_NA, INFO_NA, "", INFO_NA, links["Ratios (Current)"])
    else:
        rule, score = score_debt_to_equity(de)
        add_row("Debt to Equity Ratio", f"{de:.3g}", rule, score, "Current D/E thresholds.", links["Ratios (Current)"])

    ebit_series, _ = extract_series_statement(income_df, ROW_LABELS["ebit"])
    ie_series, _ = extract_series_statement(income_df, ROW_LABELS["interest_expense"])

    if not ebit_series or not ie_series:
        add_row("Interest Coverage Ratio", INFO_NA, INFO_NA, "", INFO_NA, links["Income (TTM)"])
    else:
        ebit = ebit_series[-1]
        ie = ie_series[-1]
        if ie is None or ie == 0:
            add_row("Interest Coverage Ratio", INFO_NA, INFO_NA, "", "Interest Expense missing or 0.", links["Income (TTM)"])
        else:
            ic = ebit / abs(ie)
            rule, score = score_interest_coverage(ic)
            add_row("Interest Coverage Ratio", f"{ic:.2f}", rule, score, "EBIT / abs(Interest Expense) (TTM).", links["Income (TTM)"])

    sec_facts, sec_dbg = get_companyfacts(clean_ticker)

    if not sec_facts:
        add_row("Retained Earnings", INFO_NA, INFO_NA, "", INFO_NA, SEC_SOURCE_LINK, debug=sec_dbg)
    else:
        pts, tax, tag = retained_earnings_points(sec_facts)

        if not pts:
            tried = ", ".join([f"{tx}:{tg}" for tx, tg in SEC_RETAINED_EARNINGS_TAGS])
            add_row(
                "Retained Earnings",
                INFO_NA,
                INFO_NA,
                "",
                INFO_NA,
                SEC_SOURCE_LINK,
                debug=f"{sec_dbg} | No USD facts for tags tried: {tried}",
            )
        elif len(pts) == 1:
            _, v, end_s, form, filed, tax, tag = pts[0]
            cat, sc = ("Positive & Consistent", 1) if v > 0 else ("Decreasing or Negative", 0)
            add_row(
                "Retained Earnings",
                fmt_number(v),
                cat,
                sc,
                f"SEC retained earnings as of {end_s}.",
                SEC_SOURCE_LINK,
                debug=f"{sec_dbg} | Tag={tax}:{tag} | form={form} | filed={filed}",
            )
        else:
            pts_used = pts[-8:]
            values_used = [v for _, v, *_ in pts_used]
            labels_used = [end_s for *_, end_s, __form, __filed, __tax, __tag in pts_used]

            cat, sc = trend_category_and_score(
                values_used,
                growth_threshold=0.10,
                negative_threshold=-0.05,
                max_dips_for_growth=3,
                min_up_period_ratio=0.60,
                dip_ratio=0.25,
            )

            last_form = pts_used[-1][3]
            last_filed = pts_used[-1][4]
            tax = pts_used[-1][5]
            tag = pts_used[-1][6]
            add_row(
                "Retained Earnings",
                fmt_number(values_used[-1]),
                cat,
                sc,
                f"Trend over {labels_used} (SEC).",
                SEC_SOURCE_LINK,
                debug=f"{sec_dbg} | Tag={tax}:{tag} | points={len(values_used)} | last_form={last_form} | last_filed={last_filed}",
            )

    if not sec_facts:
        add_row("Shares Repurchase", INFO_NA, INFO_NA, "", INFO_NA, SEC_SOURCE_LINK, debug=sec_dbg)
    else:
        buyback_value, used_labels, used_method, used_tag = buyback_ttm(sec_facts)
        if buyback_value is None:
            tried = ", ".join([f"{tx}:{tg}" for tx, tg in SEC_BUYBACK_TAGS])
            add_row(
                "Shares Repurchase",
                INFO_NA,
                INFO_NA,
                "",
                INFO_NA,
                SEC_SOURCE_LINK,
                debug=f"{sec_dbg} | No TTM derivable. Tags tried: {tried}",
            )
        else:
            yesno, sc = score_shares_repurchase(buyback_value)
            note = f"TTM buybacks = sum(last 4 quarters). periods={used_labels}"
            dbg = f"{sec_dbg} | Tag={used_tag} | method={used_method} | raw_ttm={buyback_value}"
            add_row(
                "Shares Repurchase",
                f"{yesno} ({fmt_number(abs(buyback_value))})",
                yesno,
                sc,
                note,
                SEC_SOURCE_LINK,
                debug=dbg,
            )

    total_score = _safe_score_sum(rows)
    rows.append({
        "Metric": "TOTAL SCORE",
        "Value": "",
        "Category": "",
        "Score": total_score,
        "Rule/Notes": "",
        "Debug": "",
        "Source Link": "",
    })

    metric_rows = [r for r in rows if r["Metric"] != "TOTAL SCORE"]
    max_score_estimate = sum(
        2 if str(r.get("Metric")) in {
            "Revenue", "EPS (Diluted)", "Operating Cash Flow", "Free Cash Flow",
            "Operating Margin", "Profit Margin", "Return on Equity", "Interest Coverage Ratio", "Retained Earnings"
        } else 1
        for r in metric_rows
    )

    return {
        "ok": True,
        "ticker": clean_ticker,
        "total_score": total_score,
        "max_score_estimate": max_score_estimate,
        "rows": rows,
        "sources": links,
    }


def analyze_ticker_dataframe(ticker: str) -> pd.DataFrame:
    """Optional helper if you still want a DataFrame locally."""
    result = analyze_ticker(ticker)
    return pd.DataFrame(result["rows"])
