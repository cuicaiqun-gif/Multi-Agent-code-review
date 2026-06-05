"""
规范检查Agent — 多Agent流水线第三步。

职责：
1. 基于规则引擎检查代码规范（PEP8、命名规范、类型注解、文档字符串）
2. 与安全标准进行合规比对（OWASP、CWE）
3. 检测缺失的规范要求（异常处理、输入校验、日志记录等）
4. 输出规范检查报告

检查维度：
- PEP8 / Google Python Style Guide
- OWASP Top 10 安全规范
- CWE 常见弱点
- 代码可维护性规范
"""

from __future__ import annotations

import json
import logging

from langchain_core.messages import HumanMessage, SystemMessage

from ..config import get_llm
from ..pipeline.state import (
    CodeUnit,
    CodeUnitCategory,
    StandardFinding,
    ComplianceStatus,
    CodeReviewState,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一名代码规范与合规检查专家。请对代码进行规范性和合规性检查。

检查依据：
1. PEP8 / Google Python Style Guide（如适用）
2. OWASP Top 10 安全规范
3. CWE 常见弱点目录
4. 代码可维护性最佳实践

请输出严格的JSON格式（不要输出其他内容）：

{
  "findings": [
    {
      "unit_id": "代码单元ID",
      "status": "pass/fail/warning",
      "standard": "相关规范名称",
      "issue": "规范问题描述",
      "recommendation": "改进建议",
      "line_number": 所在行号
    }
  ],
  "missing_standards": ["缺失的规范要求列表"],
  "overall_compliance": "pass/fail/warning/needs_review"
}

合规状态说明：
- pass: 符合规范要求
- fail: 违反规范（必须修复）
- warning: 存在潜在问题（建议修复）
- needs_review: 需要进一步审查"""


# ── 规范规则定义 ──────────────────────────────────────────────

REQUIRED_PATTERNS = {
    "python": [
        "异常处理",
        "输入校验",
        "类型注解",
        "文档字符串",
        "日志记录",
        "安全导入",
    ],
    "javascript": [
        "输入校验",
        "错误处理",
        "严格模式",
        "依赖安全检查",
    ],
    "java": [
        "异常处理",
        "输入校验",
        "日志记录",
        "资源释放",
    ],
    "go": [
        "错误处理",
        "输入校验",
        "资源释放",
        "并发安全",
    ],
}

STANDARD_RULES = [
    {
        "name": "missing_type_hints",
        "patterns": [r"^def\s+\w+\s*\([^)]*\)(?![^:]*->).*:$"],
        "standard": "PEP484",
        "issue": "函数缺少类型注解，降低代码可读性和IDE支持",
        "status": ComplianceStatus.WARNING,
    },
    {
        "name": "missing_docstring",
        "patterns": [r"^def\s+\w+.*:\s*\n(?![\s\"\']*([\"\']{3}|r[\"\']{3}))"],
        "standard": "PEP257",
        "issue": "函数缺少文档字符串",
        "status": ComplianceStatus.WARNING,
    },
    {
        "name": "bare_except",
        "patterns": [r"except\s*:\s*$"],
        "standard": "PEP8",
        "issue": "使用裸except捕获所有异常，可能掩盖系统级错误",
        "status": ComplianceStatus.FAIL,
    },
    {
        "name": "unused_import",
        "patterns": [r"^import\s+\w+\s*$"],
        "standard": "PEP8",
        "issue": "可能存在未使用的导入",
        "status": ComplianceStatus.WARNING,
    },
    {
        "name": "hardcoded_ip",
        "patterns": [r"\b(?:\d{1,3}\.){3}\d{1,3}\b"],
        "standard": "OWASP-A05",
        "issue": "代码中硬编码IP地址，不利于部署和环境切换",
        "status": ComplianceStatus.WARNING,
    },
    {
        "name": "todo_fixme",
        "patterns": [r"#\s*(TODO|FIXME|HACK|XXX|BUG)"],
        "standard": "Code-Quality",
        "issue": "代码中存在TODO/FIXME标记，表示未完成的工作",
        "status": ComplianceStatus.WARNING,
    },
    {
        "name": "print_debug",
        "patterns": [r"\bprint\s*\("],
        "standard": "Logging-Best-Practice",
        "issue": "使用print输出调试信息，生产环境应使用日志框架",
        "status": ComplianceStatus.WARNING,
    },
    {
        "name": "mutable_default_arg",
        "patterns": [r"def\s+\w+\s*\([^)]*=\s*(\[\s*\]|\{\s*\})"],
        "standard": "Python-Best-Practice",
        "issue": "使用可变对象（list/dict）作为默认参数，可能导致意外行为",
        "status": ComplianceStatus.FAIL,
    },
]


class StandardCheckAgent:
    """规范检查Agent：规则规范检查 + 大模型合规分析。"""

    def __init__(self):
        self.llm = None

    def _ensure_llm(self):
        if self.llm is None:
            self.llm = get_llm()

    def __call__(self, state: CodeReviewState) -> dict:
        """LangGraph节点函数：执行规范检查。"""
        logger.info("规范检查Agent开始处理 review_id=%s", state.review_id)

        if not state.code_units:
            return {
                "standard_findings": [],
                "overall_compliance": ComplianceStatus.NEEDS_REVIEW,
                "missing_standards": [],
            }

        try:
            rule_findings = self._rule_based_check(state.code_units)
            missing = self._check_missing_standards(
                state.code_units, state.language
            )

            self._ensure_llm()
            llm_findings = self._llm_standard_check(
                state.code_units, state.language
            )

            all_findings = rule_findings + llm_findings
            overall = self._calculate_overall_compliance(all_findings, missing)

            logger.info(
                "规范检查完成：%d个发现，%d个缺失规范，整体合规=%s",
                len(all_findings), len(missing), overall.value,
            )

            return {
                "standard_findings": all_findings,
                "missing_standards": missing,
                "overall_compliance": overall,
            }

        except Exception as e:
            logger.error("规范检查Agent异常: %s", str(e))
            rule_findings = self._rule_based_check(state.code_units)
            missing = self._check_missing_standards(state.code_units, state.language)
            return {
                "standard_findings": rule_findings,
                "missing_standards": missing,
                "overall_compliance": ComplianceStatus.NEEDS_REVIEW,
                "errors": state.errors + [f"规范检查LLM分析失败: {str(e)}"],
            }

    def _rule_based_check(self, units: list[CodeUnit]) -> list[StandardFinding]:
        """基于规则引擎的规范检查。"""
        import re as re_module
        findings = []
        for unit in units:
            for rule in STANDARD_RULES:
                for pattern in rule["patterns"]:
                    for match in re_module.finditer(pattern, unit.content, re_module.MULTILINE):
                        findings.append(
                            StandardFinding(
                                unit_id=unit.id,
                                status=rule["status"],
                                standard=rule["standard"],
                                issue=rule["issue"],
                                recommendation=f"建议修改单元「{unit.name}」中的相关代码",
                                line_number=unit.line_start + unit.content[:match.start()].count("\n"),
                            )
                        )
                        break
        return findings

    def _check_missing_standards(
        self, units: list[CodeUnit], language: str
    ) -> list[str]:
        """检查是否缺少必要的规范要求。"""
        required = REQUIRED_PATTERNS.get(language, [])
        if not required:
            return []

        all_text = " ".join(u.content for u in units)
        all_text_lower = all_text.lower()

        keyword_map = {
            "异常处理": ["except", "try", "catch", "error handling"],
            "输入校验": ["validate", "sanitize", "check", "regex", "pattern"],
            "类型注解": ["-> ", ": int", ": str", ": bool", "@type"],
            "文档字符串": ['"""', "'''", "@doc", "@param"],
            "日志记录": ["logging", "logger", "log.", "console.log"],
            "安全导入": ["import hashlib", "import secrets", "from cryptography"],
            "严格模式": ["'use strict'", '"use strict"'],
            "依赖安全检查": ["package.json", "requirements.txt", "go.mod"],
            "资源释放": ["close()", "defer", "with ", "contextmanager"],
            "并发安全": ["mutex", "sync.", "channel", "atomic", "lock"],
        }

        missing = []
        for req in required:
            keywords = keyword_map.get(req, [req])
            found = any(kw.lower() in all_text_lower for kw in keywords)
            if not found:
                missing.append(req)

        return missing

    def _llm_standard_check(
        self, units: list[CodeUnit], language: str
    ) -> list[StandardFinding]:
        """大模型规范检查。"""
        units_text = "\n\n".join(
            f"[单元ID: {u.id}] {u.name}\n{u.content}" for u in units
        )

        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"编程语言：{language}\n\n"
                    f"请检查以下代码单元的规范性：\n\n{units_text}"
                )
            ),
        ]
        response = self.llm.invoke(messages)
        content = response.content.strip()

        # 健壮地提取 JSON
        result = self._extract_json(content)
        if result is None:
            raise ValueError(f"无法从LLM响应中解析JSON: {content[:200]}")

        findings = []
        for item in result.get("findings", []):
            try:
                status = ComplianceStatus(item.get("status", "needs_review"))
            except ValueError:
                status = ComplianceStatus.NEEDS_REVIEW
            if status != ComplianceStatus.PASS:
                # 健壮处理 line_number（LLM 可能返回字符串如 "2-10"）
                raw_ln = item.get("line_number", 0)
                try:
                    line_number = int(raw_ln)
                except (ValueError, TypeError):
                    line_number = 0
                findings.append(
                    StandardFinding(
                        unit_id=item.get("unit_id", ""),
                        status=status,
                        standard=item.get("standard", ""),
                        issue=item.get("issue", ""),
                        recommendation=item.get("recommendation", ""),
                        line_number=line_number,
                    )
                )
        return findings

    def _extract_json(self, content: str) -> dict | None:
        """从LLM响应中提取JSON对象。"""
        import re
        # 尝试直接解析
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass
        # 尝试提取 markdown 代码块中的 JSON
        m = re.search(r'```(?:json)?\s*(.*?)\s*```', content, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                pass
        # 尝试提取第一个 { ... } 对象
        m = re.search(r'\{.*\}', content, re.DOTALL)
        if m:
            try:
                return json.loads(m.group())
            except json.JSONDecodeError:
                pass
        return None

    def _calculate_overall_compliance(
        self,
        findings: list[StandardFinding],
        missing: list[str],
    ) -> ComplianceStatus:
        if any(f.status == ComplianceStatus.FAIL for f in findings):
            return ComplianceStatus.FAIL
        if missing or any(f.status == ComplianceStatus.WARNING for f in findings):
            return ComplianceStatus.WARNING
        return ComplianceStatus.PASS
