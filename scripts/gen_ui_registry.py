"""生成 ``src/ui/_registry.py`` 和 ``src/ui/__init__.pyi``。

为什么需要这张表（改前先读）：``ui/__init__.py`` 不再 eager star-import 全部子包，
而是靠 PEP 562 的模块级 ``__getattr__`` 按需加载。导出逐渐增多后就无法手写，
也不该手写 —— 漏一个就是 ``from ui import X`` 静默失效。所以由本脚本从各子包
真实的 ``__all__`` 生成，并在 CI / 提交前用 ``--check`` 校验有没有漂移。
类型桩把惰性导出显式映射到实际实现模块，供 IDE 补全与跳转定义。

用法::

    python scripts/gen_ui_registry.py           # 重新生成
    python scripts/gen_ui_registry.py --check   # 只校验，不一致则退出码 1
"""

from __future__ import annotations

import argparse
import ast
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

#: 子包导入顺序 = 覆盖顺序（后者覆盖前者），与原先 ``__init__`` 里 star-import 的顺序一致
ORDER: tuple[str, ...] = (
    "ai",
    "chart",
    "core",
    "display",
    "feedback",
    "input",
    "layout",
    "navigation",
)

TARGET = ROOT / "src" / "ui" / "_registry.py"
STUB_TARGET = ROOT / "src" / "ui" / "__init__.pyi"
PACKAGE_INIT = ROOT / "src" / "ui" / "__init__.py"

HEADER = '''"""组件名 → 所属子模块（**自动生成，勿手改**）。

由 ``python scripts/gen_ui_registry.py`` 从各子包的 ``__all__`` 生成，
``python scripts/gen_ui_registry.py --check`` 校验是否与源码一致。

``ui/__init__.py`` 用它实现 PEP 562 懒加载：``import ui`` 只加载 flet 本身，
具体组件在第一次被访问时才导入所属子包（图表子包会拖进 matplotlib / plotly，
必须留在使用点之后）。
"""

from __future__ import annotations

#: 名字 → 子模块；``getattr(importlib.import_module(模块), 名字)`` 即为该导出
COMPONENT_MODULES: dict[str, str] = {
'''


def build() -> dict[str, str]:
    """按 ORDER 收集各子包的 ``__all__``（后者覆盖前者）。"""
    mapping: dict[str, str] = {}
    for sub in ORDER:
        module = importlib.import_module(f"ui.{sub}")
        names = getattr(module, "__all__", None)
        if not names:
            raise SystemExit(f"ui.{sub} 缺少 __all__，无法生成注册表")
        for name in names:
            mapping[name] = f"ui.{sub}"
    return mapping


def render(mapping: dict[str, str]) -> str:
    lines = [HEADER]
    for name in sorted(mapping):
        lines.append(f'    "{name}": "{mapping[name]}",\n')
    lines.append("}\n")
    return "".join(lines)


def _literal_assignment(path: Path, name: str) -> object:
    """读取源码中的字面量赋值，避免执行门面文件来提取导出配置。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
            value = node.value
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
            value = node.value
        else:
            continue
        if value is not None and any(
            isinstance(target, ast.Name) and target.id == name for target in targets
        ):
            return ast.literal_eval(value)
    raise SystemExit(f"{path} 缺少可静态读取的 {name}")


def _lazy_exports(sub: str) -> dict[str, str]:
    """读取子包 ``lazy_exports`` 的 name → implementation module 映射。"""
    path = ROOT / "src" / "ui" / sub / "__init__.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for statement in tree.body:
        if (
            isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
            and statement.target.id == "_ORIGIN"
            and statement.value is not None
        ):
            exports = ast.literal_eval(statement.value)
            if isinstance(exports, dict):
                return exports
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "lazy_exports"
            and len(node.args) >= 2
        ):
            exports = ast.literal_eval(node.args[1])
            if isinstance(exports, dict):
                return exports
    raise SystemExit(f"{path} 缺少静态 lazy_exports 映射")


def render_stub(mapping: dict[str, str]) -> str:
    """为 IDE 生成静态 re-export，绕过 Pylance 无法推导的运行时 ``__getattr__``。"""
    origins = {sub: _lazy_exports(sub) for sub in ORDER}
    flet_module = importlib.import_module("flet")
    lines = [
        '"""Generated public API declarations for Pylance; do not edit."""',
        "",
        "# ruff: noqa: I001, RUF022",
        "import flet as flet",
        "from flet import *",
        "",
        "ft = flet",
    ]

    reexports: dict[str, str] = {}
    external_imports: list[str] = []
    for name, package in sorted(mapping.items()):
        sub = package.removeprefix("ui.")
        relative_module = origins[sub].get(name)
        if relative_module is None:
            raise SystemExit(f"ui.{sub} 的 {name} 不在 lazy_exports 映射中")
        reexports[name] = f".{sub}{relative_module}"

    extras = _literal_assignment(PACKAGE_INIT, "_EXTRA_LAZY")
    if not isinstance(extras, dict):
        raise SystemExit(f"{PACKAGE_INIT} 的 _EXTRA_LAZY 必须是字典")
    for name, module in sorted(extras.items()):
        if module.startswith("ui."):
            reexports[name] = "." + module.removeprefix("ui.")
        else:
            external_imports.append(f"from {module} import {name} as {name}")

    flet_submodules = _literal_assignment(PACKAGE_INIT, "_FLET_SUBMODULES")
    if not isinstance(flet_submodules, tuple):
        raise SystemExit(f"{PACKAGE_INIT} 的 _FLET_SUBMODULES 必须是元组")
    external_imports.extend(f"from flet import {name}" for name in flet_submodules)
    lines.extend(sorted(external_imports))

    submodules = _literal_assignment(PACKAGE_INIT, "_SUBMODULES")
    if not isinstance(submodules, tuple):
        raise SystemExit(f"{PACKAGE_INIT} 的 _SUBMODULES 必须是元组")
    lines.append("")
    lines.extend(f"from . import {name} as {name}" for name in submodules)

    reexports.update(
        {
            "FLET_MIN": ".version",
            "FLET_SERIES": ".version",
            "FLET_VERSION": ".version",
            "require_flet": ".version",
        }
    )
    lines.extend(
        f"from {module} import {name} as {name}"
        for name, module in sorted(
            reexports.items(), key=lambda item: (item[1], item[0])
        )
    )
    public_names = {
        *flet_module.__all__,
        *mapping,
        *extras,
        *submodules,
        *flet_submodules,
        "ft",
    }
    lines.extend(
        [
            "",
            "__all__ = [",
            *(f'    "{name}",' for name in sorted(public_names)),
            "]",
            "",
            "__version__: str",
            "__pkg_name__: str",
            "__author__: str",
            "__email__: str",
            "__copyright__: str",
            "__url__: str",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只校验，不写文件")
    args = parser.parse_args()

    mapping = build()
    outputs = {
        TARGET: render(mapping),
        STUB_TARGET: render_stub(mapping),
    }
    if args.check:
        stale = [
            path
            for path, text in outputs.items()
            if not path.exists() or path.read_text(encoding="utf-8") != text
        ]
        if stale:
            for path in stale:
                print(f"{path} 与源码不一致，请运行 python scripts/gen_ui_registry.py")
            return 1
        print(f"导出注册表与类型桩已是最新（{len(mapping)} 个导出）")
        return 0

    for path, text in outputs.items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"已写入 {path}")
    print(f"共生成 {len(mapping)} 个导出")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
