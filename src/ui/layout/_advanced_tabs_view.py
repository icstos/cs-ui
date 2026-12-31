"""高级标签页的视图层：把状态机的当前状态画成 Flet 控件树。

这一层只读状态（``tabs._items`` / ``tabs._scroll`` / ``tabs._drag_*`` …），
不改状态、不发回调；所有点击 / 拖拽回调都指向公开组件模块 ``advanced_tabs.py``
里的状态机方法。拆出来的目的：状态机单测不用构造控件树，视图调整不改状态迁移。

结构：
* :func:`render` —— 组件 ``ui()`` 的渲染入口（订阅语言、挂右键菜单浮层）；
* 标签栏：``build_strip`` / ``build_viewport`` / ``drag_zone`` / ``tab_stack`` /
  ``face`` / ``normal_content`` / ``pinned_content`` / ``close_button`` …
* 内容区与右键菜单：``build_body`` / ``build_menu`` / ``menu_row`` …
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any

import flet as ft

from ui.core.float_layer import use_float_layer
from ui.core.i18n import use_t
from ui.core.motion import animate
from ui.core.tokens import (
    FONT_SIZE,
    ICON_SIZE,
    RADIUS,
    SPACE,
    disabled_layer,
    elevation,
    selected_layer,
    state_layer,
)
from ui.layout.advanced_tabs_logic import (
    ARROW_WIDTH,
    BUTTON_ICON,
    GAP,
    LOADING_SIZE,
    MENU_HEIGHT,
    MENU_ITEM_HEIGHT,
    MENU_PAD,
    MENU_SEP_HEIGHT,
    MENU_WIDTH,
    NEW_BUTTON_WIDTH,
    PINNED_ICON,
    SCROLL_STEP,
    SMALL_ICON,
    TAB_ICON,
    TAB_PAD_X,
    UNREAD_DOT,
    menu_state,
)

if TYPE_CHECKING:
    from ui.layout.advanced_tabs import AdvancedTabs, TabItem


# ---------------------------------------------------------------------------
# 悬停态 token：同一条 hover 事件通道按 token 区分悬停的是哪个热区
# ---------------------------------------------------------------------------
def _tab_token(key: str) -> str:
    return f"tab:{key}"


def _close_token(key: str) -> str:
    return f"close:{key}"


def _mute_token(key: str) -> str:
    return f"mute:{key}"


# ---------------------------------------------------------------------------
# 样式值对象（热路径反复使用：每个标签 / 每次重绘都是同一份）
# ---------------------------------------------------------------------------
TOP_ROUND = ft.BorderRadius(
    top_left=RADIUS["lg"],
    top_right=RADIUS["lg"],
    bottom_left=0,
    bottom_right=0,
)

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


# ---------------------------------------------------------------------------
# 渲染
# ---------------------------------------------------------------------------
def render(tabs: AdvancedTabs) -> ft.Control:
    """构建高级标签页。

    ``@ft.memo``：父组件重渲染（与标签无关的 App 状态变化）时 props 仍是
    同一个 ``tabs``，跳过整棵标签栏重建；组件状态变化走 observable →
    ``is_dirty`` → 照常重渲染（memo 只拦「父级重跑」这一条路径）。
    """
    tr = use_t()
    page = ft.context.page
    menu_show = bool(tabs._menu_open and tabs._menu_key is not None)
    menu_content: ft.Control = ft.Container()
    menu_height = MENU_HEIGHT
    if menu_show:
        menu_index = tabs._index_of(tabs._menu_key)
        if menu_index >= 0:
            # 菜单只在展开时才构建：右键菜单关闭是常态，收起着不该每帧重造。
            menu_content, menu_height = build_menu(tabs, menu_index, tr)
        else:
            menu_show = False
    menu_left, menu_top = (
        tabs._menu_origin(page, menu_height) if menu_show else (0.0, 0.0)
    )
    use_float_layer(
        page=page,
        visible=menu_show,
        left=menu_left,
        top=menu_top,
        content=menu_content,
        on_dismiss=tabs._close_menu,
        escape_dismiss=True,
    )
    if tabs.content_height is None:
        # 仅标签栏模式：不画内容区，也不套内容卡片的圆角外框 —— 内容归调用方。
        return build_strip(tabs, tr, width=tabs.width)
    return ft.Container(
        width=tabs.width,
        bgcolor=ft.Colors.SURFACE,
        border=_CONTENT_BORDER,
        border_radius=_CONTENT_RADIUS,
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
        content=ft.Column(
            spacing=0,
            tight=True,
            controls=[build_strip(tabs, tr), build_body(tabs, tr)],
        ),
    )


def build_strip(tabs: AdvancedTabs, tr: Any, width: float | None = None) -> ft.Control:
    layout = tabs._layout()
    overflow = tabs._viewport_w > 0 and layout.total_width > tabs._viewport_w + 0.5
    max_scroll = max(0.0, layout.total_width - tabs._viewport_w)
    at_start = tabs._scroll <= 0.5
    at_end = tabs._scroll >= max_scroll - 0.5
    controls: list[ft.Control] = []
    if overflow:
        controls.append(arrow(tabs, -1, at_start, tr))
    controls.append(build_viewport(tabs, layout, tr))
    if overflow:
        controls.append(arrow(tabs, 1, at_end, tr))
    if tabs.on_new_tab is not None:
        controls.append(new_button(tabs, tr))
    return ft.Container(
        width=width,
        # 栏高 = 标签本体高 + 1px 底边线：Container 的边框会占掉内容盒，
        # 多加这 1px，行内容才拿得到完整的 tab_height（标签底边与栏底线
        # 精确对齐、不溢出 1px）。
        height=tabs._strip_height,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        border=_STRIP_BORDER,
        content=ft.Row(
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=controls,
        ),
    )


def build_viewport(tabs: AdvancedTabs, layout: Any, tr: Any) -> ft.Control:
    # 空白区的双击新建：没有 on_new_tab 时必须是普通 Container ——
    # Flet 的 GestureDetector 不允许所有事件都为空（会画一条红色错误条）。
    # 注意：跨实例拖放的 DragTarget 只能作为 Stack 子项（带定位字段）内部
    # 的填充控件 —— 直接把它包在 viewport 外层（expand=True）会让 Flutter
    # 下标签栏视口宽度塌成 0，整个标签栏的标签全部看不见（拆分模式标签消失）。
    def _blank_core() -> ft.Control:
        if tabs.on_new_tab is not None:
            return ft.GestureDetector(
                expand=True,
                on_double_tap=lambda _e: tabs._fire_new(),
                content=ft.Container(expand=True, bgcolor=ft.Colors.TRANSPARENT),
            )
        return ft.Container(expand=True, bgcolor=ft.Colors.TRANSPARENT)

    if tabs.drag_group and tabs.on_tab_drop is not None:
        blank: ft.Control = ft.Container(
            left=0,
            top=0,
            right=0,
            bottom=0,
            content=ft.DragTarget(
                expand=True,
                group=tabs._zone_group(False),
                on_move=tabs._on_blank_move,
                on_leave=tabs._on_blank_leave,
                on_accept=tabs._on_blank_accept,
                content=_blank_core(),
            ),
        )
    elif tabs.on_new_tab is not None:
        blank = ft.GestureDetector(
            left=0,
            top=0,
            right=0,
            bottom=0,
            on_double_tap=lambda _e: tabs._fire_new(),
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
        divider_h = tabs._divider_height
        top = (tabs.tab_height - divider_h) // 2
        children.append(
            ft.Container(
                left=layout.divider_x - tabs._scroll,
                top=top,
                width=1,
                height=divider_h,
                bgcolor=ft.Colors.OUTLINE_VARIANT,
                animate_position=animate("move"),
            )
        )
    widths = {item.key: tabs._width_of(item) for item in tabs._items}
    for item in tabs._items:
        width = widths[item.key]
        children.append(
            ft.Container(
                left=layout.positions[item.key] - tabs._scroll,
                top=0,
                width=width,
                height=tabs.tab_height,
                animate_position=animate("move"),
                content=drag_zone(tabs, item, width, tr),
            )
        )
    return ft.Container(
        expand=True,
        height=tabs.tab_height,
        bgcolor=selected_layer("subtle") if tabs._drop_blank else None,
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
        on_size_change=tabs._on_viewport_resize,
        size_change_interval=0,
        content=ft.GestureDetector(
            on_scroll=tabs._on_wheel,
            content=ft.Stack(
                height=tabs.tab_height,
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                controls=children,
            ),
        ),
    )


def drag_zone(tabs: AdvancedTabs, item: TabItem, width: float, tr: Any) -> ft.Control:
    group = tabs._zone_group(item.pinned)
    key = item.key
    return ft.DragTarget(
        group=group,
        on_accept=lambda e, k=key: tabs._on_accept(k, e),
        on_move=lambda e, k=key: tabs._on_move(k, e),
        on_leave=lambda e, k=key: tabs._on_leave(k, e),
        content=ft.Draggable(
            group=group,
            data=key,
            axis=ft.Axis.HORIZONTAL,
            affinity=ft.Axis.HORIZONTAL,
            max_simultaneous_drags=1,
            on_drag_start=lambda e, k=key: tabs._on_drag_start(k, e),
            on_drag_complete=lambda e, k=key: tabs._on_drag_complete(k, e),
            content_when_dragging=drag_placeholder(tabs, width),
            content_feedback=drag_feedback(tabs, item, width, tr),
            content=ft.GestureDetector(
                on_tap=lambda e, k=key: tabs._select_click(k),
                on_secondary_tap_down=lambda e, k=key: tabs._open_menu(k, e),
                mouse_cursor=ft.MouseCursor.CLICK,
                content=tab_stack(tabs, item, width, tr),
            ),
        ),
    )


def drag_placeholder(tabs: AdvancedTabs, width: float) -> ft.Control:
    return ft.Container(
        width=width,
        height=tabs.tab_height,
        bgcolor=selected_layer("subtle"),
        border=_PLACEHOLDER_BORDER,
        border_radius=TOP_ROUND,
    )


def drag_feedback(tabs: AdvancedTabs, item: TabItem, width: float, tr: Any) -> ft.Control:
    return ft.Container(
        width=width,
        height=tabs.tab_height,
        opacity=0.68,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        border=_FEEDBACK_BORDER,
        border_radius=_FEEDBACK_RADIUS,
        padding=_FEEDBACK_PAD,
        shadow=elevation(3),
        alignment=ft.Alignment.CENTER_LEFT,
        content=preview_content(tabs, item, tr),
    )


def preview_content(tabs: AdvancedTabs, item: TabItem, tr: Any) -> ft.Control:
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


def tab_stack(tabs: AdvancedTabs, item: TabItem, width: float, tr: Any) -> ft.Control:
    key = item.key
    active = tabs.active_key == key
    hovered = tabs._hover == _tab_token(key)
    closable = tabs._closable(item)
    face = build_face(tabs, 
        item, width, tr, active=active, hovered=hovered, closable=closable
    )
    before = tabs._drop_key == key and tabs._drop_side == "before"
    after = tabs._drop_key == key and tabs._drop_side == "after"
    controls: list[ft.Control] = [face]
    # 指示线只在拖拽经过这一项时才挂：平时两个 tabs 共 4 个空 Container
    # 也会被序列化下发，纯属占位浪费。
    if before:
        controls.append(
            ft.Container(
                width=3,
                height=tabs.tab_height,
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
                height=tabs.tab_height,
                left=width - 3,
                top=0,
                bgcolor=ft.Colors.PRIMARY,
                border_radius=_MARKER_RADIUS,
            )
        )
    return ft.Stack(
        width=width,
        height=tabs.tab_height,
        clip_behavior=ft.ClipBehavior.NONE,
        controls=controls,
    )


def build_face(
    tabs: AdvancedTabs,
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
        content = pinned_content(tabs, 
            item, tr, closable, icon_color, fg, hovered, active
        )
        padding = _PINNED_PADDING if closable else _PINNED_PADDING_NONE
    else:
        content = normal_content(tabs, 
            item, tr, closable, fg, icon_color, hovered, active
        )
        padding = _TAB_PADDING
    return ft.Container(
        width=width,
        height=tabs.tab_height,
        bgcolor=bgcolor,
        border=face_border,
        border_radius=TOP_ROUND,
        padding=padding,
        animate=animate("state"),
        tooltip=item.tooltip or (item.title if item.pinned else None),
        on_hover=lambda e, k=key: tabs._hover_event(_tab_token(k), e),
        content=content,
    )


def normal_content(
    tabs: AdvancedTabs,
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
        controls.append(mute_button(tabs, item, tr, active, hovered))
    if closable:
        controls.append(close_button(tabs, item, tr, active, hovered))
    return ft.Row(
        spacing=GAP,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=controls,
    )


def pinned_content(
    tabs: AdvancedTabs,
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
            close_button(tabs, item, tr, active, hovered, compact=True),
        ],
    )


def close_button(
    tabs: AdvancedTabs,
    item: TabItem,
    tr: Any,
    active: bool,
    tab_hovered: bool,
    *,
    compact: bool = False,
) -> ft.Control:
    token = _close_token(item.key)
    hovered = tabs._hover == token
    color = (
        ft.Colors.ON_SURFACE
        if (hovered or tab_hovered or active)
        else ft.Colors.ON_SURFACE_VARIANT
    )
    size = tabs._close_box - 4 if compact else tabs._close_box
    return ft.Container(
        width=size,
        height=size,
        border_radius=ft.BorderRadius.all(RADIUS["full"]),
        alignment=ft.Alignment.CENTER,
        bgcolor=state_layer("hover") if hovered else None,
        ink=True,
        tooltip=tr("ui.tabs.close_tab", title=item.title),
        on_click=lambda _e, k=item.key: tabs._close_click(k),
        on_hover=lambda e, t=token: tabs._hover_event(t, e),
        content=ft.Icon(ft.Icons.CLOSE, size=SMALL_ICON, color=color),
    )


def mute_button(
    tabs: AdvancedTabs,
    item: TabItem,
    tr: Any,
    active: bool,
    tab_hovered: bool,
) -> ft.Control:
    token = _mute_token(item.key)
    hovered = tabs._hover == token
    color = (
        ft.Colors.ON_SURFACE
        if (hovered or tab_hovered or (active and not item.is_muted))
        else ft.Colors.ON_SURFACE_VARIANT
    )
    icon = ft.Icons.VOLUME_OFF if item.is_muted else ft.Icons.VOLUME_UP
    tip = tr("ui.tabs.unmute") if item.is_muted else tr("ui.tabs.mute")
    return ft.Container(
        width=tabs._close_box,
        height=tabs._close_box,
        border_radius=ft.BorderRadius.all(RADIUS["full"]),
        alignment=ft.Alignment.CENTER,
        bgcolor=state_layer("hover") if hovered else None,
        ink=True,
        tooltip=tip,
        on_click=lambda _e, k=item.key: tabs._mute_click(k),
        on_hover=lambda e, t=token: tabs._hover_event(t, e),
        content=ft.Icon(icon, size=TAB_ICON, color=color),
    )


def arrow(tabs: AdvancedTabs, direction: int, disabled: bool, tr: Any) -> ft.Control:
    token = "scroll-left" if direction < 0 else "scroll-right"
    hovered = tabs._hover == token and not disabled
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
        height=tabs._button_height,
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        alignment=ft.Alignment.CENTER,
        bgcolor=state_layer("hover") if hovered else None,
        ink=True,
        tooltip=label,
        on_click=(
            None
            if disabled
            else (lambda _e, d=direction: tabs._scroll_by(d * SCROLL_STEP))
        ),
        on_hover=None if disabled else (lambda e, t=token: tabs._hover_event(t, e)),
        content=ft.Icon(icon, size=BUTTON_ICON, color=color),
    )


def new_button(tabs: AdvancedTabs, tr: Any) -> ft.Control:
    token = "new-tab"
    hovered = tabs._hover == token
    return ft.Container(
        width=NEW_BUTTON_WIDTH,
        height=tabs._button_height,
        margin=ft.Margin.symmetric(horizontal=4),
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        alignment=ft.Alignment.CENTER,
        bgcolor=state_layer("hover") if hovered else None,
        ink=True,
        tooltip=tr("ui.tabs.new"),
        on_click=lambda _e: tabs._fire_new(),
        on_hover=lambda e: tabs._hover_event(token, e),
        content=ft.Icon(
            ft.Icons.ADD,
            size=ICON_SIZE["lg"],
            color=(
                ft.Colors.ON_SURFACE if hovered else ft.Colors.ON_SURFACE_VARIANT
            ),
        ),
    )


def build_body(tabs: AdvancedTabs, tr: Any) -> ft.Control | None:
    if tabs.content_height is None:
        return None  # 仅标签栏模式：内容区不归本组件管
    if not tabs._items:
        return ft.Container(
            height=tabs.content_height,
            alignment=ft.Alignment.CENTER,
            content=ft.Text(
                tr("ui.tabs.empty"),
                size=FONT_SIZE["body"],
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
        )
    active = tabs.active_key
    panels: list[ft.Control] = []
    for item in tabs._items:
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
        height=tabs.content_height,
        padding=ft.Padding.all(tabs.content_padding),
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
        content=ft.Stack(
            expand=True,
            fit=ft.StackFit.EXPAND,
            controls=panels,
        ),
    )


def build_menu(tabs: AdvancedTabs, index: int, tr: Any) -> tuple[ft.Control, float]:
    """右键菜单：返回 ``(浮层内容, 菜单高度)``。高度用来把菜单夹在视口内。

    给了 ``menu_items`` → 整份用调用方给的条目（``None`` = 分隔线）；
    否则是内置五项（关闭当前 / 其他 / 右侧 / 左侧 / 固定），禁用态自动推导。
    """
    item = tabs._items[index]
    if tabs.menu_items is not None:
        rows: list[ft.Control] = []
        height = 2 * MENU_PAD
        for entry in tabs.menu_items(replace(item), index):
            if entry is None:
                rows.append(menu_separator())
                height += MENU_SEP_HEIGHT
                continue
            rows.append(
                menu_row(
                    entry.label,
                    entry.icon,
                    entry.disabled,
                    lambda _e, it=entry: tabs._menu_item_click(it),
                )
            )
            height += MENU_ITEM_HEIGHT
        return menu_panel(rows), height
    state = menu_state(tabs._keys(), index, tabs._closable_keys())
    rows = [
        menu_row(
            tr("ui.tabs.close"),
            ft.Icons.CLOSE,
            state.close,
            lambda _e: tabs._menu_action("close"),
        ),
        menu_row(
            tr("ui.tabs.close_others"),
            ft.Icons.DESELECT,
            state.close_others,
            lambda _e: tabs._menu_action("close_others"),
        ),
        menu_row(
            tr("ui.tabs.close_right"),
            ft.Icons.KEYBOARD_DOUBLE_ARROW_RIGHT,
            state.close_right,
            lambda _e: tabs._menu_action("close_right"),
        ),
        menu_row(
            tr("ui.tabs.close_left"),
            ft.Icons.KEYBOARD_DOUBLE_ARROW_LEFT,
            state.close_left,
            lambda _e: tabs._menu_action("close_left"),
        ),
        menu_separator(),
        menu_row(
            tr("ui.tabs.unpin") if item.pinned else tr("ui.tabs.pin"),
            ft.Icons.PUSH_PIN if item.pinned else ft.Icons.PUSH_PIN_OUTLINED,
            state.pin,
            lambda _e: tabs._menu_action("pin"),
        ),
    ]
    return menu_panel(rows), MENU_HEIGHT


def menu_panel(rows: list[ft.Control]) -> ft.Control:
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


def menu_separator() -> ft.Control:
    return ft.Divider(
        height=MENU_SEP_HEIGHT,
        thickness=1,
        color=ft.Colors.OUTLINE_VARIANT,
        leading_indent=8,
        trailing_indent=8,
    )


def menu_row(label: str,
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
