"""NSE Bottom Jump monitor.

Runs every 15 minutes during market hours (GitHub Actions).
 - Once per day (first run) it rebuilds levels.json: 500-day bottom and the +60% entry level.
 - Every run it fetches today's high for stocks near their level and alerts on Telegram
   the first time a stock's high crosses the level. alerted.json stops repeat alerts.

  python main.py            # normal run
  python main.py --dry-run  # print only, no Telegram, no state saved
"""
import argparse
import io
import json
import os
import sys
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yfinance as yf

from fundamentals import describe, evaluate, get_fundamentals
from strategy import JUMP_PERCENT, LOOKBACK, build_level, is_trigger
from telegram_bot import send_message

IST = ZoneInfo("Asia/Kolkata")
NSE_LIST_URL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
LEVELS_FILE = "levels.json"
STATE_FILE = "alerted.json"
CHUNK = 100
# Only watch stocks whose entry level is within 30% of yesterday's close.
# A stock further below its level cannot realistically cross it today.
WATCH_RATIO = 1.30


def now_ist():
    return datetime.now(IST)


def today_ist():
    return now_ist().date()


SUMMARY_AFTER = dtime(15, 40)  # IST: send the daily summary on the first run after this


def new_state(today):
    return {"date": today, "symbols": [], "alerted": [], "skipped": [],
            "traded": False, "summary_sent": False}


def ensure_state_keys(state):
    for k, v in new_state(state.get("date", "")).items():
        if k != "date":
            state.setdefault(k, v)
    return state


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f)


def load_symbols():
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


def download(tickers, period):
    try:
        return yf.download(tickers, period=period, interval="1d", group_by="ticker",
                           threads=True, progress=False, auto_adjust=True)
    except Exception as exc:
        print("Download failed:", exc)
        return None


def extract(data, tkr):
    if data is None or data.empty:
        return None
    if isinstance(data.columns, pd.MultiIndex):
        if tkr not in data.columns.get_level_values(0):
            return None
        df = data[tkr]
    else:
        df = data
    df = df.dropna(subset=["Low", "High", "Close"])
    return None if df.empty else df


def build_levels(symbols):
    today = today_ist()
    levels = {}
    for i in range(0, len(symbols), CHUNK):
        batch = symbols[i:i + CHUNK]
        tickers = [f"{s}.NS" for s in batch]
        data = download(tickers, "3y")
        for sym, tkr in zip(batch, tickers):
            try:
                df = extract(data, tkr)
                if df is None:
                    continue
                if df.index[-1].date() == today:  # drop today's partial bar
                    df = df.iloc[:-1]
                lvl = build_level(df, LOOKBACK, JUMP_PERCENT)
                if lvl:
                    levels[sym] = lvl
            except Exception as exc:
                print("Skip", sym, exc)
    print(f"Built levels for {len(levels)} stocks.")
    return {"built_on": today.isoformat(), "levels": levels}


def check(levels, state):
    today = today_ist()
    watch = [s for s, l in levels.items() if l["entry_level"] / l["prev_close"] <= WATCH_RATIO]
    print(f"Watching {len(watch)} stocks near their level.")
    hits = []
    for i in range(0, len(watch), CHUNK):
        batch = watch[i:i + CHUNK]
        tickers = [f"{s}.NS" for s in batch]
        data = download(tickers, "5d")
        for sym, tkr in zip(batch, tickers):
            try:
                if sym in state["symbols"]:
                    continue
                df = extract(data, tkr)
                if df is None or df.index[-1].date() != today:
                    continue  # no bar for today (holiday / not traded yet)
                state["traded"] = True
                high = float(df["High"].iloc[-1])
                lvl = levels[sym]
                if is_trigger(lvl, high):
                    hits.append({"symbol": sym, "high": high,
                                 "last": float(df["Close"].iloc[-1]), **lvl})
            except Exception as exc:
                print("Skip", sym, exc)
    return hits


def format_alert(h, f=None, verdict=True, why=""):
    lines = [
        f"BUY TRIGGER: {h['symbol']}",
        f"Crossed +{JUMP_PERCENT:.0f}% level: {h['entry_level']:.2f}",
        f"Day high so far: {h['high']:.2f}",
        f"Last price: {h['last']:.2f}",
        f"Bottom (500-day low): {h['bottom']:.2f}",
        f"Initial SL: {h['entry_level']:.2f}",
        "Trailing SL = max(entry level, peak high - bottom)",
    ]
    if f is not None:
        details = describe(f)
        if details:
            lines.append(details)
        if verdict is None:
            lines.append(f"Note: filter could not be checked ({why})")
    lines.append("(Yahoo data can be ~15 min delayed)")
    return "\n".join(lines)


def build_summary(state):
    alerted = state["alerted"]
    skipped = state["skipped"]
    recorded = {a["symbol"] for a in alerted} | {k["symbol"] for k in skipped}
    unknown = [x for x in state["symbols"] if x not in recorded]
    total = len(alerted) + len(skipped) + len(unknown)
    d = datetime.strptime(state["date"], "%Y-%m-%d")
    lines = [f"NSE Bottom Jump summary - {d:%d-%b-%Y}"]
    if total == 0:
        lines.append(f"No stock crossed the +{JUMP_PERCENT:.0f}% level today.")
        return "\n".join(lines)
    lines.append(f"Triggers today: {total} | Alerted: {len(alerted)} | Filtered out: {len(skipped)}")
    if alerted:
        lines.append("")
        lines.append("Alerted:")
        for a in alerted:
            note = f" ({a['note']})" if a.get("note") else ""
            lines.append(f"- {a['symbol']}{note}")
    if skipped:
        lines.append("")
        lines.append("Filtered out:")
        for k in skipped:
            lines.append(f"- {k['symbol']}: {k['reason']}")
    if unknown:
        lines.append("")
        lines.append("Triggered earlier (details not recorded): " + ", ".join(unknown))
    return "\n".join(lines)[:4000]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    today = today_ist().isoformat()

    levels_data = load_json(LEVELS_FILE, {})
    if levels_data.get("built_on") != today:
        levels_data = build_levels(load_symbols())
        if not args.dry_run:
            save_json(LEVELS_FILE, levels_data)

    state = load_json(STATE_FILE, {})
    if state.get("date") != today:
        state = new_state(today)
    ensure_state_keys(state)

    hits = check(levels_data["levels"], state)
    print(f"{len(hits)} new trigger(s).")
    for h in hits:
        f = get_fundamentals(h["symbol"])
        verdict, why = evaluate(f)
        if verdict is False:
            print(f"Skipped {h['symbol']}: {why}")
            state["skipped"].append({"symbol": h["symbol"], "reason": why})
        else:
            msg = format_alert(h, f, verdict, why)
            print(msg, "\n")
            note = "filter could not be checked" if verdict is None else ""
            state["alerted"].append({"symbol": h["symbol"], "note": note})
            if not args.dry_run:
                send_message(msg)
        if not args.dry_run:
            state["symbols"].append(h["symbol"])  # do not re-check this stock today

    if (not args.dry_run and state["traded"] and not state["summary_sent"]
            and now_ist().time() >= SUMMARY_AFTER):
        if send_message(build_summary(state)):
            state["summary_sent"] = True

    if not args.dry_run:
        save_json(STATE_FILE, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
