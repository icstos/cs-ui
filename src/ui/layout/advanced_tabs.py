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

模块分层（三件套 + 状态机门面）
------------------------------
* 纯逻辑 ``advanced_tabs_logic.py``：尺寸常量、:class:`TabItem` / :class:`TabMenuItem`
  数据模型、顺序 / 布局 / 关闭 / 滚动 / 菜单禁用态的纯函数，不碰控件树；
* 视图 ``_advanced_tabs_view.py``：把状态机当前状态画成 Flet 控件树（只读状态、
  不改状态、不发回调）；
* 文档 ``_advanced_tabs_spec.py``：示例、示例代码与 ``SPEC``（公开模块用
  ``__getattr__`` 按需加载，导入组件不会构建示例）；
* 本模块：状态机与公开门面 —— 持有运行期状态、事件处理与回调派发，并统一
  re-export 公开名字（``AdvancedTabs`` / ``TabItem`` / ``TabMenuItem`` / 尺寸常量）。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any
from uuid import uuid4

import flet as ft

from ui.core.events import truthy
from ui.core.tokens import SPACE
from ui.layout import _advanced_tabs_view as _view
from ui.layout.advanced_tabs_logic import (
    _ACTIONS,
    ARROW_WIDTH as ARROW_WIDTH,
    BUTTON_HEIGHT as BUTTON_HEIGHT,
    BUTTON_ICON as BUTTON_ICON,
    CLOSE_BUTTON as CLOSE_BUTTON,
    DEFAULT_CONTENT_HEIGHT,
    DIVIDER_HEIGHT as DIVIDER_HEIGHT,
    EDGE_PAD,
    GAP as GAP,
    LOADING_SIZE as LOADING_SIZE,
    MENU_HEIGHT,
    MENU_ITEM_HEIGHT as MENU_ITEM_HEIGHT,
    MENU_MARGIN,
    MENU_PAD as MENU_PAD,
    MENU_SEP_HEIGHT as MENU_SEP_HEIGHT,
    MENU_WIDTH,
    NEW_BUTTON_WIDTH as NEW_BUTTON_WIDTH,
    PINNED_CLOSABLE_WIDTH,
    PINNED_ICON as PINNED_ICON,
    PINNED_WIDTH,
    SCROLL_STEP as SCROLL_STEP,
    SMALL_ICON as SMALL_ICON,
    TAB_GAP,
    TAB_HEIGHT,
    TAB_ICON as TAB_ICON,
    TAB_PAD_X as TAB_PAD_X,
    TAB_WIDTH,
    UNREAD_DOT as UNREAD_DOT,
    ZONE_GAP,
    LayoutResult,
    TabItem,
    TabMenuItem,
    _clamp_index,
    _normalize_items,
    active_after_removal,
    button_height,
    clamp_menu_position,
    clamp_scroll,
    close_box_size,
    close_candidates,
    divider_height,
    drop_side,
    item_width,
    layout_positions,
    move_tab,
    reposition_for_pin,
    reveal_scroll,
    strip_height,
)

__all__ = ["AdvancedTabs", "TabItem", "TabMenuItem"]


# ---------------------------------------------------------------------------
# 悬停事件判定（token 键的构造在视图层：悬停只影响视图态）
# ---------------------------------------------------------------------------
def _hovering(event: Any) -> bool:
    return truthy(getattr(event, "data", event))


# ---------------------------------------------------------------------------
# 组件（状态机）
# ---------------------------------------------------------------------------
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
        return strip_height(self.tab_height)

    @property
    def _button_height(self) -> int:
        """箭头 / 「+」的命中高度：常规 36；紧凑密度下跟着标签高度收。"""
        return button_height(self.tab_height)

    @property
    def _close_box(self) -> int:
        """关闭 / 静音小按钮的命中盒：常规 24；紧凑密度下跟着标签高度收。"""
        return close_box_size(self.tab_height)

    @property
    def _divider_height(self) -> int:
        """固定区 / 普通区之间分隔线的高度：常规 24；紧凑密度下跟着收。"""
        return divider_height(self.tab_height)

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

    def _menu_item_click(self, entry: TabMenuItem) -> None:
        """自定义菜单项点击：先收起菜单（一次通知），再执行条目回调。"""
        self._menu_open = False
        self._menu_key = None
        self.notify()
        if entry.on_click is not None:
            entry.on_click()

    def _zone_group(self, pinned: bool) -> str:
        """拖拽组名：固定区与普通区用不同后缀物理隔离；共享 drag_group 可跨实例。"""
        key = self.drag_group if self.drag_group else self._uid
        return f"advanced-tabs-{key}-{'pinned' if pinned else 'normal'}"

    # ==================================================================
    # 渲染入口（实现见 _advanced_tabs_view.py：只读状态，不改状态）
    # ==================================================================
    @ft.memo
    @ft.component
    def ui(self) -> ft.Control:
        """构建高级标签页。

        ``@ft.memo``：父组件重渲染（与标签无关的 App 状态变化）时 props 仍是
        同一个 ``self``，跳过整棵标签栏重建；组件状态变化走 observable →
        ``is_dirty`` → 照常重渲染（memo 只拦「父级重跑」这一条路径）。
        """
        return _view.render(self)

    def _build_strip(self, tr: Any, width: float | None = None) -> ft.Control:
        """标签栏控件树（单测与旧调用入口）；实现见视图层 ``build_strip``。"""
        return _view.build_strip(self, tr, width=width)

    def _build_body(self, tr: Any) -> ft.Control | None:
        """内容区控件树；实现见视图层 ``build_body``。"""
        return _view.build_body(self, tr)

    def _build_menu(self, index: int, tr: Any) -> tuple[ft.Control, float]:
        """右键菜单 ``(浮层内容, 菜单高度)``；实现见视图层 ``build_menu``。"""
        return _view.build_menu(self, index, tr)


def __getattr__(name: str) -> Any:
    """按需加载 ``SPEC``（PEP 562）：导入组件不会顺带构建示例。"""
    if name == "SPEC":
        from ui.layout._advanced_tabs_spec import SPEC

        globals()["SPEC"] = SPEC
        return SPEC
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted({*globals(), "SPEC"})


if __name__ == "__main__":
    from ui.core.spec import run
    from ui.layout._advanced_tabs_spec import SPEC

    run(SPEC)
