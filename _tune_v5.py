import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
import logging; logging.basicConfig(level=logging.WARNING)
import pandas as pd
from tools.data_tool import get_ohlcv
from tools.metrics_tool import full_metrics

FROM, TO, COST = "2023-06-01", "2025-05-01", 0.0015

def _atr(df, p):
    h,l,pc = df["High"],df["Low"],df["Close"].shift(1)
    tr = pd.concat([(h-l),(h-pc).abs(),(l-pc).abs()],axis=1).max(axis=1)
    return tr.ewm(alpha=1/p,adjust=False).mean()

def backtest(df, bw, ema_f, slope_b, atr_c, trail, hard, cool):
    close,open_,high = df["Close"],df["Open"],df["High"]
    ema  = close.ewm(span=ema_f,adjust=False).mean()
    atr  = _atr(df,7)
    rh   = high.shift(1).rolling(bw).max()
    ref  = ema.shift(slope_b)
    pos  = pd.Series(0,index=df.index)
    in_t,pk,ep,cd = False,0.,0.,0
    for i in range(bw+1,len(df)):
        p,av,ph,ef,er = close.iloc[i],atr.iloc[i],rh.iloc[i],ema.iloc[i],ref.iloc[i]
        if pd.isna(ph) or pd.isna(ef) or pd.isna(er) or pd.isna(av): continue
        if in_t:
            pk=max(pk,p)
            if p<=pk*(1-trail) or p<=ep*(1-hard): in_t=False; cd=cool
            pos.iloc[i]=1 if in_t else 0; continue
        if cd>0: cd-=1; continue
        if p>ph+atr_c*av and p>open_.iloc[i] and p>ef and ef>er:
            in_t=True; pk=p; ep=p
        pos.iloc[i]=1 if in_t else 0
    return pos

r = get_ohlcv("FPT",FROM,TO)
df = pd.DataFrame(r["data"]).rename(columns={"open":"Open","high":"High","low":"Low","close":"Close","date":"Date"})
C0 = 100_000_000

best=None
print(f"\n{'trail':>5} {'hard':>5} {'cool':>5} {'slope':>6} {'atr_c':>6}  {'Sharpe':>7} {'MaxDD%':>7} {'WR%':>6}")
print("─"*65)
for trail in [0.04,0.05,0.06]:
  for hard in [0.04,0.05,0.06]:
    for cool in [10,15,20]:
      for slope_b in [10,15,20]:
        for atr_c in [0.2,0.4,0.6]:
          pos=backtest(df,20,50,slope_b,atr_c,trail,hard,cool)
          cash,sh,ep,ea,pk=C0,0.,0.,0.,0.
          trades,eq=[],[]
          for i,row in df.iterrows():
            p=row["Close"];pv=pos[i]
            if sh==0 and pv==1:
              alloc=cash;sh=alloc*(1-COST)/p;cash-=alloc;ep=p;ea=alloc
            elif sh>0 and pv==0:
              net=sh*p*(1-COST);pnl=net-ea;trades.append({"pnl":pnl,"pnl_pct":pnl/ea*100});cash+=net;sh=0.
            eq.append(cash+sh*p)
          if sh>0:
            p=df["Close"].iloc[-1];net=sh*p*(1-COST);pnl=net-ea
            trades.append({"pnl":pnl,"pnl_pct":pnl/ea*100});cash+=net
          if len(trades)<3: continue
          bt={"equity_curve":eq,"equity_timeline":[{"date":d,"equity":e} for d,e in zip(df["Date"],eq)],
              "trades":[{"pnl":t["pnl"],"pnl_pct":t["pnl_pct"],"entry_date":"","exit_date":""} for t in trades],
              "initial_capital":C0,"final_capital":cash,"start_date":df["Date"].iloc[0],"end_date":df["Date"].iloc[-1],"strategy":"BT"}
          m=full_metrics(bt)
          if m["status"]!="ok": continue
          m=m["data"]
          mk=" <--" if m["sharpe"]>0.3 and m["max_drawdown_pct"]<20 else ""
          if mk: print(f" {trail*100:>4.0f}%  {hard*100:>4.0f}%  {cool:>5}  {slope_b:>6}  {atr_c:>6}  {m['sharpe']:>+7.3f} {m['max_drawdown_pct']:>7.2f} {m['win_rate_pct']:>6.1f}{mk}")
          if best is None or m["sharpe"]>best["s"]:
            best={"s":m["sharpe"],"dd":m["max_drawdown_pct"],"wr":m["win_rate_pct"],"trail":trail,"hard":hard,"cool":cool,"slope":slope_b,"atr_c":atr_c,"cagr":m["cagr_pct"]}

print("─"*65)
if best:
    print(f"\nBEST: trail={best['trail']*100:.0f}% hard={best['hard']*100:.0f}% cool={best['cool']} slope={best['slope']} atr_c={best['atr_c']}")
    print(f"      Sharpe={best['s']:+.3f}  CAGR={best['cagr']:+.2f}%  MaxDD={best['dd']:.2f}%  WR={best['wr']:.1f}%")
