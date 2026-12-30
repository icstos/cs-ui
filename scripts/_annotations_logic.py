"""类型注解覆盖率契约：项目里每个 Python 函数都要写全注解。

覆盖范围：``src/ui``、``src/ui_mcp``、``docs``、``scripts``、``examples``。
官网首页与组件总览都在明处写着「100% 类型注解」—— 那必须是可以跑出来、能复算
的事实，而不是一句宣传语。本脚本用 AST 逐个函数检查：

* 每个参数（``self`` / ``cls`` 除外）都有注解，包括 ``*args`` / ``**kwargs``；
* 返回值有注解（``-> None`` 也算，不能留空）；
* 私有函数、嵌套闭包、``init`` / ``__post_init__`` 这类钩子一视同仁 ——
  只查公开 API 会让"补注解"停在表面，读代码的人在下一行又失去提示。

用法::

    python scripts/_annotations_logic.py
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: got={got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def missing_annotations(path: Path) -> list[str]:
    """返回该文件里缺注解的函数清单（``行号 函数名: 缺什么``）。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    missing: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        args = [
            arg
            for arg in (node.args.posonlyargs + node.args.args + node.args.kwonlyargs)
            if arg.arg not in ("self", "cls") and arg.annotation is None
        ]
        gaps = [arg.arg for arg in args]
        if node.args.vararg is not None and node.args.vararg.annotation is None:
            gaps.append(f"*{node.args.vararg.arg}")
        if node.args.kwarg is not None and node.args.kwarg.annotation is None:
            gaps.append(f"**{node.args.kwarg.arg}")
        if node.returns is None:
            gaps.append("返回值")
        if gaps:
            missing.append(f"{node.lineno} {node.name}: {', '.join(gaps)}")
    return missing


def python_files(root: Path) -> list[Path]:
    """包内所有源码文件（跳过缓存目录）。"""
    return sorted(
        path for path in root.rglob("*.py") if "__pycache__" not in path.parts
    )


def main() -> int:
    total_files = 0
    total_gaps = 0
    for label, root in (
        ("src/ui", ROOT / "src" / "ui"),
        ("src/ui_mcp", ROOT / "src" / "ui_mcp"),
        ("docs", ROOT / "docs"),
        ("scripts", ROOT / "scripts"),
        ("examples", ROOT / "examples"),
    ):
        files = python_files(root)
        gaps: list[str] = []
        for path in files:
            for entry in missing_annotations(path):
                gaps.append(f"{path.relative_to(ROOT)}:{entry}")
        total_files += len(files)
        total_gaps += len(gaps)
        check(f"{label} 文件数 > 0", len(files) > 0, True)
        check(f"{label} 缺失注解数", len(gaps), 0)
        for gap in gaps:
            print(f"      {gap}")

    # 原生 ``@ft.control`` 的 ``init`` 与普通函数一样属于交付面，确认扫描确实看到了它们，
    # 免得将来有人把扫描条件改窄之后测试还「静默全绿」。
    seen: set[str] = set()

    class _Collector(ast.NodeVisitor):
        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            seen.add(node.name)

        visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    for path in python_files(ROOT / "src" / "ui"):
        _Collector().visit(ast.parse(path.read_text(encoding="utf-8")))
    check("扫描覆盖 init 钩子", "init" in seen, True)
    check("扫描覆盖嵌套闭包", any(name.startswith("_") for name in seen), True)
    check("总文件数", total_files > 100, True)
    check("总缺失注解数", total_gaps, 0)

    print()
    if _fails:
        print(f"{len(_fails)} 项失败：")
        for line in _fails:
            print("  -", line)
        return 1
    print(f"全部 {_passed} 项通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
