import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import logging
logging.basicConfig(level=logging.WARNING)

import pandas as pd
from tools.data_tool import get_ohlcv
from tools.metrics_tool import full_metrics
from quantvn_strategy import gen_position

FROM_DATE = "2023-06-01"
TO_DATE   = "2025-05-01"
SYMBOLS   = ["FPT", "MWG", "TCB", "VCB", "HPG", "VNM", "SSI", "VHM", "MSN", "STB"]

INITIAL_CAPITAL = 100_000_000
COST_PER_SIDE   = 0.0015  # 0.15%

sep = "─" * 78
print(f"\n{'='*78}")
print(f"  BREAKOUT STRATEGY TEST — {FROM_DATE} → {TO_DATE}")
print(f"{'='*78}")
print(f"  {'Symbol':<8} {'Sharpe':>7} {'CAGR%':>7} {'MaxDD%':>7} {'WR%':>6} {'Trades':>7} {'Return%':>8}")
print(sep)

results = []
for sym in SYMBOLS:
    r = get_ohlcv(sym, FROM_DATE, TO_DATE)
    if r["status"] == "error":
        print(f"  {sym:<8}  ERROR: {r['error']}")
        continue

    df = pd.DataFrame(r["data"])
    df = df.rename(columns={"open": "Open", "high": "High", "low": "Low",
                             "close": "Close", "volume": "volume",
                             "date": "Date"})
    df["time"] = df["datetime"].str[11:]

    df = gen_position(df)

    # Simulate backtest từ position column
    cash   = INITIAL_CAPITAL
    shares = 0.0
    entry_price = None
    entry_alloc = None
    peak_price  = None
    trades = []
    equity_curve = []

    for _, row in df.iterrows():
        price = row["Close"]
        pos   = row["position"]

        if shares == 0 and pos > 0:
            alloc  = (cash + shares * price) * pos  # pos = fraction (e.g. 0.30)
            alloc  = min(alloc, cash)
            shares = alloc * (1 - COST_PER_SIDE) / price
            cash  -= alloc
            entry_price = price
            entry_alloc = alloc
            peak_price  = price

        elif shares > 0 and pos == 0.0:
            gross = shares * price
            net   = gross * (1 - COST_PER_SIDE)
            pnl   = net - entry_alloc
            trades.append({"pnl": pnl, "pnl_pct": pnl / entry_alloc * 100})
            cash  += net
            shares = 0.0
            entry_price = entry_alloc = peak_price = None

        equity_curve.append(cash + shares * price)

    # Force close
    if shares > 0:
        price = df["Close"].iloc[-1]
        gross = shares * price
        net   = gross * (1 - COST_PER_SIDE)
        pnl   = net - entry_alloc
        trades.append({"pnl": pnl, "pnl_pct": pnl / entry_alloc * 100})
        cash += net
        shares = 0.0

    if not trades:
        print(f"  {sym:<8}  (no trades)")
        continue

    bt_data = {
        "equity_curve": equity_curve,
        "equity_timeline": [{"date": d, "equity": e}
                             for d, e in zip(df["Date"], equity_curve)],
        "trades": [{"pnl": t["pnl"], "pnl_pct": t["pnl_pct"],
                    "entry_date": "", "exit_date": ""}
                   for t in trades],
        "initial_capital": INITIAL_CAPITAL,
        "final_capital": cash,
        "start_date": df["Date"].iloc[0],
        "end_date":   df["Date"].iloc[-1],
        "strategy": "BREAKOUT",
    }
    m_r = full_metrics(bt_data)
    if m_r["status"] == "error":
        print(f"  {sym:<8}  metrics error: {m_r['error']}")
        continue

    m = m_r["data"]
    results.append({**m, "symbol": sym})
    print(f"  {sym:<8} {m['sharpe']:>+7.3f} {m['cagr_pct']:>+7.2f}"
          f" {m['max_drawdown_pct']:>7.2f} {m['win_rate_pct']:>6.1f}"
          f" {m['total_trades']:>7} {m['total_return_pct']:>+8.2f}%")

print(sep)
if results:
    best = max(results, key=lambda x: x["sharpe"])
    print(f"\n  Best Sharpe: {best['symbol']} → {best['sharpe']:+.3f}"
          f"  CAGR={best['cagr_pct']:+.2f}%  MaxDD={best['max_drawdown_pct']:.2f}%\n")
