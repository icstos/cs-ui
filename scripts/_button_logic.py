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

from ui.core.constants import ButtonShape, StyleType
from ui.core.tokens import (
    DURATION,
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    disabled_layer,
    state_layer,
)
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
print("=== 共享视觉：间距、字重、图标与动效 ===")
check(
    "默认内边距使用 4px 网格",
    basic.style.padding,
    ft.Padding.symmetric(horizontal=SPACE["3"], vertical=SPACE["2"]),
)
check("内容始终居中", basic.style.alignment, ft.Alignment.CENTER)
check("正文使用 body 字号", basic.style.text_style.size, FONT_SIZE["body"])
check("文字使用 medium 字重", basic.style.text_style.weight, FONT_WEIGHT["medium"])
check("图标使用统一 18px 档", basic.style.icon_size, BTN_ICON_SIZE)
check("BTN_ICON_SIZE 来自令牌", BTN_ICON_SIZE, ICON_SIZE["lg"])
check("状态过渡 120ms", basic.style.animation_duration, DURATION["fast"])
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
check("调用方 icon_size 不被覆盖", custom.style.icon_size, 20)
check("调用方 mouse_cursor 不被覆盖", custom.style.mouse_cursor, ft.MouseCursor.HELP)

print()
print("=== 三种变体：边界与状态层 ===")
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
check("文字按钮没有可见边框", text.style.side, None)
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
print("==============================================")
print(f"{_passes} passed, {_fails} failed")
raise SystemExit(1 if _fails else 0)
