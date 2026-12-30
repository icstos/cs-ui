"""全组件尺寸基线契约测试（不需要窗口）。

尺寸问题最容易在"顺手改一个数"里回潮：输入框悄悄回到 36、Switch 换回
Flutter 原生 52×32、表格行高和按钮各说各话。``_tokens_logic.py`` 守令牌
本身，这份测试守**组件把令牌落到几何上的那一层**：

1. 4px 基准与 8px 控件步进：``CONTROL_HEIGHT`` 24 / 32 / 40，默认 32；
2. 输入类（Input / NumberInput / PanelField / SelectBox / MultiSelect /
   SearchField）默认 32 高、6px 圆角，同一行不出现台阶；
3. 自绘 Switch 40×24、18px 滑块、3px 内缩、40×32 命中区；
4. 展示 / 布局 / 导航的密度阶梯：Table 40、Tabs 40、Menu 44/36/28、
   Expander 32/40/48、Step 28/24、StatusBar 28、Calendar 28/40；
5. 三端（用户 / 开发者 / AI Agent）共用的读数只有一个来源，禁止各模块另起炉灶。

用法::

    python scripts/_sizing_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402

from _harness import build  # noqa: E402
from ui.core import tokens  # noqa: E402
from ui.core.constants import DEFAULT_FORM_HEIGHT  # noqa: E402
from ui.core.empty import EMPTY_HEIGHT  # noqa: E402
from ui.core.styles import INPUT_HEIGHT, INPUT_RADIUS  # noqa: E402
from ui.display.calendar import DEFAULT_CELL_H, DOT as CAL_DOT, WEEKDAY_H as CAL_WEEK_H  # noqa: E402
from ui.display.tree import CHECK_HIT as TREE_CHECK_HIT, ROW_HEIGHT as TREE_ROW_H  # noqa: E402
from ui.input.button import _SIZE_STYLES, BTN_ICON_SIZE, BUTTON_HEIGHT  # noqa: E402
from ui.input.calendar_panel import (
    BAND_H as CAL_BAND_H,
    CAL_GRID_H,
    CAL_GRID_W,
    CELL_H as CAL_CELL_H,
    CELL_RADIUS as CAL_CELL_RADIUS,
    DOT as CPANEL_DOT,
    FOOTER_H as CAL_FOOTER_H,
    HEADER_H as CAL_HEADER_H,
    PANEL_H as CAL_PANEL_H,
    UNIT_H as CAL_UNIT_H,
    UNIT_RADIUS as CAL_UNIT_RADIUS,
    WEEKDAY_H as CAL_WEEKDAY_H,
)  # noqa: E402
from ui.input.checkbox import Checkbox  # noqa: E402
from ui.input.code import _HEADER_BUTTON, _HEADER_H, _MIN_CODE_HEIGHT  # noqa: E402
from ui.input.input import BORDER_RADIUS as INPUT_RADIUS_PX, INPUT_PADDING_Y  # noqa: E402
from ui.input.multi_select import (
    DEFAULT_FIELD_HEIGHT,
    FOOTER_HEIGHT as MULTI_FOOTER_H,
    ROW_HEIGHT as MULTI_ROW_H,
    SEARCH_H as MULTI_SEARCH_H,
)  # noqa: E402
from ui.input.number_input import (
    FIELD_BORDER_WIDTH as NUM_BORDER_WIDTH,
    FIELD_RADIUS as NUM_FIELD_RADIUS,
    SIZE_SPECS as NUMBER_SIZE_SPECS,
    NumberInput,
)  # noqa: E402
from ui.input.panel_field import (
    FIELD_HEIGHT as PANEL_FIELD_HEIGHT,
    FIELD_RADIUS as PANEL_FIELD_RADIUS,
    PANEL_RADIUS as PANEL_PANEL_RADIUS,
)  # noqa: E402
from ui.input.rating import CELL as RATING_CELL  # noqa: E402
from ui.input.select_box import INPUT_HEIGHT as SELECT_INPUT_HEIGHT  # noqa: E402
from ui.input.slider import RangeSlider, Slider  # noqa: E402
from ui.input.switch import HIT_H, HIT_W, THUMB, TRACK_H, TRACK_INSET, TRACK_W  # noqa: E402
from ui.input.transfer import (
    ARROW as TRANSFER_ARROW,
    HEAD_H as TRANSFER_HEAD_H,
    SEARCH_H as TRANSFER_SEARCH_H,
)  # noqa: E402
from ui.layout.expander import DENSITIES as EXPANDER_DENSITIES  # noqa: E402
from ui.layout.metric_card import CHIP as METRIC_CHIP  # noqa: E402
from ui.layout.step import DOT as STEP_DOT, DOT_SMALL as STEP_DOT_SMALL  # noqa: E402
from ui.layout.table import TABLE_HEAD_HEIGHT, TABLE_ROW_HEIGHT  # noqa: E402
from ui.layout.tabs import TAB_HEIGHT  # noqa: E402
from ui.navigation.menu import ROW_H as MENU_ROW_H  # noqa: E402
from ui.navigation.pagination import BTN as PAGINATION_BTN  # noqa: E402
from ui.navigation.status_bar import DOT as STATUS_DOT, HEIGHT as STATUS_HEIGHT  # noqa: E402

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: {got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def check_true(name: str, ok: bool, detail: str = "") -> None:
    global _passed
    if ok:
        _passed += 1
        print(f"PASS  {name}{('  ' + detail) if detail else ''}")
    else:
        _fails.append(f"{name}{('  ' + detail) if detail else ''}")
        print(f"FAIL  {name}{('  ' + detail) if detail else ''}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


def walk(node: object) -> list[ft.Control]:
    """深度优先展开控件树，拿到所有普通 Control。"""
    out: list[ft.Control] = []
    stack = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, list):
            stack.extend(cur)
            continue
        if not isinstance(cur, ft.Control):
            continue
        out.append(cur)
        for attr in ("content", "controls", "leading", "trailing", "actions"):
            child = getattr(cur, attr, None)
            if isinstance(child, list):
                stack.extend(child)
            elif isinstance(child, ft.Control):
                stack.append(child)
    return out


# ---------------------------------------------------------------------------
section("4px 基准与控件三档：24 / 32 / 40，步进 8")
check("CONTROL_HEIGHT 三档", dict(tokens.CONTROL_HEIGHT), {"sm": 24, "md": 32, "lg": 40})
heights = list(tokens.CONTROL_HEIGHT.values())
check("三档等步进 8px", [b - a for a, b in zip(heights, heights[1:])], [8, 8])
check_true("全部落在 4px 网格", all(h % 4 == 0 for h in heights), str(heights))
check("正文锚点 14px", tokens.FONT_SIZE["body"], 14)
check("默认控件高 = 32（正文 14 的桌面基线）", tokens.CONTROL_HEIGHT["md"], 32)
check("圆角三档 4 / 6 / 8", (tokens.RADIUS["sm"], tokens.RADIUS["md"], tokens.RADIUS["lg"]), (4, 6, 8))
check("同行默认图标 16px", tokens.ICON_SIZE["md"], 16)
check_true("图标档位严格递增", all(a < b for a, b in zip(tokens.ICON_SIZE.values(), list(tokens.ICON_SIZE.values())[1:])))

# ---------------------------------------------------------------------------
section("输入类：默认 32 高、6px 圆角、同一中线")
check("Input 圆角 = RADIUS['md']", INPUT_RADIUS_PX, tokens.RADIUS["md"])
check("NumberInput 圆角 = RADIUS['md']", NUM_FIELD_RADIUS, tokens.RADIUS["md"])
check("PanelField 输入框圆角 = RADIUS['md']", PANEL_FIELD_RADIUS, tokens.RADIUS["md"])
check("PanelField 浮层圆角 = RADIUS['lg']", PANEL_PANEL_RADIUS, tokens.RADIUS["lg"])
check("styles.INPUT_RADIUS = RADIUS['md']", INPUT_RADIUS, tokens.RADIUS["md"])

for name, value in (
    ("DEFAULT_FORM_HEIGHT", DEFAULT_FORM_HEIGHT),
    ("styles.INPUT_HEIGHT", INPUT_HEIGHT),
    ("PanelField.FIELD_HEIGHT", PANEL_FIELD_HEIGHT),
    ("SelectBox.INPUT_HEIGHT", SELECT_INPUT_HEIGHT),
    ("MultiSelect.ROW_HEIGHT", MULTI_ROW_H),
    ("MultiSelect.DEFAULT_FIELD_HEIGHT", DEFAULT_FIELD_HEIGHT),
):
    check(f"{name} = 32", value, tokens.CONTROL_HEIGHT["md"])
check("MultiSelect 框内搜索 24（嵌在 32 高外框里）", MULTI_SEARCH_H, tokens.CONTROL_HEIGHT["sm"])
check("MultiSelect 页脚 36（内嵌 24 按钮上下各 6）", MULTI_FOOTER_H, 36)
check("Transfer 列头 40 / 搜索 32 / 箭头 32",
      (TRANSFER_HEAD_H, TRANSFER_SEARCH_H, TRANSFER_ARROW), (40, 32, 32))
check("Rating 点击区 = 32", RATING_CELL, 32)
check_true("Input 行盒 15.4 + 2×补高 ≈ 32", abs(15.4 + 2 * INPUT_PADDING_Y - 32) < 0.01,
           f"{INPUT_PADDING_Y:.2f}")

slider_tree = build(lambda: Slider(label="音量", value=30, label_width=64).ui())
sliders = [n for n in walk(slider_tree) if isinstance(n, ft.Slider)]
check("Slider 渲染高度收到 32", sliders[0].height, tokens.CONTROL_HEIGHT["md"])

range_tree = build(lambda: RangeSlider(label="区间", min=0, max=100, start_value=20, end_value=80).ui())
ranges = [n for n in walk(range_tree) if isinstance(n, ft.RangeSlider)]
check("RangeSlider 渲染高度收到 32", ranges[0].height, tokens.CONTROL_HEIGHT["md"])

checkbox_tree = build(lambda: Checkbox(label="同意协议", value=True).ui())
boxes = [n for n in walk(checkbox_tree) if isinstance(n, ft.Checkbox)]
check("Checkbox 采用 COMPACT 视觉密度", boxes[0].visual_density, ft.VisualDensity.COMPACT)

for tier, spec in NUMBER_SIZE_SPECS.items():
    check(f"NumberInput[{tier}] 外框高 = CONTROL_HEIGHT",
          spec["height"], tokens.CONTROL_HEIGHT[tier])
    number_tree = build(
        lambda s=tier: NumberInput(label="数量", value=12, size=s, width=180).ui()
    )
    number_fields = [n for n in walk(number_tree) if isinstance(n, ft.TextField)]
    inner = spec["height"] - 2 * NUM_BORDER_WIDTH
    check(f"NumberInput[{tier}] 输入框占满内高 {inner}px", number_fields[0].height, inner)
    check(f"NumberInput[{tier}] 数字垂直居中",
          number_fields[0].text_vertical_align, ft.VerticalAlignment.CENTER)

# ---------------------------------------------------------------------------
section("Button：三档 24 / 32 / 40，字号 12 / 14 / 16，图标 14 / 16 / 18")
check("BUTTON_HEIGHT = 32", BUTTON_HEIGHT, tokens.CONTROL_HEIGHT["md"])
check("默认按钮图标 16", BTN_ICON_SIZE, tokens.ICON_SIZE["md"])
expected_sizes = [
    (tokens.CONTROL_HEIGHT["sm"], tokens.FONT_SIZE["small"], tokens.ICON_SIZE["sm"], 8, 0),
    (tokens.CONTROL_HEIGHT["md"], tokens.FONT_SIZE["body"], tokens.ICON_SIZE["md"], 12, 0),
    (tokens.CONTROL_HEIGHT["lg"], tokens.FONT_SIZE["title"], tokens.ICON_SIZE["lg"], 16, 0),
]
check("三档尺寸表", list(_SIZE_STYLES.values()), expected_sizes)
check_true("三档纵向 padding 归零（交给 Alignment.CENTER 居中）",
           all(row[4] == 0 for row in _SIZE_STYLES.values()))

# ---------------------------------------------------------------------------
section("Switch：自绘 40×24 / 滑块 18 / 内缩 3 / 命中区 40×32")
check("轨道宽高", (TRACK_W, TRACK_H), (40, 24))
check("滑块直径", THUMB, 18)
check("轨道内缩", TRACK_INSET, 3)
check_true("滑块严格落在轨道内", TRACK_H - THUMB == 2 * TRACK_INSET == 6,
           f"24 - 18 = {TRACK_H - THUMB}")
check("命中区 40×32", (HIT_W, HIT_H), (40, 32))
check("命中区高 = 默认控件基线", HIT_H, tokens.CONTROL_HEIGHT["md"])
check_true("禁用原生 52×32 大开关（自绘轨道更窄）", TRACK_W < 52 and TRACK_H < 32)

# ---------------------------------------------------------------------------
section("展示 / 布局 / 导航：密度阶梯")
check("Table 表头 40 / 数据行 40", (TABLE_HEAD_HEIGHT, TABLE_ROW_HEIGHT), (40, 40))
check("Tabs 标签栏 40", TAB_HEIGHT, 40)
check("Menu 三档 44 / 36 / 28", dict(MENU_ROW_H), {"large": 44, "default": 36, "small": 28})
check("Expander 三档 32 / 40 / 48",
      [EXPANDER_DENSITIES[k]["min_h"] for k in ("compact", "default", "comfortable")],
      [32, 40, 48])
check("Step 圆点 28 / 24", (STEP_DOT, STEP_DOT_SMALL), (28, 24))
check_true("Step 大圆点能容下 16px 图标并留 6px 呼吸", STEP_DOT - tokens.ICON_SIZE["md"] == 12)
check("MetricCard 图标块 32", METRIC_CHIP, 32)
check("StatusBar 高 28 / 圆点 8", (STATUS_HEIGHT, STATUS_DOT), (28, 8))
check("Pagination 按钮 32", PAGINATION_BTN, 32)
check("Tree 行高 32 / 勾选命中 24", (TREE_ROW_H, TREE_CHECK_HIT), (32, 24))
check("Calendar 展示：圆点 28 / 格高 40 / 星期 28",
      (CAL_DOT, DEFAULT_CELL_H, CAL_WEEK_H), (28, 40, 28))
check("CalendarPanel：格高 32 / 页头 36 / 星期 24 / 页脚 36 / 圆点 28",
      (CAL_CELL_H, CAL_HEADER_H, CAL_WEEKDAY_H, CAL_FOOTER_H, CPANEL_DOT),
      (32, 36, 24, 36, 28))
check("CalendarPanel 栅格 238×216", (CAL_GRID_W, CAL_GRID_H), (238, 216))
check("CalendarPanel 面板高 307", CAL_PANEL_H, 307)
check("CalendarPanel 连条 32 / 圆角 16（胶囊）", (CAL_BAND_H, CAL_UNIT_RADIUS), (32, 16))
check_true("CalendarPanel 月/年单格 52 在 4 行内不溢出", CAL_UNIT_H == 52)
check("CalendarPanel 日期格圆角 6 = RADIUS['md']", CAL_CELL_RADIUS, tokens.RADIUS["md"])

check("Code 顶栏 28 / 工具按钮 24 / 最小高 48",
      (_HEADER_H, _HEADER_BUTTON, _MIN_CODE_HEIGHT), (28, 24, 48))
check("Empty 默认块高 >= 120", EMPTY_HEIGHT >= 120, True)
check_true("Empty 默认块高是 4px 网格整倍数", EMPTY_HEIGHT % 4 == 0, str(EMPTY_HEIGHT))

# ---------------------------------------------------------------------------
section("对齐与秩序：尺寸关系自洽")
check_true("默认表单控件统一 32（输入 / 按钮 / 下拉 / 日期 / 搜索 / 滑块 / 开关命中）",
           len({DEFAULT_FORM_HEIGHT, INPUT_HEIGHT, PANEL_FIELD_HEIGHT, SELECT_INPUT_HEIGHT,
                MULTI_ROW_H, HIT_H, RATING_CELL, sliders[0].height, ranges[0].height}) == 1)
check_true("默认按钮高度也落在同一基线", BUTTON_HEIGHT == DEFAULT_FORM_HEIGHT)
check_true("表格行与标签栏同档 40，大于正文 32 基线一档", TABLE_ROW_HEIGHT == TAB_HEIGHT == 40)
check_true("菜单默认 36 介于 32 控件与 40 行之间，不抢表单焦点",
           32 < MENU_ROW_H["default"] < 40,
           str(MENU_ROW_H["default"]))
check_true("Expander 默认 40、紧凑 32 与控件两档一一对应",
           EXPANDER_DENSITIES["compact"]["min_h"] == 32
           and EXPANDER_DENSITIES["default"]["min_h"] == 40)
check_true("两套日历（展示 / 面板）选中圆点都是 28",
           CAL_DOT == CPANEL_DOT == 28, f"{CAL_DOT} / {CPANEL_DOT}")
check_true("小圆角控件（标签 / 徽标）不超过面板圆角",
           tokens.RADIUS["sm"] < tokens.RADIUS["md"] < tokens.RADIUS["lg"])

# ---------------------------------------------------------------------------
print(f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}  (passed={_passed})")
for f in _fails:
    print("  FAIL", f)
sys.exit(1 if _fails else 0)