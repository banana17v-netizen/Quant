"""
harness/eval.py
Bộ test cases tự động — chạy sau mỗi session Claude Code.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Windows cp1252 không encode được emoji — force UTF-8
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# ── Mock data dùng chung ─────────────────────────────────────────
def _mock_ohlcv(n: int = 100, seed: int = 42) -> list[dict]:
    """Tạo OHLCV giả để test không cần CSV thật."""
    import random

    random.seed(seed)
    price = 50000.0
    result = []
    for i in range(n):
        chg = random.uniform(-0.025, 0.025)
        price = max(1000.0, price * (1 + chg))
        result.append(
            {
                "date": f"2023-{(i // 22) + 1:02d}-{(i % 22) + 1:02d}",
                "open": round(price * 0.995, 0),
                "high": round(price * 1.015, 0),
                "low": round(price * 0.985, 0),
                "close": round(price, 0),
                "volume": random.randint(500_000, 5_000_000),
            }
        )
    return result


def _mock_ohlcv_1h(n: int = 100, seed: int = 42) -> list[dict]:
    """Mock 1H OHLCV với datetime (dùng cho feature_tool tests)."""
    import random
    from datetime import datetime, timedelta

    random.seed(seed)
    price = 50_000.0
    dt = datetime(2023, 1, 2, 9, 0, 0)
    rows = []
    for _ in range(n):
        chg = random.uniform(-0.025, 0.025)
        price = max(1_000.0, price * (1 + chg))
        rows.append(
            {
                "datetime": dt.strftime("%Y-%m-%d %H:%M:%S"),
                "date": dt.strftime("%Y-%m-%d %H:%M:%S"),
                "open": round(price * 0.995, 0),
                "high": round(price * 1.015, 0),
                "low": round(price * 0.985, 0),
                "close": round(price, 0),
                "volume": random.randint(500_000, 5_000_000),
            }
        )
        dt += timedelta(hours=1)
    return rows


TEST_CASES = [
    {
        "id": "TC001",
        "description": "RSI tool tính đúng — giá trị trong [0, 100]",
        "run": lambda: _test_rsi_range(),
    },
    {
        "id": "TC002",
        "description": "RSI signals chỉ trả về BUY/SELL/HOLD",
        "run": lambda: _test_signal_values(),
    },
    {
        "id": "TC003",
        "description": "Backtest equity curve không âm",
        "run": lambda: _test_equity_non_negative(),
    },
    {
        "id": "TC004",
        "description": "Metrics Sharpe trong khoảng hợp lệ [-5, 10]",
        "run": lambda: _test_sharpe_range(),
    },
    {
        "id": "TC005",
        "description": "Max Drawdown trong [0%, 100%]",
        "run": lambda: _test_drawdown_range(),
    },
    {
        "id": "TC006",
        "description": "Win Rate trong [0%, 100%]",
        "run": lambda: _test_win_rate_range(),
    },
    {
        "id": "TC007",
        "description": "Optimizer trả về period trong range 7–21",
        "run": lambda: _test_optimizer_range(),
    },
    {
        "id": "TC008",
        "description": "Tool harness bắt được exception và trả về status=error",
        "run": lambda: _test_harness_error_handling(),
    },
    {
        "id": "TC009",
        "description": "build_features trả về đủ columns (cyclical, RSI, returns, volume, lag, signal)",
        "run": lambda: _test_feature_columns(),
    },
    {
        "id": "TC010",
        "description": "Cyclical features (sin/cos) nằm trong [-1, 1]",
        "run": lambda: _test_cyclical_range(),
    },
    {
        "id": "TC011",
        "description": "Lag features không look-ahead: prev_close/volume/rsi_14 = bar trước",
        "run": lambda: _test_lag_no_lookahead(),
    },
    {
        "id": "TC012",
        "description": "volume_ratio >= 0",
        "run": lambda: _test_volume_ratio_positive(),
    },
    {
        "id": "TC013",
        "description": "Feature signal chỉ trả về BUY/SELL/HOLD",
        "run": lambda: _test_feature_signals(),
    },
    {
        "id": "TC014",
        "description": "Trailing stop kích hoạt khi giá giảm 3% từ đỉnh",
        "run": lambda: _test_backtest_trailing_stop(),
    },
    {
        "id": "TC015",
        "description": "Cooldown ngăn mở lệnh trong 3 bars sau khi đóng",
        "run": lambda: _test_backtest_cooldown(),
    },
    {
        "id": "TC016",
        "description": "multi_backtest aggregate — sorted by Sharpe desc, top3/bottom3",
        "run": lambda: _test_multi_backtest_aggregation(),
    },
    {
        "id": "TC017",
        "description": "multi_backtest error isolation — 1 symbol fail không dừng toàn bộ",
        "run": lambda: _test_multi_backtest_error_isolation(),
    },
]


def _test_rsi_range():
    from tools.rsi_tool import calculate_rsi

    ohlcv = _mock_ohlcv(60)
    r = calculate_rsi(ohlcv, period=14)
    assert r["status"] == "ok"
    vals = [x["rsi"] for x in r["data"] if x["rsi"] is not None]
    assert all(0 <= v <= 100 for v in vals), f"RSI ngoài [0,100]: {vals}"
    return f"{len(vals)} RSI values, range [{min(vals):.1f}, {max(vals):.1f}]"


def _test_signal_values():
    from tools.rsi_tool import generate_signals

    ohlcv = _mock_ohlcv(80)
    r = generate_signals(ohlcv, period=14)
    assert r["status"] == "ok"
    signals = {x["signal"] for x in r["data"]}
    assert signals <= {"BUY", "SELL", "HOLD"}, f"Signal không hợp lệ: {signals}"
    return f"signals={signals}"


def _test_equity_non_negative():
    from tools.rsi_tool import generate_signals
    from tools.backtest_tool import run_backtest

    ohlcv = _mock_ohlcv(100)
    sigs = generate_signals(ohlcv, period=14)["data"]
    r = run_backtest(sigs)
    assert r["status"] == "ok"
    curve = r["data"]["equity_curve"]
    assert all(v >= 0 for v in curve), "Equity âm!"
    return f"{len(curve)} bars, final={curve[-1]:,.0f}"


def _test_sharpe_range():
    from tools.rsi_tool import generate_signals
    from tools.backtest_tool import run_backtest
    from tools.metrics_tool import full_metrics

    ohlcv = _mock_ohlcv(120)
    sigs = generate_signals(ohlcv, period=14)["data"]
    bt = run_backtest(sigs)["data"]
    r = full_metrics(bt)
    assert r["status"] == "ok"
    sharpe = r["data"]["sharpe"]
    assert -5 <= sharpe <= 10, f"Sharpe ngoài khoảng: {sharpe}"
    return f"sharpe={sharpe}"


def _test_drawdown_range():
    from tools.rsi_tool import generate_signals
    from tools.backtest_tool import run_backtest
    from tools.metrics_tool import full_metrics

    ohlcv = _mock_ohlcv(120)
    sigs = generate_signals(ohlcv, period=14)["data"]
    bt = run_backtest(sigs)["data"]
    r = full_metrics(bt)
    assert r["status"] == "ok"
    dd = r["data"]["max_drawdown_pct"]
    assert 0 <= dd <= 100, f"Drawdown ngoài [0,100]: {dd}"
    return f"max_dd={dd}%"


def _test_win_rate_range():
    from tools.rsi_tool import generate_signals
    from tools.backtest_tool import run_backtest
    from tools.metrics_tool import full_metrics

    ohlcv = _mock_ohlcv(120)
    sigs = generate_signals(ohlcv, period=14)["data"]
    bt = run_backtest(sigs)["data"]
    r = full_metrics(bt)
    assert r["status"] == "ok"
    wr = r["data"]["win_rate_pct"]
    assert 0 <= wr <= 100, f"Win rate ngoài [0,100]: {wr}"
    return f"win_rate={wr}%"


def _test_optimizer_range():
    from harness.optimizer import optimize, PERIOD_RANGE

    ohlcv = _mock_ohlcv(200)
    # Mock get_ohlcv để không cần file CSV thật
    import unittest.mock as mock

    mock_result = {"status": "ok", "data": ohlcv}
    with mock.patch("harness.optimizer.get_ohlcv", return_value=mock_result):
        result = optimize("MOCK", "2023-01-01", "2023-12-31", verbose=False)
    bp = result["best_period"]
    assert PERIOD_RANGE.start <= bp <= PERIOD_RANGE.stop - 1, (
        f"best_period={bp} ngoài range {PERIOD_RANGE}"
    )
    return f"best_period={bp}, best_sharpe={result['best_sharpe']}"


def _test_harness_error_handling():
    from harness.tool_harness import tool_harness

    @tool_harness("test_error_tool", max_retries=1)
    def broken_tool():
        raise ValueError("intentional error")

    r = broken_tool()
    assert r["status"] == "error"
    assert "intentional error" in r["error"]
    return "harness caught exception correctly"


def _test_feature_columns():
    from tools.feature_tool import build_features

    ohlcv = _mock_ohlcv_1h(100)
    r = build_features(ohlcv, period=14)
    assert r["status"] == "ok"
    assert len(r["data"]) == 100
    expected = {
        "hour_sin",
        "hour_cos",
        "dow_sin",
        "dow_cos",
        "month_sin",
        "month_cos",
        "rsi_7",
        "rsi_9",
        "rsi_14",
        "rsi_21",
        "returns_1h",
        "returns_4h",
        "returns_1d",
        "volume_ratio",
        "vol_10",
        "vol_20",
        "prev_rsi_14",
        "prev_close",
        "prev_volume",
        "signal",
    }
    actual = set(r["data"][0].keys())
    missing = expected - actual
    assert not missing, f"Thiếu columns: {missing}"
    return f"{len(r['data'])} rows, {len(actual)} columns"


def _test_cyclical_range():
    from tools.feature_tool import build_features

    ohlcv = _mock_ohlcv_1h(50)
    r = build_features(ohlcv, period=14)
    assert r["status"] == "ok"
    cols = ["hour_sin", "hour_cos", "dow_sin", "dow_cos", "month_sin", "month_cos"]
    for col in cols:
        vals = [row[col] for row in r["data"] if row[col] is not None]
        bad = [v for v in vals if not (-1.0 - 1e-9 <= v <= 1.0 + 1e-9)]
        assert not bad, f"{col} ngoài [-1,1]: {bad[:3]}"
    return "6 cyclical cols OK"


def _test_lag_no_lookahead():
    from tools.feature_tool import build_features

    ohlcv = _mock_ohlcv_1h(60)
    r = build_features(ohlcv, period=14)
    assert r["status"] == "ok"
    rows = r["data"]
    for i in range(1, min(10, len(rows))):
        exp_close = rows[i - 1]["close"]
        exp_vol = rows[i - 1]["volume"]
        assert rows[i]["prev_close"] == exp_close, f"row {i}: prev_close mismatch"
        assert rows[i]["prev_volume"] == exp_vol, f"row {i}: prev_volume mismatch"
    for i in range(16, min(25, len(rows))):
        exp = rows[i - 1]["rsi_14"]
        got = rows[i]["prev_rsi_14"]
        if exp is not None and got is not None:
            assert exp == got, f"row {i}: prev_rsi_14={got} != rsi_14[{i - 1}]={exp}"
    return "lag features correctly shifted"


def _test_volume_ratio_positive():
    from tools.feature_tool import build_features

    ohlcv = _mock_ohlcv_1h(50)
    r = build_features(ohlcv, period=14)
    assert r["status"] == "ok"
    bad = [
        row["volume_ratio"]
        for row in r["data"]
        if row["volume_ratio"] is not None and row["volume_ratio"] < 0
    ]
    assert not bad, f"volume_ratio âm: {bad}"
    return "volume_ratio >= 0"


def _test_feature_signals():
    from tools.feature_tool import build_features

    ohlcv = _mock_ohlcv_1h(80)
    r = build_features(ohlcv, period=14)
    assert r["status"] == "ok"
    sigs = {row["signal"] for row in r["data"]}
    assert sigs <= {"BUY", "SELL", "HOLD"}, f"Signal không hợp lệ: {sigs}"
    return f"signals={sigs}"


def _test_backtest_trailing_stop():
    from tools.backtest_tool import run_backtest

    # Enter tại 100 → peak đạt 110 → price 105 < 110*0.97=106.7 → STOP_LOSS
    signals = [
        {"date": "2023-01-01", "close": 100.0, "rsi": 25.0, "signal": "BUY"},
        {"date": "2023-01-02", "close": 106.0, "rsi": 50.0, "signal": "HOLD"},
        {"date": "2023-01-03", "close": 110.0, "rsi": 50.0, "signal": "HOLD"},
        {"date": "2023-01-04", "close": 105.0, "rsi": 50.0, "signal": "HOLD"},
        {"date": "2023-01-05", "close": 108.0, "rsi": 75.0, "signal": "SELL"},
    ]
    r = run_backtest(signals)
    assert r["status"] == "ok"
    trades = r["data"]["trades"]
    assert len(trades) == 1, f"Expected 1 trade, got {len(trades)}"
    assert trades[0]["exit_type"] == "STOP_LOSS", f"Expected STOP_LOSS: {trades[0]}"
    assert trades[0]["exit_price"] == 105.0
    return f"stop_loss at {trades[0]['exit_price']}, pnl_pct={trades[0]['pnl_pct']}%"


def _test_backtest_cooldown():
    from tools.backtest_tool import run_backtest

    # Đóng lệnh tại bar 1 → cooldown 3 bars (2,3,4) → bar 5 mới được vào lại
    signals = [
        {"date": "2023-01-01", "close": 100.0, "rsi": 25.0, "signal": "BUY"},
        {"date": "2023-01-02", "close": 103.0, "rsi": 75.0, "signal": "SELL"},
        {
            "date": "2023-01-03",
            "close": 100.0,
            "rsi": 25.0,
            "signal": "BUY",
        },  # cooldown
        {
            "date": "2023-01-04",
            "close": 100.0,
            "rsi": 25.0,
            "signal": "BUY",
        },  # cooldown
        {
            "date": "2023-01-05",
            "close": 100.0,
            "rsi": 25.0,
            "signal": "BUY",
        },  # cooldown
        {"date": "2023-01-06", "close": 100.0, "rsi": 25.0, "signal": "BUY"},  # enters
        {"date": "2023-01-07", "close": 104.0, "rsi": 75.0, "signal": "SELL"},
        {"date": "2023-01-08", "close": 104.0, "rsi": 50.0, "signal": "HOLD"},
    ]
    r = run_backtest(signals)
    assert r["status"] == "ok"
    trades = r["data"]["trades"]
    assert len(trades) == 2, (
        f"Expected 2 trades (cooldown enforced), got {len(trades)}: "
        f"{[t.get('entry_date') for t in trades]}"
    )
    return f"{len(trades)} trades, cooldown enforced"


def _test_multi_backtest_aggregation():
    from harness.multi_backtest import run_all
    import unittest.mock as mock

    mock_symbols = {"status": "ok", "data": ["AAA", "BBB", "CCC"]}

    def mock_optimize(symbol, **_):
        sharpes = {"AAA": 1.5, "BBB": 0.8, "CCC": -0.2}
        sh = sharpes.get(symbol, 0.5)
        return {
            "best_period": 14,
            "best_sharpe": sh,
            "best_metrics": {"cagr_pct": sh * 10, "max_drawdown_pct": 15.0},
            "symbol": symbol,
        }

    with (
        mock.patch("harness.multi_backtest.get_symbols", return_value=mock_symbols),
        mock.patch("harness.multi_backtest.optimize", side_effect=mock_optimize),
    ):
        result = run_all("2023-01-01", "2023-12-31")

    assert result["status"] == "ok", f"Expected ok: {result}"
    data = result["data"]
    rows = data["rows"]
    assert len(rows) == 3, f"Expected 3 rows, got {len(rows)}"
    sharpes = [r["sharpe"] for r in rows if r["sharpe"] is not None]
    assert sharpes == sorted(sharpes, reverse=True), f"Not sorted desc: {sharpes}"
    assert data["top3_deploy"][0] == "AAA", (
        f"Top symbol should be AAA: {data['top3_deploy']}"
    )
    return f"3 symbols, sharpes={sharpes}, top={data['top3_deploy']}"


def _test_multi_backtest_error_isolation():
    from harness.multi_backtest import run_all
    import unittest.mock as mock

    mock_symbols = {"status": "ok", "data": ["GOOD", "BAD"]}

    def mock_optimize(symbol, **_):
        if symbol == "BAD":
            raise RuntimeError("CSV not found")
        return {
            "best_period": 14,
            "best_sharpe": 1.2,
            "best_metrics": {"cagr_pct": 12.0, "max_drawdown_pct": 10.0},
            "symbol": symbol,
        }

    with (
        mock.patch("harness.multi_backtest.get_symbols", return_value=mock_symbols),
        mock.patch("harness.multi_backtest.optimize", side_effect=mock_optimize),
    ):
        result = run_all("2023-01-01", "2023-12-31")

    assert result["status"] == "ok", f"Expected ok: {result}"
    data = result["data"]
    assert data["ok_count"] == 1, f"Expected 1 ok: {data['ok_count']}"
    assert data["error_count"] == 1, f"Expected 1 error: {data['error_count']}"
    bad_rows = [r for r in data["rows"] if r["status"] == "error"]
    assert bad_rows[0]["symbol"] == "BAD"
    return f"ok=1, error=1, BAD error='{bad_rows[0]['error']}'"


# ── Runner ───────────────────────────────────────────────────────
def run_eval(threshold: float = 0.875) -> bool:
    passed = 0
    results = []

    for case in TEST_CASES:
        try:
            note = case["run"]()  # type: ignore[operator]
            results.append(
                {
                    "id": case["id"],
                    "passed": True,
                    "note": note,
                    "description": case["description"],
                }
            )
            passed += 1
        except Exception as e:
            results.append(
                {
                    "id": case["id"],
                    "passed": False,
                    "note": str(e),
                    "description": case["description"],
                }
            )

    total = len(TEST_CASES)
    score = passed / total

    print(f"\n{'=' * 55}")
    print("  QUANT-VN-MARKETS Eval — RSI Strategy")
    print(f"{'=' * 55}")
    for r in results:
        icon = "✅" if r["passed"] else "❌"
        print(f"  {icon} [{r['id']}] {r['description']}")
        if r["note"]:
            print(f"       → {r['note']}")
    print(f"{'=' * 55}")
    print(
        f"  Score: {passed}/{total} = {score:.0%}  "
        f"({'✅ PASS' if score >= threshold else '❌ FAIL'})"
    )
    print(f"{'=' * 55}\n")

    return score >= threshold


if __name__ == "__main__":
    ok = run_eval()
    sys.exit(0 if ok else 1)
