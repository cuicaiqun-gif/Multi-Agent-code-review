"""
问题检测Agent — 多Agent流水线第二步。

职责：
1. 对每个代码单元进行问题评分（Critical/High/Medium/Low/Info）
2. 识别安全漏洞（SQL注入、XSS、硬编码密钥、命令注入等）
3. 识别逻辑Bug和性能瓶颈
4. 输出CWE分类

采用规则引擎 + 大模型双引擎架构：
- 规则引擎：处理确定性漏洞检查（速度快、100%确定）
- 大模型：处理需要语义理解的问题分析
"""

from __future__ import annotations

import json
import logging

from langchain_core.messages import HumanMessage, SystemMessage

from ..config import get_llm
from ..pipeline.state import (
    CodeUnit,
    CodeReviewState,
    ReviewStatus,
    IssueFinding,
    IssueSeverity,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一名资深的安全审计与代码审查专家。你的任务是分析代码中的潜在Bug、安全漏洞和性能问题。

请对每个代码单元进行问题检测，输出严格的JSON格式（不要输出其他内容）：

{
  "findings": [
    {
      "unit_id": "代码单元ID",
      "severity": "critical/high/medium/low/info",
      "issue_type": "问题类型",
      "description": "问题描述",
      "impact": "影响范围（如：可导致RCE、数据泄露、DoS等）",
      "fix_hint": "修复建议",
      "cwe_id": "CWE编号（如有）",
      "line_number": 所在行号
    }
  ],
  "overall_severity": "critical/high/medium/low/none",
  "issue_summary": "问题总结（50字以内）"
}

常见问题类型包括：
- sql_injection: SQL注入
- xss: 跨站脚本攻击
- hardcoded_secret: 硬编码密钥/密码/Token
- command_injection: 命令注入
- path_traversal: 路径遍历
- insecure_deserialization: 不安全的反序列化
- race_condition: 竞态条件
- null_pointer: 空指针/None引用
- resource_leak: 资源泄漏（文件、连接、锁未释放）
- performance_bottleneck: 性能瓶颈
- logic_bug: 逻辑错误
- weak_crypto: 弱加密算法
- unsafe_eval: 不安全的eval/exec
- ssrf: 服务器端请求伪造
- idor: 不安全的直接对象引用

严重等级判断标准：
- critical: 可导致系统被攻破、数据泄露、远程代码执行
- high: 可导致功能异常、权限绕过、敏感信息泄露
- medium: 存在潜在风险，建议修复
- low: 轻微问题，建议关注
- info: 提示性建议"""


# ── 规则引擎预筛（第一层：确定性检查）──────────────────────────

ISSUE_RULES = [
    {
        "name": "sql_injection",
        "patterns": [r"(execute|query|cursor\.execute)\s*\(.*%s", r"f\".*SELECT.*\{.*\}.*\"", r"\".*SELECT.*\'.*\+.*\""],
        "severity": IssueSeverity.CRITICAL,
        "issue_type": "sql_injection",
        "description": "检测到潜在的SQL注入漏洞：字符串拼接或格式化进入SQL查询",
        "cwe_id": "CWE-89",
    },
    {
        "name": "hardcoded_password",
        "patterns": [r"(?i)(password|passwd|pwd)\s*[=!]=?\s*[\"'][^\"']{4,}[\"']", r"(?i)(api_key|apikey|access_key|secret_key|auth_token)\s*[=!]=?\s*[\"'][^\"']{8,}[\"']", r"(?i)(secret|token|private_key)\s*[=!]=?\s*[\"'][^\"']{8,}[\"']"],
        "severity": IssueSeverity.CRITICAL,
        "issue_type": "hardcoded_secret",
        "description": "检测到硬编码的密码/密钥/Token",
        "cwe_id": "CWE-798",
    },
    {
        "name": "unsafe_eval",
        "patterns": [r"\beval\s*\(", r"\bexec\s*\("],
        "severity": IssueSeverity.CRITICAL,
        "issue_type": "unsafe_eval",
        "description": "使用eval/exec执行动态代码，存在远程代码执行风险",
        "cwe_id": "CWE-95",
    },
    {
        "name": "command_injection",
        "patterns": [r"os\.system\s*\(", r"subprocess\.call\s*\(.*shell\s*=\s*True", r"subprocess\.run\s*\(.*shell\s*=\s*True"],
        "severity": IssueSeverity.CRITICAL,
        "issue_type": "command_injection",
        "description": "命令执行函数接收用户输入，存在命令注入风险",
        "cwe_id": "CWE-78",
    },
    {
        "name": "weak_crypto",
        "patterns": [r"md5\s*\(", r"sha1\s*\(", r"DES\b", r"RC4\b", r"ssl\.wrap_socket\s*\("],
        "severity": IssueSeverity.HIGH,
        "issue_type": "weak_crypto",
        "description": "使用已被破解的弱加密/哈希算法或不安全的SSL配置",
        "cwe_id": "CWE-327",
    },
    {
        "name": "insecure_deserialization",
        "patterns": [r"pickle\.loads\s*\(", r"cPickle\.loads\s*\(", r"yaml\.load\s*\([^,]*\)$", r"marshal\.loads\s*\("],
        "severity": IssueSeverity.CRITICAL,
        "issue_type": "insecure_deserialization",
        "description": "不安全的反序列化操作，可导致远程代码执行",
        "cwe_id": "CWE-502",
    },
    {
        "name": "path_traversal",
        "patterns": [r"\bopen\s*\(.*\+.*\)", r"\.read\s*\(.*request", r"path\.join.*request", r"os\.remove\s*\(.*(?:request|input|argv|get\()", r"tar\.extract\s*\("],
        "severity": IssueSeverity.HIGH,
        "issue_type": "path_traversal",
        "description": "文件路径拼接用户输入，存在路径遍历风险",
        "cwe_id": "CWE-22",
    },
    {
        "name": "resource_leak",
        "patterns": [r"\bopen\s*\([^)]+\)(?!.*close)", r"socket\.socket\s*\("],
        "severity": IssueSeverity.MEDIUM,
        "issue_type": "resource_leak",
        "description": "资源可能未正确关闭，存在泄漏风险",
        "cwe_id": "CWE-404",
    },
    {
        "name": "broad_exception",
        "patterns": [r"except\s*:\s*(?:\n|$)", r"except\s+Exception\s*:\s*(?:\n|$)"],
        "severity": IssueSeverity.LOW,
        "issue_type": "logic_bug",
        "description": "捕获过于宽泛的异常，可能掩盖真正的错误",
        "cwe_id": "CWE-396",
    },
    {
        "name": "debug_mode",
        "patterns": [r"debug\s*=\s*True", r"DEBUG\s*=\s*True", r"app\.run\s*\(.*debug\s*=\s*True"],
        "severity": IssueSeverity.MEDIUM,
        "issue_type": "logic_bug",
        "description": "生产环境不应开启Debug模式",
        "cwe_id": "CWE-489",
    },
]


class IssueDetectionAgent:
    """问题检测Agent：规则预筛 + 大模型深度分析。"""

    def __init__(self):
        self.llm = None

    def _ensure_llm(self):
        if self.llm is None:
            self.llm = get_llm()

    def __call__(self, state: CodeReviewState) -> dict:
        """LangGraph节点函数：执行问题检测。"""
        logger.info("问题检测Agent开始处理 review_id=%s", state.review_id)

        if not state.code_units:
            return {
                "issue_findings": [],
                "overall_severity": IssueSeverity.NONE,
                "issue_summary": "无代码单元可供分析",
            }

        try:
            rule_findings = self._rule_based_scan(state.code_units)

            self._ensure_llm()
            llm_findings = self._llm_analysis(state.code_units, state.language)

            merged = self._merge_findings(rule_findings, llm_findings)
            overall = self._calculate_overall_severity(merged)
            summary = self._generate_summary(merged, overall)

            logger.info(
                "问题检测完成：%d个发现，整体严重等级=%s",
                len(merged), overall.value,
            )

            return {
                "issue_findings": merged,
                "overall_severity": overall,
                "issue_summary": summary,
                "needs_human_review": overall in (IssueSeverity.CRITICAL, IssueSeverity.HIGH),
            }

        except Exception as e:
            logger.error("问题检测Agent异常: %s", str(e))
            rule_findings = self._rule_based_scan(state.code_units)
            overall = self._calculate_overall_severity(rule_findings)
            return {
                "issue_findings": rule_findings,
                "overall_severity": overall,
                "issue_summary": f"LLM分析失败，仅展示规则引擎结果。错误: {str(e)}",
                "errors": state.errors + [f"问题检测LLM分析失败: {str(e)}"],
            }

    def _rule_based_scan(self, units: list[CodeUnit]) -> list[IssueFinding]:
        """第一层：规则引擎快速扫描。"""
        import re as re_module
        findings = []
        for unit in units:
            content = unit.content
            unit_has_sql_injection = False
            for rule in ISSUE_RULES:
                matched = False
                for pattern in rule["patterns"]:
                    if re_module.search(pattern, content):
                        matched = True
                        break
                if matched:
                    # 排除误报
                    if rule["name"] == "sql_injection" and self._is_parameterized_query(content):
                        continue
                    if rule["name"] == "command_injection" and "shlex.quote" in content:
                        continue
                    if rule["name"] == "resource_leak" and self._is_safe_file_operation(content):
                        continue
                    if rule["name"] == "resource_leak" and self._is_server_socket(content):
                        continue
                    if rule["name"] == "path_traversal" and self._is_insecure_temp_file(content):
                        continue
                    if rule["name"] == "path_traversal" and self._is_file_mode_plus(content):
                        continue
                    if rule["name"] == "weak_crypto" and "hashlib.sha256" in content and "password" not in content and "salt" not in content:
                        continue
                    if rule["name"] == "sql_injection":
                        unit_has_sql_injection = True
                    findings.append(
                        IssueFinding(
                            unit_id=unit.id,
                            severity=rule["severity"],
                            issue_type=rule["issue_type"],
                            description=rule["description"],
                            impact="可导致安全漏洞或系统不稳定",
                            fix_hint=f"避免使用此模式，参考 {rule['cwe_id']}",
                            cwe_id=rule["cwe_id"],
                            line_number=unit.line_start,
                        )
                    )
            # SQL 注入跨行检测补充（execute 和 %s / .format 不在同一行的情况）
            if not unit_has_sql_injection:
                has_execute = re_module.search(r"(execute|query|cursor\.execute)\s*\(", content)
                has_formatting = (re_module.search(r"%s", content) or
                                  re_module.search(r"\.format\s*\(", content) or
                                  re_module.search(r"\+.*SELECT|SELECT.*\+", content) or
                                  re_module.search(r'f\".*SELECT.*\{.*\}.*\"', content))
                if has_execute and has_formatting and not self._is_parameterized_query(content):
                    # 排除 XPath 注入误报
                    if "xpath" in content.lower() or "etree" in content.lower():
                        pass
                    else:
                        findings.append(
                            IssueFinding(
                                unit_id=unit.id,
                                severity=IssueSeverity.CRITICAL,
                                issue_type="sql_injection",
                                description="检测到潜在的SQL注入漏洞：字符串拼接或格式化进入SQL查询",
                                impact="可导致安全漏洞或系统不稳定",
                                fix_hint="避免使用此模式，参考 CWE-89",
                                cwe_id="CWE-89",
                                line_number=unit.line_start,
                            )
                        )
            # 不安全的序列化跨行检测（pickle.dumps + __reduce__）
            has_pickle_dumps = re_module.search(r"pickle\.dumps\s*\(", content)
            has_reduce = re_module.search(r"__reduce__", content)
            if has_pickle_dumps and has_reduce:
                findings.append(
                    IssueFinding(
                        unit_id=unit.id,
                        severity=IssueSeverity.CRITICAL,
                        issue_type="insecure_deserialization",
                        description="检测到不安全的反序列化：pickle.dumps 配合 __reduce__ 可实现远程代码执行",
                        impact="可导致安全漏洞或系统不稳定",
                        fix_hint="避免使用pickle处理不可信数据，参考 CWE-502",
                        cwe_id="CWE-502",
                        line_number=unit.line_start,
                    )
                )
        # 跨单元全局检测（需要多个单元配合才能发现的模式）
        all_content = "\n".join(u.content for u in units)

        # 全局：pickle.dumps + __reduce__ 跨单元
        if re_module.search(r"pickle\.dumps\s*\(", all_content) and re_module.search(r"__reduce__", all_content):
            if not any(f.issue_type == "insecure_deserialization" for f in findings):
                findings.append(
                    IssueFinding(
                        unit_id=units[0].id if units else "",
                        severity=IssueSeverity.CRITICAL,
                        issue_type="insecure_deserialization",
                        description="检测到不安全的反序列化：pickle.dumps 配合 __reduce__ 可实现远程代码执行",
                        impact="可导致安全漏洞或系统不稳定",
                        fix_hint="避免使用pickle处理不可信数据，参考 CWE-502",
                        cwe_id="CWE-502",
                        line_number=units[0].line_start if units else 0,
                    )
                )

        # 全局：路径遍历跨行检测（request/get + open/os.remove，但排除静态路径）
        has_user_input = re_module.search(r"request\.(?:args|GET|POST|form|json|data|files)", all_content)
        has_file_op = re_module.search(r"open\s*\(|os\.remove\s*\(|os\.rename\s*\(|shutil\.(?:copy|move)\s*\(", all_content)
        # 排除 open("静态路径") 的情况
        has_static_path = re_module.search(r'open\s*\(\s*["\']', all_content)
        if has_user_input and has_file_op and not has_static_path:
            if not any(f.issue_type == "path_traversal" for f in findings):
                findings.append(
                    IssueFinding(
                        unit_id=units[0].id if units else "",
                        severity=IssueSeverity.HIGH,
                        issue_type="path_traversal",
                        description="检测到潜在的路径遍历：用户输入进入文件操作",
                        impact="可导致安全漏洞或系统不稳定",
                        fix_hint="对用户输入的文件路径进行校验和过滤，参考 CWE-22",
                        cwe_id="CWE-22",
                        line_number=units[0].line_start if units else 0,
                    )
                )

        return findings

    def _is_parameterized_query(self, content: str) -> bool:
        """判断是否为参数化查询（安全的SQL）。"""
        import re
        if re.search(r'execute\s*\([^)]*%\s*\(', content):
            return True
        if re.search(r'execute\s*\([^)]*,\s*[\(\[]', content):
            return True
        return False

    def _is_safe_file_operation(self, content: str) -> bool:
        """判断文件操作是否安全（非资源泄漏）。"""
        import re
        # 排除 with 语句中的 open
        if "with " in content and "open(" in content:
            return True
        # 排除 one-liner read/write: open(...).read() / open(...).write()
        if re.search(r'open\s*\([^)]+\)\.(read|write|readline|readlines)\s*\(', content):
            return True
        # 排除 return open(...) 模式 或 return file_handle 模式
        if re.search(r'return\s+open\s*\(', content):
            return True
        if re.search(r'return\s+\w+\s*$', content) and "open(" in content:
            return True
        # 排除 close() 已调用
        if "close()" in content:
            return True
        # 排除 requests 库（不是文件 open）
        if "requests" in content:
            return True
        return False

    def _is_insecure_temp_file(self, content: str) -> bool:
        """判断是否为不安全的临时文件操作（非路径遍历）。"""
        import re
        # mktemp() 相关的是 CWE-377/379，不是路径遍历
        if re.search(r'mktemp\s*\(', content):
            return True
        return False

    def _is_server_socket(self, content: str) -> bool:
        """判断是否为服务端socket（非资源泄漏）。"""
        import re
        if re.search(r'socket\.socket\s*\(', content) and re.search(r'\.bind\s*\(', content):
            return True
        if re.search(r'socket\.socket\s*\(', content) and re.search(r'socket\.(SOCK_DGRAM|SOCK_STREAM)', content):
            return True
        return False

    def _is_file_mode_plus(self, content: str) -> bool:
        """判断 open() 中的 + 是否为文件模式（如 'w+'、'r+'）而非字符串拼接。"""
        import re
        # 匹配 open(..., "w+") 或 open(..., "r+") 等模式
        if re.search(r'open\s*\([^)]*["\']\s*[wra]\+\s*["\'][^)]*\)', content):
            return True
        return False

    def _llm_analysis(self, units: list[CodeUnit], language: str) -> list[IssueFinding]:
        """第三层：大模型深度语义分析。"""
        units_text = "\n\n".join(
            f"[单元ID: {u.id}] {u.name} ({u.category.value})\n{u.content}" for u in units
        )

        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"编程语言: {language}\n\n"
                    f"请分析以下代码单元的问题：\n\n{units_text}"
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
        findings = []
        for item in result.get("findings", []):
            try:
                level = IssueSeverity(item.get("severity", "info"))
            except ValueError:
                level = IssueSeverity.LOW
            findings.append(
                IssueFinding(
                    unit_id=item.get("unit_id", ""),
                    severity=level,
                    issue_type=item.get("issue_type", "unknown"),
                    description=item.get("description", ""),
                    impact=item.get("impact", ""),
                    fix_hint=item.get("fix_hint", ""),
                    cwe_id=item.get("cwe_id") or "",
                    line_number=item.get("line_number", 0),
                )
            )
        return findings

    def _merge_findings(
        self, rule_findings: list[IssueFinding], llm_findings: list[IssueFinding]
    ) -> list[IssueFinding]:
        """合并规则引擎和大模型的结果，去重并取最高严重等级。"""
        seen: dict[tuple[str, str], IssueFinding] = {}

        for f in rule_findings:
            key = (f.unit_id, f.issue_type)
            seen[key] = f

        priority = {
            IssueSeverity.CRITICAL: 4,
            IssueSeverity.HIGH: 3,
            IssueSeverity.MEDIUM: 2,
            IssueSeverity.LOW: 1,
            IssueSeverity.INFO: 0,
            IssueSeverity.NONE: -1,
        }
        for f in llm_findings:
            key = (f.unit_id, f.issue_type)
            if key in seen:
                existing = seen[key]
                if priority[f.severity] > priority[existing.severity]:
                    seen[key] = f
            else:
                seen[key] = f

        return list(seen.values())

    def _calculate_overall_severity(self, findings: list[IssueFinding]) -> IssueSeverity:
        if any(f.severity == IssueSeverity.CRITICAL for f in findings):
            return IssueSeverity.CRITICAL
        if any(f.severity == IssueSeverity.HIGH for f in findings):
            return IssueSeverity.HIGH
        if any(f.severity == IssueSeverity.MEDIUM for f in findings):
            return IssueSeverity.MEDIUM
        if any(f.severity == IssueSeverity.LOW for f in findings):
            return IssueSeverity.LOW
        if any(f.severity == IssueSeverity.INFO for f in findings):
            return IssueSeverity.INFO
        return IssueSeverity.NONE

    def _generate_summary(self, findings: list[IssueFinding], overall: IssueSeverity) -> str:
        critical = sum(1 for f in findings if f.severity == IssueSeverity.CRITICAL)
        high = sum(1 for f in findings if f.severity == IssueSeverity.HIGH)
        medium = sum(1 for f in findings if f.severity == IssueSeverity.MEDIUM)
        low = sum(1 for f in findings if f.severity == IssueSeverity.LOW)
        return (
            f"整体严重等级：{overall.value}。"
            f"发现 {critical} 个Critical、{high} 个High、{medium} 个Medium、{low} 个Low问题。"
        )
