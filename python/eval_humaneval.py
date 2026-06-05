"""
HumanEval 规则引擎误报率测评。

用规则引擎扫描 HumanEval 的 canonical_solution（正确参考实现），
统计误报数量和分布，验证规则引擎在干净代码上的精确度。
"""

import gzip
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, ".")

from src.parsers.code_parser import parse_code_to_units
from src.agents.issue_detection import IssueDetectionAgent

HUMANEVAL_PATH = Path("/home/caiqun/workspace/career-ops/data/humaneval/data/HumanEval.jsonl.gz")


def eval_humaneval():
    agent = IssueDetectionAgent()

    total = 0
    flagged = 0
    total_findings = 0
    issue_type_counter = Counter()
    severity_counter = Counter()
    flagged_samples = []

    with gzip.open(HUMANEVAL_PATH, "rt", encoding="utf-8") as f:
        for line in f:
            item = json.loads(line)
            task_id = item["task_id"]
            prompt = item.get("prompt", "")
            canonical = item.get("canonical_solution", "")
            if not canonical:
                continue

            # 组合成完整代码
            code = prompt + canonical
            total += 1

            units = parse_code_to_units(code, f"{task_id}.py")
            findings = agent._rule_based_scan(units)

            if findings:
                flagged += 1
                total_findings += len(findings)
                for f in findings:
                    issue_type_counter[f.issue_type] += 1
                    severity_counter[f.severity.value] += 1
                flagged_samples.append({
                    "task_id": task_id,
                    "findings_count": len(findings),
                    "issue_types": [f.issue_type for f in findings],
                    "code_snippet": code[:200].replace("\n", " "),
                })

    print("=" * 60)
    print("HumanEval 规则引擎误报率测评")
    print("=" * 60)
    print(f"总样本数: {total}")
    print(f"检出样本数: {flagged} ({flagged / total * 100:.1f}%)")
    print(f"总检出项: {total_findings}")
    print(f"平均误报/检出样本: {total_findings / flagged:.2f}" if flagged else "N/A")
    print()

    print("=" * 60)
    print("按问题类型统计（误报分布）")
    print("=" * 60)
    for issue_type, count in issue_type_counter.most_common():
        print(f"  {issue_type}: {count}")
    print()

    print("=" * 60)
    print("按严重等级统计")
    print("=" * 60)
    for sev, count in severity_counter.most_common():
        print(f"  {sev}: {count}")
    print()

    print("=" * 60)
    print("误报样本详情（前 20 条）")
    print("=" * 60)
    for sample in flagged_samples[:20]:
        print(f"  {sample['task_id']}: {sample['findings_count']} 项 "
              f"({', '.join(sample['issue_types'])})")
        print(f"    代码: {sample['code_snippet']}...")
        print()

    # 导出 JSON 供后续分析
    result = {
        "dataset": "HumanEval",
        "total_samples": total,
        "flagged_samples": flagged,
        "flagged_ratio": round(flagged / total, 4) if total else 0,
        "total_findings": total_findings,
        "issue_type_distribution": dict(issue_type_counter),
        "severity_distribution": dict(severity_counter),
    }
    out_path = Path("outputs/evals/humaneval_rule_scan.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"结果已保存: {out_path}")


if __name__ == "__main__":
    eval_humaneval()
