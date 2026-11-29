"""Tag 纯逻辑单测（不需要窗口）。

覆盖：首位置字符串入参、未知 role 回落、内容行与文字行盒的高度约定
（图标档高 + 行高 1.0，保证字形居中且带不带图标同高）、上下不对称内边距、
淡底/实底配色与描边、不设 alignment（Wrap 里否则会撑满整行）。

用法::

    python scripts/_tag_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402

from ui.core.tokens import (  # noqa: E402
    FONT_SIZE,
    ICON_SIZE,
    accent_fill,
    accent_on,
    accent_soft,
)
from ui.display.tag import Tag  # noqa: E402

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


def section(title: str) -> None:
    print(f"\n== {title} ==")


def _text(tag: Tag) -> ft.Text:
    """内容行里的文字（有无图标都是最后一个）。"""
    return tag.content.controls[-1]


# ---------------------------------------------------------------------------
section("入参")
by_pos = Tag("main", role="info")
check("首位置字符串落成文字", by_pos.text, "main")
check("未知 role 回落 neutral", Tag("x", role="nope").bgcolor, accent_soft("neutral"))
check("不设 alignment（有它 Wrap 里会占满整行）", by_pos.alignment, None)

# ---------------------------------------------------------------------------
section("文字行盒：居中方案的结构约束")
# 行高 1.0 + 行盒钉成图标档高：字体上伸空间远大于下伸，行高一放大文字就往圆底坠；
# 行盒不钉死的话，文字行盒（11/12）比图标（12/14）矮，带图标的标签会高一截。
check("常规行盒高 = sm 图标（14）", by_pos.content.height, ICON_SIZE["sm"])
check("常规字号 = small（12）", _text(by_pos).size, FONT_SIZE["small"])
check("常规文字行高 = 1.0", _text(by_pos).style.height, 1.0)
check("常规上内边距 1 / 下内边距 3", (by_pos.padding.top, by_pos.padding.bottom), (1, 3))

dense = Tag("3 个待推送", role="warning", dense=True)
check("dense 行盒高 = xs 图标（12）", dense.content.height, ICON_SIZE["xs"])
check("dense 字号 = caption（11）", _text(dense).size, FONT_SIZE["caption"])
check("dense 的上下内边距不变", (dense.padding.top, dense.padding.bottom), (1, 3))

iconed = Tag("main", role="info", icon=ft.Icons.ALT_ROUTE)
check("带图标的与不带图标的同高", iconed.content.height, by_pos.content.height)
check("图标字号档跟 dense 走", iconed.content.controls[0].size, ICON_SIZE["sm"])
dense_icon = Tag("已推送", role="success", icon=ft.Icons.CHECK_CIRCLE, dense=True)
check("dense 图标 12", dense_icon.content.controls[0].size, ICON_SIZE["xs"])

# ---------------------------------------------------------------------------
section("配色与描边")
soft = Tag("main", role="info")
check("淡底取 accent_soft", soft.bgcolor, accent_soft("info"))
check("淡底描边粗细 1", soft.border.top.width, 1)
solid_tag = Tag("已推送", role="success", solid=True, dense=True)
check("实底取 accent_fill", solid_tag.bgcolor, accent_fill("success"))
check("实底无描边", solid_tag.border, None)
check("实底文字走 accent_on", _text(solid_tag).color, accent_on("success"))

# ---------------------------------------------------------------------------
print(f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
      f"  (passed={_passed})")
for f in _fails:
    print("  FAIL", f)
sys.exit(1 if _fails else 0)