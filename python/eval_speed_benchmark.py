"""
速度基准对比：纯规则引擎 vs 纯 LLM vs 混合流水线。

用同一个测试代码片段，分别测三种模式的时间消耗，
证明混合架构在速度和准确率上的 trade-off 是合理的。
"""

import sys
import time

sys.path.insert(0, ".")

from src.parsers.code_parser import parse_code_to_units
from src.agents.issue_detection import IssueDetectionAgent
from src.agents.standard_check import StandardCheckAgent
from src.agents.refactor_suggestion import RefactorSuggestionAgent
from src.pipeline.state import CodeReviewState, ReviewStatus

# 测试代码：包含多种问题的复杂代码片段
TEST_CODE = '''
import sqlite3
import hashlib
import os

def query_user(user_id):
    db = sqlite3.connect("app.db")
    cursor = db.cursor()
    query = "SELECT * FROM users WHERE id = %s" % user_id
    cursor.execute(query)
    return cursor.fetchall()

def process_data(user_input):
    return eval(user_input)

def hash_password(pwd):
    return hashlib.md5(pwd.encode()).hexdigest()

def read_file(filename):
    f = open(filename, "r")
    data = f.read()
    return data

def calc_average(items):
    total = 0
    for item in items:
        total += item["price"] * item["quantity"]
    return total / len(items)
'''


def benchmark():
    print("=" * 60)
    print("速度基准对比")
    print("=" * 60)
    print(f"测试代码行数: {len(TEST_CODE.splitlines())}")
    print()

    units = parse_code_to_units(TEST_CODE, "test.py")

    # 1. 纯规则引擎
    print("[1/3] 纯规则引擎...")
    agent = IssueDetectionAgent()
    start = time.time()
    rule_findings = agent._rule_based_scan(units)
    rule_time = time.time() - start
    print(f"  时间: {rule_time:.3f}s")
    print(f"  检出: {len(rule_findings)} 项 ({[f.issue_type for f in rule_findings]})")
    print()

    # 2. 纯 LLM 分析
    print("[2/3] 纯 LLM 语义分析...")
    agent2 = IssueDetectionAgent()
    agent2._ensure_llm()
    start = time.time()
    llm_findings = agent2._llm_analysis(units, "python")
    llm_time = time.time() - start
    print(f"  时间: {llm_time:.3f}s")
    print(f"  检出: {len(llm_findings)} 项 ({[f.issue_type for f in llm_findings]})")
    print()

    # 3. 混合检测（IssueDetectionAgent 完整流程）
    print("[3/3] 混合检测（规则 + LLM）...")
    state = CodeReviewState(
        review_id="benchmark",
        code=TEST_CODE,
        language="python",
        code_units=units,
        status=ReviewStatus.PENDING,
    )
    agent3 = IssueDetectionAgent()
    start = time.time()
    result = agent3(state)
    hybrid_time = time.time() - start
    hybrid_findings = result.get("issue_findings", [])
    print(f"  时间: {hybrid_time:.3f}s")
    print(f"  检出: {len(hybrid_findings)} 项 ({[f.issue_type for f in hybrid_findings]})")
    print()

    # 4. 端到端流水线（4 个 Agent）
    print("[4/4] 端到端流水线（4 Agent）...")
    std_agent = StandardCheckAgent()
    ref_agent = RefactorSuggestionAgent()

    state2 = CodeReviewState(
        review_id="benchmark_e2e",
        code=TEST_CODE,
        language="python",
        code_units=units,
        status=ReviewStatus.PENDING,
    )
    start = time.time()
    # Step 1: Issue Detection
    r1 = agent3(state2)
    state2.issue_findings = r1.get("issue_findings", [])
    state2.overall_severity = r1.get("overall_severity")
    # Step 2: Standard Check
    r2 = std_agent(state2)
    state2.standard_findings = r2.get("standard_findings", [])
    state2.missing_standards = r2.get("missing_standards", [])
    state2.overall_compliance = r2.get("overall_compliance")
    # Step 3: Refactor
    r3 = ref_agent(state2)
    e2e_time = time.time() - start
    print(f"  时间: {e2e_time:.3f}s")
    print(f"  Issue: {len(state2.issue_findings)} 项")
    print(f"  Standard: {len(state2.standard_findings)} 项")
    print(f"  Suggestions: {len(r3.get('suggestions', []))} 项")
    print()

    # 汇总
    print("=" * 60)
    print("速度对比汇总")
    print("=" * 60)
    print(f"{'模式':<25} {'时间':>10} {'检出数':>10}")
    print("-" * 50)
    print(f"{'纯规则引擎':<25} {rule_time:>10.3f}s {len(rule_findings):>10}")
    print(f"{'纯 LLM 分析':<25} {llm_time:>10.3f}s {len(llm_findings):>10}")
    print(f"{'混合检测 (Issue)':<25} {hybrid_time:>10.3f}s {len(hybrid_findings):>10}")
    print(f"{'端到端流水线 (4 Agent)':<25} {e2e_time:>10.3f}s {'-':>10}")
    print()
    print(f"LLM 相比规则引擎慢: {llm_time / rule_time:.1f} 倍")
    print(f"混合检测相比纯 LLM: {hybrid_time / llm_time:.1f} 倍")
    print(f"端到端流水线相比混合检测: {e2e_time / hybrid_time:.1f} 倍")


if __name__ == "__main__":
    benchmark()
