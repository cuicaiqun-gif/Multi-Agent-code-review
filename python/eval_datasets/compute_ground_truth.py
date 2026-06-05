"""
用 Python 内置 ast 统计代码中的函数、类、导入数量，作为结构提取的 ground truth。
"""
import ast
import sys
from pathlib import Path

def analyze_file(path: Path) -> dict:
    code = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return {"functions": 0, "classes": 0, "imports": 0, "error": True}
    
    funcs = sum(1 for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))
    classes = sum(1 for node in ast.walk(tree) if isinstance(node, ast.ClassDef))
    imports = sum(1 for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)))
    return {"functions": funcs, "classes": classes, "imports": imports}

def analyze_project(src_dir: Path, pattern="*.py") -> dict:
    total = {"functions": 0, "classes": 0, "imports": 0, "files": 0}
    for f in src_dir.rglob(pattern):
        if "test" in f.name or "__pycache__" in str(f):
            continue
        result = analyze_file(f)
        if "error" not in result:
            for k in ["functions", "classes", "imports"]:
                total[k] += result[k]
            total["files"] += 1
    return total

if __name__ == "__main__":
    projects = {
        "requests": Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/home/caiqun/miniconda3/lib/python3.13/site-packages/requests"),
        "click": Path(sys.argv[2]) if len(sys.argv) > 2 else Path("/home/caiqun/miniconda3/lib/python3.13/site-packages/click"),
        "tqdm": Path(sys.argv[3]) if len(sys.argv) > 3 else Path("/home/caiqun/miniconda3/lib/python3.13/site-packages/tqdm"),
    }
    for name, path in projects.items():
        result = analyze_project(path)
        print(f"{name}: files={result['files']}, functions={result['functions']}, classes={result['classes']}, imports={result['imports']}")
