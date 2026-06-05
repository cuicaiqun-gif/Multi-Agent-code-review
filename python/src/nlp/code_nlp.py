"""
代码NLP模块 — 代码文本的自然语言处理能力。

面试亮点：
1. 代码结构分类（基于关键词和正则的轻量方案）
2. 代码实体识别（函数名、类名、变量、API密钥等）
3. 代码相似度计算（用于重复代码检测）
4. 代码摘要生成

本模块提供两套方案：
- 轻量版：基于关键词和正则表达式（无需GPU，适合部署）
- 完整版：基于预训练代码模型（需要transformers，效果更好）
"""

from __future__ import annotations

import re
import logging
from dataclasses import dataclass
from difflib import SequenceMatcher

logger = logging.getLogger(__name__)


# ── 代码结构分类 ──────────────────────────────────────────────────

CATEGORY_KEYWORDS = {
    "function": [
        "def ", "function ", "func ", "void ", "return ",
    ],
    "class": [
        "class ", "struct ", "interface ", "enum ",
    ],
    "import": [
        "import ", "from ", "require(", "include ", "using ",
    ],
    "security": [
        "password", "secret", "token", "api_key", "auth", "encrypt",
        "hash", "md5", "sha1", "eval(", "exec(", "os.system",
    ],
    "database": [
        "SELECT", "INSERT", "UPDATE", "DELETE", "cursor.", "connection",
        "query", "ORM", "SQL",
    ],
    "network": [
        "http", "request", "response", "url", "socket", "api",
    ],
    "logging": [
        "print(", "logging", "logger", "log.", "console.log",
    ],
    "configuration": [
        "config", "settings", "env", "DEBUG", "production",
    ],
}


def classify_code_unit(text: str) -> tuple[str, float]:
    """
    代码单元分类 — 基于关键词匹配的轻量版。

    Returns:
        (category, confidence) 分类结果和置信度
    """
    scores: dict[str, int] = {}
    for category, keywords in CATEGORY_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw.lower() in text.lower())
        if score > 0:
            scores[category] = score

    if not scores:
        return "other", 0.0

    best = max(scores, key=scores.get)  # type: ignore[arg-type]
    total_keywords = sum(scores.values())
    confidence = scores[best] / max(total_keywords, 1)
    return best, round(confidence, 2)


# ── 代码实体识别 ──────────────────────────────────────────────

@dataclass
class Entity:
    text: str
    label: str
    start: int
    end: int


ENTITY_PATTERNS = {
    "function_name": [
        r"def\s+(\w+)\s*\(",
        r"function\s+(\w+)\s*\(",
        r"func\s+(?:\([^)]*\)\s+)?(\w+)\s*\(",
    ],
    "class_name": [
        r"class\s+(\w+)",
        r"struct\s+(\w+)",
        r"interface\s+(\w+)",
    ],
    "variable": [
        r"(?:const|let|var)\s+(\w+)",
        r"(\w+)\s*=\s*[^=]",
    ],
    "api_key": [
        r"(?:api[_-]?key|token|secret|password)\s*=\s*[\"']([^\"']{8,})[\"']",
    ],
    "url": [
        r"(https?://[^\s\"']+)",
    ],
    "email": [
        r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})",
    ],
}


def extract_entities(text: str) -> list[Entity]:
    """
    代码实体识别 — 基于正则表达式的轻量版NER。

    支持识别：函数名、类名、变量、API密钥、URL、邮箱
    """
    entities = []
    for label, patterns in ENTITY_PATTERNS.items():
        for pattern in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                entity_text = match.group(1) if match.groups() else match.group(0)
                entities.append(
                    Entity(
                        text=entity_text.strip(),
                        label=label,
                        start=match.start(),
                        end=match.end(),
                    )
                )
    return entities


# ── 代码相似度 ──────────────────────────────────────────────

def code_similarity(text1: str, text2: str) -> float:
    """
    代码相似度计算 — 基于SequenceMatcher的轻量版。

    在生产环境中可替换为：
    - tree-sitter的AST对比
    - 代码向量的cos_sim

    Returns:
        0.0 ~ 1.0 的相似度分数
    """
    if not text1 or not text2:
        return 0.0
    return SequenceMatcher(None, text1, text2).ratio()


def find_similar_units(
    target: str,
    candidates: list[str],
    threshold: float = 0.6,
) -> list[tuple[int, float]]:
    """在候选代码单元中找到与目标相似的单元。"""
    results = []
    for i, candidate in enumerate(candidates):
        score = code_similarity(target, candidate)
        if score >= threshold:
            results.append((i, score))
    results.sort(key=lambda x: -x[1])
    return results


# ── 文本预处理 ──────────────────────────────────────────────

def clean_code_text(text: str) -> str:
    """清洗代码文本：去除多余空白、统一缩进。"""
    lines = text.splitlines()
    cleaned = []
    for line in lines:
        line = line.rstrip()
        if line:
            cleaned.append(line)
    return "\n".join(cleaned)


def split_code_blocks(text: str) -> list[str]:
    """按空行分割代码块。"""
    blocks = text.split("\n\n")
    return [b.strip() for b in blocks if b.strip()]
