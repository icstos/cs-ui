"""高级标签页 (AdvancedTabs) —— 浏览器式标签栏 + 内容切换容器。

原生 ``Tabs`` 只回答「几组内容切换」；浏览器标签栏还多了另一类日常动作：
拖拽排序、固定、关闭、右键菜单、新建、溢出滚动，以及加载 / 未读 / 静音这些
逐标签状态。本组件用「自定义标签栏 TabStrip + 内容切换容器」重做这套体验，
仍然保持一行构造的声明式用法：

.. code-block:: python

    tabs = AdvancedTabs(
        tabs=[
            TabItem("首页", key="home", icon=ft.Icons.HOME_OUTLINED, pinned=True),
            TabItem("概览", key="overview", content=overview_view),
            TabItem("日志", key="logs", content=log_view, is_unread=True),
        ],
        selected_index=1,
        content_height=180,
        on_change=lambda index: ...,
        on_reorder=lambda keys: ...,
        on_close=lambda item, index: False,   # 返回 False 拦截关闭
        on_new_tab=lambda: tabs.add_tab(TabItem("新标签", content=...)),
    )
    Column([tabs.ui()])

六条设计取舍（改交互前先读）
----------------------------
1. **拖拽用 Flet 原生 ``Draggable`` / ``DragTarget``，固定区与普通区用不同的
   ``group`` 物理隔开**。跨区拖动连 drop 事件都不会触发，不靠回调里猜；同一
   区域内按「被拖标签中心越过目标中心」决定插到前面还是后面（Flet 的
   DragTarget 事件给的是拖拽反馈左上角的偏移），指示线是一根 3px 主色竖线。
   拖拽反馈是半透明标签预览，原位置留下淡色占位框。多个实例传入相同的
   ``drag_group`` 时共享拖拽组，标签可以拖到另一个实例中（落点回调
   ``on_tab_drop(key, index)``，空白区 = 末尾）。
2. **标签宽度固定**（默认 180，固定标签 36；开启固定标签关闭按钮时 60）。
   浏览器标签本来就是定宽 + 省略号，定宽让插入指示线、溢出判断、位置动画和
   纯逻辑单测都成为确定值，不用首帧去量每个标签的固有宽度。标题过长时省略并
   保留完整 tooltip（固定标签始终悬停显示完整标题）。
3. **位置切换与滚动有过渡**：每个标签挂在 ``Stack`` 的绝对坐标上，改顺序 /
   点箭头 / 滚轮只改 ``left``，由 ``animate_position`` 补间；滚动偏移夹在
   ``[0, 总宽 - 视口宽]``，箭头只在溢出时出现，左右到端点置灰。
4. **状态由组件持有，回调只做通知**。关闭、重排、固定、静音先改内部列表再触发
   回调；``on_close`` 返回 ``False`` 时该标签不删。需要从外部替换整批标签时用
   :meth:`AdvancedTabs.set_tabs` / :meth:`add_tab` / :meth:`update_tab`，而不是
   直接改传入的 TabItem（内部持有的是副本）。
5. **右键菜单走页面浮层**（``ui.core.float_layer``），五项固定动作按规格禁用：
   仅 1 个标签时「关闭其他」置灰，最后一个标签「关闭右侧」置灰，第一个标签
   「关闭左侧」置灰；点击外部收起，点击菜单项先收起再执行。菜单底色用
   ``SURFACE_CONTAINER_LOWEST`` + 发丝描边 + 3 档阴影，文字 ON_SURFACE，
   明暗与主色自动跟随。
6. **内容面板全部挂载、只切换可见性**。切走再切回，输入框里已填的值还在，
   不会因为重渲染丢掉页面状态；高度由 ``content_height`` 显式给出（与原生
   TabBarView 一样，组件不替调用方猜高度）。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any
from uuid import uuid4

import flet as ft

from ui.core.doc import Api, Example, Spec, info, run, tip, warn
from ui.core.events import truthy
from ui.core.float_layer import use_float_layer
from ui.core.i18n import use_t
from ui.core.tokens import (
    DURATION,
    FONT_SIZE,
    ICON_SIZE,
    RADIUS,
    SPACE,
    accent_soft,
    disabled_layer,
    elevation,
    selected_layer,
    state_layer,
)
from ui.layout._tab_logic import (
    LayoutResult,
    active_after_removal,
    canonical_order,
    clamp_menu_position,
    clamp_scroll,
    close_candidates,
    drop_side,
    item_width,
    layout_positions,
    menu_state,
    move_tab,
    reposition_for_pin,
    reveal_scroll,
)

__all__ = ["AdvancedTabs", "TabItem"]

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

ANIM_POSITION = ft.Animation(DURATION["normal"], ft.AnimationCurve.EASE_OUT)
ANIM_COLOR = ft.Animation(DURATION["fast"], ft.AnimationCurve.EASE_OUT)
TOP_ROUND = ft.BorderRadius(
    top_left=RADIUS["lg"],
    top_right=RADIUS["lg"],
    bottom_left=0,
    bottom_right=0,
)

# 热路径上反复出现的值对象（每个标签 / 每次重绘都用同一份）。
_FACE_BORDER_ACTIVE = ft.Border.only(bottom=ft.BorderSide(2, ft.Colors.PRIMARY))
_FACE_BORDER_IDLE = ft.Border.only(bottom=ft.BorderSide(2, ft.Colors.TRANSPARENT))
_MARKER_RADIUS = ft.BorderRadius.all(RADIUS["sm"])
_TAB_PADDING = ft.Padding.symmetric(horizontal=TAB_PAD_X)
_PINNED_PADDING = ft.Padding.symmetric(horizontal=8)
_PINNED_PADDING_NONE = ft.Padding.all(0)
_PLACEHOLDER_BORDER = ft.Border.all(1, ft.Colors.OUTLINE_VARIANT)
_FEEDBACK_BORDER = ft.Border.all(1, ft.Colors.PRIMARY)
_FEEDBACK_RADIUS = ft.BorderRadius.all(RADIUS["lg"])
_FEEDBACK_PAD = ft.Padding.symmetric(horizontal=TAB_PAD_X)
_UNREAD_RADIUS = ft.BorderRadius.all(RADIUS["full"])
_CONTENT_BORDER = ft.Border.all(1, ft.Colors.OUTLINE_VARIANT)
_CONTENT_RADIUS = ft.BorderRadius.all(RADIUS["lg"])
_STRIP_BORDER = ft.Border(bottom=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT))
_ACTIVE_BG = selected_layer("normal")
_HOVER_BG = state_layer("hover")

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


def _tab_token(key: str) -> str:
    return f"tab:{key}"


def _close_token(key: str) -> str:
    return f"close:{key}"


def _mute_token(key: str) -> str:
    return f"mute:{key}"


def _hovering(event: Any) -> bool:
    return truthy(getattr(event, "data", event))


# ---------------------------------------------------------------------------
# 组件
# ---------------------------------------------------------------------------
@ft.observable
@dataclass
class AdvancedTabs:
    """浏览器式高级标签页。

    Args:
        tabs: :class:`TabItem` 列表。组件持有副本；固定项自动排到最左。
        selected_index: 初始选中下标（按最终显示顺序，从 0 数）。
        content_height: 内容区高度，默认 180；卡片里请显式给具体值。
            **``None`` = 只画标签栏**（不渲染内容区）—— 内容在别处、由调用方
            按选中项自己排布的场合（如编辑器的标签栏：下方是整片编辑器）。
        tab_width: 普通标签固定宽度，默认 180。
        tab_height: 标签本体高度，默认 36；标签栏总高 = 本值 + 1px 底边线。
            紧凑界面（与应用其它顶栏同高）可显式给更小的值，例如 32：箭头 /
            「+」/ 关闭按钮的命中盒跟着收，图标与字号不变。
        pinned_width: 固定标签（仅图标）宽度，默认 40。
        pinned_closable: 固定标签是否默认显示关闭按钮，默认 False。
        content_padding: 内容区内边距，默认 16。
        width: 组件宽度；默认跟随父容器。
        on_change: 选中下标变化回调，入参新下标（空列表为 -1）。
        on_reorder: 拖拽排序后回调，入参新的键顺序（固定区在前）。
        on_close: 关闭前回调 ``(item, index)``；返回 ``False`` 阻止关闭。
        on_new_tab: 点击「+」或双击标签栏空白处回调；为 ``None`` 时不画「+」。
        on_pin_change: 固定状态变化回调 ``(item, pinned)``。
        on_mute_change: 静音状态变化回调 ``(item, muted)``。
        menu_items: 自定义右键菜单：``(item, index) -> [TabMenuItem | None, ...]``
            （``None`` 项 = 分隔线）。给了就**整份替换**内置五项（关闭当前 /
            其他 / 右侧 / 左侧 / 固定），由调用方全权决定菜单内容与顺序；为
            ``None`` 时用内置菜单。菜单在每次打开时现调，产物只用于这一次弹出。
        drag_group: 跨实例共享拖拽组键；``None`` 时各实例独立（不能在实例间
            拖放）。多个 ``AdvancedTabs`` 传相同值后，标签可拖入另一实例——
            落在某个标签上按中心对中心决定前后，落在空白区追加到末尾，统一经
            ``on_tab_drop(key, index)`` 回调通知；同实例内部排序仍走
            ``on_reorder``。固定区与普通区仍各自隔离，固定标签不能被拖入普通区。
        on_tab_drop: 外部标签拖入本实例的回调 ``(key, index)``：``key`` 为被拖
            标签键，``index`` 为本实例显示顺序里的插入位置（0..len）。仅在设置
            了 ``drag_group`` 时生效；外部标签的移出与落库由调用方完成。
    """

    tabs: Sequence[TabItem] = field(default_factory=list)
    selected_index: int = 0
    content_height: int | None = DEFAULT_CONTENT_HEIGHT
    tab_width: int = TAB_WIDTH
    tab_height: int = TAB_HEIGHT
    pinned_width: int = PINNED_WIDTH
    pinned_closable: bool = False
    content_padding: int = SPACE["4"]
    width: int | float | None = None
    on_change: Callable[[int], None] | None = None
    on_reorder: Callable[[list[str]], None] | None = None
    drag_group: str | None = None
    on_tab_drop: Callable[[str, int], None] | None = None
    on_close: Callable[[TabItem, int], bool | None] | None = None
    on_new_tab: Callable[[], None] | None = None
    on_pin_change: Callable[[TabItem, bool], None] | None = None
    on_mute_change: Callable[[TabItem, bool], None] | None = None
    menu_items: (
        Callable[[TabItem, int], Sequence["TabMenuItem | None"]] | None
    ) = None

    # ---- 运行期状态（下划线字段不会自动 notify，改完统一 notify 一次）------
    _uid: str = field(default_factory=lambda: uuid4().hex, init=False, repr=False)
    _items: list[TabItem] = field(default_factory=list, init=False, repr=False)
    _active: int = field(default=-1, init=False, repr=False)
    _hover: str | None = field(default=None, init=False, repr=False)
    _dragging_key: str | None = field(default=None, init=False, repr=False)
    _drop_key: str | None = field(default=None, init=False, repr=False)
    _drop_side: str | None = field(default=None, init=False, repr=False)
    _drop_blank: bool = field(default=False, init=False, repr=False)
    _scroll: float = field(default=0.0, init=False, repr=False)
    _viewport_w: float = field(default=0.0, init=False, repr=False)
    _menu_open: bool = field(default=False, init=False, repr=False)
    _menu_key: str | None = field(default=None, init=False, repr=False)
    _menu_x: float = field(default=0.0, init=False, repr=False)
    _menu_y: float = field(default=0.0, init=False, repr=False)

    def __post_init__(self) -> None:
        self._items = _normalize_items(self.tabs)
        self._active = _clamp_index(self.selected_index, len(self._items))

    # ==================================================================
    # 对外查询与操作
    # ==================================================================
    @property
    def items(self) -> list[TabItem]:
        """当前标签副本（按显示顺序：固定区在前）。"""
        return list(self._items)

    @property
    def active_index(self) -> int:
        """当前选中下标；没有标签时为 -1。"""
        return self._active

    @property
    def active_key(self) -> str | None:
        """当前选中标签的键；没有标签时为 ``None``。"""
        if 0 <= self._active < len(self._items):
            return self._items[self._active].key
        return None

    def set_tabs(
        self,
        tabs: Sequence[TabItem],
        *,
        selected_index: int | None = None,
    ) -> None:
        """整体替换标签列表（不触发 ``on_change`` / ``on_reorder``）。"""
        old_key = self.active_key
        old_active = self._active
        self._items = _normalize_items(tabs)
        if selected_index is not None:
            self._active = _clamp_index(selected_index, len(self._items))
        elif old_key is not None and self._index_of(old_key) >= 0:
            self._active = self._index_of(old_key)
        else:
            self._active = _clamp_index(old_active, len(self._items))
        self._scroll = clamp_scroll(
            self._scroll, self._layout().total_width, self._viewport_w
        )
        self.notify()

    def select(self, target: int | str) -> None:
        """选中某个标签（下标或 key）；已选中时不重复派发。"""
        index = self._resolve_index(target)
        if index < 0 or index == self._active:
            return
        self._active = index
        self._ensure_visible(self._items[index].key)
        self.notify()
        if self.on_change is not None:
            self.on_change(index)

    def add_tab(self, tab: TabItem, *, select: bool = True) -> TabItem:
        """追加一个标签：固定项进固定区末尾，普通项进普通区末尾。

        默认选中新标签并把它滚进视口。返回内部保存的副本（已补全 key）。
        """
        if not isinstance(tab, TabItem):
            raise TypeError(f"add_tab 只接受 TabItem，收到 {type(tab).__name__}")
        key = tab.key or self._fresh_key()
        if self._index_of(key) >= 0:
            raise ValueError(f"标签 key 重复：{key!r}")
        item = replace(tab, key=key)
        old_active = self._active
        old_key = self.active_key
        if item.pinned:
            insert_at = sum(1 for it in self._items if it.pinned)
            self._items.insert(insert_at, item)
        else:
            self._items.append(item)
        if select or self._active < 0:
            self._active = self._index_of(key)
            self._ensure_visible(key)
        elif old_key is not None:
            self._active = self._index_of(old_key)
        self._scroll = clamp_scroll(
            self._scroll, self._layout().total_width, self._viewport_w
        )
        self.notify()
        if self._active != old_active and self.on_change is not None:
            self.on_change(self._active)
        return item

    def update_tab(self, item_key: str, **changes: Any) -> bool:
        """改某个标签的字段（如 ``is_loading`` / ``is_muted`` / ``title``）。"""
        index = self._index_of(item_key)
        if index < 0:
            return False
        if "key" in changes and changes["key"] not in ("", item_key):
            raise ValueError("update_tab 不能修改 key")
        changes.pop("key", None)
        self._items[index] = replace(self._items[index], **changes)
        self.notify()
        return True

    def close_tab(self, target: int | str) -> bool:
        """关闭单个标签（遵循 closable 与 ``on_close`` 的否决）。"""
        index = self._resolve_index(target)
        if index < 0:
            return False
        key = self._items[index].key
        candidates = close_candidates(
            self._keys(), index, "current", self._closable_keys()
        )
        if not candidates:
            return False
        return key in self._close_keys(candidates)

    def reorder(self, source: str, target: str, side: str) -> bool:
        """把 ``source`` 移到 ``target`` 的 ``before`` / ``after``（同区才生效）。"""
        keys = self._keys()
        new_keys = move_tab(keys, source, target, side, self._pinned_set())
        self._dragging_key = None
        self._drop_key = None
        self._drop_side = None
        if new_keys == keys:
            self.notify()
            return False
        old_active = self._active
        old_key = self.active_key
        by_key = {item.key: item for item in self._items}
        self._items = [by_key[key] for key in new_keys]
        self._active = active_after_removal(new_keys, old_key, old_active)
        self._scroll = clamp_scroll(
            self._scroll, self._layout().total_width, self._viewport_w
        )
        if 0 <= self._active < len(self._items):
            self._ensure_visible(new_keys[self._active])
        self.notify()
        if self.on_reorder is not None:
            self.on_reorder(list(new_keys))
        if self._active != old_active and self.on_change is not None:
            self.on_change(self._active)
        return True

    def toggle_pin(self, key: str) -> bool:
        """切换固定状态：固定进固定区末尾，取消固定进普通区最前。"""
        index = self._index_of(key)
        if index < 0:
            return False
        item = self._items[index]
        pinned_before = self._pinned_set()
        new_pin = not item.pinned
        new_keys = reposition_for_pin(self._keys(), key, new_pin, pinned_before)
        by_key = {it.key: it for it in self._items}
        by_key[key] = replace(item, pinned=new_pin)
        old_active = self._active
        old_key = self.active_key
        self._items = [by_key[k] for k in new_keys]
        self._active = active_after_removal(new_keys, old_key, old_active)
        self._scroll = clamp_scroll(
            self._scroll, self._layout().total_width, self._viewport_w
        )
        if 0 <= self._active < len(self._items):
            self._ensure_visible(new_keys[self._active])
        self.notify()
        new_item = by_key[key]
        if self.on_pin_change is not None:
            self.on_pin_change(replace(new_item), new_pin)
        if self._active != old_active and self.on_change is not None:
            self.on_change(self._active)
        return True

    def toggle_mute(self, key: str) -> bool | None:
        """切换静音状态并回调 ``on_mute_change(item, muted)``。"""
        index = self._index_of(key)
        if index < 0:
            return None
        item = self._items[index]
        muted = not item.is_muted
        updated = replace(item, is_muted=muted)
        self._items[index] = updated
        self.notify()
        if self.on_mute_change is not None:
            self.on_mute_change(replace(updated), muted)
        return muted

    # ==================================================================
    # 内部：索引 / 布局 / 滚动
    # ==================================================================
    def _keys(self) -> list[str]:
        return [item.key for item in self._items]

    def _index_of(self, key: str) -> int:
        for index, item in enumerate(self._items):
            if item.key == key:
                return index
        return -1

    def _resolve_index(self, target: int | str) -> int:
        if isinstance(target, str):
            return self._index_of(target)
        try:
            index = int(target)
        except (TypeError, ValueError):
            return -1
        if 0 <= index < len(self._items):
            return index
        return -1

    def _fresh_key(self) -> str:
        number = len(self._items) + 1
        while self._index_of(f"tab-{number}") >= 0:
            number += 1
        return f"tab-{number}"

    def _closable(self, item: TabItem) -> bool:
        if item.closable is not None:
            return bool(item.closable)
        if item.pinned:
            return bool(self.pinned_closable)
        return True

    def _closable_keys(self) -> set[str]:
        return {item.key for item in self._items if self._closable(item)}

    def _pinned_set(self) -> set[str]:
        return {item.key for item in self._items if item.pinned}

    def _width_of(self, item: TabItem) -> float:
        if item.width is not None:
            return float(item.width)
        return item_width(
            pinned=item.pinned,
            closable=self._closable(item),
            tab_width=self.tab_width,
            pinned_width=self.pinned_width,
            pinned_closable_width=PINNED_CLOSABLE_WIDTH
            + (self.pinned_width - PINNED_WIDTH),
        )

    @property
    def _strip_height(self) -> int:
        """标签栏总高 = 标签本体高 + 1px 底边线（边线外挂，不占标签高度）。"""
        return self.tab_height + 1

    @property
    def _button_height(self) -> int:
        """箭头 / 「+」的命中高度：常规 36；紧凑密度下跟着标签高度收。"""
        return min(BUTTON_HEIGHT, max(8, self.tab_height - 4))

    @property
    def _close_box(self) -> int:
        """关闭 / 静音小按钮的命中盒：常规 24；紧凑密度下跟着标签高度收。"""
        return min(CLOSE_BUTTON, max(12, self.tab_height - 8))

    @property
    def _divider_height(self) -> int:
        """固定区 / 普通区之间分隔线的高度：常规 24；紧凑密度下跟着收。"""
        return min(DIVIDER_HEIGHT, max(8, self.tab_height - 8))

    def _layout(self) -> LayoutResult:
        widths = {item.key: self._width_of(item) for item in self._items}
        return layout_positions(
            self._keys(),
            widths,
            self._pinned_set(),
            gap=TAB_GAP,
            zone_gap=ZONE_GAP,
            pad=EDGE_PAD,
        )

    def _ensure_visible(self, key: str) -> None:
        if self._viewport_w <= 0:
            return
        layout = self._layout()
        x = layout.positions.get(key)
        if x is None:
            return
        width = self._width_of(self._items[self._index_of(key)])
        self._scroll = reveal_scroll(
            x, width, self._scroll, self._viewport_w, layout.total_width
        )

    def _scroll_by(self, delta: float) -> None:
        total = self._layout().total_width
        new_scroll = clamp_scroll(self._scroll + delta, total, self._viewport_w)
        if abs(new_scroll - self._scroll) <= 0.01:
            return
        self._scroll = new_scroll
        self.notify()

    def _on_viewport_resize(self, e: ft.LayoutSizeChangeEvent) -> None:
        width = float(getattr(e, "width", 0.0) or 0.0)
        if width <= 0 or abs(width - self._viewport_w) <= 0.5:
            return
        self._viewport_w = width
        self._scroll = clamp_scroll(
            self._scroll, self._layout().total_width, self._viewport_w
        )
        self.notify()

    def _on_wheel(self, e: Any) -> None:
        delta = getattr(e, "scroll_delta", None)
        dx = float(getattr(delta, "x", 0.0) or 0.0)
        dy = float(getattr(delta, "y", 0.0) or 0.0)
        amount = dy if abs(dy) >= abs(dx) else dx
        if abs(amount) > 0:
            self._scroll_by(amount)

    # ==================================================================
    # 内部：悬停 / 选择 / 关闭
    # ==================================================================
    def _hover_event(self, token: str, e: Any) -> None:
        entering = _hovering(e)
        if entering:
            if self._hover == token:
                return
            self._hover = token
        else:
            if self._hover != token:
                return
            self._hover = None
        self.notify()

    def _select_click(self, key: str) -> None:
        self.select(key)

    def _close_click(self, key: str) -> None:
        self.close_tab(key)

    def _mute_click(self, key: str) -> None:
        self.toggle_mute(key)

    def _fire_new(self) -> None:
        if self.on_new_tab is not None:
            self.on_new_tab()

    def _close_keys(self, keys: Sequence[str]) -> list[str]:
        """按顺序关闭若干标签；``on_close`` 返回 ``False`` 的留下。"""
        old_active = self._active
        old_key = self.active_key
        closed: list[str] = []
        for key in keys:
            index = self._index_of(key)
            if index < 0:
                continue
            item = self._items[index]
            if self.on_close is not None:
                verdict = self.on_close(replace(item), index)
                if verdict is False:
                    continue
            del self._items[index]
            closed.append(key)
        if not closed:
            return []
        remaining = self._keys()
        self._active = active_after_removal(remaining, old_key, old_active)
        if old_key is not None and old_key in remaining:
            self._active = remaining.index(old_key)
        self._scroll = clamp_scroll(
            self._scroll, self._layout().total_width, self._viewport_w
        )
        if 0 <= self._active < len(self._items):
            self._ensure_visible(remaining[self._active])
        self.notify()
        if (
            self._active != old_active
            or (old_key is not None and old_key not in remaining)
        ) and self.on_change is not None:
            self.on_change(self._active)
        return closed

    # ==================================================================
    # 内部：拖拽
    # ==================================================================
    def _source_from_event(self, e: Any) -> str | None:
        source = getattr(e, "src", None)
        data = getattr(source, "data", None)
        if isinstance(data, str) and data:
            return data
        return self._dragging_key

    def _same_zone(self, source: str, target: str) -> bool:
        si, ti = self._index_of(source), self._index_of(target)
        if si < 0 or ti < 0:
            return False
        return self._items[si].pinned == self._items[ti].pinned

    def _is_external_source(self, source: str | None) -> bool:
        """是否为可接受的跨实例拖入源（共享 drag_group、不在本实例、有接收回调）。"""
        return (
            bool(source)
            and source != self._dragging_key
            and bool(self.drag_group)
            and self.on_tab_drop is not None
            and self._index_of(source) < 0
        )

    def _set_drop(self, key: str | None, side: str | None) -> None:
        if self._drop_key == key and self._drop_side == side:
            return
        self._drop_key = key
        self._drop_side = side
        if key is not None and self._drop_blank:
            self._drop_blank = False
        self.notify()

    def _set_drop_blank(self, active: bool) -> None:
        if self._drop_blank == active:
            return
        self._drop_blank = active
        if active and self._drop_key is not None:
            self._drop_key = None
            self._drop_side = None
        self.notify()

    def _clear_drag_state(self) -> bool:
        changed = (
            self._dragging_key is not None
            or self._drop_key is not None
            or self._drop_side is not None
            or self._drop_blank
        )
        self._dragging_key = None
        self._drop_key = None
        self._drop_side = None
        self._drop_blank = False
        return changed

    def _on_drag_start(self, key: str, _e: Any) -> None:
        self._dragging_key = key
        if self._drop_key is not None or self._drop_blank:
            self._drop_key = None
            self._drop_side = None
            self._drop_blank = False
            self.notify()

    def _on_drag_complete(self, _key: str, _e: Any) -> None:
        if self._clear_drag_state():
            self.notify()

    def _drop_side_for(self, key: str, source: str, e: Any) -> str:
        """由 DragTarget 事件推导插入侧：反馈左上角相对目标左上角的偏移。"""
        target_width = self._width_of(self._items[self._index_of(key)])
        source_index = self._index_of(source)
        source_width = (
            self._width_of(self._items[source_index])
            if source_index >= 0
            else float(self.tab_width)
        )
        position = getattr(e, "local_position", None)
        offset = float(getattr(position, "x", 0.0) or 0.0)
        return drop_side(offset, target_width, source_width)

    def _on_move(self, key: str, e: Any) -> None:
        source = self._source_from_event(e)
        if not source or source == key:
            self._set_drop(None, None)
            return
        if self._index_of(source) >= 0:
            if not self._same_zone(source, key):
                self._set_drop(None, None)
                return
        elif not self._is_external_source(source):
            self._set_drop(None, None)
            return
        self._set_drop(key, self._drop_side_for(key, source, e))

    def _on_leave(self, key: str, _e: Any) -> None:
        if self._drop_key == key:
            self._set_drop(None, None)

    def _on_accept(self, key: str, e: Any) -> None:
        source = self._source_from_event(e)
        if not source or source == key:
            if self._clear_drag_state():
                self.notify()
            return
        side = self._drop_side_for(key, source, e)
        if self._index_of(source) >= 0:
            if not self._same_zone(source, key):
                if self._clear_drag_state():
                    self.notify()
                return
            self.reorder(source, key, side)
            return
        if not self._is_external_source(source):
            if self._clear_drag_state():
                self.notify()
            return
        index = self._index_of(key) + (1 if side == "after" else 0)
        self._clear_drag_state()
        self.notify()
        cb = self.on_tab_drop
        if cb is not None:
            cb(source, index)

    # ---- 跨实例拖放：空白区（可拖入另一实例的标签栏空白处）----
    def _on_blank_move(self, e: Any) -> None:
        source = self._source_from_event(e)
        if not self._is_external_source(source):
            self._set_drop_blank(False)
            return
        self._set_drop_blank(True)

    def _on_blank_leave(self, _e: Any) -> None:
        self._set_drop_blank(False)

    def _on_blank_accept(self, e: Any) -> None:
        source = self._source_from_event(e)
        if not source:
            if self._clear_drag_state():
                self.notify()
            return
        local_index = self._index_of(source)
        if local_index >= 0:
            # 同实例标签拖到空白处：追加到同区末尾（等价于拖到最后一个同类标签之后）
            source_pinned = self._items[local_index].pinned
            same_zone = [it for it in self._items if it.pinned == source_pinned]
            if not same_zone or same_zone[-1].key == source:
                if self._clear_drag_state():
                    self.notify()
                return
            self.reorder(source, same_zone[-1].key, "after")
            return
        if not self._is_external_source(source):
            if self._clear_drag_state():
                self.notify()
            return
        index = len(self._items)
        self._clear_drag_state()
        self.notify()
        cb = self.on_tab_drop
        if cb is not None:
            cb(source, index)

    # ==================================================================
    # 内部：右键菜单
    # ==================================================================
    def _open_menu(self, key: str, e: Any) -> None:
        if self._index_of(key) < 0:
            return
        position = getattr(e, "global_position", None)
        self._menu_key = key
        self._menu_x = float(getattr(position, "x", 0.0) or 0.0)
        self._menu_y = float(getattr(position, "y", 0.0) or 0.0)
        self._menu_open = True
        self.notify()

    def _close_menu(self) -> None:
        if not self._menu_open and self._menu_key is None:
            return
        self._menu_open = False
        self._menu_key = None
        self.notify()

    def _menu_action(self, action: str) -> None:
        key = self._menu_key
        self._menu_open = False
        self._menu_key = None
        if key is None or action not in _ACTIONS:
            self.notify()
            return
        index = self._index_of(key)
        if index < 0:
            self.notify()
            return
        if action == "pin":
            self.toggle_pin(key)
            return
        mode = "current" if action == "close" else action.replace("close_", "")
        candidates = close_candidates(self._keys(), index, mode, self._closable_keys())
        closed = self._close_keys(candidates)
        if not closed:
            self.notify()

    def _menu_origin(
        self, page: ft.Page, height: float = MENU_HEIGHT
    ) -> tuple[float, float]:
        page_width = float(getattr(page, "width", 0) or 0)
        page_height = float(getattr(page, "height", 0) or 0)
        return clamp_menu_position(
            self._menu_x,
            self._menu_y,
            page_width,
            page_height,
            MENU_WIDTH,
            height,
            MENU_MARGIN,
        )

    # ==================================================================
    # 渲染：外壳 / 标签栏 / 内容
    # ==================================================================
    @ft.memo
    @ft.component
    def ui(self) -> ft.Control:
        """构建高级标签页。

        ``@ft.memo``：父组件重渲染（与标签无关的 App 状态变化）时 props 仍是
        同一个 ``self``，跳过整棵标签栏重建；组件状态变化走 observable →
        ``is_dirty`` → 照常重渲染（memo 只拦「父级重跑」这一条路径）。
        """
        tr = use_t()
        page = ft.context.page
        menu_show = bool(self._menu_open and self._menu_key is not None)
        menu_content: ft.Control = ft.Container()
        menu_height = MENU_HEIGHT
        if menu_show:
            menu_index = self._index_of(self._menu_key)
            if menu_index >= 0:
                # 菜单只在展开时才构建：右键菜单关闭是常态，收起着不该每帧重造。
                menu_content, menu_height = self._build_menu(menu_index, tr)
            else:
                menu_show = False
        menu_left, menu_top = (
            self._menu_origin(page, menu_height) if menu_show else (0.0, 0.0)
        )
        use_float_layer(
            page=page,
            visible=menu_show,
            left=menu_left,
            top=menu_top,
            content=menu_content,
            on_dismiss=self._close_menu,
            escape_dismiss=True,
        )
        if self.content_height is None:
            # 仅标签栏模式：不画内容区，也不套内容卡片的圆角外框 —— 内容归调用方。
            return self._build_strip(tr, width=self.width)
        return ft.Container(
            width=self.width,
            bgcolor=ft.Colors.SURFACE,
            border=_CONTENT_BORDER,
            border_radius=_CONTENT_RADIUS,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            content=ft.Column(
                spacing=0,
                tight=True,
                controls=[self._build_strip(tr), self._build_body(tr)],
            ),
        )

    def _build_strip(self, tr: Any, width: float | None = None) -> ft.Control:
        layout = self._layout()
        overflow = self._viewport_w > 0 and layout.total_width > self._viewport_w + 0.5
        max_scroll = max(0.0, layout.total_width - self._viewport_w)
        at_start = self._scroll <= 0.5
        at_end = self._scroll >= max_scroll - 0.5
        controls: list[ft.Control] = []
        if overflow:
            controls.append(self._arrow(-1, at_start, tr))
        controls.append(self._build_viewport(layout, tr))
        if overflow:
            controls.append(self._arrow(1, at_end, tr))
        if self.on_new_tab is not None:
            controls.append(self._new_button(tr))
        return ft.Container(
            width=width,
            # 栏高 = 标签本体高 + 1px 底边线：Container 的边框会占掉内容盒，
            # 多加这 1px，行内容才拿得到完整的 tab_height（标签底边与栏底线
            # 精确对齐、不溢出 1px）。
            height=self._strip_height,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=_STRIP_BORDER,
            content=ft.Row(
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=controls,
            ),
        )

    def _build_viewport(self, layout: Any, tr: Any) -> ft.Control:
        # 空白区的双击新建：没有 on_new_tab 时必须是普通 Container ——
        # Flet 的 GestureDetector 不允许所有事件都为空（会画一条红色错误条）。
        # 注意：跨实例拖放的 DragTarget 只能作为 Stack 子项（带定位字段）内部
        # 的填充控件 —— 直接把它包在 viewport 外层（expand=True）会让 Flutter
        # 下标签栏视口宽度塌成 0，整个标签栏的标签全部看不见（拆分模式标签消失）。
        def _blank_core() -> ft.Control:
            if self.on_new_tab is not None:
                return ft.GestureDetector(
                    expand=True,
                    on_double_tap=lambda _e: self._fire_new(),
                    content=ft.Container(expand=True, bgcolor=ft.Colors.TRANSPARENT),
                )
            return ft.Container(expand=True, bgcolor=ft.Colors.TRANSPARENT)

        if self.drag_group and self.on_tab_drop is not None:
            blank: ft.Control = ft.Container(
                left=0,
                top=0,
                right=0,
                bottom=0,
                content=ft.DragTarget(
                    expand=True,
                    group=self._zone_group(False),
                    on_move=self._on_blank_move,
                    on_leave=self._on_blank_leave,
                    on_accept=self._on_blank_accept,
                    content=_blank_core(),
                ),
            )
        elif self.on_new_tab is not None:
            blank = ft.GestureDetector(
                left=0,
                top=0,
                right=0,
                bottom=0,
                on_double_tap=lambda _e: self._fire_new(),
                content=ft.Container(bgcolor=ft.Colors.TRANSPARENT),
            )
        else:
            blank = ft.Container(
                left=0,
                top=0,
                right=0,
                bottom=0,
                bgcolor=ft.Colors.TRANSPARENT,
            )
        children: list[ft.Control] = [blank]
        if layout.divider_x is not None:
            divider_h = self._divider_height
            top = (self.tab_height - divider_h) // 2
            children.append(
                ft.Container(
                    left=layout.divider_x - self._scroll,
                    top=top,
                    width=1,
                    height=divider_h,
                    bgcolor=ft.Colors.OUTLINE_VARIANT,
                    animate_position=ANIM_POSITION,
                )
            )
        widths = {item.key: self._width_of(item) for item in self._items}
        for item in self._items:
            width = widths[item.key]
            children.append(
                ft.Container(
                    left=layout.positions[item.key] - self._scroll,
                    top=0,
                    width=width,
                    height=self.tab_height,
                    animate_position=ANIM_POSITION,
                    content=self._drag_zone(item, width, tr),
                )
            )
        return ft.Container(
            expand=True,
            height=self.tab_height,
            bgcolor=selected_layer("subtle") if self._drop_blank else None,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            on_size_change=self._on_viewport_resize,
            size_change_interval=0,
            content=ft.GestureDetector(
                on_scroll=self._on_wheel,
                content=ft.Stack(
                    height=self.tab_height,
                    clip_behavior=ft.ClipBehavior.HARD_EDGE,
                    controls=children,
                ),
            ),
        )

    def _zone_group(self, pinned: bool) -> str:
        key = self.drag_group if self.drag_group else self._uid
        return f"advanced-tabs-{key}-{'pinned' if pinned else 'normal'}"

    def _drag_zone(self, item: TabItem, width: float, tr: Any) -> ft.Control:
        group = self._zone_group(item.pinned)
        key = item.key
        return ft.DragTarget(
            group=group,
            on_accept=lambda e, k=key: self._on_accept(k, e),
            on_move=lambda e, k=key: self._on_move(k, e),
            on_leave=lambda e, k=key: self._on_leave(k, e),
            content=ft.Draggable(
                group=group,
                data=key,
                axis=ft.Axis.HORIZONTAL,
                affinity=ft.Axis.HORIZONTAL,
                max_simultaneous_drags=1,
                on_drag_start=lambda e, k=key: self._on_drag_start(k, e),
                on_drag_complete=lambda e, k=key: self._on_drag_complete(k, e),
                content_when_dragging=self._drag_placeholder(width),
                content_feedback=self._drag_feedback(item, width, tr),
                content=ft.GestureDetector(
                    on_tap=lambda e, k=key: self._select_click(k),
                    on_secondary_tap_down=lambda e, k=key: self._open_menu(k, e),
                    mouse_cursor=ft.MouseCursor.CLICK,
                    content=self._tab_stack(item, width, tr),
                ),
            ),
        )

    def _drag_placeholder(self, width: float) -> ft.Control:
        return ft.Container(
            width=width,
            height=self.tab_height,
            bgcolor=selected_layer("subtle"),
            border=_PLACEHOLDER_BORDER,
            border_radius=TOP_ROUND,
        )

    def _drag_feedback(self, item: TabItem, width: float, tr: Any) -> ft.Control:
        return ft.Container(
            width=width,
            height=self.tab_height,
            opacity=0.68,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
            border=_FEEDBACK_BORDER,
            border_radius=_FEEDBACK_RADIUS,
            padding=_FEEDBACK_PAD,
            shadow=elevation(3),
            alignment=ft.Alignment.CENTER_LEFT,
            content=self._preview_content(item, tr),
        )

    def _preview_content(self, item: TabItem, tr: Any) -> ft.Control:
        color = ft.Colors.ON_SURFACE
        if item.pinned:
            if item.is_loading:
                return ft.ProgressRing(
                    width=LOADING_SIZE,
                    height=LOADING_SIZE,
                    stroke_width=2,
                    color=ft.Colors.PRIMARY,
                )
            return item.prefix or ft.Icon(
                item.icon or ft.Icons.TAB_OUTLINED,
                size=PINNED_ICON,
                color=ft.Colors.PRIMARY,
            )
        controls: list[ft.Control] = []
        if item.prefix is not None:
            controls.append(item.prefix)
        elif item.icon is not None:
            controls.append(ft.Icon(item.icon, size=TAB_ICON, color=ft.Colors.PRIMARY))
        if item.is_loading:
            controls.append(
                ft.ProgressRing(
                    width=LOADING_SIZE,
                    height=LOADING_SIZE,
                    stroke_width=2,
                    color=ft.Colors.PRIMARY,
                )
            )
        controls.append(
            ft.Text(
                item.title,
                size=FONT_SIZE["body"],
                color=color,
                weight=ft.FontWeight.W_600,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
                no_wrap=True,
                expand=True,
            )
        )
        if item.is_unread:
            controls.append(
                ft.Container(
                    width=UNREAD_DOT,
                    height=UNREAD_DOT,
                    border_radius=_UNREAD_RADIUS,
                    bgcolor=item.unread_color or ft.Colors.PRIMARY,
                )
            )
        return ft.Row(
            spacing=GAP,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=controls,
        )

    # ---- 单个标签的视觉 -------------------------------------------------
    def _tab_stack(self, item: TabItem, width: float, tr: Any) -> ft.Control:
        key = item.key
        active = self.active_key == key
        hovered = self._hover == _tab_token(key)
        closable = self._closable(item)
        face = self._face(
            item, width, tr, active=active, hovered=hovered, closable=closable
        )
        before = self._drop_key == key and self._drop_side == "before"
        after = self._drop_key == key and self._drop_side == "after"
        controls: list[ft.Control] = [face]
        # 指示线只在拖拽经过这一项时才挂：平时两个 tabs 共 4 个空 Container
        # 也会被序列化下发，纯属占位浪费。
        if before:
            controls.append(
                ft.Container(
                    width=3,
                    height=self.tab_height,
                    left=0,
                    top=0,
                    bgcolor=ft.Colors.PRIMARY,
                    border_radius=_MARKER_RADIUS,
                )
            )
        if after:
            controls.append(
                ft.Container(
                    width=3,
                    height=self.tab_height,
                    left=width - 3,
                    top=0,
                    bgcolor=ft.Colors.PRIMARY,
                    border_radius=_MARKER_RADIUS,
                )
            )
        return ft.Stack(
            width=width,
            height=self.tab_height,
            clip_behavior=ft.ClipBehavior.NONE,
            controls=controls,
        )

    def _face(
        self,
        item: TabItem,
        width: float,
        tr: Any,
        *,
        active: bool,
        hovered: bool,
        closable: bool,
    ) -> ft.Control:
        key = item.key
        if active:
            bgcolor = _ACTIVE_BG
        elif hovered:
            bgcolor = _HOVER_BG
        else:
            bgcolor = None
        fg = (
            ft.Colors.ON_SURFACE
            if (active or hovered)
            else ft.Colors.ON_SURFACE_VARIANT
        )
        icon_color = (
            ft.Colors.PRIMARY
            if active
            else (ft.Colors.ON_SURFACE if hovered else ft.Colors.ON_SURFACE_VARIANT)
        )
        face_border = _FACE_BORDER_ACTIVE if active else _FACE_BORDER_IDLE
        if item.pinned:
            content = self._pinned_content(
                item, tr, closable, icon_color, fg, hovered, active
            )
            padding = _PINNED_PADDING if closable else _PINNED_PADDING_NONE
        else:
            content = self._normal_content(
                item, tr, closable, fg, icon_color, hovered, active
            )
            padding = _TAB_PADDING
        return ft.Container(
            width=width,
            height=self.tab_height,
            bgcolor=bgcolor,
            border=face_border,
            border_radius=TOP_ROUND,
            padding=padding,
            animate=ANIM_COLOR,
            tooltip=item.tooltip or (item.title if item.pinned else None),
            on_hover=lambda e, k=key: self._hover_event(_tab_token(k), e),
            content=content,
        )

    def _normal_content(
        self,
        item: TabItem,
        tr: Any,
        closable: bool,
        fg: ft.ColorValue,
        icon_color: ft.ColorValue,
        hovered: bool,
        active: bool,
    ) -> ft.Control:
        controls: list[ft.Control] = []
        if item.prefix is not None:
            controls.append(item.prefix)
        elif item.icon is not None:
            controls.append(ft.Icon(item.icon, size=TAB_ICON, color=icon_color))
        if item.is_loading:
            controls.append(
                ft.ProgressRing(
                    width=LOADING_SIZE,
                    height=LOADING_SIZE,
                    stroke_width=2,
                    color=ft.Colors.PRIMARY,
                )
            )
        controls.append(
            ft.Text(
                item.title,
                size=FONT_SIZE["body"],
                color=fg,
                weight=ft.FontWeight.W_600 if active else ft.FontWeight.W_400,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
                no_wrap=True,
                expand=True,
            )
        )
        if item.is_unread:
            controls.append(
                ft.Container(
                    width=UNREAD_DOT,
                    height=UNREAD_DOT,
                    border_radius=ft.BorderRadius.all(RADIUS["full"]),
                    bgcolor=item.unread_color or ft.Colors.PRIMARY,
                )
            )
        if item.suffix_icon is not None:
            controls.append(
                ft.Icon(item.suffix_icon, size=SMALL_ICON, color=icon_color)
            )
        if item.suffix is not None:
            controls.append(item.suffix)
        if item.audible or item.is_muted:
            controls.append(self._mute_button(item, tr, active, hovered))
        if closable:
            controls.append(self._close_button(item, tr, active, hovered))
        return ft.Row(
            spacing=GAP,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=controls,
        )

    def _pinned_content(
        self,
        item: TabItem,
        tr: Any,
        closable: bool,
        icon_color: ft.ColorValue,
        fg: ft.ColorValue,
        hovered: bool,
        active: bool,
    ) -> ft.Control:
        if item.is_loading:
            icon: ft.Control = ft.ProgressRing(
                width=PINNED_ICON,
                height=PINNED_ICON,
                stroke_width=2,
                color=ft.Colors.PRIMARY,
            )
        elif item.prefix is not None:
            icon = item.prefix
        else:
            icon = ft.Icon(
                item.icon or ft.Icons.TAB_OUTLINED,
                size=PINNED_ICON,
                color=icon_color,
            )
        if not closable:
            return ft.Container(
                alignment=ft.Alignment.CENTER,
                content=icon,
            )
        return ft.Row(
            spacing=4,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                icon,
                self._close_button(item, tr, active, hovered, compact=True),
            ],
        )

    def _close_button(
        self,
        item: TabItem,
        tr: Any,
        active: bool,
        tab_hovered: bool,
        *,
        compact: bool = False,
    ) -> ft.Control:
        token = _close_token(item.key)
        hovered = self._hover == token
        color = (
            ft.Colors.ON_SURFACE
            if (hovered or tab_hovered or active)
            else ft.Colors.ON_SURFACE_VARIANT
        )
        size = self._close_box - 4 if compact else self._close_box
        return ft.Container(
            width=size,
            height=size,
            border_radius=ft.BorderRadius.all(RADIUS["full"]),
            alignment=ft.Alignment.CENTER,
            bgcolor=state_layer("hover") if hovered else None,
            ink=True,
            tooltip=tr("ui.tabs.close_tab", title=item.title),
            on_click=lambda _e, k=item.key: self._close_click(k),
            on_hover=lambda e, t=token: self._hover_event(t, e),
            content=ft.Icon(ft.Icons.CLOSE, size=SMALL_ICON, color=color),
        )

    def _mute_button(
        self,
        item: TabItem,
        tr: Any,
        active: bool,
        tab_hovered: bool,
    ) -> ft.Control:
        token = _mute_token(item.key)
        hovered = self._hover == token
        color = (
            ft.Colors.ON_SURFACE
            if (hovered or tab_hovered or (active and not item.is_muted))
            else ft.Colors.ON_SURFACE_VARIANT
        )
        icon = ft.Icons.VOLUME_OFF if item.is_muted else ft.Icons.VOLUME_UP
        tip = tr("ui.tabs.unmute") if item.is_muted else tr("ui.tabs.mute")
        return ft.Container(
            width=self._close_box,
            height=self._close_box,
            border_radius=ft.BorderRadius.all(RADIUS["full"]),
            alignment=ft.Alignment.CENTER,
            bgcolor=state_layer("hover") if hovered else None,
            ink=True,
            tooltip=tip,
            on_click=lambda _e, k=item.key: self._mute_click(k),
            on_hover=lambda e, t=token: self._hover_event(t, e),
            content=ft.Icon(icon, size=TAB_ICON, color=color),
        )

    # ---- 标签栏两端的小按钮 --------------------------------------------
    def _arrow(self, direction: int, disabled: bool, tr: Any) -> ft.Control:
        token = "scroll-left" if direction < 0 else "scroll-right"
        hovered = self._hover == token and not disabled
        if disabled:
            color: ft.ColorValue = disabled_layer()
        elif hovered:
            color = ft.Colors.ON_SURFACE
        else:
            color = ft.Colors.ON_SURFACE_VARIANT
        icon = ft.Icons.CHEVRON_LEFT if direction < 0 else ft.Icons.CHEVRON_RIGHT
        label = (
            tr("ui.tabs.scroll_left") if direction < 0 else tr("ui.tabs.scroll_right")
        )
        return ft.Container(
            width=ARROW_WIDTH,
            height=self._button_height,
            border_radius=ft.BorderRadius.all(RADIUS["md"]),
            alignment=ft.Alignment.CENTER,
            bgcolor=state_layer("hover") if hovered else None,
            ink=True,
            tooltip=label,
            on_click=(
                None
                if disabled
                else (lambda _e, d=direction: self._scroll_by(d * SCROLL_STEP))
            ),
            on_hover=None if disabled else (lambda e, t=token: self._hover_event(t, e)),
            content=ft.Icon(icon, size=BUTTON_ICON, color=color),
        )

    def _new_button(self, tr: Any) -> ft.Control:
        token = "new-tab"
        hovered = self._hover == token
        return ft.Container(
            width=NEW_BUTTON_WIDTH,
            height=self._button_height,
            margin=ft.Margin.symmetric(horizontal=4),
            border_radius=ft.BorderRadius.all(RADIUS["md"]),
            alignment=ft.Alignment.CENTER,
            bgcolor=state_layer("hover") if hovered else None,
            ink=True,
            tooltip=tr("ui.tabs.new"),
            on_click=lambda _e: self._fire_new(),
            on_hover=lambda e: self._hover_event(token, e),
            content=ft.Icon(
                ft.Icons.ADD,
                size=ICON_SIZE["lg"],
                color=(
                    ft.Colors.ON_SURFACE if hovered else ft.Colors.ON_SURFACE_VARIANT
                ),
            ),
        )

    # ---- 内容区 ---------------------------------------------------------
    def _build_body(self, tr: Any) -> ft.Control | None:
        if self.content_height is None:
            return None  # 仅标签栏模式：内容区不归本组件管
        if not self._items:
            return ft.Container(
                height=self.content_height,
                alignment=ft.Alignment.CENTER,
                content=ft.Text(
                    tr("ui.tabs.empty"),
                    size=FONT_SIZE["body"],
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
            )
        active = self.active_key
        panels: list[ft.Control] = []
        for item in self._items:
            panels.append(
                ft.Container(
                    left=0,
                    top=0,
                    right=0,
                    bottom=0,
                    visible=item.key == active,
                    alignment=ft.Alignment.TOP_LEFT,
                    content=item.content,
                )
            )
        return ft.Container(
            height=self.content_height,
            padding=ft.Padding.all(self.content_padding),
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            content=ft.Stack(
                expand=True,
                fit=ft.StackFit.EXPAND,
                controls=panels,
            ),
        )

    # ---- 右键菜单 -------------------------------------------------------
    def _build_menu(self, index: int, tr: Any) -> tuple[ft.Control, float]:
        """右键菜单：返回 ``(浮层内容, 菜单高度)``。高度用来把菜单夹在视口内。

        给了 ``menu_items`` → 整份用调用方给的条目（``None`` = 分隔线）；
        否则是内置五项（关闭当前 / 其他 / 右侧 / 左侧 / 固定），禁用态自动推导。
        """
        item = self._items[index]
        if self.menu_items is not None:
            rows: list[ft.Control] = []
            height = 2 * MENU_PAD
            for entry in self.menu_items(replace(item), index):
                if entry is None:
                    rows.append(self._menu_separator())
                    height += MENU_SEP_HEIGHT
                    continue
                rows.append(
                    self._menu_row(
                        entry.label,
                        entry.icon,
                        entry.disabled,
                        lambda _e, it=entry: self._menu_item_click(it),
                    )
                )
                height += MENU_ITEM_HEIGHT
            return self._menu_panel(rows), height
        state = menu_state(self._keys(), index, self._closable_keys())
        rows = [
            self._menu_row(
                tr("ui.tabs.close"),
                ft.Icons.CLOSE,
                state.close,
                lambda _e: self._menu_action("close"),
            ),
            self._menu_row(
                tr("ui.tabs.close_others"),
                ft.Icons.DESELECT,
                state.close_others,
                lambda _e: self._menu_action("close_others"),
            ),
            self._menu_row(
                tr("ui.tabs.close_right"),
                ft.Icons.KEYBOARD_DOUBLE_ARROW_RIGHT,
                state.close_right,
                lambda _e: self._menu_action("close_right"),
            ),
            self._menu_row(
                tr("ui.tabs.close_left"),
                ft.Icons.KEYBOARD_DOUBLE_ARROW_LEFT,
                state.close_left,
                lambda _e: self._menu_action("close_left"),
            ),
            self._menu_separator(),
            self._menu_row(
                tr("ui.tabs.unpin") if item.pinned else tr("ui.tabs.pin"),
                ft.Icons.PUSH_PIN if item.pinned else ft.Icons.PUSH_PIN_OUTLINED,
                state.pin,
                lambda _e: self._menu_action("pin"),
            ),
        ]
        return self._menu_panel(rows), MENU_HEIGHT

    def _menu_item_click(self, entry: TabMenuItem) -> None:
        """自定义菜单项点击：先收起菜单（一次通知），再执行条目回调。"""
        self._menu_open = False
        self._menu_key = None
        self.notify()
        if entry.on_click is not None:
            entry.on_click()

    def _menu_panel(self, rows: list[ft.Control]) -> ft.Control:
        """菜单外壳：浮在页面上的小卡片（底色 + 发丝边 + 3 档阴影）。"""
        return ft.Container(
            width=MENU_WIDTH,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=ft.BorderRadius.all(RADIUS["lg"]),
            padding=ft.Padding.symmetric(vertical=MENU_PAD, horizontal=4),
            shadow=elevation(3),
            content=ft.Column(spacing=0, tight=True, controls=rows),
        )

    def _menu_separator(self) -> ft.Control:
        return ft.Divider(
            height=MENU_SEP_HEIGHT,
            thickness=1,
            color=ft.Colors.OUTLINE_VARIANT,
            leading_indent=8,
            trailing_indent=8,
        )

    def _menu_row(
        self,
        label: str,
        icon: ft.IconData | None,
        disabled: bool,
        on_click: Callable[[Any], None],
    ) -> ft.Control:
        fg = disabled_layer() if disabled else ft.Colors.ON_SURFACE
        icon_fg = disabled_layer() if disabled else ft.Colors.ON_SURFACE_VARIANT
        lead: list[ft.Control] = []
        if icon is not None:
            lead.append(ft.Icon(icon, size=BUTTON_ICON, color=icon_fg))
        return ft.Container(
            width=MENU_WIDTH - 8,
            height=MENU_ITEM_HEIGHT,
            border_radius=ft.BorderRadius.all(RADIUS["md"]),
            padding=ft.Padding.symmetric(horizontal=8),
            ink=not disabled,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            on_click=None if disabled else on_click,
            content=ft.Row(
                spacing=SPACE["2"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    *lead,
                    ft.Text(
                        label,
                        size=FONT_SIZE["body"],
                        color=fg,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        expand=True,
                    ),
                ],
            ),
        )


# ---------------------------------------------------------------------------
# 示例（也是本组件的视觉验收页）
# ---------------------------------------------------------------------------
_MUTED = ft.Colors.ON_SURFACE_VARIANT


def _panel(title: str, body: str) -> ft.Control:
    return ft.Column(
        spacing=GAP,
        tight=True,
        controls=[
            ft.Text(
                title,
                size=FONT_SIZE["title"],
                weight=ft.FontWeight.W_600,
                color=ft.Colors.ON_SURFACE,
            ),
            ft.Text(
                body,
                size=FONT_SIZE["body"],
                color=_MUTED,
            ),
        ],
    )


def _badge(text: str) -> ft.Control:
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=6, vertical=2),
        border_radius=ft.BorderRadius.all(RADIUS["full"]),
        bgcolor=accent_soft("primary"),
        content=ft.Text(
            text,
            size=FONT_SIZE["caption"],
            weight=ft.FontWeight.W_600,
            color=ft.Colors.PRIMARY,
        ),
    )


def _status(message: str) -> ft.Control:
    return ft.Text(
        message,
        size=FONT_SIZE["small"],
        color=_MUTED,
        max_lines=2,
        overflow=ft.TextOverflow.ELLIPSIS,
    )


@ft.component
def _drag_demo() -> ft.Control:
    """固定区 + 普通区：拖拽排序、固定隔离、新建与回调回显。"""
    message, set_message = ft.use_state(
        "拖动标签排序；固定标签只能在最左侧互拖，普通标签进不了固定区。"
    )
    counter = ft.use_ref(0)

    def build() -> AdvancedTabs:
        def new_tab() -> None:
            counter.current += 1
            number = counter.current
            tabs.add_tab(
                TabItem(
                    title=f"新标签 {number}",
                    key=f"new-{number}",
                    icon=ft.Icons.INSERT_DRIVE_FILE_OUTLINED,
                    content=_panel(
                        f"新标签 {number}",
                        "由「+」或双击标签栏空白处创建；右键可固定 / 关闭。",
                    ),
                )
            )
            set_message(f"已新建：新标签 {number}")

        tabs = AdvancedTabs(
            width=760,
            content_height=140,
            selected_index=2,
            tabs=[
                TabItem(
                    title="首页",
                    key="home",
                    icon=ft.Icons.HOME_OUTLINED,
                    pinned=True,
                    content=_panel("首页", "固定标签只显示图标，悬停可看完整标题。"),
                ),
                TabItem(
                    title="发布面板",
                    key="deploy",
                    icon=ft.Icons.ROCKET_LAUNCH_OUTLINED,
                    pinned=True,
                    content=_panel("发布面板", "固定标签按固定列表中的顺序排列。"),
                ),
                TabItem(
                    title="概览",
                    key="overview",
                    icon=ft.Icons.DASHBOARD_OUTLINED,
                    content=_panel("概览", "关键指标与近 7 天趋势都在这里。"),
                ),
                TabItem(
                    title="查询",
                    key="queries",
                    icon=ft.Icons.SEARCH,
                    content=_panel("查询", "保存的查询与最近执行记录。"),
                ),
                TabItem(
                    title="构建日志",
                    key="builds",
                    icon=ft.Icons.TERMINAL,
                    content=_panel("构建日志", "按时间倒序的构建输出。"),
                ),
            ],
            on_change=lambda index: set_message(f"当前选中下标：{index}"),
            on_reorder=lambda keys: set_message("新顺序：" + " → ".join(keys)),
            on_pin_change=lambda item, pinned: set_message(
                f"{item.title}：{'已固定' if pinned else '已取消固定'}"
            ),
            on_new_tab=new_tab,
        )
        return tabs

    tabs = ft.use_memo(build, [])
    return ft.Column(
        spacing=SPACE["2"],
        tight=True,
        controls=[tabs.ui(), _status(message)],
    )


@ft.component
def _state_demo() -> ft.Control:
    """逐标签状态：固定、加载、未读、静音、前缀 / 后缀插槽。"""
    message, set_message = ft.use_state(
        "点「视频会议」的喇叭切换静音；固定标签悬停看完整标题。"
    )

    def build() -> AdvancedTabs:
        return AdvancedTabs(
            width=760,
            tab_width=160,
            content_height=140,
            selected_index=1,
            tabs=[
                TabItem(
                    title="首页",
                    key="home",
                    icon=ft.Icons.HOME_OUTLINED,
                    pinned=True,
                    content=_panel(
                        "固定标签", "收缩为 40px 宽的图标标签，只在最左侧。"
                    ),
                ),
                TabItem(
                    title="数据报表",
                    key="report",
                    icon=ft.Icons.BAR_CHART_OUTLINED,
                    is_unread=True,
                    unread_color=ft.Colors.ERROR,
                    content=_panel(
                        "未读标记", "标题右侧红色圆点：is_unread + unread_color。"
                    ),
                ),
                TabItem(
                    title="视频会议",
                    key="meet",
                    icon=ft.Icons.VIDEOCAM_OUTLINED,
                    audible=True,
                    content=_panel(
                        "静音状态",
                        "喇叭图标可点：点击切换 is_muted，并回调 on_mute_change。",
                    ),
                ),
                TabItem(
                    title="后台导出",
                    key="export",
                    is_loading=True,
                    content=_panel("加载中", "标题前旋转加载圈：is_loading=True。"),
                ),
                TabItem(
                    title="审批",
                    key="review",
                    icon=ft.Icons.CHECKLIST_OUTLINED,
                    suffix_icon=ft.Icons.VERIFIED_OUTLINED,
                    suffix=_badge("3"),
                    content=_panel(
                        "前缀 / 后缀插槽",
                        "icon 是前缀图标，suffix_icon 与 suffix 可放后缀图标和任意控件。",
                    ),
                ),
            ],
            on_mute_change=lambda item, muted: set_message(
                f"{item.title}：{'已静音' if muted else '已取消静音'}"
            ),
            on_pin_change=lambda item, pinned: set_message(
                f"{item.title}：{'已固定' if pinned else '已取消固定'}"
            ),
            on_reorder=lambda keys: set_message("新顺序：" + " → ".join(keys)),
        )

    tabs = ft.use_memo(build, [])
    return ft.Column(
        spacing=SPACE["2"],
        tight=True,
        controls=[tabs.ui(), _status(message)],
    )


@ft.component
def _menu_demo() -> ft.Control:
    """右键菜单、关闭其他 / 左右，以及 on_close 返回 False 拦截关闭。"""
    message, set_message = ft.use_state(
        "右键任意标签打开菜单；「草稿」的 on_close 返回 False，关闭会被拦截。"
    )
    counter = ft.use_ref(0)

    def build() -> AdvancedTabs:
        def new_tab() -> None:
            counter.current += 1
            number = counter.current
            tabs.add_tab(
                TabItem(
                    title=f"临时 {number}",
                    key=f"temp-{number}",
                    icon=ft.Icons.NOTE_ADD_OUTLINED,
                    content=_panel(
                        f"临时 {number}", "从标签栏末端新建，右键可关闭其他。"
                    ),
                )
            )
            set_message(f"已新建：临时 {number}")

        def on_close(item: TabItem, index: int) -> bool | None:
            if item.key == "draft":
                set_message("已拦截关闭：草稿还有未保存内容（on_close 返回 False）")
                return False
            set_message(f"已关闭：「{item.title}」")
            return None

        tabs = AdvancedTabs(
            width=760,
            tab_width=160,
            content_height=140,
            selected_index=0,
            tabs=[
                TabItem(
                    title="概览",
                    key="overview",
                    icon=ft.Icons.DASHBOARD_OUTLINED,
                    content=_panel(
                        "概览", "右键菜单里可以关闭其他 / 右侧 / 左侧，或固定当前。"
                    ),
                ),
                TabItem(
                    title="明细",
                    key="detail",
                    icon=ft.Icons.TABLE_ROWS_OUTLINED,
                    content=_panel(
                        "明细",
                        "标签多起来后右键「关闭左侧」会一次关掉左边所有可关标签。",
                    ),
                ),
                TabItem(
                    title="草稿",
                    key="draft",
                    icon=ft.Icons.EDIT_NOTE,
                    content=_panel(
                        "草稿 · 未保存",
                        "关闭按钮与菜单都会先问 on_close，返回 False 就不删。",
                    ),
                ),
                TabItem(
                    title="日志",
                    key="logs",
                    icon=ft.Icons.RECEIPT_LONG_OUTLINED,
                    content=_panel(
                        "日志", "最后一个标签时菜单里的「关闭右侧」自动置灰。"
                    ),
                ),
            ],
            on_change=lambda index: set_message(f"当前选中下标：{index}"),
            on_reorder=lambda keys: set_message("新顺序：" + " → ".join(keys)),
            on_close=on_close,
            on_new_tab=new_tab,
        )
        return tabs

    tabs = ft.use_memo(build, [])
    return ft.Column(
        spacing=SPACE["2"],
        tight=True,
        controls=[tabs.ui(), _status(message)],
    )


@ft.component
def _overflow_demo() -> ft.Control:
    """窄容器里 9 个标签：出现左右滚动箭头，滚轮 / 箭头横向滚动。"""
    message, set_message = ft.use_state(
        "容器只有 460px：标签总宽超出后两侧出现箭头，滚轮可横向滚动。"
    )

    def build() -> AdvancedTabs:
        return AdvancedTabs(
            width=460,
            content_height=120,
            tab_width=140,
            selected_index=0,
            tabs=[
                TabItem(
                    title=f"工作区 {i}",
                    key=f"workspace-{i}",
                    icon=ft.Icons.FOLDER_OUTLINED,
                    content=_panel(f"工作区 {i}", "标签栏溢出时自动出现左右滚动箭头。"),
                )
                for i in range(1, 10)
            ],
            on_change=lambda index: set_message(f"当前选中下标：{index}"),
            on_new_tab=lambda: set_message("双击空白或点击 + 会触发 on_new_tab"),
        )

    tabs = ft.use_memo(build, [])
    return ft.Column(
        spacing=SPACE["2"],
        tight=True,
        controls=[tabs.ui(), _status(message)],
    )


@ft.component
def _strip_demo() -> ft.Control:
    """仅标签栏：``content_height=None``，内容区由调用方自己排布。"""
    message, set_message = ft.use_state(
        "content_height=None：只有标签栏；宽度按项覆盖；右键菜单由调用方给出。"
    )

    def build() -> AdvancedTabs:
        return AdvancedTabs(
            width=760,
            tab_height=32,  # 与应用其它顶栏同高
            content_height=None,  # 只画标签栏：不渲染内容区
            tabs=[
                TabItem("说明.md", key="readme"),
                TabItem(
                    "旧版 ⟷ 新版.md",
                    key="diff",
                    width=260,  # 个别标签加宽
                    icon=ft.Icons.COMPARE_ARROWS,
                ),
            ],
            selected_index=0,
            menu_items=lambda item, index: [
                TabMenuItem(
                    "复制路径",
                    icon=ft.Icons.CONTENT_COPY,
                    on_click=lambda: set_message(f"复制路径：{item.title}"),
                ),
                None,  # 分隔线
                TabMenuItem(
                    "删除",
                    icon=ft.Icons.DELETE_OUTLINE,
                    disabled=item.key == "readme",
                    on_click=lambda: set_message(f"删除：{item.title}"),
                ),
            ],
            on_change=lambda index: set_message(f"当前选中下标：{index}"),
            on_new_tab=lambda: set_message("新建标签"),
        )

    tabs = ft.use_memo(build, [])
    return ft.Column(
        spacing=SPACE["2"], tight=True, controls=[tabs.ui(), _status(message)]
    )


_STRIP_CODE = """AdvancedTabs(
    tab_height=32,             # 标签本体 32px（栏总高 = 32 + 1px 底边线）
    content_height=None,       # 只画标签栏；内容区由调用方自己排布
    tabs=[
        TabItem("说明.md", key="readme"),
        TabItem("旧版 ⟷ 新版.md", key="diff", width=260, icon=ft.Icons.COMPARE_ARROWS),
    ],
    menu_items=lambda item, index: [
        TabMenuItem("复制路径", icon=ft.Icons.CONTENT_COPY, on_click=lambda: ...),
        None,                  # 分隔线
        TabMenuItem("删除", icon=ft.Icons.DELETE_OUTLINE, disabled=item.key == "readme"),
    ],
    on_change=lambda index: ...,
    on_new_tab=lambda: ...,    # 不接就不画「+」
)"""

_DRAG_CODE = """tabs = AdvancedTabs(
    width=760,
    content_height=140,
    selected_index=2,
    tabs=[
        TabItem("首页", key="home", icon=ft.Icons.HOME_OUTLINED, pinned=True),
        TabItem("发布面板", key="deploy", icon=ft.Icons.ROCKET_LAUNCH_OUTLINED, pinned=True),
        TabItem("概览", key="overview", content=overview),
        TabItem("查询", key="queries", content=queries),
        TabItem("构建日志", key="builds", content=logs),
    ],
    on_change=lambda index: ...,
    on_reorder=lambda keys: print("新顺序", keys),
    on_new_tab=lambda: tabs.add_tab(TabItem("新标签", content=new_page)),
)"""

_STATE_CODE = """AdvancedTabs(
    tabs=[
        TabItem("首页", key="home", icon=ft.Icons.HOME_OUTLINED, pinned=True),
        TabItem("数据报表", key="report", is_unread=True, unread_color=ft.Colors.ERROR),
        TabItem("视频会议", key="meet", audible=True),          # 点喇叭切 is_muted
        TabItem("后台导出", key="export", is_loading=True),     # 标题前加载圈
        TabItem(
            "审批", key="review",
            icon=ft.Icons.CHECKLIST_OUTLINED,                 # 前缀图标
            suffix_icon=ft.Icons.VERIFIED_OUTLINED,           # 后缀图标
            suffix=badge("3"),                                # 后缀控件插槽
        ),
    ],
    on_mute_change=lambda item, muted: ...,
)"""

_MENU_CODE = """def on_close(item, index):
    if item.key == "draft":
        return False                 # 未保存内容：拦截关闭
    print("close", item.title, index)

tabs = AdvancedTabs(
    tabs=[TabItem("概览", key="overview"), TabItem("明细", key="detail"),
          TabItem("草稿", key="draft"), TabItem("日志", key="logs")],
    on_close=on_close,
    on_reorder=lambda keys: print("新顺序", keys),
    on_new_tab=lambda: tabs.add_tab(TabItem("临时", content=draft_page)),
)
# 右键任意标签：关闭当前 / 其他 / 右侧 / 左侧 / 固定标签，禁用态自动推导"""

_OVERFLOW_CODE = """AdvancedTabs(
    width=460,                  # 容器较窄
    tab_width=140,
    tabs=[TabItem(f"工作区 {i}", key=f"ws-{i}", content=page(i)) for i in range(1, 10)],
)
# 标签总宽超出容器时自动出现左右箭头；滚轮 / 箭头横向滚动；
# 双击空白区域或点末端「+」触发 on_new_tab"""


SPEC = Spec(
    name="AdvancedTabs",
    summary="浏览器式标签页：拖拽排序、固定、关闭、右键菜单、新建与溢出滚动。",
    definition=(
        "标签页解决的是「一次只看一组内容」，浏览器式标签栏还要解决「同时开很多组、"
        "怎么组织它们」：拖动换顺序、固定常用页、随手关闭、右键批量关闭、"
        "中途新建。AdvancedTabs 用自定义 TabStrip + 内容切换容器实现这套交互，"
        "但保留了原生 Tabs 的声明式构造：给一组 TabItem、给初始 selected_index，"
        "其余由组件管理并用回调通知。"
    ),
    anatomy=[
        (
            "标签栏",
            "顶部横条（高 tab_height，默认 36 + 1px 底边线）：固定区在最左，"
            "普通区在后，末端常驻「+」。",
        ),
        (
            "标签",
            (
                "固定宽 180px（固定标签 36px）：前缀图标 / 插槽、加载圈、标题、未读圆点、"
                "后缀图标 / 插槽、静音图标、关闭 ×。激活态淡主色底 + 2px 主色底线。"
            ),
        ),
        (
            "拖拽",
            "原生 Draggable + DragTarget：半透明预览 + 3px 插入指示线；"
            "共享 drag_group 的多个实例之间可互相拖入（on_tab_drop 回调）。",
        ),
        (
            "右键菜单",
            "页面浮层：默认五项（关闭当前 / 其他 / 右侧 / 左侧 / 固定）；"
            "禁用态自动推导。给了 menu_items 则整份换成调用方的条目。",
        ),
        (
            "溢出滚动",
            "标签总宽超出视口时两侧出现 28px 箭头；箭头到端点置灰，滚轮横向滚动。",
        ),
        (
            "内容区",
            "全部面板保持挂载，只切换可见性；高度由 content_height 显式给出；"
            "content_height=None 时不画内容区（仅标签栏）。",
        ),
    ],
    when=[
        "工作台 / IDE / 浏览器式多文档界面：用户会同时开很多标签并频繁整理",
        "固定常用入口（首页、概览）且希望它们一直贴在最左",
        "标签有加载中 / 未读 / 静音这类逐标签状态",
        "需要关闭前校验（未保存内容时阻止关闭）",
    ],
    avoid=[
        "只有两组内容的简单切换：用 Tabs，AdvancedTabs 的能力用不上",
        "有先后顺序的流程：用 Step，标签会让人以为可以随便跳",
        "内容其实属于不同页面、各带路由与标题：用导航，标签会误导成同一份数据",
    ],
    examples=[
        Example(
            "拖拽排序与固定隔离",
            _drag_demo,
            hint="固定标签只能和固定标签互拖，普通标签只能在普通区排序；拖完下方回显新顺序。",
            code=_DRAG_CODE,
        ),
        Example(
            "加载、未读、静音与插槽",
            _state_demo,
            hint="固定标签收成图标；加载圈、未读圆点（可改色）、可点击的喇叭、前缀 / 后缀插槽。",
            code=_STATE_CODE,
        ),
        Example(
            "右键菜单与关闭校验",
            _menu_demo,
            hint="右键任意标签：关闭当前 / 其他 / 右侧 / 左侧 / 固定；草稿标签返回 False 拦截关闭。",
            code=_MENU_CODE,
        ),
        Example(
            "仅标签栏、逐项宽度与自定义菜单",
            _strip_demo,
            hint=(
                "content_height=None → 只画标签栏（内容区归调用方）；tab_height=32 的"
                "紧凑密度；个别标签用 width 加宽；右键菜单整份由 menu_items 给出。"
            ),
            code=_STRIP_CODE,
        ),
        Example(
            "溢出滚动与新建",
            _overflow_demo,
            hint="窄容器里 9 个标签：两侧出现滚动箭头，滚轮可横向滚动；双击空白或点 + 新建。",
            code=_OVERFLOW_CODE,
            padded=True,
        ),
    ],
    api=[
        Api("tabs", "Sequence[TabItem]", "[]", "AdvancedTabs：标签列表；组件持有副本"),
        Api(
            "selected_index",
            "int",
            "0",
            "AdvancedTabs：初始选中下标（按显示顺序，固定区在前）",
        ),
        Api(
            "content_height",
            "int | None",
            "180",
            "AdvancedTabs：内容区高度（卡片里请显式给小值）；None = 只画标签栏",
        ),
        Api("tab_width", "int", "180", "AdvancedTabs：普通标签固定宽度"),
        Api(
            "tab_height",
            "int",
            "36",
            "AdvancedTabs：标签本体高度（栏总高 = 本值 + 1px 底边线）；紧凑界面可给 32",
        ),
        Api("pinned_width", "int", "36", "AdvancedTabs：固定标签仅图标时的宽度"),
        Api(
            "pinned_closable",
            "bool",
            "False",
            "AdvancedTabs：固定标签是否默认显示关闭按钮",
        ),
        Api("content_padding", "int", "16", "AdvancedTabs：内容区内边距"),
        Api(
            "width", "int | float | None", "None", "AdvancedTabs：宽度，None 跟随父容器"
        ),
        Api(
            "on_change",
            "Callable[[int], None] | None",
            "None",
            "AdvancedTabs：选中下标变化回调（空列表传 -1）",
        ),
        Api(
            "on_reorder",
            "Callable[[list[str]], None] | None",
            "None",
            "AdvancedTabs：拖拽排序后回调，入参新键顺序（固定区在前）",
        ),
        Api(
            "drag_group",
            "str | None",
            "None",
            "AdvancedTabs：跨实例共享拖拽组键；相同值的多个实例可互相拖入标签",
        ),
        Api(
            "on_tab_drop",
            "Callable[[str, int], None] | None",
            "None",
            "AdvancedTabs：外部标签拖入本实例回调（key, 插入下标）；空白区 = 末尾",
        ),
        Api(
            "on_close",
            "Callable[[TabItem, int], bool | None] | None",
            "None",
            "AdvancedTabs：关闭前回调；返回 False 阻止关闭",
        ),
        Api(
            "on_new_tab",
            "Callable[[], None] | None",
            "None",
            "AdvancedTabs：「+」/ 双击空白回调；为 None 时不画「+」",
        ),
        Api(
            "on_pin_change",
            "Callable[[TabItem, bool], None] | None",
            "None",
            "AdvancedTabs：固定状态变化回调",
        ),
        Api(
            "on_mute_change",
            "Callable[[TabItem, bool], None] | None",
            "None",
            "AdvancedTabs：点击喇叭切换静音后的回调",
        ),
        Api(
            "menu_items",
            "Callable[[TabItem, int], Sequence[TabMenuItem | None]] | None",
            "None",
            "AdvancedTabs：自定义右键菜单（None 项 = 分隔线）；None 用内置五项",
        ),
        Api("title", "str", "", "TabItem：标签标题（固定态作为 tooltip）"),
        Api("key", "str", '""', "TabItem：稳定标识；留空按位置生成"),
        Api(
            "content",
            "ft.Control | None",
            "None",
            "TabItem：内容控件，切换只隐藏不销毁",
        ),
        Api("icon", "ft.IconData | None", "None", "TabItem：前缀图标 / 固定标签图标"),
        Api(
            "prefix",
            "ft.Control | None",
            "None",
            "TabItem：自定义前缀控件插槽（替代 icon）",
        ),
        Api("suffix_icon", "ft.IconData | None", "None", "TabItem：后缀图标"),
        Api("suffix", "ft.Control | None", "None", "TabItem：自定义后缀控件插槽"),
        Api("pinned", "bool", "False", "TabItem：固定到左侧固定区"),
        Api(
            "closable",
            "bool | None",
            "None",
            "TabItem：是否显示关闭按钮；None 跟随全局规则",
        ),
        Api("is_loading", "bool", "False", "TabItem：标题前显示旋转加载圈"),
        Api("is_unread", "bool", "False", "TabItem：标题右侧显示未读圆点"),
        Api("unread_color", "ft.ColorValue | None", "None", "TabItem：未读圆点颜色"),
        Api("is_muted", "bool", "False", "TabItem：静音状态（显示静音图标）"),
        Api("audible", "bool", "False", "TabItem：是否显示声音图标（可点切换静音）"),
        Api("tooltip", "str", '""', "TabItem：悬停提示；固定标签没给时取 title"),
        Api("data", "Any", "None", "TabItem：业务载荷，组件原样不碰"),
        Api(
            "width",
            "float | None",
            "None",
            "TabItem：个别标签的宽度覆盖（None 跟随 tab_width / 固定区规则）",
        ),
        Api("TabMenuItem.label", "str", "", "TabMenuItem：菜单文字"),
        Api(
            "TabMenuItem.on_click",
            "Callable[[], None] | None",
            "None",
            "TabMenuItem：点击回调（菜单先收起再执行）",
        ),
        Api(
            "TabMenuItem.icon",
            "ft.IconData | None",
            "None",
            "TabMenuItem：左侧图标；None 不占图标位",
        ),
        Api("TabMenuItem.disabled", "bool", "False", "TabMenuItem：置灰不可点"),
        Api("add_tab", "method", "", "AdvancedTabs：追加标签并可选选中"),
        Api("update_tab", "method", "", "AdvancedTabs：按 key 修改标签字段"),
        Api("set_tabs", "method", "", "AdvancedTabs：整体替换标签列表"),
        Api("select", "method", "", "AdvancedTabs：选中指定下标或 key"),
        Api("close_tab", "method", "", "AdvancedTabs：关闭单个标签（遵循回调否决）"),
        Api("toggle_pin", "method", "", "AdvancedTabs：切换固定状态"),
        Api("reorder", "method", "", "AdvancedTabs：按 source / target / side 重排"),
    ],
    notes=[
        warn(
            "content_height 必须显式给：默认 180 只是兜底，内容多时不会自己撑开。"
            "内容面板全部保持挂载（切走再切回不丢输入框状态），但超出高度的部分会被裁掉。"
        ),
        info(
            "标签宽度是定值（tab_width / pinned_width）：标题超长时省略并在悬停时显示"
            "完整 tooltip。要放更长的标题或更多后缀，调大 tab_width 即可。"
        ),
        info(
            "固定区与普通区用不同的 Draggable / DragTarget group 物理隔离：跨区拖动"
            "不会触发插入指示线，也不会误改顺序。固定标签默认不显示关闭按钮，"
            "需要时开 pinned_closable 或在单个 TabItem 上设 closable=True。"
        ),
        tip(
            "右键菜单的禁用态是推导出来的：只有 1 个标签时「关闭其他」置灰、"
            "最后一个标签「关闭右侧」置灰、第一个标签「关闭左侧」置灰、"
            "不可关闭的标签「关闭当前」置灰。自定义逻辑集中在 on_close 一处即可。"
        ),
        info(
            "两处「应用自己接管的入口」：content_height=None 时不画内容区（内容与"
            "标签的对应关系由调用方管理，编辑器式标签栏就是这样用的）；"
            "menu_items 给了就整份替换内置右键菜单（文件操作、对比交换等应用级动作"
            "放这里，菜单的浮层定位 / 收起 / 点击执行仍由组件负责）。"
        ),
        info(
            "组件持有标签顺序、选中、关闭、固定与静音状态；结构变化先改内部列表再回调。"
            "回调为 None 时不画对应入口（例如没接 on_new_tab 就不出现「+」）。"
        ),
    ],
    tags=("高级标签页", "浏览器标签", "tab strip", "draggable tabs", "close", "pin"),
)


if __name__ == "__main__":
    run(SPEC)
