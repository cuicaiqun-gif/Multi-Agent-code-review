"""
Refactor Agent 重构建议质量测评。

构造 5 个有明确坏味道的代码片段，跑 RefactorSuggestionAgent，
人工评判重构建议的合理性、完整性和可执行性。
"""

import sys

sys.path.insert(0, ".")

from src.parsers.code_parser import parse_code_to_units
from src.agents.issue_detection import IssueDetectionAgent
from src.agents.standard_check import StandardCheckAgent
from src.agents.refactor_suggestion import RefactorSuggestionAgent
from src.pipeline.state import CodeReviewState, ReviewStatus, IssueSeverity

TEST_CASES = [
    {
        "name": "SQL 注入 + 硬编码密码",
        "code": '''
def login(username, password):
    conn = sqlite3.connect("app.db")
    cursor = conn.cursor()
    query = "SELECT * FROM users WHERE name = '" + username + "' AND pwd = '" + password + "'"
    cursor.execute(query)
    result = cursor.fetchone()
    API_KEY = "sk-1234567890abcdef"
    return result is not None
''',
    },
    {
        "name": "裸 except + 资源泄漏",
        "code": '''
def process_file(filename):
    f = open(filename, "r")
    try:
        data = f.read()
        result = eval(data)
    except:
        result = None
    return result
''',
    },
    {
        "name": "重复代码 + 魔法数字",
        "code": '''
def calculate_price_a(qty):
    return qty * 9.99 + 5.0

def calculate_price_b(qty):
    return qty * 9.99 + 5.0

def calculate_price_c(qty):
    return qty * 9.99 + 5.0
''',
    },
    {
        "name": "深层嵌套 + 无文档",
        "code": '''
def process(data):
    result = []
    for item in data:
        if item:
            for sub in item:
                if sub > 0:
                    for s in sub:
                        if s % 2 == 0:
                            result.append(s * 2)
    return result
''',
    },
    {
        "name": "MD5 + 无输入校验",
        "code": '''
def hash_user_input(text):
    import hashlib
    return hashlib.md5(text.encode()).hexdigest()

def divide(a, b):
    return a / b
''',
    },
]


def eval_refactor():
    issue_agent = IssueDetectionAgent()
    std_agent = StandardCheckAgent()
    ref_agent = RefactorSuggestionAgent()

    print("=" * 60)
    print("Refactor Agent 重构建议质量测评")
    print("=" * 60)

    total_suggestions = 0
    has_critical = 0
    has_original_code = 0
    has_refactored_code = 0
    has_reason = 0

    for i, case in enumerate(TEST_CASES, 1):
        name = case["name"]
        code = case["code"]
        print(f"\n[{i}/{len(TEST_CASES)}] {name}")
        print("-" * 40)

        units = parse_code_to_units(code, f"case_{i}.py")
        state = CodeReviewState(
            review_id=f"refactor_{i}",
            code=code,
            language="python",
            code_units=units,
            status=ReviewStatus.PENDING,
        )

        # Issue Detection (with retry)
        for attempt in range(3):
            try:
                r1 = issue_agent(state)
                state.issue_findings = r1.get("issue_findings", [])
                break
            except Exception as e:
                if "429" in str(e) and attempt < 2:
                    import time
                    time.sleep(5)
                else:
                    raise

        # Standard Check (with retry)
        for attempt in range(3):
            try:
                r2 = std_agent(state)
                state.standard_findings = r2.get("standard_findings", [])
                state.missing_standards = r2.get("missing_standards", [])
                break
            except Exception as e:
                if "429" in str(e) and attempt < 2:
                    import time
                    time.sleep(5)
                else:
                    raise

        # Refactor (with retry)
        for attempt in range(3):
            try:
                r3 = ref_agent(state)
                suggestions = r3.get("suggestions", [])
                break
            except Exception as e:
                if "429" in str(e) and attempt < 2:
                    import time
                    time.sleep(5)
                else:
                    raise

        print(f"  Issue findings: {len(state.issue_findings)}")
        print(f"  Standard findings: {len(state.standard_findings)}")
        print(f"  Refactor suggestions: {len(suggestions)}")

        for s in suggestions:
            total_suggestions += 1
            if s.priority in (IssueSeverity.CRITICAL, IssueSeverity.HIGH):
                has_critical += 1
            if s.original_code and s.original_code != "（缺失）":
                has_original_code += 1
            if s.refactored_code and s.refactored_code != "# TODO":
                has_refactored_code += 1
            if s.reason:
                has_reason += 1
            print(f"    - [{s.priority.value}] {s.reason[:60]}...")

    print()
    print("=" * 60)
    print("汇总")
    print("=" * 60)
    print(f"测试用例数: {len(TEST_CASES)}")
    print(f"总建议数: {total_suggestions}")
    print(f"含 Critical/High 优先级: {has_critical}")
    print(f"含原始代码: {has_original_code}/{total_suggestions} ({has_original_code/total_suggestions*100:.1f}%)")
    print(f"含重构代码: {has_refactored_code}/{total_suggestions} ({has_refactored_code/total_suggestions*100:.1f}%)")
    print(f"含重构原因: {has_reason}/{total_suggestions} ({has_reason/total_suggestions*100:.1f}%)")


if __name__ == "__main__":
    eval_refactor()
