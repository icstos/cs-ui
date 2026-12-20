"""指南页里的实时演示：主题切换、语言切换、令牌速查。

这些演示都直接读写框架的全局状态（``use_theme()`` / ``use_i18n()``），
所以正文里说"切换后立即生效"是可以当场验证的。
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass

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


# ---------------------------------------------------------------------------
# Flet 命名色板：从 ft.Colors 现取，不手抄
#
# 352 个常量名手写进页面是一件必然会过期的事（flet 升级加一族颜色，页面不会
# 报错，只会安静地少一块）。所以这里只写**阅读顺序**，成员全部从枚举里现取：
#
# * :func:`palette_families` 按「族 + 明度档」切开调色板；
# * :func:`role_groups` 按职责切角色色，剩下的名字归到 ``misc``；
# * 两层加起来必须等于 ``ft.Colors`` 的全部成员 —— 枚举里出现新名字而没归类的
#   话，它会出现在「其他」里而不是被静默丢掉，``scripts/_docs_palette_logic.py``
#   还把「一个不少」断言成了一条测试。
# ---------------------------------------------------------------------------

#: 调色板族的阅读顺序：暖 → 冷 → 紫 → 棕 → 中性，按色相环走一圈。
#: 顺序只影响阅读，少写一族会落到「其他」分组里。
_PALETTE_ORDER: tuple[str, ...] = (
    "RED",
    "PINK",
    "PURPLE",
    "DEEP_PURPLE",
    "INDIGO",
    "BLUE",
    "LIGHT_BLUE",
    "CYAN",
    "TEAL",
    "GREEN",
    "LIGHT_GREEN",
    "LIME",
    "YELLOW",
    "AMBER",
    "ORANGE",
    "DEEP_ORANGE",
    "BROWN",
    "GREY",
    "BLUE_GREY",
)

#: 角色色的分组：``(键, 前缀)``，按前缀判定而不是逐名枚举 —— 名字里的
#: ``_CONTAINER`` / ``_FIXED`` 变体跟着自己那一族走，新增变体不会掉队。
#: 顺序即页面顺序，也是「先看交互、再看表面」的阅读顺序。
_ROLE_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "accent",
        (
            "PRIMARY",
            "ON_PRIMARY",
            "SECONDARY",
            "ON_SECONDARY",
            "TERTIARY",
            "ON_TERTIARY",
        ),
    ),
    ("surface", ("SURFACE", "ON_SURFACE")),
    ("outline", ("OUTLINE",)),
    ("overlay", ("SCRIM", "SHADOW")),
    ("error", ("ERROR", "ON_ERROR")),
    ("inverse", ("INVERSE", "ON_INVERSE")),
)

#: 不参与配色计算的极值：纯黑 / 纯白（含透明度档）与全透明。
_BASIC_PREFIXES: tuple[str, ...] = ("BLACK", "WHITE", "TRANSPARENT")

#: 色块几何：**一处定义，组件与单测共用**。
#:
#: 尺寸不是审美偏好，是可辨性下限：每族一行要挤下 15 个档位（10 明度 + 5 Accent），
#: 卡片宽 380 时每格约 22×34；格高 24 时相邻的``400``/``500``在截图里就糊成一条，
#: 而屏幕上的颜色本来就是拿来“看出来”的，不是拿来数格数的。
SWATCH_H = 34
SWATCH_RADIUS = 4
#: 族色带的最小卡片宽。低于 380 时 15 格会缩到 15px 以下，宁可减列也不缩格。
FAMILY_MIN_W = 380
#: 一族最多占几列：2 列时每格 ≈22px，3 列时会回到 ≈13px（就是这次要修的问题）。
FAMILY_MAX_COLS = 2


@dataclass(frozen=True, slots=True)
class PaletteFamily:
    """一族调色板：主色 + 明度档 + Accent 档（后两者都已按明度排好）。"""

    name: str
    steps: tuple[str, ...]
    accents: tuple[str, ...]

    @property
    def all(self) -> tuple[str, ...]:
        """这一族的全部常量名（含主色本身），按页面上的排列顺序。"""
        return self.steps + self.accents

    @property
    def ladder(self) -> tuple[str, ...]:
        """色带上真正画出来的档位：``50–900`` 与 Accent。

        主色（``RED``）不重复画一格 —— 它已经以「族名前的圆点」出现，而
        ``RED`` 与 ``RED_500`` 在视觉上几乎同色，并排只会让人以为标错了。
        """
        return self.steps[1:]

    @property
    def label(self) -> str:
        """展示名：``BLUE_GREY`` → ``Blue Grey``（常量名仍是原文，见 tooltip）。"""
        return self.name.replace("_", " ").title()


@dataclass(frozen=True, slots=True)
class ColorGroup:
    """一组角色色（按职责分），``names`` 已排成「基色 → 其 on-* → 变体」。"""

    key: str
    names: tuple[str, ...]


def _shade(name: str, family: str) -> tuple[int, int, str] | None:
    """把 ``YELLOW_500`` 拆成 ``(档类, 序号, 常量名)``；不属于这一族返回 None。

    档类 0 = 明度档（主色是序号 0），1 = Accent 档。前缀必须带下划线才算同一族
    —— ``BLUE`` 与 ``BLUE_GREY`` 是两个族，``BLUE_GREY_100`` 剩下那段是
    ``GREY_100`` 而不是数字，会正确地被拒掉。
    """
    if name == family:
        return (0, 0, name)
    if not name.startswith(family + "_"):
        return None
    body = name[len(family) + 1 :]
    accent = body.startswith("ACCENT")
    if accent:
        body = body[len("ACCENT") :].lstrip("_")
    if body and not body.isdigit():
        return None
    return (1 if accent else 0, int(body) if body else 0, name)


def palette_families() -> tuple[PaletteFamily, ...]:
    """按 :data:`_PALETTE_ORDER` 切出调色板族与各自的明度档。

    纯函数：只读 ``ft.Colors`` 的成员名，不进控件树，也不读主题 —— 因此同一版
    flet 上任何时候都得到同一份结果，页面与测试可以逐字对照。
    """
    names = {member.name for member in ft.Colors}
    families: list[PaletteFamily] = []
    for family in _PALETTE_ORDER:
        steps: list[tuple[int, int, str]] = []
        accents: list[tuple[int, int, str]] = []
        for name in names:
            parsed = _shade(name, family)
            if parsed is None:
                continue
            (accents if parsed[0] else steps).append(parsed)
        if steps:
            families.append(
                PaletteFamily(
                    name=family,
                    steps=tuple(name for *_, name in sorted(steps)),
                    accents=tuple(name for *_, name in sorted(accents)),
                )
            )
    return tuple(families)


def _role_key(name: str) -> tuple[str, bool, str]:
    """角色名的阅读序：去掉 ``ON_`` 再比，并把 ``ON_`` 排在它的基色之后。

    于是 ``PRIMARY → ON_PRIMARY → PRIMARY_CONTAINER → ON_PRIMARY_CONTAINER``
    这种“底 + 压在上面的字”成对排列，比纯字母序好读。
    """
    return (name.removeprefix("ON_"), name.startswith("ON_"), name)


def role_groups() -> tuple[ColorGroup, ...]:
    """角色色按职责分组；``ft.Colors`` 里剩下的名字归到 ``misc``，不丢。

    ``misc`` 在正常情况下是空的（flet 1.2 只有调色板、极值色与角色色三类）；
    它存在是为了让“flet 新增了一类颜色”表现为页面上多一组，而不是少一块。
    """
    taken = {name for family in palette_families() for name in family.all}
    groups: list[ColorGroup] = []
    for key, prefixes in _ROLE_GROUPS:
        picked = sorted(
            (
                n
                for n in ft.Colors.__members__
                if n not in taken and n.startswith(prefixes)
            ),
            key=_role_key,
        )
        taken.update(picked)
        groups.append(ColorGroup(key, tuple(picked)))
    rest = sorted(
        (
            n
            for n in ft.Colors.__members__
            if n not in taken and not n.startswith(_BASIC_PREFIXES)
        ),
        key=_role_key,
    )
    if rest:
        groups.append(ColorGroup("misc", tuple(rest)))
    return tuple(groups)


def basic_names() -> tuple[str, ...]:
    """极值色：纯黑 / 纯白（含透明度档）与全透明。

    顺序固定为黑族 → 白族 → 透明；族内按**不透明度递增**排，纯黑 / 纯白（100%）
    排在最后 —— 和调色板的明度档同理，相邻两格在视觉上就相邻。``TRANSPARENT``
    没有不透明度可言，固定压尾。
    """

    def key(name: str) -> tuple[int, int]:
        for rank, prefix in enumerate(_BASIC_PREFIXES):
            if name.startswith(prefix):
                tail = name[len(prefix) :].lstrip("_")
                # 不带数字的那一格就是 100%（纯黑 / 纯白），排在透明度档**之后**
                # —— 否则「100 → 12 → 87」会画出一个个 V 形，一眼看不出这是刻度。
                return (rank, int(tail) if tail.isdigit() else 100)
        return (len(_BASIC_PREFIXES), 100)

    return tuple(
        sorted(
            (n for n in ft.Colors.__members__ if n.startswith(_BASIC_PREFIXES)),
            key=key,
        )
    )


def basic_groups() -> tuple[tuple[str, tuple[str, ...]], ...]:
    """极值色按「需要什么底色才看得见」分三组。

    这不是排版洁癖而是可辨性问题：白族的透明度档压在纯白卡片上就是纯白
    —— 它们本来就是“压在深色表面上的提亮层”（M3 的 overlay 就是 white 12%）。
    所以白族要单独给一块固定的深底（见 :func:`flet_palette`），这样
    ``WHITE_10`` 与 ``WHITE_70`` 才看得出深浅，而 ``WHITE`` 本身仍然是白的。

    黑族不需要特殊处理：深色压浅底天然看得出来。
    """
    names = basic_names()
    return (
        ("black", tuple(n for n in names if n.startswith("BLACK"))),
        ("white", tuple(n for n in names if n.startswith("WHITE"))),
        ("none", tuple(n for n in names if n == "TRANSPARENT")),
    )


def _palette_swatch(name: str, *, stretch: bool = True) -> ft.Container:
    """一格色块：悬停给出常量名，名字不印在色块上（浅色档上根本印不清）。

    ``stretch`` 让色块等分所在行的宽度（族色带用），``False`` 时给方格
    （极值色那一行用 —— ``wrap`` 行里放 ``expand`` 会撑成无限宽）。两种形态
    同高、同圆角，同一行摆在一起不会出现高低错落。

    普通函数而不是 ``@ft.component``：这是 300 个色块，每个都注册一次组件会把
    页面构建开销翻几倍；无状态的东西就该是普通函数。
    """
    return ft.Container(
        expand=1 if stretch else None,
        width=None if stretch else SWATCH_H,
        height=SWATCH_H,
        border_radius=SWATCH_RADIUS,
        bgcolor=ft.Colors[name],
        border=ft.Border.all(1, kit.BORDER),
        tooltip=name,
    )


def _transparent_swatch() -> ft.Container:
    """``TRANSPARENT`` 那一格：一个小 ∅。

    它压在什么底色上都等于那个底色，所以不能靠“画颜色”表达 —— 画成带斜杠的空格
    才是通用的“没有颜色”，也不会与 ``WHITE`` 混淆。尺寸与色块一致，工具提示仍是
    常量名。
    """
    return ft.Container(
        width=SWATCH_H,
        height=SWATCH_H,
        border_radius=SWATCH_RADIUS,
        border=ft.Border.all(1, kit.BORDER),
        bgcolor=ft.Colors.TRANSPARENT,
        alignment=ft.Alignment.CENTER,
        tooltip="TRANSPARENT",
        content=ft.Icon(ft.Icons.BLOCK, size=16, color=ft.Colors.GREY_400),
    )


def _family_card(family: PaletteFamily) -> ft.Control:
    """一族一行：族名（含主色圆点）+ 明度档 +（有 Accent 时）竖线分隔的 Accent 档。"""
    ladder: list[ft.Control] = [_palette_swatch(name) for name in family.ladder]
    if family.accents:
        ladder.append(
            ft.Container(
                width=1,
                height=SWATCH_H - 10,
                bgcolor=kit.BORDER,
            )
        )
        ladder.extend(_palette_swatch(name) for name in family.accents)
    return ft.Column(
        spacing=8,
        controls=[
            ft.Row(
                spacing=6,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        width=12,
                        height=12,
                        border_radius=3,
                        bgcolor=ft.Colors[family.name],
                        border=ft.Border.all(1, kit.BORDER),
                        tooltip=family.name,
                    ),
                    ft.Text(family.label, size=12.5, weight=ft.FontWeight.W_600),
                    ft.Text(
                        str(len(family.ladder) + len(family.accents)),
                        size=11,
                        color=kit.MUTED,
                    ),
                ],
            ),
            ft.Row(spacing=3, controls=ladder),
        ],
    )


@ft.component
def flet_palette() -> ft.Control:
    """Flet 全部命名色：19 族调色板 + 极值色 + 角色色，按相近性排成多列。

    色块用常量名取色（``ft.Colors.YELLOW_500``），所以这里的颜色**不跟主题**
    —— 这正是「绝对色」的定义；要跟随主题请用角色色（见表尾的索引）。
    """
    tr = use_t()
    families = palette_families()
    groups = dict(basic_groups())
    blacks = groups["black"]
    whites = groups["white"]
    return kit.surface(
        padding=18,
        content=ft.Column(
            spacing=16,
            controls=[
                Grid(
                    min_col_width=FAMILY_MIN_W,
                    max_cols=FAMILY_MAX_COLS,
                    controls=[_family_card(family) for family in families],
                ),
                kit.hairline(),
                ft.Column(
                    spacing=8,
                    controls=[
                        ft.Text(
                            tr("color.palette.basics"),
                            size=12,
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Row(
                            spacing=14,
                            wrap=True,
                            run_spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                # 黑族也要专用底：深色主题下纯黑档压在近黑的卡片上
                                # 同样分不出来。两块底都是固定绝对色 —— 它们是
                                # “背景布”，不是主题表面。
                                ft.Container(
                                    padding=6,
                                    border_radius=SWATCH_RADIUS + 2,
                                    bgcolor=ft.Colors.GREY_100,
                                    content=ft.Row(
                                        spacing=6,
                                        tight=True,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        controls=[
                                            _palette_swatch(name, stretch=False)
                                            for name in blacks
                                        ],
                                    ),
                                ),
                                # 白族的透明度档必须压在深底上才看得见（见 basic_groups）；
                                # 这块深底是**固定**绝对色，不是主题表面 —— 就像拍白底商品
                                # 要换深色背景布，跟明暗主题无关。
                                ft.Container(
                                    padding=6,
                                    border_radius=SWATCH_RADIUS + 2,
                                    bgcolor=ft.Colors.GREY_800,
                                    content=ft.Row(
                                        spacing=6,
                                        tight=True,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        controls=[
                                            *(
                                                _palette_swatch(name, stretch=False)
                                                for name in whites
                                            ),
                                            _transparent_swatch(),
                                        ],
                                    ),
                                ),
                            ],
                        ),
                    ],
                ),
            ],
        ),
    )


@ft.component
def flet_roles() -> ft.Control:
    """角色色全表：每格是「色片 + 常量名」，色片随主题走。"""
    use_theme()
    tr = use_t()
    blocks: list[ft.Control] = []
    for group in role_groups():
        if not group.names:
            continue
        blocks.append(
            ft.Column(
                spacing=8,
                controls=[
                    ft.Text(
                        tr(f"color.roles.group.{group.key}"),
                        size=11.5,
                        color=kit.MUTED,
                    ),
                    ft.Row(
                        spacing=8,
                        wrap=True,
                        run_spacing=8,
                        controls=[
                            ft.Container(
                                padding=ft.Padding.symmetric(horizontal=9, vertical=5),
                                border_radius=7,
                                border=ft.Border.all(1, kit.BORDER),
                                content=ft.Row(
                                    spacing=8,
                                    tight=True,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                    controls=[
                                        ft.Container(
                                            width=18,
                                            height=18,
                                            border_radius=4,
                                            bgcolor=ft.Colors[name],
                                            border=ft.Border.all(1, kit.BORDER),
                                        ),
                                        ft.Text(
                                            name,
                                            size=11.5,
                                            color=ft.Colors.ON_SURFACE,
                                        ),
                                    ],
                                ),
                            )
                            for name in group.names
                        ],
                    ),
                ],
            )
        )
    return kit.surface(padding=18, content=ft.Column(spacing=14, controls=blocks))


def _pill(
    label: str,
    *,
    active: bool,
    on_click: Callable[[ft.ControlEvent], None],
) -> ft.Control:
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
            else ft.Text("Aa", size=20, weight=ft.FontWeight.W_600, color=fg)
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
                    f'accent_*("{selected}")',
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
    "basic_groups",
    "basic_names",
    "color_role_playground",
    "data_palette",
    "flet_palette",
    "flet_roles",
    "font_specimen",
    "heading_specimen",
    "locale_playground",
    "palette_families",
    "rhythm_scale",
    "role_groups",
    "semantic_palette",
    "state_layers",
    "text_components",
    "theme_playground",
    "token_scales",
    "type_scale",
]
