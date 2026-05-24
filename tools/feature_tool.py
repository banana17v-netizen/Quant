"""tools/feature_tool.py
Feature engineering cho RSI backtesting strategy (dữ liệu 1H).

Input:  list[dict] từ data_tool.get_ohlcv() — keys: datetime, open, high, low, close, volume
Output: list[dict] với features + signal column
"""

import math

import numpy as np
import pandas as pd

from harness.tool_harness import tool_harness
from tools.rsi_tool import _calc_rsi_series

_STANDARD_PERIODS = [7, 9, 14, 21]
_BARS_PER_DAY = 5  # VN 1H: 09:00, 10:00, 11:00, 13:00, 14:00 ≈ 5 bars/ngày


@tool_harness("feature_engineer")
def build_features(ohlcv: list[dict], period: int = 14) -> list[dict]:
    """
    Tạo feature matrix từ OHLCV 1H cho RSI strategy.

    Args:
        ohlcv:  list[dict] từ data_tool.get_ohlcv() — cần có key "datetime"
        period: RSI period dùng để tạo signal (mặc định 14)

    Returns:
        list[dict] — mỗi row là 1 bar với các features:
          cyclical:   hour_sin/cos, dow_sin/cos, month_sin/cos
          rsi:        rsi_7, rsi_9, rsi_14, rsi_21
          returns:    returns_1h, returns_4h, returns_1d (log returns)
          volume:     volume_ratio (so với rolling 20-bar mean)
          volatility: vol_10, vol_20 (rolling std của returns_1h)
          lag:        prev_rsi_14, prev_close, prev_volume
          signal:     BUY | SELL | HOLD (RSI cross tại period)
    """
    df = pd.DataFrame(ohlcv)
    df["datetime"] = pd.to_datetime(df["datetime"])
    df = df.sort_values("datetime").reset_index(drop=True)

    # 1. Cyclical encoding — chỉ dùng timestamp hiện tại, không look-ahead
    hour = df["datetime"].dt.hour
    dow = df["datetime"].dt.dayofweek  # 0=Mon … 6=Sun
    month = df["datetime"].dt.month - 1  # 0-indexed cho chu kỳ 2π

    df["hour_sin"] = np.sin(2 * math.pi * hour / 24)
    df["hour_cos"] = np.cos(2 * math.pi * hour / 24)
    df["dow_sin"] = np.sin(2 * math.pi * dow / 7)
    df["dow_cos"] = np.cos(2 * math.pi * dow / 7)
    df["month_sin"] = np.sin(2 * math.pi * month / 12)
    df["month_cos"] = np.cos(2 * math.pi * month / 12)

    # 2. RSI tại các period chuẩn + signal period nếu chưa có trong set
    closes = df["close"].tolist()
    for p in sorted(set(_STANDARD_PERIODS + [period])):
        df[f"rsi_{p}"] = _calc_rsi_series(closes, p)

    # 3. Log returns — diff() backward-looking, không look-ahead bias
    log_close = np.log(df["close"].astype(float))
    df["returns_1h"] = log_close.diff(1)
    df["returns_4h"] = log_close.diff(4)
    df["returns_1d"] = log_close.diff(_BARS_PER_DAY)

    # 4. Volume ratio vs rolling 20-bar mean (inclusive bar hiện tại)
    df["volume_ratio"] = df["volume"] / df["volume"].rolling(20, min_periods=1).mean()

    # 5. Volatility: rolling std của returns_1h
    df["vol_10"] = df["returns_1h"].rolling(10, min_periods=2).std()
    df["vol_20"] = df["returns_1h"].rolling(20, min_periods=2).std()

    # 6. Lag features — shift(1): chỉ thấy bar trước, không look-ahead
    df["prev_rsi_14"] = df["rsi_14"].shift(1)
    df["prev_close"] = df["close"].shift(1)
    df["prev_volume"] = df["volume"].shift(1)

    # 7. Signal từ RSI cross tại period — so sánh current vs previous RSI
    rsi_vals = df[f"rsi_{period}"].tolist()
    signals = []
    prev_rsi = None

    for v in rsi_vals:
        sig = "HOLD"
        if not pd.isna(v) and prev_rsi is not None:
            if prev_rsi >= 30.0 and v < 30.0:
                sig = "BUY"
            elif prev_rsi <= 70.0 and v > 70.0:
                sig = "SELL"
        if not pd.isna(v):
            prev_rsi = v
        signals.append(sig)

    df["signal"] = signals

    # NaN → None để output JSON-serializable
    return df.where(pd.notna(df), other=None).to_dict(orient="records")
