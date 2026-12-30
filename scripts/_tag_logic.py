"""Tag 纯逻辑单测（不需要窗口）。

覆盖：首位置字符串入参、未知 role 回落、内容行与文字行盒的高度约定
（图标档高 + 行高 1.0，保证字形居中且带不带图标同高）、上下不对称内边距、
淡底/实底配色与描边、不设 alignment（Wrap 里否则会撑满整行），以及
**基于 theme_mode 的配色**：浅 / 深两档各取各的色，切档后语义淡底上的文字
仍保持 WCAG AA 对比度（深色模式不会出现深墨压深底）。

用法::

    python scripts/_tag_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402

from _harness import build  # noqa: E402
from ui.core import palette  # noqa: E402
from ui.core.theme import theme_state  # noqa: E402
from ui.core.tokens import (  # noqa: E402
    FONT_SIZE,
    ICON_SIZE,
    SEMANTIC_TINT,
    THEME_COLORS,
    theme_colors,
)
from ui.display.tag import EDGE, Tag  # noqa: E402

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


def _render(**kwargs: object) -> ft.Container:
    """把 Tag（随主题重绘的组件节点）渲染成实际容器控件。"""
    return build(lambda: Tag(**kwargs))


def _text(tag: ft.Container) -> ft.Text:
    """内容行里的文字（有无图标都是最后一个）。"""
    return tag.content.controls[-1]


# --- 对比度工具（WCAG 2.1 相对亮度） ------------------------------------------
def _lin(c: float) -> float:
    c = c / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _rgb(hex_color: str) -> tuple[int, int, int]:
    return tuple(int(hex_color[i : i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def _lum(rgb: tuple[int, int, int]) -> float:
    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def _contrast(a: str, b: tuple[int, int, int]) -> float:
    la, lb = _lum(_rgb(a)), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _blend(fg: str, bg: str, alpha: float) -> tuple[int, int, int]:
    """把 fg 以 alpha 叠在 bg 上，得到合成后的 RGB（模拟 12% 淡底）。"""
    fr, fg_, fb = _rgb(fg)
    br, bg_, bb = _rgb(bg)
    return (
        round(fr * alpha + br * (1 - alpha)),
        round(fg_ * alpha + bg_ * (1 - alpha)),
        round(fb * alpha + bb * (1 - alpha)),
    )


light = THEME_COLORS["light"]
dark = THEME_COLORS["dark"]
theme_state().mode = "light"

# ---------------------------------------------------------------------------
section("入参")
by_pos = _render(text="main", role="info")
check("首位置字符串落成文字", by_pos.content.controls[-1].value, "main")
check("未知 role 回落 neutral", _render(text="x", role="nope").bgcolor, light.soft("neutral"))
check("不设 alignment（有它 Wrap 里会占满整行）", by_pos.alignment, None)

# ---------------------------------------------------------------------------
section("文字行盒：居中方案的结构约束")
# 行高 1.0 + 行盒钉成图标档高：字体上伸空间远大于下伸，行高一放大文字就往圆底坠；
# 行盒不钉死的话，文字行盒（11/12）比图标（12/14）矮，带图标的标签会高一截。
check("常规行盒高 = sm 图标（14）", by_pos.content.height, ICON_SIZE["sm"])
check("常规字号 = small（12）", _text(by_pos).size, FONT_SIZE["small"])
check("常规文字行高 = 1.0", _text(by_pos).style.height, 1.0)
check("常规上内边距 1 / 下内边距 3", (by_pos.padding.top, by_pos.padding.bottom), (1, 3))

dense = _render(text="3 个待推送", role="warning", dense=True)
check("dense 行盒高 = xs 图标（12）", dense.content.height, ICON_SIZE["xs"])
check("dense 字号 = caption（11）", _text(dense).size, FONT_SIZE["caption"])
check("dense 的上下内边距不变", (dense.padding.top, dense.padding.bottom), (1, 3))

iconed = _render(text="main", role="info", icon=ft.Icons.ALT_ROUTE)
check("带图标的与不带图标的同高", iconed.content.height, by_pos.content.height)
check("图标字号档跟 dense 走", iconed.content.controls[0].size, ICON_SIZE["sm"])
dense_icon = _render(text="已推送", role="success", icon=ft.Icons.CHECK_CIRCLE, dense=True)
check("dense 图标 12", dense_icon.content.controls[0].size, ICON_SIZE["xs"])

# ---------------------------------------------------------------------------
section("配色与描边（浅色档）")
soft = _render(text="main", role="info")
check("淡底取当前档的 soft", soft.bgcolor, light.soft("info"))
check("淡底描边粗细 1", soft.border.top.width, 1)
check(
    "描边取同色 16%",
    soft.border.top.color,
    ft.Colors.with_opacity(EDGE, light.text("info")),
)
check("文字色取当前档的 text", _text(soft).color, light.text("info"))
solid_tag = _render(text="已推送", role="success", solid=True, dense=True)
check("实底取当前档的 fill", solid_tag.bgcolor, light.fill("success"))
check("实底无描边", solid_tag.border, None)
check("实底文字走当前档的 on", _text(solid_tag).color, light.on("success"))

# ---------------------------------------------------------------------------
section("深色模式：按 theme_mode 换档，对比度不降")
theme_state().mode = "dark"
dark_soft = _render(text="main", role="info")
dark_solid = _render(text="已推送", role="success", solid=True, dense=True)
check("切到深色后淡底换成深色档的 soft", dark_soft.bgcolor, dark.soft("info"))
check("深色淡底与浅色不同（不是串档）", dark_soft.bgcolor != soft.bgcolor, True)
check("深色文字取深色档的 text", _text(dark_soft).color, dark.text("info"))
check("深色实底取深色档的 fill", dark_solid.bgcolor, dark.fill("success"))
check("深色实底前景取深色档的 on", _text(dark_solid).color, dark.on("success"))

for mode_name, colors in (("light", light), ("dark", dark)):
    surface = palette.build_scheme("#1F6FEB", mode_name)["surface"]
    for role in ("success", "warning", "danger", "info", "neutral"):
        text_hex = str(colors.text(role))
        bg_blend = _blend(text_hex, surface, SEMANTIC_TINT)
        ratio = _contrast(text_hex, bg_blend)
        check(
            f"{mode_name}/{role} 淡底上的文字对比度 >= 4.5",
            round(ratio, 2) >= 4.5,
            True,
        )
        fill_hex = str(colors.fill(role))
        check(
            f"{mode_name}/{role} 实底上的前景对比度 >= 4.5",
            round(_contrast(str(colors.on(role)), _rgb(fill_hex)), 2) >= 4.5,
            True,
        )

theme_state().mode = "system"
theme_state().platform_brightness = "light"

# ---------------------------------------------------------------------------
print(f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
      f"  (passed={_passed})")
for f in _fails:
    print("  FAIL", f)
sys.exit(1 if _fails else 0)
