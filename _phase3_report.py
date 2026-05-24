"""Phase 3: Multi-symbol backtest + param sweep on all 13 symbols."""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import logging
logging.basicConfig(level=logging.WARNING)

from harness.multi_backtest import run_all, print_report
from harness.param_sweep import sweep, print_sweep_report
from tools.data_tool import get_symbols

FROM_DATE = "2023-06-01"
TO_DATE   = "2025-05-01"

# ─── 1. Multi-symbol walk-forward backtest ────────────────────────
print("\n" + "=" * 80)
print("  PHASE 3A — Multi-Symbol Walk-Forward Backtest")
print(f"  Period: {FROM_DATE} → {TO_DATE}")
print("=" * 80)

bt_r = run_all(from_date=FROM_DATE, to_date=TO_DATE)
print_report(bt_r["data"])

# ─── 2. Param sweep on each symbol ────────────────────────────────
print("\n" + "=" * 80)
print("  PHASE 3B — Parameter Sweep (cost × RSI thresholds)")
print(f"  Period: {FROM_DATE} → {TO_DATE}")
print("=" * 80)

sym_r = get_symbols()
symbols = sym_r["data"]

sweep_summary = []
for sym in symbols:
    try:
        out = sweep(sym, from_date=FROM_DATE, to_date=TO_DATE, top_n=3)
        sweep_summary.append(out)
        print_sweep_report(out, top_n=3)
    except Exception as e:
        print(f"\n  ERROR sweeping {sym}: {e}")

# ─── 3. Cross-symbol summary ──────────────────────────────────────
print("\n" + "=" * 80)
print("  PHASE 3C — Cross-Symbol Best Params Summary")
print("=" * 80)
sep = "─" * 80
print(f"\n{sep}")
print(f"  {'Symbol':<8} {'Cost%':>6} {'Per':>4} {'OvS':>4} {'OvB':>4}"
      f" {'Sharpe':>7} {'CAGR%':>7} {'MaxDD%':>7} {'WR%':>6}")
print(sep)
for out in sorted(sweep_summary, key=lambda x: (x["best"] or {}).get("sharpe", -99), reverse=True):
    b = out["best"]
    if b:
        print(f"  {out['symbol']:<8} {b['cost_pct']:>6.3f} {b['period']:>4} {b['oversold']:>4}"
              f" {b['overbought']:>4} {b['sharpe']:>+7.3f} {b['cagr_pct']:>+7.2f}"
              f" {b['max_dd_pct']:>7.2f} {b['win_rate_pct']:>6.1f}")
    else:
        print(f"  {out['symbol']:<8}  (no results)")
print(sep)
