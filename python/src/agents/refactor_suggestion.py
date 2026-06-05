"""
重构建议Agent — 多Agent流水线第四步。

职责：
1. 针对检测出的问题和规范违规生成重构建议
2. 生成代码级语义diff（版本对比）
3. 按优先级排序建议
4. 输出统一diff格式的重构建议
"""

from __future__ import annotations

import difflib
import json
import logging

from langchain_core.messages import HumanMessage, SystemMessage

from ..config import get_llm
from ..pipeline.state import (
    StandardFinding,
    ComplianceStatus,
    CodeReviewState,
    ReviewStatus,
    IssueFinding,
    IssueSeverity,
    RefactorSuggestion,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一名资深代码重构顾问。请根据问题检测和规范检查结果，为代码提供具体的重构建议。

要求：
1. 每个重构建议必须包含原始代码和建议重构后的代码
2. 重构建议应该具体、可操作，附带完整的修复代码
3. 保持代码风格一致性
4. 优先处理Critical和High级别问题

请输出严格的JSON格式（不要输出其他内容）：

{
  "suggestions": [
    {
      "unit_id": "代码单元ID",
      "original_code": "原始代码",
      "refactored_code": "重构后的代码",
      "reason": "重构原因",
      "priority": "critical/high/medium/low",
      "diff": "diff片段"
    }
  ]
}"""


class RefactorSuggestionAgent:
    """重构建议Agent：生成重构建议 + 版本对比 + 优先级排序。"""

    def __init__(self):
        self.llm = None

    def _ensure_llm(self):
        if self.llm is None:
            self.llm = get_llm()

    def __call__(self, state: CodeReviewState) -> dict:
        """LangGraph节点函数：生成重构建议。"""
        logger.info("重构建议Agent开始处理 review_id=%s", state.review_id)

        if not state.issue_findings and not state.standard_findings:
            return {
                "suggestions": [],
                "version_diff": "无需重构",
                "status": ReviewStatus.COMPLETED,
            }

        try:
            self._ensure_llm()
            suggestions = self._generate_suggestions(
                state.code_units,
                state.issue_findings,
                state.standard_findings,
            )

            for missing in state.missing_standards:
                suggestions.append(
                    RefactorSuggestion(
                        unit_id="new",
                        original_code="（缺失）",
                        refactored_code=f"# TODO: 添加{missing}相关实现",
                        reason=f"代码缺少必要的「{missing}」",
                        priority=IssueSeverity.MEDIUM,
                    )
                )

            suggestions.sort(
                key=lambda s: {
                    IssueSeverity.CRITICAL: 0,
                    IssueSeverity.HIGH: 1,
                    IssueSeverity.MEDIUM: 2,
                    IssueSeverity.LOW: 3,
                    IssueSeverity.INFO: 4,
                    IssueSeverity.NONE: 5,
                }[s.priority]
            )

            version_diff = self._generate_version_diff(state.code_units, suggestions)

            needs_human = state.needs_human_review or any(
                s.priority in (IssueSeverity.CRITICAL, IssueSeverity.HIGH) for s in suggestions
            )

            logger.info("重构建议生成完成：%d条建议", len(suggestions))

            return {
                "suggestions": suggestions,
                "version_diff": version_diff,
                "needs_human_review": needs_human,
                "status": (
                    ReviewStatus.AWAITING_HUMAN
                    if needs_human
                    else ReviewStatus.COMPLETED
                ),
            }

        except Exception as e:
            logger.error("重构建议Agent异常: %s", str(e))
            fallback = self._fallback_suggestions(
                state.issue_findings, state.standard_findings
            )
            return {
                "suggestions": fallback,
                "version_diff": "生成失败",
                "status": ReviewStatus.COMPLETED,
                "errors": state.errors + [f"重构建议生成失败: {str(e)}"],
            }

    def _generate_suggestions(
        self,
        code_units: list,
        issue_findings: list[IssueFinding],
        standard_findings: list[StandardFinding],
    ) -> list[RefactorSuggestion]:
        """调用大模型生成重构建议。"""
        unit_map = {u.id: u for u in code_units}

        context_parts = []

        for issue in issue_findings:
            if issue.severity in (IssueSeverity.CRITICAL, IssueSeverity.HIGH, IssueSeverity.MEDIUM):
                unit = unit_map.get(issue.unit_id)
                unit_text = f"{unit.name}: {unit.content}" if unit else "未找到对应代码单元"
                context_parts.append(
                    f"[问题-{issue.severity.value}] 单元ID={issue.unit_id}\n"
                    f"代码内容: {unit_text}\n"
                    f"问题: {issue.description}\n"
                    f"修复提示: {issue.fix_hint}\n"
                    f"CWE: {issue.cwe_id}"
                )

        for std in standard_findings:
            if std.status != ComplianceStatus.PASS:
                unit = unit_map.get(std.unit_id)
                unit_text = f"{unit.name}: {unit.content}" if unit else "未找到对应代码单元"
                context_parts.append(
                    f"[规范-{std.status.value}] 单元ID={std.unit_id}\n"
                    f"代码内容: {unit_text}\n"
                    f"规范: {std.standard}\n"
                    f"问题: {std.issue}\n"
                    f"建议: {std.recommendation}"
                )

        if not context_parts:
            return []

        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    "请根据以下问题和规范违规生成重构建议：\n\n"
                    + "\n\n---\n\n".join(context_parts)
                )
            ),
        ]
        response = self.llm.invoke(messages)
        content = response.content.strip()

        if content.startswith("```"):
            content = content.split("\n", 1)[1]
            if content.endswith("```"):
                content = content[:-3]

        result = json.loads(content)
        suggestions = []
        for item in result.get("suggestions", []):
            try:
                priority = IssueSeverity(item.get("priority", "medium"))
            except ValueError:
                priority = IssueSeverity.MEDIUM
            suggestions.append(
                RefactorSuggestion(
                    unit_id=item.get("unit_id", ""),
                    original_code=item.get("original_code", ""),
                    refactored_code=item.get("refactored_code", ""),
                    reason=item.get("reason", ""),
                    priority=priority,
                    diff=item.get("diff", ""),
                )
            )
        return suggestions

    def _generate_version_diff(
        self, code_units: list, suggestions: list[RefactorSuggestion]
    ) -> str:
        """生成代码级的版本对比（语义diff）。"""
        unit_map = {u.id: u for u in code_units}
        diff_parts = []

        for s in suggestions:
            if s.unit_id == "new":
                diff_parts.append(f"+ [新增] {s.refactored_code}")
                continue

            unit = unit_map.get(s.unit_id)
            title = unit.name if unit else f"单元{s.unit_id}"

            original_lines = s.original_code.splitlines()
            refactored_lines = s.refactored_code.splitlines()

            diff = difflib.unified_diff(
                original_lines,
                refactored_lines,
                fromfile=f"{title} (原始)",
                tofile=f"{title} (重构)",
                lineterm="",
            )
            diff_text = "\n".join(diff)
            if diff_text:
                diff_parts.append(diff_text)

        return "\n\n".join(diff_parts) if diff_parts else "无重构"

    def _fallback_suggestions(
        self,
        issue_findings: list[IssueFinding],
        standard_findings: list[StandardFinding],
    ) -> list[RefactorSuggestion]:
        """LLM失败时的回退方案。"""
        suggestions = []
        for issue in issue_findings:
            if issue.severity in (IssueSeverity.CRITICAL, IssueSeverity.HIGH, IssueSeverity.MEDIUM):
                suggestions.append(
                    RefactorSuggestion(
                        unit_id=issue.unit_id,
                        original_code="",
                        refactored_code=f"# TODO: 修复 {issue.issue_type}\n# {issue.fix_hint}",
                        reason=issue.description or issue.fix_hint,
                        priority=issue.severity,
                    )
                )
        for std in standard_findings:
            if std.status == ComplianceStatus.FAIL:
                suggestions.append(
                    RefactorSuggestion(
                        unit_id=std.unit_id,
                        original_code="",
                        refactored_code=f"# TODO: 符合 {std.standard} 规范\n# {std.recommendation}",
                        reason=f"{std.standard}: {std.issue}",
                        priority=IssueSeverity.HIGH,
                    )
                )
        return suggestions
