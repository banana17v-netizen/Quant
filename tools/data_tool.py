"""
tools/data_tool.py
Đọc dữ liệu OHLCV từ local CSV khung 1H.

CSV format: D:\quant\quantvn-vn-markets\exported_csv\{SYMBOL}_1H_history.csv
Headers: Datetime, Open, High, Low, Close, volume, Date, time
Example: 2019-12-02 09:00:00,102.79,103.51,102.71,102.88,13570.0,2019-12-02,09:00:00
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
import os  # noqa: E402
import pandas as pd  # noqa: E402
from harness.tool_harness import tool_harness  # noqa: E402

# Trỏ đến folder exported_csv — đổi LOCAL_DATA_DIR trong .env nếu khác
DATA_DIR = Path(os.getenv("LOCAL_DATA_DIR", "data/cache"))
SUFFIX = "_1H_history"  # tên file: {SYMBOL}_1H_history.csv

COLUMN_MAP = {
    "Datetime": "datetime",
    "Open": "open",
    "High": "high",
    "Low": "low",
    "Close": "close",
    "volume": "volume",
}


@tool_harness("data_get_ohlcv", max_retries=1)
def get_ohlcv(symbol: str, from_date: str, to_date: str) -> list[dict]:
    """
    Đọc OHLCV 1H từ file CSV local.

    Args:
        symbol:    mã cổ phiếu, VD "VIC" (không cần _1H_history)
        from_date: "YYYY-MM-DD"
        to_date:   "YYYY-MM-DD"

    Returns:
        list of {datetime, open, high, low, close, volume}
    """
    symbol = symbol.upper()
    file = DATA_DIR / f"{symbol}{SUFFIX}.csv"

    if not file.exists():
        raise FileNotFoundError(
            f"Không tìm thấy: {file.resolve()}\nKiểm tra DATA_DIR={DATA_DIR.resolve()}"
        )

    df = pd.read_csv(file, parse_dates=["Datetime"])
    df = df.rename(columns=COLUMN_MAP)

    # Chỉ giữ các cột cần thiết
    df = df[["datetime", "open", "high", "low", "close", "volume"]]

    # Filter theo date range (so sánh theo ngày, bỏ qua giờ)
    df = (
        df[
            (df["datetime"].dt.date >= pd.Timestamp(from_date).date())
            & (df["datetime"].dt.date <= pd.Timestamp(to_date).date())
        ]
        .sort_values("datetime")
        .reset_index(drop=True)
    )

    if df.empty:
        raise ValueError(
            f"Không có data cho {symbol} trong khoảng {from_date} → {to_date}"
        )

    df["datetime"] = df["datetime"].dt.strftime("%Y-%m-%d %H:%M:%S")
    # Thêm "close" alias để RSI tool dùng được
    df["date"] = df["datetime"]
    return df[["datetime", "date", "open", "high", "low", "close", "volume"]].to_dict(
        orient="records"
    )


@tool_harness("data_get_symbols", max_retries=1)
def get_symbols() -> list[str]:
    """
    Liệt kê tất cả mã 1H có sẵn trong DATA_DIR.
    """
    if not DATA_DIR.exists():
        raise FileNotFoundError(f"DATA_DIR không tồn tại: {DATA_DIR.resolve()}")

    files = list(DATA_DIR.glob(f"*{SUFFIX}.csv"))
    if not files:
        raise ValueError(
            f"Không tìm thấy file *{SUFFIX}.csv trong {DATA_DIR.resolve()}"
        )

    symbols = sorted(f.stem.replace(SUFFIX, "").upper() for f in files)
    return symbols


# ── Test ─────────────────────────────────────────────────────────
if __name__ == "__main__":
    print(f"📂 DATA_DIR = {DATA_DIR.resolve()}\n")

    r = get_symbols()
    if r["status"] == "ok":
        symbols = r["data"]
        print(f"✅ {len(symbols)} mã 1H: {symbols}")

        sym = symbols[0]
        r2 = get_ohlcv(sym, "2023-01-01", "2023-12-31")
        if r2["status"] == "ok":
            rows = r2["data"]
            print(f"\n✅ {sym}: {len(rows)} candles 1H")
            print(f"   First: {rows[0]['datetime']}")
            print(f"   Last:  {rows[-1]['datetime']}")
            print(f"   Sample: {rows[0]}")
        else:
            print(f"❌ {r2['error']}")
    else:
        print(f"❌ {r['error']}")
