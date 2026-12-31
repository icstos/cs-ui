"""漫游指引的纯逻辑内核：锚点 / 卡片几何、选边翻转、遮罩与宿主矩形。

这一层不碰控件树，也不读 Flet 上下文；输入是页面尺寸、锚点与卡片尺寸，
输出是确定的坐标与矩形。视图层 ``_tour_view.py`` 只负责把这里算出的几何
写进控件属性，状态机 ``tour.py`` 只负责「第几步、开没开」。单测与 Agent
可以直接 import 这里的函数复算。

三件套分工：本模块（纯逻辑）→ ``_tour_view.py``（视图）→ ``_tour_spec.py``
（SPEC）；公开模块 ``tour.py`` 持有状态机并统一 re-export 公开名字。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import flet as ft

from ui.core.constants import StyleType
from ui.core.tokens import RADIUS, SPACE

__all__ = [
    "PLACEMENTS",
    "SIGN_TYPES",
    "HostBox",
    "TourAnchor",
    "TourBox",
    "TourStep",
    "arrow_origin",
    "clamp_step",
    "event_origin",
    "fit_tooltip_width",
    "host_box",
    "mask_rects",
    "page_size",
    "place_tooltip",
    "ring_hole",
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


def as_float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def page_size(page: ft.Page) -> tuple[float, float]:
    """页面客户区尺寸；还没量到时给一个安全值，避免除零与负宽度。"""
    width = as_float(getattr(page, "width", 0))
    height = as_float(getattr(page, "height", 0))
    return (width if width > 0 else 1280.0, height if height > 0 else 800.0)


def event_origin(event: Any) -> tuple[float, float] | None:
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
        origin = event_origin(event)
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


# ---------------------------------------------------------------------------
# 浮层几何：遮罩四块、聚光孔、卡片宿主、箭头（纯函数，视图层只赋值）
# ---------------------------------------------------------------------------
Rect = tuple[float, float, float, float]


def mask_rects(
    anchor: TourAnchor | None,
    padding: float,
    page_w: float,
    page_h: float,
) -> tuple[Rect, Rect, Rect, Rect]:
    """四块遮罩的 ``(left, top, width, height)``，按 上 / 下 / 左 / 右 排列。

    聚光孔用四块矩形围出来，只压孔外；``anchor=None``（居中展示）时第一块
    铺满整页、其余三块归零。
    """
    if anchor is None:
        return (
            (0.0, 0.0, page_w, page_h),
            (0.0, 0.0, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.0),
        )
    hole = anchor.expand(padding)
    x, y, w, h = hole.x, hole.y, hole.width, hole.height
    return (
        (0.0, 0.0, page_w, max(y, 0.0)),
        (0.0, y + h, page_w, max(page_h - (y + h), 0.0)),
        (0.0, y, max(x, 0.0), h),
        (x + w, y, max(page_w - (x + w), 0.0), h),
    )


def ring_hole(anchor: TourAnchor | None, padding: float) -> TourAnchor | None:
    """聚光孔的描边矩形（锚点外扩 padding）；居中展示时没有孔，返回 ``None``。"""
    return anchor.expand(padding) if anchor is not None else None


@dataclass(frozen=True, slots=True)
class HostBox:
    """指引卡宿主 Stack 的矩形与对齐方式。

    ``alignment`` 是语义名（``center`` / ``top_left`` / ``bottom_left`` /
    ``center_left`` / ``center_right``），由视图层映射到 ``ft.Alignment``。
    """

    left: float
    top: float
    width: float
    height: float
    alignment: str


def host_box(
    box: TourBox,
    page_w: float,
    page_h: float,
    *,
    guess: float = TIP_GUESS,
) -> HostBox:
    """由 :func:`place_tooltip` 的结果算宿主 Stack 的矩形与对齐。

    卡片高度由内容决定，而 Stack 的定位子控件必须给显式高度；所以卡片挂在
    一个铺满视口的宿主 Stack 里按对齐落位，贴锚点的那条边钉死，卡片实际
    多高都不会顶到目标，箭头也永远落在正确的边上。
    """
    top = 0.0
    width = box.width
    height = page_h
    if box.side == "center":
        left = 0.0
        width = page_w
        alignment = "center"
    elif box.side == "bottom":
        left = box.left
        top = box.top
        height = max(page_h - box.top, 1.0)
        alignment = "top_left"
    elif box.side == "top":
        left = box.left
        height = max(box.bottom, 1.0)
        alignment = "bottom_left"
    else:
        center = box.top + guess / 2
        height = page_h
        top = 2 * center - page_h
        left = box.left
        alignment = "center_left" if box.side == "right" else "center_right"
    return HostBox(left, top, max(width, 1.0), height, alignment)


def arrow_origin(box: TourBox, *, show: bool) -> tuple[float, float] | None:
    """箭头容器的左上角坐标；不画箭头（隐藏 / 居中 / 无箭头中心）时返回 ``None``。"""
    if not show or box.side == "center" or box.arrow is None:
        return None
    half = ARROW_SIZE / 2
    if box.side in ("top", "bottom"):
        x = box.arrow
        y = box.top if box.side == "bottom" else box.bottom
    else:
        x = box.left if box.side == "right" else box.right
        y = box.arrow
    return x - half, y - half


def fit_tooltip_width(
    requested: float,
    page_w: float,
    margin: float = TOOLTIP_MARGIN,
) -> float:
    """把请求宽度收敛到页面可用宽（左右各留 ``margin``），最窄 1px。"""
    usable = page_w - margin * 2
    if usable <= 0:
        return requested
    return max(min(requested, usable), 1.0)


def clamp_step(index: int, count: int) -> int:
    """把步骤下标夹进 ``[0, count - 1]``；没有步骤时返回 ``-1``。"""
    if count <= 0:
        return -1
    return min(max(int(index), 0), count - 1)

