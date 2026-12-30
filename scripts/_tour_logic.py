"""Tour 漫游指引的纯逻辑单测（不需要窗口）。

覆盖三块：

- **几何**：``place_tooltip`` 的选边 / 翻转 / 夹边 / 箭头收边，
  ``TourAnchor.of_event`` 的坐标还原；
- **状态机**：打开 / 跳步 / 上一步 / 完成 / 切换，回调的参数与次数；
- **浮层**：一个节点复用、遮罩四块随孔洞变形、可穿透 / 隐藏遮罩、
  内容树整棵替换（不迁旧 ID，新按钮带自己的样式下发）、
  量到高度后揭开首帧透明度。

用法::

    python scripts/_tour_logic.py
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402

from _harness import build  # noqa: E402
from ui.core.constants import StyleType  # noqa: E402
from ui.feedback.tour import (  # noqa: E402
    TOOLTIP_WIDTH,
    Tour,
    TourAnchor,
    TourBox,
    TourStep,
    _TourLayer,
    place_tooltip,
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


def raises(name: str, fn: Callable[[], object]) -> None:
    global _passed
    try:
        fn()
    except (ValueError, TypeError):
        _passed += 1
        print(f"PASS  {name}: raised")
    except Exception as exc:  # noqa: BLE001 - 单测里任何别的异常都算失败
        _fails.append(f"{name}: raised {type(exc).__name__} instead of ValueError")
        print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
    else:
        _fails.append(f"{name}: did not raise")
        print(f"FAIL  {name}: did not raise")


class FakePage:
    """只提供 _TourLayer 需要的两样东西：overlay 列表与 update()。"""

    def __init__(self) -> None:
        self.overlay: list[ft.Control] = []
        self.updates = 0
        self.width = 1000
        self.height = 800

    def update(self) -> None:
        self.updates += 1


class Point:
    def __init__(self, x: float, y: float) -> None:
        self.x = x
        self.y = y


# ---------------------------------------------------------------------------
section("TourAnchor")

a = TourAnchor(100, 200, 40, 20)
check("cx", a.cx, 120)
check("cy", a.cy, 210)
check("right", a.right, 140)
check("bottom", a.bottom, 220)
grown = a.expand(4)
check("expand 左", grown.x, 96)
check("expand 上", grown.y, 196)
check("expand 宽", grown.width, 48)
check("expand 高", grown.height, 28)
check("expand 圆角加 padding", grown.radius, a.radius + 4)
check("expand 负数按 0", a.expand(-3), a)
raises("宽 0 拒绝", lambda: TourAnchor(0, 0, 0, 10))
raises("负圆角拒绝", lambda: TourAnchor(0, 0, 1, 1, radius=-1))

event = SimpleNamespace(
    global_position=Point(150, 220), local_position=Point(20, 30)
)
from_event = TourAnchor.of_event(event, 40, 20, radius=6)
check("of_event 还原 x", from_event.x if from_event else None, 130)
check("of_event 还原 y", from_event.y if from_event else None, 190)
check("of_event 宽", from_event.width if from_event else None, 40)
check("of_event 圆角", from_event.radius if from_event else None, 6)
check("of_event 无坐标返回 None", TourAnchor.of_event(SimpleNamespace(), 10, 10), None)


# ---------------------------------------------------------------------------
section("place_tooltip：放得下就放指定侧")

anchor = TourAnchor(100, 300, 40, 20)
top = place_tooltip(anchor, "top", 200, 100, 1000, 800)
check("top side", top.side, "top")
check("top left 居中", top.left, 20)
check("top 贴上方", top.top, 192)
check("top 箭头 x", top.arrow, 120)
check("top 箭头 y 不参与", isinstance(top, TourBox), True)

bottom = place_tooltip(anchor, "bottom", 200, 100, 1000, 800)
check("bottom top", bottom.top, 328)
check("bottom side", bottom.side, "bottom")

right = place_tooltip(anchor, "right", 200, 100, 1000, 800)
check("right left", right.left, 148)
check("right top 居中", right.top, 260)
check("right 箭头 y", right.arrow, 310)

left_anchor = TourAnchor(700, 300, 40, 20)
left = place_tooltip(left_anchor, "left", 200, 100, 1000, 800)
check("left left", left.left, 492)
check("left side", left.side, "left")


# ---------------------------------------------------------------------------
section("place_tooltip：翻边与夹边")

top_flip = place_tooltip(TourAnchor(100, 60, 40, 20), "top", 200, 200, 1000, 800)
check("上方放不下翻到下", top_flip.side, "bottom")

bottom_flip = place_tooltip(
    TourAnchor(100, 700, 40, 20), "bottom", 200, 100, 1000, 800
)
check("下方放不下翻到上", bottom_flip.side, "top")
check("翻到上后的 top", bottom_flip.top, 592)

right_flip = place_tooltip(
    TourAnchor(900, 300, 50, 20), "right", 200, 100, 1000, 800
)
check("右侧放不下翻到左", right_flip.side, "left")
check("翻到左后的 left", right_flip.left, 692)

left_flip = place_tooltip(
    TourAnchor(50, 300, 40, 20), "left", 200, 100, 1000, 800
)
check("左侧放不下翻到右", left_flip.side, "right")
check("翻到右后的 left", left_flip.left, 98)

clamped = place_tooltip(TourAnchor(5, 100, 10, 10), "bottom", 200, 100, 1000, 800)
check("左边夹到 margin", clamped.left, 12)
check("箭头收进卡片左内边距", clamped.arrow, 28)

centered = place_tooltip(None, "top", 320, 160, 1000, 800)
check("无锚点居中 left", centered.left, 340)
check("无锚点居中 top", centered.top, 320)
check("无锚点 side", centered.side, "center")
check("无锚点无箭头", centered.arrow, None)

raises(
    "非法 placement 拒绝",
    lambda: place_tooltip(anchor, "center", 200, 100, 1000, 800),
)


# ---------------------------------------------------------------------------
section("TourStep / Tour 构造校验")

step = TourStep(anchor=a, title="t", content="c", placement="top", padding=2)
check("step 字段", (step.title, step.placement, step.padding), ("t", "top", 2))
raises("step 非法方位拒绝", lambda: TourStep(placement="center"))
raises("step 负 padding 拒绝", lambda: TourStep(padding=-1))
raises("sign_type 校验", lambda: Tour(sign_type="dots"))
raises("width 校验", lambda: Tour(width=0))
raises("padding 校验", lambda: Tour(padding=-1))

empty = Tour(steps=[])
empty.start()
check("空 tour 不打开", empty.active, False)
check("空 tour 无当前步", empty.current, None)
empty.close()
check("空 tour close 幂等", empty.active, False)


# ---------------------------------------------------------------------------
section("Tour 状态机与回调")

changes: list[tuple[int, int]] = []
closes: list[int] = []
shows: list[int] = []
tour = Tour(
    steps=[TourStep(title="一"), TourStep(title="二"), TourStep(title="三")],
    on_show=lambda: shows.append(1),
    on_change=lambda old, new: changes.append((old, new)),
    on_close=lambda index: closes.append(index),
)
check("初始未打开", (tour.active, tour.index, tour.current), (False, 0, None))

tour.start()
check("start 打开", (tour.active, tour.index), (True, 0))
check("当前第一步", tour.current.title if tour.current else None, "一")
check("on_show 一次", shows, [1])

tour.start()
check("重复 start 不重复 on_show", shows, [1])

tour.next()
check("next 到第二步", tour.index, 1)
check("on_change 记录", changes, [(0, 1)])
tour.prev()
check("prev 回第一步", tour.index, 0)
check("on_change 追加", changes, [(0, 1), (1, 0)])
tour.prev()
check("第一步再 prev 不动", tour.index, 0)

tour.go(99)
check("go 越界夹到末步", tour.index, 2)
tour.next()
check("末步 next 关闭", tour.active, False)
check("关闭回调带索引", closes, [2])
check("关闭后索引归零", tour.index, 0)
tour.next()
check("未打开 next 无副作用", (tour.active, tour.index), (False, 0))

tour.toggle()
check("toggle 打开", tour.active, True)
tour.toggle()
check("toggle 关闭", tour.active, False)
check("关闭回调追加", closes, [2, 0])

tour.start(99)
check("start 越界夹到末步", tour.index, 2)
tour.close()
check("close 后未打开", tour.active, False)
tour.close()
check("重复 close 不重复回调", closes, [2, 0, 2])

shows.clear()
changes.clear()
tour.start(2)
check("重新打开从指定步", (tour.active, tour.index), (True, 2))
check("重新打开触发 on_show", shows, [1])
tour.start(0)
check("已打开跳步", tour.index, 0)
check("跳步触发 on_change", changes, [(2, 0)])


# ---------------------------------------------------------------------------
section("底部按钮：主操作不随步骤语义色换款")


def fake_tr(key: str, **_kw: object) -> str:
    return {
        "ui.tour.prev": "上一步",
        "ui.tour.next": "下一步",
        "ui.tour.finish": "完成",
    }.get(key, key)


def footer_buttons(tip: ft.Control) -> tuple[ft.Control, ft.Control]:
    column = tip.content
    assert isinstance(column, ft.Column)
    actions = column.controls[-1].controls[1]
    assert isinstance(actions, ft.Row)
    return actions.controls[0], actions.controls[1]


for step_style in (StyleType.SUCCESS, StyleType.WARNING, None):
    probe = Tour(
        steps=[
            TourStep(title="a", content="x", style_type=step_style),
            TourStep(title="b", content="y"),
        ]
    )
    _, next_btn = footer_buttons(probe._build_tip(probe.steps[0], fake_tr))
    rendered = build(lambda: next_btn)  # 本库 Button 是随主题重绘的节点，渲染出本体
    check(
        f"步骤 {step_style} 时主按钮仍是主色",
        (
            rendered.style.bgcolor[ft.ControlState.DEFAULT],
            rendered.style.color[ft.ControlState.DEFAULT],
        ),
        (ft.Colors.PRIMARY, ft.Colors.ON_PRIMARY),
    )
    check(
        f"步骤 {step_style} 时主按钮仍是实心款",
        rendered.style.overlay_color[ft.ControlState.HOVERED],
        "onprimary,0.08",
    )


# ---------------------------------------------------------------------------
section("_TourLayer：挂载、复用与遮罩几何")


def make_tip(text: str) -> ft.Control:
    return ft.Container(
        content=ft.Column(
            controls=[ft.TextField(value=text), ft.Text("说明")]
        )
    )


def tip_field(tip: ft.Control) -> ft.TextField:
    column = tip.content
    assert isinstance(column, ft.Column)
    field = column.controls[0]
    assert isinstance(field, ft.TextField)
    return field


def sync(layer: _TourLayer, **overrides: object) -> None:
    params: dict[str, object] = {
        "visible": True,
        "tip": make_tip("x"),
        "anchor": TourAnchor(100, 100, 40, 20),
        "placement": "bottom",
        "padding": 4,
        "page_w": 1000,
        "page_h": 800,
        "width": TOOLTIP_WIDTH,
        "hide_mask": False,
        "permeable": False,
        "accent": ft.Colors.PRIMARY,
        "mask_color": "onsurface,0.45",
        "show_arrow": True,
    }
    params.update(overrides)
    layer.sync(**params)  # type: ignore[arg-type]


page = FakePage()
layer = _TourLayer(page)
sync(layer)
check("overlay 只挂一个节点", len(page.overlay), 1)
node = layer.node
check("节点是 Stack", isinstance(node, ft.Stack), True)
check("固定 9 个孩子", len(node.controls) if node else None, 9)
check("节点就是 overlay 里那一个", page.overlay[0] is node, True)
check("默认拦点击", layer.barrier.visible if layer.barrier else None, True)
check("遮罩四块都在", [d.visible for d in layer.dims], [True, True, True, True])

# 锚点 (100,100,40,20) 外扩 4 → 孔 (96,96,48,28)
rects = [(d.left, d.top, d.width, d.height) for d in layer.dims]
check(
    "上块",
    rects[0],
    (0.0, 0.0, 1000.0, 96.0),
)
check(
    "下块",
    rects[1],
    (0.0, 124.0, 1000.0, 676.0),
)
check("左块", rects[2], (0.0, 96.0, 96.0, 28.0))
check("右块", rects[3], (144.0, 96.0, 856.0, 28.0))
check("聚光描边可见", layer.ring.visible if layer.ring else None, True)
check("描边左上", (layer.ring.left, layer.ring.top) if layer.ring else None, (96, 96))
check("描边圆角随 padding 增大", layer.ring.border_radius.top_left if layer.ring else None, a.radius + 4)
check("卡片挂载即揭开透明", layer.card.opacity if layer.card else None, 1.0)
check("卡片走 host 定位而非 Stack", layer.host is not None and layer.node.controls[-1] is layer.host, True)
check("host 是 Stack（Container 会吃掉穿透点击）", isinstance(layer.host, ft.Stack), True)
check(
    "底部：host 贴住锚点下沿",
    (layer.host.left, layer.host.top, layer.host.height) if layer.host else None,
    (12.0, 128.0, 672.0),
)
check("底部：左上对齐", layer.host.alignment if layer.host else None, ft.Alignment.TOP_LEFT)
check("箭头可见", layer.arrow.visible if layer.arrow else None, True)
check("箭头落在卡片上沿", (layer.arrow.left, layer.arrow.top) if layer.arrow else None, (114.0, 122.0))

# 连续重渲染：节点复用、内容整棵换新
first_tip = make_tip("a")
sync(layer, tip=first_tip)
first_id = tip_field(first_tip)._i
second = make_tip("ab")
sync(layer, tip=second)
check("重渲染仍是同一节点", layer.node is node, True)
check("overlay 仍只有一个节点", len(page.overlay), 1)
check("卡片内容就是当帧新树", layer.card.content is second, True)
check("内容不迁旧 ID（重建才会重新下发 init 样式）", tip_field(second)._i != first_id, True)
check("定位变化不重建", layer.node is node, True)
check(
    "重渲染后仍贴目标下沿",
    (layer.host.left, layer.host.top) if layer.host else None,
    (12.0, 128.0),
)

# 视口尺寸以浮层实量结果为准（page.width 会滞后）
before_updates = page.updates
layer.note_view(SimpleNamespace(width=900, height=700))
check("视口变化后页面宽更新", (layer._page_w, layer._page_h), (900.0, 700.0))
check("视口变化发一次 update", page.updates, before_updates + 1)
check("遮罩跟着视口收窄", layer.dims[3].left + layer.dims[3].width, 900.0)
before_updates = page.updates
layer.note_view(SimpleNamespace(width=900, height=700))
check("同尺寸不重复 update", page.updates, before_updates)

# 可穿透 / 隐藏遮罩 / 无锚点居中
layer._view_w, layer._view_h = 1000.0, 800.0  # 视口测试完，回到基准尺寸
sync(layer, permeable=True, page_w=1000, page_h=800)
check("可穿透关闭拦点击", layer.barrier.visible if layer.barrier else None, False)
check("可穿透遮罩仍在", [d.visible for d in layer.dims], [True, True, True, True])

sync(layer, hide_mask=True, mask_color=None)
check("隐藏遮罩关闭拦点击", layer.barrier.visible if layer.barrier else None, False)
check("隐藏遮罩四块全隐藏", [d.visible for d in layer.dims], [False] * 4)
check("隐藏遮罩描边隐藏", layer.ring.visible if layer.ring else None, False)
check("隐藏遮罩仍画箭头", layer.arrow.visible if layer.arrow else None, True)

sync(layer, anchor=None)
check("无锚点遮罩铺满", (layer.dims[0].left, layer.dims[0].top, layer.dims[0].width, layer.dims[0].height), (0, 0, 1000, 800))
check("无锚点只留一块遮罩", [d.visible for d in layer.dims], [True, False, False, False])
check("无锚点无描边", layer.ring.visible if layer.ring else None, False)
check("无锚点无箭头", layer.arrow.visible if layer.arrow else None, False)
check("无锚点走居中对齐", layer.host.alignment if layer.host else None, ft.Alignment.CENTER)
check(
    "无锚点 host 铺满页面",
    (layer.host.left, layer.host.top, layer.host.width, layer.host.height)
    if layer.host
    else None,
    (0, 0, 1000, 800),
)

# 翻边：底部放不下时卡片改贴锚点上沿（卡片底边 = 锚点上沿 - 间距）
sync(layer, anchor=TourAnchor(100, 700, 40, 20), mask_color="onsurface,0.45")
check("底部不够翻到上方", layer.arrow.top if layer.arrow else None, 686.0)
check("翻边后箭头仍指向锚点", layer.arrow.left if layer.arrow else None, 114.0)
check("翻边后贴底对齐", layer.host.alignment if layer.host else None, ft.Alignment.BOTTOM_LEFT)
check(
    "翻边后 host 底边 = 卡片底边",
    (layer.host.top, layer.host.height) if layer.host else None,
    (0.0, 692.0),
)

# 左右方位：卡片横向贴边，纵向中心对齐锚点中心
sync(layer, anchor=TourAnchor(500, 300, 40, 20), placement="right")
check("右侧：host 左沿 = 锚点右侧 + 间距", layer.host.left if layer.host else None, 548.0)
check("右侧：左中对齐", layer.host.alignment if layer.host else None, ft.Alignment.CENTER_LEFT)
check("右侧：箭头在卡片左沿", (layer.arrow.left, layer.arrow.top) if layer.arrow else None, (542.0, 304.0))
sync(layer, anchor=TourAnchor(500, 300, 40, 20), placement="left")
check(
    "左侧：host 右沿 = 卡片右沿",
    (layer.host.left + layer.host.width) if layer.host else None,
    492.0,
)
check("左侧：右中对齐", layer.host.alignment if layer.host else None, ft.Alignment.CENTER_RIGHT)
check("左侧：箭头在卡片右沿", (layer.arrow.left, layer.arrow.top) if layer.arrow else None, (486.0, 304.0))

# 收起与卸载
before_updates = page.updates
sync(layer, visible=False)
check("收起后节点清空", layer.node, None)
check("收起后 overlay 为空", len(page.overlay), 0)
check("收起发一次 update", page.updates, before_updates + 1)
before_updates = page.updates
sync(layer, visible=False)
check("重复收起不多发 update", page.updates, before_updates)
layer.drop()
check("空浮层 drop 不抛", page.updates, before_updates)

sync(layer)
mounted = layer.node
layer.drop()
check("drop 摘掉节点", layer.node, None)
check("drop 后 overlay 为空", len(page.overlay), 0)
check("drop 前节点确实消失", mounted not in page.overlay, True)


# ---------------------------------------------------------------------------
print(
    f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
    f"  (passed={_passed})"
)
if _fails:
    for line in _fails:
        print("  -", line)
    sys.exit(1)