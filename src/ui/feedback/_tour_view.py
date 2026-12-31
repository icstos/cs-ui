"""漫游指引的视图层：步骤卡片、页面浮层与几何落位。

只读状态（``tour.steps`` / ``tour.index`` / ``tour.active`` …），不改状态、
不发回调；按钮回调都指向 ``tour.py`` 状态机的方法。几何计算在
``tour_logic.py``，本模块只把结果写进控件的 ``left`` / ``top`` / ``width`` /
``height`` / ``alignment``。
"""

from __future__ import annotations

import contextlib
import math
from typing import TYPE_CHECKING, Any

import flet as ft

from ui.core.constants import ButtonSize, ButtonVariant, StyleType
from ui.core.float_layer import BARRIER_COLOR
from ui.core.i18n import use_t
from ui.core.motion import animate
from ui.core.theme import use_theme
from ui.core.tokens import (
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    elevation,
    overlay,
    scrim,
)
from ui.core.typography import text_style
from ui.feedback._look import accent as _accent
from ui.feedback.tour_logic import (
    ARROW_SIZE,
    DOT_ACTIVE,
    DOT_HIT,
    DOT_SIZE,
    MASK_ALPHA,
    MAX_DOTS,
    RING_WIDTH,
    SIGN_WIDTH,
    TIP_GUESS,
    TOOLTIP_GAP,
    TOOLTIP_MARGIN,
    TOOLTIP_WIDTH,
    TourAnchor,
    TourBox,
    TourStep,
    arrow_origin,
    fit_tooltip_width,
    host_box,
    mask_rects,
    as_float,
    page_size,
    place_tooltip,
    ring_hole,
)
from ui.input.button import Button

if TYPE_CHECKING:
    from ui.feedback.tour import Tour


#: 逻辑层的对齐语义名 → Flet 对齐常量
_ALIGNMENTS: dict[str, ft.Alignment] = {
    "center": ft.Alignment.CENTER,
    "top_left": ft.Alignment.TOP_LEFT,
    "bottom_left": ft.Alignment.BOTTOM_LEFT,
    "center_left": ft.Alignment.CENTER_LEFT,
    "center_right": ft.Alignment.CENTER_RIGHT,
}


# ---------------------------------------------------------------------------
# 渲染入口（组件 ``ui()`` 的实现：订阅语言 / 主题并同步浮层）
# ---------------------------------------------------------------------------
def render(tour: Tour) -> ft.Control:
    """把浮层挂到页面上。``Tour`` 本身不占布局，宿主返回 0×0。"""
    tr = use_t()  # 订阅语言：按钮、进度与关闭提示跟着切
    use_theme()  # 订阅主题：语义色与遮罩按当前明暗取值
    page = ft.context.page
    layer = ft.use_ref(lambda: _TourLayer(page))
    step = tour.current
    tip_card = build_tip(tour, step, tr) if step is not None else None
    page_w, page_h = page_size(page)
    usable = page_w - TOOLTIP_MARGIN * 2
    width = min(float(tour.width), usable) if usable > 0 else float(tour.width)
    placement = step.placement if step is not None else "bottom"
    padding = (
        step.padding
        if step is not None and step.padding is not None
        else tour.padding
    )
    accent = _accent(step.style_type) if step and step.style_type else _accent(
        StyleType.PRIMARY
    )
    mask_color = None if tour.hide_mask else (tour.mask_color or scrim(MASK_ALPHA))

    def sync() -> None:
        layer.current.sync(
            visible=tour.active and step is not None,
            tip=tip_card,
            anchor=step.anchor if step is not None else None,
            placement=placement,
            padding=padding,
            page_w=page_w,
            page_h=page_h,
            width=width,
            hide_mask=tour.hide_mask,
            permeable=tour.permeable,
            accent=accent,
            mask_color=mask_color,
            show_arrow=tour.show_arrow,
        )

    ft.on_updated(sync)
    ft.on_unmounted(layer.current.drop)
    return ft.Container(width=0, height=0)


def build_tip(tour: Tour, step: TourStep, tr: Any) -> ft.Control:
    """一张指引卡：头部（标记 + 标题 + 关闭）、正文、底部（进度 + 操作）。"""
    accent = _accent(step.style_type) if step.style_type else _accent(
        StyleType.PRIMARY
    )
    total = len(tour.steps)
    header = build_header(tour, step, tr, accent, total)
    body = build_body(step)
    footer = build_footer(tour, tr, accent, total)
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


def build_header(
    tour: Tour, step: TourStep, tr: Any, accent: str, total: int
) -> ft.Control:
    controls: list[ft.Control] = [build_sign(tour, tr, accent, total)]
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
    if tour.closable:
        controls.append(build_close_button(tour, tr))
    return ft.Row(
        spacing=SPACE["2"],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=controls,
    )


def build_sign(tour: Tour, tr: Any, accent: str, total: int) -> ft.Control:
    """头部标记：固定 40px 宽，三种形态在同一条竖直线上。"""
    if tour.sign_type == "bar":
        mark: ft.Control = ft.Container(
            width=3,
            height=14,
            bgcolor=accent,
            border_radius=ft.BorderRadius.all(RADIUS["xs"]),
        )
    elif tour.sign_type == "count":
        mark = ft.Text(
            tr("ui.tour.progress", n=tour.index + 1, total=total),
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


def build_close_button(tour: Tour, tr: Any) -> ft.Control:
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
        on_click=lambda _e: tour.close(),
    )


def build_body(step: TourStep) -> ft.Control | None:
    if isinstance(step.content, str):
        if not step.content:
            return None
        return ft.Text(
            step.content,
            style=text_style("body", color=ft.Colors.ON_SURFACE_VARIANT),
        )
    return step.content


def build_footer(tour: Tour, tr: Any, accent: str, total: int) -> ft.Control:
    last = tour.index >= total - 1
    actions = ft.Row(
        spacing=SPACE["2"],
        tight=True,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            Button(
                tr("ui.tour.prev"),
                variant=ButtonVariant.TEXT,
                size=ButtonSize.SMALL,
                disabled=tour.index <= 0,
                on_click=lambda _e: tour.prev(),
            ),
            Button(
                tr("ui.tour.finish") if last else tr("ui.tour.next"),
                # 主操作按钮不跟步骤语义色走：同一个漫游里从第一步到
                # 最后一步都是同一款实心主按钮，换步不换样式。
                style_type=StyleType.PRIMARY,
                variant=ButtonVariant.SOLID,
                size=ButtonSize.SMALL,
                on_click=lambda _e: tour.next(),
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
                content=build_progress(tour, tr, accent, total),
            ),
            actions,
        ],
    )


def build_progress(tour: Tour, tr: Any, accent: str, total: int) -> ft.Control:
    if total <= 1:
        return ft.Container()
    if total <= MAX_DOTS:
        return ft.Row(
            spacing=0,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                build_dot(tour, i, accent, tr) for i in range(total)
            ],
        )
    return ft.Text(
        tr("ui.tour.progress", n=tour.index + 1, total=total),
        size=FONT_SIZE["caption"],
        color=ft.Colors.ON_SURFACE_VARIANT,
    )


def build_dot(tour: Tour, index: int, accent: str, tr: Any) -> ft.Control:
    active = index == tour.index
    return ft.Container(
        width=DOT_HIT,
        height=DOT_HIT,
        alignment=ft.Alignment.CENTER,
        tooltip=tr("ui.tour.step", n=index + 1),
        on_click=lambda _e, n=index: tour.go(n),
        content=ft.Container(
            width=DOT_ACTIVE if active else DOT_SIZE,
            height=DOT_SIZE,
            animate_size=animate("state"),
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
            animate_opacity=animate("enter"),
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
        with contextlib.suppress(Exception):  # 页面已销毁等情况
            for i, item in enumerate(self.page.overlay):
                if item is node:  # 按身份删，避免控件的按值相等误伤别的浮层
                    del self.page.overlay[i]
                    break
        return True

    def drop(self) -> None:
        """组件卸载：摘掉浮层（页面可能已关，吞掉 update 异常）。"""
        if self.remove():
            self._flush()

    def _flush(self) -> None:
        with contextlib.suppress(Exception):  # 卸载途中页面可能已关闭
            self.page.update()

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
        """把请求宽度收敛到当前视口可用宽（左右各留安全边距）。"""
        return fit_tooltip_width(self._req_width, self._page_w, self._margin)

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
        rects = mask_rects(anchor, padding, page_w, page_h)
        for dim, (left, top, width, height) in zip(self.dims, rects, strict=True):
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
        hole = ring_hole(anchor, padding)
        if hole is None or not show:
            self.ring.visible = False
            return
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
        target = host_box(box, self._page_w, self._page_h)
        self.host.left = target.left
        self.host.top = target.top
        self.host.width = target.width
        self.host.height = target.height
        self.host.alignment = _ALIGNMENTS[target.alignment]
        self._layout_arrow(box)
        if reveal:
            self.card.opacity = 1.0

    def _layout_arrow(self, box: TourBox) -> None:
        assert self.arrow is not None
        origin = arrow_origin(box, show=self._show_arrow)
        if origin is None:
            self.arrow.visible = False
            return
        self.arrow.left, self.arrow.top = origin
        self.arrow.visible = True

    def note_view(self, event: Any) -> None:
        """浮层跟真实视口走：窗口在首次布局后才会定尺寸，``page.width`` 会滞后。"""
        if self.node is None or self.card is None:
            return
        width = as_float(getattr(event, "width", 0))
        height = as_float(getattr(event, "height", 0))
        if width <= 0 or height <= 0:
            return
        if abs(width - self._view_w) < 0.5 and abs(height - self._view_h) < 0.5:
            return
        self._view_w, self._view_h = width, height
        self._page_w, self._page_h = width, height
        self._width = self._fit_width()
        self._apply_layout()
        self._flush()
