"""FilePicker / DirPicker / FileSaver 按钮一致性的纯逻辑单测（不需要窗口）。

守的是**一件事**：这三个选择器的触发按钮必须是 :class:`ui.input.button.Button`，
而不是 flet 原生的 ``ft.Button``。原生按钮是 Material 胶囊（全圆角 + 主色淡底 +
40 高），和本库按钮的 6px 圆角 / 36 高 / 语义色摆在一起就能看出"不是同一个产品"
—— 这类漂移单点看都对，只有两个按钮并排才刺眼，所以只能用断言守。

断言的层次（从"哪一类"到"具体长什么样"）：

1. **类** —— 触发按钮是 ``Button``，整棵子树里不存在裸 ``ft.Button``；
2. **款式** —— ``plain=True``（描边）且语义色是 DEFAULT（中性）：选择是次要动作，
   不该在每张表单里多出一个"看起来最重要"的按钮；
3. **几何** —— 高度 = ``CONTROL_HEIGHT["md"]``、圆角 = ``RADIUS["md"]``、
   内边距走 token，与同行输入框同高、同宽；
4. **字体** —— ``text_style`` 带 ``font_family``：flet 下发 TextStyle 是整体替换，
   漏了族名按钮文字就静默退回平台默认字体（Button 自己踩过这个坑）；
5. **三个一致** —— FilePicker / DirPicker / FileSaver 的触发按钮除文案与图标外
   完全相同，不允许"某一个被单独调过"。

渲染与真实弹框交给 ``scripts/_doc_check.py`` 的渲染自检和真机截图。

用法::

    python scripts/_file_picker_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import flet as ft  # noqa: E402

from _harness import build  # noqa: E402
from ui.core.constants import ButtonVariant, StyleType  # noqa: E402
from ui.core.tokens import CONTROL_HEIGHT, RADIUS, SPACE  # noqa: E402
from ui.feedback._look import feedback_style  # noqa: E402
from ui.input.button import Button  # noqa: E402
from ui.input.file_picker import (  # noqa: E402
    DirPicker,
    FilePicker,
    FileSaver,
    _choose_button,
)
from ui.input.image_picker import ImagePicker  # noqa: E402

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


def walk(node) -> list:
    """展开控件树（含 Content 包装），拿到所有控件。"""
    out: list = []
    stack = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, list):
            stack.extend(cur)
            continue
        if not isinstance(cur, ft.Control):
            continue
        out.append(cur)
        for attr in ("content", "controls", "leading", "trailing"):
            child = getattr(cur, attr, None)
            if isinstance(child, list):
                stack.extend(child)
            elif isinstance(child, ft.Control):
                stack.append(child)
    return out


def buttons_of(control) -> list[ft.Button]:
    return [c for c in walk(control) if isinstance(c, ft.Button)]


def trigger(control) -> ft.Button:
    """选择器的触发按钮 = 子树里第一个按钮（本库 Button 渲染出的 ft.Button）。"""
    return next(iter(buttons_of(control)))


def _shape_radius(shape) -> int | None:
    """ButtonStyle.shape 在按下前后是两个圆角；这里取默认态那个。"""
    if isinstance(shape, dict):
        return shape[ft.ControlState.DEFAULT].radius
    return getattr(shape, "radius", None)


def _signature(btn: ft.Button) -> tuple:
    """除文案与图标之外的视觉签名：三者必须一致。"""
    style = btn.style
    return (
        btn.height,
        _shape_radius(style.shape),
        style.text_style.size,
        style.text_style.weight,
        style.text_style.font_family,
        style.text_style.font_family_fallback,
        style.icon_size,
        style.animation_duration,
        style.bgcolor[ft.ControlState.DEFAULT],
        style.color[ft.ControlState.DEFAULT],
        style.side[ft.ControlState.DEFAULT],
    )


# ---------------------------------------------------------------------------
section("出口：一个 helper 管三个选择器")

helper = _choose_button("选择文件", ft.Icons.INSERT_DRIVE_FILE_OUTLINED, None)
rendered_helper = build(lambda: helper)
check(
    "_choose_button 返回本库 Button（渲染为 ft.Button）",
    isinstance(rendered_helper, ft.Button),
    True,
)
check(
    "_choose_button 是描边款（表面底）",
    rendered_helper.style.bgcolor[ft.ControlState.DEFAULT],
    ft.Colors.SURFACE,
)
check(
    "_choose_button 用中性语义色",
    rendered_helper.style.color[ft.ControlState.DEFAULT],
    feedback_style(StyleType.DEFAULT).text,
)
check(
    "同文案 + 同图标的两次调用视觉签名相同",
    _signature(rendered_helper),
    _signature(
        build(lambda: _choose_button("选择文件夹", ft.Icons.FOLDER_OPEN, None))
    ),
)

# ---------------------------------------------------------------------------
section("三个选择器：触发按钮都是描边 Button")

picked = build(lambda: FilePicker(value=["a.txt"]).ui())
dir_picked = build(DirPicker().ui)
saved = build(FileSaver().ui)

check("FilePicker 带触发按钮", len(buttons_of(picked)) >= 1, True)
check("DirPicker 带触发按钮", len(buttons_of(dir_picked)) >= 1, True)
check("FileSaver 带触发按钮", len(buttons_of(saved)) >= 1, True)
check(
    "三棵树里的按钮都渲染成本库 Button 的描边形态",
    [
        (
            type(b).__name__,
            b.style.bgcolor[ft.ControlState.DEFAULT],
            b.style.mouse_cursor,
        )
        for b in buttons_of(picked) + buttons_of(dir_picked) + buttons_of(saved)
    ],
    [("Button", ft.Colors.SURFACE, ft.MouseCursor.CLICK)]
    * (
        len(buttons_of(picked))
        + len(buttons_of(dir_picked))
        + len(buttons_of(saved))
    ),
)

file_btn = trigger(picked)
check("三个触发按钮视觉签名一致", _signature(file_btn), _signature(trigger(dir_picked)))
check(
    "FileSaver 的触发按钮同一份签名", _signature(file_btn), _signature(trigger(saved))
)

# ---------------------------------------------------------------------------
section("几何与字体：和同一行的输入框对齐")

check("高度 = 控件中号高", file_btn.height, CONTROL_HEIGHT["md"])
check("圆角 = 中号圆角", _shape_radius(file_btn.style.shape), RADIUS["md"])
check(
    "内边距 = 左 12 / 上下 0（固定高度负责居中）",
    (file_btn.style.padding.left, file_btn.style.padding.top),
    (SPACE["3"], SPACE["0"]),
)
check("图标尺寸走图标刻度", file_btn.style.icon_size, 16)
check("文字字号 = 正文", file_btn.style.text_style.size, 14)
check(
    "文字带字体族（漏了就退回平台默认字体）",
    bool(file_btn.style.text_style.font_family),
    True,
)
check(
    "文字带回退链",
    bool(file_btn.style.text_style.font_family_fallback),
    True,
)
check("动画时长统一（motion.state 150ms）", file_btn.style.animation_duration, 150)
check(
    "悬停 / 按下都有状态层",
    {state.name for state in file_btn.style.overlay_color},
    {"DEFAULT", "HOVERED", "FOCUSED", "PRESSED"},
)

# ---------------------------------------------------------------------------
section("文案与图标：各自区分，且文案走 i18n")

check("FilePicker 文案是「选择文件」", str(file_btn.content), "选择文件")
check(
    "DirPicker 文案是「选择文件夹」",
    str(trigger(dir_picked).content),
    "选择文件夹",
)
check("FileSaver 文案是「保存文件」", str(trigger(saved).content), "保存文件")
check(
    "三个图标互不相同（文件 / 文件夹 / 保存）",
    len({file_btn.icon, trigger(dir_picked).icon, trigger(saved).icon}),
    3,
)

# ---------------------------------------------------------------------------
section("同族的 ImagePicker：整块可点，不额外摆原生按钮")

image_box = build(ImagePicker().ui)
check("空态是一块可点的 Container", isinstance(image_box, ft.Container), True)
check("ImagePicker 没有触发按钮（整块就是按钮）", buttons_of(image_box), [])

# ---------------------------------------------------------------------------
print()
if _fails:
    print(f"FAILED {len(_fails)} / {_passed + len(_fails)}")
    for line in _fails:
        print("  -", line)
    sys.exit(1)
print(f"全部 {_passed} 项通过")
