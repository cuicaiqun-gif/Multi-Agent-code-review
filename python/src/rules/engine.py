"""
规则引擎 — 基于自定义DSL的法律规则检查系统。

设计思路：
1. 规则定义：YAML/dict格式，支持条件组合和优先级
2. 规则执行：按优先级顺序匹配，支持短路评估
3. 规则结果：返回匹配的规则列表和处理建议
4. 可扩展：支持自定义规则加载和热更新

面试亮点：
- 与Drools等Java规则引擎的设计思路对比
- 前向链推理 vs 后向链推理
- Rete算法基础原理
"""

from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

logger = logging.getLogger(__name__)


class RuleOperator(str, Enum):
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    MATCHES = "matches"
    GREATER_THAN = "gt"
    LESS_THAN = "lt"
    EQUALS = "eq"
    IN = "in"
    AND = "and"
    OR = "or"


class RuleSeverity(str, Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"


@dataclass
class Condition:
    """规则条件"""
    field: str
    operator: RuleOperator
    value: Any
    sub_conditions: list["Condition"] = field(default_factory=list)

    def evaluate(self, context: dict) -> bool:
        if self.operator == RuleOperator.AND:
            return all(c.evaluate(context) for c in self.sub_conditions)
        if self.operator == RuleOperator.OR:
            return any(c.evaluate(context) for c in self.sub_conditions)

        actual = context.get(self.field, "")
        if isinstance(actual, str):
            actual_lower = actual.lower()
        else:
            actual_lower = actual

        if self.operator == RuleOperator.CONTAINS:
            return self.value in str(actual)
        if self.operator == RuleOperator.NOT_CONTAINS:
            return self.value not in str(actual)
        if self.operator == RuleOperator.MATCHES:
            return bool(re.search(self.value, str(actual)))
        if self.operator == RuleOperator.GREATER_THAN:
            return float(actual) > float(self.value)
        if self.operator == RuleOperator.LESS_THAN:
            return float(actual) < float(self.value)
        if self.operator == RuleOperator.EQUALS:
            return str(actual) == str(self.value)
        if self.operator == RuleOperator.IN:
            return str(actual) in self.value

        return False


@dataclass
class Rule:
    """单条规则"""
    id: str
    name: str
    description: str
    condition: Condition
    severity: RuleSeverity
    category: str
    action: str
    priority: int = 0
    enabled: bool = True
    metadata: dict = field(default_factory=dict)


@dataclass
class RuleResult:
    """规则执行结果"""
    rule_id: str
    rule_name: str
    matched: bool
    severity: RuleSeverity
    message: str
    action: str
    metadata: dict = field(default_factory=dict)


class RuleEngine:
    """
    合同审查规则引擎。

    支持：
    - 规则注册与管理
    - 条件组合（AND/OR）
    - 优先级排序
    - 分类执行
    - 自定义动作
    """

    def __init__(self):
        self._rules: dict[str, Rule] = {}
        self._actions: dict[str, Callable] = {}
        self._load_default_rules()

    def register_rule(self, rule: Rule) -> None:
        self._rules[rule.id] = rule
        logger.debug("注册规则: %s (%s)", rule.id, rule.name)

    def register_action(self, name: str, func: Callable) -> None:
        self._actions[name] = func

    def remove_rule(self, rule_id: str) -> None:
        self._rules.pop(rule_id, None)

    def evaluate(
        self,
        context: dict,
        category: str | None = None,
    ) -> list[RuleResult]:
        """
        执行规则引擎评估。

        Args:
            context: 待检查的上下文（通常包含条款内容）
            category: 可选的规则类别过滤
        """
        rules = sorted(self._rules.values(), key=lambda r: -r.priority)

        if category:
            rules = [r for r in rules if r.category == category]

        rules = [r for r in rules if r.enabled]

        results = []
        for rule in rules:
            matched = rule.condition.evaluate(context)
            if matched:
                results.append(
                    RuleResult(
                        rule_id=rule.id,
                        rule_name=rule.name,
                        matched=True,
                        severity=rule.severity,
                        message=rule.description,
                        action=rule.action,
                        metadata=rule.metadata,
                    )
                )
        return results

    def evaluate_clause(self, clause_content: str, clause_title: str = "") -> list[RuleResult]:
        """便捷方法：评估单个条款。"""
        context = {
            "content": clause_content,
            "title": clause_title,
            "full_text": f"{clause_title} {clause_content}",
        }
        return self.evaluate(context)

    def get_rules_by_category(self, category: str) -> list[Rule]:
        return [r for r in self._rules.values() if r.category == category]

    def get_statistics(self) -> dict:
        total = len(self._rules)
        by_severity = {}
        by_category = {}
        for r in self._rules.values():
            by_severity[r.severity.value] = by_severity.get(r.severity.value, 0) + 1
            by_category[r.category] = by_category.get(r.category, 0) + 1
        return {
            "total_rules": total,
            "by_severity": by_severity,
            "by_category": by_category,
        }

    def _load_default_rules(self) -> None:
        """加载默认的代码审查规则（暂为空）。"""
        default_rules = []
        for rule in default_rules:
            self.register_rule(rule)
        logger.info("已加载 %d 条默认规则", len(default_rules))
