"""tools/backtest_tool.py
Engine backtesting RSI strategy — Kelly position sizing + trailing stop.
"""

from harness.tool_harness import tool_harness

TRANSACTION_COST = 0.0015  # 0.15% per side
SLIPPAGE = 0.0005  # 0.05% per side
TOTAL_COST = TRANSACTION_COST + SLIPPAGE  # 0.20% per side

TRAILING_STOP_PCT = 0.03  # trailing stop 3% từ peak
COOLDOWN_BARS = 3  # bars không trade sau khi đóng lệnh
MIN_KELLY = 0.10  # tối thiểu 10% vốn mỗi lệnh
MIN_TRADE_HISTORY = 3  # lệnh tối thiểu để kích hoạt Kelly


def _kelly_fraction(trades: list[dict]) -> float:
    """Half-Kelly fraction tính từ lịch sử lệnh đã đóng.

    Trả về 1.0 (full capital) khi chưa đủ MIN_TRADE_HISTORY lệnh.
    """
    if len(trades) < MIN_TRADE_HISTORY:
        return 1.0

    win_pcts = [t["pnl_pct"] for t in trades if t["pnl_pct"] > 0]
    loss_pcts = [abs(t["pnl_pct"]) for t in trades if t["pnl_pct"] <= 0]

    if not win_pcts or not loss_pcts:
        return 1.0

    p = len(win_pcts) / len(trades)
    avg_win = sum(win_pcts) / len(win_pcts)
    avg_loss = sum(loss_pcts) / len(loss_pcts)
    if avg_loss == 0:
        return 1.0

    b = avg_win / avg_loss  # win/loss ratio
    kelly = p - (1 - p) / b  # Kelly formula: f* = p - q/b
    return max(MIN_KELLY, min(1.0, kelly * 0.5))  # half-Kelly, clamped [MIN_KELLY, 1.0]


@tool_harness("backtest_run")
def run_backtest(
    signals: list[dict],
    initial_capital: float = 100_000_000,  # 100 triệu VND
    total_cost: float = TOTAL_COST,  # cost per side (transaction + slippage)
) -> dict:
    """
    Chạy backtest từ danh sách signals với Kelly sizing + trailing stop.

    Args:
        signals:         list of {date, close, rsi, signal}
        initial_capital: vốn ban đầu (VND)

    Returns:
        {equity_curve, equity_timeline, trades, initial_capital, final_capital,
         start_date, end_date, strategy}
    """
    cash = initial_capital
    shares = 0.0
    equity: list[dict] = []
    trades: list[dict] = []

    entry_price = None
    entry_date = None
    entry_alloc = None  # tổng tiền bỏ vào lệnh (cost basis, bao gồm phí mua)
    peak_price = None  # giá đỉnh để tính trailing stop
    cooldown = 0  # bars còn lại không được mở lệnh

    for bar in signals:
        price = bar["close"]
        signal = bar["signal"]
        date = bar["date"]

        # ── Trailing stop (nếu đang giữ vị thế) ─────────────────
        stop_triggered = False
        if shares > 0:
            peak_price = max(peak_price, price)
            if price <= peak_price * (1 - TRAILING_STOP_PCT):
                gross = shares * price
                net = gross * (1 - total_cost)
                pnl = net - entry_alloc
                trades.append(
                    {
                        "entry_date": entry_date,
                        "exit_date": date,
                        "entry_price": entry_price,
                        "exit_price": price,
                        "pnl": round(pnl, 2),
                        "pnl_pct": round(pnl / entry_alloc * 100, 2),
                        "exit_capital": round(cash + net, 2),
                        "exit_type": "STOP_LOSS",
                    }
                )
                cash += net
                shares = 0.0
                entry_price = None
                entry_date = None
                entry_alloc = None
                peak_price = None
                # +1: bar này vẫn decrement → 3 bars tiếp theo bị chặn
                cooldown = COOLDOWN_BARS + 1
                stop_triggered = True

        # ── BUY signal ───────────────────────────────────────────
        if (
            not stop_triggered
            and shares == 0
            and cooldown == 0
            and signal == "BUY"
            and cash > 0
        ):
            kelly = _kelly_fraction(trades)
            alloc = cash * kelly
            shares = alloc * (1 - total_cost) / price
            cash -= alloc
            entry_price = price
            entry_date = date
            entry_alloc = alloc
            peak_price = price

        # ── SELL signal ──────────────────────────────────────────
        elif shares > 0 and signal == "SELL" and not stop_triggered:
            gross = shares * price
            net = gross * (1 - total_cost)
            pnl = net - entry_alloc
            trades.append(
                {
                    "entry_date": entry_date,
                    "exit_date": date,
                    "entry_price": entry_price,
                    "exit_price": price,
                    "pnl": round(pnl, 2),
                    "pnl_pct": round(pnl / entry_alloc * 100, 2),
                    "exit_capital": round(cash + net, 2),
                    "exit_type": "SIGNAL",
                }
            )
            cash += net
            shares = 0.0
            entry_price = None
            entry_date = None
            entry_alloc = None
            peak_price = None
            cooldown = COOLDOWN_BARS + 1

        # ── Countdown cooldown (cuối mỗi bar) ────────────────────
        if cooldown > 0:
            cooldown -= 1

        # ── Equity bar này: cash + giá trị vị thế đang mở ───────
        equity.append({"date": date, "equity": round(cash + shares * price, 2)})

    # ── Force-close nếu còn vị thế mở cuối kỳ ───────────────────
    if shares > 0 and signals:
        last = signals[-1]
        gross = shares * last["close"]
        net = gross * (1 - total_cost)
        pnl = net - entry_alloc
        trades.append(
            {
                "entry_date": entry_date,
                "exit_date": last["date"],
                "entry_price": entry_price,
                "exit_price": last["close"],
                "pnl": round(pnl, 2),
                "pnl_pct": round(pnl / entry_alloc * 100, 2),
                "exit_capital": round(cash + net, 2),
                "exit_type": "FORCE_CLOSE",
                "note": "force_close",
            }
        )
        cash += net
        shares = 0.0
        if equity:
            equity[-1]["equity"] = round(cash, 2)

    return {
        "equity_curve": [e["equity"] for e in equity],
        "equity_timeline": equity,
        "trades": trades,
        "initial_capital": initial_capital,
        "final_capital": round(cash, 2),
        "start_date": signals[0]["date"] if signals else "",
        "end_date": signals[-1]["date"] if signals else "",
        "strategy": "RSI_KELLY_TRAILING",
    }
