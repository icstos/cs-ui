"""Input 32px 高度基线的纯逻辑单测（不需要窗口）。

Flet 1.2 的 ``TextField.height`` 不生效，高度由行盒 + ``content_padding``
撑出，额外的 ``suffix`` / ``prefix_icon`` 还会把装饰顶高。这里断言补高公式、
装饰约束与单行 / 多行 / 前后缀各分支，保证 Input 始终落在表单高度基线上。

用法::

    python scripts/_input_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft

from ui.core.constants import DEFAULT_FORM_HEIGHT
from ui.core.styles import INPUT_BASE_HEIGHT, INPUT_HEIGHT, outline_input_padding_y
from ui.core.tokens import CONTROL_HEIGHT, SPACE
from ui.input.input import (
    INPUT_CONSTRAINTS,
    INPUT_PADDING_Y,
    Input,
    input_content_padding,
)

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: got={got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def vertical(padding: ft.Padding) -> tuple[float, float]:
    return (padding.top, padding.bottom)


print("== 高度基线 ==")
check("默认表单高度取 md 档", DEFAULT_FORM_HEIGHT, CONTROL_HEIGHT["md"])
check("输入样式默认高度同源", INPUT_HEIGHT, DEFAULT_FORM_HEIGHT)
check(
    "基础行盒 + 上下补高 = 目标高度",
    round(INPUT_BASE_HEIGHT + 2 * INPUT_PADDING_Y, 3),
    round(DEFAULT_FORM_HEIGHT, 3),
)
check(
    "补高由目标高度反推，不是魔数",
    round(INPUT_PADDING_Y, 3),
    round(outline_input_padding_y(DEFAULT_FORM_HEIGHT), 3),
)
check("目标高于 48px 时补高线性增长", round(outline_input_padding_y(48), 3), 16.3)
check("目标不超过基础行盒时不补高", outline_input_padding_y(INPUT_BASE_HEIGHT), 0.0)

print("\n== 装饰约束 ==")
check(
    "单行装饰高度上下界都钉在基线",
    (INPUT_CONSTRAINTS.min_height, INPUT_CONSTRAINTS.max_height),
    (DEFAULT_FORM_HEIGHT, DEFAULT_FORM_HEIGHT),
)
check(
    "单行装饰约束是 ft.BoxConstraints",
    isinstance(INPUT_CONSTRAINTS, ft.BoxConstraints),
    True,
)

print("\n== 内边距分支 ==")
cases: tuple[tuple[str, ft.Padding, tuple[float, float]], ...] = (
    ("普通输入", input_content_padding(), (SPACE["3"], SPACE["3"])),
    ("仅前缀", input_content_padding(prefix=True), (10, 10)),
    ("仅后缀", input_content_padding(suffix=True), (10, 10)),
    ("前后缀", input_content_padding(prefix=True, suffix=True), (10, 10)),
    ("文件选择", input_content_padding(file_picker=True), (6, 10)),
)
for name, pad, want_x in cases:
    check(f"{name}：纵向补高一致", vertical(pad), (INPUT_PADDING_Y, INPUT_PADDING_Y))
    check(f"{name}：横向留白不变", (pad.left, pad.right), want_x)

multiline_pad = input_content_padding(multiline=True)
check("多行不补垂直内边距", vertical(multiline_pad), (0, 0))
check("多行横向仍留白", multiline_pad.left, SPACE["3"])

print("\n== 组件默认 ==")
plain = Input(label="关键词", hint_text="搜索项目名称", width=320)
check("默认单行", plain.multiline, False)
check("示例字段可构造", plain.label, "关键词")

print(f"\n{_passed} passed, {len(_fails)} failed")
if _fails:
    raise SystemExit("\n".join(_fails))
