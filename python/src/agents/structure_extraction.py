"""
代码结构提取Agent — 多Agent流水线第一步。

职责：
1. 解析代码文件（Python/JS/Java/Go/TS/C++ → AST）
2. 按函数/类/模块拆分代码单元
3. 识别代码类别（函数、类、方法、导入等）
4. 提取关键实体（函数名、类名、变量、API密钥、URL等）
5. 计算圈复杂度
6. 输出结构化代码单元数据
"""

from __future__ import annotations

import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage

from ..config import get_llm
from ..parsers.code_parser import CodeParser, parse_code_to_units
from ..pipeline.state import (
    CodeUnit,
    CodeUnitCategory,
    CodeEntity,
    CodeReviewState,
    ReviewStatus,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一个专业的代码结构分析专家。你的任务是从代码中提取结构化信息。

请严格按照以下JSON格式输出（不要输出其他内容）：

{
  "language": "检测到的编程语言",
  "code_units": [
    {
      "name": "函数/类/方法名称",
      "content": "代码内容",
      "category": "类别",
      "line_start": 起始行号,
      "line_end": 结束行号,
      "signature": "函数签名或类定义行",
      "docstring": "文档字符串",
      "complexity": 圈复杂度估算
    }
  ],
  "entities": [
    {
      "entity_type": "实体类型",
      "value": "实体值",
      "location": "位置 (file:line)"
    }
  ]
}

类别(category)只能是以下之一：
- function: 顶层函数
- class: 类定义
- method: 类方法
- module: 模块级代码
- import: 导入语句
- variable: 全局变量
- decorator: 装饰器
- other: 其他

实体类型(entity_type)包括：
- function_name: 函数名
- class_name: 类名
- variable: 变量名
- import: 导入的模块/函数
- api_key: API密钥/Token
- url: URL地址
- email: 邮箱地址
- database: 数据库连接字符串
- password: 硬编码密码"""


class StructureExtractionAgent:
    """代码结构提取Agent：代码解析 + 单元拆分 + 实体识别 + 复杂度估算。"""

    def __init__(self):
        self.parser = CodeParser()
        self.llm = None

    def _ensure_llm(self):
        if self.llm is None:
            self.llm = get_llm()

    def __call__(self, state: CodeReviewState) -> dict:
        """LangGraph节点函数：执行代码结构提取。"""
        logger.info("代码结构提取Agent开始处理 review_id=%s", state.review_id)

        try:
            raw_code = state.raw_code
            if not raw_code and state.file_path:
                raw_code = self.parser.parse(state.file_path)

            if not raw_code:
                return {
                    "errors": state.errors + ["代码文本为空，无法进行结构提取"],
                    "status": ReviewStatus.COMPLETED,
                }

            # 先用AST解析提取基础结构
            ast_units = parse_code_to_units(raw_code, state.file_path)

            # 再用LLM做语义级分析和实体提取
            self._ensure_llm()
            llm_result = self._extract_with_llm(raw_code)

            # 合并AST结果和LLM结果（AST结果更精确，优先使用）
            code_units = self._merge_units(ast_units, llm_result.get("code_units", []))
            entities = self._parse_entities(llm_result.get("entities", []))
            language = llm_result.get("language", self._detect_language(state.file_path, raw_code))

            logger.info(
                "结构提取完成：%d个代码单元，%d个实体，语言=%s",
                len(code_units), len(entities), language,
            )

            return {
                "raw_code": raw_code,
                "code_units": code_units,
                "entities": entities,
                "language": language,
                "status": ReviewStatus.IN_PROGRESS,
            }

        except Exception as e:
            logger.error("代码结构提取Agent异常: %s", str(e))
            return {
                "errors": state.errors + [f"结构提取失败: {str(e)}"],
                "status": ReviewStatus.IN_PROGRESS,
                "raw_code": state.raw_code or "",
                "code_units": self._fallback_extraction(state.raw_code or ""),
                "entities": [],
                "language": "",
            }

    def _extract_with_llm(self, code: str) -> dict:
        """调用LLM提取代码结构信息。"""
        # 截断过长的代码
        text_for_llm = code[:12000] + "\n...(代码已截断)" if len(code) > 12000 else code

        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=f"请分析以下代码的结构：\n\n```\n{text_for_llm}\n```"),
        ]
        response = self.llm.invoke(messages)
        content = response.content.strip()

        if content.startswith("```"):
            content = content.split("\n", 1)[1]
            if content.endswith("```"):
                content = content[:-3]

        return json.loads(content)

    def _parse_entities(self, items: list[dict]) -> list[CodeEntity]:
        entities = []
        for item in items:
            entities.append(
                CodeEntity(
                    entity_type=item.get("entity_type", "other"),
                    value=item.get("value", ""),
                    location=item.get("location", ""),
                )
            )
        return entities

    def _merge_units(self, ast_units: list[CodeUnit], llm_units: list[dict]) -> list[CodeUnit]:
        """合并AST解析结果和LLM分析结果，AST优先。"""
        if ast_units:
            return ast_units

        units = []
        for item in llm_units:
            try:
                category = CodeUnitCategory(item.get("category", "other"))
            except ValueError:
                category = CodeUnitCategory.OTHER
            units.append(
                CodeUnit(
                    name=item.get("name", "unnamed"),
                    content=item.get("content", ""),
                    category=category,
                    line_start=item.get("line_start", 0),
                    line_end=item.get("line_end", 0),
                    signature=item.get("signature", ""),
                    docstring=item.get("docstring", ""),
                    complexity=item.get("complexity", 0),
                )
            )
        return units

    def _detect_language(self, file_path: str, code: str) -> str:
        """基于文件后缀和代码特征检测编程语言。"""
        ext_map = {
            ".py": "python",
            ".js": "javascript",
            ".ts": "typescript",
            ".java": "java",
            ".go": "go",
            ".cpp": "cpp",
            ".c": "c",
            ".h": "c",
            ".cs": "csharp",
            ".rb": "ruby",
            ".php": "php",
            ".rs": "rust",
            ".swift": "swift",
        }
        if file_path:
            ext = file_path.split(".")[-1].lower()
            if f".{ext}" in ext_map:
                return ext_map[f".{ext}"]

        # 代码特征检测
        if re.search(r"^def\s+|^class\s+|^import\s+|^from\s+", code, re.MULTILINE):
            return "python"
        if re.search(r"^function\s+|^const\s+|^let\s+|^var\s+|^export\s+", code, re.MULTILINE):
            return "javascript"
        if re.search(r"^public\s+class|^private\s+|^package\s+|^import\s+java", code, re.MULTILINE):
            return "java"
        if re.search(r"^func\s+|^package\s+main|^import\s+\(", code, re.MULTILINE):
            return "go"

        return "unknown"

    def _fallback_extraction(self, raw_code: str) -> list[CodeUnit]:
        """LLM调用失败时的回退方案：基于规则切分代码单元。"""
        return parse_code_to_units(raw_code, "")
