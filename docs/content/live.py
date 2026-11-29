"""指南页里的实时演示：主题切换、语言切换、令牌速查。

这些演示都直接读写框架的全局状态（``use_theme()`` / ``use_i18n()``），
所以正文里说"切换后立即生效"是可以当场验证的。
"""

from __future__ import annotations

import datetime as dt

import flet as ft

from docs import kit
from ui import (
    PRIMARY_SEEDS,
    RADIUS,
    SPACE,
    Button,
    Grid,
    Header_1,
    Header_2,
    Header_3,
    Header_4,
    Header_5,
    Header_6,
    Input,
    Quote,
    accent_fill,
    accent_on,
    accent_soft,
    accent_text,
    disabled_layer,
    format_date,
    format_list,
    format_number,
    selected_layer,
    semantic,
    state_layer,
    use_i18n,
    use_t,
)
from ui.core import fonts, typography
from ui.core.color import categorical, ramp
from ui.core.theme import use_theme
from ui.core.tokens import ACCENT_ROLES

_MODES: tuple[str, ...] = ("system", "light", "dark")


def _pill(label: str, *, active: bool, on_click) -> ft.Control:
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=11, vertical=5),
        border_radius=8,
        bgcolor=ft.Colors.PRIMARY_CONTAINER if active else kit.RAISED,
        border=ft.Border.all(1, ft.Colors.TRANSPARENT if active else kit.BORDER),
        on_click=on_click,
        ink=True,
        content=ft.Text(
            label,
            size=12,
            weight=ft.FontWeight.W_600 if active else ft.FontWeight.W_400,
            color=ft.Colors.ON_PRIMARY_CONTAINER if active else kit.MUTED,
        ),
    )


@ft.component
def theme_playground() -> ft.Control:
    """模式 + 主色 + 一块跟随变色的预览。"""
    theme = use_theme()
    tr = use_t()
    name = kit.use_stable(
        lambda: Input(
            label=tr("theme.live.input"), value=tr("theme.live.value"), width=240
        )
    )

    swatches = ft.Row(
        spacing=8,
        wrap=True,
        controls=[
            ft.Container(
                width=24,
                height=24,
                border_radius=7,
                bgcolor=seed,
                tooltip=tr(f"ui.theme.seeds.{key}"),
                border=ft.Border.all(
                    2,
                    ft.Colors.ON_SURFACE
                    if theme.primary.lower() == seed.lower()
                    else ft.Colors.TRANSPARENT,
                ),
                on_click=lambda _e, value=seed: theme.set_primary(value),
            )
            for key, seed in PRIMARY_SEEDS.items()
        ],
    )

    return kit.surface(
        padding=18,
        content=ft.Column(
            spacing=16,
            controls=[
                ft.Row(
                    spacing=6,
                    controls=[
                        _pill(
                            tr(f"theme.mode.{mode}"),
                            active=theme.mode == mode,
                            on_click=lambda _e, value=mode: theme.set_mode(value),
                        )
                        for mode in _MODES
                    ],
                ),
                ft.Column(
                    spacing=7,
                    controls=[
                        ft.Text(tr("theme.live.primary"), size=11, color=kit.MUTED),
                        swatches,
                    ],
                ),
                kit.hairline(),
                name.ui(),
                ft.Row(
                    spacing=8,
                    controls=[
                        Button(tr("theme.live.action"), is_primary=True),
                        Button(tr("theme.live.secondary"), plain=True),
                    ],
                ),
            ],
        ),
    )


@ft.component
def locale_playground() -> ft.Control:
    """语言 + 三种格式化输出 + 一个"切语言不丢内容"的输入框。"""
    i18n = use_i18n()
    tr = use_t()
    name = kit.use_stable(
        lambda: Input(
            label=tr("i18n.live.input"), value=tr("i18n.live.value"), width=240
        )
    )

    today = dt.date(2026, 9, 26)
    rows: tuple[tuple[str, str], ...] = (
        ("i18n.live.date", format_date(today, long=True)),
        ("i18n.live.number", format_number(1_287_640)),
        ("i18n.live.list", format_list(["A", "B", "C"])),
        ("i18n.live.time", format_date(today)),
    )

    return kit.surface(
        padding=18,
        content=ft.Column(
            spacing=16,
            controls=[
                ft.Row(
                    spacing=6,
                    wrap=True,
                    controls=[
                        _pill(
                            language.native_name,
                            active=language.code == i18n.locale,
                            on_click=lambda _e, code=language.code: i18n.set_locale(
                                code
                            ),
                        )
                        for language in i18n.languages()
                    ],
                ),
                ft.Column(
                    spacing=8,
                    controls=[
                        ft.Row(
                            spacing=10,
                            controls=[
                                ft.Text(tr(key), size=11.5, color=kit.MUTED, width=96),
                                ft.Text(
                                    value,
                                    size=12.5,
                                    weight=ft.FontWeight.W_500,
                                    selectable=True,
                                ),
                            ],
                        )
                        for key, value in rows
                    ],
                ),
                kit.hairline(),
                name.ui(),
            ],
        ),
    )


@ft.component
def semantic_palette() -> ft.Control:
    """语义色：深浅模式下都保证可读的一组状态色。"""
    use_theme()
    tr = use_t()
    roles = ("success", "warning", "danger", "info", "neutral")
    return ft.Row(
        spacing=8,
        wrap=True,
        controls=[
            ft.Container(
                width=92,
                padding=ft.Padding.symmetric(vertical=10),
                border_radius=10,
                bgcolor=ft.Colors.with_opacity(0.12, semantic(role)),
                border=ft.Border.all(1, ft.Colors.with_opacity(0.28, semantic(role))),
                content=ft.Column(
                    spacing=6,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(
                            width=26,
                            height=4,
                            border_radius=2,
                            bgcolor=semantic(role),
                        ),
                        ft.Text(
                            tr(f"theme.role.{role}"),
                            size=11.5,
                            weight=ft.FontWeight.W_600,
                        ),
                    ],
                ),
            )
            for role in roles
        ],
    )


@ft.component
def token_scales() -> ft.Control:
    """间距与圆角刻度：不用背数字，看一眼就知道该用哪一档。"""
    tr = use_t()
    spaces = ("1", "2", "3", "4", "6", "8")
    radii = ("xs", "sm", "md", "lg", "xl")
    return ft.Column(
        spacing=14,
        controls=[
            ft.Column(
                spacing=6,
                controls=[
                    ft.Text(tr("theme.token.space"), size=11.5, color=kit.MUTED),
                    ft.Row(
                        spacing=10,
                        wrap=True,
                        controls=[
                            ft.Column(
                                spacing=3,
                                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Container(
                                        width=SPACE[key],
                                        height=SPACE[key],
                                        bgcolor=ft.Colors.PRIMARY,
                                        border_radius=2,
                                    ),
                                    ft.Text(key, size=9.5, color=kit.MUTED),
                                ],
                            )
                            for key in spaces
                        ],
                    ),
                ],
            ),
            ft.Column(
                spacing=6,
                controls=[
                    ft.Text(tr("theme.token.radius"), size=11.5, color=kit.MUTED),
                    ft.Row(
                        spacing=10,
                        wrap=True,
                        run_spacing=10,
                        controls=[
                            ft.Container(
                                width=46,
                                height=34,
                                bgcolor=ft.Colors.SECONDARY_CONTAINER,
                                border_radius=RADIUS[key],
                                alignment=ft.Alignment.CENTER,
                                content=ft.Text(key, size=10, color=kit.MUTED),
                            )
                            for key in radii
                        ],
                    ),
                ],
            ),
        ],
    )


@ft.component
def color_role_playground() -> ft.Control:
    """同一个强调角色在实底、前景、文字与淡底中的四种取色。"""
    use_theme()
    tr = use_t()
    selected, set_selected = ft.use_state("primary")
    roles = ACCENT_ROLES
    specs = (
        ("color.usage.fill", accent_fill(selected), accent_on(selected)),
        ("color.usage.on", accent_fill(selected), accent_on(selected)),
        ("color.usage.text", kit.SURFACE, accent_text(selected)),
        ("color.usage.soft", accent_soft(selected), accent_text(selected)),
    )
    tiles: list[ft.Control] = []
    for label, bg, fg in specs:
        on_fill = label == "color.usage.on"
        light_bg = label in ("color.usage.on", "color.usage.text")
        sample = (
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                border_radius=RADIUS["sm"],
                bgcolor=accent_fill(selected),
                content=ft.Text(
                    "Aa",
                    size=20,
                    weight=ft.FontWeight.W_600,
                    color=accent_on(selected),
                ),
            )
            if on_fill
            else ft.Text(
                "Aa", size=20, weight=ft.FontWeight.W_600, color=fg
            )
        )
        tiles.append(
            ft.Container(
                height=70,
                padding=SPACE["3"],
                border_radius=RADIUS["lg"],
                bgcolor=kit.RAISED if on_fill else bg,
                border=ft.Border.all(1, kit.BORDER) if light_bg else None,
                alignment=ft.Alignment.CENTER,
                content=ft.Column(
                    spacing=4,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        sample,
                        ft.Text(
                            tr(label),
                            size=10.5,
                            color=ft.Colors.ON_SURFACE if light_bg else fg,
                        ),
                    ],
                ),
            )
        )
    return kit.surface(
        padding=16,
        content=ft.Column(
            spacing=14,
            controls=[
                ft.Row(
                    spacing=6,
                    run_spacing=6,
                    wrap=True,
                    controls=[
                        _pill(
                            tr(f"color.role.{role}"),
                            active=selected == role,
                            on_click=lambda _e, value=role: set_selected(value),
                        )
                        for role in roles
                    ],
                ),
                Grid(min_col_width=116, max_cols=4, controls=tiles),
                ft.Text(
                    f"accent_*(\"{selected}\")",
                    size=11,
                    color=kit.MUTED,
                    selectable=True,
                ),
            ],
        ),
    )


@ft.component
def state_layers() -> ft.Control:
    """交互、选中与禁用状态都使用统一的透明度档位。"""
    tr = use_t()
    states = (
        ("normal", kit.RAISED, ft.Colors.ON_SURFACE),
        ("hover", state_layer("hover"), ft.Colors.ON_SURFACE),
        ("focus", state_layer("focus", role=ft.Colors.PRIMARY), ft.Colors.ON_SURFACE),
        ("pressed", state_layer("pressed"), ft.Colors.ON_SURFACE),
        ("dragged", state_layer("dragged"), ft.Colors.ON_SURFACE),
        ("selected", selected_layer("normal"), ft.Colors.ON_SURFACE),
        ("disabled", disabled_layer("container"), disabled_layer("label")),
    )
    return kit.surface(
        padding=16,
        content=Grid(
            min_col_width=92,
            max_cols=4,
            controls=[
                ft.Container(
                    height=58,
                    padding=SPACE["2"],
                    border_radius=RADIUS["md"],
                    bgcolor=bg,
                    border=ft.Border.all(1, kit.BORDER),
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(
                        tr(f"color.state.{name}"),
                        size=11.5,
                        weight=ft.FontWeight.W_500,
                        color=fg,
                    ),
                )
                for name, bg, fg in states
            ],
        ),
    )


@ft.component
def data_palette() -> ft.Control:
    """分类色等亮度，顺序色阶固定色相；两者都跟随当前主题。"""
    theme = use_theme()
    tr = use_t()
    mode = theme.mode_name
    series = categorical(theme.primary, 8, mode)
    steps = ramp(semantic("success"), 5, mode)

    def swatches(colors: tuple[str, ...], width: int) -> ft.Control:
        return ft.Row(
            spacing=6,
            run_spacing=8,
            wrap=True,
            controls=[
                ft.Column(
                    width=width,
                    spacing=4,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(
                            width=width,
                            height=30,
                            border_radius=RADIUS["sm"],
                            bgcolor=color,
                            tooltip=color,
                        ),
                        ft.Text(
                            color.upper(),
                            size=8.5,
                            color=kit.MUTED,
                            selectable=True,
                        ),
                    ],
                )
                for color in colors
            ],
        )

    return kit.surface(
        padding=16,
        content=ft.Column(
            spacing=14,
            controls=[
                ft.Column(
                    spacing=7,
                    controls=[
                        ft.Text(
                            tr("color.data.categorical"),
                            size=11.5,
                            weight=ft.FontWeight.W_600,
                        ),
                        swatches(series, 46),
                    ],
                ),
                ft.Column(
                    spacing=7,
                    controls=[
                        ft.Text(
                            tr("color.data.ramp"),
                            size=11.5,
                            weight=ft.FontWeight.W_600,
                        ),
                        swatches(steps, 54),
                    ],
                ),
            ],
        ),
    )


@ft.component
def type_scale() -> ft.Control:
    """八档字阶的真实样式与度量。"""
    use_theme()
    tr = use_t()
    names = (
        "caption",
        "small",
        "body",
        "title",
        "headline",
        "headline_lg",
        "display",
        "display_lg",
    )
    rows: list[ft.Control] = []
    for index, name in enumerate(names):
        spec = typography.role(name)
        rows.append(
            ft.Container(
                padding=ft.Padding.symmetric(vertical=7),
                border=ft.Border(bottom=ft.BorderSide(1, kit.BORDER))
                if index < len(names) - 1
                else None,
                content=ft.Row(
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(
                            width=138,
                            content=ft.Column(
                                spacing=2,
                                controls=[
                                    ft.Text(
                                        name,
                                        size=11,
                                        weight=ft.FontWeight.W_600,
                                        color=ft.Colors.PRIMARY,
                                    ),
                                    ft.Text(
                                        f"{spec.size}px · {spec.leading}× · "
                                        f"{spec.tracking:+.2f}px",
                                        size=9.5,
                                        color=kit.MUTED,
                                    ),
                                ],
                            ),
                        ),
                        ft.Container(
                            expand=True,
                            content=ft.Text(
                                tr("type.sample"), style=typography.text_style(name)
                            ),
                        ),
                    ],
                ),
            )
        )
    return kit.surface(padding=16, content=ft.Column(spacing=0, controls=rows))


@ft.component
def heading_specimen() -> ft.Control:
    use_theme()
    tr = use_t()
    return kit.surface(
        padding=18,
        content=ft.Column(
            spacing=5,
            tight=True,
            controls=[
                Header_1(tr("type.heading.h1")),
                Header_2(tr("type.heading.h2")),
                Header_3(tr("type.heading.h3")),
                Header_4(tr("type.heading.h4")),
                Header_5(tr("type.heading.h5")),
                Header_6(tr("type.heading.h6")),
            ],
        ),
    )


@ft.component
def font_specimen() -> ft.Control:
    """当前平台的正文、中文回退与等宽字体。"""
    use_theme()
    tr = use_t()
    body = fonts.active_family()
    fallback = ", ".join(fonts.body_font_fallback())
    mono = fonts.monospace_family()
    return kit.surface(
        padding=16,
        content=ft.Column(
            spacing=12,
            controls=[
                ft.Column(
                    spacing=5,
                    controls=[
                        ft.Text(
                            tr("type.fonts.body"),
                            size=11,
                            weight=ft.FontWeight.W_600,
                            color=ft.Colors.PRIMARY,
                        ),
                        ft.Text(
                            "Aa 中文与 Latin 0123",
                            style=typography.text_style("title"),
                        ),
                        ft.Text(
                            f"{body} → {fallback}",
                            size=10.5,
                            color=kit.MUTED,
                            selectable=True,
                        ),
                    ],
                ),
                kit.hairline(),
                ft.Column(
                    spacing=5,
                    controls=[
                        ft.Text(
                            tr("type.fonts.code"),
                            size=11,
                            weight=ft.FontWeight.W_600,
                            color=ft.Colors.PRIMARY,
                        ),
                        ft.Text(
                            "const answer = 42;",
                            style=ft.TextStyle(
                                font_family=mono,
                                font_family_fallback=fonts.monospace_font_fallback(),
                                size=13,
                                height=1.55,
                                color=ft.Colors.ON_SURFACE,
                            ),
                            selectable=True,
                        ),
                        ft.Text(mono, size=10.5, color=kit.MUTED),
                    ],
                ),
            ],
        ),
    )


@ft.component
def rhythm_scale() -> ft.Control:
    """块与块之间的六档竖向节奏。"""
    tr = use_t()
    return kit.surface(
        padding=16,
        content=ft.Row(
            spacing=10,
            run_spacing=10,
            wrap=True,
            controls=[
                ft.Column(
                    width=64,
                    spacing=6,
                    controls=[
                        ft.Container(
                            width=value,
                            height=8,
                            border_radius=RADIUS["sm"],
                            bgcolor=ft.Colors.PRIMARY,
                        ),
                        ft.Text(
                            tr(f"type.rhythm.{name}"),
                            size=10.5,
                            weight=ft.FontWeight.W_500,
                        ),
                        ft.Text(f"{value}px", size=9.5, color=kit.MUTED),
                    ],
                )
                for name, value in typography.RHYTHM.items()
            ],
        ),
    )


@ft.component
def text_components() -> ft.Control:
    """标题、正文与引用在同一套排印系统里的组合。"""
    use_theme()
    tr = use_t()
    return kit.surface(
        padding=18,
        content=ft.Column(
            spacing=10,
            controls=[
                Header_5(tr("type.components.card")),
                Header_6(tr("type.components.subtitle")),
                ft.Text(
                    tr("type.components.body"),
                    style=typography.text_style("body"),
                ),
                Quote(
                    tr("type.components.quote"),
                    attribution=tr("type.components.attribution"),
                ),
            ],
        ),
    )


__all__ = [
    "accent_playground",
    "data_palette",
    "font_specimen",
    "heading_specimen",
    "locale_playground",
    "rhythm_scale",
    "semantic_palette",
    "state_layers",
    "text_components",
    "theme_playground",
    "token_scales",
    "type_scale",
]
