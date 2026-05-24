"""
harness/orchestrator.py
Pipeline điều phối 4 agents: DataAgent → StrategyAgent → RiskAgent → ReportAgent
"""

import json
import logging
from datetime import datetime
from pathlib import Path

import autogen
from agents.agents import (
    data_agent,
    strategy_agent,
    risk_agent,
    report_agent,
    user_proxy,
)

logger = logging.getLogger("orchestrator")
RESULTS_DIR = Path("data/results")


class QuantHarness:
    """
    Harness điều phối toàn bộ pipeline backtesting RSI.
    DataAgent → StrategyAgent → RiskAgent → ReportAgent
    """

    def __init__(self):
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)

        self.groupchat = autogen.GroupChat(
            agents=[user_proxy, data_agent, strategy_agent, risk_agent, report_agent],
            messages=[],
            max_round=20,
            speaker_selection_method="round_robin",  # tuần tự đúng pipeline
        )
        self.manager = autogen.GroupChatManager(
            groupchat=self.groupchat,
            llm_config=data_agent.llm_config,
        )

    def run(
        self,
        symbol: str,
        from_date: str = "2022-01-01",
        to_date: str = "2024-12-31",
    ) -> dict:
        """
        Chạy full backtest pipeline với RSI auto-optimize.

        Args:
            symbol:    mã cổ phiếu, VD "VCB"
            from_date: "YYYY-MM-DD"
            to_date:   "YYYY-MM-DD"
        """
        logger.info(f"Pipeline start: {symbol} | {from_date} → {to_date}")

        task = f"""
Chạy full RSI backtest pipeline cho:
- Symbol:    {symbol}
- Period:    {from_date} → {to_date}
- Strategy:  RSI Classic (RSI < 30 = BUY, RSI > 70 = SELL)
- Optimizer: auto grid search period 7–21

Thực hiện ĐÚNG thứ tự:
1. DataAgent:     fetch & validate data {symbol}
2. StrategyAgent: optimize RSI period → generate signals → backtest
3. RiskAgent:     tính metrics, flag warnings, đánh giá rủi ro
4. ReportAgent:   báo cáo + khuyến nghị + BACKTEST_COMPLETE

Tất cả giao tiếp bằng JSON.
"""
        user_proxy.initiate_chat(self.manager, message=task)

        result = self._extract_result()
        result["symbol"] = symbol
        result["from_date"] = from_date
        result["to_date"] = to_date
        self._save(result, symbol)
        return result

    def _extract_result(self) -> dict:
        for msg in reversed(self.groupchat.messages):
            if msg.get("name") == "ReportAgent":
                content = msg.get("content", "")
                try:
                    if "```json" in content:
                        raw = content.split("```json")[1].split("```")[0].strip()
                        return json.loads(raw)
                except Exception:
                    pass
        return {"status": "error", "message": "Không tìm thấy kết quả từ ReportAgent"}

    def _save(self, result: dict, symbol: str):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = RESULTS_DIR / f"{symbol}_RSI_{ts}.json"
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2))
        logger.info(f"Saved → {path}")
