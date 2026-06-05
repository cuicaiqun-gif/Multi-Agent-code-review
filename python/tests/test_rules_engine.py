"""规则引擎单元测试 — 无需LLM API Key即可运行。"""

import pytest

from src.rules.engine import RuleEngine, RuleSeverity, Rule, Condition, RuleOperator


@pytest.fixture
def engine():
    return RuleEngine()


class TestRuleEngine:
    def test_engine_initialized(self, engine):
        stats = engine.get_statistics()
        assert stats["total_rules"] >= 0

    def test_evaluate_empty_context(self, engine):
        results = engine.evaluate({})
        assert isinstance(results, list)

    def test_evaluate_clause(self, engine):
        results = engine.evaluate_clause("def process_input(user_input):\n    return user_input")
        assert isinstance(results, list)