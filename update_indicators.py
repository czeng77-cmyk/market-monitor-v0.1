"""Index & key-indicator update -> data/indicators.csv (latest values) and
data/indicator_prices.csv (daily closes from the start date onward, used for the mini charts).
The list lives in indicators.csv (symbol, name, watchlist, kind, order) - add or remove rows there.
kind = index | yield | fx | commodity | crypto.  Yields show changes in basis points; everything else in %.
1D / 5D / 1M come from the stored daily closes; YTD from the Yahoo download.
"""
import json, os, sys, time
from datetime import datetime, timezone
import pandas as pd
import yfinance as yf

cfg = json.load(open("config.json"))
START = cfg.get("indicators_start", "2026-09-29")
ind = pd.read_csv("indicators.csv")
os.makedirs("data", exist_ok=True)
year_start = pd.Timestamp(datetime.now().year, 1, 1)
dl_start = min(pd.Timestamp(START), year_start - pd.Timedelta(days=10)).date().isoformat()

def chg(kind, now, then):
    if then is None or pd.isna(then) or pd.isna(now):
        return None
    if kind == "yield":
        return float((now - then) * 100)       # basis points
    return None if then == 0 else float(now / then - 1)

def base_before(s, cutoff):
    x = s[s.index <= cutoff]
    return x.iloc[-1] if len(x) else None

rows, prices = [], []
for r in ind.itertuples():
    close = None
    for attempt in range(3):
        try:
            df = yf.download(r.symbol, start=dl_start, auto_adjust=False, progress=False)
            close = df["Close"]
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]
            close = close.dropna()
            if len(close):
                break
        except Exception as e:
            print("  retry", r.symbol, repr(e)[:80])
        time.sleep(3)
    if close is None or len(close) < 2:
        print("NO DATA:", r.symbol); continue
    for d, v in close[close.index >= START].items():
        prices.append({"date": d.date().isoformat(), "symbol": r.symbol, "close": round(float(v), 6)})
    last_d, last = close.index[-1], close.iloc[-1]
    ytd = close[close.index < year_start]
    rows.append({"symbol": r.symbol, "name": r.name, "watchlist": r.watchlist, "kind": r.kind, "order": r.order,
                 "date": last_d.date().isoformat(), "last": float(last),
                 "chg_1d": chg(r.kind, last, close.iloc[-2]),
                 "chg_5d": chg(r.kind, last, close.iloc[-6]) if len(close) >= 6 else None,
                 "chg_1m": chg(r.kind, last, base_before(close, last_d - pd.DateOffset(months=1))),
                 "chg_ytd": chg(r.kind, last, ytd.iloc[-1]) if len(ytd) else None})
    time.sleep(0.5)

if len(rows) < len(ind) * 0.6:
    sys.exit(f"Only {len(rows)} of {len(ind)} indicators returned - keeping previous files.")
new = pd.DataFrame(prices)
try:
    old = pd.read_csv("data/indicator_prices.csv")
    new = pd.concat([old, new]).drop_duplicates(["date", "symbol"], keep="last")
except FileNotFoundError:
    pass
new = new[new["symbol"].isin(ind["symbol"])].sort_values(["symbol", "date"])
new.to_csv("data/indicator_prices.csv", index=False)
out = pd.DataFrame(rows)
out["updated_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
out.to_csv("data/indicators.csv", index=False)
print(f"OK: {len(rows)} of {len(ind)} indicators; history from {new['date'].min()}")
