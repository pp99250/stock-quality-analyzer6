"""
Scoring rules for Stock Quality Analyzer.

AI EDITING GUIDE:
- Change thresholds here if you want a different scoring model.
- This mirrors the scoring behavior from the original Python notebook.
"""

import math
from typing import List, Tuple

from .config import INFO_NA


def trend_category_and_score(
    values: List[float],
    growth_threshold: float = 0.10,
    negative_threshold: float = -0.05,
    max_dips_for_growth: int = 3,
    min_up_period_ratio: float = 0.60,
    dip_ratio: float = 0.25,
) -> Tuple[str, int]:
    if not values:
        return INFO_NA, 0

    latest = values[-1]
    first = values[0]

    if first == 0:
        return ("Decreasing or Negative", 0) if latest <= 0 else ("Positive & Consistent", 1)

    diffs = [values[i + 1] - values[i] for i in range(len(values) - 1)]
    n_steps = len(diffs)

    dips = sum(1 for d in diffs if d < 0)
    ups = sum(1 for d in diffs if d > 0)
    up_period_ratio = (ups / n_steps) if n_steps > 0 else 0.0

    net_growth = (latest / first) - 1

    if latest <= 0 or net_growth <= negative_threshold:
        return "Decreasing or Negative", 0

    ends_strong = latest == max(values)

    allowed_dips_prop = int(math.floor(n_steps * dip_ratio))
    allowed_dips = min(max_dips_for_growth, allowed_dips_prop)

    if (
        net_growth >= growth_threshold
        and ends_strong
        and dips <= allowed_dips
        and up_period_ratio >= min_up_period_ratio
    ):
        return "Increasing", 2

    return "Positive & Consistent", 1


def score_margin(pct: float):
    if pct < 10:
        return "< 10%", 0
    if pct >= 20:
        return "> 20%", 2
    return "> 10%", 1


def score_roe(pct: float):
    if pct < 15:
        return "< 15%", 0
    if pct >= 25:
        return "> 25%", 2
    return "> 15%", 1


def score_interest_coverage(x: float):
    if x < 4:
        return "< 4", 0
    if x >= 10:
        return "> 10", 2
    return "> 4", 1


def score_debt_to_equity(x: float):
    if x > 0.5:
        return "> 0.5", 0
    return "< 0.5", 1


def score_dividends(div_per_share_ttm: float):
    return ("Yes", 1) if div_per_share_ttm > 0 else ("No", 0)


def score_shares_repurchase(ttm_buybacks: float):
    return ("Yes", 1) if (ttm_buybacks is not None and abs(ttm_buybacks) > 0) else ("No", 0)
