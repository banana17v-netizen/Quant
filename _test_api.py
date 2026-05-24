import sys
sys.stdout.reconfigure(encoding="utf-8")
import requests
import pandas as pd
from datetime import datetime

URL = "https://services.entrade.com.vn/chart-api/v2/ohlcs/stock"
FROM_TS = int(datetime(2019, 1, 1).timestamp())
TO_TS   = int(datetime(2025, 1, 1).timestamp())


def fetch_page(symbol, from_ts, to_ts):
    r = requests.get(URL, params={"symbol": symbol, "resolution": "1H",
                                   "from": from_ts, "to": to_ts}, timeout=30)
    d = r.json()
    return d


def fetch_all(symbol, from_ts, to_ts):
    """Paginate backwards via nextTime."""
    all_rows = []
    cur_to = to_ts
    pages = 0
    while True:
        d = fetch_page(symbol, from_ts, cur_to)
        t = d.get("t") or []
        if not t:
            break
        rows = list(zip(d["t"], d["o"], d["h"], d["l"], d["c"], d["v"]))
        all_rows.extend(rows)
        next_time = d.get("nextTime", 0)
        pages += 1
        print(f"  page {pages}: {len(t)} bars  {datetime.fromtimestamp(t[0]).date()} → "
              f"{datetime.fromtimestamp(t[-1]).date()}  nextTime={next_time}")
        if not next_time or next_time <= from_ts:
            break
        cur_to = next_time - 1
        if pages > 20:  # safety
            break
    return all_rows


print(f"=== Paginating VCB 1H from 2019 ===")
rows = fetch_all("VCB", FROM_TS, TO_TS)
print(f"Total bars: {len(rows)}")
if rows:
    df = pd.DataFrame(rows, columns=["t", "Open", "High", "Low", "Close", "volume"])
    df["Datetime"] = pd.to_datetime(df["t"], unit="s").dt.tz_localize("UTC").dt.tz_convert("Asia/Ho_Chi_Minh").dt.tz_localize(None)
    print(f"Date range: {df['Datetime'].min()} → {df['Datetime'].max()}")
