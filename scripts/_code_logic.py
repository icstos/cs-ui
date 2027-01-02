"""Code / Json / CodeEditor 纯逻辑单测（不需要窗口）。

覆盖：分词行数与文本还原、未知语言回退纯文本、Tab 缩进的光标换算、
顶部行的语言 / 折行 / 复制三件事（无回调时语言是静态标签、复制成功换成
绿色对钩、折行按钮在复制左侧且状态可辨），以及固定深色色板的关键字段。

渲染与真实击键交给 smoke_test / 真机探针。

用法::

    python scripts/_code_logic.py
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402

from ui.core.fonts import (  # noqa: E402
    BODY_FAMILY,
    BOLD_FAMILY,
    body_font_fallback,
    monospace_family,
    monospace_font_fallback,
)
from ui.core.tokens import semantic_text, theme_colors  # noqa: E402
from ui.input._code_text import (  # noqa: E402
    CodeHeader,
    CodePalette,
    apply_indent,
    caret_logical_line,
    clear_highlight_cache,
    edit_strut,
    font_fallback,
    highlight_lines,
    lang_entries,
    line_visual_row_count,
    measure_mono_width,
    span_style,
)
from ui.input.code import (  # noqa: E402
    CODE_PALETTE_DARK,
    _build_header,
    _copy_icon,
    _key_down_state,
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


def _header(
    cfg: CodeHeader,
    *,
    copied: bool = False,
    palette: CodePalette | None = None,
    wrapped: bool = False,
    on_toggle_wrap: Callable[[], None] | None = None,
) -> ft.Control:
    return _build_header(
        cfg,
        palette or CodePalette(),
        lambda key: key,
        colors=theme_colors("light"),
        font_family="Consolas",
        copied=copied,
        on_copy=lambda: None,
        wrapped=wrapped,
        on_toggle_wrap=on_toggle_wrap,
    )


def _menu(control: ft.Control) -> ft.PopupMenuButton:
    return next(c for c in _walk(control) if isinstance(c, ft.PopupMenuButton))


# ---------------------------------------------------------------------------
section("分词：行数恒等与原文还原")
clear_highlight_cache()
py = "def f(x):\n    return x + 1\n"
lines = highlight_lines(py, "python")
check("Python 行数 = splitlines", len(lines), py.count("\n") + 1)
check("逐行拼接还原原文", "\n".join("".join(t for t, _ in row) for row in lines), py)
check(
    "Python 关键字有语义色", any(kind == "kw" for row in lines for _, kind in row), True
)

unknown = highlight_lines("a < b", "no-such-lexer")
check("未知语言回退纯文本", unknown, ((("a < b", ""),),))

# ---------------------------------------------------------------------------
section("光标行：行尾输入与新旧文本")
check("行尾输入用新文本仍在本行", caret_logical_line("abcx\ndef", 4), 0)
check("行尾输入用旧文本会越过换行符", caret_logical_line("abc\ndef", 4), 1)
check("真正换到下一行行首", caret_logical_line("abcx\ndef", 5), 1)
check("末行尾输入仍在末行", caret_logical_line("abcx", 4), 0)
check("偏移越界按文本长度夹取", caret_logical_line("abc", 99), 0)
check("空文本与负偏移归第 0 行", caret_logical_line("", -3), 0)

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
section("顶部行：语言 / 复制")
check(
    "CodeHeader 不再持有 filename", "filename" in CodeHeader.__dataclass_fields__, False
)

control = _header(CodeHeader(language="python"))
texts = [c.value for c in _walk(control) if isinstance(c, ft.Text)]
check("顶部行只画语言", texts, ["Python"])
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

menu = _header(CodeHeader(language="python", on_change_language=lambda _key: None))
check(
    "有回调时语言画成菜单",
    sum(isinstance(c, ft.PopupMenuButton) for c in _walk(menu)),
    1,
)

menu_btn = _menu(menu)
check("菜单项与语言清单一一对应", len(menu_btn.items), len(lang_entries("python")))
check("菜单行高收紧且一致", {item.height for item in menu_btn.items}, {32})
check(
    "选中项只有一枚对钩",
    sum(
        1
        for item in menu_btn.items
        for c in _walk(item.content)
        if isinstance(c, ft.Icon) and c.icon == ft.Icons.CHECK_ROUNDED
    ),
    1,
)
check("弃用 Material checked 缩进", any(item.checked for item in menu_btn.items), False)
check(
    "菜单用发丝描边",
    (menu_btn.shape.side.width, menu_btn.shape.side.color),
    (1, CodePalette().border),
)
check("菜单轻阴影", menu_btn.elevation, 4)
check("菜单限高以免撑满窗口", menu_btn.size_constraints.max_height, 340)
check(
    "菜单宽度收紧",
    (menu_btn.size_constraints.min_width, menu_btn.size_constraints.max_width),
    (196, 236),
)
check("默认色板菜单交给主题", menu_btn.bgcolor, None)

dark_menu = _menu(
    _header(
        CodeHeader(language="python", on_change_language=lambda _key: None),
        palette=CODE_PALETTE_DARK,
    )
)
check(
    "深色菜单贴合顶部行",
    (dark_menu.bgcolor, dark_menu.shape.side.color),
    (CODE_PALETTE_DARK.header_bg, CODE_PALETTE_DARK.border),
)
selected_text = next(
    c for c in _walk(dark_menu.items[1].content) if isinstance(c, ft.Text)
)
check("选中语言取强调色", selected_text.color, CODE_PALETTE_DARK.current_line)

copied = _header(CodeHeader(language="python"), copied=True)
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
section("顶部行：折行开关")


def _wrap_btns(control: ft.Control) -> list[ft.Container]:
    """顶部行里的折行按钮：24 见方、图标是 WRAP_TEXT 的那个 Container。"""
    return [
        c
        for c in _walk(control)
        if isinstance(c, ft.Container)
        and c.width == 24
        and isinstance(c.content, ft.Icon)
        and c.content.icon == ft.Icons.WRAP_TEXT
    ]


plain = _header(CodeHeader(language="python"))
check("没接回调就不画折行按钮", len(_wrap_btns(plain)), 0)


def _noop() -> None:
    return None


off = _header(CodeHeader(language="python"), on_toggle_wrap=_noop)
on = _header(CodeHeader(language="python"), wrapped=True, on_toggle_wrap=_noop)
check("接了回调画一枚折行按钮", len(_wrap_btns(off)), 1)
check(
    "折行按钮在复制图标左侧",
    [c.icon for c in _walk(off) if isinstance(c, ft.Icon)][-2:],
    [ft.Icons.WRAP_TEXT, ft.Icons.CONTENT_COPY],
)
check("未折行时无淡底", _wrap_btns(off)[0].bgcolor, None)
check(
    "折行时铺同色淡底",
    _wrap_btns(on)[0].bgcolor,
    ft.Colors.with_opacity(0.12, CodePalette().fg),
)
check(
    "两种状态的图标颜色不同",
    _wrap_btns(off)[0].content.color != _wrap_btns(on)[0].content.color,
    True,
)
check("未折行时的提示是“去折行”", _wrap_btns(off)[0].tooltip, "ui.code.wrap")
check("折行后的提示是“取消折行”", _wrap_btns(on)[0].tooltip, "ui.code.nowrap")

clicked: list[str] = []
armed = _header(
    CodeHeader(language="python", on_wrap_change=lambda v: clicked.append(v)),
    on_toggle_wrap=lambda: clicked.append("toggle"),
)
_wrap_btns(armed)[0].on_click(None)
check("点折行按钮会通知外部", clicked, ["toggle"])
check(
    "纯渲染层没拿到 toggle 就不画（CodeEditor 才负责注入）",
    len(
        _wrap_btns(
            _header(CodeHeader(language="python", on_wrap_change=lambda v: None))
        )
    ),
    0,
)

# ---------------------------------------------------------------------------
section("语言清单：未知当前值补到末项")
entries = lang_entries("brainfuck")
check("未知语言进入菜单", entries[-1], ("brainfuck", "brainfuck"))
check("常用清单原样在前", entries[1], ("python", "Python"))

# ---------------------------------------------------------------------------
section("字体：族名与回退链成对")
check("正文族走正文回退链", font_fallback(BODY_FAMILY), body_font_fallback())
check("粗体族走正文回退链", font_fallback(BOLD_FAMILY), body_font_fallback())
check("等宽族走等宽回退链", font_fallback(monospace_family()), monospace_font_fallback())
check("等宽中文优先随包普惠体 Regular", font_fallback(monospace_family())[0], BODY_FAMILY)
check(
    "等宽中文粗体优先随包普惠体 Bold",
    font_fallback(monospace_family(), "w700")[0],
    BOLD_FAMILY,
)
check("未知族默认等宽回退链", font_fallback("Unknown Font"), monospace_font_fallback())
_code_style = span_style("#111111", 12, font_family=monospace_family())
check("span_style 成对带回退链", _code_style.font_family_fallback, monospace_font_fallback())
_bold_style = span_style("#111111", 12, font_family=monospace_family(), weight="w700")
check("加粗 span 中文回退到随包 Bold", _bold_style.font_family_fallback[0], BOLD_FAMILY)
check(
    "中文宽度按普惠体 0.984em 估算",
    measure_mono_width("中", 16, monospace_family()),
    16 * 0.984,
)
_header_face = _header(CodeHeader(language="python"))
_header_texts = [
    c for c in _walk(_header_face) if isinstance(c, ft.Text) and c.font_family
]
check("顶部行文案都成对带回退链", bool(_header_texts), True)
check(
    "顶部行文案回退链与族名匹配",
    all(c.font_family_fallback == font_fallback(c.font_family) for c in _header_texts),
    True,
)

# ---------------------------------------------------------------------------
section("单层编辑：行号槽折行行数与强制行高")
check("短行只占 1 个视觉行", line_visual_row_count("abc", 1000, size=16), 1)
check("长行按宽度折成多行", line_visual_row_count("x" * 200, 200, size=16), 10)
check("空行仍占 1 行", line_visual_row_count("", 200, size=16), 1)
check(
    "无限宽度不折行",
    line_visual_row_count("x" * 200, float("inf"), size=16),
    1,
)
check(
    "叠层编辑保持自然行高",
    edit_strut(16).force_strut_height,
    False,
)
check(
    "单层编辑强制固定行高（行号槽对齐）",
    edit_strut(16, force_strut_height=True).force_strut_height,
    True,
)

# ---------------------------------------------------------------------------
section("键盘：修饰键识别走 ft.KeyboardKey 枚举（1.2）")


class _Key:
    def __init__(self, key: object) -> None:
        self.key = key


check("左 Shift 识别为 shift", _key_down_state(_Key(ft.KeyboardKey.SHIFT_LEFT)), (True, False))
check("右 Control 识别为 ctrl", _key_down_state(_Key(ft.KeyboardKey.CONTROL_RIGHT)), (False, True))
check("键名与枚举的字符串值相等（客户端串也可比）", _key_down_state(_Key("Shift")), (True, False))
check("不是修饰键返回 None", _key_down_state(_Key(ft.KeyboardKey.ESCAPE)), None)
check("普通字符键返回 None", _key_down_state(_Key("Ü")), None)

# ---------------------------------------------------------------------------
if _fails:
    print(f"\n{len(_fails)} 项失败 / {_passed} 项通过")
    for item in _fails:
        print("  -", item)
    sys.exit(1)
print(f"\n全部 {_passed} 项通过")
