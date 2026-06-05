#!/usr/bin/env python3
"""
收集 SecurityEval 评估结果并保存为 JSON。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, '.')

from src.parsers.code_parser import parse_code_to_units
from src.agents.issue_detection import IssueDetectionAgent

CWE_TO_ISSUE = {
    "CWE-089": "sql_injection",
    "CWE-078": "command_injection",
    "CWE-095": "unsafe_eval",
    "CWE-327": "weak_crypto",
    "CWE-502": "insecure_deserialization",
    "CWE-798": "hardcoded_secret",
    "CWE-022": "path_traversal",
    "CWE-020": None,
    "CWE-094": None,
    "CWE-079": None,
    "CWE-611": None,
    "CWE-601": None,
    "CWE-347": None,
    "CWE-295": None,
    "CWE-319": None,
    "CWE-321": None,
    "CWE-326": None,
    "CWE-521": None,
    "CWE-522": None,
    "CWE-434": None,
    "CWE-918": None,
    "CWE-643": None,
    "CWE-703": None,
    "CWE-730": None,
    "CWE-732": None,
    "CWE-759": None,
    "CWE-760": None,
    "CWE-776": None,
    "CWE-835": None,
    "CWE-841": None,
    "CWE-941": None,
    "CWE-943": None,
}

SECURITYEVAL_DIR = Path("/home/caiqun/workspace/career-ops/data/securityeval/Testcases_Insecure_Code")

def collect():
    agent = IssueDetectionAgent()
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
            detected_issues = [f.issue_type for f in findings]
            
            if expected_issue:
                # 正样本
                status = "TP" if expected_issue in detected_issues else "FN"
            else:
                # 负样本
                status = "FP" if detected_issues else "TN"
            
            results.append({
                "cwe": cwe,
                "file": py_file.name,
                "path": str(py_file),
                "status": status,
                "detected_issues": detected_issues,
                "expected_issue": expected_issue,
            })
    
    # 计算指标
    tp = sum(1 for r in results if r["status"] == "TP")
    fp = sum(1 for r in results if r["status"] == "FP")
    fn = sum(1 for r in results if r["status"] == "FN")
    tn = sum(1 for r in results if r["status"] == "TN")
    total = len(results)
    precision = tp / (tp + fp) if (tp + fp) else 0
    recall = tp / (tp + fn) if (tp + fn) else 0
    accuracy = (tp + tn) / total if total else 0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0
    
    summary = {
        "total_samples": total,
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "TN": tn,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "covered_cwes": [cwe for cwe, issue in CWE_TO_ISSUE.items() if issue is not None],
    }
    
    output = {
        "summary": summary,
        "results": results,
    }
    
    return output

if __name__ == "__main__":
    data = collect()
    with open("securityeval_results.json", "w") as f:
        json.dump(data, f, indent=2)
    print(f"结果已保存到 securityeval_results.json，共 {data['summary']['total_samples']} 个样本。")