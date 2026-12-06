"""Scan NSE stocks (daily data) for the Bottom Jump BUY signal and alert on Telegram.

Usage:
  python main.py            # scan and send Telegram alerts
  python main.py --dry-run  # scan and only print results
"""
import argparse
import io
import sys
from datetime import datetime, timedelta

import pandas as pd
import requests
import yfinance as yf

from strategy import LOOKBACK, check_last_bar
from telegram_bot import send_message

NSE_LIST_URL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
CHUNK = 100
MAX_STALE_DAYS = 5  # ignore stocks whose latest bar is older than this


def load_symbols() -> list[str]:
    """Try the official NSE list first; fall back to symbols.txt."""
    try:
        r = requests.get(NSE_LIST_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        df.columns = [c.strip() for c in df.columns]
        df = df[df["SERIES"].str.strip() == "EQ"]
        symbols = df["SYMBOL"].str.strip().tolist()
        print(f"Loaded {len(symbols)} symbols from NSE.")
        return symbols
    except Exception as exc:
        print("NSE list failed, using symbols.txt:", exc)
        with open("symbols.txt") as f:
            return [s.strip() for s in f if s.strip() and not s.startswith("#")]


def scan(symbols: list[str]) -> list[dict]:
    hits = []
    for i in range(0, len(symbols), CHUNK):
        batch = symbols[i:i + CHUNK]
        tickers = [f"{s}.NS" for s in batch]
        try:
            data = yf.download(tickers, period="3y", interval="1d", group_by="ticker",
                               threads=True, progress=False, auto_adjust=True)
        except Exception as exc:
            print("Download failed for batch", i, exc)
            continue
        for sym, tkr in zip(batch, tickers):
            try:
                df = data[tkr] if len(tickers) > 1 else data
                df = df.dropna(subset=["Low", "Close"])
                if df.empty:
                    continue
                if df.index[-1] < pd.Timestamp(datetime.now() - timedelta(days=MAX_STALE_DAYS)):
                    continue
                sig = check_last_bar(df, lookback=LOOKBACK)
                if sig:
                    sig["symbol"] = sym
                    hits.append(sig)
            except Exception as exc:
                print("Skip", sym, exc)
    return hits


def format_alert(sig: dict) -> str:
    return (
        f"BUY: {sig['symbol']}\n"
        f"Date: {sig['date']:%d-%b-%Y}\n"
        f"Day high: {sig['high']:.2f}\n"
        f"Last price: {sig['close']:.2f}\n"
        f"Bottom (500-day low): {sig['bottom']:.2f}\n"
        f"Entry level (+60%): {sig['entry_level']:.2f}\n"
        f"Initial SL: {sig['stop_loss']:.2f}\n"
        f"Trailing SL = max(entry level, peak high - bottom)"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    hits = scan(load_symbols())
    print(f"{len(hits)} BUY signal(s) found.")
    for sig in hits:
        msg = format_alert(sig)
        print(msg, "\n")
        if not args.dry_run:
            send_message(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
