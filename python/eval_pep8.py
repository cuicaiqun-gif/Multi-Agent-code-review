"""
PEP8 规范合规性测评。

用 flake8 和 black 作为基准，对比 StandardCheckAgent 的规范检出能力。
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, '.')

from src.parsers.code_parser import parse_code_to_units
from src.agents.standard_check import StandardCheckAgent
from src.pipeline.state import CodeReviewState, ReviewStatus

MBPP_PATH = Path("/home/caiqun/workspace/career-ops/data/mbpp/mbpp.jsonl")
SAMPLE_SIZE = 20  # 取前 20 个样本测评


def run_flake8(code: str) -> dict:
    """运行 flake8，返回错误数和错误类型列表。"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(code)
        f.flush()
        try:
            result = subprocess.run(
                ["flake8", "--max-line-length=100", "--select=E,W,F", f.name],
                capture_output=True, text=True, timeout=10
            )
            lines = result.stdout.strip().split("\n") if result.stdout.strip() else []
            errors = []
            for line in lines:
                if line:
                    # format: file:line:col: code message
                    parts = line.split(":", 3)
                    if len(parts) >= 4:
                        errors.append(parts[2].strip())
            return {"count": len(errors), "codes": errors}
        finally:
            Path(f.name).unlink()


def run_black_check(code: str) -> dict:
    """运行 black --check，返回是否合规。"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(code)
        f.flush()
        try:
            result = subprocess.run(
                ["black", "--check", "--quiet", f.name],
                capture_output=True, text=True, timeout=10
            )
            return {"compliant": result.returncode == 0}
        finally:
            Path(f.name).unlink()


def run_standard_check(code: str) -> dict:
    """运行 StandardCheckAgent，返回规范问题列表。"""
    agent = StandardCheckAgent()
    state = CodeReviewState(
        review_id="eval",
        code=code,
        language="python",
        code_units=parse_code_to_units(code, "test.py"),
        status=ReviewStatus.PENDING,
    )
    try:
        result = agent(state)
        findings = result.get("standard_findings", [])
        return {
            "count": len(findings),
            "findings": findings,
            "overall_compliance": result.get("overall_compliance", ""),
        }
    except Exception as e:
        return {"count": 0, "findings": [], "overall_compliance": f"error: {e}"}


def eval_pep8():
    samples = []
    with open(MBPP_PATH) as f:
        for i, line in enumerate(f):
            if i >= SAMPLE_SIZE:
                break
            item = json.loads(line)
            samples.append(item)

    results = []
    flake8_total_errors = 0
    black_non_compliant = 0
    std_check_total = 0

    for i, sample in enumerate(samples):
        code = sample.get("code", "")
        task_id = sample.get("task_id", i)
        if not code:
            continue

        flake8_result = run_flake8(code)
        black_result = run_black_check(code)
        std_result = run_standard_check(code)

        flake8_total_errors += flake8_result["count"]
        if not black_result["compliant"]:
            black_non_compliant += 1
        std_check_total += std_result["count"]

        results.append({
            "task_id": task_id,
            "flake8_errors": flake8_result["count"],
            "black_compliant": black_result["compliant"],
            "std_findings": std_result["count"],
            "std_compliance": std_result["overall_compliance"],
        })

        print(f"[{i+1}/{len(samples)}] task_id={task_id}: "
              f"flake8={flake8_result['count']}, black={'✓' if black_result['compliant'] else '✗'}, "
              f"std={std_result['count']} ({std_result['overall_compliance']})")

    print()
    print("=" * 60)
    print("PEP8 规范合规性测评结果")
    print("=" * 60)
    print(f"样本数: {len(results)}")
    print(f"flake8 总错误数: {flake8_total_errors}")
    print(f"black 不合规样本: {black_non_compliant}/{len(results)} ({black_non_compliant/len(results)*100:.1f}%)")
    print(f"StandardCheckAgent 总发现数: {std_check_total}")
    print()

    # 计算一致性：flake8 有错误时，StandardCheckAgent 是否也检出
    agreement = 0
    flake8_has_error = 0
    std_has_finding = 0
    both = 0
    neither = 0
    flake8_only = 0
    std_only = 0

    for r in results:
        f_err = r["flake8_errors"] > 0
        s_err = r["std_findings"] > 0
        if f_err:
            flake8_has_error += 1
        if s_err:
            std_has_finding += 1
        if f_err and s_err:
            both += 1
        if not f_err and not s_err:
            neither += 1
        if f_err and not s_err:
            flake8_only += 1
        if not f_err and s_err:
            std_only += 1

    print("一致性分析 (flake8 vs StandardCheckAgent):")
    print(f"  flake8 检出错误: {flake8_has_error}/{len(results)} ({flake8_has_error/len(results)*100:.1f}%)")
    print(f"  StandardCheck 检出: {std_has_finding}/{len(results)} ({std_has_finding/len(results)*100:.1f}%)")
    print(f"  同时检出 (both): {both}")
    print(f"  同时未检出 (neither): {neither}")
    print(f"  仅 flake8 (false negative): {flake8_only}")
    print(f"  仅 StandardCheck (false positive/over-detect): {std_only}")

    # Cohen's Kappa
    p_o = (both + neither) / len(results)
    p_e = ((flake8_has_error / len(results)) * (std_has_finding / len(results)) +
           ((len(results) - flake8_has_error) / len(results)) * ((len(results) - std_has_finding) / len(results)))
    kappa = (p_o - p_e) / (1 - p_e) if (1 - p_e) != 0 else 0
    print(f"  Cohen's Kappa: {kappa:.3f}")

    # 按 black 合规性分组
    black_compliant_results = [r for r in results if r["black_compliant"]]
    black_non_compliant_results = [r for r in results if not r["black_compliant"]]
    print()
    print("Black 合规性分组:")
    print(f"  Black 合规: {len(black_compliant_results)} 样本")
    if black_compliant_results:
        print(f"    - flake8 平均错误: {sum(r['flake8_errors'] for r in black_compliant_results)/len(black_compliant_results):.2f}")
        print(f"    - StandardCheck 平均发现: {sum(r['std_findings'] for r in black_compliant_results)/len(black_compliant_results):.2f}")
    print(f"  Black 不合规: {len(black_non_compliant_results)} 样本")
    if black_non_compliant_results:
        print(f"    - flake8 平均错误: {sum(r['flake8_errors'] for r in black_non_compliant_results)/len(black_non_compliant_results):.2f}")
        print(f"    - StandardCheck 平均发现: {sum(r['std_findings'] for r in black_non_compliant_results)/len(black_non_compliant_results):.2f}")


if __name__ == "__main__":
    eval_pep8()
