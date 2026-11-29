"""漫游指引 (Tour) —— 按顺序把用户的注意力带到界面上的几个位置。

一份 :class:`Tour` 就是一组 :class:`TourStep`。每步记录"高亮哪儿、说什么"，
组件负责三件事：在遮罩上挖出聚光孔、把指引卡摆到孔旁边（空间不够就翻到另一
侧并画箭头）、把"上一步 / 下一步 / 完成"串成一条不会走丢的路径。

用法::

    tour = Tour(
        steps=[
            TourStep(anchor=TourAnchor.of_event(e, 120, 36), title="搜索", content="…"),
            TourStep(anchor=other, title="筛选", content="…", placement="bottom"),
        ],
        on_close=lambda index: print("停在", index + 1),
    )
    Column([Button("开始漫游", on_click=lambda _e: tour.start()), tour.ui()])

.. note::
    浮层挂在 ``page.overlay``，和本库所有浮层组件一样，只在 ``page.render`` /
    ``page.add`` 路径下显示；Router 的 ``manage_views=True`` 视图栈会把它盖住。

设计取舍
--------
- **锚点由指针事件给出，不做隐式测量**。Flet 没有"读取任意控件页面坐标"的
  接口；:meth:`TourAnchor.of_event` 用 ``global_position - local_position``
  还原原点，可复算、可单测。代价是页面滚动或窗口缩放后坐标会过期 —— 漫游
  不跟踪目标，重新采集一次再 ``start()`` 是调用方的责任。
- **一个页面只挂一个浮层节点**。节点与卡片外壳在首次显示时建好，之后只改
  位置与可见性；卡片内容按步整棵替换、**不迁移控件 ID**。浮层走
  ``page.update()`` 的非冻结 diff，把旧 ID 搬到新树上会让它把同 ID 控件当成
  "没变"而只补陈旧快照 —— 实测表现为第二步起按钮丢掉 cs-ui 样式退回 flet
  默认款。整树重建只是一张卡片十几个控件，换来每一步都按当前代码重新渲染。
- **遮罩是可点击穿透的选择，不是隐形的陷阱**。``permeable=True`` 时完全
  不拦点击；``hide_mask=True`` 时既隐藏遮罩也不拦点击 —— 看不见的屏障不该
  让用户以为页面卡住了。
- **聚光孔用四块遮罩围出来，不用超大投影**。投影的填充会透出透明盒子、把
  孔里也压暗；四块矩形只压孔外，边缘干净，也便于单测坐标。
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import flet as ft

from ui.core.constants import ButtonSize, ButtonVariant, StyleType
from ui.core.doc import Example, Spec, caption, info, run, tip, warn
from ui.core.float_layer import BARRIER_COLOR
from ui.core.i18n import use_t
from ui.core.theme import use_theme
from ui.core.tokens import (
    CONTROL_HEIGHT,
    DURATION,
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    elevation,
    hairline,
    overlay,
    scrim,
)
from ui.core.typography import text_style
from ui.input.button import Button

from ._look import accent as _accent

__all__ = [
    "PLACEMENTS",
    "SIGN_TYPES",
    "TourAnchor",
    "Tour",
    "TourBox",
    "TourStep",
    "place_tooltip",
]

#: 指引卡相对锚点的位置。放不下时自动翻到对侧。
PLACEMENTS: tuple[str, ...] = ("top", "bottom", "left", "right")
#: 头部标记：圆点 / 竖条 / 计数。
SIGN_TYPES: tuple[str, ...] = ("dot", "bar", "count")

TOOLTIP_WIDTH: float = 320.0
TOOLTIP_GAP: float = SPACE["2"]
TOOLTIP_MARGIN: float = SPACE["3"]
#: 卡片高度由内容决定；选边、夹取和箭头位置先用这个估算高度算一遍。
TIP_GUESS: float = 160.0
ARROW_SIZE: float = 12.0
ARROW_INSET: float = SPACE["4"]
MASK_ALPHA: float = 0.45
RING_WIDTH: float = 2.0
#: 圆点最多显示几个；再多就换成 ``3 / 9`` 计数，免得一排点挤成一条虚线。
MAX_DOTS: int = 8
DOT_SIZE: float = 6.0
DOT_ACTIVE: float = 16.0
SIGN_WIDTH: float = SPACE["10"]
DOT_HIT: float = SPACE["6"]


def _as_float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _page_size(page: ft.Page) -> tuple[float, float]:
    """页面客户区尺寸；还没量到时给一个安全值，避免除零与负宽度。"""
    width = _as_float(getattr(page, "width", 0))
    height = _as_float(getattr(page, "height", 0))
    return (width if width > 0 else 1280.0, height if height > 0 else 800.0)


def _event_origin(event: Any) -> tuple[float, float] | None:
    """从指针事件里还原控件左上角的页面坐标（事件点 - 控件内坐标）。"""
    global_pos = getattr(event, "global_position", None)
    local_pos = getattr(event, "local_position", None)
    try:
        return (
            float(global_pos.x) - float(local_pos.x),
            float(global_pos.y) - float(local_pos.y),
        )
    except (AttributeError, TypeError, ValueError):
        return None


@dataclass(frozen=True, slots=True)
class TourAnchor:
    """被高亮的矩形（页面逻辑像素）。

    Args:
        x: 左边缘。
        y: 上边缘。
        width: 宽，必须大于 0。
        height: 高，必须大于 0。
        radius: 聚光孔圆角。
    """

    x: float
    y: float
    width: float
    height: float
    radius: float = RADIUS["lg"]

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("TourAnchor 的 width / height 必须大于 0")
        if self.radius < 0:
            raise ValueError("TourAnchor.radius 不能为负")

    @property
    def cx(self) -> float:
        return self.x + self.width / 2

    @property
    def cy(self) -> float:
        return self.y + self.height / 2

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height

    def expand(self, pad: float) -> TourAnchor:
        """向外扩一圈：聚光孔比目标大一点，边框才不贴着文字。"""
        pad = max(float(pad), 0.0)
        return TourAnchor(
            self.x - pad,
            self.y - pad,
            self.width + pad * 2,
            self.height + pad * 2,
            self.radius + pad,
        )

    @classmethod
    def of_event(
        cls,
        event: Any,
        width: float,
        height: float,
        *,
        radius: float = RADIUS["lg"],
    ) -> TourAnchor | None:
        """用控件的指针事件造锚点；事件不带坐标时返回 ``None``。

        典型用法是包一层 ``GestureDetector(on_hover=…)`` —— 悬停不进手势
        竞技场，不会和里层按钮的点击抢；``Button.on_click`` 本身不带坐标。
        """
        origin = _event_origin(event)
        if origin is None:
            return None
        return cls(origin[0], origin[1], float(width), float(height), radius)


@dataclass(frozen=True, slots=True)
class TourBox:
    """``place_tooltip`` 的结果：卡片矩形、最终方位、箭头中心。

    ``side == "center"`` 表示没有锚点（居中展示），此时 ``arrow`` 为 ``None``。
    """

    left: float
    top: float
    width: float
    height: float
    side: str
    arrow: float | None

    @property
    def right(self) -> float:
        return self.left + self.width

    @property
    def bottom(self) -> float:
        return self.top + self.height


def _clamp_axis(value: float, low: float, high: float) -> float:
    if high < low:
        return low
    return max(low, min(float(value), high))


def place_tooltip(
    anchor: TourAnchor | None,
    placement: str,
    width: float,
    height: float,
    page_w: float,
    page_h: float,
    *,
    gap: float = TOOLTIP_GAP,
    margin: float = TOOLTIP_MARGIN,
) -> TourBox:
    """算出指引卡放哪儿（纯函数，单测直接断言）。

    Args:
        anchor: 聚光孔；``None`` 表示居中展示。
        placement: 期望方位，``top`` / ``bottom`` / ``left`` / ``right``。
        width: 卡片宽（已按页面宽度收敛）。
        height: 卡片高；未知时用 :data:`TIP_GUESS` 估算。
        page_w: 页面宽。
        page_h: 页面高。
        gap: 卡片与锚点的间距。
        margin: 卡片与页面边缘的最小距离。

    Returns:
        卡片矩形与箭头中心。放不下时翻到对侧；两侧都放不下时选空间更大的
        一侧，最后统一夹回页面内 —— 宁可压住锚点，也不让卡片跑出屏幕。
    """
    if placement not in PLACEMENTS:
        raise ValueError(f"placement 只能是 {PLACEMENTS}，收到 {placement!r}")
    width = max(float(width), 0.0)
    height = max(float(height), 0.0)
    page_w = max(float(page_w), 0.0)
    page_h = max(float(page_h), 0.0)

    if anchor is None:
        left = _clamp_axis((page_w - width) / 2, margin, page_w - width - margin)
        top = _clamp_axis((page_h - height) / 2, margin, page_h - height - margin)
        return TourBox(left, top, width, height, "center", None)

    side = placement
    if side == "top":
        if anchor.y - gap - height < margin and (
            anchor.bottom + gap + height <= page_h - margin
            or page_h - anchor.bottom > anchor.y
        ):
            side = "bottom"
    elif side == "bottom":
        if anchor.bottom + gap + height > page_h - margin and (
            anchor.y - gap - height >= margin
            or anchor.y > page_h - anchor.bottom
        ):
            side = "top"
    elif side == "right":
        if anchor.right + gap + width > page_w - margin and (
            anchor.x - gap - width >= margin
            or anchor.x > page_w - anchor.right
        ):
            side = "left"
    else:  # left
        if anchor.x - gap - width < margin and (
            anchor.right + gap + width <= page_w - margin
            or page_w - anchor.right > anchor.x
        ):
            side = "right"

    if side == "bottom":
        left = anchor.cx - width / 2
        top = anchor.bottom + gap
    elif side == "top":
        left = anchor.cx - width / 2
        top = anchor.y - gap - height
    elif side == "right":
        left = anchor.right + gap
        top = anchor.cy - height / 2
    else:  # left
        left = anchor.x - gap - width
        top = anchor.cy - height / 2

    left = _clamp_axis(left, margin, page_w - width - margin)
    top = _clamp_axis(top, margin, page_h - height - margin)
    if side in ("top", "bottom"):
        arrow = _clamp_axis(
            anchor.cx, left + ARROW_INSET, left + width - ARROW_INSET
        )
    else:
        arrow = _clamp_axis(
            anchor.cy, top + ARROW_INSET, top + height - ARROW_INSET
        )
    return TourBox(left, top, width, height, side, arrow)


@dataclass(slots=True)
class TourStep:
    """漫游的一步。

    Args:
        anchor: 高亮矩形；``None`` 表示居中展示（开场白、结束语），不挖孔。
            锚点可在 ``start()`` 之前赋值，适合"指针事件先采集、再开漫游"。
        title: 标题，一句话说清"这一步是什么"。
        content: 正文；字符串按正文排版，控件则原样放进卡片。
        placement: 指引卡方位，见 :data:`PLACEMENTS`。
        padding: 聚光孔相对锚点的外扩量；``None`` 用 :class:`Tour` 的同名值。
        style_type: 这一步的语义色（头部标记、进度点、聚光孔描边）；
            ``None`` 用主色。底部的主操作按钮固定用主色，不随步骤换色。
    """

    anchor: TourAnchor | None = None
    title: str = ""
    content: str | ft.Control = ""
    placement: str = "bottom"
    padding: float | None = None
    style_type: StyleType | None = None

    def __post_init__(self) -> None:
        if self.placement not in PLACEMENTS:
            raise ValueError(
                f"placement 只能是 {PLACEMENTS}，收到 {self.placement!r}"
            )
        if self.padding is not None and self.padding < 0:
            raise ValueError("TourStep.padding 不能为负")


@ft.observable
@dataclass
class Tour:
    """漫游指引：一组步骤按顺序把注意力带到页面的几个位置。

    Args:
        steps: 步骤列表。每步的锚点可以直接给，也可以在开始前用指针事件赋值。
        width: 指引卡宽度（会被页面宽度收敛）。
        padding: 聚光孔外扩量，默认 4px；每一步可用 ``TourStep.padding`` 覆盖。
        hide_mask: 隐藏遮罩与聚光孔描边，只剩卡片和箭头；同时关闭点击拦截。
        permeable: 允许点击穿到背后的页面。默认关闭 —— 引导期间误点背景
            通常不是用户想要的。
        closable: 卡片右上角是否有关闭按钮。
        sign_type: 头部标记，``dot``（圆点）/ ``bar``（竖条）/ ``count``（计数）。
        show_arrow: 是否画指向锚点的箭头；隐藏遮罩时可关掉。
        mask_color: 遮罩颜色；``None`` 用主题的 scrim（45%）。
        on_show: 首次打开时回调。
        on_change: 步骤切换回调，入参 ``(旧索引, 新索引)``。
        on_close: 关闭回调，入参关闭时所在的索引（从 0 数）。

    Notes:
        索引从 0 数；``current`` 返回当前 :class:`TourStep`，未打开时为 ``None``。
        最后一步的按钮文案自动变成"完成"，点击后关闭。
    """

    steps: Sequence[TourStep] = field(default_factory=list)
    width: float = TOOLTIP_WIDTH
    padding: float = SPACE["1"]
    hide_mask: bool = False
    permeable: bool = False
    closable: bool = True
    sign_type: str = "dot"
    show_arrow: bool = True
    mask_color: ft.ColorValue | None = None
    on_show: Callable[[], None] | None = None
    on_change: Callable[[int, int], None] | None = None
    on_close: Callable[[int], None] | None = None

    _active: bool = field(default=False, init=False, repr=False)
    _index: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.sign_type not in SIGN_TYPES:
            raise ValueError(
                f"sign_type 只能是 {SIGN_TYPES}，收到 {self.sign_type!r}"
            )
        if self.width <= 0:
            raise ValueError("width 必须大于 0")
        if self.padding < 0:
            raise ValueError("padding 不能为负")

    # ==================================================================
    # 对外查询
    # ==================================================================
    @property
    def active(self) -> bool:
        """漫游是否正打开着。"""
        return self._active

    @property
    def index(self) -> int:
        """当前第几步（从 0 数）。"""
        return self._index

    @property
    def current(self) -> TourStep | None:
        """当前这一步；未打开或没有步骤时为 ``None``。"""
        if not self._active or not self.steps:
            return None
        return self.steps[min(self._index, len(self.steps) - 1)]

    # ==================================================================
    # 状态变更（代码与卡片按钮共用）
    # ==================================================================
    def start(self, index: int = 0) -> None:
        """打开漫游并停在第 ``index`` 步；已打开时相当于跳步。"""
        count = len(self.steps)
        if count == 0:
            return
        target = min(max(int(index), 0), count - 1)
        was_active = self._active
        old = self._index
        self._active = True
        self._index = target
        self._repaint()
        if not was_active:
            if self.on_show is not None:
                self.on_show()
        elif target != old and self.on_change is not None:
            self.on_change(old, target)

    def go(self, index: int) -> None:
        """跳到第 ``index`` 步（越界夹到两端）；未打开时直接打开。"""
        if not self._active:
            self.start(index)
            return
        count = len(self.steps)
        if count == 0:
            return
        target = min(max(int(index), 0), count - 1)
        if target == self._index:
            return
        old = self._index
        self._index = target
        self._repaint()
        if self.on_change is not None:
            self.on_change(old, target)

    def next(self) -> None:
        """下一步；最后一步时关闭。"""
        if not self._active:
            return
        if self._index >= len(self.steps) - 1:
            self.close()
            return
        self.go(self._index + 1)

    def prev(self) -> None:
        """上一步；已经在第一步时不动。"""
        if self._active and self._index > 0:
            self.go(self._index - 1)

    def close(self) -> None:
        """关闭漫游；把关闭时所在的索引交给 ``on_close``。"""
        if not self._active:
            return
        index = self._index
        self._active = False
        self._index = 0
        self._repaint()
        if self.on_close is not None:
            self.on_close(index)

    def toggle(self) -> None:
        """打开 / 关闭。"""
        if self._active:
            self.close()
        else:
            self.start()

    def _repaint(self) -> None:
        """请求重绘；不能叫 ``_notify``，那是 observable 注入的方法。"""
        self.notify()

    # ==================================================================
    # 渲染
    # ==================================================================
    @ft.component
    def ui(self) -> ft.Control:
        """把浮层挂到页面上。``Tour`` 本身不占布局，宿主返回 0×0。"""
        tr = use_t()  # 订阅语言：按钮、进度与关闭提示跟着切
        use_theme()  # 订阅主题：语义色与遮罩按当前明暗取值
        page = ft.context.page
        layer = ft.use_ref(lambda: _TourLayer(page))
        step = self.current
        tip_card = self._build_tip(step, tr) if step is not None else None
        page_w, page_h = _page_size(page)
        usable = page_w - TOOLTIP_MARGIN * 2
        width = min(float(self.width), usable) if usable > 0 else float(self.width)
        placement = step.placement if step is not None else "bottom"
        padding = (
            step.padding
            if step is not None and step.padding is not None
            else self.padding
        )
        accent = _accent(step.style_type) if step and step.style_type else _accent(
            StyleType.PRIMARY
        )
        mask_color = None if self.hide_mask else (self.mask_color or scrim(MASK_ALPHA))

        def sync() -> None:
            layer.current.sync(
                visible=self._active and step is not None,
                tip=tip_card,
                anchor=step.anchor if step is not None else None,
                placement=placement,
                padding=padding,
                page_w=page_w,
                page_h=page_h,
                width=width,
                hide_mask=self.hide_mask,
                permeable=self.permeable,
                accent=accent,
                mask_color=mask_color,
                show_arrow=self.show_arrow,
            )

        ft.on_updated(sync)
        ft.on_unmounted(layer.current.drop)
        return ft.Container(width=0, height=0)

    # ---- 卡片 --------------------------------------------------------
    def _build_tip(self, step: TourStep, tr: Any) -> ft.Control:
        """一张指引卡：头部（标记 + 标题 + 关闭）、正文、底部（进度 + 操作）。"""
        accent = _accent(step.style_type) if step.style_type else _accent(
            StyleType.PRIMARY
        )
        total = len(self.steps)
        header = self._header(step, tr, accent, total)
        body = self._body(step)
        footer = self._footer(tr, accent, total)
        controls: list[ft.Control] = [header]
        if body is not None:
            controls.append(body)
        controls.append(footer)
        return ft.Container(
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=ft.BorderRadius.all(RADIUS["lg"]),
            padding=ft.Padding.all(SPACE["4"]),
            shadow=elevation(3),
            content=ft.Column(tight=True, spacing=SPACE["3"], controls=controls),
        )

    def _header(
        self, step: TourStep, tr: Any, accent: str, total: int
    ) -> ft.Control:
        controls: list[ft.Control] = [self._sign(tr, accent, total)]
        if step.title:
            controls.append(
                ft.Container(
                    expand=True,
                    content=ft.Text(
                        step.title,
                        style=text_style(
                            "title", weight=FONT_WEIGHT["semibold"]
                        ),
                    ),
                )
            )
        else:
            controls.append(ft.Container(expand=True))
        if self.closable:
            controls.append(self._close_button(tr))
        return ft.Row(
            spacing=SPACE["2"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=controls,
        )

    def _sign(self, tr: Any, accent: str, total: int) -> ft.Control:
        """头部标记：固定 40px 宽，三种形态在同一条竖直线上。"""
        if self.sign_type == "bar":
            mark: ft.Control = ft.Container(
                width=3,
                height=14,
                bgcolor=accent,
                border_radius=ft.BorderRadius.all(RADIUS["xs"]),
            )
        elif self.sign_type == "count":
            mark = ft.Text(
                tr("ui.tour.progress", n=self._index + 1, total=total),
                size=FONT_SIZE["caption"],
                weight=FONT_WEIGHT["semibold"],
                color=accent,
                no_wrap=True,
            )
        else:
            mark = ft.Container(
                width=8,
                height=8,
                bgcolor=accent,
                border_radius=ft.BorderRadius.all(RADIUS["full"]),
            )
        return ft.Container(
            width=SIGN_WIDTH,
            alignment=ft.Alignment.CENTER_LEFT,
            content=mark,
        )

    def _close_button(self, tr: Any) -> ft.Control:
        return ft.IconButton(
            icon=ft.Icons.CLOSE_ROUNDED,
            icon_size=ICON_SIZE["md"],
            width=24,
            height=24,
            padding=0,
            tooltip=tr("ui.common.close"),
            style=ft.ButtonStyle(
                color={ft.ControlState.DEFAULT: ft.Colors.ON_SURFACE_VARIANT},
                overlay_color=overlay(0.08),
            ),
            on_click=lambda _e: self.close(),
        )

    def _body(self, step: TourStep) -> ft.Control | None:
        if isinstance(step.content, str):
            if not step.content:
                return None
            return ft.Text(
                step.content,
                style=text_style("body", color=ft.Colors.ON_SURFACE_VARIANT),
            )
        return step.content

    def _footer(self, tr: Any, accent: str, total: int) -> ft.Control:
        last = self._index >= total - 1
        actions = ft.Row(
            spacing=SPACE["2"],
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                Button(
                    tr("ui.tour.prev"),
                    variant=ButtonVariant.TEXT,
                    size=ButtonSize.SMALL,
                    disabled=self._index <= 0,
                    on_click=lambda _e: self.prev(),
                ),
                Button(
                    tr("ui.tour.finish") if last else tr("ui.tour.next"),
                    # 主操作按钮不跟步骤语义色走：同一个漫游里从第一步到
                    # 最后一步都是同一款实心主按钮，换步不换样式。
                    style_type=StyleType.PRIMARY,
                    variant=ButtonVariant.SOLID,
                    size=ButtonSize.SMALL,
                    on_click=lambda _e: self.next(),
                ),
            ],
        )
        return ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=SPACE["2"],
            controls=[
                ft.Container(
                    expand=True,
                    content=self._progress(tr, accent, total),
                ),
                actions,
            ],
        )

    def _progress(self, tr: Any, accent: str, total: int) -> ft.Control:
        if total <= 1:
            return ft.Container()
        if total <= MAX_DOTS:
            return ft.Row(
                spacing=0,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    self._dot(i, accent, tr) for i in range(total)
                ],
            )
        return ft.Text(
            tr("ui.tour.progress", n=self._index + 1, total=total),
            size=FONT_SIZE["caption"],
            color=ft.Colors.ON_SURFACE_VARIANT,
        )

    def _dot(self, index: int, accent: str, tr: Any) -> ft.Control:
        active = index == self._index
        return ft.Container(
            width=DOT_HIT,
            height=DOT_HIT,
            alignment=ft.Alignment.CENTER,
            tooltip=tr("ui.tour.step", n=index + 1),
            on_click=lambda _e, n=index: self.go(n),
            content=ft.Container(
                width=DOT_ACTIVE if active else DOT_SIZE,
                height=DOT_SIZE,
                animate_size=ft.Animation(
                    DURATION["fast"], ft.AnimationCurve.EASE_OUT
                ),
                border_radius=ft.BorderRadius.all(RADIUS["full"]),
                bgcolor=accent
                if active
                else ft.Colors.with_opacity(
                    0.24, ft.Colors.ON_SURFACE_VARIANT
                ),
            ),
        )


class _TourLayer:
    """挂在 ``page.overlay`` 上的唯一节点：遮罩、聚光孔、箭头、卡片。

    节点结构在首次显示时定死，之后只改属性：

    * ``view`` —— 铺满视口的尺寸探针（忽略交互），负责校正 ``page.width`` 的滞后；
    * ``barrier`` —— 几乎透明但参与命中测试，负责拦点击（可穿透 / 隐藏遮罩时关掉）；
    * 四块 ``dim`` —— 围出聚光孔，只压孔外；
    * ``ring`` —— 聚光孔的强调色描边；
    * ``arrow`` —— 旋转 45° 的小方块，卡片盖住它靠内的一半，露出的两角就是箭头；
    * ``host`` —— 有明确矩形的 Stack，卡片按对齐落在里面（Stack 不吃空白处的点击）；
    * ``card`` —— 内容按步整棵替换（不迁旧 ID，保证新按钮带着自己的样式下发）。

    ``page`` 只用到 ``overlay``（list）与 ``update()``，可用假对象单测。
    """

    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.node: ft.Stack | None = None
        self.view: ft.Container | None = None
        self.barrier: ft.Container | None = None
        self.dims: list[ft.Container] = []
        self.ring: ft.Container | None = None
        self.arrow: ft.Container | None = None
        self.host: ft.Stack | None = None
        self.card: ft.Container | None = None
        self._anchor: TourAnchor | None = None
        self._placement = "bottom"
        self._page_w = 0.0
        self._page_h = 0.0
        self._view_w = 0.0
        self._view_h = 0.0
        self._req_width = TOOLTIP_WIDTH
        self._width = TOOLTIP_WIDTH
        self._padding = 0.0
        self._accent = ""
        self._mask_color: ft.ColorValue | None = None
        self._gap = TOOLTIP_GAP
        self._margin = TOOLTIP_MARGIN
        self._show_arrow = True

    # ---- 节点生命周期 ------------------------------------------------
    def _mount(self) -> None:
        # 视口探针：Stack 的定位子控件不报 on_size_change，只有被约束
        # 撑开的非定位子控件才会。它铺满整页，但 ignore_interactions
        # 保证它不抢点击（否则 permeable 就失效了）。
        self.view = ft.Container(
            alignment=ft.Alignment.TOP_LEFT,
            ignore_interactions=True,
            on_size_change=self.note_view,
            size_change_interval=0,
        )
        self.barrier = ft.Container(
            left=0,
            top=0,
            right=0,
            bottom=0,
            bgcolor=BARRIER_COLOR,
            visible=False,
        )
        self.dims = [
            ft.Container(
                left=0,
                top=0,
                width=0,
                height=0,
                bgcolor=scrim(MASK_ALPHA),
                visible=False,
                ignore_interactions=True,
            )
            for _ in range(4)
        ]
        self.ring = ft.Container(
            left=0,
            top=0,
            width=0,
            height=0,
            bgcolor=ft.Colors.TRANSPARENT,
            border=ft.Border.all(RING_WIDTH, ft.Colors.PRIMARY),
            border_radius=ft.BorderRadius.all(RADIUS["lg"]),
            visible=False,
            ignore_interactions=True,
        )
        self.arrow = ft.Container(
            left=0,
            top=0,
            width=ARROW_SIZE,
            height=ARROW_SIZE,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=ft.BorderRadius.all(RADIUS["xs"]),
            rotate=ft.Rotate(angle=math.pi / 4),
            visible=False,
            ignore_interactions=True,
        )
        # Stack 的定位子控件必须给高度：还没量到内容高度时，Flutter 没法给
        # 带 left/top 的子树定尺寸，整棵树会直接不画（页面只剩一片灰）。
        # 所以 host 自己是个有宽高的 Stack —— 卡片作为它的非定位子控件，
        # 高度照常由内容决定；贴锚点的那条边靠对齐钉死，不需要量卡片高度。
        #
        # host 必须是 Stack 而不是 Container：Container 会吃掉整个矩形的
        # 点击（即使没有背景色），permeable 时背后的页面就点不动了；
        # Stack 只让真正命中的子控件吃点击，空白处照常穿透。
        self.card = ft.Container(
            width=TOOLTIP_WIDTH,
            opacity=0.0,
            animate_opacity=ft.Animation(
                DURATION["fast"], ft.AnimationCurve.EASE_OUT
            ),
            # 没有点击处理器的 Container 不参与命中测试：permeable 时点在
            # 卡片空白处会漏到背后的页面控件上。挂一个空处理器让卡片吸收
            # 点击，按钮自身仍优先赢得手势。
            on_click=lambda _e: None,
            content=ft.Container(),
        )
        self.host = ft.Stack(
            left=0,
            top=0,
            width=TOOLTIP_WIDTH,
            height=1,
            alignment=ft.Alignment.TOP_LEFT,
            clip_behavior=ft.ClipBehavior.NONE,
            controls=[self.card],
        )
        self.node = ft.Stack(
            left=0,
            top=0,
            right=0,
            bottom=0,
            clip_behavior=ft.ClipBehavior.NONE,
            controls=[
                self.view,
                self.barrier,
                *self.dims,
                self.ring,
                self.arrow,
                self.host,
            ],
        )
        self.page.overlay.append(self.node)

    def remove(self) -> bool:
        """摘掉节点，返回是否真的摘过。"""
        node = self.node
        self.node = None
        self.view = None
        self.barrier = None
        self.dims = []
        self.ring = None
        self.arrow = None
        self.host = None
        self.card = None
        self._view_w = 0.0
        self._view_h = 0.0
        if node is None:
            return False
        try:
            for i, item in enumerate(self.page.overlay):
                if item is node:  # 按身份删，避免控件的按值相等误伤别的浮层
                    del self.page.overlay[i]
                    break
        except Exception:  # noqa: BLE001 - 页面已销毁等情况
            pass
        return True

    def drop(self) -> None:
        """组件卸载：摘掉浮层（页面可能已关，吞掉 update 异常）。"""
        if self.remove():
            self._flush()

    def _flush(self) -> None:
        try:
            self.page.update()
        except Exception:  # noqa: BLE001 - 卸载途中页面可能已关闭
            pass

    # ---- 同步 --------------------------------------------------------
    def sync(
        self,
        *,
        visible: bool,
        tip: ft.Control | None,
        anchor: TourAnchor | None,
        placement: str,
        padding: float,
        page_w: float,
        page_h: float,
        width: float,
        hide_mask: bool,
        permeable: bool,
        accent: str,
        mask_color: ft.ColorValue | None,
        show_arrow: bool,
    ) -> None:
        """把浮层同步到目标状态；节点已挂载时只改属性。"""
        if not visible or tip is None:
            if self.remove():
                self._flush()
            return

        if self.node is None:
            self._mount()
        if self._view_w <= 0 or self._view_h <= 0:
            self._view_w, self._view_h = page_w, page_h
        self._anchor = anchor
        self._placement = placement
        self._page_w, self._page_h = self._view_w, self._view_h
        self._padding = padding
        self._accent = accent
        self._mask_color = mask_color
        self._req_width = max(float(width), 1.0)
        self._width = self._fit_width()
        self._show_arrow = show_arrow

        assert self.barrier is not None and self.card is not None
        self.barrier.visible = not permeable and not hide_mask
        self._replace_content(tip)
        self._apply_layout()
        self._flush()

    def _fit_width(self) -> float:
        usable = self._page_w - self._margin * 2
        if usable <= 0:
            return self._req_width
        return max(min(self._req_width, usable), 1.0)

    def _apply_layout(self) -> None:
        """按已存的参数重铺遮罩、描边、卡片与箭头。"""
        assert self.card is not None
        self._layout_mask(
            self._anchor, self._padding, self._page_w, self._page_h, self._mask_color
        )
        self._layout_ring(
            self._anchor,
            self._padding,
            self._accent,
            self._mask_color is not None,
        )
        self.card.width = self._width
        self._place(reveal=True)

    def _layout_mask(
        self,
        anchor: TourAnchor | None,
        padding: float,
        page_w: float,
        page_h: float,
        mask_color: ft.ColorValue | None,
    ) -> None:
        show = mask_color is not None
        color = mask_color if mask_color is not None else scrim(MASK_ALPHA)
        if anchor is None:
            x, y, w, h = 0.0, 0.0, page_w, page_h
            rects = ((x, y, w, h), (0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0))
        else:
            hole = anchor.expand(padding)
            x, y, w, h = hole.x, hole.y, hole.width, hole.height
            rects = (
                (0.0, 0.0, page_w, max(y, 0.0)),
                (0.0, y + h, page_w, max(page_h - (y + h), 0.0)),
                (0.0, y, max(x, 0.0), h),
                (x + w, y, max(page_w - (x + w), 0.0), h),
            )
        for dim, (left, top, width, height) in zip(self.dims, rects):
            dim.left = left
            dim.top = top
            dim.width = width
            dim.height = height
            dim.bgcolor = color
            dim.visible = show and width > 0 and height > 0

    def _layout_ring(
        self,
        anchor: TourAnchor | None,
        padding: float,
        accent: str,
        show: bool,
    ) -> None:
        assert self.ring is not None
        if anchor is None or not show:
            self.ring.visible = False
            return
        hole = anchor.expand(padding)
        self.ring.left = hole.x
        self.ring.top = hole.y
        self.ring.width = hole.width
        self.ring.height = hole.height
        self.ring.border = ft.Border.all(RING_WIDTH, accent)
        self.ring.border_radius = ft.BorderRadius.all(hole.radius)
        self.ring.visible = True

    def _replace_content(self, tip: ft.Control) -> None:
        # 整棵替换、不迁移旧树 ID：换了 ID 的控件会作为新节点下发，
        # init() 算好的样式与整棵树一起传过去；搬旧 ID 反而会让
        # page.update() 的非冻结 diff 认为控件没变，只补陈旧快照，
        # 新加的 Button 在客户端退回 flet 默认款（第二步起按钮失样式）。
        assert self.card is not None
        self.card.content = tip

    def _place(self, *, reveal: bool) -> None:
        if self.host is None or self.card is None:
            return
        # 卡片高度由内容决定，而 Stack 的定位子控件必须给显式高度，
        # 所以卡片不是 node 的定位子控件：node 里只放一个有明确矩形的
        # host，卡片作为 host 的非定位子控件按对齐落在矩形里。贴在锚点
        # 一侧的那条边必须钉死（下方贴顶、上方贴底、左右贴边），这样
        # 卡片实际多高都不会顶到目标，箭头也就永远落在正确的边上。
        box = place_tooltip(
            self._anchor,
            self._placement,
            self._width,
            TIP_GUESS,
            self._page_w,
            self._page_h,
            gap=self._gap,
            margin=self._margin,
        )
        top = 0.0
        width = box.width
        height = self._page_h
        if box.side == "center":
            left = 0.0
            width = self._page_w
            alignment = ft.Alignment.CENTER
        elif box.side == "bottom":
            left = box.left
            top = box.top
            height = max(self._page_h - box.top, 1.0)
            alignment = ft.Alignment.TOP_LEFT
        elif box.side == "top":
            left = box.left
            height = max(box.bottom, 1.0)
            alignment = ft.Alignment.BOTTOM_LEFT
        else:
            # 左右方位：卡片高未知，交给居中对齐 —— host 以 box 的竖向
            # 中心为中点铺满整个视口高度（上下可以超出视口，Stack 不裁、
            # 也不吃点击），卡片再高都有足够空间居中在这条线上。
            center = box.top + TIP_GUESS / 2
            height = self._page_h
            top = 2 * center - self._page_h
            left = box.left
            alignment = (
                ft.Alignment.CENTER_LEFT
                if box.side == "right"
                else ft.Alignment.CENTER_RIGHT
            )
        self.host.left = left
        self.host.top = top
        self.host.width = max(width, 1.0)
        self.host.height = height
        self.host.alignment = alignment
        self._layout_arrow(box)
        if reveal:
            self.card.opacity = 1.0

    def _layout_arrow(self, box: TourBox) -> None:
        assert self.arrow is not None
        if not self._show_arrow or box.side == "center" or box.arrow is None:
            self.arrow.visible = False
            return
        half = ARROW_SIZE / 2
        if box.side in ("top", "bottom"):
            x = box.arrow
            y = box.top if box.side == "bottom" else box.bottom
        else:
            x = box.left if box.side == "right" else box.right
            y = box.arrow
        self.arrow.left = x - half
        self.arrow.top = y - half
        self.arrow.visible = True

    def note_view(self, event: Any) -> None:
        """浮层跟真实视口走：窗口在首次布局后才会定尺寸，``page.width`` 会滞后。"""
        if self.node is None or self.card is None:
            return
        width = _as_float(getattr(event, "width", 0))
        height = _as_float(getattr(event, "height", 0))
        if width <= 0 or height <= 0:
            return
        if abs(width - self._view_w) < 0.5 and abs(height - self._view_h) < 0.5:
            return
        self._view_w, self._view_h = width, height
        self._page_w, self._page_h = width, height
        self._width = self._fit_width()
        self._apply_layout()
        self._flush()


# ---------------------------------------------------------------------------
# 示例
# ---------------------------------------------------------------------------
_BOARD_W = 544
_BOARD_H = 216
_BASIC_RECTS: tuple[tuple[float, float, float, float], ...] = (
    (16, 16, 160, 96),
    (184, 16, 160, 96),
    (352, 16, 160, 96),
    (16, 128, 512, 72),
)
_PLACE_W = 480
_PLACE_H = 240
_TILE_W = 216
_TILE_H = 96
_TILE_RECTS: tuple[tuple[float, float], ...] = (
    (16, 16),
    (248, 16),
    (16, 128),
    (248, 128),
)
_PLACEMENTS_DEMO = ("bottom", "top", "right", "left")
_PLACEMENT_LABELS = ("下方", "上方", "右侧", "左侧")
_PLACEMENT_ICONS = (
    ft.Icons.ARROW_DOWNWARD_ROUNDED,
    ft.Icons.ARROW_UPWARD_ROUNDED,
    ft.Icons.ARROW_FORWARD_ROUNDED,
    ft.Icons.ARROW_BACK_ROUNDED,
)
_TILE_STYLES = (
    StyleType.INFO,
    StyleType.SUCCESS,
    StyleType.WARNING,
    StyleType.PRIMARY,
)
_COUNTER_W = 352
_COUNTER_H = 168
_COUNTER_RECTS: tuple[tuple[float, float, float, float], ...] = (
    (16, 16, 232, 136),
    (264, 32, 72, 40),
)


def _with_tour(body: ft.Control, tour: Tour) -> ft.Control:
    """叠一个 0×0 的宿主：``Tour`` 的浮层不占布局，宿主只负责注册组件。"""
    return ft.Stack(controls=[body, tour.ui()])


def _board(width: float, height: float, cells: list[ft.Control]) -> ft.Control:
    return ft.Container(
        width=width,
        height=height,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["lg"]),
        content=ft.Stack(controls=cells),
    )


def _metric_card(
    rect: tuple[float, float, float, float],
    icon: ft.IconData,
    label: str,
    value: str,
    delta: str,
) -> ft.Control:
    x, y, w, h = rect
    return ft.Container(
        left=x,
        top=y,
        width=w,
        height=h,
        padding=ft.Padding.all(SPACE["3"]),
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        content=ft.Column(
            tight=True,
            spacing=SPACE["1"],
            controls=[
                ft.Row(
                    spacing=SPACE["2"],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(
                            icon,
                            size=ICON_SIZE["md"],
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                        ft.Text(
                            label,
                            size=FONT_SIZE["small"],
                            color=ft.Colors.ON_SURFACE_VARIANT,
                            no_wrap=True,
                        ),
                    ],
                ),
                ft.Text(
                    value,
                    size=FONT_SIZE["headline"],
                    weight=FONT_WEIGHT["semibold"],
                    color=ft.Colors.ON_SURFACE,
                ),
                ft.Text(
                    delta,
                    size=FONT_SIZE["caption"],
                    color=_accent(StyleType.SUCCESS),
                ),
            ],
        ),
    )


def _action_card(rect: tuple[float, float, float, float]) -> ft.Control:
    x, y, w, h = rect
    return ft.Container(
        left=x,
        top=y,
        width=w,
        height=h,
        padding=ft.Padding.symmetric(
            horizontal=SPACE["4"], vertical=SPACE["3"]
        ),
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        alignment=ft.Alignment.CENTER_LEFT,
        content=ft.Row(
            spacing=SPACE["3"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(
                    ft.Icons.TUNE_ROUNDED,
                    size=ICON_SIZE["xl"],
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                ft.Column(
                    tight=True,
                    spacing=2,
                    controls=[
                        ft.Text(
                            "快捷操作",
                            size=FONT_SIZE["body"],
                            weight=FONT_WEIGHT["semibold"],
                            color=ft.Colors.ON_SURFACE,
                        ),
                        ft.Text(
                            "导出数据 · 分享报告 · 调整时间范围",
                            size=FONT_SIZE["small"],
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                    ],
                ),
                ft.Container(expand=True),
                ft.Container(
                    padding=ft.Padding.symmetric(
                        horizontal=SPACE["3"], vertical=SPACE["1"]
                    ),
                    border_radius=ft.BorderRadius.all(RADIUS["full"]),
                    bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                    content=ft.Text(
                        "导出",
                        size=FONT_SIZE["small"],
                        color=_accent(StyleType.PRIMARY),
                    ),
                ),
            ],
        ),
    )


def _basic_board() -> ft.Control:
    return _board(
        _BOARD_W,
        _BOARD_H,
        [
            _metric_card(
                _BASIC_RECTS[0],
                ft.Icons.VISIBILITY_OUTLINED,
                "今日访问",
                "12,486",
                "较昨日 +8.2%",
            ),
            _metric_card(
                _BASIC_RECTS[1],
                ft.Icons.INSIGHTS_OUTLINED,
                "转化率",
                "4.7%",
                "连续 6 天上升",
            ),
            _metric_card(
                _BASIC_RECTS[2],
                ft.Icons.SAVINGS_OUTLINED,
                "今日收入",
                "¥ 86,204",
                "完成月度目标的 64%",
            ),
            _action_card(_BASIC_RECTS[3]),
        ],
    )


def _basic_tour(on_close: Callable[[int], None]) -> Tour:
    return Tour(
        steps=[
            TourStep(
                title="三个关键指标",
                content="访问、转化与收入并排放在首屏，数值每 5 分钟刷新一次。",
            ),
            TourStep(
                title="实时趋势",
                content="悬停任意曲线可以查看具体时刻；「导出」会把当前视图带走。",
            ),
            TourStep(
                title="快捷操作",
                content="漫游只高亮当前元素，其余页面被遮光盖住；点「完成」结束。",
                style_type=StyleType.INFO,
                placement="top",
            ),
        ],
        on_close=on_close,
    )


@ft.component
def _demo_basic() -> ft.Control:
    result, set_result = ft.use_state("")
    origin = ft.use_ref(lambda: {"xy": None}).current
    tour = ft.use_ref(
        lambda: _basic_tour(
            lambda index: set_result(f"漫游结束，停在第 {index + 1} 步")
        )
    ).current

    def capture(event: Any) -> None:
        xy = _event_origin(event)
        if xy is not None:
            origin["xy"] = xy

    def start(_e: Any = None) -> None:
        xy = origin["xy"]
        if xy is not None:
            bx = xy[0]
            by = xy[1] + CONTROL_HEIGHT["sm"] + SPACE["4"]
            targets = (_BASIC_RECTS[0], _BASIC_RECTS[1], _BASIC_RECTS[3])
            for step, rect in zip(tour.steps, targets):
                step.anchor = TourAnchor(
                    bx + rect[0], by + rect[1], rect[2], rect[3]
                )
        tour.start()

    body = ft.Column(
        spacing=SPACE["4"],
        horizontal_alignment=ft.CrossAxisAlignment.START,
        controls=[
            ft.GestureDetector(
                on_hover=capture,
                on_tap_down=capture,
                content=Button(
                    "开始漫游",
                    style_type=StyleType.PRIMARY,
                    size=ButtonSize.SMALL,
                    on_click=start,
                ),
            ),
            _basic_board(),
            caption(
                result
                or "先把指针移到按钮上再点：锚点来自指针事件，不是自动测量。"
            ),
        ],
    )
    return _with_tour(body, tour)


_PLACEMENT_CONTENT = (
    "默认方位。卡片居中挂在锚点下面，箭头指向锚点中心。",
    "靠近页面底部时选上方；空间不够会自动翻到下侧。",
    "横向空间富余时更省纵向高度，长文案适合放在侧边。",
    "同样会在贴边时翻到右侧，并始终夹在页面安全边距内。",
)


def _placement_tour(on_close: Callable[[int], None]) -> Tour:
    return Tour(
        steps=[
            TourStep(
                title=f"{label}定位",
                content=content,
                placement=placement,
                style_type=style,
            )
            for label, content, placement, style in zip(
                _PLACEMENT_LABELS,
                _PLACEMENT_CONTENT,
                _PLACEMENTS_DEMO,
                _TILE_STYLES,
            )
        ],
        width=280,
        sign_type="count",
        on_close=on_close,
    )


def _placement_tile(
    index: int, on_tap: Callable[[Any], None]
) -> ft.Control:
    x, y = _TILE_RECTS[index]
    style = _TILE_STYLES[index]
    return ft.Container(
        left=x,
        top=y,
        width=_TILE_W,
        height=_TILE_H,
        padding=ft.Padding.all(SPACE["4"]),
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        ink=True,
        on_tap_down=on_tap,
        tooltip=f"点击查看{_PLACEMENT_LABELS[index]}定位",
        content=ft.Row(
            spacing=SPACE["3"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(
                    _PLACEMENT_ICONS[index],
                    size=ICON_SIZE["xl"],
                    color=_accent(style),
                ),
                ft.Column(
                    tight=True,
                    spacing=2,
                    controls=[
                        ft.Text(
                            f"{_PLACEMENT_LABELS[index]}定位",
                            size=FONT_SIZE["title"],
                            weight=FONT_WEIGHT["semibold"],
                            color=ft.Colors.ON_SURFACE,
                        ),
                        ft.Text(
                            "点击从这里开始一步漫游",
                            size=FONT_SIZE["small"],
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                    ],
                ),
            ],
        ),
    )


@ft.component
def _demo_placement() -> ft.Control:
    result, set_result = ft.use_state("")
    tour = ft.use_ref(
        lambda: _placement_tour(
            lambda index: set_result(
                f"停在「{_PLACEMENT_LABELS[index]}」这一步"
            )
        )
    ).current

    def pick(index: int) -> Callable[[Any], None]:
        def handler(event: Any) -> None:
            anchor = TourAnchor.of_event(event, _TILE_W, _TILE_H)
            if anchor is not None:
                # 由被点的这一块反推出整块面板的原点，四步都带上自己的锚点，
                # 之后按「下一步」时卡片仍贴着对应方块，而不是退回居中。
                bx = anchor.x - _TILE_RECTS[index][0]
                by = anchor.y - _TILE_RECTS[index][1]
                for i, (x, y) in enumerate(_TILE_RECTS):
                    tour.steps[i].anchor = TourAnchor(
                        bx + x, by + y, _TILE_W, _TILE_H
                    )
            tour.start(index)

        return handler

    body = ft.Column(
        spacing=SPACE["4"],
        horizontal_alignment=ft.CrossAxisAlignment.START,
        controls=[
            _board(
                _PLACE_W,
                _PLACE_H,
                [
                    _placement_tile(i, pick(i))
                    for i in range(len(_TILE_RECTS))
                ],
            ),
            caption(
                result or "直接点任意一块：这一步的锚点就是被点的控件。"
            ),
        ],
    )
    return _with_tour(body, tour)


def _counter_tour(on_close: Callable[[int], None]) -> Tour:
    return Tour(
        steps=[
            TourStep(
                title="实时计数",
                content="遮罩只负责提示，不做拦截：右侧按钮在漫游中依然可以按。",
                placement="right",
                style_type=StyleType.INFO,
            ),
            TourStep(
                title="点击穿透",
                content=(
                    "按 + / −，数字会直接变化。背后页面始终能点到，"
                    "这就是 permeable=True。"
                ),
                placement="right",
                style_type=StyleType.SUCCESS,
            ),
        ],
        width=300,
        permeable=True,
        sign_type="bar",
        on_close=on_close,
    )


def _count_card(count: int) -> ft.Control:
    x, y, w, h = _COUNTER_RECTS[0]
    return ft.Container(
        left=x,
        top=y,
        width=w,
        height=h,
        padding=ft.Padding.all(SPACE["6"]),
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        content=ft.Column(
            tight=True,
            spacing=SPACE["1"],
            controls=[
                ft.Text(
                    "当前计数",
                    size=FONT_SIZE["small"],
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                ft.Text(
                    str(count),
                    size=FONT_SIZE["display"],
                    weight=FONT_WEIGHT["semibold"],
                    color=ft.Colors.ON_SURFACE,
                ),
                ft.Text(
                    "漫游期间也能按右侧按钮",
                    size=FONT_SIZE["caption"],
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
            ],
        ),
    )


def _step_button(
    top: float,
    icon: ft.IconData,
    tooltip: str,
    on_click: Callable[[Any], None],
    *,
    primary: bool = False,
) -> ft.Control:
    x, _, w, h = _COUNTER_RECTS[1]
    return ft.Container(
        left=x,
        top=top,
        width=w,
        height=h,
        alignment=ft.Alignment.CENTER,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        content=Button(
            icon=icon,
            tooltip=tooltip,
            size=ButtonSize.SMALL,
            style_type=StyleType.PRIMARY if primary else StyleType.DEFAULT,
            variant=(
                ButtonVariant.SOLID if primary else ButtonVariant.SOFT
            ),
            on_click=on_click,
        ),
    )


@ft.component
def _demo_permeable() -> ft.Control:
    count, set_count = ft.use_state(0)
    hide, set_hide = ft.use_state(False)
    result, set_result = ft.use_state("")
    origin = ft.use_ref(lambda: {"xy": None}).current
    tour = ft.use_ref(
        lambda: _counter_tour(
            lambda index: set_result(f"漫游结束，停在第 {index + 1} 步")
        )
    ).current

    def capture(event: Any) -> None:
        xy = _event_origin(event)
        if xy is not None:
            origin["xy"] = xy

    def start(_e: Any = None) -> None:
        xy = origin["xy"]
        if xy is not None:
            bx = xy[0]
            by = xy[1] + CONTROL_HEIGHT["sm"] + SPACE["4"]
            for step, rect in zip(tour.steps, _COUNTER_RECTS):
                step.anchor = TourAnchor(
                    bx + rect[0], by + rect[1], rect[2], rect[3]
                )
        tour.start()

    def flip(event: Any) -> None:
        value = bool(event.control.value)
        set_hide(value)
        tour.hide_mask = value

    board = _board(
        _COUNTER_W,
        _COUNTER_H,
        [
            _count_card(count),
            _step_button(
                _COUNTER_RECTS[1][1],
                ft.Icons.ADD_ROUNDED,
                "加一",
                lambda _e: set_count(count + 1),
                primary=True,
            ),
            _step_button(
                _COUNTER_RECTS[1][1] + _COUNTER_RECTS[1][3] + SPACE["4"],
                ft.Icons.REMOVE_ROUNDED,
                "减一",
                lambda _e: set_count(count - 1),
            ),
        ],
    )
    body = ft.Column(
        spacing=SPACE["4"],
        horizontal_alignment=ft.CrossAxisAlignment.START,
        controls=[
            ft.Row(
                spacing=SPACE["4"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.GestureDetector(
                        on_hover=capture,
                        on_tap_down=capture,
                        content=Button(
                            "开始漫游",
                            style_type=StyleType.PRIMARY,
                            size=ButtonSize.SMALL,
                            on_click=start,
                        ),
                    ),
                    ft.Row(
                        spacing=SPACE["2"],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Switch(value=hide, on_change=flip),
                            ft.Text(
                                "隐藏遮罩",
                                size=FONT_SIZE["small"],
                                color=ft.Colors.ON_SURFACE_VARIANT,
                            ),
                        ],
                    ),
                ],
            ),
            board,
            caption(
                result
                or "漫游中直接点 + / −；勾选「隐藏遮罩」可以看 hide_mask 的形态。"
            ),
        ],
    )
    return _with_tour(body, tour)


_BASIC_CODE = """\
tour = Tour(
    steps=[
        TourStep(anchor=card_1, title="三个关键指标", content="…"),
        TourStep(anchor=card_2, title="实时趋势", content="…"),
        TourStep(anchor=actions, title="快捷操作", content="…", placement="top"),
    ],
    on_close=lambda index: print("停在", index + 1),
)
Column([Button("开始漫游", on_click=lambda _e: tour.start()), tour.ui()])
"""

_PLACEMENT_CODE = """\
tour = Tour(
    steps=[
        TourStep(anchor=a, title="下方定位", content="…", placement="bottom"),
        TourStep(anchor=b, title="上方定位", content="…", placement="top"),
        TourStep(anchor=c, title="右侧定位", content="…", placement="right",
                 style_type=StyleType.WARNING),
    ],
    sign_type="count",
    width=280,
)
"""

_PERMEABLE_CODE = """\
tour = Tour(
    steps=[
        TourStep(anchor=counter, title="实时计数", content="…", placement="right"),
        TourStep(anchor=plus, title="点击穿透", content="…", placement="right"),
    ],
    permeable=True,       # 漫游期间背后页面照样能点
    sign_type="bar",
)
tour.start()
"""

SPEC = Spec(
    name="Tour",
    summary="按顺序介绍界面上的几个位置：遮光聚光 + 跟随目标的步骤卡片。",
    definition=(
        "漫游指引解决的是「新功能在哪里、先后怎么用」：它把页面其余部分压暗，"
        "在目标控件周围留出一块聚光孔，再把一张带步骤进度的卡片摆到旁边。"
        "和一次性提示不同，它有明确的顺序与终点 —— 用户随时知道自己在第几步、"
        "还剩几步、怎么退出。"
    ),
    anatomy=[
        (
            "聚光孔",
            "遮罩上挖出的矩形，锚点元素保持原亮度；padding 控制外扩量，"
            "圆角与描边让孔和页面分隔得干净。",
        ),
        (
            "指引卡",
            "标题、正文、进度与操作。宽度会被页面收敛；高度跟着内容走，"
            "换步时贴边的一侧保持不动，卡片不会压到目标。",
        ),
        (
            "箭头",
            "从卡片边缘指向锚点的 45° 小方块；空间不够时整卡翻到另一侧，"
            "箭头随锚点中心落在卡片边上。",
        ),
        (
            "遮罩",
            "四块矩形围住聚光孔，只压孔外。permeable=True 时点击穿透，"
            "hide_mask=True 时遮罩与拦截一起消失。",
        ),
        ("进度", "dot / bar / count 三种形态，圆点也是可点的跳步入口。"),
    ],
    when=[
        "新功能首次上线，需要按顺序指出几个入口",
        "一个流程横跨多个控件，用户容易漏掉其中一步",
        "演示或培训界面，需要把注意力钉在指定区域",
    ],
    avoid=[
        "只有一句提示：用 Message / Tooltip，别为一行字铺全屏遮罩",
        "必须处理才能继续：用 AlertDialog 或模态表单，漫游只是可选引导",
        "目标会随滚动或布局频繁移动：先解决定位，再上漫游",
    ],
    examples=[
        Example(
            "基础漫游",
            _demo_basic,
            hint=(
                "三步走完一张仪表盘：聚光孔、位置切换、完成回调。"
                "锚点由按钮悬停事件采集。"
            ),
            code=_BASIC_CODE,
        ),
        Example(
            "定位与计数",
            _demo_placement,
            hint=(
                "点任意一块卡片，看聚光孔与卡片如何选边；"
                "计数标记同时回答「第几步 / 共几步」。"
            ),
            code=_PLACEMENT_CODE,
        ),
        Example(
            "点击穿透",
            _demo_permeable,
            hint=(
                "漫游期间 + / − 仍可点击，数字实时变化；"
                "勾选「隐藏遮罩」观察 hide_mask。"
            ),
            code=_PERMEABLE_CODE,
        ),
    ],
    target=Tour,
    notes=[
        tip(
            "锚点用 TourAnchor.of_event(e, w, h) 从指针事件采集；"
            "真实按钮建议包一层 GestureDetector(on_hover=…)，悬停不抢点击。"
        ),
        warn(
            "坐标是采集那一刻的页面坐标，漫游不跟随滚动与窗口缩放。"
            "布局变了就重新采集锚点，再调用 start()。"
        ),
        info(
            "hide_mask=True 会同时关闭点击拦截：看不见的遮罩不该让用户以为页面卡住。"
            "需要拦住背景时请保持遮罩打开。"
        ),
        info(
            "浮层挂在 page.overlay，只在 page.render / page.add 路径下显示；"
            "Router 的 manage_views=True 视图栈会盖住它（与本库所有浮层一致）。"
        ),
    ],
    tags=("漫游", "新手引导", "onboarding", "guide", "spotlight"),
)

if __name__ == "__main__":
    run(SPEC)