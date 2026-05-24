import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
import logging
logging.basicConfig(level=logging.WARNING)

import pandas as pd
from tools.data_tool import get_ohlcv
from tools.metrics_tool import full_metrics

FROM_DATE = "2023-06-01"
TO_DATE   = "2025-05-01"
SYMBOL    = "FPT"
COST      = 0.0015

def _atr(df, period):
    high, low, prev_close = df["High"], df["Low"], df["Close"].shift(1)
    tr = pd.concat([(high-low), (high-prev_close).abs(), (low-prev_close).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/period, adjust=False).mean()

def backtest(df, bw, atr_c, trail):
    close, open_, high = df["Close"], df["Open"], df["High"]
    ema  = close.ewm(span=50, adjust=False).mean()
    atr  = _atr(df, 14)
    rh   = high.shift(1).rolling(bw).max()
    pos  = pd.Series(0, index=df.index)
    in_t = False; peak = 0.0
    for i in range(bw+1, len(df)):
        p, av, ph, ev = close.iloc[i], atr.iloc[i], rh.iloc[i], ema.iloc[i]
        if pd.isna(ph) or pd.isna(ev) or pd.isna(av): continue
        if in_t:
            peak = max(peak, p)
            if p <= peak*(1-trail): in_t = False
            pos.iloc[i] = 1 if in_t else 0; continue
        if p > ph+atr_c*av and p > open_.iloc[i] and p > ev:
            in_t = True; peak = p
        pos.iloc[i] = 1 if in_t else 0
    return pos

r = get_ohlcv(SYMBOL, FROM_DATE, TO_DATE)
df_raw = pd.DataFrame(r["data"]).rename(columns={"open":"Open","high":"High","low":"Low","close":"Close","date":"Date"})

cash0 = 100_000_000
sep = "─"*72
print(f"\n{'='*72}")
print(f"  TUNE: {SYMBOL}  |  trail × atr_confirm × breakout_window")
print(f"{'='*72}")
print(f"  {'Trail':>6} {'ATR_C':>6} {'BW':>4}  {'Sharpe':>7} {'CAGR%':>7} {'MaxDD%':>7} {'WR%':>6} {'Trades':>7}")
print(sep)

best = None
for trail in [0.03, 0.04, 0.05, 0.06, 0.07]:
    for atr_c in [0.1, 0.2, 0.3, 0.4]:
        for bw in [10, 15, 20, 25]:
            pos = backtest(df_raw, bw, atr_c, trail)
            cash, shares, ep, ea, pk = cash0, 0.0, 0.0, 0.0, 0.0
            trades, eq = [], []
            for i, row in df_raw.iterrows():
                p = row["Close"]; pv = pos[i]
                if shares==0 and pv==1:
                    alloc=cash; shares=alloc*(1-COST)/p; cash-=alloc; ep=p; ea=alloc; pk=p
                elif shares>0 and pv==0:
                    net=shares*p*(1-COST); pnl=net-ea
                    trades.append({"pnl":pnl,"pnl_pct":pnl/ea*100})
                    cash+=net; shares=0.0
                eq.append(cash+shares*p)
            if shares>0:
                p=df_raw["Close"].iloc[-1]; net=shares*p*(1-COST); pnl=net-ea
                trades.append({"pnl":pnl,"pnl_pct":pnl/ea*100}); cash+=net
            if not trades: continue
            bt = {"equity_curve":eq,
                  "equity_timeline":[{"date":d,"equity":e} for d,e in zip(df_raw["Date"],eq)],
                  "trades":[{"pnl":t["pnl"],"pnl_pct":t["pnl_pct"],"entry_date":"","exit_date":""} for t in trades],
                  "initial_capital":cash0,"final_capital":cash,
                  "start_date":df_raw["Date"].iloc[0],"end_date":df_raw["Date"].iloc[-1],"strategy":"BT"}
            m = full_metrics(bt)
            if m["status"]!="ok": continue
            m = m["data"]
            marker = " <--" if m["sharpe"]>0.5 else ""
            print(f"  {trail*100:>5.0f}%  {atr_c:>5.1f}  {bw:>4}  {m['sharpe']:>+7.3f} {m['cagr_pct']:>+7.2f} {m['max_drawdown_pct']:>7.2f} {m['win_rate_pct']:>6.1f} {m['total_trades']:>7}{marker}")
            if best is None or m["sharpe"] > best["sharpe"]:
                best = {**m, "trail":trail, "atr_c":atr_c, "bw":bw}

print(sep)
if best:
    print(f"\n  BEST: trail={best['trail']*100:.0f}%  atr_c={best['atr_c']}  bw={best['bw']}")
    print(f"        Sharpe={best['sharpe']:+.3f}  CAGR={best['cagr_pct']:+.2f}%  MaxDD={best['max_drawdown_pct']:.2f}%  WR={best['win_rate_pct']:.1f}%\n")
