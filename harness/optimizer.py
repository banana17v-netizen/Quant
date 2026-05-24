"""harness/optimizer.py
Walk-forward optimization cho RSI strategy.

Chia data thành 5 folds theo thời gian:
  Train (folds 1-3) → grid search 36 combinations
  Validate (fold 4)  → chọn params bằng OOS Sharpe
  Test (fold 5)      → đánh giá cuối không bias

Giữ PERIOD_RANGE để backward-compat với harness/eval.py TC007.
"""

import argparse
import json
from datetime import datetime
from itertools import product
from pathlib import Path

from tools.backtest_tool import run_backtest
from tools.data_tool import get_ohlcv
from tools.metrics_tool import full_metrics
from tools.rsi_tool import generate_signals

# ── Parameter grid (4 × 3 × 3 = 36 combinations) ───────────────
RSI_PERIODS = [7, 9, 14, 21]
OVERSOLD_LEVELS = [25, 30, 35]
OVERBOUGHT_LEVELS = [65, 70, 75]
PARAM_GRID = list(product(RSI_PERIODS, OVERSOLD_LEVELS, OVERBOUGHT_LEVELS))

# Backward-compat: eval.py TC007 imports và dùng PERIOD_RANGE
PERIOD_RANGE = range(7, 22)

# ── Walk-forward settings ───────────────────────────────────────
N_FOLDS = 5
N_TRAIN_FOLDS = 3
OOS_SHARPE_MIN = 0.5  # ngưỡng OOS Sharpe để chấp nhận params

# Default params khi không có combination nào qua OOS filter
DEFAULT_PERIOD = 14
DEFAULT_OVERSOLD = 30
DEFAULT_OVERBOUGHT = 70

RESULTS_DIR = Path("data/results")


def _run_fold(
    ohlcv: list[dict],
    period: int,
    oversold: float,
    overbought: float,
) -> dict | None:
    """Chạy backtest trên một fold và trả về metrics. None nếu lỗi."""
    if not ohlcv:
        return None
    try:
        sig_r = generate_signals(
            ohlcv, period=period, oversold=oversold, overbought=overbought
        )
        if sig_r["status"] == "error":
            return None
        bt_r = run_backtest(sig_r["data"])
        if bt_r["status"] == "error":
            return None
        met_r = full_metrics(bt_r["data"])
        if met_r["status"] == "error":
            return None
        return met_r["data"]
    except Exception:
        return None


def _split_folds(ohlcv: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Chia OHLCV thành (train, validate, test) theo thời gian."""
    n = len(ohlcv)
    fold_size = n // N_FOLDS
    train_end = N_TRAIN_FOLDS * fold_size
    val_end = (N_TRAIN_FOLDS + 1) * fold_size
    return ohlcv[:train_end], ohlcv[train_end:val_end], ohlcv[val_end:]


def optimize(
    symbol: str,
    from_date: str,
    to_date: str,
    verbose: bool = True,
) -> dict:
    """
    Walk-forward optimization RSI strategy cho một mã cổ phiếu.

    Args:
        symbol:    mã cổ phiếu, VD "VCB"
        from_date: "YYYY-MM-DD"
        to_date:   "YYYY-MM-DD"
        verbose:   in progress table

    Returns:
        {best_period, best_oversold, best_overbought, best_sharpe,
         best_metrics, is_default, warning, walk_forward, all_results, symbol}
    """
    data_result = get_ohlcv(symbol, from_date, to_date)
    if data_result["status"] == "error":
        raise RuntimeError(f"Khong lay duoc data: {data_result['error']}")
    ohlcv = data_result["data"]

    train, validate, test = _split_folds(ohlcv)

    if verbose:
        sep = "-" * 72
        print(f"\n{sep}")
        print(f"  Walk-Forward Optimization: {symbol}")
        print(sep)
        print(f"  Data:     {len(ohlcv)} bars | {from_date} -> {to_date}")
        print(f"  Train:    {len(train)} bars (folds 1-{N_TRAIN_FOLDS})")
        print(f"  Validate: {len(validate)} bars (fold {N_TRAIN_FOLDS + 1})")
        print(f"  Test:     {len(test)} bars (fold {N_FOLDS})")
        print(
            f"  Grid:     {len(PARAM_GRID)} combinations | OOS threshold > {OOS_SHARPE_MIN}"
        )
        print(sep)
        print(
            f"  {'Period':>6} | {'OvrSld':>6} | {'OvrBt':>6} | "
            f"{'IS Sh':>7} | {'OOS Sh':>7} | {'Trades':>6}"
        )
        print(sep)

    all_results: list[dict] = []
    best_candidate: dict | None = None

    for period, oversold, overbought in PARAM_GRID:
        is_m = _run_fold(train, period, oversold, overbought)
        oos_m = _run_fold(validate, period, oversold, overbought)

        is_sharpe = is_m["sharpe"] if is_m else 0.0
        oos_sharpe = oos_m["sharpe"] if oos_m else 0.0
        is_trades = is_m["total_trades"] if is_m else 0

        entry: dict = {
            "period": period,
            "oversold": oversold,
            "overbought": overbought,
            "is_sharpe": round(is_sharpe, 3),
            "oos_sharpe": round(oos_sharpe, 3),
            "is_metrics": is_m,
            "oos_metrics": oos_m,
        }
        all_results.append(entry)

        passes = oos_sharpe >= OOS_SHARPE_MIN
        if passes and (
            best_candidate is None or oos_sharpe > best_candidate["oos_sharpe"]
        ):
            best_candidate = entry

        if verbose:
            marker = " <" if passes else ""
            print(
                f"  {period:>6} | {oversold:>6} | {overbought:>6} | "
                f"{is_sharpe:>7.3f} | {oos_sharpe:>7.3f} | {is_trades:>6}{marker}"
            )

    if verbose:
        print(sep)

    # ── Select best params or fall back to default ───────────────
    is_default = best_candidate is None
    warning: str | None = None

    if is_default:
        warning = (
            f"No params passed OOS Sharpe > {OOS_SHARPE_MIN}. "
            f"Using default ({DEFAULT_PERIOD}, {DEFAULT_OVERSOLD}, {DEFAULT_OVERBOUGHT})."
        )
        if verbose:
            print(f"\n  [!] {warning}")
        best_candidate = {
            "period": DEFAULT_PERIOD,
            "oversold": DEFAULT_OVERSOLD,
            "overbought": DEFAULT_OVERBOUGHT,
            "is_sharpe": 0.0,
            "oos_sharpe": 0.0,
            "is_metrics": None,
            "oos_metrics": None,
        }

    # ── Evaluate on held-out test fold ───────────────────────────
    assert best_candidate is not None
    test_m = _run_fold(
        test,
        best_candidate["period"],
        best_candidate["oversold"],
        best_candidate["overbought"],
    )
    test_sharpe = test_m["sharpe"] if test_m else 0.0

    if verbose:
        print(
            f"\n  Best: period={best_candidate['period']}, "
            f"oversold={best_candidate['oversold']}, "
            f"overbought={best_candidate['overbought']}"
        )
        print(f"  IS Sharpe   (train):    {best_candidate['is_sharpe']:.3f}")
        print(f"  OOS Sharpe  (validate): {best_candidate['oos_sharpe']:.3f}")
        print(f"  Test Sharpe (test):     {test_sharpe:.3f}")
        if is_default:
            print("  [Default params used — no combination passed OOS filter]")

    result = {
        "symbol": symbol,
        # backward-compat fields
        "best_period": best_candidate["period"],
        "best_sharpe": round(best_candidate["oos_sharpe"], 3),
        "best_metrics": best_candidate["oos_metrics"],
        # new fields
        "best_oversold": best_candidate["oversold"],
        "best_overbought": best_candidate["overbought"],
        "is_default": is_default,
        "warning": warning,
        "walk_forward": {
            "train_bars": len(train),
            "validate_bars": len(validate),
            "test_bars": len(test),
            "is_sharpe": round(best_candidate["is_sharpe"], 3),
            "validate_sharpe": round(best_candidate["oos_sharpe"], 3),
            "test_sharpe": round(test_sharpe, 3),
            "test_metrics": test_m,
        },
        "all_results": all_results,
        "optimized_at": datetime.now().isoformat(),
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"{symbol}_walkforward.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2))
    if verbose:
        print(f"\n  Saved -> {out}")

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Walk-Forward RSI Optimizer")
    parser.add_argument("--symbol", required=True, help="Ma co phieu VD: VCB")
    parser.add_argument("--from-date", default="2022-01-01", help="YYYY-MM-DD")
    parser.add_argument("--to-date", default="2024-12-31", help="YYYY-MM-DD")
    args = parser.parse_args()

    optimize(
        symbol=args.symbol,
        from_date=args.from_date,
        to_date=args.to_date,
    )
