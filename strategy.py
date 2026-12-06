"""Bottom Jump strategy (intraday trigger version).

  bottom      = lowest LOW of the last `lookback` COMPLETED daily bars
  entry_level = bottom * (1 + jump_percent / 100)
  TRIGGER     = today's HIGH goes above entry_level for the first time
                (today's high > entry_level and yesterday's high <= entry_level)
  Initial SL  = entry_level
  Trailing SL = max(entry_level, peak high since entry - bottom)
"""
import pandas as pd

LOOKBACK = 500
JUMP_PERCENT = 60.0


def build_level(df: pd.DataFrame, lookback: int = LOOKBACK, jump_percent: float = JUMP_PERCENT):
    """df must hold completed daily bars only. Returns the levels dict or None."""
    df = df.dropna(subset=["Low", "High", "Close"])
    if len(df) < lookback:
        return None
    bottom = float(df["Low"].iloc[-lookback:].min())
    return {
        "bottom": bottom,
        "entry_level": bottom * (1 + jump_percent / 100.0),
        "prev_high": float(df["High"].iloc[-1]),
        "prev_close": float(df["Close"].iloc[-1]),
        "asof": pd.Timestamp(df.index[-1]).strftime("%Y-%m-%d"),
    }


def is_trigger(level: dict, today_high: float) -> bool:
    entry = level["entry_level"]
    return today_high > entry and level["prev_high"] <= entry


def trailing_stop(entry_level: float, bottom: float, peak_high: float) -> float:
    return max(entry_level, peak_high - bottom)
