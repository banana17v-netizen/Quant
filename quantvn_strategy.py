import pandas as pd

# ── Params ───────────────────────────────────────────────────────
BREAKOUT_WINDOW = 20    # breakout window
EMA_FAST        = 50    # trend filter
EMA_SLOPE_BARS  = 10    # EMA phải đang đi lên trong 10 bar
ATR_PERIOD      = 7
ATR_CONFIRM     = 0.4   # chỉ vào lệnh khi breakout đủ mạnh (> 0.4 ATR)
TRAILING_PCT    = 0.06
HARD_STOP_PCT   = 0.06  # nới từ 4% → 6%: tránh bị stop bởi noise 1H
COOLDOWN_BARS   = 10    # tránh re-entry trong downtrend
VOL_MA_PERIOD   = 20    # volume moving average window
VOL_CONFIRM     = 1.2   # volume phải > 1.2x trung bình để xác nhận breakout


def _atr(df: pd.DataFrame, period: int) -> pd.Series:
    high, low, prev_close = df["High"], df["Low"], df["Close"].shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low  - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False).mean()


def gen_position(df: pd.DataFrame) -> pd.DataFrame:
    """
    Breakout v5: EMA slope regime filter + cooldown + hard stop + trailing stop.

    Entry:
      - Close > max(High[-N:-1]) + ATR*0.2  (breakout + noise filter)
      - Close > Open                          (bullish candle)
      - Close > EMA20                         (short-term trend)
      - EMA20[i] > EMA20[i-5]                (EMA đang đi lên, warmup ~15 bar)
    Exit:
      - Trailing stop 6% từ peak
      - Hard stop 8% từ entry
      - Cooldown 5 bar sau stop

    Input df columns : Date, time, Open, High, Low, Close, volume
    Output           : df với cột 'position' (1 = long, 0 = flat)
    """
    close    = df["Close"]
    open_    = df["Open"]
    high     = df["High"]
    ema_fast = close.ewm(span=EMA_FAST, adjust=False).mean()
    atr      = _atr(df, ATR_PERIOD)
    vol_ma   = df["volume"].rolling(VOL_MA_PERIOD).mean()

    rolling_high  = high.shift(1).rolling(BREAKOUT_WINDOW).max()
    ema_slope_ref = ema_fast.shift(EMA_SLOPE_BARS)

    position    = pd.Series(0, index=df.index)
    in_trade    = False
    peak        = 0.0
    entry_price = 0.0
    cooldown    = 0

    for i in range(BREAKOUT_WINDOW + 1, len(df)):
        price     = close.iloc[i]
        atr_val   = atr.iloc[i]
        prev_high = rolling_high.iloc[i]
        ema_f     = ema_fast.iloc[i]
        ema_ref   = ema_slope_ref.iloc[i]

        vol_val   = df["volume"].iloc[i]
        vol_ma_v  = vol_ma.iloc[i]

        if pd.isna(prev_high) or pd.isna(ema_f) or pd.isna(ema_ref) or pd.isna(atr_val) or pd.isna(vol_ma_v):
            continue

        # ── Exit: trailing stop HOẶC hard stop ───────────────────
        if in_trade:
            peak          = max(peak, price)
            trail_hit     = price <= peak * (1 - TRAILING_PCT)
            hard_stop_hit = price <= entry_price * (1 - HARD_STOP_PCT)
            if trail_hit or hard_stop_hit:
                in_trade = False
                cooldown = COOLDOWN_BARS
            position.iloc[i] = 1 if in_trade else 0
            continue

        # ── Cooldown sau stop ─────────────────────────────────────
        if cooldown > 0:
            cooldown -= 1
            continue

        # ── Entry ─────────────────────────────────────────────────
        breakout_ok = price > prev_high + ATR_CONFIRM * atr_val
        bullish_ok  = price > open_.iloc[i]
        trend_ok    = price > ema_f
        regime_ok   = ema_f > ema_ref          # EMA50 đang đi lên
        vol_ok      = vol_val > vol_ma_v * VOL_CONFIRM  # volume xác nhận

        if breakout_ok and bullish_ok and trend_ok and regime_ok and vol_ok:
            in_trade    = True
            peak        = price
            entry_price = price

        position.iloc[i] = 1 if in_trade else 0

    df = df.copy()
    df["position"] = position
    return df
