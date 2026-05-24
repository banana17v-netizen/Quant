"""
main.py — QUANT-VN-MARKETS entrypoint
"""

import argparse
import logging
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)


def run_backtest(symbol: str, from_date: str, to_date: str, rsi_period: int | None):
    """Chạy full pipeline qua AutoGen harness."""
    from harness.orchestrator import QuantHarness

    harness = QuantHarness()
    return harness.run(symbol=symbol, from_date=from_date, to_date=to_date)


def run_optimize_only(symbol: str, from_date: str, to_date: str):
    """Chỉ chạy grid search, không cần AutoGen."""
    from harness.optimizer import optimize

    return optimize(symbol=symbol, from_date=from_date, to_date=to_date)


def run_multi_backtest(from_date: str, to_date: str):
    """Backtest tất cả mã trong data/cache/ song song."""
    from harness.multi_backtest import run_all, print_report

    result = run_all(from_date=from_date, to_date=to_date)
    if result["status"] == "error":
        print(f"\nLoi: {result['error']}")
        return
    print_report(result["data"])


def main():
    parser = argparse.ArgumentParser(description="QUANT-VN-MARKETS RSI Backtest")
    parser.add_argument("--symbol", default=None, help="Mã cổ phiếu VD: VCB")
    parser.add_argument("--from-date", default="2022-01-01", help="YYYY-MM-DD")
    parser.add_argument("--to-date", default="2024-12-31", help="YYYY-MM-DD")
    parser.add_argument(
        "--rsi-period",
        type=int,
        default=None,
        help="RSI period cố định (mặc định: auto-optimize)",
    )
    parser.add_argument(
        "--optimize-only",
        action="store_true",
        help="Chỉ chạy grid search, không chạy AutoGen pipeline",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="all_symbols",
        help="Backtest tất cả mã trong data/cache/ song song",
    )
    args = parser.parse_args()

    if args.all_symbols:
        print(f"""
╔══════════════════════════════════════════╗
║   QUANT-VN-MARKETS — Multi-Symbol Run   ║
╠══════════════════════════════════════════╣
║  Period:    {args.from_date} → {args.to_date}    ║
║  Mode:      parallel (max 4 workers)     ║
╚══════════════════════════════════════════╝
""")
        run_multi_backtest(args.from_date, args.to_date)
        return

    if not args.symbol:
        parser.error("Phải chỉ định --symbol hoặc --all")

    print(f"""
╔══════════════════════════════════════════╗
║       QUANT-VN-MARKETS — RSI Backtest   ║
╠══════════════════════════════════════════╣
║  Symbol:    {args.symbol:<29}║
║  Period:    {args.from_date} → {args.to_date}    ║
║  RSI:       {"auto-optimize (7-21)" if not args.rsi_period else f"fixed period={args.rsi_period}":<29}║
╚══════════════════════════════════════════╝
""")

    if args.optimize_only:
        result = run_optimize_only(args.symbol, args.from_date, args.to_date)
        print(
            f"\nBest RSI period: {result['best_period']} (Sharpe={result['best_sharpe']})"
        )
        return

    result = run_backtest(args.symbol, args.from_date, args.to_date, args.rsi_period)

    print("\nKet qua:")
    print(f"  Recommendation: {result.get('recommendation', 'N/A')}")
    s = result.get("summary", {})
    if s:
        print(f"  Sharpe:         {s.get('sharpe', 'N/A')}")
        print(f"  Max Drawdown:   {s.get('max_drawdown_pct', 'N/A')}%")
        print(f"  Win Rate:       {s.get('win_rate_pct', 'N/A')}%")
        print(f"  CAGR:           {s.get('cagr_pct', 'N/A')}%")
        print(f"  Best RSI period:{s.get('best_period', 'N/A')}")


if __name__ == "__main__":
    main()
