"""Market-cap and quarterly-result filter (data from Yahoo Finance).

A trigger passes the filter if:
  1. market cap >= MIN_MCAP_CR crore, AND
  2. the latest quarterly result is positive (net profit > 0 and, when a year-ago
     quarter is available, higher than it) OR the result is fresh
     (latest quarter ended within FRESH_DAYS days).

Yahoo does not give exact announcement dates for Indian stocks, so "fresh" is judged
from the quarter-end date. Yahoo data for NSE stocks can be missing: in that case the
verdict is None (unknown) and the alert is still sent with a note.
"""
from datetime import datetime

import pandas as pd
import yfinance as yf

MIN_MCAP_CR = 2000.0
FRESH_DAYS = 75
CRORE = 1e7
NET_INCOME_ROWS = [
    "Net Income",
    "Net Income Common Stockholders",
    "Net Income From Continuing Operation Net Minority Interest",
]


def get_fundamentals(symbol: str) -> dict:
    out = {"mcap_cr": None, "latest_date": None, "profit_cr": None, "yoy_profit_cr": None}
    t = yf.Ticker(f"{symbol}.NS")
    try:
        mc = getattr(t.fast_info, "market_cap", None)
        if not mc:
            mc = t.info.get("marketCap")
        if mc:
            out["mcap_cr"] = float(mc) / CRORE
    except Exception as exc:
        print(f"{symbol}: market cap fetch failed: {exc}")
    try:
        stmt = t.quarterly_income_stmt
        row = next((stmt.loc[r] for r in NET_INCOME_ROWS if r in stmt.index), None)
        if row is not None:
            row = row.dropna().sort_index(ascending=False)
            if len(row):
                latest_date = pd.Timestamp(row.index[0])
                out["latest_date"] = latest_date
                out["profit_cr"] = float(row.iloc[0]) / CRORE
                for d, v in row.items():
                    gap = (latest_date - pd.Timestamp(d)).days
                    if 330 <= gap <= 400:
                        out["yoy_profit_cr"] = float(v) / CRORE
                        break
    except Exception as exc:
        print(f"{symbol}: results fetch failed: {exc}")
    return out


def evaluate(f: dict, today=None):
    """Return (verdict, reason). verdict: True pass, False reject, None unknown."""
    today = today or datetime.now().date()
    if f["mcap_cr"] is None:
        return None, "market cap data unavailable"
    if f["mcap_cr"] < MIN_MCAP_CR:
        return False, f"market cap {f['mcap_cr']:.0f} Cr is below {MIN_MCAP_CR:.0f} Cr"
    if f["latest_date"] is None:
        return None, "quarterly result data unavailable"
    days = (today - f["latest_date"].date()).days
    fresh = days <= FRESH_DAYS
    profit, yoy = f["profit_cr"], f["yoy_profit_cr"]
    positive = profit > 0 and (yoy is None or profit > yoy)
    if positive:
        return True, "latest quarterly result is positive"
    if fresh:
        return True, f"fresh result (quarter ended {days} days ago)"
    return False, "latest result is not positive and not recent"


def describe(f: dict) -> str:
    lines = []
    if f["mcap_cr"] is not None:
        lines.append(f"Market cap: {f['mcap_cr']:,.0f} Cr")
    if f["latest_date"] is not None and f["profit_cr"] is not None:
        line = f"Latest quarter ({f['latest_date']:%b %Y}) net profit: {f['profit_cr']:,.1f} Cr"
        if f["yoy_profit_cr"] is not None:
            line += f" (year ago: {f['yoy_profit_cr']:,.1f} Cr)"
        lines.append(line)
    return "\n".join(lines)
