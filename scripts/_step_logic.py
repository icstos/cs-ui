"""Step 纯逻辑单测（不需要窗口）。

覆盖：纯函数状态推导（active 位置关系 / 越界夹取 / 钉死 status / 别名与非法值回落）、
连接线按段着色、居中与可交互推导；用 ``_harness.build`` 渲染组件后的结构（横向等宽 +
半段线占位、垂直轴轨、简洁单行）、纯受控点击（只回调一次、不改对象状态、换 active
重渲染反映新状态）、空数据、单步与字典入参。

用法::

    python scripts/_step_logic.py
"""

from __future__ import annotations

import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402

from _harness import build  # noqa: E402 - scripts 目录在 sys.path
from ui.layout.step import (  # noqa: E402
    DOT,
    DOT_SMALL,
    LINE,
    Step,
    StepItem,
    _StepModel,
    _centered,
    _current,
    _interactive,
    _line_color,
    _status,
)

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


ITEMS = [StepItem("一"), StepItem("二"), StepItem("三"), StepItem("四")]

# ---------------------------------------------------------------------------
section("状态推导：active 与位置关系")
for active, want in (
    (-1, ["wait", "wait", "wait", "wait"]),
    (0, ["process", "wait", "wait", "wait"]),
    (1, ["finish", "process", "wait", "wait"]),
    (3, ["finish", "finish", "finish", "process"]),
    (99, ["finish", "finish", "finish", "process"]),  # 越界夹到末步
):
    check(f"active={active}", [_status(ITEMS, i, active) for i in range(4)], want)

check("空数据当前步为 -1", _current([], 0), -1)
check("active=-1 夹在 -1", _current(ITEMS, -1), -1)
check("active=99 夹到末步", _current(ITEMS, 99), 3)

# ---------------------------------------------------------------------------
section("状态推导：显式覆盖与非法值")
pinned = [StepItem("a", status="error"), StepItem("b")]
check("status='error' 保持显式状态", _status(pinned, 0, 0), "error")
check("未钉死的仍按 active 推导", _status(pinned, 1, 0), "wait")

check("process_status 可整体改写", _status(ITEMS, 1, 1, process_status="error"), "error")
check("finish_status 可整体改写", _status(ITEMS, 0, 1, finish_status="error"), "error")
check("非法状态名回落 process", _status(ITEMS, 1, 1, process_status="nonsense"), "process")
check(
    "非法 finish 状态回落 finish",
    _status(ITEMS, 0, 1, finish_status="nonsense"),
    "finish",
)
check("旧 process_status='fail' 回落 process",
      _status(ITEMS, 1, 1, process_status="fail"), "process")
check("旧 status='fail' 不再映射，回落 process",
      _status([StepItem("a", status="fail")], 0, 0), "process")
check("旧 status='success' 不再映射，回落 process",
      _status([StepItem("a", status="success")], 0, 0), "process")

# ---------------------------------------------------------------------------
section("连接线：只给走过的段上色")
check("首步左侧无段（None）", _line_color(ITEMS, 0, 2), None)
check("段1 已完成 → 主色", _line_color(ITEMS, 1, 2), ft.Colors.PRIMARY)
check("段2 已完成 → 主色", _line_color(ITEMS, 2, 2), ft.Colors.PRIMARY)
check("段3 未走到 → 灰", _line_color(ITEMS, 3, 2), ft.Colors.OUTLINE_VARIANT)
check("末步右侧无段（None）", _line_color(ITEMS, 4, 2), None)
check("active=-1 时所有段都是灰", _line_color(ITEMS, 1, -1), ft.Colors.OUTLINE_VARIANT)

# ---------------------------------------------------------------------------
section("排布与交互推导：纯函数")
check("横向默认居中", _centered(True, False, "horizontal"), True)
check("align_center=False 时左对齐", _centered(False, False, "horizontal"), False)
check("垂直不居中文字", _centered(True, False, "vertical"), False)
check("简洁模式不居中", _centered(True, True, "horizontal"), False)

_cb = lambda _index: None  # noqa: E731
check("简洁模式默认开启交互（仍需 on_change）", _interactive(True, False, _cb), True)
check("clickable 开启交互", _interactive(False, True, _cb), True)
check("没接 on_change 时不可交互", _interactive(True, True, None), False)
check("simple/clickable 都关时不可交互", _interactive(False, False, _cb), False)

# ---------------------------------------------------------------------------
section("横向：等宽格 + 半段线占位")
h = build(lambda: Step(steps=ITEMS, active=1))
check("横向根是 Row", type(h).__name__, "Row")
check("每步一格", len(h.controls), 4)
check("每格都是 flex 子项（等宽的前提）",
      [c.expand for c in h.controls], [True] * 4)

head = h.controls[0].content.controls[0]
check("头部一行 = 左线 + 圆点 + 右线", len(head.controls), 3)
check("首步左线透明但占位", head.controls[0].bgcolor, ft.Colors.TRANSPARENT)
check("首步右线（段1）是主色", head.controls[2].bgcolor, ft.Colors.PRIMARY)
check("连接线高度 = LINE", head.controls[0].height, LINE)
check("圆点尺寸 = DOT", (head.controls[1].width, head.controls[1].height), (DOT, DOT))
check("已完成圆点实底主色", head.controls[1].bgcolor, ft.Colors.PRIMARY)
check(
    "已完成圆点默认图标是反色对勾",
    (head.controls[1].content.icon, head.controls[1].content.color),
    (ft.Icons.CHECK, ft.Colors.ON_PRIMARY),
)
process_dot = h.controls[1].content.controls[0].controls[1]
check("进行中圆点主色描边", process_dot.border.top.color, ft.Colors.PRIMARY)
check("进行中圆点描边宽 = LINE", process_dot.border.top.width, LINE)
check(
    "格内文字默认居中",
    h.controls[0].content.controls[1].content.text_align,
    ft.TextAlign.CENTER,
)

left = build(lambda: Step(steps=ITEMS, active=1, align_center=False))
check(
    "align_center=False 时左对齐",
    left.controls[0].content.controls[1].content.text_align,
    ft.TextAlign.LEFT,
)

# ---------------------------------------------------------------------------
section("垂直：轴轨 + 首行对齐")
v = build(lambda: Step(steps=ITEMS, active=1, direction="vertical"))
check("垂直根是 Column", type(v).__name__, "Column")
check("垂直不居中文字", _centered(True, False, "vertical"), False)
first_row = v.controls[0]
check("一行 = 轴轨 + 内容（STRETCH 需要 intrinsic_height）",
      (type(first_row).__name__, first_row.intrinsic_height), ("Row", True))
rail, body = first_row.controls
check("轴轨宽度 = 圆点直径", rail.width, DOT)
# 连线逐格画、只画「离开这一步」的那段：从圆点下沿到行底。上一格那段停在
# 本格圆点顶边，于是线两两相接又不进圆内 —— 半透明 / 空心圆点里不会透出中线。
check("轴轨里是线 + 圆点", len(rail.controls), 2)
check("连线从圆点下沿画起（不进圆内）", rail.controls[0].top, DOT)
check("连线铺到行底，与下一格圆点顶边相接", rail.controls[0].bottom, 0)
check("圆点在本格顶部", (rail.controls[1].top, rail.controls[1].height),
      (0, DOT))
check("已走过的段是主色", rail.controls[0].bgcolor, ft.Colors.PRIMARY)
check("进行中下方的段是灰",
      v.controls[1].controls[0].controls[0].bgcolor,
      ft.Colors.OUTLINE_VARIANT)
check("末步的线透明但占位",
      v.controls[3].controls[0].controls[0].bgcolor, ft.Colors.TRANSPARENT)
check("内容列占满剩余宽度", body.expand, True)

# ---------------------------------------------------------------------------
section("简洁模式：单行 + 横向滚动")
s = build(lambda: Step(steps=ITEMS, active=1, simple=True))
check("简洁根是 Row", type(s).__name__, "Row")
check("不换行（wrap 会在松约束下塌成一项一行）", s.wrap, False)
check("溢出可横向滚动", s.scroll, ft.ScrollMode.AUTO)
check("步骤之间插箭头：4 步 → 7 个控件", len(s.controls), 7)
check(
    "简洁序号徽章用 DOT_SMALL",
    s.controls[0].content.controls[0].width,
    DOT_SMALL,
)

# ---------------------------------------------------------------------------
section("点击：只回调一次、不改对象状态、换 active 重渲染")
calls: list[int] = []
clickable = build(
    lambda: Step(steps=ITEMS, active=0, simple=True, on_change=calls.append)
)
check("可交互热区挂了 on_click", clickable.controls[0].on_click is not None, True)
check(
    "可交互热区有 ink 悬停反馈",
    (clickable.controls[0].ink, clickable.controls[0].ink_color is not None),
    (True, True),
)
clickable.controls[4].on_click(None)  # 第 3 步（索引 2）
check("点击回调收到下标", calls, [2])
check(
    "点击不修改 steps 对象",
    [(s.title, s.description, s.icon, s.status) for s in ITEMS],
    [("一", "", None, None), ("二", "", None, None),
     ("三", "", None, None), ("四", "", None, None)],
)
check("旧渲染树不因点击被原地改写",
      clickable.controls[4].content.controls[1].color,
      ft.Colors.ON_SURFACE_VARIANT)

updated = build(
    lambda: Step(steps=ITEMS, active=2, simple=True, on_change=calls.append)
)
check("新 active 重渲染后当前步转主色",
      updated.controls[4].content.controls[1].color,
      ft.Colors.PRIMARY)
updated.controls[4].on_click(None)
check("重复点当前步不重复回调", calls, [2])

plain = build(lambda: Step(steps=ITEMS, active=0))
check("没接 on_change 时不可交互", _interactive(False, False, None), False)
check("没接 on_change 时热区无 on_click", plain.controls[0].on_click, None)
plain_simple = build(lambda: Step(steps=ITEMS, active=0, simple=True))
check("简洁模式没接 on_change 也不可点击", plain_simple.controls[0].on_click, None)

# ---------------------------------------------------------------------------
section("纯受控模型：frozen 且不改 active")
model_calls: list[int] = []
model = _StepModel.of(ITEMS, active=0, simple=True, on_change=model_calls.append)
frozen_ok = True
try:
    model.active = 2  # type: ignore[misc]
    frozen_ok = False
except FrozenInstanceError:
    pass
check("模型是 frozen dataclass", frozen_ok, True)
model.select(2)
check("模型点击只回调一次", model_calls, [2])
check("模型 active / current 不被修改", (model.active, model.current), (0, 0))
next_model = _StepModel.of(ITEMS, active=2, simple=True, on_change=model_calls.append)
next_model.select(2)
check("新 active 下重复点当前步不回调", model_calls, [2])
next_model.select(3)
check("新 active 下点其他步仍回调", model_calls, [2, 3])

quiet_calls: list[int] = []
quiet_model = _StepModel.of(ITEMS, active=0, on_change=quiet_calls.append)
quiet_model.select(2)
check("不可交互模型点击不回调", quiet_calls, [])

# ---------------------------------------------------------------------------
section("入参与边界")
by_dict_model = _StepModel.of(
    [{"title": "A"}, {"title": "B", "description": "说明"}], active=0
)
check("字典入参可归一", by_dict_model.items[1].description, "说明")
by_dict = build(
    lambda: Step(steps=[{"title": "A"}, {"title": "B", "description": "说明"}], active=0)
)
by_dict_col = by_dict.controls[1].content
check(
    "字典入参渲染出标题与描述",
    (by_dict_col.controls[1].content.value, by_dict_col.controls[2].content.value),
    ("B", "说明"),
)
empty = build(lambda: Step())
check("空 steps 给空 Row", type(empty).__name__, "Row")
check("空 steps 没有子控件", len(empty.controls), 0)
one_items = [StepItem("唯一一步")]
check("单步：左右线都无段",
      (_line_color(one_items, 0, 0), _line_color(one_items, 1, 0)), (None, None))

from ui import Step as ExportedStep, StepItem as ExportedStepItem  # noqa: E402

check("顶层导出 Step 可用", ExportedStep is Step, True)
check("顶层导出 StepItem 可用", ExportedStepItem is StepItem, True)

# ---------------------------------------------------------------------------
print(f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
      f"  (passed={_passed})")
for f in _fails:
    print("  FAIL", f)
sys.exit(1 if _fails else 0)