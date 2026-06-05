"""
LangGraph流水线编排 — 四Agent流水线 + 人机协同。

核心设计：
1. 使用LangGraph StateGraph构建有向图
2. 四个Agent节点顺序执行
3. 人机协同通过interrupt实现
4. 支持checkpoint持久化，可从任意步骤恢复
5. 条件路由：根据问题严重等级决定是否需要人工审核

面试亮点：
- LangGraph StateGraph vs MessageGraph 的区别
- interrupt/resume机制的实现原理
- checkpoint的序列化和反序列化
- 条件边(conditional edge)的使用场景
"""

from __future__ import annotations

import logging
from typing import Literal

from langgraph.graph import END, StateGraph
from langgraph.checkpoint.memory import MemorySaver

from ..agents.structure_extraction import StructureExtractionAgent
from ..agents.issue_detection import IssueDetectionAgent
from ..agents.standard_check import StandardCheckAgent
from ..agents.refactor_suggestion import RefactorSuggestionAgent
from .state import CodeReviewState, ReviewStatus, IssueSeverity

logger = logging.getLogger(__name__)


def should_human_review(state: CodeReviewState) -> Literal["human_review", "complete"]:
    """条件路由：判断是否需要人工审核。"""
    if state.needs_human_review:
        return "human_review"
    return "complete"


def human_review_node(state: CodeReviewState) -> dict:
    """
    人机协同节点 — 暂停流水线等待人工审核。

    在实际运行中，这个节点会通过LangGraph的interrupt机制暂停。
    前端通过API提交人工审核结果后，流水线从此处恢复继续执行。
    """
    logger.info("进入人工审核节点 review_id=%s", state.review_id)
    return {
        "status": ReviewStatus.AWAITING_HUMAN,
    }


def process_human_feedback(state: CodeReviewState) -> dict:
    """处理人工反馈后的后续逻辑。"""
    feedback = state.human_feedback
    if feedback is None:
        return {"status": ReviewStatus.COMPLETED}

    if feedback.decision == "approve":
        return {"status": ReviewStatus.APPROVED}
    elif feedback.decision == "reject":
        return {"status": ReviewStatus.REJECTED}
    else:
        if feedback.modified_suggestions:
            return {
                "suggestions": feedback.modified_suggestions,
                "status": ReviewStatus.COMPLETED,
            }
        return {"status": ReviewStatus.COMPLETED}


def complete_node(state: CodeReviewState) -> dict:
    """流水线完成节点。"""
    logger.info(
        "审查完成 review_id=%s 代码单元=%d 问题=%d 规范=%d 建议=%d",
        state.review_id,
        len(state.code_units),
        len(state.issue_findings),
        len(state.standard_findings),
        len(state.suggestions),
    )
    return {"status": ReviewStatus.COMPLETED}


def build_review_graph(with_human_review: bool = True) -> StateGraph:
    """
    构建代码审查流水线的LangGraph有向图。

    流程：
    structure_extraction → issue_detection → standard_check
        → refactor_suggestion → [human_review | complete] → END

    Args:
        with_human_review: 是否启用人机协同节点

    Returns:
        编译后的StateGraph
    """

    structure_agent = StructureExtractionAgent()
    issue_agent = IssueDetectionAgent()
    standard_agent = StandardCheckAgent()
    refactor_agent = RefactorSuggestionAgent()

    graph = StateGraph(CodeReviewState)

    graph.add_node("structure_extraction", structure_agent)
    graph.add_node("issue_detection", issue_agent)
    graph.add_node("standard_check", standard_agent)
    graph.add_node("refactor_suggestion", refactor_agent)
    graph.add_node("complete", complete_node)

    if with_human_review:
        graph.add_node("human_review", human_review_node)
        graph.add_node("process_feedback", process_human_feedback)

    graph.set_entry_point("structure_extraction")
    graph.add_edge("structure_extraction", "issue_detection")
    graph.add_edge("issue_detection", "standard_check")
    graph.add_edge("standard_check", "refactor_suggestion")

    if with_human_review:
        graph.add_conditional_edges(
            "refactor_suggestion",
            should_human_review,
            {
                "human_review": "human_review",
                "complete": "complete",
            },
        )
        graph.add_edge("human_review", "process_feedback")
        graph.add_edge("process_feedback", "complete")
    else:
        graph.add_edge("refactor_suggestion", "complete")

    graph.add_edge("complete", END)

    return graph


def create_review_pipeline(
    with_human_review: bool = True,
    with_checkpointing: bool = True,
):
    """
    创建完整的代码审查流水线（含checkpoint持久化）。

    Args:
        with_human_review: 是否启用人机协同
        with_checkpointing: 是否启用checkpoint

    Returns:
        编译后的可执行图
    """
    graph = build_review_graph(with_human_review=with_human_review)

    compile_kwargs = {}
    if with_checkpointing:
        compile_kwargs["checkpointer"] = MemorySaver()

    return graph.compile(**compile_kwargs)


async def run_review(
    raw_code: str = "",
    language: str = "",
    with_human_review: bool = True,
) -> CodeReviewState:
    """
    执行代码审查流水线。

    Args:
        raw_code: 代码原始文本
        language: 编程语言
        with_human_review: 是否启用人工审核
    """
    pipeline = create_review_pipeline(
        with_human_review=with_human_review,
        with_checkpointing=False,
    )

    initial_state = CodeReviewState(
        raw_code=raw_code,
        language=language,
        status=ReviewStatus.IN_PROGRESS,
    )

    config = {"configurable": {"thread_id": initial_state.review_id}}
    result = await pipeline.ainvoke(initial_state.model_dump(), config=config)

    return CodeReviewState(**result)
