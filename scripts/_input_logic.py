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

print("\n== 前后缀常显与居中：统一走 icon 槽位 ==")
from _harness import build  # noqa: E402
from ui.core.tokens import CONTROL_HEIGHT  # noqa: E402


def _text_field(node: object) -> ft.TextField | None:
    if isinstance(node, list):
        for item in node:
            found = _text_field(item)
            if found is not None:
                return found
    elif isinstance(node, ft.Control):
        if isinstance(node, ft.TextField):
            return node
        for attr in ("content", "controls"):
            found = _text_field(getattr(node, attr, None))
            if found is not None:
                return found
    return None


def _slot_payload(slot: ft.Control) -> ft.Control:
    """icon 槽位 = Container(高 32, 横向留白) → Row(tight, 垂直居中) → 原控件。"""
    return slot.content.controls[0]


search_icon = ft.Icon(ft.Icons.SEARCH, size=16)
icon_field = _text_field(
    build(lambda: Input(label="关键词", hint_text="搜索项目名称", width=320).ui(
        prefix=search_icon
    ))
)
check("图标前缀进入 prefix_icon 槽位（常显 + 居中）",
      _slot_payload(icon_field.prefix_icon) is search_icon, True)
check("inline prefix 置空", icon_field.prefix, None)
check("前缀槽高 32", icon_field.prefix_icon.height, CONTROL_HEIGHT["md"])
check("前缀槽 Row 垂直居中",
      icon_field.prefix_icon.content.vertical_alignment, ft.CrossAxisAlignment.CENTER)
check("前缀槽去掉 48px 最小宽",
      (icon_field.prefix_icon_size_constraints.min_width,
       icon_field.prefix_icon_size_constraints.max_height),
      (0, CONTROL_HEIGHT["md"]))

url_prefix = ft.Text("https://")
text_field = _text_field(
    build(lambda: Input(label="站点", hint_text="example", width=320).ui(
        prefix=url_prefix
    ))
)
check("文本前缀同样进 icon 槽位（未聚焦也显示）",
      _slot_payload(text_field.prefix_icon) is url_prefix, True)
check("文本前缀不再走会随聚焦显隐的 inline prefix", text_field.prefix, None)

suffix_text = ft.Text(".com")
suffix_field = _text_field(
    build(lambda: Input(label="站点", hint_text="example", width=320).ui(
        suffix=suffix_text
    ))
)
check("后缀进入 suffix_icon 槽位（常显 + 居中）",
      _slot_payload(suffix_field.suffix_icon) is suffix_text, True)
check("inline suffix 置空", suffix_field.suffix, None)
check("后缀槽高 32 / 垂直居中",
      (suffix_field.suffix_icon.height,
       suffix_field.suffix_icon.content.vertical_alignment),
      (CONTROL_HEIGHT["md"], ft.CrossAxisAlignment.CENTER))
check("后缀槽去掉 48px 最小宽",
      (suffix_field.suffix_icon_size_constraints.min_width,
       suffix_field.suffix_icon_size_constraints.max_height),
      (0, CONTROL_HEIGHT["md"]))

print(f"\n{_passed} passed, {len(_fails)} failed")
if _fails:
    raise SystemExit("\n".join(_fails))
