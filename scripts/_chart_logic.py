"""图表组件纯逻辑单测（不需要窗口）。

覆盖：四种图表的悬停气泡共用同一份外观（底色 / 描边 / 圆角 / 内边距 / 越界收敛）、
``tooltip=False`` 时真的不构造气泡，以及**文字对比度**这条设计约束——

``flet_charts`` 的提示文字用**系列色**、且不可配置（实测：蓝系列 → ``#2E72DF``），
所以气泡底色必须先满足"系列色压在上面读得清"。这里把结论写成断言：八个系列色
在亮 / 暗两种表面上的最小对比度，必须够到 WCAG AA（4.5:1）的附近。将来若有人把
底色改回深色，这条会直接红。

渲染与真实悬停交给 scripts/_probe_demo.py + 真机截图。

用法::

    python scripts/_chart_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402

from ui.chart._data import (  # noqa: E402
    SERIES_MAX,
    TOOLTIP_BG,
    TOOLTIP_BORDER,
    TOOLTIP_PAD,
    format_value,
    tooltip_style,
)
from ui.chart.area_chart import AreaChart  # noqa: E402
from ui.chart.bar_chart import BarChart  # noqa: E402
from ui.chart.line_chart import LineChart  # noqa: E402
from ui.chart.scatter_chart import ScatterChart  # noqa: E402
from ui.core import palette  # noqa: E402
from ui.core.color import categorical  # noqa: E402
from ui.core.theme import theme_state  # noqa: E402
from ui.core.tokens import RADIUS, SPACE  # noqa: E402

_fails: list[str] = []
_passed = 0

_DATA = {"x": [1, 2, 3], "y": [4, 6, 5]}


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


def _contrast(fg: str, bg: str) -> float:
    """WCAG 对比度：1.0（同色）到 21.0（黑白）。"""

    def _lum(color: str) -> float:
        raw = color.lstrip("#")
        channels = [int(raw[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        linear = [
            c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
            for c in channels
        ]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    high, low = sorted((_lum(fg), _lum(bg)), reverse=True)
    return (high + 0.05) / (low + 0.05)


# ---------------------------------------------------------------------------
section("气泡外观：一份配置，四个图表")
style = tooltip_style()
check(
    "底色走主题表面色（不是写死的深灰）",
    style["bgcolor"],
    ft.Colors.SURFACE_CONTAINER_LOWEST,
)
check(
    "描边是发丝线",
    (style["border_side"].width, style["border_side"].color),
    (1, ft.Colors.OUTLINE_VARIANT),
)
check("内边距沿用间距 token", style["padding"], SPACE["2"] + 2)
check("圆角沿用圆角 token", style["border_radius"], RADIUS["lg"])
check("横向贴边会缩回图内", style["fit_inside_horizontally"], True)
check("纵向贴边会缩回图内", style["fit_inside_vertically"], True)
check("模块常量与函数同一份真源", style["bgcolor"], TOOLTIP_BG)
check("描边常量与函数同一份真源", style["border_side"], TOOLTIP_BORDER)

# ---------------------------------------------------------------------------
section("四个图表：都构造同一套气泡")
charts = {
    "BarChart": BarChart(data=_DATA),
    "LineChart": LineChart(data=_DATA),
    "AreaChart": AreaChart(data=_DATA),
    "ScatterChart": ScatterChart(data=_DATA),
}
check(
    "四个组件都带气泡",
    [type(c.tooltip).__name__ for c in charts.values()],
    [
        "BarChartTooltip",
        "LineChartTooltip",
        "LineChartTooltip",  # 面积图复用折线那份
        "ScatterChartTooltip",
    ],
)
for name, chart in charts.items():
    tip = chart.tooltip
    check(
        f"{name} 底色 / 描边与共用样式一致",
        (tip.bgcolor, tip.border_side.width, tip.border_side.color, tip.padding),
        (TOOLTIP_BG, 1, ft.Colors.OUTLINE_VARIANT, TOOLTIP_PAD),
    )
check(
    "折线图的气泡仍限宽（长文案不撑满图）",
    LineChart(data=_DATA).tooltip.max_width,
    180,
)
check(
    "tooltip=False 时不构造气泡",
    [
        c.tooltip
        for c in (
            BarChart(data=_DATA, tooltip=False),
            LineChart(data=_DATA, tooltip=False),
            AreaChart(data=_DATA, tooltip=False),
            ScatterChart(data=_DATA, tooltip=False),
        )
    ],
    [None, None, None, None],
)

# ---------------------------------------------------------------------------
section("1.2 柱顶数值标注")
check("format_value 整数不带小数点", format_value(172.0), "172")
check("format_value 小数去掉尾零", format_value(12.4), "12.4")
check("format_value 负数保留符号", format_value(-3.2), "-3.2")
_plain_rods = [rod for group in BarChart(data=_DATA).groups for rod in group.rods]
check(
    "默认不标数值（保持原外观）",
    [rod.label for rod in _plain_rods],
    [None] * len(_plain_rods),
)
_labeled = BarChart(data=_DATA, show_values=True)
_labeled_rods = [rod for group in _labeled.groups for rod in group.rods]
check(
    "show_values 把值标在柱顶",
    [rod.label.text for rod in _labeled_rods],
    ["4", "6", "5"],
)
check(
    "数值标注样式走角色色",
    _labeled_rods[0].label.text_style.color,
    ft.Colors.ON_SURFACE_VARIANT,
)
check("悬停提示值写法与标注同一份", _labeled_rods[0].tooltip, "4")
_stacked_values = BarChart(
    data={"x": [1, 2], "a": [1, 2], "b": [3, 4]}, show_values=True, stacked=True
)
_stacked_rods = [rod for group in _stacked_values.groups for rod in group.rods]
check(
    "堆叠时每段柱子各标一个值",
    [rod.label.text for rod in _stacked_rods],
    ["1", "3", "2", "4"],
)

# ---------------------------------------------------------------------------
section("对比度：系列色压在气泡底色上要读得清")
seed = theme_state().primary
for mode, floor in (("light", 4.2), ("dark", 5.0)):
    surface = palette.build_scheme(seed, mode)["surface_container_lowest"]
    colors = categorical(seed, SERIES_MAX, mode=mode)
    ratios = [round(_contrast(color, surface), 2) for color in colors]
    print(f"  {mode}: 底色 {surface} 对比 {ratios}")
    check(f"{mode} 下最小对比度 ≥ {floor}:1", min(ratios) >= floor, True)
    check(f"{mode} 下没有系列色低于 AA 的一半", min(ratios) > 2.25, True)
check(
    "旧深灰底在浅色下确实不合格（保留这条，防止又改回去）",
    round(_contrast("#2E72DF", "#363637"), 2) < 3,
    True,
)

# ---------------------------------------------------------------------------
print()
if _fails:
    print(f"FAILED {len(_fails)} / {_passed + len(_fails)}")
    for item in _fails:
        print("  -", item)
    raise SystemExit(1)
print(f"全部 {_passed} 项通过")
