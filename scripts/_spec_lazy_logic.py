"""组件文档 SPEC 惰性加载单测（AST + 子进程，不需要窗口）。

覆盖三件事：

1. **静态结构（AST）**：目标组件模块顶层不运行期导入 ``ui.core.spec``，也不在
   顶层构造 ``Spec`` / ``Example``；模块提供 PEP 562 ``__getattr__`` 与 ``__dir__``。
2. **运行期行为（子进程）**：新进程里只 import 组件模块，``"SPEC"`` 不在
   ``module.__dict__``；访问 ``module.SPEC`` 后才构建并写回缓存，二次访问同一对象。
3. **目录一致**：``catalog.load(key).name`` 与拆分前一致；``code.py`` 的
   ``SPECS`` 覆盖其共模块条目，公开导出 ``from ui import Code/CodeEditor/Json/CodeView``
   不变；``app.py`` 不再保留 Home/About/Contact/Template 演示组件。

用法::

    python scripts/_spec_lazy_logic.py
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from ui.core import catalog  # noqa: E402

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    """断言并记录一项结果。"""
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def section(title: str) -> None:
    """打印分节标题。"""
    print(f"\n== {title} ==")


#: 目标模块 → 相对 ``src`` 的源码路径（不导入即可做 AST 检查）。
TARGETS: dict[str, str] = {
    "ui.input.code": "ui/input/code.py",
    "ui.navigation.menu": "ui/navigation/menu.py",
    "ui.display.tree": "ui/display/tree.py",
    "ui.input.color_picker": "ui/input/color_picker.py",
}

#: 共模块 ``code.py`` 对应的目录键（``SPECS`` 必须覆盖这些）。
CODE_SPEC_KEYS: tuple[str, ...] = ("code", "json", "code_editor", "code_view")

#: 源码里的 SPEC 组件名（与模块一一对应）。
SPEC_NAMES: dict[str, str] = {
    "ui.input.code": "Code",
    "ui.navigation.menu": "Menu",
    "ui.display.tree": "Tree",
    "ui.input.color_picker": "ColorPicker",
}

#: 拆分前后都必须一致的目录键 → 组件名。
EXPECTED_NAMES: dict[str, str] = {
    "code": "Code",
    "json": "Json",
    "code_editor": "CodeEditor",
    "code_view": "CodeView",
    "menu": "Menu",
    "tree": "Tree",
    "color_picker": "ColorPicker",
}

#: ``code.py`` 公开门面必须保持的导出名。
CODE_PUBLIC_NAMES: tuple[str, ...] = (
    "CODE_SPEC",
    "EDITOR_SPEC",
    "JSON_SPEC",
    "VIEW_SPEC",
    "SPECS",
    "Code",
    "CodeEditor",
    "Json",
    "CodeView",
)


def _top_level_nodes(tree: ast.Module) -> list[ast.stmt]:
    """模块顶层语句（不含函数 / 类 / ``if __name__`` 内部）。"""
    return list(tree.body)


def _imported_from_spec(node: ast.stmt) -> bool:
    """该顶层语句是否导入 ``ui.core.spec``。"""
    if isinstance(node, ast.ImportFrom):
        return bool(node.module and node.module.endswith("core.spec"))
    if isinstance(node, ast.Import):
        return any(alias.name.endswith("core.spec") for alias in node.names)
    return False


def _top_level_spec_calls(tree: ast.Module) -> list[str]:
    """顶层赋值里直接调用 ``Spec(...)`` / ``Example(...)`` 的名字。"""
    found: list[str] = []
    for node in _top_level_nodes(tree):
        value: ast.expr | None = None
        if isinstance(node, ast.Assign):
            value = node.value
        elif isinstance(node, ast.AnnAssign):
            value = node.value
        if value is None:
            continue
        for sub in ast.walk(value):
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name):
                if sub.func.id in {"Spec", "Example"}:
                    found.append(sub.func.id)
    return found


section("AST：目标模块不运行期构建 SPEC")

for module_name, rel_path in TARGETS.items():
    source = (SRC / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(source)
    check(f"{module_name} 顶层不 import ui.core.spec", not any(
        _imported_from_spec(node) for node in _top_level_nodes(tree)
    ), True)
    check(f"{module_name} 顶层不构造 Spec/Example", _top_level_spec_calls(tree), [])
    functions = {
        node.name for node in _top_level_nodes(tree) if isinstance(node, ast.FunctionDef)
    }
    check(f"{module_name} 定义 __getattr__", "__getattr__" in functions, True)
    check(f"{module_name} 定义 __dir__", "__dir__" in functions, True)

section("AST：app.py 已移除演示组件")

app_tree = ast.parse((SRC / "ui/app.py").read_text(encoding="utf-8"))
app_names = {
    node.name for node in app_tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))
}
for demo in ("Home", "About", "Contact", "Template"):
    check(f"app.py 不再定义 {demo}", demo in app_names, False)
check("app.py 保留 App", "App" in app_names, True)


def _run_child(code: str) -> dict[str, object]:
    """执行子进程脚本并解析其 JSON 输出。"""
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"子进程失败：{proc.stderr.strip()}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


section("子进程：导入后不构造 SPEC，访问后才构建并缓存")

for module_name in TARGETS:
    child = f"""
import json, sys
sys.path.insert(0, {str(SRC)!r})
import importlib
m = importlib.import_module({module_name!r})
before_spec = "SPEC" in m.__dict__
before_specs = "SPECS" in m.__dict__
spec = getattr(m, "SPEC")
after_spec = "SPEC" in m.__dict__
again = getattr(m, "SPEC")
result = {{
    "before_spec": before_spec,
    "before_specs": before_specs,
    "after_spec": after_spec,
    "same": spec is again,
    "name": spec.name,
}}
print(json.dumps(result))
"""
    got = _run_child(child)
    check(f"{module_name} 导入后无 SPEC", got["before_spec"], False)
    if module_name == "ui.input.code":
        check(f"{module_name} 导入后无 SPECS", got["before_specs"], False)
    check(f"{module_name} 访问 SPEC 后已缓存", got["after_spec"], True)
    check(f"{module_name} 二次访问同一对象", got["same"], True)
    check(
        f"{module_name} SPEC.name 正确",
        got["name"],
        SPEC_NAMES[module_name],
    )

section("子进程：公开门面与 SPECS 覆盖")

facade_child = f"""
import json, sys
sys.path.insert(0, {str(SRC)!r})
import ui.input.code as code
names = sorted(set(code.__all__))
importable = all(
    name in names for name in {list(CODE_PUBLIC_NAMES)!r}
)
from ui import Code, CodeEditor, Json, CodeView  # noqa: F401
specs = code.SPECS
keys = sorted(specs)
spec_names = {{key: specs[key].name for key in keys}}
print(json.dumps({{
    "all": names,
    "has_public": importable,
    "keys": keys,
    "spec_names": spec_names,
    "spec_is_code": code.SPEC is code.CODE_SPEC,
}}))
"""
facade = _run_child(facade_child)
check("code.__all__ 含公开导出", facade["has_public"], True)
check("code.SPECS 键覆盖共模块条目", sorted(CODE_SPEC_KEYS), facade["keys"])
check(
    "code.SPECS 各键对应组件名",
    facade["spec_names"],
    {
        "code": "Code",
        "json": "Json",
        "code_editor": "CodeEditor",
        "code_view": "CodeView",
    },
)
check("code.SPEC 是 CODE_SPEC 别名", facade["spec_is_code"], True)

section("子进程：catalog.load(key).name 与拆分前一致")

catalog_child = f"""
import json, sys
sys.path.insert(0, {str(SRC)!r})
from ui.core import catalog
keys = {list(EXPECTED_NAMES)!r}
print(json.dumps({{key: catalog.load(key).name for key in keys}}))
"""
loaded = _run_child(catalog_child)
for key, want_name in EXPECTED_NAMES.items():
    check(f"catalog.load({key!r}).name", loaded[key], want_name)

section("主进程：catalog 加载后模块可复用 SPEC")

check("catalog 目录包含 code 共模块条目", sorted(CODE_SPEC_KEYS), sorted(
    key for key in catalog.ENTRIES if key in CODE_SPEC_KEYS
))

# ---------------------------------------------------------------------------
if _fails:
    print(f"\n{len(_fails)} 项失败 / {_passed} 项通过")
    for item in _fails:
        print("  -", item)
    sys.exit(1)
print(f"\n全部 {_passed} 项通过")
