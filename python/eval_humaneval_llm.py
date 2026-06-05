"""
HumanEval LLM 语义级漏洞分析测评。

对 HumanEval 的 canonical_solution 调用 LLM（MiniMax-M2.5）做语义级分析，
检测规则引擎无法覆盖的逻辑 Bug、性能瓶颈、设计缺陷等问题。
与规则引擎结果对比，验证混合检测的互补性。
"""

import gzip
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")

from src.parsers.code_parser import parse_code_to_units
from src.agents.issue_detection import IssueDetectionAgent

HUMANEVAL_PATH = Path("/home/caiqun/workspace/career-ops/data/humaneval/data/HumanEval.jsonl.gz")
SAMPLE_SIZE = 50  # LLM 调用成本高，扩展至 50 个样本


def eval_humaneval_llm():
    agent = IssueDetectionAgent()
    agent._ensure_llm()  # 初始化 LLM

    total = 0
    rule_findings_count = 0
    llm_findings_count = 0
    both_findings_count = 0
    only_rule_count = 0
    only_llm_count = 0
    neither_count = 0

    results = []

    with gzip.open(HUMANEVAL_PATH, "rt", encoding="utf-8") as f:
        for line in f:
            if total >= SAMPLE_SIZE:
                break
            item = json.loads(line)
            task_id = item["task_id"]
            prompt = item.get("prompt", "")
            canonical = item.get("canonical_solution", "")
            if not canonical:
                continue

            code = prompt + canonical
            total += 1

            # 规则引擎扫描
            units = parse_code_to_units(code, f"{task_id}.py")
            rule_findings = agent._rule_based_scan(units)
            rule_issue_types = {f.issue_type for f in rule_findings}

            # LLM 语义分析
            try:
                llm_findings = agent._llm_analysis(units, "python")
                llm_issue_types = {f.issue_type for f in llm_findings}
            except Exception as e:
                print(f"[{task_id}] LLM analysis error: {e}")
                llm_findings = []
                llm_issue_types = set()

            # 统计
            has_rule = len(rule_issue_types) > 0
            has_llm = len(llm_issue_types) > 0

            if has_rule and has_llm:
                both_findings_count += 1
            elif has_rule and not has_llm:
                only_rule_count += 1
            elif not has_rule and has_llm:
                only_llm_count += 1
            else:
                neither_count += 1

            rule_findings_count += len(rule_findings)
            llm_findings_count += len(llm_findings)

            # 记录 LLM 独有的发现
            llm_only = llm_issue_types - rule_issue_types
            if llm_only:
                results.append({
                    "task_id": task_id,
                    "code": code[:300].replace("\n", " "),
                    "rule_findings": list(rule_issue_types),
                    "llm_findings": list(llm_issue_types),
                    "llm_only": list(llm_only),
                })

            print(f"[{total}/{SAMPLE_SIZE}] {task_id}: "
                  f"rule={len(rule_findings)}({list(rule_issue_types)}), "
                  f"llm={len(llm_findings)}({list(llm_issue_types)})")
            time.sleep(1)  # 避免 API 限流

    print()
    print("=" * 60)
    print("HumanEval LLM 语义级分析测评")
    print("=" * 60)
    print(f"样本数: {total}")
    print(f"规则引擎总发现: {rule_findings_count}")
    print(f"LLM 总发现: {llm_findings_count}")
    print()
    print("互补性分析:")
    print(f"  两者都检出: {both_findings_count} ({both_findings_count/total*100:.1f}%)")
    print(f"  仅规则引擎: {only_rule_count} ({only_rule_count/total*100:.1f}%)")
    print(f"  仅 LLM: {only_llm_count} ({only_llm_count/total*100:.1f}%)")
    print(f"  两者都未检出: {neither_count} ({neither_count/total*100:.1f}%)")
    print()

    if results:
        print("=" * 60)
        print(f"LLM 补充检出的样本 ({len(results)} 个)")
        print("=" * 60)
        for r in results:
            print(f"  {r['task_id']}")
            print(f"    规则: {r['rule_findings']}")
            print(f"    LLM: {r['llm_findings']}")
            print(f"    LLM 独有: {r['llm_only']}")
            print(f"    代码: {r['code']}...")
            print()

    # 导出结果
    out = {
        "dataset": "HumanEval",
        "sample_size": total,
        "rule_findings": rule_findings_count,
        "llm_findings": llm_findings_count,
        "both": both_findings_count,
        "only_rule": only_rule_count,
        "only_llm": only_llm_count,
        "neither": neither_count,
        "llm_supplement_samples": results,
    }
    out_path = Path("outputs/evals/humaneval_llm_analysis.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"结果已保存: {out_path}")


if __name__ == "__main__":
    eval_humaneval_llm()
