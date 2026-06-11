"""
Central configuration for Stock Quality Analyzer.

AI EDITING GUIDE:
- If StockAnalysis renames a row, update ROW_LABELS here first.
- If you need to change SEC contact email, update SEC_USER_AGENT here.
- If StockAnalysis URLs change, update URLS here.
"""

INFO_NA = "Info not available"

BASE = "https://stockanalysis.com/stocks/{ticker}/"
URLS = {
    "income": BASE + "financials/",
    "cashflow": BASE + "financials/cash-flow-statement/",
    "ratios": BASE + "financials/ratios/",
}

STOCKANALYSIS_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# Edit here if StockAnalysis changes row wording.
ROW_LABELS = {
    "revenue": ["Revenue"],
    "eps": ["EPS (Diluted)", "EPS Diluted", "Diluted EPS"],
    "dividend_per_share": ["Dividend Per Share", "Dividends Per Share", "Dividends per Share"],
    "operating_margin": ["Operating Margin"],
    "profit_margin": ["Profit Margin", "Net Margin"],
    "ebit": ["EBIT", "Operating Income (EBIT)", "Operating Income"],
    "interest_expense": ["Interest Expense", "Interest Expense (Income)", "Net Interest Expense"],
    "operating_cash_flow": ["Operating Cash Flow", "Net Cash from Operating Activities", "Cash from Operating Activities"],
    "free_cash_flow": ["Free Cash Flow"],
    "roe": ["Return on Equity (ROE)", "ROE", "Return on Equity"],
    "debt_to_equity": ["Debt / Equity Ratio", "Debt to Equity Ratio", "D/E Ratio"],
}

SEC_USER_AGENT = "Jun Hong (personal research; contact: phuajunhong@outlook.com)"
SEC_HEADERS = {
    "User-Agent": SEC_USER_AGENT,
    "Accept": "application/json,text/plain,*/*",
    "Accept-Encoding": "gzip, deflate",
}

SEC_TICKER_CIK_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json"
SEC_SOURCE_LINK = "https://www.sec.gov/search-filings/edgar-application-programming-interfaces"

SEC_RETAINED_EARNINGS_TAGS = [
    ("us-gaap", "RetainedEarningsAccumulatedDeficit"),
    ("us-gaap", "RetainedEarningsAccumulatedDeficitIncludingPortionAttributableToNoncontrollingInterest"),
    ("us-gaap", "RetainedEarnings"),
]

SEC_BUYBACK_TAGS = [
    ("us-gaap", "PaymentsForRepurchaseOfCommonStock"),
    ("us-gaap", "PaymentsForRepurchaseOfEquity"),
    ("us-gaap", "PaymentsForRepurchaseOfCommonShares"),
]
