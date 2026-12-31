"""高级标签页的纯逻辑内核：尺寸常量、数据模型、顺序 / 布局 / 关闭 / 滚动。

这一层不碰控件树，也不读 Flet 上下文；输入只有标签键、宽度与布尔状态，
输出是确定的列表 / 坐标 / 布尔表，是 ``advanced_tabs.py``（状态机）与
``_advanced_tabs_view.py``（视图）共同的底座。同一份数据在文档示例、单测、
组件里永远得到同一个结果，Agent 也可以直接 import 这几个函数复算。

四条不变量（改组件行为前先读）：

1. **固定区永远在最左**。``canonical_order`` 把 pin 过的键提到前面、其余保持
   原相对顺序；所有结构变更（拖拽、固定 / 取消固定、关闭）之后都要经过它。
2. **两个区物理隔离**。``move_tab`` 只在源与目标同属一个区时移动；跨区拖拽
   原样返回，组件侧同时用不同的 Draggable / DragTarget ``group`` 兜底。
3. **固定标签不能拖出、普通标签不能拖进**；取消固定落在普通区最前（紧贴固定区），
   固定则落在固定区末尾 —— 两个动作都不会打乱另一区的相对顺序。
4. **关闭当前激活标签后先右后左**。``active_after_removal`` 先看原激活键还在不在；
   不在了就在剩余列表里取原下标的位置（即右邻），超出末尾则夹到最后一个（左邻）。

三件套分工：本模块（纯逻辑）→ ``_advanced_tabs_view.py``（视图）→
``_advanced_tabs_spec.py``（SPEC）；公开模块 ``advanced_tabs.py`` 持有状态机并
统一 re-export 公开名字。
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

import flet as ft

from ui.core.tokens import ICON_SIZE

__all__ = [
    "DEFAULT_CONTENT_HEIGHT",
    "LayoutResult",
    "MenuState",
    "TabItem",
    "TabMenuItem",
    "active_after_removal",
    "button_height",
    "canonical_order",
    "clamp_menu_position",
    "clamp_scroll",
    "close_box_size",
    "close_candidates",
    "divider_height",
    "drop_side",
    "item_width",
    "layout_positions",
    "menu_state",
    "move_tab",
    "reposition_for_pin",
    "reveal_scroll",
    "strip_height",
]


# ---------------------------------------------------------------------------
# 尺寸（全部走 2px / 4px 步进，改一处即可整体调密度）
# ---------------------------------------------------------------------------
TAB_HEIGHT = 36  # 标签本体高度（36 + 1px 底边线；比旧 44 更贴 32px 工具栏）
TAB_WIDTH = 180  # 普通标签固定宽度
PINNED_WIDTH = 36  # 固定标签（仅图标）宽度，与标签同高形成正方形
PINNED_CLOSABLE_WIDTH = 60  # 固定标签开启关闭按钮时让出 × 的位置
TAB_GAP = 2  # 同区相邻标签间距
ZONE_GAP = 12  # 固定区与普通区之间（含 1px 分隔线）
EDGE_PAD = 4  # 滚动内容左右留白
TAB_PAD_X = 12  # 普通标签左右内边距（4px 网格）
GAP = 6  # 标签内元素间距
NEW_BUTTON_WIDTH = 28  # 「+」按钮宽
BUTTON_HEIGHT = 28  # 箭头与「+」的命中高度
ARROW_WIDTH = 28  # 滚动箭头宽
SCROLL_STEP = 160  # 点一次箭头滚动的距离
DIVIDER_HEIGHT = 20  # 区域分隔线高度（在 36 高标签栏里居中）
SMALL_ICON = ICON_SIZE["sm"]  # 关闭 × 图标 14
BUTTON_ICON = ICON_SIZE["md"]  # 箭头 / 新建图标 16
TAB_ICON = ICON_SIZE["md"]  # 标签前导图标 16
PINNED_ICON = ICON_SIZE["lg"]  # 固定标签图标 18
CLOSE_BUTTON = 24  # 关闭 / 静音小按钮命中盒
UNREAD_DOT = 8  # 未读圆点直径
LOADING_SIZE = 14  # 标签内加载圈直径
MENU_WIDTH = 212  # 右键菜单宽
MENU_ITEM_HEIGHT = 32  # 右键菜单行高
MENU_PAD = 4  # 右键菜单上下内边距
MENU_SEP_HEIGHT = 8  # 右键菜单分隔线占位
MENU_MARGIN = 8  # 菜单距视口边缘的最小距离
MENU_HEIGHT = 2 * MENU_PAD + 5 * MENU_ITEM_HEIGHT + MENU_SEP_HEIGHT

#: 内容区默认高度：卡片里请显式给小值（与原生 TabBarView 的约定一致）。
DEFAULT_CONTENT_HEIGHT = 180

#: 菜单五项动作，顺序即菜单顺序。
_ACTIONS = ("close", "close_others", "close_right", "close_left", "pin")


# ---------------------------------------------------------------------------
# 数据
# ---------------------------------------------------------------------------
@dataclass
class TabItem:
    """一个标签。

    Args:
        title: 标签标题；固定态只显示图标，标题作为 tooltip。
        key: 稳定标识，回调与 :meth:`AdvancedTabs.set_tabs` 用它定位标签。
            留空会按位置生成 ``tab-0`` 这类键（显式 key 更推荐）。
        content: 这个标签要显示的内容控件。切走只隐藏、不销毁。
        icon: 前缀图标；固定标签收缩后只剩它（没有则用通用标签图标）。
        prefix: 自定义前缀控件插槽（给了就替代 ``icon`` 的显示）。
        suffix_icon: 标题后的后缀图标。
        suffix: 自定义后缀控件插槽（徽标、状态片都塞这里）。
        pinned: 是否固定在左侧固定区。固定标签只在固定区内排序，不可拖出。
        closable: 是否显示关闭按钮；``None`` 跟随全局：普通标签显示，固定标签
            由 ``AdvancedTabs.pinned_closable`` 决定。
        is_loading: 标题前显示旋转加载圈（页面加载场景）。
        is_unread: 标题右侧显示未读圆点。
        unread_color: 未读圆点颜色，默认主色。
        is_muted: 静音状态；配合 ``audible`` 显示喇叭 / 静音图标。
        audible: 是否显示声音图标（表示这个标签正在发声）。点图标可切换静音。
        tooltip: 悬停提示；固定的标签没给时自动取 ``title``。
        data: 业务载荷，组件原样不碰。
        width: 这个标签的宽度覆盖（``None`` 跟随 ``tab_width`` / 固定区规则）。
            给个别标题更长的标签加宽用 —— 例如「左 ⟷ 右」双文件名，同一栏里
            普通标签 180、它 260，拖拽指示线与溢出布局照常按各自宽度算。
    """

    title: str
    key: str = ""
    content: ft.Control | None = None
    icon: ft.IconData | None = None
    prefix: ft.Control | None = None
    suffix_icon: ft.IconData | None = None
    suffix: ft.Control | None = None
    pinned: bool = False
    closable: bool | None = None
    is_loading: bool = False
    is_unread: bool = False
    unread_color: ft.ColorValue | None = None
    is_muted: bool = False
    audible: bool = False
    tooltip: str = ""
    data: Any = None
    width: float | None = None


@dataclass
class TabMenuItem:
    """自定义右键菜单里的一项（配合 :attr:`AdvancedTabs.menu_items`）。

    Args:
        label: 菜单文字。
        on_click: 点击回调（菜单先收起，再执行）。
        icon: 左侧图标；``None`` 时该项不占图标位（文字左对齐）。
        disabled: 置灰不可点。

    ``menu_items`` 返回的序列里放 ``None`` 表示一条分隔线；首尾与连续的分隔线
    按原样保留，由调用方自己整理菜单结构。
    """

    label: str
    on_click: Callable[[], None] | None = None
    icon: ft.IconData | None = None
    disabled: bool = False


def _clamp_index(index: int, count: int) -> int:
    """把下标夹进 ``[0, count - 1]``；空列表返回 ``-1``。"""
    if count <= 0:
        return -1
    return max(0, min(int(index), count - 1))


def _normalize_items(raw: Sequence[TabItem]) -> list[TabItem]:
    """复制输入、补全空 key、校验唯一性，并把固定项提到最左。"""
    items = list(raw)
    explicit = {item.key for item in items if item.key}
    seen: set[str] = set()
    out: list[TabItem] = []
    for index, item in enumerate(items):
        if not isinstance(item, TabItem):
            raise TypeError(f"tabs 只能包含 TabItem，收到 {type(item).__name__}")
        key = item.key
        if not key:
            suffix = 0
            key = f"tab-{index}"
            while key in seen or key in explicit:
                suffix += 1
                key = f"tab-{index}-{suffix}"
        elif key in seen:
            raise ValueError(f"标签 key 重复：{key!r}")
        seen.add(key)
        out.append(replace(item, key=key))
    pins = {item.key for item in out if item.pinned}
    by_key = {item.key: item for item in out}
    return [by_key[key] for key in canonical_order(list(by_key), pins)]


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

# ---------------------------------------------------------------------------
# 紧凑密度下的派生尺寸（标签高变化时命中盒同步收）
# ---------------------------------------------------------------------------
def strip_height(tab_height: int) -> int:
    """标签栏总高 = 标签本体高 + 1px 底边线（边线外挂，不占标签高度）。"""
    return tab_height + 1


def button_height(tab_height: int) -> int:
    """箭头 / 「+」的命中高度：常规 36；紧凑密度下跟着标签高度收。"""
    return min(BUTTON_HEIGHT, max(8, tab_height - 4))


def close_box_size(tab_height: int) -> int:
    """关闭 / 静音小按钮的命中盒：常规 24；紧凑密度下跟着标签高度收。"""
    return min(CLOSE_BUTTON, max(12, tab_height - 8))


def divider_height(tab_height: int) -> int:
    """固定区 / 普通区之间分隔线的高度：常规 24；紧凑密度下跟着收。"""
    return min(DIVIDER_HEIGHT, max(8, tab_height - 8))
