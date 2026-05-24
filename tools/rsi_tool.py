"""
tools/rsi_tool.py
Tính RSI và tạo tín hiệu giao dịch.

Strategy: RSI classic
  - RSI < oversold (mặc định 30) → MUA
  - RSI > overbought (mặc định 70) → BÁN
"""

import pandas as pd
from harness.tool_harness import tool_harness


def _calc_rsi_series(closes: list[float], period: int) -> list[float | None]:
    """Tính RSI thuần Python/pandas, không look-ahead bias."""
    df = pd.DataFrame({"close": closes})
    delta = df["close"].diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)

    # Wilder smoothing (EMA với alpha = 1/period)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0, float("inf"))
    rsi = 100 - (100 / (1 + rs))

    # Period đầu chưa đủ data → None
    result = rsi.tolist()
    for i in range(min(period, len(result))):
        result[i] = None
    return result


@tool_harness("rsi_calculate")
def calculate_rsi(ohlcv: list[dict], period: int = 14) -> list[dict]:
    """
    Tính RSI cho chuỗi OHLCV.

    Args:
        ohlcv:  list of {date, open, high, low, close, volume}
        period: RSI period (mặc định 14, optimizer sẽ thử 7–21)

    Returns:
        list of {date, close, rsi} — rsi=None cho period đầu
    """
    closes = [row["close"] for row in ohlcv]
    rsi = _calc_rsi_series(closes, period)

    return [
        {"date": row["date"], "close": row["close"], "rsi": r}
        for row, r in zip(ohlcv, rsi)
    ]


@tool_harness("rsi_signals")
def generate_signals(
    ohlcv: list[dict],
    period: int = 14,
    oversold: float = 30.0,
    overbought: float = 70.0,
) -> list[dict]:
    """
    Tạo tín hiệu BUY/SELL từ RSI classic.

    Signal rules:
      - RSI vượt xuống dưới oversold  → BUY  (cross down)
      - RSI vượt lên trên overbought  → SELL (cross up)
      - Còn lại                       → HOLD

    Args:
        ohlcv:      dữ liệu OHLCV
        period:     RSI period
        oversold:   ngưỡng mua (mặc định 30)
        overbought: ngưỡng bán (mặc định 70)

    Returns:
        list of {date, close, rsi, signal}
        signal: "BUY" | "SELL" | "HOLD"
    """
    rsi_data = _calc_rsi_series([r["close"] for r in ohlcv], period)
    signals = []

    prev_rsi = None
    for i, row in enumerate(ohlcv):
        curr_rsi = rsi_data[i]
        signal = "HOLD"

        if curr_rsi is not None and prev_rsi is not None:
            # Cross xuống dưới oversold → BUY
            if prev_rsi >= oversold and curr_rsi < oversold:
                signal = "BUY"
            # Cross lên trên overbought → SELL
            elif prev_rsi <= overbought and curr_rsi > overbought:
                signal = "SELL"

        signals.append(
            {
                "date": row["date"],
                "close": row["close"],
                "rsi": round(curr_rsi, 2) if curr_rsi is not None else None,
                "signal": signal,
            }
        )
        prev_rsi = curr_rsi

    return signals


# ── Test ─────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Mock data để test
    import random

    random.seed(42)
    prices = [100.0]
    for _ in range(60):
        prices.append(round(prices[-1] * (1 + random.uniform(-0.02, 0.02)), 2))

    mock_ohlcv = [
        {
            "date": f"2024-{i // 20 + 1:02d}-{i % 20 + 1:02d}",
            "close": p,
            "open": p,
            "high": p * 1.01,
            "low": p * 0.99,
            "volume": 1000,
        }
        for i, p in enumerate(prices)
    ]

    r = generate_signals(mock_ohlcv, period=14)
    if r["status"] == "ok":
        buys = [s for s in r["data"] if s["signal"] == "BUY"]
        sells = [s for s in r["data"] if s["signal"] == "SELL"]
        print(f"✅ RSI signals: {len(buys)} BUY, {len(sells)} SELL")
        if buys:
            print(f"   First BUY:  {buys[0]}")
        if sells:
            print(f"   First SELL: {sells[0]}")
    else:
        print(f"❌ {r['error']}")
