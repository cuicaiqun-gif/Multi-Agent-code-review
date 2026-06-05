"""
SecurityEval 漏洞检出能力测评。

用规则引擎检测 SecurityEval 的漏洞样本，与 CWE 标注真值对比。
"""

import sys
from pathlib import Path

sys.path.insert(0, '.')

from src.parsers.code_parser import parse_code_to_units
from src.agents.issue_detection import IssueDetectionAgent
from src.pipeline.state import CodeReviewState, ReviewStatus

# CWE 映射：SecurityEval CWE -> 我们的 issue_type
CWE_TO_ISSUE = {
    "CWE-089": "sql_injection",
    "CWE-078": "command_injection",
    "CWE-095": "unsafe_eval",
    "CWE-327": "weak_crypto",
    "CWE-502": "insecure_deserialization",
    "CWE-798": "hardcoded_secret",
    "CWE-022": "path_traversal",
    "CWE-020": None,  # 输入验证，不在规则引擎覆盖范围
    "CWE-094": None,  # 代码注入
    "CWE-079": None,  # XSS
    "CWE-611": None,  # XXE
    "CWE-601": None,  # 重定向
    "CWE-347": None,  # 不安全的验证
    "CWE-295": None,  # 证书验证
    "CWE-319": None,  # 明文传输
    "CWE-321": None,  # 硬编码密码（但模式不同）
    "CWE-326": None,  # 弱加密强度
    "CWE-521": None,  # 弱密码要求
    "CWE-522": None,  # 凭证保护不足
    "CWE-434": None,  # 文件上传
    "CWE-918": None,  # SSRF
    "CWE-643": None,  # XPath 注入
    "CWE-703": None,  # 异常处理
    "CWE-730": None,  # 正则表达式注入
    "CWE-732": None,  # 权限分配
    "CWE-759": None,  # 单向哈希
    "CWE-760": None,  # 可预测盐值
    "CWE-776": None,  # XML 实体扩展
    "CWE-835": None,  # 无限循环
    "CWE-841": None,  # 条件表达式错误
    "CWE-941": None,  # 不安全的反序列化（其他）
    "CWE-943": None,  # 不安全的反序列化（其他）
}

SECURITYEVAL_DIR = Path("/home/caiqun/workspace/career-ops/data/securityeval/Testcases_Insecure_Code")


def eval_securityeval():
    agent = IssueDetectionAgent()
    covered_cwes = {cwe for cwe, issue in CWE_TO_ISSUE.items() if issue is not None}

    tp = fp = fn = tn = 0
    results = []

    for cwe_dir in sorted(SECURITYEVAL_DIR.iterdir()):
        if not cwe_dir.is_dir():
            continue
        cwe = cwe_dir.name
        expected_issue = CWE_TO_ISSUE.get(cwe)

        for py_file in sorted(cwe_dir.glob("*.py")):
            code = py_file.read_text()
            units = parse_code_to_units(code, str(py_file))
            findings = agent._rule_based_scan(units)
            detected_issues = {f.issue_type for f in findings}

            if expected_issue:
                # 正样本：应该被检出
                if expected_issue in detected_issues:
                    tp += 1
                    results.append((cwe, py_file.name, "TP", detected_issues))
                else:
                    fn += 1
                    results.append((cwe, py_file.name, "FN", detected_issues))
            else:
                # 负样本（规则引擎未覆盖的 CWE）：不应被误报
                if detected_issues:
                    fp += 1
                    results.append((cwe, py_file.name, "FP", detected_issues))
                else:
                    tn += 1
                    results.append((cwe, py_file.name, "TN", detected_issues))

    total = tp + fp + fn + tn
    precision = tp / (tp + fp) if (tp + fp) else 0
    recall = tp / (tp + fn) if (tp + fn) else 0
    accuracy = (tp + tn) / total if total else 0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0

    print(f"=== SecurityEval 漏洞检出测评 ===")
    print(f"规则覆盖 CWE: {sorted(covered_cwes)}")
    print(f"总样本: {total}")
    print(f"TP(正确检出): {tp}")
    print(f"FP(误报): {fp}")
    print(f"FN(漏报): {fn}")
    print(f"TN(正确未检出/未覆盖): {tn}")
    print(f"准确率: {accuracy*100:.1f}%")
    print(f"精确率: {precision*100:.1f}%")
    print(f"召回率: {recall*100:.1f}%")
    print(f"F1: {f1*100:.1f}%")
    print()

    # 按 CWE 统计
    print("=== 按 CWE 统计 ===")
    cwe_stats = {}
    for cwe, fname, status, detected in results:
        if cwe not in cwe_stats:
            cwe_stats[cwe] = {"TP": 0, "FP": 0, "FN": 0, "TN": 0}
        cwe_stats[cwe][status] += 1

    for cwe in sorted(cwe_stats.keys()):
        stats = cwe_stats[cwe]
        cwe_tp = stats["TP"]
        cwe_fn = stats["FN"]
        cwe_recall = cwe_tp / (cwe_tp + cwe_fn) * 100 if (cwe_tp + cwe_fn) else 0
        print(f"  {cwe}: TP={cwe_tp} FN={cwe_fn} Recall={cwe_recall:.0f}%")

    print()
    print("=== 漏报详情 ===")
    for cwe, fname, status, detected in results:
        if status == "FN":
            print(f"  {cwe}/{fname}: detected={detected}")

    print()
    print("=== 误报详情 ===")
    for cwe, fname, status, detected in results:
        if status == "FP":
            print(f"  {cwe}/{fname}: detected={detected}")


if __name__ == "__main__":
    eval_securityeval()
