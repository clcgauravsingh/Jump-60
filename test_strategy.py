import sys, types
import numpy as np, pandas as pd

from strategy import build_level, is_trigger, trailing_stop

def frame(n=520, low=100.0, last_high=None, prev_high=100.0):
    idx = pd.bdate_range(end="2026-12-04", periods=n)
    df = pd.DataFrame({"Low": low, "High": 100.0, "Close": 100.0}, index=idx)
    df.iloc[-1, df.columns.get_loc("High")] = prev_high
    return df

lvl = build_level(frame())
assert abs(lvl["bottom"] - 100.0) < 1e-9 and abs(lvl["entry_level"] - 160.0) < 1e-9
assert build_level(frame(n=100)) is None            # not enough history

assert is_trigger(lvl, 161.0) is True               # first touch above level
assert is_trigger(lvl, 159.0) is False              # not reached
lvl2 = build_level(frame(prev_high=170.0))
assert is_trigger(lvl2, 175.0) is False             # already crossed earlier

assert trailing_stop(160, 100, 200) == 160
assert trailing_stop(160, 100, 300) == 200

# ---- integration test of main.py with fake Yahoo data ----
sys.modules.setdefault("yfinance", types.ModuleType("yfinance"))
import main
from datetime import datetime

today = main.today_ist()
idx = pd.bdate_range(end=pd.Timestamp(today) - pd.Timedelta(days=1), periods=520)
hist = pd.DataFrame({"Low": 100.0, "High": 100.0, "Close": 150.0}, index=idx)
today_row = pd.DataFrame({"Low": [150.0], "High": [165.0], "Close": [162.0]},
                         index=[pd.Timestamp(today)])
full = pd.concat([hist, today_row])

def fake_download(tickers, period):
    if period == "3y":
        frames = {t: full for t in tickers}
    else:
        frames = {t: full.tail(5) for t in tickers}
    return pd.concat(frames, axis=1)
main.download = fake_download

built = main.build_levels(["AAA"])
assert abs(built["levels"]["AAA"]["entry_level"] - 160.0) < 1e-9, built
state = {"date": today.isoformat(), "symbols": []}
hits = main.check(built["levels"], state)
assert len(hits) == 1 and hits[0]["symbol"] == "AAA", hits
state["symbols"].append("AAA")
assert main.check(built["levels"], state) == []     # no repeat alert same day
print(main.format_alert(hits[0]))
print("all tests passed")

# ---- filter tests (market cap + results) ----
sys.modules["yfinance"].Ticker = lambda *a, **k: None  # not used in these tests
import fundamentals as fd
from datetime import date

TODAY = date(2026, 12, 7)
def F(mcap, qdate, profit, yoy=None):
    return {"mcap_cr": mcap, "latest_date": pd.Timestamp(qdate) if qdate else None,
            "profit_cr": profit, "yoy_profit_cr": yoy}

assert fd.evaluate(F(1500, "2026-09-30", 50, 20), TODAY)[0] is False        # small cap
assert fd.evaluate(F(5000, "2026-09-30", 50, 20), TODAY)[0] is True         # profit grew
assert fd.evaluate(F(5000, "2026-09-30", 50, None), TODAY)[0] is True       # profit positive, no YoY
assert fd.evaluate(F(5000, "2026-09-30", -10, 20), TODAY)[0] is True        # loss but fresh result
assert fd.evaluate(F(5000, "2026-03-31", -10, 20), TODAY)[0] is False       # loss and old result
assert fd.evaluate(F(5000, "2026-03-31", 10, 20), TODAY)[0] is False        # profit fell, old result
assert fd.evaluate(F(None, None, None), TODAY)[0] is None                   # no data
assert fd.evaluate(F(5000, None, None), TODAY)[0] is None

# end-to-end: rejected stock sends nothing and is remembered; accepted stock sends alert
sent = []
main.send_message = lambda m: sent.append(m) or True
main.get_fundamentals = lambda sym: F(500, "2026-09-30", 50, 20) if sym == "SMALL" else F(9000, "2026-09-30", 80, 40)
main.load_symbols = lambda: ["SMALL", "BIG"]
main.LEVELS_FILE = "/tmp/levels_test.json"; main.STATE_FILE = "/tmp/state_test.json"
import os
for p in (main.LEVELS_FILE, main.STATE_FILE):
    if os.path.exists(p): os.remove(p)
sys.argv = ["main.py"]
main.now_ist = lambda: datetime.now(main.IST).replace(hour=11, minute=0)
main.main()
assert len(sent) == 1 and "BIG" in sent[0] and "Market cap: 9,000 Cr" in sent[0], sent
print(sent[0])
sent.clear(); main.main()                      # second run same day: nothing new
assert sent == []
print("filter tests passed")


# ---- daily summary tests ----
sent.clear()
main.now_ist = lambda: datetime.now(main.IST).replace(hour=16, minute=0)
main.main()                                    # first run after close: summary goes out
assert len(sent) == 1, sent
assert "Alerted:" in sent[0] and "- BIG" in sent[0], sent[0]
assert "Filtered out:" in sent[0] and "SMALL: market cap 500 Cr is below 2000 Cr" in sent[0], sent[0]
print(sent[0])
sent.clear(); main.main()                      # summary is sent only once
assert sent == []

# legacy state (no alerted/skipped lists) and a no-trigger day
legacy = main.ensure_state_keys({"date": "2026-12-07", "symbols": ["OLD1"]})
assert "OLD1" in main.build_summary(legacy)
empty = main.new_state("2026-12-07")
assert "No stock crossed" in main.build_summary(empty)

# holiday: no bar for today -> traded stays False -> no summary
main.download = lambda tickers, period: pd.concat({t: hist.tail(5) for t in tickers}, axis=1)
for p in (main.LEVELS_FILE, main.STATE_FILE):
    if os.path.exists(p): os.remove(p)
sent.clear(); main.main()
assert sent == [], sent
print("summary tests passed")
