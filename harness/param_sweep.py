"""
harness/param_sweep.py
Grid search 2D: RSI params × transaction cost trên từng symbol.
Không dùng walk-forward (để đánh giá sensitivity thuần túy).
"""

import logging
from itertools import product
from pathlib import Path
import json
from datetime import datetime

from tools.backtest_tool import run_backtest
from tools.data_tool import get_ohlcv
from tools.metrics_tool import full_metrics
from tools.rsi_tool import generate_signals

logger = logging.getLogger("param_sweep")
RESULTS_DIR = Path("data/results")

# ── Sweep grids ──────────────────────────────────────────────────
COST_GRID = [0.0005, 0.0010, 0.0015, 0.0020]  # total cost per side
RSI_PERIODS = [7, 9, 14, 21]
OVERSOLD_LEVELS = [20, 25, 30, 35, 40]
OVERBOUGHT_LEVELS = [60, 65, 70, 75, 80]


def sweep(
    symbol: str,
    from_date: str = "2022-01-01",
    to_date: str = "2024-12-31",
    top_n: int = 10,
) -> dict:
    """
    Chạy full grid search cost × RSI params cho 1 symbol.

    Returns:
        {symbol, best, top_n_results, total_combos, from_date, to_date}
    """
    data_r = get_ohlcv(symbol, from_date, to_date)
    if data_r["status"] == "error":
        raise RuntimeError(f"get_ohlcv failed: {data_r['error']}")
    ohlcv = data_r["data"]

    param_grid = list(product(RSI_PERIODS, OVERSOLD_LEVELS, OVERBOUGHT_LEVELS))
    total = len(COST_GRID) * len(param_grid)
    logger.info(
        f"[{symbol}] sweep {total} combos ({len(COST_GRID)} costs × {len(param_grid)} RSI)"
    )

    # Pre-generate signals per RSI combo (independent of cost)
    sig_cache: dict[tuple, list] = {}
    for period, oversold, overbought in param_grid:
        key = (period, oversold, overbought)
        sig_r = generate_signals(
            ohlcv, period=period, oversold=oversold, overbought=overbought
        )
        if sig_r["status"] == "ok":
            sig_cache[key] = sig_r["data"]

    results = []
    for cost in COST_GRID:
        for period, oversold, overbought in param_grid:
            key = (period, oversold, overbought)
            if key not in sig_cache:
                continue
            bt_r = run_backtest(sig_cache[key], total_cost=cost)
            if bt_r["status"] == "error":
                continue
            met_r = full_metrics(bt_r["data"])
            if met_r["status"] == "error":
                continue
            m = met_r["data"]
            results.append(
                {
                    "cost_pct": round(cost * 100, 3),
                    "period": period,
                    "oversold": oversold,
                    "overbought": overbought,
                    "sharpe": m["sharpe"],
                    "cagr_pct": m["cagr_pct"],
                    "max_dd_pct": m["max_drawdown_pct"],
                    "win_rate_pct": m["win_rate_pct"],
                    "total_trades": m["total_trades"],
                    "total_return_pct": m["total_return_pct"],
                }
            )

    results.sort(key=lambda r: r["sharpe"], reverse=True)
    best = results[0] if results else None

    out = {
        "symbol": symbol,
        "from_date": from_date,
        "to_date": to_date,
        "total_combos": total,
        "best": best,
        "top_results": results[:top_n],
        "swept_at": datetime.now().isoformat(),
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{symbol}_sweep.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def print_sweep_report(out: dict, top_n: int = 10) -> None:
    symbol = out["symbol"]
    best = out["best"]
    sep = "─" * 80

    print(f"\n{sep}")
    print(f"  PARAM SWEEP — {symbol}  |  {out['from_date']} → {out['to_date']}")
    print(
        f"  {out['total_combos']} combos  (4 costs × {len(RSI_PERIODS)} periods × "
        f"{len(OVERSOLD_LEVELS)} oversold × {len(OVERBOUGHT_LEVELS)} overbought)"
    )
    print(sep)

    if not best:
        print("  Không có kết quả.")
        return

    print(
        f"  {'Cost%':>6} {'Per':>4} {'OvS':>4} {'OvB':>4}"
        f" {'Sharpe':>7} {'CAGR%':>7} {'MaxDD%':>7} {'WR%':>6} {'Trades':>6}"
    )
    print(sep)
    for r in out["top_results"][:top_n]:
        print(
            f"  {r['cost_pct']:>6.3f} {r['period']:>4} {r['oversold']:>4} {r['overbought']:>4}"
            f" {r['sharpe']:>+7.3f} {r['cagr_pct']:>+7.2f} {r['max_dd_pct']:>7.2f}"
            f" {r['win_rate_pct']:>6.1f} {r['total_trades']:>6}"
        )
    print(sep)

    print(
        f"\n  BEST: cost={best['cost_pct']}%, period={best['period']}, "
        f"oversold={best['oversold']}, overbought={best['overbought']}"
    )
    print(
        f"        Sharpe={best['sharpe']:+.3f}  CAGR={best['cagr_pct']:+.2f}%  "
        f"MaxDD={best['max_dd_pct']:.2f}%  WR={best['win_rate_pct']:.1f}%  "
        f"Trades={best['total_trades']}\n"
    )
