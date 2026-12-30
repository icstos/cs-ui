"""图标指南的三个实时演示：浏览器、命名变体、分类概览。

浏览器把 ``flet-icons/`` 里的「搜索 + 分类 + 两套图标集 + 点击复制」融合进文档站，
并针对页面场景重做了两处：

* **分批渲染** —— 两套合计一万余个常量，一次全建控件会拖慢首帧。这里只画当前
  结果的前 ``BATCH`` 个，上一次滚动都没发生就先把页面交出去；
* **就地反馈** —— 复制后图标与描边转成成功色、右下角亮一行“已复制”，不用弹层
  打断阅读。

数据与过滤逻辑全部在 :mod:`docs.icon_catalog`，本模块只负责“长什么样、怎么动”。
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

import flet as ft

from docs import icon_catalog, kit
from docs.icon_catalog import IconEntry
from ui import Button, Grid, format_number, use_t
from ui.core.motion import animate
from ui.core.tokens import RADIUS

#: 首屏与「再显示」的批量。96 在 1360 窗口里约 12 行，刚好一屏多一点。
BATCH = 96

_TILE_HEIGHT = 84


def _pill(
    label: str,
    *,
    active: bool,
    on_click: Callable[[ft.Event[ft.Container]], None],
    trailing: str | None = None,
) -> ft.Control:
    """工具栏里的选择钮：选中用主色底，未选中是"表面 + 描边"。"""
    foreground = ft.Colors.ON_PRIMARY_CONTAINER if active else kit.MUTED
    controls: list[ft.Control] = [
        ft.Text(
            label,
            size=12,
            weight=ft.FontWeight.W_600 if active else ft.FontWeight.W_400,
            color=foreground,
        )
    ]
    if trailing is not None:
        controls.append(
            ft.Text(
                trailing,
                size=10.5,
                color=ft.Colors.with_opacity(0.72, foreground),
            )
        )
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=11, vertical=5),
        border_radius=RADIUS["md"],
        bgcolor=ft.Colors.PRIMARY_CONTAINER if active else kit.RAISED,
        border=ft.Border.all(
            1, ft.Colors.TRANSPARENT if active else kit.BORDER
        ),
        on_click=on_click,
        ink=True,
        content=ft.Row(
            spacing=6,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=controls,
        ),
    )


def _search_box(
    value: str,
    *,
    hint: str,
    clear_tooltip: str,
    on_change: Callable[[ft.Event[ft.TextField]], None],
    on_clear: Callable[[ft.Event[ft.IconButton]], None],
) -> ft.Control:
    """整块都是输入区：图标、输入框、有内容时才出现的清空钮。"""
    return ft.Container(
        border_radius=RADIUS["md"],
        bgcolor=kit.RAISED,
        border=ft.Border.all(1, kit.BORDER),
        padding=ft.Padding.only(left=12, right=4),
        content=ft.Row(
            spacing=4,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(ft.Icons.SEARCH, size=16, color=kit.MUTED),
                ft.TextField(
                    value=value,
                    hint_text=hint,
                    expand=True,
                    dense=True,
                    border=ft.InputBorder.NONE,
                    text_size=13,
                    content_padding=ft.Padding.symmetric(vertical=10),
                    on_change=on_change,
                ),
                *(
                    [
                        ft.IconButton(
                            icon=ft.Icons.CLOSE,
                            icon_size=14,
                            icon_color=kit.MUTED,
                            tooltip=clear_tooltip,
                            on_click=on_clear,
                        )
                    ]
                    if value
                    else []
                ),
            ],
        ),
    )


@ft.component
def _tile(
    entry: IconEntry,
    *,
    copied: bool,
    on_copy: Callable[[IconEntry], object],
) -> ft.Control:
    """一个图标格子：悬停抬描边，复制后整格转成功色。"""
    hovered, set_hovered = ft.use_state(False)
    accent = kit.tone_text("success") if copied else ft.Colors.PRIMARY

    def on_hover(event: ft.Event[ft.Container]) -> None:
        set_hovered(str(event.data).lower() == "true")

    async def on_click(_event: ft.Event[ft.Container]) -> None:
        # 必须是 async 处理器：复制要等系统剪贴板，同步 lambda 返回的协程
        # 不会被调度，状态也就永远不会变成"已复制"。
        await on_copy(entry)

    return ft.Container(
        col=1,  # 组件结果不在 Grid.init 的遍历范围里，跨度得自己声明
        height=_TILE_HEIGHT,
        padding=ft.Padding.symmetric(horizontal=6, vertical=8),
        border_radius=RADIUS["md"],
        bgcolor=(
            ft.Colors.with_opacity(0.12, accent)
            if copied
            else kit.RAISED
            if not hovered
            else ft.Colors.with_opacity(0.08, ft.Colors.PRIMARY)
        ),
        border=ft.Border.all(
            1,
            accent
            if copied
            else ft.Colors.with_opacity(0.5, ft.Colors.PRIMARY)
            if hovered
            else kit.BORDER,
        ),
        animate=animate("state"),
        on_hover=on_hover,
        on_click=on_click,
        ink=True,
        tooltip=entry.key,
        content=ft.Column(
            spacing=6,
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(
                    entry.icon,
                    size=22,
                    color=accent if copied else ft.Colors.ON_SURFACE,
                ),
                ft.Text(
                    entry.name,
                    size=9.5,
                    weight=ft.FontWeight.W_500,
                    color=accent if copied else kit.MUTED,
                    no_wrap=True,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    text_align=ft.TextAlign.CENTER,
                ),
            ],
        ),
    )


def _empty_state(message: str, hint: str) -> ft.Control:
    return ft.Container(
        height=150,
        alignment=ft.Alignment.CENTER,
        content=ft.Column(
            spacing=6,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(ft.Icons.SEARCH_OFF, size=24, color=kit.MUTED),
                ft.Text(message, size=13, weight=ft.FontWeight.W_600),
                ft.Text(hint, size=11.5, color=kit.MUTED),
            ],
        ),
    )


@ft.component
def icon_browser() -> ft.Control:
    """指南页的主演示：两套图标集 × 关键词 × 类别。"""
    tr = use_t()
    set_key, set_set_key = ft.use_state("material")
    query, set_query = ft.use_state("")
    category, set_category = ft.use_state("all")
    limit, set_limit = ft.use_state(BATCH)
    copied, set_copied = ft.use_state("")
    #: 连续点两个图标时，前一个的倒计时不能把后一个的高亮提前清掉。
    latest = ft.use_ref("")

    entries = icon_catalog.catalog(set_key)
    total = len(entries)
    counts = icon_catalog.category_counts(entries)
    results = icon_catalog.search(entries, query, category)
    visible = results[:limit]

    async def copy(entry: IconEntry) -> None:
        await ft.Clipboard().set(entry.key)
        latest.current = entry.key
        set_copied(entry.key)
        await asyncio.sleep(1.6)
        if latest.current == entry.key:
            set_copied("")

    def pick_set(key: str) -> None:
        set_set_key(key)
        set_limit(BATCH)

    def on_query(event: ft.Event[ft.TextField]) -> None:
        set_query(event.control.value)
        set_limit(BATCH)

    def clear_query(_event: ft.Event[ft.IconButton]) -> None:
        set_query("")
        set_limit(BATCH)

    def on_category(event: ft.Event[ft.Dropdown]) -> None:
        set_category(event.control.value or "all")
        set_limit(BATCH)

    def load_more(_event: ft.Event[Button]) -> None:
        set_limit(limit + BATCH)

    set_pills = [
        _pill(
            tr(spec.label_key),
            active=set_key == spec.key,
            trailing=format_number(len(icon_catalog.catalog(spec.key))),
            on_click=lambda _event, key=spec.key: pick_set(key),
        )
        for spec in icon_catalog.ICON_SETS
    ]

    options = [
        ft.DropdownOption(
            key="all",
            text=tr("icon.category.all", n=format_number(total)),
            leading_icon=ft.Icons.APPS,
        ),
        *[
            ft.DropdownOption(
                key=key,
                text=f"{tr(f'icon.cat.{key}')} ({format_number(counts[key])})",
                leading_icon=icon_catalog.CATEGORY_ICONS[key],
            )
            for key in icon_catalog.CATEGORY_KEYS
        ],
    ]

    remaining = len(results) - len(visible)

    return ft.Column(
        spacing=12,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[
            ft.Row(
                spacing=8,
                run_spacing=8,
                wrap=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    *set_pills,
                    ft.Container(width=4),
                    ft.Dropdown(
                        value=category,
                        options=options,
                        label=tr("icon.category"),
                        width=190,
                        dense=True,
                        text_size=13,
                        on_select=on_category,
                    ),
                ],
            ),
            _search_box(
                query,
                hint=tr("icon.search.hint"),
                clear_tooltip=tr("icon.search.clear"),
                on_change=on_query,
                on_clear=clear_query,
            ),
            ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(
                        tr(
                            "icon.count",
                            n=format_number(len(results)),
                            total=format_number(total),
                        ),
                        size=11,
                        color=kit.MUTED,
                    ),
                    ft.Container(expand=True),
                    *(
                        [
                            ft.Row(
                                spacing=5,
                                tight=True,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(
                                        ft.Icons.CHECK_CIRCLE,
                                        size=13,
                                        color=kit.tone_text("success"),
                                    ),
                                    ft.Text(
                                        tr("icon.copied"),
                                        size=11,
                                        weight=ft.FontWeight.W_600,
                                        color=kit.tone_text("success"),
                                    ),
                                ],
                            )
                        ]
                        if copied
                        else [
                            ft.Text(
                                tr("icon.copy_hint"),
                                size=10.5,
                                color=kit.MUTED,
                            )
                        ]
                    ),
                ],
            ),
            (
                Grid(
                    min_col_width=94,
                    max_cols=8,
                    gap=8,
                    run_gap=8,
                    controls=[
                        _tile(
                            entry,
                            copied=copied == entry.key,
                            on_copy=copy,
                        )
                        for entry in visible
                    ],
                )
                if visible
                else _empty_state(tr("icon.empty"), tr("icon.empty_hint"))
            ),
            *(
                [
                    ft.Row(
                        alignment=ft.MainAxisAlignment.CENTER,
                        controls=[
                            Button(
                                tr("icon.load_more", n=format_number(
                                    min(BATCH, remaining)
                                )),
                                plain=True,
                                icon=ft.Icons.EXPAND_MORE,
                                on_click=load_more,
                            )
                        ],
                    )
                ]
                if remaining
                else []
            ),
        ],
    )


@ft.component
def variant_specimen() -> ft.Control:
    """同一语义的四种风格：只展示 flet 里真实存在的后缀。"""
    tr = use_t()
    family, set_family = ft.use_state(icon_catalog.FEATURED_FAMILIES[0])

    families = [
        base
        for base in icon_catalog.FEATURED_FAMILIES
        if all(entry is not None for _style, entry in icon_catalog.variants(base))
    ]
    active = family if family in families else (families[0] if families else "")
    styles = icon_catalog.variants(active) if active else ()

    tiles = [
        ft.Container(
            height=96,
            padding=ft.Padding.all(10),
            border_radius=RADIUS["md"],
            bgcolor=kit.RAISED,
            border=ft.Border.all(1, kit.BORDER),
            content=ft.Column(
                spacing=7,
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(entry.icon, size=28),
                    ft.Text(tr(f"icon.style.{style}"), size=11.5, weight=ft.FontWeight.W_600),
                    ft.Text(
                        entry.name,
                        size=9,
                        color=kit.MUTED,
                        no_wrap=True,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                ],
            ),
        )
        for style, entry in styles
        if entry is not None
    ]

    return kit.surface(
        padding=16,
        content=ft.Column(
            spacing=12,
            controls=[
                ft.Row(
                    spacing=6,
                    run_spacing=6,
                    wrap=True,
                    controls=[
                        _pill(
                            base,
                            active=base == active,
                            on_click=lambda _event, value=base: set_family(value),
                        )
                        for base in families
                    ],
                ),
                kit.hairline(),
                Grid(min_col_width=110, max_cols=4, controls=tiles),
                ft.Text(
                    f"{icon_catalog.icon_set('material').scope}.{active}",
                    size=10.5,
                    color=kit.MUTED,
                    selectable=True,
                ),
            ],
        ),
    )


@ft.component
def category_overview() -> ft.Control:
    """16 个语义类别的实际数量 —— 看图例，也看“其他”占多少。"""
    tr = use_t()
    entries = icon_catalog.catalog("material")
    counts = icon_catalog.category_counts(entries)

    chips = [
        ft.Container(
            padding=ft.Padding.symmetric(horizontal=10, vertical=7),
            border_radius=RADIUS["md"],
            bgcolor=kit.RAISED,
            border=ft.Border.all(1, kit.BORDER),
            content=ft.Row(
                spacing=7,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(
                        icon_catalog.CATEGORY_ICONS[key],
                        size=14,
                        color=ft.Colors.PRIMARY,
                    ),
                    ft.Text(tr(f"icon.cat.{key}"), size=11.5, weight=ft.FontWeight.W_500),
                    ft.Text(
                        format_number(counts[key]),
                        size=10.5,
                        color=kit.MUTED,
                    ),
                ],
            ),
        )
        for key in icon_catalog.CATEGORY_KEYS
    ]

    return kit.surface(
        padding=16,
        content=ft.Column(
            spacing=10,
            controls=[
                ft.Row(spacing=8, run_spacing=8, wrap=True, controls=chips),
                ft.Text(
                    tr(
                        "icon.categories.note",
                        n=format_number(counts["other"]),
                        total=format_number(len(entries)),
                    ),
                    size=10.5,
                    color=kit.MUTED,
                    style=ft.TextStyle(height=1.6),
                ),
            ],
        ),
    )


__all__ = ["category_overview", "icon_browser", "variant_specimen"]