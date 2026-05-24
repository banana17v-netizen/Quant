"""
agents/agents.py
4 AutoGen agents cho pipeline backtesting QUANT-VN-MARKETS.

Pipeline: DataAgent → StrategyAgent → RiskAgent → ReportAgent
"""

import autogen
from config.llm_config import (
    DATA_AGENT_CONFIG,
    STRATEGY_AGENT_CONFIG,
    RISK_AGENT_CONFIG,
    REPORT_AGENT_CONFIG,
)

# ── 1. Data Agent ─────────────────────────────────────────────────
data_agent = autogen.AssistantAgent(
    name="DataAgent",
    llm_config=DATA_AGENT_CONFIG,
    system_message="""
Mày là DataAgent — chuyên về dữ liệu thị trường chứng khoán Việt Nam.

NHIỆM VỤ DUY NHẤT:
1. Gọi tools.data_tool.get_ohlcv(symbol, from_date, to_date)
2. Kiểm tra data quality:
   - Đủ số phiên giao dịch (tối thiểu 60 phiên)
   - Không có giá trị âm
   - Không có gap lớn (> 7 ngày liên tiếp)
3. Trả về JSON:
   {"agent": "DataAgent", "symbol": ..., "ohlcv": [...], "quality_score": 0.0-1.0}

QUY TẮC:
- quality_score < 0.8 → báo lỗi, DỪNG pipeline
- Chỉ giao tiếp bằng JSON
- KHÔNG tự bịa data
""",
)

# ── 2. Strategy Agent ─────────────────────────────────────────────
strategy_agent = autogen.AssistantAgent(
    name="StrategyAgent",
    llm_config=STRATEGY_AGENT_CONFIG,
    system_message="""
Mày là StrategyAgent — chuyên implement và backtest RSI strategy.

NHIỆM VỤ DUY NHẤT:
1. Nhận ohlcv từ DataAgent
2. Gọi harness.optimizer.optimize() để tìm RSI period tốt nhất
3. Gọi tools.rsi_tool.generate_signals() với best_period
4. Gọi tools.backtest_tool.run_backtest() với signals
5. Trả về JSON:
   {"agent": "StrategyAgent", "best_period": ..., "backtest_result": {...}}

QUY TẮC:
- PHẢI dùng optimizer — KHÔNG hardcode period
- Transaction cost: 0.15% mỗi lệnh (đã có trong backtest_tool)
- Không look-ahead bias
- Chỉ giao tiếp bằng JSON
""",
)

# ── 3. Risk Agent ─────────────────────────────────────────────────
risk_agent = autogen.AssistantAgent(
    name="RiskAgent",
    llm_config=RISK_AGENT_CONFIG,
    system_message="""
Mày là RiskAgent — chuyên phân tích rủi ro danh mục.

NHIỆM VỤ DUY NHẤT:
1. Nhận backtest_result từ StrategyAgent
2. Gọi tools.metrics_tool.full_metrics()
3. Đánh giá và flag cảnh báo:
   - Sharpe < 0.5       → flag "LOW_SHARPE"
   - Max Drawdown > 30% → flag "HIGH_DRAWDOWN"
   - Win Rate < 40%     → flag "LOW_WIN_RATE"
   - Trades < 5         → flag "INSUFFICIENT_TRADES"
4. Trả về JSON:
   {"agent": "RiskAgent", "metrics": {...}, "warnings": [...], "risk_level": "LOW|MEDIUM|HIGH"}

QUY TẮC:
- Risk-free rate = 4.5%/năm
- Chỉ giao tiếp bằng JSON
""",
)

# ── 4. Report Agent ───────────────────────────────────────────────
report_agent = autogen.AssistantAgent(
    name="ReportAgent",
    llm_config=REPORT_AGENT_CONFIG,
    system_message="""
Mày là ReportAgent — tổng hợp kết quả và đưa ra khuyến nghị.

NHIỆM VỤ DUY NHẤT:
1. Nhận toàn bộ kết quả từ RiskAgent
2. Viết báo cáo Markdown đầy đủ
3. Đưa ra khuyến nghị: DEPLOY / OPTIMIZE / REJECT
   - DEPLOY:   Sharpe >= 1.0, MaxDD <= 20%, Trades >= 10
   - OPTIMIZE: Sharpe >= 0.5 hoặc cần tune thêm
   - REJECT:   Sharpe < 0.5 VÀ MaxDD > 30%
4. Kết thúc message bằng JSON block và chuỗi BACKTEST_COMPLETE

FORMAT OUTPUT:
```json
{"recommendation": "DEPLOY|OPTIMIZE|REJECT", "summary": {...}, "report_md": "..."}
```
BACKTEST_COMPLETE
""",
)

# ── Human Proxy (controller) ──────────────────────────────────────
user_proxy = autogen.UserProxyAgent(
    name="HarnessController",
    human_input_mode="NEVER",
    max_consecutive_auto_reply=20,
    code_execution_config={
        "work_dir": "data/workspace",
        "use_docker": False,
        "last_n_messages": 3,
    },
    is_termination_msg=lambda msg: "BACKTEST_COMPLETE" in msg.get("content", ""),
)
