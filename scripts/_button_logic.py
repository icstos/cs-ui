"""Button 的构造、扁平样式与动效契约（不启窗口）。

重点守住 Flet 1.1 的合并顺序：``Button.before_update()`` 会用直接的
``elevation`` 字段覆盖 ``ButtonStyle.elevation``。只改样式表会把「默认无投影」
写成一个假承诺，必须同时守住构造字段与最终合并结果。

用法::

    python scripts/_button_logic.py
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import flet as ft

from ui.core import fonts
from ui.core.constants import ButtonShape, ButtonSize, ButtonVariant, StyleType
from ui.core.tokens import (
    CONTROL_HEIGHT,
    DURATION,
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    disabled_layer,
    state_layer,
)
from ui.feedback._look import feedback_style
from ui.input.button import BTN_ICON_SIZE, BUTTON_HEIGHT, Button

_fails = 0
_passes = 0


def check(name: str, got: object, want: object) -> None:
    global _fails, _passes
    if got == want:
        _passes += 1
        print(f"PASS  {name}")
    else:
        _fails += 1
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def check_true(name: str, value: object) -> None:
    check(name, bool(value), True)


def effective_elevation(button: Button) -> int | float:
    button.before_update()
    return button._internals["style"].elevation


print("=== 构造契约：位置参数、尺寸与默认投影 ===")
base_params = [
    name
    for name, param in inspect.signature(ft.Button).parameters.items()
    if param.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
]
button_params = [
    name
    for name, param in inspect.signature(Button).parameters.items()
    if param.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
]
check("继承字段的位置顺序保持不变", button_params[: len(base_params)], base_params)
check("第一个位置参数仍是 content", button_params[0], "content")
check(
    "elevation 默认值改为 0",
    inspect.signature(Button).parameters["elevation"].default,
    0,
)
basic = Button("保存")
check("位置参数写入 content", basic.content, "保存")
check("默认高度与输入框一致", basic.height, BUTTON_HEIGHT)
check("默认 elevation 字段为 0", basic.elevation, 0)
check("Flet 合并后仍为 0", effective_elevation(basic), 0)
check("显式 elevation 仍被尊重", effective_elevation(Button("保存", elevation=2)), 2)

print()
print("=== 款式推断：语义色与视觉重量相互独立 ===")
check("DEFAULT 默认推断为文字款", Button("保存").variant, ButtonVariant.TEXT)
check(
    "有色语义默认推断为实心款",
    Button("保存", style_type=StyleType.PRIMARY).variant,
    ButtonVariant.SOLID,
)
check(
    "plain 保留为描边快捷方式",
    Button("保存", style_type=StyleType.PRIMARY, plain=True).variant,
    ButtonVariant.OUTLINE,
)
check("plain 也允许中性描边", Button("保存", plain=True).variant, ButtonVariant.OUTLINE)
check(
    "显式 variant 优先于 plain",
    Button(
        "保存", style_type=StyleType.PRIMARY, plain=True, variant=ButtonVariant.TEXT
    ).variant,
    ButtonVariant.TEXT,
)
neutral_solid = Button(
    "保存", style_type=StyleType.DEFAULT, variant=ButtonVariant.SOLID
)
neutral_look = feedback_style(StyleType.DEFAULT)
check(
    "DEFAULT 也能显式实心",
    neutral_solid.style.bgcolor[ft.ControlState.DEFAULT],
    neutral_look.fill,
)
check(
    "中性实心使用中性反白前景",
    neutral_solid.style.color[ft.ControlState.DEFAULT],
    neutral_look.on,
)

print()
print("=== 描边 / 轻底 / 文字：填充、文字、边框与状态层 ===")
primary_look = feedback_style(StyleType.PRIMARY)
outline = Button("取消", style_type=StyleType.PRIMARY, variant=ButtonVariant.OUTLINE)
check(
    "描边默认使用表面底",
    outline.style.bgcolor[ft.ControlState.DEFAULT],
    ft.Colors.SURFACE,
)
check(
    "描边文字使用语义色",
    outline.style.color[ft.ControlState.DEFAULT],
    primary_look.text,
)
check(
    "描边使用 1px 语义边",
    outline.style.side[ft.ControlState.DEFAULT],
    ft.BorderSide(1, primary_look.text),
)
check(
    "禁用描边保留统一灰底",
    Button(
        "取消",
        style_type=StyleType.PRIMARY,
        variant=ButtonVariant.OUTLINE,
        disabled=True,
    ).style.bgcolor[ft.ControlState.DISABLED],
    disabled_layer("container"),
)
neutral_outline = Button("取消", variant=ButtonVariant.OUTLINE)
neutral_text = feedback_style(StyleType.DEFAULT).text
check(
    "中性描边不借主色",
    neutral_outline.style.color[ft.ControlState.DEFAULT],
    neutral_text,
)
check(
    "中性描边边框与文字同色",
    neutral_outline.style.side[ft.ControlState.DEFAULT].color,
    neutral_text,
)

success_look = feedback_style(StyleType.SUCCESS)
soft = Button("已完成", style_type=StyleType.SUCCESS, variant=ButtonVariant.SOFT)
check(
    "轻底使用 12% 语义淡底",
    soft.style.bgcolor[ft.ControlState.DEFAULT],
    success_look.soft,
)
check(
    "轻底文字使用语义色", soft.style.color[ft.ControlState.DEFAULT], success_look.text
)
check(
    "轻底默认无边框",
    (soft.style.side or {}).get(ft.ControlState.DEFAULT),
    None,
)
check(
    "轻底悬停使用语义色状态层",
    soft.style.overlay_color[ft.ControlState.HOVERED],
    state_layer("hover", role=success_look.text),
)
check(
    "禁用轻底使用统一灰底",
    Button(
        "已完成",
        style_type=StyleType.SUCCESS,
        variant=ButtonVariant.SOFT,
        disabled=True,
    ).style.bgcolor[ft.ControlState.DISABLED],
    disabled_layer("container"),
)
check(
    "禁用轻底文字使用统一灰色",
    Button(
        "已完成",
        style_type=StyleType.SUCCESS,
        variant=ButtonVariant.SOFT,
        disabled=True,
    ).style.color[ft.ControlState.DISABLED],
    disabled_layer(),
)

colored_text = Button(
    "了解更多", style_type=StyleType.PRIMARY, variant=ButtonVariant.TEXT
)
check(
    "彩色文字款使用语义色",
    colored_text.style.color[ft.ControlState.DEFAULT],
    primary_look.text,
)
check("彩色文字款无填充", colored_text.style.bgcolor, None)
check(
    "彩色文字款默认无边框",
    (colored_text.style.side or {}).get(ft.ControlState.DEFAULT),
    None,
)
check(
    "默认文字款使用表面前景",
    Button("了解更多").style.color[ft.ControlState.DEFAULT],
    ft.Colors.ON_SURFACE,
)
check(
    "默认文字款禁用使用统一灰色",
    Button("了解更多", disabled=True).style.color[ft.ControlState.DISABLED],
    disabled_layer(),
)

print()
print("=== 三档尺寸：高度、字号、图标与内边距一次配齐 ===")
size_expectations = (
    (ButtonSize.SMALL, 24, 12, 14, ft.Padding.symmetric(horizontal=8, vertical=0)),
    (
        ButtonSize.MEDIUM,
        32,
        14,
        16,
        ft.Padding.symmetric(horizontal=12, vertical=0),
    ),
    (
        ButtonSize.LARGE,
        40,
        16,
        18,
        ft.Padding.symmetric(horizontal=16, vertical=0),
    ),
)
for size, height, font_size, icon_size, padding in size_expectations:
    sized = Button("保存", size=size, style_type=StyleType.PRIMARY)
    check(f"{size.value} 高度", sized.height, height)
    check(f"{size.value} 字号", sized.style.text_style.size, font_size)
    check(f"{size.value} 图标", sized.style.icon_size, icon_size)
    check(f"{size.value} 内边距", sized.style.padding, padding)
    check(f"{size.value} 保持零投影", effective_elevation(sized), 0)

custom_sized = Button(
    "保存",
    size=ButtonSize.SMALL,
    style_type=StyleType.PRIMARY,
    style=ft.ButtonStyle(
        padding=ft.Padding.all(5),
        text_style=ft.TextStyle(size=15),
        icon_size=20,
    ),
)
check("size 不覆盖调用方内边距", custom_sized.style.padding, ft.Padding.all(5))
check("size 不覆盖调用方字号", custom_sized.style.text_style.size, 15)
check("size 不覆盖调用方图标", custom_sized.style.icon_size, 20)
check("size 仍接管高度", custom_sized.height, CONTROL_HEIGHT["sm"])

print()
print("=== 共享视觉：间距、字重、图标与动效 ===")
check(
    "默认内边距使用 4px 网格",
    basic.style.padding,
    ft.Padding.symmetric(horizontal=SPACE["3"], vertical=SPACE["0"]),
)
check("内容始终居中", basic.style.alignment, ft.Alignment.CENTER)
check("正文使用 body 字号", basic.style.text_style.size, FONT_SIZE["body"])
check("文字使用 medium 字重", basic.style.text_style.weight, FONT_WEIGHT["medium"])
# 字体族必须写在样式上：只靠主题的 fontFamily 活不下去，ButtonStyle.text_style
# 是整体替换 —— 不写就退回平台默认字体（"按钮文字不像正文"的那个坑）。
check(
    "文字带随包字体族",
    basic.style.text_style.font_family,
    fonts.family_for_weight(FONT_WEIGHT["medium"]),
)
check(
    "文字带回退链",
    list(basic.style.text_style.font_family_fallback or []),
    fonts.body_font_fallback(),
)
check("图标使用统一 16px 档", basic.style.icon_size, BTN_ICON_SIZE)
check("BTN_ICON_SIZE 来自令牌", BTN_ICON_SIZE, ICON_SIZE["md"])
check("状态过渡 150ms（motion.state）", basic.style.animation_duration, DURATION["fast"])
check("鼠标指针明确为可点击", basic.style.mouse_cursor, ft.MouseCursor.CLICK)

custom = Button(
    "自定义",
    style=ft.ButtonStyle(
        padding=ft.Padding.all(5),
        alignment=ft.Alignment.TOP_LEFT,
        animation_duration=0,
        text_style=ft.TextStyle(size=15, weight=FONT_WEIGHT["bold"]),
        icon_size=20,
        mouse_cursor=ft.MouseCursor.HELP,
    ),
)
check("调用方 padding 不被覆盖", custom.style.padding, ft.Padding.all(5))
check("调用方 alignment 不被覆盖", custom.style.alignment, ft.Alignment.TOP_LEFT)
check("调用方可用 0 关闭动效", custom.style.animation_duration, 0)
check("调用方 text_style 不被覆盖", custom.style.text_style.size, 15)
check(
    "调用方只改字号时仍带回字体族",
    custom.style.text_style.font_family,
    fonts.family_for_weight(FONT_WEIGHT["bold"]),  # 该样例是 bold：落 Bold 字面
)
check(
    "调用方显式指定的族不被改写",
    Button(
        "等宽",
        style=ft.ButtonStyle(text_style=ft.TextStyle(font_family="JetBrains Mono")),
    ).style.text_style.font_family,
    "JetBrains Mono",
)
check("调用方 icon_size 不被覆盖", custom.style.icon_size, 20)
check("调用方 mouse_cursor 不被覆盖", custom.style.mouse_cursor, ft.MouseCursor.HELP)

print()
print("=== 实心 / 描边 / 文字：边界与状态层 ===")
primary = Button("保存", style_type=StyleType.PRIMARY)
plain = Button("取消", style_type=StyleType.PRIMARY, plain=True)
text = Button("了解更多")
for label, button in (("实心", primary), ("描边", plain), ("文字", text)):
    check(f"{label}按钮默认无投影", effective_elevation(button), 0)
    check(
        f"{label}按钮悬停层 8%",
        button.style.overlay_color[ft.ControlState.HOVERED],
        state_layer(
            "hover", role=button._style.on if label == "实心" else button._style.text
        )
        if label != "文字"
        else state_layer("hover"),
    )
    check(
        f"{label}按钮聚焦层 12%",
        button.style.overlay_color[ft.ControlState.FOCUSED],
        state_layer(
            "focus", role=button._style.on if label == "实心" else button._style.text
        )
        if label != "文字"
        else state_layer("focus"),
    )
    check(
        f"{label}按钮按下层 12%",
        button.style.overlay_color[ft.ControlState.PRESSED],
        state_layer(
            "pressed", role=button._style.on if label == "实心" else button._style.text
        )
        if label != "文字"
        else state_layer("pressed"),
    )

check(
    "实心按钮使用主色填充",
    primary.style.bgcolor[ft.ControlState.DEFAULT],
    ft.Colors.PRIMARY,
)
check(
    "实心按钮使用反白前景",
    primary.style.color[ft.ControlState.DEFAULT],
    ft.Colors.ON_PRIMARY,
)
check(
    "描边按钮使用表面底色",
    plain.style.bgcolor[ft.ControlState.DEFAULT],
    ft.Colors.SURFACE,
)
check(
    "描边按钮使用 1px 强调色边",
    plain.style.side[ft.ControlState.DEFAULT],
    ft.BorderSide(1, plain._style.text),
)
check("文字按钮没有填充", text.style.bgcolor, None)
check(
    "文字按钮默认没有可见边框",
    (text.style.side or {}).get(ft.ControlState.DEFAULT),
    None,
)
check(
    "禁用容器使用统一 12% 灰",
    primary.style.bgcolor[ft.ControlState.DISABLED],
    disabled_layer("container"),
)
check(
    "禁用文字使用统一 38% 灰",
    primary.style.color[ft.ControlState.DISABLED],
    disabled_layer(),
)
check(
    "is_primary 等价于 PRIMARY",
    Button("保存", is_primary=True).style_type,
    StyleType.PRIMARY,
)

print()
print("=== 形状：直角、圆角按压收圆、胶囊 ===")
round_shape = basic.style.shape
check("圆角默认 6px", round_shape[ft.ControlState.DEFAULT].radius, RADIUS["md"])
check("圆角按下收到 4px", round_shape[ft.ControlState.PRESSED].radius, RADIUS["sm"])
check(
    "直角使用连续矩形",
    isinstance(
        Button("x", shape=ButtonShape.RECTANGLE).style.shape,
        ft.ContinuousRectangleBorder,
    ),
    True,
)
check(
    "胶囊使用体育场形",
    isinstance(Button("x", shape=ButtonShape.CIRCLE).style.shape, ft.StadiumBorder),
    True,
)

print()
print("=== 回调与调用方覆盖 ===")
on_click = lambda _e: None
on_hover = lambda _e: None
interactive = Button("保存", on_click=on_click, on_hover=on_hover)
check("on_click 原样保留", interactive.on_click, on_click)
check("on_hover 原样保留", interactive.on_hover, on_hover)
overridden = Button(
    "保存",
    style_type=StyleType.PRIMARY,
    style=ft.ButtonStyle(bgcolor=ft.Colors.GREEN, overlay_color=ft.Colors.RED),
)
check(
    "调用方单值底色覆盖三态",
    overridden.style.bgcolor[ft.ControlState.HOVERED],
    ft.Colors.GREEN,
)
check(
    "调用方禁用底色仍回落到统一灰",
    overridden.style.bgcolor[ft.ControlState.DISABLED],
    disabled_layer("container"),
)
check("调用方 overlay 不被覆盖", overridden.style.overlay_color, ft.Colors.RED)

print()
print("=== 焦点可见（WCAG 2.2 AA 1.4.11 / 2.4.7）===")
for label, button in (
    ("实心", primary),
    ("描边", plain),
    ("文字", text),
    ("轻底", soft),
    ("彩色文字", colored_text),
):
    focused = button.style.side[ft.ControlState.FOCUSED]
    check(f"{label}按钮焦点环宽度 2px", focused.width, 2)
    check(
        f"{label}按钮焦点环与相邻色 ≥3:1",
        focused.color,
        button._style.on if label == "实心" else ft.Colors.PRIMARY,
    )
custom_focus = Button(
    "保存", style=ft.ButtonStyle(side={ft.ControlState.FOCUSED: ft.BorderSide(3, ft.Colors.RED)})
)
check(
    "调用方自定义 FOCUSED 边框不被覆盖",
    custom_focus.style.side[ft.ControlState.FOCUSED],
    ft.BorderSide(3, ft.Colors.RED),
)

print()
print("==============================================")
print(f"{_passes} passed, {_fails} failed")
raise SystemExit(1 if _fails else 0)
