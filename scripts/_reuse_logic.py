"""组件复用契约测试（静态 AST 审计，不需要窗口）。

守住两条规则：

1. **组合件优先复用框架组件**：分页跳页 / 条数、穿梭框搜索、SearchBar 建议行、
   Tree 过滤、AlertDialog 表单、Tasks 进度条、ImageGridView / ProgressBar 示例
   滑块、Tour 示例开关等，不再直接 new 原生 Flet 控件。
2. **原生控件只留在底层原语 / 专用编辑器里**：``Input`` / ``SelectBox`` /
   ``SearchField`` / ``Slider`` 等自身实现，以及需要无边框内嵌或高亮叠层的
   ``CodeEditor``、``Composer``、``ColorPicker``、``Questionnaire`` 等专用控件；
   文件白名单外的 ``ft.TextField`` / ``ft.Dropdown`` 等调用一律报错，避免回潮。

用法::

    python scripts/_reuse_logic.py
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "ui"

_fails = 0
_passes = 0


def check(name: str, got: object, want: object) -> None:
    """打印一条契约断言结果并累计通过 / 失败数。"""
    global _fails, _passes
    if got == want:
        _passes += 1
        print(f"PASS  {name}")
    else:
        _fails += 1
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def _walk_files() -> list[Path]:
    """列出 ``src/ui`` 下全部 Python 源码（排除缓存目录）。"""
    return sorted(path for path in SRC.rglob("*.py") if "__pycache__" not in path.parts)


def _raw_flet_calls(path: Path) -> list[tuple[str, int]]:
    """用 AST 找出文件里所有 ``ft.<Control>(...)`` 构造函数调用。

    只看真实 Call 节点，不会把文档字符串 / 注释里的示例代码误判成调用。
    """
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    calls: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Name)
            and func.value.id == "ft"
        ):
            calls.append((func.attr, node.lineno))
    return calls


def test_raw_controls_are_whitelisted() -> None:
    """原生控件调用只允许出现在底层原语 / 专用编辑器白名单文件里。"""
    allowed: dict[str, frozenset[str]] = {
        "TextField": frozenset(
            {
                "input.py",
                "search_field.py",
                "number_input.py",
                "multi_select.py",
                "date_input.py",
                "datetime_input.py",
                # ColorPicker 的视图层（状态机/纯逻辑/视图/SPEC 三件套）：
                # 十六进制与 RGB/HSL 数值框仍是面板内的无边框专用输入。
                "_color_picker_view.py",
                # CodeEditor 的编辑内核（code.py 拆出的实现模块）：
                # 单层编辑仍需 TextField 承接原生光标与输入法。
                "_code_editor.py",
                "cascader.py",
                "questionnaire.py",
                "composer.py",
                "chat_container.py",
            }
        ),
        "Dropdown": frozenset({"select_box.py"}),
        "Slider": frozenset({"slider.py"}),
        "RangeSlider": frozenset({"slider.py"}),
        "ListTile": frozenset(),
        "Switch": frozenset(),
        # 进度条本体就是 ft.ProgressBar 的主题感知封装（语义色 / 轨道跟随前景）。
        "ProgressBar": frozenset({"progress_bar.py"}),
    }
    violations: list[str] = []
    for path in _walk_files():
        for control, line in _raw_flet_calls(path):
            names = allowed.get(control)
            if names is not None and path.name not in names:
                violations.append(f"{path.relative_to(SRC)}:{line}: ft.{control}(...)")
    check("原生控件调用全部在白名单内", violations, [])


def test_composite_targets_use_framework() -> None:
    """本次梳理的复合组件必须继续通过框架组件组合。"""
    targets: tuple[tuple[str, tuple[str, ...]], ...] = (
        (
            "navigation/pagination.py",
            ("Input(", "SelectBox(", "text_align=ft.TextAlign.CENTER", "tight=True"),
        ),
        ("input/transfer.py", ("SearchField(", "SearchFieldPalette(")),
        ("input/search_bar.py", ("ListTile(",)),
        ("layout/list_view.py", ("ListTile(",)),
        ("layout/page.py", ("ListTile(",)),
        # 树过滤示例随 SPEC 拆到 _tree_spec.py，过滤仍复用框架 SearchField / Button。
        ("display/_tree_spec.py", ("SearchField(", "Button(")),
        ("feedback/alert_dialog.py", ("Input(",)),
        ("feedback/progress_bar.py", ("Slider(",)),
        # 演示（示例页）随 SPEC 拆到 _tour_spec.py，开关仍复用框架组件。
        ("feedback/_tour_spec.py", ("Switch(",)),
        ("ai/tasks.py", ("ProgressBar(",)),
        ("display/image_gridview.py", ("Slider(",)),
    )
    for rel, needles in targets:
        source = (SRC / rel).read_text(encoding="utf-8")
        missing = [needle for needle in needles if needle not in source]
        check(f"{rel} 复用框架组件", missing, [])


def test_input_select_tight_variants() -> None:
    """窄槽位复用契约：Input / SelectBox 提供 tight 档，分页不再另写裸控件。"""
    input_src = (SRC / "input" / "input.py").read_text(encoding="utf-8")
    select_src = (SRC / "input" / "select_box.py").read_text(encoding="utf-8")
    check("Input 提供 tight 字段", "tight: bool = False" in input_src, True)
    check("Input 提供 text_align 字段", "text_align: ft.TextAlign" in input_src, True)
    check("SelectBox 提供 tight 字段", "tight: bool = False" in select_src, True)
    check("SelectBox tight 箭头收到 16", 'ICON_SIZE["md"] if self.tight' in select_src, True)


def main() -> int:
    """执行全部复用契约断言并返回进程退出码。"""
    for fn in (
        test_raw_controls_are_whitelisted,
        test_composite_targets_use_framework,
        test_input_select_tight_variants,
    ):
        print(f"\n=== {fn.__name__} ===")
        fn()
    print(f"\n{'=' * 46}\n{_passes} passed, {_fails} failed")
    return 1 if _fails else 0


if __name__ == "__main__":
    raise SystemExit(main())