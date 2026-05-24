"""
Fetch 1H OHLCV data từ Entrade public API (no key needed).
Paginate qua nextTime để lấy toàn bộ lịch sử có sẵn.
Lưu vào data/cache/{SYMBOL}_1H_history.csv
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")

import time
from datetime import datetime
from pathlib import Path

import requests
import pandas as pd

CACHE = Path("data/cache")
CACHE.mkdir(parents=True, exist_ok=True)

URL    = "https://services.entrade.com.vn/chart-api/v2/ohlcs/stock"
RES    = "1H"
FROM_TS = int(datetime(2018, 1, 1).timestamp())
TO_TS   = int(datetime(2025, 6, 1).timestamp())

SYMBOLS = ["VCB", "HPG", "FPT", "VHM", "SSI", "MWG", "VNM", "TCB", "STB", "MSN"]


def fetch_symbol(symbol: str) -> pd.DataFrame:
    """Paginate Entrade API backwards via nextTime."""
    all_rows = []
    cur_to = TO_TS
    page = 0

    while True:
        r = requests.get(URL, params={"symbol": symbol, "resolution": RES,
                                       "from": FROM_TS, "to": cur_to}, timeout=30)
        r.raise_for_status()
        d = r.json()
        t_list = d.get("t") or []
        if not t_list:
            break

        rows = list(zip(t_list, d["o"], d["h"], d["l"], d["c"], d["v"]))
        all_rows.extend(rows)
        page += 1

        next_time = d.get("nextTime", 0)
        if not next_time or next_time <= FROM_TS:
            break
        cur_to = next_time - 1
        time.sleep(0.3)
        if page > 30:
            break

    if not all_rows:
        return pd.DataFrame()

    df = pd.DataFrame(all_rows, columns=["ts", "Open", "High", "Low", "Close", "volume"])
    df["Datetime"] = (pd.to_datetime(df["ts"], unit="s")
                      .dt.tz_localize("UTC")
                      .dt.tz_convert("Asia/Ho_Chi_Minh")
                      .dt.tz_localize(None))
    df = df.sort_values("Datetime").drop_duplicates("Datetime").reset_index(drop=True)
    df["Date"] = df["Datetime"].dt.strftime("%Y-%m-%d")
    df["time"] = df["Datetime"].dt.strftime("%H:%M:%S")
    df["Datetime"] = df["Datetime"].dt.strftime("%Y-%m-%d %H:%M:%S")
    return df[["Datetime", "Open", "High", "Low", "Close", "volume", "Date", "time"]]


sep = "─" * 62
print(f"\n{sep}")
print(f"  Fetching 1H via Entrade public API — {len(SYMBOLS)} symbols")
print(sep)

ok, skip, err = [], [], []

for sym in SYMBOLS:
    dst = CACHE / f"{sym}_1H_history.csv"
    if dst.exists():
        n = len(pd.read_csv(dst))
        print(f"  SKIP  {sym:<6}  {n:>6,} bars already in cache")
        skip.append(sym)
        continue
    try:
        df = fetch_symbol(sym)
        if df.empty:
            raise ValueError("empty response")
        df.to_csv(dst, index=False)
        print(f"  OK    {sym:<6}  {len(df):>6,} bars  "
              f"{df['Datetime'].iloc[0]}  →  {df['Datetime'].iloc[-1]}")
        ok.append(sym)
    except Exception as e:
        print(f"  ERR   {sym:<6}  {type(e).__name__}: {e}")
        err.append(sym)
    time.sleep(0.5)

print(sep)
print(f"  OK: {ok}")
print(f"  Skip: {skip}")
print(f"  Error: {err}")

from tools.data_tool import get_symbols
r = get_symbols()
print(f"  data_tool sees: {r['data']}")
print(sep)
