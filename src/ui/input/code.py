"""代码类组件 (Code / Json / CodeEditor / CodeView) —— 纯 Flet 实现。

四个组件共用一套内核：:func:`CodeEditor` 负责「高亮浏览 + 原生编辑」双态，
:func:`Code` 是它的只读封装，:func:`Json` 再固定 JSON 语言与行号默认值，
:func:`CodeView` 在最外面加一层「效果 + 可折叠源码 + 一键复制」。不依赖
``flet-code-editor``：Flet 原生 ``TextField`` 提供光标 / 选区 / IME / 撤销，
高亮层是一组 ``TextSpan``，二者叠在同一个 ``Stack`` 里。

三条实测约束（改前先读，逐条都有真机探针背景）：

1. **叠层必须同度量**：字体族 / 字号 / 行高 / 字距四项在高亮层与编辑层显式同值，
   并给编辑框 ``force_strut_height=False`` 的 strut。否则含中文或 emoji 的行
   会让两层行盒差 1px，光标逐行上飘。
2. **客户端手里的文本优先**：Flet 把 Dart 上报的属性写回上一次渲染的控件对象，
   所以「是否下发 value」必须看文档文本是否等于我们最后确知客户端持有的文本。
   连打回车时若拿旧文档回灌，光标会跳到文末并吞掉输入。
3. **监听器包住整个正文**：``KeyboardListener`` 只给自己松约束，包在编辑框外面
   会让多行 TextField 缩到 intrinsic width、折行提前。放在 ``Stack`` 外层才对。

组件同时面向三种读者：

* 用户：等宽字体、行号、语法色、Tab 缩进、复制反馈，都是桌面编辑器的直觉；
* 开发：所有回调沿用 Flet 事件签名，值始终从 ``event.control.value`` 取；
* Agent：``SPECS`` 是四份可机读说明，``CodePalette`` / ``CodeLineDecor`` 的
  字段就是全部可配置项，没有藏在闭包里的魔数。
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import math
from collections.abc import Callable, Collection, Mapping, Sequence
from typing import Any
from dataclasses import replace

import flet as ft

from ui.core.fonts import (
    active_family,
    body_font_fallback,
    mono_advance_em,
    monospace_family,
)
from ui.core.i18n import register_messages, use_t
from ui.core.motion import animate, animate_style, curve_of, duration_of
from ui.core.spec import Api, Example, Spec, info, run, tip, warn
from ui.core.theme import use_theme_colors
from ui.core.tokens import (
    FONT_SIZE,
    ICON_SIZE,
    RADIUS,
    SPACE,
    ThemeModeColors,
)
from ui.layout.expander import Expander

from ._code_text import (
    COMMENT,
    COMMON_LANGUAGES,
    DEFAULT,
    ERROR,
    FUNCTION,
    KEYWORD,
    LINE_HEIGHT,
    NUMBER,
    OPERATOR,
    STRING,
    TYPE,
    VARIABLE,
    CodeHeader,
    CodeLanguage,
    CodeLineDecor,
    CodePalette,
    CodeTextLayout,
    CodeTheme,
    GutterStyle,
    apply_indent,
    caret_offset_in_code,
    clear_highlight_cache,
    edit_strut,
    emphasize_spec,
    font_fallback,
    highlight_lines,
    lang_display,
    lang_entries,
    line_visual_row_count,
    measure_mono_width,
    span_style,
)
from ._json_fold import DisplayRow, FoldNode, fold_index, fold_row_spans, visible_lines

__all__ = [
    "CODE_PALETTE_DARK",
    "CODE_SPEC",
    "CODE_SYNTAX_DARK",
    "CODE_SYNTAX_LIGHT",
    "COMMENT",
    "DEFAULT",
    "EDITOR_SPEC",
    "ERROR",
    "FUNCTION",
    "JSON_SPEC",
    "KEYWORD",
    "NUMBER",
    "OPERATOR",
    "SPECS",
    "STRING",
    "TYPE",
    "VARIABLE",
    "VIEW_SPEC",
    "Code",
    "CodeEditor",
    "CodeHeader",
    "CodeLanguage",
    "CodeLineDecor",
    "CodePalette",
    "CodeTextLayout",
    "CodeTheme",
    "CodeView",
    "GutterStyle",
    "Json",
    "clear_highlight_cache",
    "highlight_lines",
]

_log = logging.getLogger(__name__)

# 三语文案随模块注册：顶部行的语言 / 行数 / 折叠 / 复制，以及 CodeView 的折叠标题。
# 缺翻译时 i18n 会回退，不会把键名显示给用户，也不会因为没装 I18nProvider 就抛异常。
for _code, _messages in (
    (
        "zh-CN",
        {
            "ui.code.copy": "复制代码",
            "ui.code.copied": "已复制",
            "ui.code.select_language": "选择代码语言",
            "ui.code.fold": "折叠",
            "ui.code.unfold": "展开",
            "ui.code.wrap": "自动折行",
            "ui.code.nowrap": "取消自动折行",
            "ui.code.lines": "{n} 行",
            "ui.code.view_source": "查看代码",
            "ui.json.keys": "{n} 个键",
            "ui.json.items": "{n} 项",
        },
    ),
    (
        "zh-TW",
        {
            "ui.code.copy": "複製程式碼",
            "ui.code.copied": "已複製",
            "ui.code.select_language": "選擇程式語言",
            "ui.code.fold": "摺疊",
            "ui.code.unfold": "展開",
            "ui.code.wrap": "自動折行",
            "ui.code.nowrap": "取消自動折行",
            "ui.code.lines": "{n} 行",
            "ui.code.view_source": "查看程式碼",
            "ui.json.keys": "{n} 個鍵",
            "ui.json.items": "{n} 項",
        },
    ),
    (
        "en-US",
        {
            "ui.code.copy": "Copy code",
            "ui.code.copied": "Copied",
            "ui.code.select_language": "Select language",
            "ui.code.fold": "Collapse",
            "ui.code.unfold": "Expand",
            "ui.code.wrap": "Wrap lines",
            "ui.code.nowrap": "Unwrap lines",
            "ui.code.lines": "{n} lines",
            "ui.code.view_source": "View code",
            "ui.json.keys": "{n} keys",
            "ui.json.items": "{n} items",
        },
    ),
):
    register_messages(_code, _messages)
del _code, _messages

# 紧凑头部/代码窗格的几何 token（与项目其他工具栏同一套 4px 网格）。
_HEADER_H = 28.0
_HEADER_BUTTON = 24.0
_GAP_XS = 2.0
_GAP_SM = 4.0
_GAP_MD = 6.0
_GAP_LG = 8.0
_EDIT_MIN_WIDTH = 420.0
# 折叠柄列宽：14px 方向盘 + 两侧各 1px，与正文行盒同高居中。
_FOLD_W = 16.0
# 短代码块的最小高度：空内容时不能塌成一条线。
_MIN_CODE_HEIGHT = 48

# 语言 / 主题枚举与文档标签共用一份数据。
_LANGUAGE_LABELS = dict(COMMON_LANGUAGES)


def _is_dark(colors: ThemeModeColors) -> bool:
    """当前是否暗色主题 —— 与配色配置共用同一个 ``theme_mode`` 事实源。

    旧实现读 ``page.theme_mode == DARK``：它要靠 ThemeProvider 的 effect 晚一帧
    才写进页面，且 ``mode="system"`` 跟随时永远不是 ``DARK``。``colors.mode``
    是解析后的实际模式（system 已换算成 light / dark），不会有这两处错位。
    """
    return colors.mode == "dark"


def _key_down_state(e: ft.KeyboardEvent) -> tuple[bool, bool] | None:
    """按下的是哪个修饰键：返回 ``(shift, ctrl)``；不是修饰键返回 ``None``。

    键名统一走 ``ft.KeyboardKey`` 枚举（flet 1.2 起事件里的键就是这个枚举，
    它与自己的字符串值相等）；没收录的键是普通字符串，这里也不关心。
    """
    key = e.key
    if key in _SHIFT_KEYS:
        return True, False
    if key in _CTRL_KEYS:
        return False, True
    return None


#: 左右两个修饰键各是一枚枚举成员，再加无方向的那一枚（键盘事件可以是任意一个）。
_SHIFT_KEYS: frozenset[ft.KeyboardKey] = frozenset(
    {ft.KeyboardKey.SHIFT, ft.KeyboardKey.SHIFT_LEFT, ft.KeyboardKey.SHIFT_RIGHT}
)
_CTRL_KEYS: frozenset[ft.KeyboardKey] = frozenset(
    {
        ft.KeyboardKey.CONTROL,
        ft.KeyboardKey.CONTROL_LEFT,
        ft.KeyboardKey.CONTROL_RIGHT,
    }
)


# 语法高亮的唯一真源：语义类别 → 颜色（亮 / 暗各一套）。
# Pygments 负责切 token，这一层负责上色；宿主传 palette.syntax 时可整体覆盖。
# 色值沿用 GitHub Light / One Dark 色阶，主题切换只需换一套色板。
CODE_SYNTAX_LIGHT: dict[str, str] = {
    "kw": "#CF222E",  # 关键字、控制流
    "str": "#0A3069",  # 字符串
    "com": "#6E7781",  # 注释
    "num": "#0550AE",  # 数字、常量
    "fn": "#8250DF",  # 函数名、内置名
    "type": "#953800",  # 类、命名空间、装饰器
    "var": "#24292F",  # 变量、属性
    "op": "#57606A",  # 运算符、标点
    "err": "#CF222E",  # 词法错误
}
CODE_SYNTAX_DARK: dict[str, str] = {
    "kw": "#C08BD8",  # 关键字、控制流（柔紫）
    "str": "#8FBF7F",  # 字符串（柔绿）
    "com": "#6E7A86",  # 注释（中性灰，最弱）
    "num": "#D9A05B",  # 数字、常量（柔琥珀）
    "fn": "#7FB2E8",  # 函数名、内置名（柔蓝）
    "type": "#D8C078",  # 类、命名空间、装饰器（柔黄）
    "var": "#D98C8C",  # 变量、属性（柔珊瑚）
    "op": "#9AA4B0",  # 运算符、标点（中性）
    "err": "#D98C8C",  # 词法错误
}


#: 固定深色代码面板：明暗主题下都保持"纸与墨"的对比（文档站与示例面板用）。
#: 顶部行单列一档底色，复制成功的绿色也取深底可见的一档。
CODE_PALETTE_DARK = CodePalette(
    fg="#C9D1D9",
    bg="#0E1117",
    header_bg="#151A22",
    gutter_bg="#0E1117",
    border="#232A35",
    current_line="#58A6FF",
    cursor="#58A6FF",
    selection="#264F78",
    muted="#8B949E",
    success="#3FB950",
    syntax=dict(CODE_SYNTAX_DARK),
)


def _default_palette(dark: bool) -> CodePalette:
    """按当前主题选内置色板，保证语法高亮默认可见。"""
    return CodePalette(syntax=dict(CODE_SYNTAX_DARK if dark else CODE_SYNTAX_LIGHT))


def _only_border(**sides: ft.BorderSide | None) -> ft.Border:
    """只画指定的边；未指定的填 ``BorderSide.none``，不改变盒子宽度。"""
    keys = ("left", "top", "right", "bottom")
    return ft.Border(**{k: sides.get(k) or ft.BorderSide.none() for k in keys})


# ---------------------------------------------------------------------------
# 顶部行：文件 / 语言 / 行数 / 复制 / 折叠
# ---------------------------------------------------------------------------
def _copy_icon(copied: bool, color: str) -> ft.Control:
    """复制反馈图标：缩放切换出对钩，状态变化才动。

    显式 ``key`` 是必要的：光标移动、行号高亮等重渲染会重建同一控件树，
    没有 key 时 AnimatedSwitcher 会把"新对象"当成新内容反复播放动画。
    """
    return ft.AnimatedSwitcher(
        content=ft.Icon(
            ft.Icons.CHECK_ROUNDED if copied else ft.Icons.CONTENT_COPY,
            size=ICON_SIZE["sm"],
            color=color,
            key="copied" if copied else "copy",
        ),
        duration=duration_of("enter"),
        reverse_duration=duration_of("exit"),
        switch_in_curve=curve_of("enter"),
        switch_out_curve=curve_of("exit"),
        transition=ft.AnimatedSwitcherTransition.SCALE,
    )


def _wrap_toggle(
    wrapped: bool,
    *,
    color: str,
    muted: str,
    tooltip: str,
    on_click: Callable[[], None],
) -> ft.Control:
    """折行开关：图标不变，状态靠「同色淡底 + 前景色」表达。

    不做一套“不折行”图标是刻意的：Material 只有 ``WRAP_TEXT`` 一支折行图标，硬造
    一个反向图标会让两个状态看起来像两个功能。铺一层淡底就是开关按下的通用语言，
    几何与复制按钮完全一致（22 见方、图标 14）。
    """
    return ft.Container(
        width=_HEADER_BUTTON,
        height=_HEADER_BUTTON,
        border_radius=RADIUS["xs"],
        bgcolor=ft.Colors.with_opacity(0.12, color) if wrapped else None,
        animate=animate("state"),
        alignment=ft.Alignment.CENTER,
        ink=True,
        tooltip=tooltip,
        on_click=lambda e: on_click(),
        content=ft.Icon(
            ft.Icons.WRAP_TEXT,
            size=ICON_SIZE["sm"],
            color=color if wrapped else muted,
        ),
    )


def _build_header(
    cfg: CodeHeader,
    palette: CodePalette,
    tr: Callable[..., str],
    *,
    colors: ThemeModeColors,
    font_family: str | None = None,
    font_family_fallback: list[str] | None = None,
    copied: bool = False,
    on_copy: Callable[[], None] | None = None,
    wrapped: bool = True,
    on_toggle_wrap: Callable[[], None] | None = None,
) -> ft.Control:
    """把 :class:`CodeHeader` 配置渲染成紧凑工具栏（纯函数，不含状态）。

    几何刻意与正文同一套 token：行高 ``_HEADER_H``、间距 ``_GAP_SM``、圆角
    ``RADIUS["xs"]``，图标按钮是固定见方的 ``Container`` 而不是 ``IconButton``
    （后者固有 40px，会把硬锁的行高顶大并静默裁切，真机探针已验证）。

    ``copied`` / ``on_copy`` / ``wrapped`` / ``on_toggle_wrap`` 由调用方
    （:func:`CodeEditor`）注入：它把宿主回调与组件内置行为合并成一个可点入口。
    复制成功后图标缩放出绿色对钩并铺一层同色淡底，1.2 秒后自行退回（定时器在
    调用方，本函数保持无状态）。“折行”排在同组最右（复制左侧）—— 它只影响
    排版，不该夹在稿件信息（语言 / 行数）中间。
    没有 ``on_change_language`` 时语言画静态标签：只读代码块的菜单点不动，
    不该长得像能点。折叠只有宿主给了 ``on_toggle_collapse`` 才画，避免假入口。
    文案优先取宿主覆盖值，否则走 i18n——两条路径都不是硬编码中文，切语言即时生效。
    ``font_family`` / ``font_family_fallback`` 是界面文案（语言名 / 行数）的字体配置：
    调用方传 cs-ui 正文字体族 + 正文回退链（等宽族不含 CJK 字形）；缺回退链时按族名补链。
    ``colors`` 是当前 ``theme_mode`` 的配色配置：复制成功态的语义绿由它给，
    回调函数里现拼的克隆控件才能和整页一起换档。
    """
    fg = cfg.fg or palette.fg
    muted = cfg.muted or palette.muted
    success = palette.success or colors.text("success")
    fb = (
        font_family_fallback
        if font_family_fallback is not None
        else (font_fallback(font_family) if font_family else None)
    )

    def _icon_button(
        icon: str,
        tooltip: str,
        color: str,
        on_click: Callable[[], None],
    ) -> ft.Control:
        return ft.Container(
            width=_HEADER_BUTTON,
            height=_HEADER_BUTTON,
            border_radius=RADIUS["xs"],
            alignment=ft.Alignment.CENTER,
            ink=True,
            tooltip=tooltip,
            on_click=lambda e: on_click(),
            content=ft.Icon(icon, size=ICON_SIZE["sm"], color=color),
        )

    controls: list[ft.Control] = []
    if cfg.on_toggle_collapse is not None:
        controls.append(
            _icon_button(
                ft.Icons.EXPAND_MORE if cfg.collapsed else ft.Icons.EXPAND_LESS,
                (cfg.unfold_label or tr("ui.code.unfold"))
                if cfg.collapsed
                else (cfg.fold_label or tr("ui.code.fold")),
                muted,
                cfg.on_toggle_collapse,
            )
        )

    lang_text = ft.Text(
        value=lang_display(cfg.language),
        size=FONT_SIZE["small"],
        color=muted,
        font_family=font_family,
        font_family_fallback=fb,
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
    )
    change_lang = cfg.on_change_language

    if change_lang is None:
        controls.append(lang_text)
    else:
        entries = cfg.langs if cfg.langs is not None else lang_entries(cfg.language)
        accent = palette.current_line or ft.Colors.PRIMARY
        check_size = ICON_SIZE["xs"]

        def _lang_click(e: ft.ControlEvent, key: str) -> None:
            change_lang(key)

        def _lang_item(key: str, text: str) -> ft.Control:
            selected = key == cfg.language
            return ft.PopupMenuItem(
                height=32,
                padding=ft.Padding.symmetric(horizontal=10),
                mouse_cursor=ft.MouseCursor.CLICK,
                on_click=(lambda e, k=key: _lang_click(e, k)),
                content=ft.Row(
                    spacing=_GAP_MD,
                    tight=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        # 选中标记占固定槽位：不用 Material 的 checked——它只给
                        # 选中行加宽前导，未选中行不会同步缩进，整列文字左缘参差。
                        ft.Icon(ft.Icons.CHECK_ROUNDED, size=check_size, color=accent)
                        if selected
                        else ft.Container(width=check_size, height=check_size),
                        ft.Text(
                            value=text,
                            size=FONT_SIZE["small"],
                            color=accent if selected else fg,
                            weight=ft.FontWeight.W_500
                            if selected
                            else ft.FontWeight.W_400,
                            font_family=font_family,
                            font_family_fallback=fb,
                            max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                    ],
                ),
            )

        controls.append(
            ft.PopupMenuButton(
                height=_HEADER_BUTTON,
                padding=ft.Padding.symmetric(horizontal=_GAP_SM, vertical=0),
                border_radius=RADIUS["xs"],
                tooltip=cfg.select_language_label or tr("ui.code.select_language"),
                menu_position=ft.PopupMenuPosition.UNDER,
                bgcolor=palette.header_bg or None,
                elevation=4,
                shape=ft.RoundedRectangleBorder(
                    radius=RADIUS["md"],
                    side=ft.BorderSide(1, palette.border),
                ),
                menu_padding=ft.Padding.symmetric(vertical=4, horizontal=4),
                size_constraints=ft.BoxConstraints(
                    min_width=196, max_width=236, max_height=340
                ),
                popup_animation_style=animate_style("enter"),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=RADIUS["xs"]),
                    padding=ft.Padding.all(0),
                    bgcolor=ft.Colors.with_opacity(0.05, fg),
                    overlay_color=ft.Colors.with_opacity(0.10, fg),
                ),
                content=ft.Row(
                    controls=[
                        ft.Text(
                            value=lang_display(cfg.language),
                            size=FONT_SIZE["small"],
                            color=fg,
                            font_family=font_family,
                            font_family_fallback=fb,
                            max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        ft.Icon(
                            ft.Icons.ARROW_DROP_DOWN,
                            size=ICON_SIZE["sm"],
                            color=muted,
                        ),
                    ],
                    spacing=1,
                    tight=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                items=[_lang_item(key, text) for key, text in entries],
            )
        )

    controls.append(ft.Container(expand=True))

    if cfg.line_count > 0:
        controls.append(
            ft.Text(
                value=(cfg.lines_label or tr("ui.code.lines")).format(n=cfg.line_count),
                size=FONT_SIZE["caption"],
                color=muted,
                font_family=font_family,
                font_family_fallback=fb,
            )
        )

    if on_toggle_wrap is not None:
        controls.append(
            _wrap_toggle(
                wrapped,
                color=fg,
                muted=muted,
                tooltip=(
                    (cfg.nowrap_label or tr("ui.code.nowrap"))
                    if wrapped
                    else (cfg.wrap_label or tr("ui.code.wrap"))
                ),
                on_click=on_toggle_wrap,
            )
        )

    if on_copy is not None:
        controls.append(
            ft.Container(
                width=_HEADER_BUTTON,
                height=_HEADER_BUTTON,
                border_radius=RADIUS["xs"],
                bgcolor=ft.Colors.with_opacity(0.16, success) if copied else None,
                animate=animate("state"),
                alignment=ft.Alignment.CENTER,
                ink=True,
                tooltip=(cfg.copied_label or tr("ui.code.copied"))
                if copied
                else (cfg.copy_label or tr("ui.code.copy")),
                on_click=lambda e: on_copy(),
                content=_copy_icon(copied, success if copied else muted),
            )
        )

    return ft.Container(
        bgcolor=palette.header_bg or None,
        content=ft.Row(
            controls=controls,
            spacing=_GAP_SM,
            height=_HEADER_H,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding.only(left=_GAP_MD, right=_GAP_MD),
    )


# ---------------------------------------------------------------------------
# 主组件
# ---------------------------------------------------------------------------
def CodeEditor(
    value: str = "",
    *,
    language: str | CodeLanguage = "",
    segments: Sequence[Sequence[tuple[str, str]]] | None = None,
    palette: CodePalette | None = None,
    shadow: list[ft.BoxShadow] | None = None,
    font_family: str | None = None,
    font_size: float = FONT_SIZE["small"],
    line_height: float = LINE_HEIGHT,
    word_wrap: bool = True,
    content_width: float | None = None,
    width: float | None = None,
    height: int | None = None,
    min_height: int | None = None,
    padding: ft.PaddingValue | None = None,
    read_only: bool = False,
    gutter_style: GutterStyle | None = None,
    folds: Mapping[int, FoldNode] | None = None,
    folded: Collection[int] = (),
    on_toggle_fold: Callable[[int], None] | None = None,
    collapsed: bool = False,
    collapsed_content: ft.Control | None = None,
    header: CodeHeader | ft.Control | None = None,
    card: bool = True,
    divider: bool = True,
    selected: bool = False,
    decor: CodeLineDecor | None = None,
    layout: CodeTextLayout | None = None,
    simple_edit: bool = False,
    edit_request: int = 0,
    edit_request_offset: int | None = None,
    on_edit_request_consumed: Callable[[int], None] | None = None,
    on_change: Callable[[str], None] | None = None,
    on_focus: Callable[[ft.ControlEvent], None] | None = None,
    on_blur: Callable[[], None] | None = None,
    on_selection_change: Callable[[ft.Event], None] | None = None,
    field_ref: ft.Ref | None = None,
    key: str | None = None,
) -> ft.Control:
    """原生代码编辑框；``read_only=True`` 即为只读代码块的内核。

    Args:
        value: 源码文本（受控）。
        language: Pygments 语言标识；为空时回退到 ``header`` 的 language。
            ``segments`` 给定时优先用预分词结果。
        segments: ``((文本, 语义类别), …)`` 的逐行结果，行数须与 ``value`` 一致。
        palette: 语义色与结构色；``None`` 用 M3 角色色。
        shadow: 卡片阴影；``None`` 不画。
        font_family / font_size / line_height: 高亮层与编辑层共用的字体度量。
            回退链按 cs-ui 字体配置自动成对补齐（等宽族不含 CJK 字形，中文按字重优先走
            随包普惠体 Regular / Bold，再落到平台回退链）。
        word_wrap: 是否折行：开则按容器宽度折行，关则整块横向滚动。它既是初值，
            也是期望值；顶部行的折行开关点过之后以用户选择为准（见 ``CodeHeader``）。
        content_width: 父级可用宽度；用于把点击坐标映射为字符偏移。
        width / height / min_height: 几何；``height`` 给定时正文在框内滚动。
        padding: 正文内边距；``None`` 表示贴边（编辑器视口场景）。
        read_only: 只读；仍可选中复制，但不进入编辑态。
        gutter_style: 行号槽；默认显示行号，``show_line_numbers=False`` 时整列不画。
        folds: 可折叠节点（``开启行 → 节点``），由 :mod:`._json_fold` 扫出；
            只在只读浏览态生效，非空时行首多一列折叠柄。
        folded: 已收起的开启行集合；不在 ``folds`` 里的键会被自然忽略。
        on_toggle_fold: 点击折叠柄；收到开启行号。``None`` 时图标只当结构提示、点击无响应。
        collapsed / collapsed_content: 整块折叠态与预览控件。折叠由宿主控制，内核只在
            状态切换后卸载正文（用 effect，不在渲染期写状态），保证 hook 次序稳定。
        header: 顶部行。传 :class:`CodeHeader` 用内建工具栏（语言 / 行数 /
            复制 / 折叠，缺回调自动省略对应按钮，复制自带剪贴板兜底）；
            传 ``ft.Control`` 用完全自定义的头部；``None`` 时不画。
            二者都与正文之间画分隔线。
        card: 是否画卡片底色 / 圆角 / 描边；源码视口场景传 ``False``。
        divider: 头部与正文之间的 1px 细线。
        selected: 整块落在向外选区里时逐行铺选中底色。
        decor: 逐行差异标注（对比视图用），普通场景不用。
        layout: 可选精确文本度量器（如 HarfBuzz）。
        simple_edit: 编辑时不叠高亮层（大文件性能分支）；行号槽独立保留。
        edit_request / edit_request_offset: 外部请求进入编辑态的一次性序号与光标。
        on_edit_request_consumed: 兑现请求后回报调用方，避免重建时重复消费。
        on_change: 文本变化，收到纯字符串（与 SearchField 一致）。
        on_focus / on_blur / on_selection_change: 沿用 Flet 事件签名。
        field_ref: 外部持有的编辑框引用。
        key: 编辑框的稳定 key；重渲染时复用控件，不打断 IME 与撤销栈。
    """
    colors = use_theme_colors()  # 订阅主题：暗色语法色板与复制成功绿都按当前档取
    dark = _is_dark(colors)
    if palette is None or not palette.syntax:
        # 宿主没给语义色（或给了空表）时补齐内置色板：空表不能把高亮"覆盖掉"。
        p = (
            _default_palette(dark)
            if palette is None
            else replace(
                palette, syntax=dict(CODE_SYNTAX_DARK if dark else CODE_SYNTAX_LIGHT)
            )
        )
    else:
        p = palette
    gut = gutter_style or GutterStyle()
    dec = decor or CodeLineDecor()
    tr = use_t()
    # 代码控件默认等宽：漏传字体家族时，高亮层与编辑层的度量都按比例字体算，
    # 折行点与光标会随字符累积漂移。
    font_family = font_family or monospace_family()
    # 族名与回退链成对使用：等宽族 JetBrains Mono 不含 CJK 字形，回退链首位是随包
    # 普惠体（Regular / Bold），中文代码注释与整页字体风格一致；系统字体仍兜底。
    fallback = font_fallback(font_family)

    # 语言只解析一次：header 与正文谁给了就用谁，避免「顶部写着 Python、
    # 正文却按纯文本渲染」这类两处不同步的高亮缺失。
    header_cfg = header if isinstance(header, CodeHeader) else None
    lang_key = str(language or "")
    if not lang_key and header_cfg is not None:
        lang_key = str(header_cfg.language or "")

    # ---- 顶部行状态：内建复制的反馈 ----
    # 宿主可在 CodeHeader.on_copy 里接自己的剪贴板服务；没给时组件用内置
    # Clipboard 兜底，这样单独 new 一个 CodeEditor 也有能用的复制按钮。
    header_copied, set_header_copied = ft.use_state(False)
    header_clipboard_ref = ft.use_ref(None)
    copy_seq_ref = ft.use_ref(0)

    # ---- 折行：视图偏好，不上升为文档状态 ----
    # 宿主传的 ``word_wrap`` 是**期望值**；用户点过按钮后以用户选择为准（``None`` 表示
    # 还没点过）。这样既不需要宿主持有一份 state，又不会在父组件无关重渲染时
    # 把用户刚切好的视图拉回去。
    wrap_override, set_wrap_override = ft.use_state(None)

    # ---- 组件内状态 ----
    # 本地文本缓冲：父组件不一定在每次击键后重渲染（文档是 observable，重渲染
    # 可能滞后一帧），但编辑框必须立刻拿到刚敲入 / Tab 缩进后的文本。
    # 判据是「prop 是否变了」：变了就是外部改写（撤销 / 其它视图改文档），覆盖
    # 本地缓冲；prop 没变则以本地缓冲为准，避免把客户端抢跑的输入推回去。
    code_ref = ft.use_ref(value or "")
    prop_ref = ft.use_ref(value or "")
    # 交互状态用 use_state 驱动重渲染；文本类状态用 ref 存最新值。
    is_editing, set_editing = ft.use_state(False)
    edit_focused, set_edit_focused = ft.use_state(False)
    caret_line, set_caret_line = ft.use_state(-1)
    tab_epoch, set_tab_epoch = ft.use_state(0)
    text_epoch_ref = ft.use_ref(0)
    bump_version, set_bump_version = ft.use_state(0)

    def _bump() -> None:
        set_bump_version(bump_version + 1)

    text_epoch = text_epoch_ref.current
    local_field_ref = ft.use_ref(None)
    caret_ref = ft.use_ref(None)
    shift_ref = ft.use_ref(False)
    ctrl_ref = ft.use_ref(False)
    tab_pending_ref = ft.use_ref(False)
    pending_caret_ref = ft.use_ref(None)
    suppress_selection_ref = ft.use_ref(None)
    tap_pos_ref = ft.use_ref(None)
    client_text_ref = ft.use_ref(None)
    # 单层编辑态的行号槽缓存：静态行号列只在折行布局/样式变化时重建，
    # 折行行数按「行文本」缓存（单次击键只重新测量改动的那一行）。
    simple_gutter_ref = ft.use_ref(None)
    wrap_rows_cache_ref = ft.use_ref(None)

    incoming = value or ""
    if prop_ref.current != incoming:
        prop_ref.current = incoming
        code_ref.current = incoming
    code = code_ref.current
    line_count = max(1, code.count("\n") + 1)
    digits = len(str(line_count))
    # 分词结果只有一份：顶部行、折叠、正文、行号都指同一批行。
    lines = segments if segments is not None else highlight_lines(code, lang_key)

    def _consume_edit_request() -> None:
        """外部（相邻行方向键）请求进入编辑态；只在序号变化时消费一次。"""
        if not edit_request or read_only:
            return
        if on_edit_request_consumed is not None:
            on_edit_request_consumed(edit_request)
        if edit_request_offset is not None:
            off = max(0, min(int(edit_request_offset), len(code)))
            pending_caret_ref.current = (off, off)
        _enter_edit()

    ft.use_effect(_consume_edit_request, [edit_request])

    # ---- 几何 ----
    wrap = bool(word_wrap) if wrap_override is None else wrap_override
    wrap = wrap and content_width != float("inf")
    text_h = round(font_size * line_height)
    # 行号列宽 = 位数 × 单字宽 + 间距。单字宽跟着字体走（JetBrains Mono 0.6em、
    # Consolas 0.55em）：写死 0.5em 会让四位行号被吃掉一截。
    # ``show_line_numbers=False`` 时整列不画（Json 用它换成折叠柄列）：画一列空号槽
    # 等于白扔 26px 给不存在的信息，而“有行号”本身会被读者当成可引用的坐标。
    gutter_w = 0.0
    if gut.show_line_numbers:
        gutter_w = gut.width or max(
            26, round(digits * font_size * mono_advance_em(font_family)) + _GAP_LG
        )
    # 折叠只在只读浏览态成立：编辑时高亮层必须与文本框逐行对齐，收起行会让二者脱节。
    # 行数对不上（宿主给的 segments 少几行）时宁可不折，也不能拿错行去配对。
    fold_nodes = folds or {}
    show_folds = bool(fold_nodes) and read_only and len(lines) == line_count
    fold_w = _FOLD_W if show_folds else 0.0
    lead_w = gutter_w + fold_w + (_GAP_XS if gutter_w and fold_w else 0.0)
    opacity = 0.18 if dark else 0.04
    gutter_bg = p.gutter_bg or ft.Colors.with_opacity(opacity, p.fg)
    border_color = p.border
    # 顶部行有独立底色时贴紧卡片顶边，否则 2px 内边距会露出一条正文底色。
    header_gap = 0 if p.header_bg else _GAP_XS
    text_area_w: float = (
        max(1.0, float(content_width) - 2 * _GAP_MD - lead_w)
        if wrap and content_width is not None
        else float("inf")
    )

    # ============================ 浏览态 ============================
    def _gutter_cell(n: int, active: bool = False) -> ft.Control:
        """行号数字单元格：透明底、固定列宽、顶右对齐，行号摘出外层 SelectionArea。

        底色 / 当前行高亮 / 左右标记与分隔线由 :func:`_gutter_band` 铺满整行高度。
        """
        num_color = p.current_line if active else ft.Colors.with_opacity(0.55, p.muted)
        return ft.Container(
            content=ft.Text(
                value=str(n),
                size=max(9, round(font_size * 0.78)),
                color=num_color,
                font_family=font_family,
                font_family_fallback=fallback,
                weight=ft.FontWeight.W_500 if active else ft.FontWeight.NORMAL,
                text_align=ft.TextAlign.RIGHT,
                height=text_h,
                # 自带选区容器 ⇒ 外层拖选不会把行号混进剪贴板。
                selectable=True,
                enable_interactive_selection=False,
            ),
            width=gutter_w,
            height=text_h,
            alignment=ft.Alignment.TOP_RIGHT,
            padding=ft.Padding.only(top=_GAP_SM, right=_GAP_MD),
        )

    def _gutter_band(
        active: bool, mark: str | None, selected_row: bool
    ) -> ft.Container:
        """行号槽底板：`top=0 / bottom=0` 随 Stack 上下贴边铺满整行高度。

        不能写死 ``height=text_h``：含中文/emoji 的代码行使用回退字形，行盒更高，
        底槽会在行尾下方露出缺口；也不能用行 Row 的 ``STRETCH`` —— 外层是自然
        排版的 Column（高度无上界），STRETCH 会把跨轴约束变成无穷大，Flutter
        布局产生 NaN。
        """
        bar = dec.mark_colors.get(mark or "", "") if mark else ""
        return ft.Container(
            left=0,
            top=0,
            bottom=0,
            width=gutter_w,
            bgcolor=(
                ft.Colors.with_opacity(0.26, p.current_line)
                if active
                else (None if selected_row else gutter_bg)
            ),
            border=_only_border(
                right=ft.BorderSide(1, border_color),
                left=ft.BorderSide(3, bar) if bar else None,
            ),
        )

    def _nowrap_fill_width() -> float:
        longest = max(code.split("\n"), key=len, default="")
        return max(
            _EDIT_MIN_WIDTH, measure_mono_width(longest, font_size, font_family, layout)
        )

    def _fold_summary(node: FoldNode) -> str:
        """收起行的摘要：``3 个键`` / ``5 项``。空容器不写“0 个键”，那是噪声。"""
        if node.count <= 0:
            return ""
        return tr("ui.json.keys" if node.is_object else "ui.json.items").format(
            n=node.count
        )

    def _fold_cell(node: FoldNode | None, line_idx: int, is_folded: bool) -> ft.Control:
        """折叠柄：容器的开启行才有图标，其余行留等宽空位保持正文左缘对齐。

        收起时箭头朝右并加深一档：收起行是自己唯一的展开入口，不能和展开行一样淡。
        点击热区是整格而不是 14px 图标——差几个像素点不中，是树形控件最常见的挫败感。
        """
        clickable = node is not None and on_toggle_fold is not None
        return ft.Container(
            width=_FOLD_W,
            height=text_h,
            alignment=ft.Alignment.CENTER,
            border_radius=RADIUS["xs"],
            ink=clickable,
            tooltip=(
                (tr("ui.code.unfold") if is_folded else tr("ui.code.fold"))
                if clickable
                else None
            ),
            on_click=(lambda e, i=line_idx: on_toggle_fold(i)) if clickable else None,
            content=(
                ft.Icon(
                    ft.Icons.CHEVRON_RIGHT if is_folded else ft.Icons.EXPAND_MORE,
                    size=ICON_SIZE["sm"],
                    color=ft.Colors.with_opacity(0.92 if is_folded else 0.55, p.muted),
                )
                if node is not None
                else None
            ),
        )

    def _read_column() -> ft.Control:
        """高亮正文列：逐逻辑行 TextSpan，折行交给 Flutter。

        折叠时只渲染可见行。收起行的内容不是重画的：:func:`fold_row_spans` 把开启行
        前缀、省略号、收尾行后缀（带逗号）拼成一行，缩进与括号都来自原文切片。
        """
        active_line = caret_line if is_editing else -1
        rows: list[ft.Control] = []
        gap_rows = dec.gap_lines if (dec.gap_lines and not is_editing) else None
        sel_bg = p.selection if (selected and not is_editing) else ""
        base_bg = dec.gap_background

        def _spans(
            pieces: Sequence[tuple[str, str, bool]], emph_bg: str
        ) -> list[ft.TextSpan]:
            """语义三元组 → TextSpan；空行给一个空格，行盒高度才不会塌。"""
            spans = [
                ft.TextSpan(
                    text=txt,
                    style=span_style(
                        p.color(kind),
                        font_size,
                        line_height,
                        emph_bg if emph else None,
                        font_family,
                    ),
                )
                for txt, kind, emph in pieces
                if txt
            ]
            if not spans:
                spans.append(
                    ft.TextSpan(
                        text=" ",
                        style=span_style(
                            p.fg, font_size, line_height, font_family=font_family
                        ),
                    )
                )
            return spans

        def _lead(row: DisplayRow) -> ft.Control | None:
            """行首的行号槽 / 折叠柄；两者都没有时整个控制不生成。"""
            cells: list[ft.Control] = []
            if gutter_w:
                cells.append(_gutter_cell(row.line + 1, row.line == active_line))
            if show_folds:
                cells.append(_fold_cell(row.node, row.line, row.folded))
            if not cells:
                return None
            if len(cells) == 1:
                return cells[0]
            return ft.Row(controls=cells, spacing=_GAP_XS, tight=True)

        def _gap_row() -> ft.Control:
            lead = ft.Container(
                width=lead_w,
                height=text_h,
                bgcolor=gutter_bg if gutter_w else None,
                border=(
                    _only_border(right=ft.BorderSide(1, border_color))
                    if gutter_w
                    else None
                ),
            )
            fill = (
                ft.Container(height=text_h, expand=True)
                if wrap
                else ft.Container(height=text_h, width=_nowrap_fill_width())
            )
            return ft.Container(
                content=ft.Row(
                    controls=[lead, fill],
                    spacing=_GAP_MD,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
                bgcolor=base_bg,
                padding=ft.Padding.only(right=_GAP_MD),
            )

        def _emit_gaps(after_idx: int) -> None:
            if not gap_rows:
                return
            for _ in range(len(gap_rows.get(after_idx) or ())):
                rows.append(_gap_row())

        def _pieces(row: DisplayRow, mark: str | None) -> list[tuple[str, str, bool]]:
            """这一行要画的内容：收起行拼摘要行，其余行走差异强调。"""
            node = row.node
            if row.folded and node is not None:
                return [
                    (txt, kind, False)
                    for txt, kind in fold_row_spans(
                        lines[row.line],
                        lines[node.close_line],
                        node,
                        summary=_fold_summary(node),
                    )
                ]
            ranges = dec.char_ranges.get(row.line) if mark == "modified" else None
            if ranges:
                return list(emphasize_spec(lines[row.line], ranges))
            return [(t, k, False) for t, k in lines[row.line]]

        _emit_gaps(-1)
        display = (
            visible_lines(code, fold_nodes, folded)
            if show_folds
            else [DisplayRow(i) for i in range(len(lines))]
        )
        for row in display:
            i = row.line
            mark = dec.gutter_marks.get(i)
            row_bg = dec.backgrounds.get(i, "")
            emph_bg = ft.Colors.with_opacity(
                0.30, dec.mark_colors.get(mark or "", p.current_line)
            )
            lead = _lead(row)
            row_bg_color = sel_bg or row_bg or None
            row_ctl = ft.Container(
                content=ft.Row(
                    controls=[
                        *([] if lead is None else [lead]),
                        ft.Text(
                            spans=_spans(_pieces(row, mark), emph_bg),
                            style=span_style(
                                p.fg,
                                font_size,
                                line_height,
                                font_family=font_family,
                            ),
                            text_align=ft.TextAlign.LEFT,
                            expand=wrap,
                            no_wrap=not wrap,
                        ),
                    ],
                    spacing=_GAP_MD,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
                bgcolor=row_bg_color if not gutter_w else None,
                ink=False,
                padding=ft.Padding.only(right=_GAP_MD),
                on_tap_down=lambda e, i=i: _record_tap(i, e),
                on_click=lambda e, i=i: _click_row(i, e),
            )
            if not gutter_w:
                rows.append(row_ctl)
                _emit_gaps(i)
                continue
            # 行高由 row_ctl 的代码文本决定；行号槽底板在 Stack 里上下贴边，
            # 自然铺满整行（含中文回退字形更高行盒）。整行底色单独成层，
            # 让底板的底色 / 分隔线 / 标记条始终可见。
            layers: list[ft.Control] = []
            if row_bg_color:
                layers.append(
                    ft.Container(
                        left=0,
                        top=0,
                        right=0,
                        bottom=0,
                        bgcolor=row_bg_color,
                    )
                )
            layers.append(_gutter_band(row.line == active_line, mark, bool(sel_bg)))
            layers.append(row_ctl)
            rows.append(
                ft.Stack(
                    alignment=ft.Alignment.TOP_LEFT,
                    clip_behavior=ft.ClipBehavior.NONE,
                    controls=layers,
                )
            )
            _emit_gaps(i)
        return ft.Column(controls=rows, spacing=0, tight=True)

    def _record_tap(row_idx: int, e: ft.TapEvent) -> None:
        """只记坐标（TapEvent 才有 local_position），不在此进编辑态。"""
        pos = getattr(e, "local_position", None)
        if pos is None:
            tap_pos_ref.current = None
            return
        tap_pos_ref.current = (
            row_idx,
            float(getattr(pos, "x", 0.0) or 0.0) - gutter_w - _GAP_MD,
            float(getattr(pos, "y", 0.0) or 0.0),
        )

    def _click_row(row_idx: int, e: ft.TapEvent) -> None:
        """点击某行 → 光标落在点击处，再进入编辑态。"""
        recorded = tap_pos_ref.current
        tap_pos_ref.current = None
        pos = getattr(e, "local_position", None)
        if pos is not None:
            x = float(getattr(pos, "x", 0.0) or 0.0) - gutter_w - _GAP_MD
            y = float(getattr(pos, "y", 0.0) or 0.0)
        elif recorded is not None and recorded[0] == row_idx:
            _, x, y = recorded
        else:
            _enter_edit()
            return
        off = caret_offset_in_code(
            code,
            row_idx,
            x,
            y,
            font_size,
            text_area_w,
            height=line_height,
            layout=layout,
        )
        pending_caret_ref.current = (off, off)
        _enter_edit()

    def _build_read_body() -> ft.Control:
        column = _read_column()
        if wrap:
            return column
        return ft.Row(
            controls=[column],
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.START,
            spacing=_GAP_LG,
        )

    # ==================== 单层编辑态的行号槽（大文件性能分支） ====================
    def _visual_rows_per_line() -> list[int]:
        """每条逻辑行占用的视觉行数；不折行时恒为 1。

        折行行数按行文本缓存：单次击键只有改动行需要重新测量。强制行高与
        原生编辑框 ``strut_style`` 同源，行号槽才能逐行贴齐（不会随 CJK 行高漂移）。
        """
        text_lines = code.split("\n")
        if not wrap or not math.isfinite(text_area_w):
            return [1] * len(text_lines)
        cache_key = (round(float(text_area_w), 3), float(font_size), font_family)
        holder = wrap_rows_cache_ref.current
        if holder is None or holder[0] != cache_key:
            cache: dict[str, int] = {}
            holder = (cache_key, cache)
            wrap_rows_cache_ref.current = holder
        cache = holder[1]
        rows: list[int] = []
        for text_line in text_lines:
            count = cache.get(text_line)
            if count is None:
                count = line_visual_row_count(
                    text_line,
                    text_area_w,
                    size=font_size,
                    font_family=font_family,
                    layout=layout,
                )
                cache[text_line] = count
            rows.append(count)
        return rows

    def _simple_gutter_column(rows_per_line: list[int]) -> ft.Control:
        """静态行号列：与行数/折行布局绑定，布局不变时复用同一控件树。

        每个逻辑行用一个定高透明 Stack（高度 = 视觉行数 × 行盒高），行号只落在
        首视觉行；底板与当前行高亮由 :func:`_simple_gutter_layers` 垫在数字下方，
        数字不会被高亮底色二次染色，语义与浏览态 ``_read_column`` 一致。
        """
        signature = (
            tuple(rows_per_line),
            gutter_w,
            text_h,
            font_size,
            font_family,
            tuple(fallback),
            p.muted,
        )
        cached = simple_gutter_ref.current
        if cached is not None and cached[0] == signature:
            return cached[1]
        cells: list[ft.Control] = []
        for i, n_rows in enumerate(rows_per_line):
            cells.append(
                ft.Stack(
                    alignment=ft.Alignment.TOP_LEFT,
                    clip_behavior=ft.ClipBehavior.NONE,
                    width=gutter_w,
                    height=n_rows * text_h,
                    controls=[_gutter_cell(i + 1, False)],
                )
            )
        column = ft.Column(controls=cells, spacing=0, tight=True)
        simple_gutter_ref.current = (signature, column)
        return column

    def _simple_gutter_layers() -> list[ft.Control]:
        """单层编辑态的行号槽叠层（自下而上）：槽底 → 当前行高亮带 → 行号数字列。"""
        if not gutter_w:
            return []
        rows_per_line = _visual_rows_per_line()
        layers: list[ft.Control] = [
            ft.Container(
                left=0,
                top=0,
                bottom=0,
                width=gutter_w,
                bgcolor=gutter_bg,
                border=_only_border(right=ft.BorderSide(1, border_color)),
            )
        ]
        if 0 <= caret_line < len(rows_per_line):
            active_top = sum(rows_per_line[:caret_line]) * text_h
            active_h = rows_per_line[caret_line] * text_h
            layers.append(
                ft.Container(
                    left=0,
                    top=active_top,
                    width=gutter_w,
                    height=active_h,
                    bgcolor=ft.Colors.with_opacity(0.26, p.current_line),
                    border=_only_border(right=ft.BorderSide(1, border_color)),
                )
            )
        layers.append(
            ft.Container(
                left=0,
                top=0,
                width=gutter_w,
                content=_simple_gutter_column(rows_per_line),
            )
        )
        return layers

    # ============================ 编辑态 ============================
    def _caret_logical_line() -> int:
        caret = caret_ref.current
        if not caret:
            return -1
        base = max(0, min(int(caret[0]), len(code)))
        return code.count("\n", 0, base)

    def _build_edit_body() -> ft.Control:
        """高亮层垫底 + 文字透明的原生编辑框叠加。"""
        visible_edit = simple_edit
        pending_caret = None
        if edit_focused:
            pending_caret = pending_caret_ref.current
            pending_caret_ref.current = None

        prev_field = local_field_ref.current
        prev_value = prev_field.value if prev_field is not None else None
        client_holds_text = prev_value is not None and code == client_text_ref.current
        if client_holds_text:
            field_value = prev_value
        else:
            field_value = code
            client_text_ref.current = code

        # 选区要么是本次明确要落的光标，要么沿用客户端回写的那一个：传 None 会被
        # 下发成空选区，客户端据此把光标复位到文末。
        field_selection = (
            ft.TextSelection(
                base_offset=pending_caret[0], extent_offset=pending_caret[1]
            )
            if pending_caret is not None
            else (prev_field.selection if client_holds_text else None)
        )
        field = ft.TextField(
            key=key,
            ref=local_field_ref,
            value=field_value,
            selection=field_selection,
            multiline=True,
            min_lines=line_count,
            max_lines=None,
            border=ft.NoInputBorder(),
            filled=False,
            bgcolor=ft.Colors.TRANSPARENT,
            dense=True,
            text_size=font_size,
            text_style=ft.TextStyle(
                font_family=font_family,
                font_family_fallback=fallback,
                size=font_size,
                height=line_height,
                letter_spacing=0.25,
                color=p.fg if visible_edit else ft.Colors.TRANSPARENT,
            ),
            strut_style=edit_strut(
                font_size, line_height, font_family, force_strut_height=visible_edit
            ),
            cursor_color=p.cursor,
            cursor_width=2,
            selection_color=ft.Colors.with_opacity(0.25, p.selection or p.cursor),
            content_padding=ft.Padding.only(
                left=gutter_w + _GAP_MD, right=_GAP_MD, top=0, bottom=0
            ),
            on_change=_on_field_change,
            on_focus=_on_edit_focus,
            on_blur=lambda e: _exit_edit(),
            on_selection_change=(
                None if suppress_selection_ref.current else _remember_caret
            ),
        )
        if field_ref is not None:
            field_ref.current = field

        if wrap:
            field_layer: ft.Control = ft.Row(
                controls=[ft.Container(expand=True, content=field)],
                vertical_alignment=ft.CrossAxisAlignment.START,
                spacing=_GAP_LG,
            )
        else:
            longest = max(code.split("\n"), key=len, default="")
            field.width = max(
                _EDIT_MIN_WIDTH + gutter_w + 2 * _GAP_MD,
                gutter_w
                + 2 * _GAP_MD
                + measure_mono_width(longest, font_size, font_family, layout)
                + _GAP_MD,
            )
            field_layer = ft.Row(
                controls=[field],
                vertical_alignment=ft.CrossAxisAlignment.START,
                spacing=_GAP_LG,
            )

        if visible_edit:
            # 单层可见编辑框不画高亮正文层，但行号槽要保留：行号列按逻辑行的
            # 实际视觉行高独立排版，叠在编辑框左侧留白上方（编辑框左内边距为它让位）。
            gutter_layers = _simple_gutter_layers()
            body: ft.Control = (
                ft.Stack(
                    alignment=ft.Alignment.TOP_LEFT,
                    controls=[field_layer, *gutter_layers],
                )
                if gutter_layers
                else field_layer
            )
            if not wrap:
                body = ft.Row(
                    controls=[body],
                    scroll=ft.ScrollMode.AUTO,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    spacing=_GAP_LG,
                )
        else:
            overlay = ft.Stack(
                alignment=ft.Alignment.TOP_LEFT,
                controls=[_read_column(), field_layer],
            )
            body = overlay
            if not wrap:
                body = ft.Row(
                    controls=[body],
                    scroll=ft.ScrollMode.AUTO,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    spacing=_GAP_LG,
                )
        return ft.KeyboardListener(
            content=body,
            on_key_down=_on_edit_key_down,
            on_key_up=_on_edit_key_up,
        )

    # ============================ 交互 ============================
    def _on_field_change(e: ft.ControlEvent) -> None:
        value_now = e.control.value or ""
        client_text_ref.current = value_now
        code_ref.current = value_now
        text_epoch_ref.current = text_epoch + 1
        _bump()
        if on_change is not None:
            on_change(value_now)

    def _remember_caret(e: ft.ControlEvent) -> None:
        sel = getattr(e, "selection", None)
        base = int(getattr(sel, "base_offset", 0) or 0)
        extent = int(getattr(sel, "extent_offset", 0) or 0)
        caret_ref.current = (base, extent)
        if base == extent:
            new_line = _caret_logical_line()
            if new_line != caret_line:
                set_caret_line(new_line)
        if on_selection_change is not None:
            on_selection_change(e)

    def _current_caret() -> tuple[str, int, int]:
        text = code
        caret = caret_ref.current
        if caret is None:
            sel = getattr(local_field_ref.current, "selection", None)
            caret = (
                int(getattr(sel, "base_offset", 0) or 0),
                int(getattr(sel, "extent_offset", 0) or 0),
            )
        return text, caret[0], caret[1]

    def _on_edit_key_down(e: ft.KeyboardEvent) -> None:
        modifier = _key_down_state(e)
        if modifier is not None:
            shift_ref.current, ctrl_ref.current = modifier
            return
        if e.key == ft.KeyboardKey.ESCAPE:
            if is_editing:
                _exit_edit()
            return
        if e.key != ft.KeyboardKey.TAB or ctrl_ref.current or not is_editing:
            return
        _apply_indent_edit(-1 if shift_ref.current else 1)

    def _on_edit_key_up(e: ft.KeyboardEvent) -> None:
        modifier = _key_down_state(e)
        if modifier is None:
            return
        if modifier[0]:
            shift_ref.current = False
        else:
            ctrl_ref.current = False

    def _apply_indent_edit(direction: int) -> None:
        """Tab / Shift+Tab 缩进；文本与目标光标同批下发。"""
        text_now, base, extent = _current_caret()
        new_value, new_base, new_extent = apply_indent(
            text_now, base, extent, direction
        )
        tab_pending_ref.current = True
        suppress_selection_ref.current = (new_base, new_extent, new_value)
        pending_caret_ref.current = (new_base, new_extent)
        if new_value != text_now:
            caret_ref.current = (new_base, new_extent)
            code_ref.current = new_value
            if on_change is not None:
                on_change(new_value)
        set_tab_epoch(tab_epoch + 1)

    def _restore_selection_callback() -> None:
        pending = suppress_selection_ref.current
        if pending is None:
            return
        suppress_selection_ref.current = None
        tab_pending_ref.current = False
        _bump()
        if (
            on_selection_change is not None
            and local_field_ref.current is not None
            and client_text_ref.current == pending[2]
        ):
            event = ft.ControlEvent(
                name="selection_change", control=local_field_ref.current
            )
            event.selection = ft.TextSelection(
                base_offset=pending[0], extent_offset=pending[1]
            )
            start, end = sorted(pending[:2])
            event.data = {
                "selected_text": pending[2][start:end],
                "selection": {
                    "base_offset": pending[0],
                    "extent_offset": pending[1],
                },
            }
            on_selection_change(event)

    async def _focus_edit_field() -> None:
        field = local_field_ref.current
        if not is_editing or field is None:
            return
        with contextlib.suppress(Exception):
            await field.focus()
        if not suppress_selection_ref.current:
            return
        # 客户端应用 value 时会先把光标放到文末并回写选区；这一批必须没有
        # selection_change 回调，否则回写会覆盖同批的目标选区。等客户端完成
        # 文本构建与焦点恢复后再启用回调，光标从不到文末，也不需要二次补发。
        await asyncio.sleep(0.05)
        _restore_selection_callback()

    ft.use_effect(_focus_edit_field, [is_editing, tab_epoch])

    def _on_edit_focus(e: ft.ControlEvent) -> None:
        tab_pending_ref.current = False
        if not edit_focused:
            set_edit_focused(True)
        if on_focus is not None:
            on_focus(e)

    def _enter_edit() -> None:
        if read_only:
            return
        if not is_editing:
            caret_ref.current = None
            shift_ref.current = False
            ctrl_ref.current = False
            client_text_ref.current = None
            suppress_selection_ref.current = None
            set_edit_focused(False)
            set_caret_line(-1)
            set_editing(True)

    def _exit_edit() -> None:
        if tab_pending_ref.current:
            return
        suppress_selection_ref.current = None
        client_text_ref.current = None
        if on_blur is not None:
            on_blur()
        if is_editing:
            set_editing(False)

    def _apply_collapsed() -> None:
        """宿主折叠代码块：正文卸载，同时把编辑态与待下发光标一并复位。"""
        if not collapsed:
            return
        client_text_ref.current = None
        pending_caret_ref.current = None
        suppress_selection_ref.current = None
        tab_pending_ref.current = False
        set_edit_focused(False)
        set_caret_line(-1)
        if is_editing:
            set_editing(False)

    ft.use_effect(_apply_collapsed, [collapsed])

    # ============================ 顶部行收敛 ============================
    def _builtin_copy() -> None:
        """内置复制兜底：宿主未接剪贴板服务时也能用，失败不回显假的"已复制"。"""

        async def _do() -> None:
            cb = header_clipboard_ref.current
            if cb is None:
                cb = ft.Clipboard()
                header_clipboard_ref.current = cb
            try:
                await cb.set(code)
            except (ft.FletException, RuntimeError, TimeoutError, OSError) as exc:
                _log.warning("复制代码失败：%s", exc)
                return
            # 连点期间只让最后一次点击决定回退时刻，避免前一个定时器提前熄灭。
            copy_seq_ref.current += 1
            seq = copy_seq_ref.current
            set_header_copied(True)
            await asyncio.sleep(1.2)
            if copy_seq_ref.current == seq:
                set_header_copied(False)

        page = ft.context.page
        if page is not None:
            page.run_task(_do)

    def _toggle_wrap() -> None:
        """折行开关：本地立即生效，再把新状态报给宿主存偏好。

        不做受控（不接受宿主把状态推回来）是故意的：折行是“这一个视窗怎么看”的
        偏好，不是文档内容。宿主真要控制，换一份 ``word_wrap`` 就能表达——还没
        点过按钮时组件会跟随它。
        """
        nxt = not wrap
        set_wrap_override(nxt)
        if header_cfg is not None and header_cfg.on_wrap_change is not None:
            header_cfg.on_wrap_change(nxt)

    header_control: ft.Control | None
    if header_cfg is not None:
        cfg = (
            header_cfg
            if header_cfg.language or not lang_key
            else replace(header_cfg, language=lang_key)
        )
        # CodeEditor.collapsed 是折叠状态的事实源：宿主只传它时，顶部行图标与
        # tooltip 也必须同步，否则收起后仍画「收起」箭头，像是点不动。
        if cfg.collapsed != collapsed:
            cfg = replace(cfg, collapsed=collapsed)
        copied = cfg.copied or header_copied
        header_control = _build_header(
            cfg,
            p,
            tr,
            colors=colors,
            font_family=active_family(),
            font_family_fallback=body_font_fallback(),
            copied=copied,
            on_copy=cfg.on_copy or _builtin_copy,
            wrapped=wrap,
            on_toggle_wrap=_toggle_wrap,
        )
    else:
        header_control = header

    # ============================ 组装 ============================
    if collapsed:
        # 折叠预览由宿主提供（它是 Markdown 文档专属的视觉语言）；内核仍渲染头部，
        # 但不再产生高亮层 / 编辑框，避免旧会话的文本基线残留。
        inner: ft.Control = (
            collapsed_content if collapsed_content is not None else ft.Container()
        )
        if card:
            controls = [x for x in (header_control, inner) if x is not None]
            content = ft.Container(
                content=ft.Column(controls=controls, spacing=header_gap),
                bgcolor=p.bg,
                border_radius=RADIUS["md"],
                border=_only_border(
                    **{
                        side: ft.BorderSide(1, border_color)
                        for side in ("left", "top", "right", "bottom")
                    }
                ),
                clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                padding=ft.Padding.only(top=header_gap),
                shadow=shadow,
                width=width,
            )
        else:
            controls = [x for x in (header_control, inner) if x is not None]
            content = ft.Container(
                content=ft.Column(controls=controls, spacing=header_gap),
                bgcolor=p.bg,
                width=width,
            )
        if min_height is not None:
            content = ft.Container(content=content, min_height=min_height)
        return content

    if is_editing:
        body: ft.Control = _build_edit_body()
    else:
        body = _build_read_body()
        if read_only:
            body = ft.SelectionArea(content=body)

    body = ft.Container(
        content=body,
        padding=padding if padding is not None else ft.Padding.all(0),
    )
    # 头部存在时画一条通宽细线区分「工具栏」与「代码窗格」。
    if header_control is not None and divider:
        body = ft.Container(
            content=body,
            border=_only_border(top=ft.BorderSide(1, border_color)),
        )

    if height is not None:
        body = ft.Column(
            controls=[body],
            height=height,
            scroll=ft.ScrollMode.AUTO,
            spacing=0,
        )

    content: ft.Control
    if card:
        controls = [x for x in (header_control, body) if x is not None]
        content = ft.Container(
            content=ft.Column(controls=controls, spacing=header_gap),
            bgcolor=p.bg,
            border_radius=RADIUS["md"],
            border=_only_border(
                **{
                    side: ft.BorderSide(1, border_color)
                    for side in ("left", "top", "right", "bottom")
                }
            ),
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            padding=ft.Padding.only(top=header_gap),
            shadow=shadow,
            width=width,
        )
    else:
        inner = (
            ft.Column(controls=[body], spacing=0)
            if header_control is None
            else ft.Column(controls=[header_control, body], spacing=header_gap)
        )
        content = ft.Container(content=inner, bgcolor=p.bg, width=width)

    if min_height is not None:
        content = ft.Container(content=content, min_height=min_height)
    return content


# ---------------------------------------------------------------------------
# 只读封装
# ---------------------------------------------------------------------------
@ft.component
def Code(
    value: str = "",
    *,
    language: str | CodeLanguage = CodeLanguage.PYTHON,
    height: int | None = None,
    palette: CodePalette | None = None,
    gutter_style: GutterStyle | None = None,
    word_wrap: bool = True,
    font_size: float = FONT_SIZE["small"],
    font_family: str | None = None,
    theme: CodeTheme = CodeTheme.LIGHT,
    **kwargs: Any,
) -> ft.Control:
    """只读代码块：语法高亮、行号、折行开关；可选中复制，不可编辑。

    顶部行（语言 / 行数 / 折行 / 复制）按需传入 ``header``；不需要工具栏时不画。
    长行默认折行，用户也可以点顶部行那个折行图标换成横向滚动。
    """
    gut = gutter_style or GutterStyle()
    return CodeEditor(
        value,
        language=language,
        palette=palette,
        gutter_style=gut,
        word_wrap=word_wrap,
        font_size=font_size,
        font_family=font_family,
        height=height,
        min_height=_MIN_CODE_HEIGHT if height is None else None,
        padding=kwargs.pop("padding", ft.Padding.all(SPACE["3"])),
        read_only=True,
        **kwargs,
    )


@ft.component
def Json(
    value: str = "",
    *,
    height: int | None = None,
    palette: CodePalette | None = None,
    gutter_style: GutterStyle | None = None,
    foldable: bool = True,
    folded: Collection[int] | None = None,
    default_folded: Collection[int] = (),
    on_fold_change: Callable[[frozenset[int]], None] | None = None,
    **kwargs: Any,
) -> ft.Control:
    """JSON 查看器：语法高亮 + 逐节点折叠，长响应也能一眼看清结构。

    折叠是「看数据」的基本动作，不是编辑器彩蛋：每个多行容器（对象 / 数组）的开启行
    有一个折叠柄，收起后那一行显示 ``[ … ] 5 项``，括号、逗号仍是原文那一对。

    受控 / 非受控二选一（与 ``Questionnaire`` 同一套规矩）：传 ``on_fold_change``
    即受控（``folded`` 由应用持有）；不传则自管状态，``default_folded`` 只给初值。
    两者都以**开启行号**为键，所以 ``value`` 换代后失效的键自然被丢弃；但行号会把
    “同一个位置”当成“同一个节点”，内容频繁刷新、行号会漂移的场景请走受控模式。
    折叠只影响显示：标题栏的复制按钮与拖选拿到的仍是完整原文。
    """
    gut = gutter_style or GutterStyle(show_line_numbers=False)
    index = fold_index(value or "") if foldable else {}
    state, set_state = ft.use_state(frozenset(default_folded))
    current = frozenset(folded or ()) if on_fold_change is not None else state
    active = current.intersection(index)

    def _toggle(line: int) -> None:
        nxt = active ^ {line}
        if on_fold_change is not None:
            on_fold_change(nxt)
        else:
            set_state(nxt)

    return Code(
        value,
        language=CodeLanguage.JSON,
        height=height,
        palette=palette,
        gutter_style=gut,
        folds=index,
        folded=active,
        on_toggle_fold=_toggle,
        **kwargs,
    )


@ft.component
def CodeView(
    code: str = "",
    *,
    component: ft.Control | None = None,
    language: str | CodeLanguage = CodeLanguage.PYTHON,
    title: str = "",
    expanded: bool = False,
    height: int | None = None,
    copyable: bool = True,
    on_copy: Callable[[], None] | None = None,
    palette: CodePalette | None = None,
    word_wrap: bool = True,
    **kwargs: Any,
) -> ft.Control:
    """演示控件 + 可折叠源码：语言标签、折行开关、复制按钮与高亮代码。"""
    tr = use_t()
    colors = use_theme_colors()  # 订阅主题：复制成功态的语义绿按当前档取
    copied, set_copied = ft.use_state(False)
    clipboard_ref = ft.use_ref(None)
    copy_seq_ref = ft.use_ref(0)
    # 折行状态在本组件：开关画在 Expander 标题栏，源码块在里面，自己拿着最直接。
    wrapped, set_wrapped = ft.use_state(bool(word_wrap))
    success = str(colors.text("success"))

    trailing: list[ft.Control] = [
        ft.Text(
            _LANGUAGE_LABELS.get(
                str(language), str(language).replace("-", " ").title()
            ),
            size=FONT_SIZE["caption"],
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
    ]
    if code:
        trailing.append(
            _wrap_toggle(
                wrapped,
                color=ft.Colors.ON_SURFACE,
                muted=ft.Colors.ON_SURFACE_VARIANT,
                tooltip=tr("ui.code.nowrap" if wrapped else "ui.code.wrap"),
                on_click=lambda: set_wrapped(not wrapped),
            )
        )
    if copyable and code:
        trailing.append(
            ft.Container(
                width=26,
                height=26,
                border_radius=RADIUS["xs"],
                bgcolor=ft.Colors.with_opacity(0.12, success) if copied else None,
                animate=animate("state"),
                alignment=ft.Alignment.CENTER,
                ink=True,
                tooltip=tr("ui.code.copied" if copied else "ui.code.copy"),
                on_click=lambda e: _copy(),
                content=_copy_icon(
                    copied,
                    success if copied else ft.Colors.ON_SURFACE_VARIANT,
                ),
            )
        )

    async def _copy() -> None:
        cb = clipboard_ref.current
        if cb is None:
            cb = ft.Clipboard()
            clipboard_ref.current = cb
        try:
            await cb.set(code)
        except (ft.FletException, RuntimeError, TimeoutError, OSError) as exc:
            _log.warning("复制代码失败：%s", exc)
            return
        copy_seq_ref.current += 1
        seq = copy_seq_ref.current
        set_copied(True)
        if on_copy is not None:
            on_copy()
        await asyncio.sleep(1.2)
        if copy_seq_ref.current == seq:
            set_copied(False)

    controls = [x for x in (component,) if x is not None]
    controls.append(
        Expander(
            title=title or tr("ui.code.view_source"),
            trailing=ft.Row(
                spacing=SPACE["1"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=trailing,
            ),
            density="compact",
            expanded=expanded,
            controls=[
                Code(
                    code,
                    language=language,
                    height=height,
                    palette=palette,
                    word_wrap=wrapped,
                    **kwargs,
                )
            ],
        )
    )
    return ft.Column(
        controls=controls,
        spacing=SPACE["2"],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


# ---------------------------------------------------------------------------
# 文档：四份 Spec 与可复算示例
# ---------------------------------------------------------------------------
_PY = "def offset(page: int, size: int = 20) -> int:\n    return (page - 1) * size\n"
# 文档示例的 JSON：一行一个成员，库里那个数组（第 5 行）默认收起。
_JSON_TEXT = (
    '{\n  "id": "evt_8f2c01",\n  "type": "order.created",\n  "amount": 1280.5,'
    '\n  "currency": "CNY",\n  "items": [\n    { "sku": "A-102", "qty": 2 },'
    '\n    { "sku": "B-311", "qty": 1 },\n    { "sku": "C-077", "qty": 4 }\n  ],'
    '\n  "paid": true\n}'
)
_JSON_NESTED = (
    '{\n  "env": "production",\n  "region": "cn-east-1",\n  "services": ['
    '\n    { "name": "gateway", "replicas": 3 },'
    '\n    { "name": "worker", "replicas": 8 }\n  ],'
    '\n  "limits": { "cpu": "500m", "memory": "1Gi" }\n}'
)


@ft.component
def _code_demo() -> ft.Control:
    return Code(value=_PY, height=120, header=CodeHeader(language="python"))


@ft.component
def _json_demo() -> ft.Control:
    # 默认收起 items：一眼看得到折叠柄、收起行与计数摘要三件事。
    return Json(
        value=_JSON_TEXT,
        height=240,
        default_folded=(5,),
        header=CodeHeader(language="json"),
    )


@ft.component
def _json_controlled_demo() -> ft.Control:
    # 受控演示：收起状态由应用持有——点折叠柄只是发出「收起 / 展开」请求，状态在下一帧回来。
    folded, set_folded = ft.use_state(frozenset({3}))
    return Json(
        value=_JSON_NESTED,
        height=200,
        folded=folded,
        on_fold_change=set_folded,
        header=CodeHeader(language="json"),
    )


#: CodeEditor 文档示例：3 个逻辑行，第二行故意放长注释 —— 打开折行时自动换行，
#: 关闭折行时切为横向滚动，让「折行」按钮的效果一眼可见且不改变逻辑行数。
_EDITOR_SAMPLE = (
    "def offset(page: int, size: int = 20) -> int:\n"
    "    # 长行用于验证折行：关闭折行后横向滚动，行号与复制内容保持完整。"
    "https://api.example.com/v2/orders?tenant=acme&include=items,shipping,billing\n"
    "    return (page - 1) * size"
)


@ft.component
def _editor_demo() -> ft.Control:
    """基础编辑：顶部行全部接线到本地状态，编辑 / 语言 / 折行 / 复制 / 折叠均可验证。

    - ``code`` 由编辑回调持续回写，行数随内容实时更新（不是写死的 3 行）；
    - 语言菜单写回 ``language``，高亮与顶部行同步；
    - 折行开关由 CodeEditor 内置状态控制，长行样本让切换有可见效果；
    - 复制交给 CodeEditor 内置剪贴板兜底（成功显示对勾），不覆盖成空回调；
    - 折叠按钮维护 ``collapsed``，收起重开都生效。
    """
    code, set_code = ft.use_state(_EDITOR_SAMPLE)
    language, set_language = ft.use_state("python")
    collapsed, set_collapsed = ft.use_state(False)

    def _toggle_collapse() -> None:
        set_collapsed(not collapsed)

    line_count = code.count("\n") + 1
    return CodeEditor(
        value=code,
        language=language,
        height=170,
        key="spec-code-editor",
        collapsed=collapsed,
        collapsed_content=ft.Container(
            padding=ft.Padding.symmetric(
                horizontal=SPACE["3"], vertical=SPACE["2"]
            ),
            content=ft.Text(
                f"已折叠 · {line_count} 行代码",
                size=FONT_SIZE["small"],
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
        ),
        header=CodeHeader(
            language=language,
            line_count=line_count,
            collapsed=collapsed,
            on_change_language=set_language,
            on_toggle_collapse=_toggle_collapse,
        ),
        on_change=set_code,
    )


@ft.component
def _view_demo() -> ft.Control:
    # 一行长 URL：顺手展示标题栏里的折行开关（默认折行，点一下换成横向滚动）。
    return CodeView(
        code=(
            "import requests\n\n"
            'resp = requests.get("https://api.example.com/v2/orders", '
            'params={"tenant": "acme"}, timeout=30)\n'
            'print(resp.json()["items"][0]["sku"])\n'
        ),
        expanded=True,
        height=160,
    )


CODE_SPEC = Spec(
    name="Code",
    summary="只读代码块：语法高亮、行号、折行开关，按语言着色。",
    definition=(
        "Code 是 CodeEditor 的只读封装：等宽字体、行号、语法高亮三者共用一套度量，"
        "选中复制与滚动行为和编辑器一致，但键盘改不动内容。完全基于 Flet 原生控件，"
        "不依赖 flet-code-editor。"
    ),
    anatomy=[
        ("语言", "language 决定高亮规则；选错只是不着色，不报错。"),
        ("行号槽", "gutter_style.show_line_numbers 控制行号，默认开。"),
        ("折行", "顶部行的折行图标：选中则按容器宽度折行，取消则横向滚动。"),
        ("配色", "palette 提供语义色，默认走 M3 角色色，明暗自适应。"),
        ("尺寸", "height 给定时正文在框内滚动；折行与否只影响行盒，不改文本。"),
    ],
    when=[
        "展示示例代码、配置片段、命令行",
        "需要行号对照报错",
        "内容较长，需要滚动与选中复制",
    ],
    avoid=["一行命令用 Text", "需要编辑用 CodeEditor", "大段日志用 LogContainer"],
    examples=[Example("Python", _code_demo, hint="只读、可选中复制。", height=180)],
    api=[
        Api("value", "str", "''", "源码文本"),
        Api("language", "str | CodeLanguage", "PYTHON", "高亮语言"),
        Api("height", "int | None", "None", "可视高度；超出滚动"),
        Api("palette", "CodePalette | None", "None", "语义色与结构色"),
        Api("gutter_style", "GutterStyle | None", "None", "行号开关"),
        Api("word_wrap", "bool", "True", "折行初值；顶部行可即时切换"),
    ],
    notes=[
        tip("Code 只读但仍可选中复制；要编辑直接用 CodeEditor。"),
        info("语义色由 palette 决定，切明暗主题不需要重新分词。"),
        info("折行只是视图：切到横向滚动不会丢掉任何字符，也不影响复制。"),
    ],
    tags=("代码", "代码块", "code", "语法高亮"),
)

JSON_SPEC = Spec(
    name="Json",
    summary="JSON 查看器：语法高亮 + 逐节点折叠，长响应先看结构再看细节。",
    definition=(
        "Json 把 Code 的语言固定为 JSON、行号默认关掉，再给每个多行容器一行折叠柄："
        "对象与数组可以各自收起，收起行显示「[ … ] 5 项」，括号、逗号、缩进都还是"
        "原文那一对。展开后语法色、拖选与复制与普通代码块一致——折叠只改变你看到的"
        "行，不改变文档本身。"
    ),
    anatomy=[
        ("折叠柄", "只长在多行容器的开启行；单行容器折不出信息，因此不给柄。"),
        ("收起行", "前缀 + … + 收尾括号（带逗号）+ 计数摘要，用注释色区别于数据。"),
        ("高亮", "固定 JSON：键名、字符串、数字、布尔各一色，缩进即结构提示。"),
        ("只读", "不能改坏原文；拖选与标题栏复制拿到的都是完整 JSON。"),
    ],
    when=[
        "展示接口响应、事件负载、配置快照",
        "长数组 / 深层对象需要先看结构再看细节",
        "需要复制其中一段原文",
    ],
    avoid=["需要编辑用 CodeEditor(language=JSON)", "几个键值对用 Descriptions"],
    examples=[
        Example(
            "嵌套响应",
            _json_demo,
            hint="items 默认收起：点折叠柄展开，摘要写着 3 项。",
            height=300,
        ),
        Example(
            "受控收起",
            _json_controlled_demo,
            hint="folded + on_fold_change：收起状态由应用持有。",
            height=260,
        ),
    ],
    api=[
        Api("value", "str", "''", "JSON 文本，不是 dict"),
        Api("height", "int | None", "None", "可视高度；超出滚动"),
        Api("foldable", "bool", "True", "多行容器是否给折叠柄"),
        Api("folded", "Collection[int] | None", "None", "受控收起集合（开启行号）"),
        Api("default_folded", "Collection[int]", "()", "非受控初值"),
        Api(
            "on_fold_change",
            "Callable[[frozenset[int]], None] | None",
            "None",
            "收起变化；传了即受控",
        ),
        Api("word_wrap", "bool", "True", "折行初值；顶部行可即时切换"),
        Api("gutter_style", "GutterStyle | None", "None", "默认不显示行号"),
        Api("palette", "CodePalette | None", "None", "语义色与结构色"),
    ],
    notes=[
        warn("value 必须是字符串，dict 请先 json.dumps。"),
        info("折叠只影响显示：标题栏复制与拖选拿到的都是完整原文。"),
        tip(
            "折叠可复算：ui.input._json_fold.fold_index(value) 给出开启行 → 节点，"
            "visible_lines(value, index, folded) 就是屏幕上的行。扫描只认括号配对，"
            "不依赖 json.loads，JSONC / 截断内容也能折。"
        ),
        tip("内容频繁刷新、行号会漂移时用受控 folded：由应用决定哪一行收起。"),
    ],
    tags=("json", "数据", "配置", "查看器", "折叠"),
)

EDITOR_SPEC = Spec(
    name="CodeEditor",
    summary="可编辑代码框：行号、语法高亮、Tab 缩进，取值仍走 value。",
    definition=(
        "代码输入不是「多行文本加等宽字体」。CodeEditor 用原生 TextField 提供"
        "光标 / 选区 / IME / 撤销，再叠一层 TextSpan 高亮；字体度量四项同值，"
        "因此编辑时高亮持续可见且折行点与光标逐字对齐。顶部行也是完备控件的一部分："
        "语言、行数、折行、复制与折叠由 CodeHeader 一次配置，宿主只决定回调落到哪里。"
    ),
    anatomy=[
        ("顶部行", "CodeHeader：语言 / 行数 / 折行 / 复制 / 折叠，行高 22 硬锁。"),
        ("编辑区", "原生多行 TextField；Tab 缩进与 Esc 退出由组件处理。"),
        ("高亮层", "TextSpan 逐行渲染，语义色来自 palette。"),
        ("行号槽", "当前行行号高亮，行号不进外层选区。"),
        ("回调", "on_change 收到纯字符串；光标 / 焦点回调沿用 Flet 事件。"),
    ],
    when=["用户要改脚本、配置、SQL", "需要行号与高亮定位错误"],
    avoid=["一两行普通文本用 Input", "只展示用 Code", "运行日志用 LogContainer"],
    examples=[
        Example(
            "基础编辑", _editor_demo, hint="可输入，Tab 缩进，Esc 退出。", height=260
        )
    ],
    api=[
        Api("value", "str", "''", "源码文本"),
        Api("language", "str | CodeLanguage", "''", "高亮语言"),
        Api("segments", "Sequence | None", "None", "预分词结果，优先于 language"),
        Api("palette", "CodePalette | None", "None", "配色"),
        Api(
            "header", "CodeHeader | ft.Control | None", "None", "顶部行配置或自定义控件"
        ),
        Api("word_wrap", "bool", "True", "折行初值；顶部行可即时切换"),
        Api("read_only", "bool", "False", "只读，仍可选中复制"),
        Api("collapsed", "bool", "False", "折叠态：只留头部与宿主给的预览"),
        Api("collapsed_content", "ft.Control | None", "None", "折叠摘要控件"),
        Api(
            "on_change",
            "Callable[[str], None] | None",
            "None",
            "文本变化，收到纯字符串",
        ),
        Api(
            "on_selection_change",
            "Callable[[Event], None] | None",
            "None",
            "光标 / 选区变化",
        ),
    ],
    notes=[
        tip(
            "语法高亮内置：传 language 即由 cs-ui 的 Pygments 分词器生成语义段，"
            "palette 未带 syntax 时自动补齐内置亮 / 暗语义色；segments 是高级覆盖口。"
        ),
        tip("大文件传 simple_edit=True：编辑时不再重建高亮层，击键成本与行数无关。"),
        tip(
            "CodeHeader 缺 on_copy 时组件用内置剪贴板兜底；接了 on_copy 就以宿主的"
            "复制服务为准，copied 由宿主受控回显。"
        ),
        tip(
            "折行开关不用配就能用；想存偏好再接 on_wrap_change——它收到的是切换后的"
            "新状态，视图已经自己变了。"
        ),
        tip(
            "CodeEditor 是无装饰函数：须在 @ft.component 内调用；Code 已替你做好只读封装。"
        ),
        warn("长行不自动折行；放进 Row 时记得给 expand 或固定宽度。"),
    ],
    tags=("代码编辑", "编辑器", "code editor", "语法高亮"),
)

VIEW_SPEC = Spec(
    name="CodeView",
    summary="演示控件 + 可折叠源码：行号、高亮、语言标签、折行与一键复制。",
    definition=(
        "CodeView 把「效果」与「源码」收进同一块：component 置顶展示，下面一条"
        "折叠标题收住只读代码；标题栏带语言标签、折行开关与复制按钮，复制失败不会"
        "回显假的「已复制」，折行也只改这块源码的排版。"
    ),
    anatomy=[
        ("演示区", "component 非空时置顶，原样显示。"),
        ("折叠标题", "整条可点，compact 密度 32 高。"),
        ("折行开关", "标题栏里、复制左侧：源码块按宽度折行或横向滚动。"),
        ("复制按钮", "点击把源码写进剪贴板，成功后再回显。"),
    ],
    when=["组件文档要同时给效果和源码", "源码默认收起，需要时展开"],
    avoid=["只要代码用 Code", "需要用户修改用 CodeEditor"],
    examples=[
        Example(
            "基础用法",
            _view_demo,
            hint="展开后是只读高亮代码；标题栏右侧可切折行。",
            height=320,
        )
    ],
    api=[
        Api("code", "str", "''", "源码文本"),
        Api("component", "ft.Control | None", "None", "演示控件"),
        Api("language", "str | CodeLanguage", "PYTHON", "高亮语言与标签"),
        Api("expanded", "bool", "False", "初始是否展开"),
        Api("word_wrap", "bool", "True", "折行初值；标题栏可即时切换"),
        Api("copyable", "bool", "True", "是否显示复制按钮"),
        Api("on_copy", "Callable[[], None] | None", "None", "复制成功后的回调"),
    ],
    notes=[
        info("剪贴板在点击时才创建，组件在页面外先构造也不会抛异常。"),
        info("折行状态在本组件：切到横向滚动只看源码块，不影响上面的演示区。"),
    ],
    tags=("代码查看", "源码", "查看代码", "复制代码"),
)

SPECS: dict[str, Spec] = {
    "code": CODE_SPEC,
    "json": JSON_SPEC,
    "code_editor": EDITOR_SPEC,
    "code_view": VIEW_SPEC,
}


if __name__ == "__main__":
    run(*SPECS.values())
