"""高级标签页的纯逻辑内核：顺序、区域、布局、关闭与滚动。

这一层不碰控件树，也不读 Flet 上下文；输入只有标签键、宽度与布尔状态，
输出是确定的列表 / 坐标 / 布尔表。所以同一份数据在文档示例、单测、组件
里永远得到同一个结果，Agent 也可以直接 import 这几个函数复算。

四条不变量（改组件行为前先读）：

1. **固定区永远在最左**。``canonical_order`` 把 pin 过的键提到前面、其余保持
   原相对顺序；所有结构变更（拖拽、固定 / 取消固定、关闭）之后都要经过它。
2. **两个区物理隔离**。``move_tab`` 只在源与目标同属一个区时移动；跨区拖拽
   原样返回，组件侧同时用不同的 Draggable / DragTarget ``group`` 兜底。
3. **固定标签不能拖出、普通标签不能拖进**；取消固定落在普通区最前（紧贴固定区），
   固定则落在固定区末尾 —— 两个动作都不会打乱另一区的相对顺序。
4. **关闭当前激活标签后先右后左**。``active_after_removal`` 先看原激活键还在不在；
   不在了就在剩余列表里取原下标的位置（即右邻），超出末尾则夹到最后一个（左邻）。
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

__all__ = [
    "LayoutResult",
    "MenuState",
    "active_after_removal",
    "canonical_order",
    "clamp_menu_position",
    "clamp_scroll",
    "close_candidates",
    "drop_side",
    "item_width",
    "layout_positions",
    "menu_state",
    "move_tab",
    "reposition_for_pin",
    "reveal_scroll",
]

CLOSE_MODES: tuple[str, ...] = ("current", "others", "right", "left")


# ---------------------------------------------------------------------------
# 顺序与区域
# ---------------------------------------------------------------------------
def canonical_order(keys: Sequence[str], pinned: Collection[str]) -> list[str]:
    """固定标签排到最左，两个区各自保持给定顺序。"""
    pins = [k for k in keys if k in pinned]
    normals = [k for k in keys if k not in pinned]
    return [*pins, *normals]


def move_tab(
    keys: Sequence[str],
    source: str,
    target: str,
    side: str,
    pinned: Collection[str],
) -> list[str]:
    """把 ``source`` 拖到 ``target`` 的 ``before`` / ``after``。

    跨区或源 = 目标时返回原顺序副本（不报错：拖拽事件在边界上可能抖动）。
    """
    order = list(keys)
    if source == target or source not in order or target not in order:
        return order
    if (source in pinned) != (target in pinned):
        return order
    if side not in ("before", "after"):
        return order
    rest = [k for k in order if k != source]
    index = rest.index(target)
    if side == "after":
        index += 1
    rest.insert(index, source)
    return rest


def reposition_for_pin(
    keys: Sequence[str],
    key: str,
    pin: bool,
    pinned: Collection[str],
) -> list[str]:
    """切换固定状态后的新顺序。

    ``pinned`` 是变更**前**的固定集合。固定时放到固定区末尾；取消固定时放到
    普通区最前（紧贴固定区）—— 这两个落点最符合「刚固定 / 刚放开」的预期，
    也不会打乱同区其它标签的相对顺序。
    """
    order = list(keys)
    if key not in order:
        return order
    rest = [k for k in order if k != key]
    rest_pinned = {k for k in rest if k in pinned}
    # 固定插到固定区末尾；取消固定插到普通区最前 —— 两件事都是「固定键的个数」。
    index = sum(1 for k in rest if k in rest_pinned)
    rest.insert(index, key)
    return rest


# ---------------------------------------------------------------------------
# 关闭
# ---------------------------------------------------------------------------
def close_candidates(
    keys: Sequence[str],
    index: int,
    mode: str,
    closable: Collection[str],
) -> list[str]:
    """某种关闭动作要关哪些键（按原顺序，跳过不可关闭的标签）。"""
    order = list(keys)
    if index < 0 or index >= len(order):
        return []
    current = order[index]
    if mode == "current":
        return [current] if current in closable else []
    if mode == "others":
        return [k for i, k in enumerate(order) if i != index and k in closable]
    if mode == "right":
        return [k for k in order[index + 1 :] if k in closable]
    if mode == "left":
        return [k for k in order[:index] if k in closable]
    return []


def active_after_removal(
    remaining: Sequence[str],
    active_key: str | None,
    fallback_index: int,
) -> int:
    """删除若干标签后的激活下标；空列表返回 ``-1``。

    原激活标签还在就跟着它走（下标可能左移）；被关掉了就取原下标位置的右邻，
    没有右邻则夹到剩余列表末尾（即左邻）。
    """
    if not remaining:
        return -1
    if active_key is not None and active_key in remaining:
        return list(remaining).index(active_key)
    return max(0, min(int(fallback_index), len(remaining) - 1))


@dataclass(frozen=True, slots=True)
class MenuState:
    """右键菜单五项是否禁用（``True`` = 置灰不可点）。"""

    close: bool
    close_others: bool
    close_right: bool
    close_left: bool
    pin: bool = False


def menu_state(
    keys: Sequence[str],
    index: int,
    closable: Collection[str],
) -> MenuState:
    """按当前标签下标推导菜单禁用态。"""
    order = list(keys)
    count = len(order)
    if index < 0 or index >= count:
        return MenuState(True, True, True, True, False)
    key = order[index]
    others = any(k in closable for i, k in enumerate(order) if i != index)
    return MenuState(
        close=key not in closable,
        close_others=(count <= 1) or not others,
        close_right=index >= count - 1,
        close_left=index <= 0,
    )


# ---------------------------------------------------------------------------
# 尺寸与布局
# ---------------------------------------------------------------------------
def item_width(
    *,
    pinned: bool,
    closable: bool,
    tab_width: float,
    pinned_width: float,
    pinned_closable_width: float,
) -> float:
    """单个标签的固定宽度：固定标签窄，开启关闭按钮时让出一点给 ``×``。"""
    if not pinned:
        return float(tab_width)
    return float(pinned_closable_width if closable else pinned_width)


@dataclass(frozen=True, slots=True)
class LayoutResult:
    """横向布局结果：每个键的左边距、内容总宽、区域分隔线横坐标。"""

    positions: dict[str, float] = field(default_factory=dict)
    total_width: float = 0.0
    divider_x: float | None = None


def layout_positions(
    keys: Sequence[str],
    widths: Mapping[str, float],
    pinned: Collection[str],
    *,
    gap: float,
    zone_gap: float,
    pad: float,
) -> LayoutResult:
    """按固定宽度从左到右排布；固定区与普通区之间留 ``zone_gap`` 放分隔线。

    ``positions`` 是相对滚动内容原点的坐标（不含滚动偏移）。空列表返回
    总宽 0 与空表，调用方不必特判。
    """
    order = canonical_order(keys, pinned)
    if not order:
        return LayoutResult()
    pins = [k for k in order if k in pinned]
    normals = [k for k in order if k not in pinned]
    positions: dict[str, float] = {}
    x = float(pad)

    for i, key in enumerate(pins):
        positions[key] = x
        x += float(widths.get(key, 0.0))
        if i < len(pins) - 1:
            x += float(gap)

    divider: float | None = None
    if pins and normals:
        divider = x + float(zone_gap) / 2 - 0.5
        x += float(zone_gap)

    for i, key in enumerate(normals):
        positions[key] = x
        x += float(widths.get(key, 0.0))
        if i < len(normals) - 1:
            x += float(gap)

    return LayoutResult(
        positions=positions,
        total_width=x + float(pad),
        divider_x=divider,
    )


def drop_side(
    offset_x: float,
    target_width: float,
    source_width: float | None = None,
) -> str:
    """拖拽落点：被拖标签的中心越过目标中心之后插到后面，否则插到前面。

    Flet 的 ``DragTargetEvent.local_position`` 是**被拖控件反馈**相对目标
    左上角的偏移（不是指针相对目标左上角）：反馈跟着指针但保留抓取点偏移，
    所以用「中心对中心」比较才与用户直觉一致，也不受从标签哪里起手的影响。

    ``source_width`` 默认等于 ``target_width``（同区普通标签同宽；固定区开启
    逐项关闭按钮时可能 40 与 64 混排，需要显式传源宽）。
    """
    tw = float(target_width)
    sw = tw if source_width is None else float(source_width)
    if tw <= 0:
        return "before"
    return "before" if float(offset_x) < (tw - sw) / 2 else "after"


# ---------------------------------------------------------------------------
# 滚动
# ---------------------------------------------------------------------------
def clamp_scroll(value: float, total: float, viewport: float) -> float:
    """把滚动偏移夹进 ``[0, max(0, total - viewport)]``。"""
    viewport = float(viewport)
    if viewport <= 0:
        return 0.0
    max_scroll = max(0.0, float(total) - viewport)
    return min(max(0.0, float(value)), max_scroll)


def reveal_scroll(
    x: float,
    width: float,
    scroll: float,
    viewport: float,
    total: float,
) -> float:
    """让 ``[x, x + width]`` 完整露出来，返回夹好的新滚动偏移。"""
    if viewport <= 0:
        return 0.0
    value = float(scroll)
    left = float(x)
    right = float(x) + float(width)
    if left < value:
        value = left
    elif right > value + viewport:
        value = right - viewport
    return clamp_scroll(value, total, viewport)


def clamp_menu_position(
    x: float,
    y: float,
    page_width: float,
    page_height: float,
    menu_width: float,
    menu_height: float,
    margin: float,
) -> tuple[float, float]:
    """把右键菜单夹进视口：右侧 / 下方放不下时向回缩，但不越过 ``margin``。

    ``page_width`` / ``page_height`` 未知（0 或负数）时原样返回 —— 首帧拿不到
    窗口尺寸时宁可贴着鼠标，也不要弹到左上角。
    """
    out_x, out_y = float(x), float(y)
    if page_width > 0:
        max_x = max(float(margin), float(page_width) - float(menu_width) - margin)
        out_x = min(max(out_x, float(margin)), max_x)
    if page_height > 0:
        max_y = max(float(margin), float(page_height) - float(menu_height) - margin)
        out_y = min(max(out_y, float(margin)), max_y)
    return out_x, out_y
