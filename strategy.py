"""Bottom Jump strategy: intraday trigger version.

  bottom     = lowest LOW of the last `lookback` bars
  entryLevel = bottom * (1 + jump_percent / 100)
  TRIGGER    = the day's HIGH goes above entryLevel for the first time
               (high > entryLevel today and high[1] <= entryLevel[1])
  Initial SL = entryLevel
  Trailing SL = max(entryLevel, peak high since entry - bottom)
"""
import pandas as pd

LOOKBACK = 500
JUMP_PERCENT = 60.0


def compute_levels(df, lookback=LOOKBACK, jump_percent=JUMP_PERCENT):
    bottom = df["Low"].rolling(lookback).min()
    entry_level = bottom * (1 + jump_percent / 100.0)
    return bottom, entry_level


def buy_signals(df, lookback=LOOKBACK, jump_percent=JUMP_PERCENT):
    bottom, entry_level = compute_levels(df, lookback, jump_percent)
    high = df["High"]
    return (high > entry_level) & (high.shift(1) <= entry_level.shift(1))


def trailing_stop(entry_level, bottom, peak_high):
    return max(entry_level, peak_high - bottom)


def check_last_bar(df, lookback=LOOKBACK, jump_percent=JUMP_PERCENT):
    df = df.dropna(subset=["Low", "High", "Close"])
    if len(df) < lookback + 1:
        return None
    bottom, entry_level = compute_levels(df, lookback, jump_percent)
    if not bool(buy_signals(df, lookback, jump_percent).iloc[-1]):
        return None
    return {
        "date": df.index[-1],
        "close": float(df["Close"].iloc[-1]),
        "high": float(df["High"].iloc[-1]),
        "bottom": float(bottom.iloc[-1]),
        "entry_level": float(entry_level.iloc[-1]),
        "stop_loss": float(entry_level.iloc[-1]),
    }
