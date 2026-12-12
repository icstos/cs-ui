"""Code / Json / CodeEditor 纯逻辑单测（不需要窗口）。

覆盖：分词行数与文本还原、未知语言回退纯文本、Tab 缩进的光标换算、
顶部行的文件名 / 语言 / 复制三件事（无回调时语言是静态标签、复制成功
换成绿色对钩），以及固定深色色板的关键字段。

渲染与真实击键交给 smoke_test / 真机探针。

用法::

    python scripts/_code_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402

from ui.core.tokens import semantic_text  # noqa: E402
from ui.input._code_text import (  # noqa: E402
    CodeHeader,
    CodePalette,
    apply_indent,
    clear_highlight_cache,
    highlight_lines,
    lang_entries,
)
from ui.input.code import (  # noqa: E402
    CODE_PALETTE_DARK,
    _build_header,
    _copy_icon,
)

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


def _walk(control: ft.Control) -> list[ft.Control]:
    found = [control]
    for attr in ("content", "controls"):
        value = getattr(control, attr, None)
        if isinstance(value, list):
            for child in value:
                found.extend(_walk(child))
        elif value is not None and not isinstance(value, str):
            found.extend(_walk(value))
    return found


def _header(cfg: CodeHeader, *, copied: bool = False) -> ft.Control:
    return _build_header(
        cfg,
        CodePalette(),
        lambda key: key,
        font_family="Consolas",
        copied=copied,
        on_copy=lambda: None,
    )


# ---------------------------------------------------------------------------
section("分词：行数恒等与原文还原")
clear_highlight_cache()
py = "def f(x):\n    return x + 1\n"
lines = highlight_lines(py, "python")
check("Python 行数 = splitlines", len(lines), py.count("\n") + 1)
check("逐行拼接还原原文", "\n".join("".join(t for t, _ in row) for row in lines), py)
check("Python 关键字有语义色", any(kind == "kw" for row in lines for _, kind in row), True)

unknown = highlight_lines("a < b", "no-such-lexer")
check("未知语言回退纯文本", unknown, ((("a < b", ""),),))

# ---------------------------------------------------------------------------
section("缩进：Tab / Shift+Tab 的光标换算")
text, base, extent = apply_indent("abc", 0, 0, 1)
check("行首 Tab 插入四空格", text, "    abc")
check("光标随插入右移", (base, extent), (4, 4))
text, base, extent = apply_indent("abc", 1, 1, 1)
check("行内 Tab 在光标处插入", text, "a    bc")
check("行内光标随插入右移", (base, extent), (5, 5))
text, base, extent = apply_indent("    abc", 5, 5, -1)
check("Shift+Tab 去一层缩进", text, "abc")
check("光标随删除左移", (base, extent), (1, 1))

# ---------------------------------------------------------------------------
section("配色：语义类别回退正文色")
palette = CodePalette(fg="#111111", syntax={"kw": "#CF222E"})
check("已收录类别取映射色", palette.color("kw"), "#CF222E")
check("未收录类别回退正文色", palette.color("str"), "#111111")
check("固定深色板带顶部行底色", CODE_PALETTE_DARK.header_bg, "#151A22")
check("固定深色板带深底可见的成功色", CODE_PALETTE_DARK.success, "#3FB950")

# ---------------------------------------------------------------------------
section("顶部行：文件名 / 语言 / 复制")
check("CodeHeader.filename 默认空", CodeHeader().filename, None)

control = _header(CodeHeader(filename="src/orders.py", language="python"))
texts = [c.value for c in _walk(control) if isinstance(c, ft.Text)]
check("文件名与语言同时出现", texts, ["src/orders.py", "Python"])
check(
    "无回调时语言不画成菜单",
    sum(isinstance(c, ft.PopupMenuButton) for c in _walk(control)),
    0,
)
check(
    "复制按钮始终有动画切换器",
    sum(isinstance(c, ft.AnimatedSwitcher) for c in _walk(control)),
    1,
)

empty = _header(CodeHeader(language="python"))
empty_texts = [c.value for c in _walk(empty) if isinstance(c, ft.Text)]
check("无文件名时该位置不占内容", empty_texts, ["Python"])

menu = _header(CodeHeader(language="python", on_change_language=lambda _key: None))
check(
    "有回调时语言画成菜单",
    sum(isinstance(c, ft.PopupMenuButton) for c in _walk(menu)),
    1,
)

copied = _header(CodeHeader(filename="a.py", language="python"), copied=True)
icons = [
    c
    for c in _walk(copied)
    if isinstance(c, ft.Icon)
    and c.icon in (ft.Icons.CHECK_ROUNDED, ft.Icons.CONTENT_COPY)
]
check("复制成功换成对钩", [i.icon for i in icons], [ft.Icons.CHECK_ROUNDED])
check("对钩取成功色", icons[0].color if icons else None, semantic_text("success"))

idle = _copy_icon(False, "#111111")
done = _copy_icon(True, "#111111")
check("复制前后内容 key 不同", idle.content.key != done.content.key, True)

# ---------------------------------------------------------------------------
section("语言清单：未知当前值补到末项")
entries = lang_entries("brainfuck")
check("未知语言进入菜单", entries[-1], ("brainfuck", "brainfuck"))
check("常用清单原样在前", entries[1], ("python", "Python"))

# ---------------------------------------------------------------------------
if _fails:
    print(f"\n{len(_fails)} 项失败 / {_passed} 项通过")
    for item in _fails:
        print("  -", item)
    sys.exit(1)
print(f"\n全部 {_passed} 项通过")
