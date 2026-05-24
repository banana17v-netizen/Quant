"""
harness/tool_harness.py
Decorator wrap tool với đo latency, retry, structured output.
"""

import time
import traceback
import logging
from functools import wraps
from typing import Callable, Any

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("tool_harness")


def tool_harness(name: str, max_retries: int = 3, timeout_ms: int = 10000):
    """
    Wrap tool với:
    - Structured output: {status, data, error, latency_ms, tool, attempt}
    - Auto retry với exponential backoff
    - Logging tự động
    - Timeout warning
    """

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs) -> dict[str, Any]:
            attempt = 0
            last_error = None

            while attempt < max_retries:
                start = time.time()
                attempt += 1
                try:
                    result = fn(*args, **kwargs)
                    latency = round((time.time() - start) * 1000)

                    if latency > timeout_ms:
                        logger.warning(f"[{name}] Slow: {latency}ms > {timeout_ms}ms")

                    logger.info(f"[{name}] OK | attempt={attempt} | {latency}ms")
                    return {
                        "status": "ok",
                        "data": result,
                        "error": None,
                        "latency_ms": latency,
                        "tool": name,
                        "attempt": attempt,
                    }

                except Exception as e:
                    last_error = e
                    latency = round((time.time() - start) * 1000)
                    logger.warning(
                        f"[{name}] FAIL attempt={attempt}/{max_retries} "
                        f"| {latency}ms | {type(e).__name__}: {e}"
                    )
                    if attempt < max_retries:
                        time.sleep(0.5 * attempt)

            logger.error(f"[{name}] All {max_retries} attempts failed")
            return {
                "status": "error",
                "data": None,
                "error": str(last_error),
                "trace": traceback.format_exc(),
                "latency_ms": -1,
                "tool": name,
                "attempt": attempt,
            }

        wrapper._is_harnessed = True  # type: ignore[attr-defined]
        wrapper._tool_name = name  # type: ignore[attr-defined]
        return wrapper

    return decorator
