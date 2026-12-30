"""性能契约纯逻辑单测（不需要窗口）。

守住三条"快"的结构性约定 —— 它们不会让界面报错，只会在真实使用里变卡：

1. **样式值对象按入参缓存**：``outline_input`` / ``underline_input`` /
   ``menu_surface`` 每次重渲染都要取；缓存后是同值身份，不同入参仍分得开。
2. **面板闭合时不构建**：DateInput / DateTimeInput / Cascader / MultiSelect 的
   面板（月历 42 格、选项列表、整个二级面板）只在展开时构建；闭合态多造一次
   就是白扔几毫秒。只在展开态才构建的 ColorPicker 是基线。
3. **行级控件精简**：Tree 的默认行不外包 ``GestureDetector``、无引导线时缩进
   折进内边距、叶子箭头位折进内边距。

用法::

    python scripts/_perf_logic.py
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import flet as ft  # noqa: E402
from flet.controls import context as _context  # noqa: E402

from ui.core import styles  # noqa: E402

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


def section(title: str) -> None:
    print(f"\n== {title} ==")


class FakePage:
    """浮层类组件需要的页面最小面：宽高、overlay、views、update()。"""

    width = 1200
    height = 800

    def __init__(self) -> None:
        self.overlay: list = []
        self.views: list = []

    def update(self) -> None:
        pass


# ---------------------------------------------------------------------------
section("样式值对象缓存")
# ---------------------------------------------------------------------------
a = styles.outline_input(6, ft.Colors.OUTLINE_VARIANT, ft.Colors.PRIMARY)
b = styles.outline_input(6, ft.Colors.OUTLINE_VARIANT, ft.Colors.PRIMARY)
check("outline_input 同入参返回同一实例", a is b, True)
check(
    "outline_input 必含三档状态（给了常规色时另有 DISABLED）",
    {ft.ControlState.DEFAULT, ft.ControlState.FOCUSED, ft.ControlState.ERROR} <= set(a),
    True,
)
check("outline_input 显式常规色时补 DISABLED 档", ft.ControlState.DISABLED in a, True)
c = styles.outline_input(8, ft.Colors.OUTLINE_VARIANT, ft.Colors.PRIMARY)
check("outline_input 入参不同则分开缓存", a is not c, True)
d = styles.outline_input(color=ft.Colors.OUTLINE_VARIANT)
e = styles.outline_input(color=ft.Colors.OUTLINE_VARIANT)
check("outline_input 关键字与位置参数等价命中", d is e, True)
check(
    "underline_input 同入参复用",
    styles.underline_input() is styles.underline_input(),
    True,
)
ms1 = styles.menu_surface()
ms2 = styles.menu_surface()
check("menu_surface 同入参复用", ms1 is ms2, True)
ms3 = styles.menu_surface(alignment=ft.Alignment.TOP_LEFT, min_width=160)
check("menu_surface alignment/min_width 不同则另建", ms3 is not ms1, True)
check("menu_surface alignment 保留", (ms3.alignment.x, ms3.alignment.y), (-1.0, -1.0))


# ---------------------------------------------------------------------------
section("面板闭合态懒构建")
# ---------------------------------------------------------------------------
from _harness import build  # noqa: E402
from ui.input.cascader import Cascader, CascaderNode  # noqa: E402
from ui.input.date_input import DateInput  # noqa: E402
from ui.input.datetime_input import DateTimeInput  # noqa: E402
from ui.input.panel_field import HOVER_BG  # noqa: E402
from ui.input.multi_select import MultiSelect  # noqa: E402

_page = FakePage()
_token = _context._context_page.set(_page)

try:
    for label, make in (
        ("DateInput", lambda: DateInput(value=None)),
        ("DateTimeInput", lambda: DateTimeInput()),
        ("MultiSelect", lambda: MultiSelect(options=["A", "B", "C"])),
        (
            "Cascader",
            lambda: Cascader(
                options=[CascaderNode("浙江", children=[CascaderNode("杭州")])]
            ),
        ),
    ):
        comp = make()
        calls = {"n": 0}
        original = comp._build_panel

        def counting(
            orig: Callable[[], object] = original, box: dict[str, int] = calls
        ) -> object:
            box["n"] += 1
            return orig()

        comp._build_panel = counting  # type: ignore[method-assign]
        build(lambda: comp)
        check(f"{label} 闭合态不构建面板", calls["n"], 0)
        comp.is_open = True
        build(lambda: comp)
        check(f"{label} 展开态构建面板", calls["n"], 1)
finally:
    _context._context_page.reset(_token)


# ---------------------------------------------------------------------------
section("DateTimeInput：改时间只原地改字，不重建面板")
# ---------------------------------------------------------------------------
import datetime as _dt  # noqa: E402


class _UpdatePage:
    """记录 page.update(*controls) 调用的页面桩。"""

    def __init__(self) -> None:
        self.batches: list[tuple] = []

    def update(self, *controls: ft.Control) -> None:
        self.batches.append(tuple(controls))


_dt_field = DateTimeInput(
    value=_dt.datetime(2026, 9, 26, 9, 30), minute_step=5
)
_upage = _UpdatePage()
_dt_field._page = _upage  # type: ignore[attr-defined]
_dt_field._compact = False
_dt_panel = _dt_field._panel_for_render()
_dt_views = _dt_field._time_views
_dt_builds = {"n": 0}
_dt_orig_build = _dt_field._build_panel


def _dt_counting_build() -> ft.Control:
    _dt_builds["n"] += 1
    return _dt_orig_build()


_dt_field._build_panel = _dt_counting_build  # type: ignore[method-assign]
_dt_field._step_time("minute", 1)
check("步进不重建面板", _dt_builds["n"], 0)
check("步进后复用同一面板对象", _dt_field._panel_for_render() is _dt_panel, True)
check("步进只发一次批量更新", len(_upage.batches), 1)
_pushed = _upage.batches[0]
check("只推 7 个行文本（不是整棵面板）", len(_pushed), 7)
check("推的全是 Text 控件", all(type(c).__name__ == "Text" for c in _pushed), True)
check(
    "分钟列行文字同步为新窗口",
    [t.value for _, t in _dt_views["minute"]],
    ["20", "25", "30", "35", "40", "45", "50"],
)

_dt_notifies: list[object] = []
_dt_field.subscribe(lambda _s, field: _dt_notifies.append(field))
_row, _row_text = _dt_views["minute"][3]
_upage.batches.clear()
_dt_field._on_time_row_hover("minute", -1, _row, _row_text, True)
check("行悬停不触发 observable 通知", _dt_notifies, [])
check("行悬停只推该行底色与字色", len(_upage.batches[0]), 2)
check("行悬停底色变为 HOVER_BG", _row.bgcolor, HOVER_BG)
check("行悬停字色在本月正文层", _row_text.color, ft.Colors.ON_SURFACE)


# ---------------------------------------------------------------------------
section("Tree 行控件精简")
# ---------------------------------------------------------------------------
from ui.display.tree import ARROW_BOX, INDENT, Tree, TreeNode  # noqa: E402

_nodes = [
    TreeNode("root", children=[TreeNode("branch", children=[TreeNode("leaf")])]),
    TreeNode("top-leaf"),
]
_tree = Tree(data=_nodes, default_expand_all=True)
_built = build(lambda: _tree)
check(
    "默认树（无右键回调）不产生 GestureDetector", isinstance(_built, ft.Container), True
)

_tree = Tree(data=_nodes, default_expand_all=True)
_root_row = _tree._index["0"]
_branch_row = _tree._index["0/0"]
_leaf_row = _tree._index["0/0/0"]
_top_leaf_row = _tree._index["1"]
_root_ctl = _tree._row_control(_root_row)
_branch_ctl = _tree._row_control(_branch_row)
_leaf_ctl = _tree._row_control(_leaf_row)
_top_leaf_ctl = _tree._row_control(_top_leaf_row)
check(
    "根行不套手势层（挂在容器 on_click 上）", isinstance(_root_ctl, ft.Container), True
)
check("根行容器挂了点击与悬停", callable(_root_ctl.on_click), True)
check("根行左内边距 = 0", _root_ctl.padding.left, 0)
check("分支行无引导线时缩进折进左内边距", _branch_ctl.padding.left, INDENT)
check(
    "分支行第一个控件是箭头（不是占位引导格）",
    type(_branch_ctl.content.controls[0]).__name__,
    "Container",
)
# 叶子行：缩进 + 箭头位都折进内边距，行内不再有空占位 Container
check(
    "深度 2 的叶子行左内边距 = 2*缩进 + 箭头位",
    _leaf_ctl.padding.left,
    2 * INDENT + ARROW_BOX,
)
check(
    "叶子行第一个控件是节点文本",
    isinstance(_leaf_ctl.content.controls[0], ft.Text),
    True,
)
check("叶子行只剩文本一个控件", len(_leaf_ctl.content.controls), 1)
check("顶层叶子行左内边距 = 箭头位", _top_leaf_ctl.padding.left, ARROW_BOX)

_tree_lines = Tree(data=_nodes, default_expand_all=True, show_lines=True)
_lines_ctl = _tree_lines._row_control(_tree_lines._index["0/0"])
check("引导线模式保留逐级引导格", len(_lines_ctl.content.controls), 3)
check("引导线模式内边距不再含缩进", _lines_ctl.padding.left, 0)

_tree_ctx = Tree(data=_nodes, default_expand_all=True, on_node_context=lambda *_: None)
_ctx_ctl = _tree_ctx._row_control(_tree_ctx._index["0"])
check(
    "有右键回调时才外包 GestureDetector", isinstance(_ctx_ctl, ft.GestureDetector), True
)

from ui.display.tree import _Check  # noqa: E402

_tree_checked = Tree(data=_nodes, default_expand_all=True, show_checkbox=True)
_check_ctl = _tree_checked._checkbox(_tree_checked._index["0"], _Check.UNCHECKED, False)
check(
    "复选框命中层直接挂 on_click（无 GestureDetector）",
    isinstance(_check_ctl, ft.Container),
    True,
)
check("复选框命中层挂着点击", callable(_check_ctl.on_click), True)
check("复选框命中区是 24 的点击盒", (_check_ctl.width, _check_ctl.height), (24, 24))


# ---------------------------------------------------------------------------
section("Table：有数据源时不白造占位表")
# ---------------------------------------------------------------------------
from ui.layout.table import _default_state  # noqa: E402

_source = ft.DataTable(columns=[ft.DataColumn(ft.Text("列"))])
_state = _default_state(_source, 10, True, True, False)
check("数据源原样复用（不是新表）", _state.data_table is _source, True)
_empty_state = _default_state(None, 10, True, True, False)
check("无数据源时补一列占位", len(_empty_state.data_table.columns), 1)


# ---------------------------------------------------------------------------
print(
    f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
    f"  (passed={_passed})"
)
for f in _fails:
    print("  FAIL", f)
sys.exit(1 if _fails else 0)
