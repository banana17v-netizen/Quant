"""
config/llm_config.py
AutoGen LLM config — Claude Sonnet 4.
"""

import os

BASE = {
    "config_list": [
        {
            "model": "claude-sonnet-4-20250514",
            "api_key": os.getenv("ANTHROPIC_API_KEY"),
            "api_type": "anthropic",
        }
    ],
    "temperature": 0.1,
    "max_tokens": 2048,
    "timeout": 120,
    "cache_seed": 42,
}

DATA_AGENT_CONFIG = {**BASE, "temperature": 0.0}
STRATEGY_AGENT_CONFIG = {**BASE, "temperature": 0.1}
RISK_AGENT_CONFIG = {**BASE, "temperature": 0.0}
REPORT_AGENT_CONFIG = {**BASE, "temperature": 0.3}
