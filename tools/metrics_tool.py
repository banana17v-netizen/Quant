"""
tools/metrics_tool.py
Tính các chỉ số backtest: Sharpe, Max Drawdown, Win Rate, CAGR.
"""

import math
from datetime import datetime
from harness.tool_harness import tool_harness

RISK_FREE_RATE = 0.045  # 4.5%/năm — lãi suất VN


@tool_harness("metrics_full")
def full_metrics(backtest_result: dict) -> dict:
    """
    Tính toàn bộ metrics từ kết quả backtest.

    Args:
        backtest_result: output từ backtest_tool.run_backtest()

    Returns:
        {sharpe, max_drawdown_pct, win_rate_pct, cagr_pct,
         total_trades, profit_trades, loss_trades,
         initial_capital, final_capital, total_return_pct, risk_level}
    """
    curve = backtest_result["equity_curve"]
    trades = backtest_result["trades"]
    d1 = datetime.strptime(backtest_result["start_date"][:10], "%Y-%m-%d")
    d2 = datetime.strptime(backtest_result["end_date"][:10], "%Y-%m-%d")
    years = max((d2 - d1).days / 365.25, 0.01)

    sharpe = _sharpe(curve)
    max_dd = _max_drawdown(curve)
    win_rate = _win_rate(trades)
    cagr = _cagr(curve, years)

    # Đánh giá rủi ro
    if sharpe >= 1.0 and max_dd <= 15:
        risk = "LOW"
    elif sharpe >= 0.5 and max_dd <= 30:
        risk = "MEDIUM"
    else:
        risk = "HIGH"

    total_return = (curve[-1] - curve[0]) / curve[0] * 100 if curve else 0

    return {
        "sharpe": round(sharpe, 3),
        "max_drawdown_pct": round(max_dd, 2),
        "win_rate_pct": round(win_rate, 2),
        "cagr_pct": round(cagr, 2),
        "total_trades": len(trades),
        "profit_trades": sum(1 for t in trades if t.get("pnl", 0) > 0),
        "loss_trades": sum(1 for t in trades if t.get("pnl", 0) <= 0),
        "initial_capital": backtest_result["initial_capital"],
        "final_capital": backtest_result["final_capital"],
        "total_return_pct": round(total_return, 2),
        "risk_level": risk,
    }


def _sharpe(curve: list[float]) -> float:
    if len(curve) < 2:
        return 0.0
    returns = [(curve[i] - curve[i - 1]) / curve[i - 1] for i in range(1, len(curve))]
    avg = sum(returns) / len(returns)
    rf_d = RISK_FREE_RATE / 252
    std = math.sqrt(sum((r - avg) ** 2 for r in returns) / len(returns))
    return (avg - rf_d) / std * math.sqrt(252) if std > 0 else 0.0


def _max_drawdown(curve: list[float]) -> float:
    peak = curve[0]
    max_dd = 0.0
    for v in curve:
        peak = max(peak, v)
        max_dd = max(max_dd, (peak - v) / peak)
    return max_dd * 100


def _win_rate(trades: list[dict]) -> float:
    if not trades:
        return 0.0
    wins = sum(1 for t in trades if t.get("pnl", 0) > 0)
    return wins / len(trades) * 100


def _cagr(curve: list[float], years: float) -> float:
    if not curve or curve[0] <= 0:
        return 0.0
    return ((curve[-1] / curve[0]) ** (1 / years) - 1) * 100
