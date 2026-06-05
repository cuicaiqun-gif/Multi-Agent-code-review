"""
示例规范代码 — 用于对比测试。

此文件遵循良好的编码规范，无已知安全漏洞。
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


def greet(name: str, greeting: str = "Hello") -> str:
    """Return a greeting message.

    Args:
        name: The name to greet.
        greeting: The greeting word.

    Returns:
        A formatted greeting string.
    """
    if not name:
        raise ValueError("Name cannot be empty")
    return f"{greeting}, {name}!"


class Calculator:
    """A simple calculator with basic operations."""

    def add(self, a: float, b: float) -> float:
        """Add two numbers."""
        return a + b

    def divide(self, a: float, b: float) -> float:
        """Divide two numbers with zero-check."""
        if b == 0:
            raise ValueError("Cannot divide by zero")
        return a / b


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("Running clean module...")
    calc = Calculator()
    result = calc.add(1, 2)
    logger.info("Result: %s", result)
