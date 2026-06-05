"""
代码解析器 — 支持多种编程语言的代码文件解析。

将代码文件转换为结构化代码单元，保留语法结构信息：
- 函数定义（名称、参数、文档字符串、圈复杂度）
- 类定义（名称、方法、继承关系）
- 导入语句
- 全局变量
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from ..pipeline.state import CodeUnit, CodeUnitCategory

# tree-sitter 多语言解析器（按需懒加载）
_TS_LANGUAGES = {}

def _get_ts_language(language: str):
    """懒加载 tree-sitter 语言 grammar。"""
    if language in _TS_LANGUAGES:
        return _TS_LANGUAGES[language]
    try:
        from tree_sitter import Language
        if language == "javascript":
            import tree_sitter_javascript as mod
            _TS_LANGUAGES[language] = Language(mod.language())
        elif language == "typescript":
            import tree_sitter_typescript as mod
            _TS_LANGUAGES[language] = Language(mod.language_typescript())
        elif language == "java":
            import tree_sitter_java as mod
            _TS_LANGUAGES[language] = Language(mod.language())
        elif language == "go":
            import tree_sitter_go as mod
            _TS_LANGUAGES[language] = Language(mod.language())
        elif language in ("cpp", "c"):
            import tree_sitter_cpp as mod
            _TS_LANGUAGES[language] = Language(mod.language())
        else:
            return None
        return _TS_LANGUAGES[language]
    except Exception:
        return None


class CodeParser:
    """统一的代码解析入口，根据文件后缀自动选择解析策略。"""

    SUPPORTED_EXTENSIONS = {
        ".py", ".js", ".ts", ".java", ".go",
        ".cpp", ".c", ".h", ".cs", ".rb",
        ".php", ".rs", ".swift", ".txt",
    }

    def parse(self, file_path: str | Path) -> str:
        """读取代码文件返回原始文本。"""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {path}")

        ext = path.suffix.lower()
        if ext not in self.SUPPORTED_EXTENSIONS:
            raise ValueError(f"不支持的文件格式: {ext}")

        return path.read_text(encoding="utf-8")


def _calc_complexity(node: ast.AST) -> int:
    """简单圈复杂度估算。"""
    complexity = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.While, ast.For, ast.ExceptHandler,
                              ast.With, ast.Assert, ast.comprehension)):
            complexity += 1
        elif isinstance(child, ast.BoolOp):
            complexity += len(child.values) - 1
    return complexity


def parse_code_to_units(code: str, file_path: str = "") -> list[CodeUnit]:
    """
    将原始代码按单元切分。

    支持Python AST解析（最精确）和其他语言的正则解析（fallback）。
    """
    language = _detect_language(file_path, code)

    if language == "python":
        try:
            return _parse_python_ast(code, file_path)
        except SyntaxError:
            pass

    # 非 Python 语言优先尝试 tree-sitter 精确解析
    if language in ("javascript", "typescript", "java", "go", "cpp", "c"):
        try:
            ts_units = _parse_with_tree_sitter(code, file_path, language)
            if ts_units:
                return ts_units
        except Exception:
            pass

    return _parse_with_regex(code, file_path, language)


def _parse_python_ast(code: str, file_path: str) -> list[CodeUnit]:
    """使用Python AST解析代码结构，遍历所有节点（包括嵌套）。"""
    tree = ast.parse(code)
    units = []
    lines = code.splitlines()

    # 找出所有类/函数定义的范围，用于判断嵌套关系
    class_ranges = []
    func_ranges = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            start = getattr(node, 'lineno', 0)
            end = getattr(node, 'end_lineno', start)
            class_ranges.append((start, end, node.name))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = getattr(node, 'lineno', 0)
            end = getattr(node, 'end_lineno', start)
            func_ranges.append((start, end, node.name))

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = getattr(node, 'lineno', 0)
            end = getattr(node, 'end_lineno', start)
            body = "\n".join(lines[start - 1:end]) if start > 0 else ""
            # 判断是否在类内部
            in_class = any(cs <= start <= ce for cs, ce, _ in class_ranges)
            units.append(
                CodeUnit(
                    name=node.name,
                    content=body,
                    category=CodeUnitCategory.METHOD if in_class else CodeUnitCategory.FUNCTION,
                    line_start=start,
                    line_end=end,
                    file_path=file_path,
                    signature=_get_func_signature(node),
                    docstring=ast.get_docstring(node) or "",
                    complexity=_calc_complexity(node),
                )
            )
        elif isinstance(node, ast.ClassDef):
            start = getattr(node, 'lineno', 0)
            end = getattr(node, 'end_lineno', start)
            body = "\n".join(lines[start - 1:end]) if start > 0 else ""
            units.append(
                CodeUnit(
                    name=node.name,
                    content=body,
                    category=CodeUnitCategory.CLASS,
                    line_start=start,
                    line_end=end,
                    file_path=file_path,
                    signature=f"class {node.name}{_get_class_bases(node)}",
                    docstring=ast.get_docstring(node) or "",
                    complexity=_calc_complexity(node),
                )
            )
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            start = getattr(node, 'lineno', 0)
            end = getattr(node, 'end_lineno', start)
            body = "\n".join(lines[start - 1:end]) if start > 0 else ""
            units.append(
                CodeUnit(
                    name=_get_import_name(node),
                    content=body,
                    category=CodeUnitCategory.IMPORT,
                    line_start=start,
                    line_end=end,
                    file_path=file_path,
                )
            )
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            start = getattr(node, 'lineno', 0)
            end = getattr(node, 'end_lineno', start)
            # 跳过嵌套在函数/类内部的赋值语句（避免与函数/类单元重复）
            inside_func_or_class = any(
                fs <= start <= fe for fs, fe, _ in func_ranges + class_ranges
            )
            if inside_func_or_class:
                continue
            body = "\n".join(lines[start - 1:end]) if start > 0 else ""
            name = _get_assign_name(node)
            units.append(
                CodeUnit(
                    name=name or "assign",
                    content=body,
                    category=CodeUnitCategory.VARIABLE,
                    line_start=start,
                    line_end=end,
                    file_path=file_path,
                )
            )

    if not units:
        units.append(
            CodeUnit(
                name="module",
                content=code,
                category=CodeUnitCategory.MODULE,
                line_start=1,
                line_end=len(lines),
                file_path=file_path,
            )
        )

    return units


def _get_func_signature(node: ast.FunctionDef) -> str:
    args = []
    for arg in node.args.args:
        if arg.annotation:
            args.append(f"{arg.arg}: {ast.unparse(arg.annotation)}")
        else:
            args.append(arg.arg)
    # 简化处理，不处理 *args, **kwargs, defaults 等
    returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"def {node.name}({', '.join(args)}){returns}"


def _get_class_bases(node: ast.ClassDef) -> str:
    if not node.bases:
        return ""
    bases = [ast.unparse(b) for b in node.bases]
    return f"({', '.join(bases)})"


def _get_import_name(node: ast.AST) -> str:
    if isinstance(node, ast.Import):
        return ", ".join(alias.name for alias in node.names)
    elif isinstance(node, ast.ImportFrom):
        module = node.module or ""
        names = ", ".join(alias.name for alias in node.names)
        return f"from {module} import {names}"
    return "import"


def _parse_with_tree_sitter(code: str, file_path: str, language: str) -> list[CodeUnit]:
    """基于 tree-sitter 的多语言 AST 解析。"""
    from tree_sitter import Parser

    ts_lang = _get_ts_language(language)
    if ts_lang is None:
        return []

    parser = Parser(ts_lang)
    tree = parser.parse(bytes(code, "utf8"))
    lines = code.splitlines()
    units = []

    # 各语言的目标节点类型映射
    FUNC_TYPES = {"function_declaration", "method_declaration", "constructor_declaration", "method_definition", "function_definition"}
    CLASS_TYPES = {"class_declaration", "type_declaration", "class_definition", "class_specifier"}

    def _extract_name(node) -> str:
        """递归查找节点名称，根据节点类型做特殊处理。"""
        node_type = node.type

        # Go method_declaration: 优先 field_identifier（方法名），找不到则回退通用逻辑
        if node_type == "method_declaration":
            for child in node.children:
                if child.type == "field_identifier":
                    return child.text.decode("utf8")
            # Java 等语言的 method_declaration 使用 identifier，继续通用逻辑

        # Go type_declaration: 找 type_spec -> type_identifier / identifier
        if node_type == "type_declaration":
            for child in node.children:
                if child.type == "type_spec":
                    for sub in child.children:
                        if sub.type in ("type_identifier", "identifier"):
                            return sub.text.decode("utf8")
            return ""

        # 通用逻辑
        for child in node.children:
            if child.type in ("identifier", "property_identifier", "field_identifier", "type_identifier"):
                return child.text.decode("utf8")
            name = _extract_name(child)
            if name:
                return name
        return ""

    def _walk(node, depth=0):
        if node.type in FUNC_TYPES:
            name = _extract_name(node)
            start = node.start_point.row + 1
            end = node.end_point.row + 1
            body = "\n".join(lines[start - 1:end]) if start > 0 else ""
            # 判断是否为方法：在类内部 或 是 method_declaration（Go/JS 方法）
            def _is_in_class(n) -> bool:
                p = n.parent
                while p:
                    if p.type in CLASS_TYPES:
                        return True
                    p = p.parent
                return False
            in_class = _is_in_class(node)
            is_method = node.type in ("method_declaration", "method_definition") or in_class
            units.append(
                CodeUnit(
                    name=name or "unnamed",
                    content=body,
                    category=CodeUnitCategory.METHOD if is_method else CodeUnitCategory.FUNCTION,
                    line_start=start,
                    line_end=end,
                    file_path=file_path,
                    signature=body.split("\n")[0].strip() if body else "",
                )
            )
        elif node.type in CLASS_TYPES:
            name = _extract_name(node)
            start = node.start_point.row + 1
            end = node.end_point.row + 1
            body = "\n".join(lines[start - 1:end]) if start > 0 else ""
            units.append(
                CodeUnit(
                    name=name or "unnamed",
                    content=body,
                    category=CodeUnitCategory.CLASS,
                    line_start=start,
                    line_end=end,
                    file_path=file_path,
                    signature=body.split("\n")[0].strip() if body else "",
                )
            )
        for child in node.children:
            _walk(child, depth + 1)

    _walk(tree.root_node)
    return units


def _parse_with_regex(code: str, file_path: str, language: str) -> list[CodeUnit]:
    """基于正则表达式的通用代码解析（fallback）。"""
    units = []
    lines = code.splitlines()

    if language in ("javascript", "typescript"):
        # 匹配 function / const fn = / class
        func_pattern = re.compile(r"^(?:async\s+)?function\s+(\w+)|^(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(|^class\s+(\w+)", re.MULTILINE)
    elif language == "java":
        func_pattern = re.compile(r"^(?:public|private|protected|static|\s)+[\w<>\[\]]+\s+(\w+)\s*\(", re.MULTILINE)
    elif language == "go":
        func_pattern = re.compile(r"^func\s+(?:\([^)]*\)\s+)?(\w+)", re.MULTILINE)
    else:
        func_pattern = re.compile(r"^def\s+(\w+)|^function\s+(\w+)|^class\s+(\w+)", re.MULTILINE)

    matches = list(func_pattern.finditer(code))

    for i, match in enumerate(matches):
        name = match.group(1) or match.group(2) or match.group(3) or "unnamed"
        start = code[:match.start()].count("\n") + 1
        if i + 1 < len(matches):
            end = code[:matches[i + 1].start()].count("\n")
        else:
            end = len(lines)
        body = "\n".join(lines[start - 1:end])

        category = CodeUnitCategory.FUNCTION
        if language in ("javascript", "typescript", "python") and re.search(r"^class\s+" + re.escape(name), match.group(0)):
            category = CodeUnitCategory.CLASS
        elif language == "java" and "class " in match.group(0):
            category = CodeUnitCategory.CLASS
        elif language == "go" and match.group(0).startswith("func"):
            # Go方法判断
            if "(" in match.group(0).split("func")[1].split(name)[0]:
                category = CodeUnitCategory.METHOD

        units.append(
            CodeUnit(
                name=name,
                content=body,
                category=category,
                line_start=start,
                line_end=end,
                file_path=file_path,
                signature=match.group(0).strip(),
            )
        )

    if not units:
        units.append(
            CodeUnit(
                name="module",
                content=code,
                category=CodeUnitCategory.MODULE,
                line_start=1,
                line_end=len(lines),
                file_path=file_path,
            )
        )

    return units


def _detect_language(file_path: str, code: str) -> str:
    """基于文件后缀和代码特征检测编程语言。"""
    ext_map = {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".java": "java",
        ".go": "go",
        ".cpp": "cpp",
        ".c": "c",
        ".h": "c",
        ".cs": "csharp",
        ".rb": "ruby",
        ".php": "php",
        ".rs": "rust",
        ".swift": "swift",
    }
    if file_path:
        ext = Path(file_path).suffix.lower()
        if ext in ext_map:
            return ext_map[ext]

    if re.search(r"^def\s+|^class\s+|^import\s+|^from\s+", code, re.MULTILINE):
        return "python"
    if re.search(r"^function\s+|^const\s+|^let\s+|^var\s+|^export\s+", code, re.MULTILINE):
        return "javascript"
    if re.search(r"^public\s+class|^private\s+|^package\s+|^import\s+java", code, re.MULTILINE):
        return "java"
    if re.search(r"^func\s+|^package\s+main|^import\s+\(", code, re.MULTILINE):
        return "go"

    return "unknown"


def _get_assign_name(node: ast.AST) -> str:
    """获取赋值语句的变量名。"""
    if isinstance(node, ast.Assign):
        targets = []
        for t in node.targets:
            if isinstance(t, ast.Name):
                targets.append(t.id)
            elif isinstance(t, ast.Tuple):
                for elt in t.elts:
                    if isinstance(elt, ast.Name):
                        targets.append(elt.id)
        return ", ".join(targets) if targets else ""
    elif isinstance(node, ast.AnnAssign):
        if isinstance(node.target, ast.Name):
            return node.target.id
    return ""
