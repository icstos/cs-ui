"""颜色选择器的视图层：把状态机的当前状态画成 Flet 控件树。

只读状态（``picker.value`` / ``picker._rgba`` / ``picker._hover`` …），不改状态、
不发回调；所有输入 / 点击 / 悬停回调都指向公开组件模块 ``color_picker.py``
里的状态机方法。几何与数值推导在 ``color_picker_logic.py``，本模块只负责
控件树与样式。

视图入口是 :func:`render`（组件 ``ui()`` 的实现）；其余 ``trailing`` /
``field_content`` / ``build_panel`` / ``sv_square`` … 是面板分块，仅供本模块
与状态机的兼容委托方法调用。
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import flet as ft
from flet import canvas as fcanvas

from ui.core.events import truthy
from ui.core.float_layer import use_float_layer
from ui.core.i18n import t, use_t
from ui.core.icons import PANEL_OPEN
from ui.core.responsive import adaptive_field, use_compact
from ui.core.styles import outline_input
from ui.core.tokens import ICON_SIZE, RADIUS
from ui.input.color_picker_logic import (
    _HEX_ALLOWED,
    _HUE_STOPS,
    ALPHA_GAP,
    ALPHA_H,
    CHIP_RADIUS,
    COMPARE_W,
    CURSOR,
    FMT_W,
    FOOTER_H,
    PANEL_PAD,
    PANEL_RADIUS,
    PANEL_W,
    PRESET_GAP,
    ROW_GAP,
    ROW_H,
    STRIP_GAP,
    STRIP_W,
    SV_H,
    SV_W,
    THUMB,
    alpha_thumb_left,
    hex6,
    hue_thumb_top,
    hsv_to_rgb,
    native_color,
    parse_color,
    sv_thumb_xy,
)
from ui.input.panel_field import (
    DISABLED_FG,
    HOVER_BG,
    LABEL_SIZE,
    SMALL_SIZE,
    panel_shell,
    place_panel,
)

if TYPE_CHECKING:
    from ui.input.color_picker import ColorPicker


# 预设色块 / 记法按钮反复出现的值对象：它们会随面板一起逐帧重建。
_PRESET_RADIUS = ft.BorderRadius.all(RADIUS["xs"])
_PRESET_BORDER = ft.Border.all(1, ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE))
_PRESET_BORDER_HOT = ft.Border.all(1, ft.Colors.PRIMARY)
_FMT_RADIUS = ft.BorderRadius.all(RADIUS["sm"])
_FMT_BORDER = ft.Border.all(1, ft.Colors.OUTLINE_VARIANT)

#: 透明度条滑块必须是固定白色 —— 它压在任意颜色（黑到白、透明到实色）上都
#: 要看得见，换成主题角色会在某些色段消失。这是刻意不跟随主题的正当场合。
_THUMB_COLOR: ft.ColorValue = ft.Colors.WHITE

#: 面板内十六进制输入框的占位文本（固定格式示例，不是裸色值）。
HEX_HINT = "#RRGGBB"
#: 棋盘格衬底的两种灰色：透明色衬底是固定的“透明”语义，不随主题变色。
CHECKER_BASE = "#FFFFFF"
CHECKER_ALT = "#D9D9D9"


# ---------------------------------------------------------------------------
# 半透明衬底：棋盘格
# ---------------------------------------------------------------------------
def checker(w: float, h: float, tile: int = 8) -> ft.Control:
    """半透明色的衬底：棋盘格。

    用 ``canvas`` 逐格画方块，而不是贴一张图片 —— 否则要带一份 base64 资源，
    还得担心缩放插值把格子糊掉。
    """
    shapes: list[ft.Control] = [
        fcanvas.Rect(0, 0, w, h, paint=ft.Paint(color=CHECKER_ALT))
    ]
    for row in range(math.ceil(h / tile)):
        for col in range(math.ceil(w / tile)):
            if (row + col) % 2:
                continue
            shapes.append(
                fcanvas.Rect(
                    col * tile,
                    row * tile,
                    min(tile, w - col * tile),
                    min(tile, h - row * tile),
                    paint=ft.Paint(color=CHECKER_BASE),
                )
            )
    return fcanvas.Canvas(width=w, height=h, shapes=shapes)


# ---------------------------------------------------------------------------
# 视图构建
# ---------------------------------------------------------------------------
def render(picker: ColorPicker) -> ft.Control:
    """构建颜色选择器 UI（组件 ``ui()`` 的实现：订阅语言 / 紧凑档并挂浮层）。"""
    use_t()  # 订阅语言：占位符与面板内的提示文案都要跟着切
    page = ft.context.page
    compact = use_compact()
    vertical, fill = adaptive_field(picker.is_vertical, picker.width, compact=compact)
    picker._sync_value()
    field = picker._build_field(field_content(picker), trailing(picker), fill=fill)
    floating = picker._should_float(page)
    show_panel = picker.is_open and not picker.disabled
    # 面板只在展开时才构建 —— 一块面板有四百来个控件（渐变层、棋盘格、
    # 数值框、48 个预设色块），收起着还每帧造一遍纯属浪费。
    panel = picker._build_panel() if show_panel else ft.Container()

    if floating:
        # 面板在浮层里，布局只占折叠态的高度。
        body: ft.Control = field
    elif show_panel:
        # 降级：面板流内展开，下方内容随之下移。
        body = ft.Column(controls=[field, panel], spacing=4)
    else:
        body = field

    left, top, bottom = place_panel(
        page, picker._anchor, picker._field_h, PANEL_W, picker._panel_h()
    )
    # 无条件调用（hook 顺序必须稳定）；visible=False 时浮层自动移除。
    # hole 把输入框从遮罩里挖出来：展开后还要能点框内文字改十六进制。
    use_float_layer(
        page=page,
        visible=floating and show_panel,
        left=left,
        top=top,
        bottom=bottom,
        content=panel,
        on_dismiss=picker.close,
        hole=picker._hole(),
        escape_dismiss=True,
    )

    return picker._with_label(body, vertical=vertical, fill=fill)


def trailing(picker: ColorPicker) -> ft.Control:
    """折叠态右端的下拉箭头（禁用时压灰）。"""
    return ft.Icon(
        PANEL_OPEN,
        size=ICON_SIZE["lg"],
        color=DISABLED_FG if picker.disabled else ft.Colors.ON_SURFACE_VARIANT,
    )


def field_content(picker: ColorPicker) -> ft.Control:
    """折叠态左端：色块（+ 十六进制文本）。"""
    controls: list[ft.Control] = [
        swatch(
            picker._display_rgba(),
            raw=picker._unsupported,
            w=22,
            h=22,
            radius=CHIP_RADIUS,
            border=True,
        )
    ]
    if picker.show_value:
        controls.append(ft.Container(expand=True, content=hex_field(picker)))
    return ft.Row(
        spacing=8,
        alignment=ft.MainAxisAlignment.CENTER
        if not picker.show_value
        else ft.MainAxisAlignment.START,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=controls,
    )


def hex_field(picker: ColorPicker) -> ft.Control:
    """框内十六进制文本。收起态 ``ignore_pointers`` —— 让点击穿透到外层手势。"""
    return ft.TextField(
        value=picker._editing.get("hex", picker._hex_display()),
        border=ft.NoInputBorder(),
        filled=False,
        dense=True,
        text_size=SMALL_SIZE,
        color=picker._fg,
        content_padding=ft.Padding.symmetric(vertical=6),
        hint_text=picker.placeholder or t("ui.color.placeholder"),
        hint_style=ft.TextStyle(size=SMALL_SIZE, color=ft.Colors.ON_SURFACE_VARIANT),
        input_filter=ft.InputFilter(allow=True, regex_string=_HEX_ALLOWED),
        read_only=picker.disabled,
        # 关键：收起（或禁用）时不吃指针事件，否则外层 GestureDetector 拿不到点击。
        ignore_pointers=picker.disabled or not picker.is_open,
        on_change=None if picker.disabled else picker._on_hex_change,
        on_submit=None if picker.disabled else picker._on_hex_submit,
        on_blur=None if picker.disabled else picker._on_hex_blur,
    )


def build_panel(picker: ColorPicker) -> ft.Control:
    """取色面板：取色区 + 十六进制行 + 数值行 + 预设色板 + 页脚。"""
    sections: list[ft.Control] = [picker_block(picker), value_row(picker)]
    if not picker.disabled:
        sections.append(num_row(picker))
    rows = picker._preset_rows()
    if rows:
        sections += [picker._divider(), preset_block(picker, rows)]
    sections += [picker._divider(), footer(picker)]
    return panel_shell(
        width=PANEL_W,
        pad=PANEL_PAD,
        body=ft.Column(spacing=ROW_GAP, controls=sections),
    )


def picker_block(picker: ColorPicker) -> ft.Control:
    """SV 取色区 + 右侧色相条；透明度条贴在取色区下沿。"""
    left: list[ft.Control] = [sv_square(picker)]
    if picker.allow_alpha:
        left += [ft.Container(height=ALPHA_GAP), alpha_strip(picker)]
    return ft.Row(
        spacing=STRIP_GAP,
        vertical_alignment=ft.CrossAxisAlignment.START,
        controls=[
            ft.Column(spacing=0, width=SV_W, controls=left),
            hue_strip(picker),
        ],
    )


def sv_square(picker: ColorPicker) -> ft.Control:
    """SV 取色区：横轴饱和度、纵轴明度。

    底色是"白 → 纯色相"的横向渐变，再叠一层"透明 → 黑"的纵向渐变 ——
    两层线性渐变正好覆盖整个 HSV 彩色平面，比插值出一张位图省得多。
    """
    pure = hex6(*hsv_to_rgb(picker._h, 1.0, 1.0))
    x, y = sv_thumb_xy(picker._h, picker._s, picker._v)
    cursor = ft.Container(
        left=x,
        top=y,
        width=CURSOR,
        height=CURSOR,
        border_radius=ft.BorderRadius.all(CURSOR / 2),
        bgcolor=hex6(*picker.rgb),
        border=ft.Border.all(2, ft.Colors.WHITE),
        # 白色描边压在浅色区域上会看不见，所以再补一圈无偏移的黑色柔光。
        shadow=ft.BoxShadow(
            blur_radius=4,
            color=ft.Colors.with_opacity(0.55, ft.Colors.BLACK),
            offset=ft.Offset(0, 0),
        ),
    )
    return ft.Container(
        width=SV_W,
        height=SV_H,
        border_radius=ft.BorderRadius.all(PANEL_RADIUS),
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=ft.GestureDetector(
            on_tap_down=picker._on_sv,
            on_pan_start=picker._on_sv,
            on_pan_update=picker._on_sv,
            mouse_cursor=ft.MouseCursor.PRECISE,
            content=ft.Stack(
                width=SV_W,
                height=SV_H,
                controls=[
                    ft.Container(
                        width=SV_W,
                        height=SV_H,
                        gradient=ft.LinearGradient(
                            begin=ft.Alignment.CENTER_LEFT,
                            end=ft.Alignment.CENTER_RIGHT,
                            colors=[ft.Colors.WHITE, pure],
                        ),
                    ),
                    ft.Container(
                        width=SV_W,
                        height=SV_H,
                        gradient=ft.LinearGradient(
                            begin=ft.Alignment.TOP_CENTER,
                            end=ft.Alignment.BOTTOM_CENTER,
                            colors=[
                                ft.Colors.with_opacity(0.0, ft.Colors.BLACK),
                                ft.Colors.BLACK,
                            ],
                        ),
                    ),
                    cursor,
                    # 描边要画在渐变之上，所以放在最后。
                    ft.Container(
                        width=SV_W,
                        height=SV_H,
                        border_radius=ft.BorderRadius.all(PANEL_RADIUS),
                        border=ft.Border.all(
                            1, ft.Colors.with_opacity(0.18, ft.Colors.ON_SURFACE)
                        ),
                    ),
                ],
            ),
        ),
    )


def hue_strip(picker: ColorPicker) -> ft.Control:
    """色相条：整条竖向，0° 在上、360° 在下。"""
    h = picker._hue_h()
    top = hue_thumb_top(picker._h, h)
    return ft.Container(
        width=STRIP_W,
        height=h,
        border_radius=ft.BorderRadius.all(3),
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=ft.GestureDetector(
            on_tap_down=picker._on_hue,
            on_pan_start=picker._on_hue,
            on_pan_update=picker._on_hue,
            content=ft.Stack(
                width=STRIP_W,
                height=h,
                controls=[
                    ft.Container(
                        width=STRIP_W,
                        height=h,
                        gradient=ft.LinearGradient(
                            begin=ft.Alignment.TOP_CENTER,
                            end=ft.Alignment.BOTTOM_CENTER,
                            colors=list(_HUE_STOPS),
                        ),
                    ),
                    # 滑块做成一条横线、不越出色条边界：跨出去的部分在 Stack 里
                    # 画得出来却点不到，反而破坏拖拽的手感。
                    ft.Container(
                        left=0,
                        right=0,
                        top=top,
                        height=THUMB,
                        bgcolor=_THUMB_COLOR,
                        border=ft.Border.all(
                            1, ft.Colors.with_opacity(0.35, ft.Colors.BLACK)
                        ),
                        border_radius=ft.BorderRadius.all(2),
                    ),
                ],
            ),
        ),
    )


def alpha_strip(picker: ColorPicker) -> ft.Control:
    """透明度条：棋盘格衬底 + "全透明 → 当前色"的横向渐变。"""
    r, g, b, a = picker._rgba
    base = hex6(r, g, b)
    left = alpha_thumb_left(a)
    return ft.Container(
        width=SV_W,
        height=ALPHA_H,
        border_radius=ft.BorderRadius.all(3),
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=ft.GestureDetector(
            on_tap_down=picker._on_alpha,
            on_pan_start=picker._on_alpha,
            on_pan_update=picker._on_alpha,
            content=ft.Stack(
                width=SV_W,
                height=ALPHA_H,
                controls=[
                    checker(SV_W, ALPHA_H),
                    ft.Container(
                        width=SV_W,
                        height=ALPHA_H,
                        gradient=ft.LinearGradient(
                            begin=ft.Alignment.CENTER_LEFT,
                            end=ft.Alignment.CENTER_RIGHT,
                            colors=[ft.Colors.with_opacity(0.0, base), base],
                        ),
                    ),
                    ft.Container(
                        top=0,
                        bottom=0,
                        left=left,
                        width=THUMB,
                        bgcolor=_THUMB_COLOR,
                        border=ft.Border.all(
                            1, ft.Colors.with_opacity(0.35, ft.Colors.BLACK)
                        ),
                        border_radius=ft.BorderRadius.all(2),
                    ),
                ],
            ),
        ),
    )


def value_row(picker: ColorPicker) -> ft.Control:
    """一行：原 / 新对比块 + 十六进制输入框 + 数值记法切换。"""
    return ft.Row(
        spacing=8,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            compare(picker),
            ft.Container(expand=True, height=ROW_H, content=hex_box(picker)),
            format_button(picker),
        ],
    )


def hex_box(picker: ColorPicker) -> ft.Control:
    """面板里的十六进制输入框（带描边，便于看清输入区）。"""
    return ft.Container(
        height=ROW_H,
        border_radius=ft.BorderRadius.all(RADIUS["sm"]),
        border=ft.Border.all(
            1, ft.Colors.ERROR if picker._invalid else ft.Colors.OUTLINE_VARIANT
        ),
        padding=ft.Padding.symmetric(horizontal=10),
        alignment=ft.Alignment.CENTER_LEFT,
        content=ft.TextField(
            value=picker._editing.get("hex", picker._hex_display()),
            border=ft.NoInputBorder(),
            filled=False,
            dense=True,
            text_size=SMALL_SIZE,
            color=ft.Colors.ERROR if picker._invalid else ft.Colors.ON_SURFACE,
            content_padding=ft.Padding.symmetric(vertical=6),
            hint_text=HEX_HINT,
            hint_style=ft.TextStyle(size=SMALL_SIZE, color=ft.Colors.ON_SURFACE_VARIANT),
            input_filter=ft.InputFilter(allow=True, regex_string=_HEX_ALLOWED),
            on_change=picker._on_hex_change,
            on_submit=picker._on_hex_submit,
            on_blur=picker._on_hex_blur,
        ),
    )


def compare(picker: ColorPicker) -> ft.Control:
    """原 / 新对比：左半是展开面板时的原色，点它还原。"""
    half = COMPARE_W // 2
    return ft.Container(
        width=COMPARE_W,
        height=ROW_H,
        border_radius=ft.BorderRadius.all(RADIUS["sm"]),
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=ft.Row(
            spacing=0,
            controls=[
                ft.GestureDetector(
                    on_tap=lambda _e: picker.revert(),
                    mouse_cursor=ft.MouseCursor.CLICK,
                    tooltip=ft.Tooltip(message=t("ui.color.revert")),
                    content=swatch(picker._orig, w=half, h=ROW_H, radius=0),
                ),
                ft.Container(
                    width=1, height=ROW_H, bgcolor=ft.Colors.OUTLINE_VARIANT
                ),
                swatch(
                    picker._rgba, raw=picker._unsupported, w=half - 1, h=ROW_H, radius=0
                ),
            ],
        ),
    )


def format_button(picker: ColorPicker) -> ft.Control:
    """数值三件套的记法切换：RGB ⇄ HSL。"""
    label = picker._format.upper()
    return ft.Container(
        width=FMT_W,
        height=ROW_H,
        alignment=ft.Alignment.CENTER,
        border_radius=_FMT_RADIUS,
        border=_FMT_BORDER,
        bgcolor=HOVER_BG if picker._hover == "fmt" else None,
        on_click=lambda _e: picker._toggle_format(),
        on_hover=lambda e: picker._hover_key("fmt", truthy(e.data)),
        tooltip=ft.Tooltip(message=t("ui.color.format", format=label)),
        content=ft.Text(
            label,
            size=LABEL_SIZE,
            weight=ft.FontWeight.W_600,
            color=ft.Colors.ON_SURFACE_VARIANT,
        ),
    )


def num_row(picker: ColorPicker) -> ft.Control:
    """R / G / B（或 H / S / L）+ A 四个数值框，实时联动。"""
    return ft.Row(
        spacing=6,
        controls=[num_field(picker, *spec) for spec in picker._num_specs()],
    )


def num_field(picker: ColorPicker, key: str, prefix: str, value: int, hi: int) -> ft.Control:
    """单个数值框：边打字边生效，失焦 / 回车即归一。"""
    return ft.Container(
        expand=True,
        height=ROW_H,
        content=ft.TextField(
            value=picker._editing.get(key, str(value)),
            prefix=ft.Text(
                prefix,
                size=LABEL_SIZE,
                weight=ft.FontWeight.W_600,
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
            border=outline_input(
                radius=RADIUS["sm"], color=ft.Colors.OUTLINE_VARIANT
            ),
            filled=False,
            dense=True,
            text_size=SMALL_SIZE,
            text_align=ft.TextAlign.CENTER,
            content_padding=ft.Padding.symmetric(horizontal=4, vertical=4),
            input_filter=ft.InputFilter(allow=True, regex_string=r"[0-9]"),
            tooltip=ft.Tooltip(message=t("ui.color.range", name=prefix, max=hi)),
            on_change=lambda e, k=key: picker._on_num(k, e.data, commit=False),
            on_submit=lambda e, k=key: picker._on_num(k, e.data, commit=True),
            on_blur=lambda e, k=key: picker._on_num(k, e.data, commit=True),
        ),
    )


def preset_block(picker: ColorPicker, rows: list[list[str]]) -> ft.Control:
    """预设色板：点一下即选中，悬停描一圈主色。"""
    return ft.Column(
        spacing=PRESET_GAP,
        controls=[preset_row(picker, row) for row in rows],
    )


def preset_row(picker: ColorPicker, row: list[str]) -> ft.Control:
    """一行预设色块（等宽摊平，保持正方形）。"""
    height = picker._preset_h(len(row))
    return ft.Row(
        spacing=PRESET_GAP,
        controls=[preset_swatch(picker, color, height) for color in row],
    )


def preset_swatch(picker: ColorPicker, color: str, height: int) -> ft.Control:
    """单个预设色块。预设一律不透明，所以直接拿颜色当底色，不必铺棋盘格。"""
    rgba = parse_color(color, hex_alpha=picker._hex_alpha) or (0, 0, 0, 255)
    hot = picker._hover == f"p{color}"
    return ft.Container(
        expand=True,
        height=height,
        bgcolor=native_color(*rgba),
        border_radius=_PRESET_RADIUS,
        border=_PRESET_BORDER_HOT if hot else _PRESET_BORDER,
        on_click=lambda _e, c=color: picker._pick_preset(c),
        on_hover=lambda e, c=color: picker._hover_key(f"p{c}", truthy(e.data)),
        tooltip=ft.Tooltip(message=color),
    )


def footer(picker: ColorPicker) -> ft.Control:
    """页脚：左「还原」，右「清除 / 完成」。"""
    controls: list[ft.Control] = [
        picker._link_button(
            "revert",
            t("ui.common.revert"),
            picker.revert,
            enabled=picker._orig is not None,
        ),
        ft.Container(expand=True),
    ]
    if picker.clearable:
        controls.append(
            picker._link_button(
                "clear",
                t("ui.common.clear"),
                picker.clear,
                enabled=picker.value is not None,
            )
        )
    controls.append(picker._link_button("done", t("ui.common.done"), picker.close))
    return ft.Container(
        height=FOOTER_H,
        padding=ft.Padding.only(left=2, right=2),
        content=ft.Row(
            vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=controls
        ),
    )


def swatch(
    rgba: tuple[int, int, int, int] | None,
    *,
    raw: str | None = None,
    w: float,
    h: float,
    radius: float = CHIP_RADIUS,
    border: bool = False,
) -> ft.Control:
    """固定尺寸的色块：棋盘格衬底 + 颜色层。

    ``raw`` 给了就把它当 flet 色值直接铺（解析不了的原值走这条，交给 Flutter
    自己解析）；``rgba`` 为 ``None`` 时只画棋盘格，表示"没有颜色"。
    """
    if raw is not None:
        inner: ft.Control = ft.Container(width=w, height=h, bgcolor=raw)
    else:
        layers: list[ft.Control] = [checker(w, h)]
        if rgba is not None:
            layers.append(
                ft.Container(width=w, height=h, bgcolor=native_color(*rgba))
            )
        inner = ft.Stack(width=w, height=h, controls=layers)
    return ft.Container(
        width=w,
        height=h,
        border_radius=ft.BorderRadius.all(radius),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.15, ft.Colors.ON_SURFACE))
        if border
        else None,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=inner,
    )
