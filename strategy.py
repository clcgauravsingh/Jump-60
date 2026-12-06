"""Bottom Jump Protected SL strategy (port of the TradingView Pine Script v6).

Rules (daily bars):
  bottom      = lowest LOW of the last `lookback` bars (current bar included)
  entryLevel  = bottom * (1 + jump_percent / 100)
  BUY signal  = close crosses above entryLevel
                (close > entryLevel today and close[1] <= entryLevel[1])
  Initial SL  = entryLevel
  Trailing SL = max(entryLevel, peakHighSinceEntry - bottom)
"""
import pandas as pd

LOOKBACK = 500
JUMP_PERCENT = 60.0


def compute_levels(df: pd.DataFrame, lookback: int = LOOKBACK, jump_percent: float = JUMP_PERCENT):
    bottom = df["Low"].rolling(lookback).min()
    entry_level = bottom * (1 + jump_percent / 100.0)
    return bottom, entry_level


def buy_signals(df: pd.DataFrame, lookback: int = LOOKBACK, jump_percent: float = JUMP_PERCENT) -> pd.Series:
    """Boolean series: True on bars where ta.crossover(close, entryLevel) fires."""
    bottom, entry_level = compute_levels(df, lookback, jump_percent)
    close = df["Close"]
    return (close > entry_level) & (close.shift(1) <= entry_level.shift(1))


def trailing_stop(entry_level: float, bottom: float, peak_high: float) -> float:
    return max(entry_level, peak_high - bottom)


def check_last_bar(df: pd.DataFrame, lookback: int = LOOKBACK, jump_percent: float = JUMP_PERCENT):
    """Return a signal dict if the latest bar triggers a BUY, else None."""
    df = df.dropna(subset=["Low", "Close"])
    if len(df) < lookback + 1:
        return None  # not enough history for the lookback window
    bottom, entry_level = compute_levels(df, lookback, jump_percent)
    signal = buy_signals(df, lookback, jump_percent)
    if not bool(signal.iloc[-1]):
        return None
    return {
        "date": df.index[-1],
        "close": float(df["Close"].iloc[-1]),
        "bottom": float(bottom.iloc[-1]),
        "entry_level": float(entry_level.iloc[-1]),
        "stop_loss": float(entry_level.iloc[-1]),
    }
