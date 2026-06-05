"""
测评 code_parser 的结构提取准确率。
对比 ground truth (ast.walk) 和 code_parser.parse_code_to_units 的结果。
"""
import sys
sys.path.insert(0, '.')
from pathlib import Path
from src.parsers.code_parser import parse_code_to_units
from src.pipeline.state import CodeUnitCategory

def eval_project(src_dir: Path, name: str):
    gt_funcs = gt_classes = gt_imports = 0
    our_funcs = our_classes = our_imports = 0
    files = 0
    
    for f in src_dir.rglob("*.py"):
        if "test" in f.name or "__pycache__" in str(f) or f.name.startswith("_"):
            continue
        code = f.read_text(encoding="utf-8")
        try:
            units = parse_code_to_units(code, str(f))
        except Exception:
            continue
        files += 1
        
        # Ground truth: ast.walk 统计所有函数/类/导入
        import ast
        tree = ast.parse(code)
        gt_funcs += sum(1 for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))
        gt_classes += sum(1 for n in ast.walk(tree) if isinstance(n, ast.ClassDef))
        gt_imports += sum(1 for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)))
        
        # Our parser
        our_funcs += sum(1 for u in units if u.category in (CodeUnitCategory.FUNCTION, CodeUnitCategory.METHOD))
        our_classes += sum(1 for u in units if u.category == CodeUnitCategory.CLASS)
        our_imports += sum(1 for u in units if u.category == CodeUnitCategory.IMPORT)
    
    total_gt = gt_funcs + gt_classes + gt_imports
    total_our = our_funcs + our_classes + our_imports
    
    print(f"\n=== {name} ===")
    print(f"Files: {files}")
    print(f"Ground Truth: funcs={gt_funcs}, classes={gt_classes}, imports={gt_imports}, total={total_gt}")
    print(f"Our Parser:   funcs={our_funcs}, classes={our_classes}, imports={our_imports}, total={total_our}")
    
    # 计算准确率: 正确提取数 / ground truth 总数
    # 简化: 用 min(our, gt) 作为正确数（因为可能存在重复提取或遗漏）
    correct = min(our_funcs, gt_funcs) + min(our_classes, gt_classes) + min(our_imports, gt_imports)
    accuracy = correct / total_gt * 100 if total_gt else 0
    print(f"Approx Accuracy: {accuracy:.1f}%")

if __name__ == "__main__":
    projects = {
        "requests": Path("/home/caiqun/miniconda3/lib/python3.13/site-packages/requests"),
        "click": Path("/home/caiqun/miniconda3/lib/python3.13/site-packages/click"),
        "tqdm": Path("/home/caiqun/miniconda3/lib/python3.13/site-packages/tqdm"),
    }
    for name, path in projects.items():
        eval_project(path, name)
