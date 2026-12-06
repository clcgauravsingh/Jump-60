import numpy as np, pandas as pd
from strategy import buy_signals, check_last_bar, trailing_stop

def make(n_flat=520, lows_end=100.0):
    idx = pd.bdate_range(end="2026-12-04", periods=n_flat + 3)
    close = np.full(n_flat + 3, 100.0)
    df = pd.DataFrame({"Close": close, "Low": close - 0.0}, index=idx)
    return df

# flat at 100 -> entry level 160. Day before last: 150 (below), last: 170 (cross above)
df = make()
df.iloc[-2, df.columns.get_loc("Close")] = 150.0
df.iloc[-2, df.columns.get_loc("Low")] = 150.0
df.iloc[-1, df.columns.get_loc("Close")] = 170.0
df.iloc[-1, df.columns.get_loc("Low")] = 150.0
sig = check_last_bar(df)
assert sig and abs(sig["entry_level"] - 160.0) < 1e-9 and sig["close"] == 170.0, sig

# already above yesterday -> no fresh crossover
df2 = df.copy(); df2.iloc[-2, df2.columns.get_loc("Close")] = 165.0
assert check_last_bar(df2) is None

# not enough history
assert check_last_bar(df.iloc[-100:]) is None

assert trailing_stop(160, 100, 200) == 160
assert trailing_stop(160, 100, 300) == 200
print("all tests passed")
