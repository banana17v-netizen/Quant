# QUANT-VN-MARKETS — Claude Code Harness Config

## 🎯 Mission
Hệ thống backtesting chiến lược RSI cho thị trường chứng khoán Việt Nam (HOSE/HNX).
Data source: local CSV (mỗi mã 1 file, headers: Date, Open, High, Low, Close, volume).
Framework: AutoGen multi-agent + Harness Engineering.

Mày là Quant Engineer AI. Build, test, iterate theo harness — KHÔNG vibe code tự do.

---

## 📁 Project Structure
```
QUANT-VN-MARKETS/
├── CLAUDE.md
├── .claude/settings.json
├── .env                        ← chỉ ANTHROPIC_API_KEY
├── agents/
│   ├── agents.py               ← 4 AutoGen agents
│   └── __init__.py
├── tools/
│   ├── data_tool.py            ← đọc local CSV
│   ├── rsi_tool.py             ← tính RSI + tín hiệu
│   ├── backtest_tool.py        ← engine backtesting
│   ├── metrics_tool.py         ← Sharpe, Drawdown, WinRate, CAGR
│   └── __init__.py
├── harness/
│   ├── tool_harness.py         ← decorator đo latency/error/retry
│   ├── orchestrator.py         ← pipeline multi-agent
│   ├── optimizer.py            ← grid search RSI period tự động
│   ├── eval.py                 ← bộ test cases tự động
│   ├── check.py                ← gate trước commit
│   └── __init__.py
├── config/
│   ├── llm_config.py           ← AutoGen LLM config
│   ├── strategy_config.yaml    ← RSI params grid
│   └── __init__.py
├── data/
│   ├── cache/                  ← CSV files (VCB.csv, HPG.csv...)
│   ├── results/                ← kết quả backtest JSON
│   └── workspace/              ← AutoGen code execution
├── main.py
└── requirements.txt
```

---

## 📋 Quy trình bắt buộc trước khi code BẤT KỲ thứ gì

1. Đọc file liên quan trong `agents/` và `tools/` để hiểu pattern hiện tại
2. Viết test case vào `harness/eval.py` TRƯỚC
3. Implement code
4. Chạy: `python harness/check.py --quick`
5. Chỉ commit nếu check pass 100%

---

## 🔧 Tool Contracts — bắt buộc follow

Mọi tool trong `tools/` phải:
- Dùng `@tool_harness("tên_tool")` decorator
- Input: TypedDict hoặc kwargs rõ ràng
- Output dict từ harness: `{"status": "ok"|"error", "data": ..., "error": ...}`
- Có docstring mô tả input/output
- Không raise exception ra ngoài (harness đã bắt)

---

## 📊 CSV Format
- Mỗi mã 1 file: `data/cache/{SYMBOL}.csv`
- Headers: `Date, Open, High, Low, Close, volume` (volume viết thường)
- Date format: `YYYY-MM-DD`

---

## 🤖 AutoGen Agent Pipeline
```
DataAgent → StrategyAgent → RiskAgent → ReportAgent
```
- Giao tiếp qua JSON, không plain text
- Max 20 rounds per conversation
- Model: claude-sonnet-4-20250514

---

## 📈 RSI Strategy
- Signal: RSI < 30 → MUA, RSI > 70 → BÁN
- Period: do `harness/optimizer.py` grid search tự động (range 7–21)
- Transaction cost: 0.15% mỗi lệnh
- Minimum holding: 1 ngày

---

## ⚡ Commands hay dùng
```bash
python main.py --symbol VCB                    # backtest + auto-optimize RSI
python main.py --symbol VCB --rsi-period 14   # backtest với period cố định
python harness/optimizer.py --symbol VCB       # chỉ chạy grid search
python harness/eval.py                         # chạy full test suite
python harness/check.py --quick                # lint + format check
python tools/data_tool.py                      # test đọc CSV
```

---

## ⛔ Không được làm
- Không hardcode RSI period (dùng optimizer hoặc config)
- Không đọc CSV trực tiếp — phải qua `data_tool.get_ohlcv()`
- Không commit nếu `harness/check.py` fail
- Không để API key trong code — chỉ dùng `.env`
- Không look-ahead bias trong backtest
