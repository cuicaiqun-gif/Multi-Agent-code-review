"""
共享状态定义 — 多Agent流水线的核心数据模型。

所有Agent通过共享状态通信，LangGraph负责状态的传递和持久化。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Annotated, Any

from pydantic import BaseModel, Field
from langgraph.graph.message import add_messages


# ── 枚举类型 ──────────────────────────────────────────────────

class ComplianceStatus(str, Enum):
    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    NEEDS_REVIEW = "needs_review"
    PASS = "pass"
    FAIL = "fail"
    WARNING = "warning"


class ReviewStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    AWAITING_HUMAN = "awaiting_human"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"


# ── 代码审查相关枚举 ──────────────────────────────────────────────

class CodeUnitCategory(str, Enum):
    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    IMPORT = "import"
    VARIABLE = "variable"
    MODULE = "module"
    OTHER = "other"


class IssueSeverity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"
    NONE = "none"


# ── 数据模型 ──────────────────────────────────────────────────

class HumanFeedback(BaseModel):
    """人工反馈"""
    reviewer: str = Field(description="审核人")
    decision: str = Field(description="决定：approve/reject/modify")
    comments: str = Field(default="", description="审核意见")
    modified_suggestions: list = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=datetime.now)


# ── 代码审查数据模型 ──────────────────────────────────────────────

class CodeEntity(BaseModel):
    """代码中识别出的实体（函数名、类名、变量、API密钥、URL等）"""
    entity_type: str = Field(description="实体类型：function_name, class_name, variable, api_key, url, etc.")
    value: str = Field(description="实体值")
    location: str = Field(default="", description="在代码中的位置")


class CodeUnit(BaseModel):
    """代码单元（函数、类、导入等）"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str = Field(description="单元名称")
    content: str = Field(description="单元内容")
    category: CodeUnitCategory = Field(default=CodeUnitCategory.OTHER)
    language: str = Field(default="", description="编程语言")
    line_start: int = Field(default=0)
    line_end: int = Field(default=0)
    complexity: int = Field(default=0, description="圈复杂度")
    metadata: dict = Field(default_factory=dict)
    entities: list[CodeEntity] = Field(default_factory=list)


class IssueFinding(BaseModel):
    """问题发现"""
    unit_id: str = Field(description="关联的代码单元ID")
    severity: IssueSeverity = Field(description="严重等级")
    issue_type: str = Field(description="问题类型")
    description: str = Field(description="问题描述")
    impact: str = Field(default="", description="影响范围")
    fix_hint: str = Field(default="", description="修复建议")
    cwe_id: str = Field(default="", description="CWE编号")
    line_number: int = Field(default=0)


class StandardFinding(BaseModel):
    """规范检查发现"""
    unit_id: str = Field(description="关联的代码单元ID")
    status: ComplianceStatus = Field(description="合规状态")
    standard: str = Field(description="相关规范名称")
    issue: str = Field(description="规范问题描述")
    recommendation: str = Field(default="", description="改进建议")
    line_number: int = Field(default=0)


class RefactorSuggestion(BaseModel):
    """重构建议"""
    unit_id: str = Field(description="关联的代码单元ID")
    original_code: str = Field(description="原始代码")
    suggested_code: str = Field(description="建议的代码")
    reason: str = Field(description="重构原因")
    priority: IssueSeverity = Field(description="优先级")
    diff: str = Field(default="", description="统一diff格式")


# ── 代码审查流水线状态 ────────────────────────────────────────────

class CodeReviewState(BaseModel):
    """
    LangGraph流水线的共享状态（用于代码审查）。
    """
    # 基础信息
    review_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    status: ReviewStatus = Field(default=ReviewStatus.PENDING)
    created_at: datetime = Field(default_factory=datetime.now)

    # 输入
    raw_code: str = Field(default="", description="原始代码文本")
    language: str = Field(default="", description="编程语言")

    # Agent 1: 结构提取结果
    code_units: list[CodeUnit] = Field(default_factory=list)

    # Agent 2: 问题检测结果
    issue_findings: list[IssueFinding] = Field(default_factory=list)
    overall_severity: IssueSeverity = Field(default=IssueSeverity.NONE)
    issue_summary: str = Field(default="")

    # Agent 3: 规范检查结果
    standard_findings: list[StandardFinding] = Field(default_factory=list)
    overall_compliance: ComplianceStatus = Field(default=ComplianceStatus.NEEDS_REVIEW)
    missing_standards: list[str] = Field(default_factory=list)

    # Agent 4: 重构建议
    suggestions: list[RefactorSuggestion] = Field(default_factory=list)
    version_diff: str = Field(default="", description="版本对比结果")

    # 人机协同
    needs_human_review: bool = Field(default=False)
    human_feedback: HumanFeedback | None = Field(default=None)

    # 错误处理
    errors: list[str] = Field(default_factory=list)

    # LangGraph消息追踪
    messages: Annotated[list[Any], add_messages] = Field(default_factory=list)

    model_config = {"arbitrary_types_allowed": True}
