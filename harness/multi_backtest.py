"""
harness/multi_backtest.py
Backtest tất cả mã trong data/cache/ song song, aggregate kết quả.
"""

import csv
import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from harness.optimizer import optimize
from harness.tool_harness import tool_harness
from tools.backtest_tool import run_backtest
from tools.data_tool import get_ohlcv, get_symbols
from tools.metrics_tool import full_metrics
from tools.rsi_tool import generate_signals

logger = logging.getLogger("multi_backtest")
RESULTS_DIR = Path("data/results")


def _recommendation(sharpe: float, max_dd: float) -> str:
    if sharpe >= 1.0 and max_dd <= 20.0:
        return "DEPLOY"
    if sharpe < 0.0 or max_dd > 50.0:
        return "REJECT"
    return "REVIEW"


def _backtest_one(symbol: str, from_date: str, to_date: str) -> dict:
    """Walk-forward optimize rồi backtest full-period với best params. Không raise."""
    try:
        opt = optimize(
            symbol=symbol, from_date=from_date, to_date=to_date, verbose=False
        )
        period = opt["best_period"]
        oversold = opt["best_oversold"]
        overbought = opt["best_overbought"]

        # Backtest full-period với best params để có metrics thực
        data_r = get_ohlcv(symbol, from_date, to_date)
        if data_r["status"] == "error":
            raise RuntimeError(data_r["error"])

        sig_r = generate_signals(
            data_r["data"], period=period, oversold=oversold, overbought=overbought
        )
        if sig_r["status"] == "error":
            raise RuntimeError(sig_r["error"])

        bt_r = run_backtest(sig_r["data"])
        if bt_r["status"] == "error":
            raise RuntimeError(bt_r["error"])

        met_r = full_metrics(bt_r["data"])
        if met_r["status"] == "error":
            raise RuntimeError(met_r["error"])

        m = met_r["data"]
        return {
            "symbol": symbol,
            "best_period": period,
            "oversold": oversold,
            "overbought": overbought,
            "sharpe": m["sharpe"],
            "cagr": m["cagr_pct"],
            "max_dd": m["max_drawdown_pct"],
            "win_rate": m["win_rate_pct"],
            "total_trades": m["total_trades"],
            "total_return": m["total_return_pct"],
            "oos_sharpe": round(opt["best_sharpe"], 3),
            "is_default": opt.get("is_default", False),
            "recommendation": _recommendation(m["sharpe"], m["max_drawdown_pct"]),
            "status": "ok",
            "error": None,
        }
    except Exception as e:
        logger.warning(f"[{symbol}] FAIL: {e}")
        return {
            "symbol": symbol,
            "best_period": None,
            "oversold": None,
            "overbought": None,
            "sharpe": None,
            "cagr": None,
            "max_dd": None,
            "win_rate": None,
            "total_trades": None,
            "total_return": None,
            "oos_sharpe": None,
            "is_default": None,
            "recommendation": "ERROR",
            "status": "error",
            "error": str(e),
        }


@tool_harness("multi_backtest")
def run_all(from_date: str = "2022-01-01", to_date: str = "2024-12-31") -> dict:
    """
    Backtest tất cả mã trong data/cache/ song song (max 4 workers).

    Args:
        from_date: "YYYY-MM-DD"
        to_date:   "YYYY-MM-DD"

    Returns:
        {rows, top3_deploy, bottom3_reject, total_symbols,
         ok_count, error_count, saved_csv, saved_json}
    """
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    sym_r = get_symbols()
    if sym_r["status"] == "error":
        raise RuntimeError(f"Không lấy được danh sách mã: {sym_r['error']}")
    symbols: list[str] = sym_r["data"]

    logger.info(f"Multi-backtest: {len(symbols)} symbols | {from_date} → {to_date}")

    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            pool.submit(_backtest_one, sym, from_date, to_date): sym for sym in symbols
        }
        for future in as_completed(futures):
            sym = futures[future]
            try:
                row = future.result()
            except Exception as e:
                row = {
                    "symbol": sym,
                    "best_period": None,
                    "oversold": None,
                    "overbought": None,
                    "sharpe": None,
                    "cagr": None,
                    "max_dd": None,
                    "win_rate": None,
                    "total_trades": None,
                    "total_return": None,
                    "oos_sharpe": None,
                    "is_default": None,
                    "recommendation": "ERROR",
                    "status": "error",
                    "error": str(e),
                }
            rows.append(row)
            logger.info(f"  [{sym}] {row['recommendation']} | sharpe={row['sharpe']}")

    rows.sort(
        key=lambda r: r["sharpe"] if r["sharpe"] is not None else float("-inf"),
        reverse=True,
    )

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = RESULTS_DIR / f"all_symbols_{ts}.csv"
    json_path = RESULTS_DIR / f"all_symbols_{ts}.json"

    fieldnames = [
        "symbol",
        "best_period",
        "oversold",
        "overbought",
        "sharpe",
        "cagr",
        "max_dd",
        "win_rate",
        "total_trades",
        "total_return",
        "oos_sharpe",
        "is_default",
        "recommendation",
        "status",
        "error",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    ok_rows = [r for r in rows if r["status"] == "ok"]
    top3 = [r["symbol"] for r in ok_rows[:3]]
    bottom3 = [r["symbol"] for r in ok_rows[max(0, len(ok_rows) - 3) :]]

    output = {
        "rows": rows,
        "top3_deploy": top3,
        "bottom3_reject": bottom3,
        "total_symbols": len(symbols),
        "ok_count": len(ok_rows),
        "error_count": len(rows) - len(ok_rows),
        "saved_csv": str(csv_path),
        "saved_json": str(json_path),
    }
    json_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return output


def print_report(data: dict) -> None:
    """In bảng so sánh và summary report ra stdout."""
    rows = data["rows"]
    sep = "─" * 88

    print(f"\n{sep}")
    print(
        f"  {'Symbol':<12} {'P':>3} {'OvS':>4} {'OvB':>4}"
        f" {'Sharpe':>7} {'CAGR%':>7} {'MaxDD%':>7} {'WR%':>6} {'Trades':>6}"
        f"  {'Rec':<8}  OOS_ok"
    )
    print(sep)
    for r in rows:
        period = str(r["best_period"]) if r["best_period"] is not None else "—"
        oversold = str(r.get("oversold")) if r.get("oversold") is not None else "—"
        overbought = (
            str(r.get("overbought")) if r.get("overbought") is not None else "—"
        )
        sharpe = f"{r['sharpe']:+.3f}" if r["sharpe"] is not None else "—"
        cagr = f"{r['cagr']:+.2f}" if r["cagr"] is not None else "—"
        max_dd = f"{r['max_dd']:.2f}" if r["max_dd"] is not None else "—"
        wr = f"{r.get('win_rate', 0):.1f}" if r.get("win_rate") is not None else "—"
        trades = str(r.get("total_trades", "—"))
        rec = r["recommendation"]
        oos_ok = (
            "NO"
            if r.get("is_default")
            else ("YES" if r.get("oos_sharpe") is not None else "—")
        )
        marker = (
            " <" if rec == "DEPLOY" else (" x" if rec in ("REJECT", "ERROR") else "")
        )
        print(
            f"  {r['symbol']:<12} {period:>3} {oversold:>4} {overbought:>4}"
            f" {sharpe:>7} {cagr:>7} {max_dd:>7} {wr:>6} {trades:>6}"
            f"  {rec:<8}{marker}  {oos_ok}"
        )
    print(sep)

    deploy = [r["symbol"] for r in rows if r["recommendation"] == "DEPLOY"]
    reject = [r["symbol"] for r in rows if r["recommendation"] in ("REJECT", "ERROR")]
    print(f"\n  TOP DEPLOY:    {', '.join(deploy) or '(none)'}")
    print(f"  BOTTOM REJECT: {', '.join(reject) or '(none)'}")
    print(
        f"\n  Total: {data['total_symbols']} symbols | "
        f"OK: {data['ok_count']} | Error: {data['error_count']}"
    )
    print(f"  CSV:  {data['saved_csv']}")
    print(f"  JSON: {data['saved_json']}\n")
