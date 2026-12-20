"""组件总览：九张分类卡片 + 规模感。"""

from __future__ import annotations

import flet as ft

from docs import kit, search
from docs.blocks import Custom, Doc, p
from docs.site import (
    CATEGORIES,
    CATEGORY_ROLE,
    COMPONENT_COUNTS,
    COMPONENT_TOTAL,
    PAGES,
    SAMPLE_NAMES,
)
from ui import Button, use_t


def _stat(value: str, label: str) -> ft.Control:
    """一格数据：数值在上、标签在下，在所在列里居中。

    注意别把 ``expand`` 塞进可换行的 ``Row`` —— ``wrap`` 与 ``expand`` 互斥，
    结果还是靠左挤成一团。宽度均分交给 ``ResponsiveRow`` 的列来算。
    """
    return ft.Column(
        spacing=3,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.Text(
                value,
                size=28,
                weight=ft.FontWeight.W_800,
                style=ft.TextStyle(height=1.15, letter_spacing=-0.5),
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Text(
                label,
                size=12,
                color=kit.MUTED,
                text_align=ft.TextAlign.CENTER,
            ),
        ],
    )


@ft.component
def _stats() -> ft.Control:
    """顶部的规模数据条。

    五格等分整行（虚拟列 10：整行每格 2 列 = 5 格，窄屏每格 5 列 = 2 格一行），
    每格内容在列内居中 —— 宽屏不再是一排靠左的文字，窄屏折行时也均衡。
    """
    tr = use_t()
    entries: tuple[tuple[str, str], ...] = (
        (str(COMPONENT_TOTAL), tr("comp.stats.components")),
        (str(len(CATEGORIES)), tr("comp.stats.categories")),
        ("3", tr("comp.stats.languages")),
        ("100%", tr("comp.stats.typed")),
        ("3.12+", tr("comp.stats.python")),
    )
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=12, vertical=20),
        border_radius=kit.RADIUS_CARD,
        bgcolor=kit.SURFACE,
        border=ft.Border.all(1, kit.BORDER),
        content=ft.ResponsiveRow(
            columns=10,
            spacing=0,
            run_spacing=18,
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Container(
                    col={"xs": 5, "md": 2},
                    padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                    content=_stat(value, label),
                )
                for value, label in entries
            ],
        ),
    )


@ft.component
def _card(slug: str) -> ft.Control:
    tr = use_t()
    page = ft.context.page
    meta = PAGES[slug]
    role = CATEGORY_ROLE[slug]
    return ft.Container(
        col={"xs": 12, "sm": 6, "lg": 4},
        content=kit.hover_card(
            on_click=lambda _e: page.navigate(meta.route),
            padding=18,
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Row(
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            kit.icon_tile(meta.icon, tone=role),
                            ft.Container(expand=True),
                            ft.Container(
                                padding=ft.Padding.symmetric(horizontal=7, vertical=1),
                                border_radius=999,
                                bgcolor=kit.RAISED,
                                content=ft.Text(
                                    str(COMPONENT_COUNTS[slug]),
                                    size=10,
                                    color=kit.MUTED,
                                    weight=ft.FontWeight.W_700,
                                ),
                            ),
                        ],
                    ),
                    ft.Text(tr(meta.title_key), size=15, weight=ft.FontWeight.W_700),
                    ft.Text(
                        tr(meta.desc_key),
                        size=12,
                        color=kit.MUTED,
                        style=ft.TextStyle(height=1.6),
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    ft.Text(
                        " · ".join(SAMPLE_NAMES[slug]),
                        size=10.5,
                        color=kit.MUTED,
                        style=ft.TextStyle(letter_spacing=0.1),
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                ],
            ),
        ),
    )


@ft.component
def _grid() -> ft.Control:
    return ft.ResponsiveRow(
        columns=12,
        spacing=14,
        run_spacing=14,
        controls=[_card(slug) for slug in CATEGORIES],
    )


@ft.component
def _search_cta() -> ft.Control:
    tr = use_t()
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=22, vertical=18),
        border_radius=kit.RADIUS_CARD,
        bgcolor=ft.Colors.PRIMARY_CONTAINER,
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
            run_spacing=14,
            controls=[
                ft.Column(
                    spacing=4,
                    controls=[
                        ft.Text(
                            tr("comp.search.title"),
                            size=15,
                            weight=ft.FontWeight.W_700,
                            color=ft.Colors.ON_PRIMARY_CONTAINER,
                        ),
                        ft.Text(
                            tr("comp.search.desc"),
                            size=12,
                            color=ft.Colors.ON_PRIMARY_CONTAINER,
                        ),
                    ],
                ),
                Button(
                    tr("comp.search.button"),
                    icon=ft.Icons.SEARCH,
                    is_primary=True,
                    on_click=lambda _e: search.open_search(),
                    style=ft.ButtonStyle(
                        bgcolor=ft.Colors.ON_PRIMARY_CONTAINER,
                        color=ft.Colors.PRIMARY_CONTAINER,
                    ),
                ),
            ],
        ),
    )


GALLERY: Doc = (
    p("comp.intro"),
    Custom(_stats),
    Custom(_grid),
    Custom(_search_cta),
)
