"""基于 theme_mode 的配色配置 + 语义色控件的明暗响应（纯逻辑，不需要窗口）。

守住四件事：

1. **配置本体**：``THEME_COLORS`` 以 ``theme_mode``（light / dark）为键，每档
   一份 :class:`ThemeModeColors`，覆盖八个强调角色 × 五个色位（fill / on /
   text / soft / wash），且与既有 ``semantic`` / ``accent_*`` 函数逐值同源；
2. **不串档**：``theme_colors()`` 跟随当前生效模式，非法值退回 light；
3. **控件随 theme_mode 换色**：Tag / Button / ProgressBar / MetricCard /
   StatusBar（``themed`` 节点）与 Tasks / Tool / LogContainer（``@ft.component``
   里用 ``use_theme_colors()``）在浅色与深色档下各自取到对应档的色值；
4. **对比度**：每个语义角色在两档下 —— 文字压自身 12% 淡底 ≥ 4.5、前景压实底
   ≥ 4.5、淡底块本身可辨（文本可读性不回退）。

用法::

    python scripts/_theme_mode_logic.py
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402

from _harness import build  # noqa: E402
from ui.ai.tasks import TaskItem, Tasks  # noqa: E402
from ui.ai.tool import Tool, ToolCall  # noqa: E402
from ui.core.constants import StyleType  # noqa: E402
from ui.core.theme import theme_state  # noqa: E402
from ui.core.tokens import (  # noqa: E402
    ACCENT_ROLES,
    M3_ACCENT,
    SEMANTIC,
    SEMANTIC_ON,
    SEMANTIC_ROLES,
    SEMANTIC_TEXT,
    SEMANTIC_TINT,
    SEMANTIC_WASH,
    THEME_COLORS,
    THEME_MODES,
    accent_fill,
    accent_on,
    accent_soft,
    accent_text,
    accent_wash,
    on_semantic,
    semantic,
    semantic_text,
    theme_colors,
)
from ui.display.log_container import LogContainer  # noqa: E402
from ui.display.tag import Tag  # noqa: E402
from ui.feedback.progress_bar import ProgressBar  # noqa: E402
from ui.input.button import Button  # noqa: E402
from ui.layout.metric_card import MetricCard  # noqa: E402
from ui.navigation.status_bar import DOT, StatusBar  # noqa: E402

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


def walk(node: Any) -> list[Any]:
    """展开控件树里 content / controls 两种子节点。"""
    out: list[Any] = [node]
    for attr in ("content", "controls"):
        value = getattr(node, attr, None)
        if isinstance(value, list):
            for item in value:
                out.extend(walk(item))
        elif value is not None and not isinstance(value, str):
            out.extend(walk(value))
    return out


def find_text(node: Any, value: str) -> ft.Text:
    return next(c for c in walk(node) if isinstance(c, ft.Text) and c.value == value)


# ---------------------------------------------------------------------------
section("配置本体：THEME_COLORS 以 theme_mode 为键")
# ---------------------------------------------------------------------------
check("THEME_MODES 是 light / dark", THEME_MODES, ("light", "dark"))
check("THEME_COLORS 的键与 THEME_MODES 一致", tuple(THEME_COLORS), THEME_MODES)
for mode in THEME_MODES:
    conf = THEME_COLORS[mode]
    check(f"{mode} 档的 mode 字段", conf.mode, mode)
    check(f"{mode} 档覆盖全部八个角色", set(conf.tones) == set(ACCENT_ROLES), True)
    for role in ACCENT_ROLES:
        tone = conf.tone(role)
        check(
            f"{mode}/{role} 的五色齐全（role/fill/on/text/soft/wash）",
            (tone.role, bool(tone.fill), bool(tone.on), bool(tone.text), bool(tone.soft), bool(tone.wash)),
            (role, True, True, True, True, True),
        )
    check(f"{mode} 档未知角色退回 neutral", conf.tone("nope"), conf.tone("neutral"))

section("与既有取色函数逐值同源")
for mode in THEME_MODES:
    conf = THEME_COLORS[mode]
    for role, (fill, on) in M3_ACCENT.items():
        tone = conf.tone(role)
        check(f"{mode}/{role} fill 是 M3 角色", tone.fill, fill)
        check(f"{mode}/{role} on 是 M3 角色", tone.on, on)
        check(f"{mode}/{role} text 与 fill 同角色", tone.text, fill)
        check(f"{mode}/{role} soft 是角色名 + 12%", tone.soft, ft.Colors.with_opacity(SEMANTIC_TINT, fill))
        check(f"{mode}/{role} wash 是角色名 + 8%", tone.wash, ft.Colors.with_opacity(SEMANTIC_WASH, fill))
    for role in SEMANTIC_ROLES:
        tone = conf.tone(role)
        check(f"{mode}/{role} fill 等于 SEMANTIC", tone.fill, SEMANTIC[role][mode])
        check(f"{mode}/{role} on 等于 SEMANTIC_ON", tone.on, SEMANTIC_ON[role][mode])
        check(f"{mode}/{role} text 等于 SEMANTIC_TEXT", tone.text, SEMANTIC_TEXT[role][mode])
        check(f"{mode}/{role} semantic() 走配置", semantic(role, mode), conf.fill(role))
        check(f"{mode}/{role} on_semantic() 走配置", on_semantic(role, mode), conf.on(role))
        check(f"{mode}/{role} semantic_text() 走配置", semantic_text(role, mode), conf.text(role))
    check(f"{mode} accent_* 走配置（text/fill/on/soft/wash）", (
        accent_text("success", mode),
        accent_fill("success", mode),
        accent_on("success", mode),
        accent_soft("success", mode),
        accent_wash("success", mode),
    ), (
        conf.text("success"),
        conf.fill("success"),
        conf.on("success"),
        conf.soft("success"),
        conf.wash("success"),
    ))
check("未知角色 accent_fill 退回 neutral", accent_fill("nope", "dark"), THEME_COLORS["dark"].fill("neutral"))

section("取值：缓存、跟随当前模式、非法模式兜底")
check("明暗两档各自只有一份配置（缓存命中）", theme_colors("light") is THEME_COLORS["light"], True)
check("theme_colors('dark') 返回深色档", theme_colors("dark") is THEME_COLORS["dark"], True)
check("非法模式退回 light", theme_colors("rainbow") is THEME_COLORS["light"], True)
theme_state().mode = "dark"
theme_state().platform_brightness = "dark"
check("theme_colors() 跟随当前 mode_name（dark）", theme_colors().mode, "dark")
theme_state().mode = "system"
check("system 跟随系统亮度（dark）", theme_colors().mode, "dark")
theme_state().platform_brightness = "light"
check("system 跟随系统亮度（light）", theme_colors().mode, "light")

# ---------------------------------------------------------------------------
section("控件随 theme_mode 换色（浅色 vs 深色两档）")
# ---------------------------------------------------------------------------
light, dark = THEME_COLORS["light"], THEME_COLORS["dark"]


def in_mode(mode: str, factory: Callable[[], Any]) -> Any:
    theme_state().mode = mode
    return build(factory)


try:
    # --- Tag（themed 节点）--------------------------------------------------
    tag_light = in_mode("light", lambda: Tag("main", role="info"))
    tag_dark = in_mode("dark", lambda: Tag("main", role="info"))
    check("Tag 返回随主题重绘的组件节点", isinstance(Tag("x"), ft.Component), True)
    check("Tag 浅色淡底取浅色档 soft", tag_light.bgcolor, light.soft("info"))
    check("Tag 深色淡底取深色档 soft", tag_dark.bgcolor, dark.soft("info"))
    check("Tag 深色文字取深色档 text", find_text(tag_dark, "main").color, dark.text("info"))
    check("Tag 深色与浅色不同色", tag_dark.bgcolor != tag_light.bgcolor, True)

    # --- Button（themed 节点 → ft.Button）-----------------------------------
    btn_light = in_mode("light", lambda: Button("保存", style_type=StyleType.SUCCESS))
    btn_dark = in_mode("dark", lambda: Button("保存", style_type=StyleType.SUCCESS))
    check("Button 浅色实底取浅色档 fill", btn_light.style.bgcolor[ft.ControlState.DEFAULT], light.fill("success"))
    check("Button 深色实底取深色档 fill", btn_dark.style.bgcolor[ft.ControlState.DEFAULT], dark.fill("success"))
    check("Button 深色前景取深色档 on", btn_dark.style.color[ft.ControlState.DEFAULT], dark.on("success"))

    # --- ProgressBar（themed 节点 → ft.ProgressBar）-------------------------
    pb_light = in_mode("light", lambda: ProgressBar(progress=86, role="warning"))
    pb_dark = in_mode("dark", lambda: ProgressBar(progress=86, role="warning"))
    check("ProgressBar 浅色前景取浅色档 text", pb_light.color, light.text("warning"))
    check("ProgressBar 深色前景取深色档 text", pb_dark.color, dark.text("warning"))
    check("ProgressBar 轨道是同色 15%", pb_dark.bgcolor, ft.Colors.with_opacity(0.15, dark.text("warning")))
    explicit = in_mode("dark", lambda: ProgressBar(progress=50, color="#1F6FEB", role="warning"))
    check("ProgressBar 显式 color 优先于 role", explicit.color, "#1F6FEB")
    plain_bar = in_mode("dark", lambda: ProgressBar(progress=50))
    check("ProgressBar 未给色时不覆盖主题默认色", plain_bar.color, None)

    # --- MetricCard（themed 节点 → ft.Container，带 col）---------------------
    card_light = in_mode("light", lambda: MetricCard(label="新增行", value="+24", role="success", hint="+12%", col={"xs": 6, "md": 3}))
    card_dark = in_mode("dark", lambda: MetricCard(label="新增行", value="+24", role="success", hint="+12%", col={"xs": 6, "md": 3}))
    chip_light = card_light.content.controls[0].controls[0]
    chip_dark = card_dark.content.controls[0].controls[0]
    check("MetricCard 保留 ResponsiveRow 的 col", card_dark.col, {"xs": 6, "md": 3})
    check("MetricCard 浅色图标块底取浅色档 soft", chip_light.bgcolor, light.soft("success"))
    check("MetricCard 深色图标块底取深色档 soft", chip_dark.bgcolor, dark.soft("success"))
    check("MetricCard 深色图标色取深色档 text", chip_dark.content.color, dark.text("success"))
    hint_dark = card_dark.content.controls[0].controls[1].content
    check("MetricCard 深色 hint 取深色档 text", hint_dark.color, dark.text("success"))

    # --- StatusBar（themed 节点 → ft.Container）-----------------------------
    bar_light = in_mode("light", lambda: StatusBar(summary="就绪", status="完成", tone="success"))
    bar_dark = in_mode("dark", lambda: StatusBar(summary="就绪", status="完成", tone="success"))
    dot_light = next(c for c in walk(bar_light) if isinstance(c, ft.Container) and c.width == DOT)
    dot_dark = next(c for c in walk(bar_dark) if isinstance(c, ft.Container) and c.width == DOT)
    check("StatusBar 浅色状态点取浅色档 fill", dot_light.bgcolor, light.fill("success"))
    check("StatusBar 深色状态点取深色档 fill", dot_dark.bgcolor, dark.fill("success"))
    bar_bad = in_mode("dark", lambda: StatusBar(summary="x", tone="nope"))
    dot_bad = next(c for c in walk(bar_bad) if isinstance(c, ft.Container) and c.width == DOT)
    check("StatusBar 未知 tone 退回 neutral", dot_bad.bgcolor, dark.fill("neutral"))

    # --- Tasks（@ft.component 内 use_theme_colors）--------------------------
    error_task = TaskItem("t", "失败任务", status="error", detail="出错了")
    tasks_light = in_mode("light", lambda: Tasks([error_task]))
    tasks_dark = in_mode("dark", lambda: Tasks([error_task]))
    check("Tasks 浅色错误说明取浅色档 text", find_text(tasks_light, "出错了").color, light.text("danger"))
    check("Tasks 深色错误说明取深色档 text", find_text(tasks_dark, "出错了").color, dark.text("danger"))

    # --- Tool（@ft.component 内 use_theme_colors）---------------------------
    bad_call = ToolCall("api_call", "error", error="连接失败")
    tool_light = in_mode("light", lambda: Tool(bad_call))
    tool_dark = in_mode("dark", lambda: Tool(bad_call))
    check("Tool 浅色错误块文字取浅色档 text", find_text(tool_light, "连接失败").color, light.text("danger"))
    check("Tool 深色错误块文字取深色档 text", find_text(tool_dark, "连接失败").color, dark.text("danger"))
    err_block_dark = next(c for c in walk(tool_dark) if isinstance(c, ft.Container) and c.bgcolor == dark.wash("danger"))
    check("Tool 深色错误块底取深色档 wash", bool(err_block_dark), True)

    # --- LogContainer（ui() 里 use_theme_colors）----------------------------
    logs = LogContainer(logs=["10:12:09  ERROR  回调签名不匹配"])
    log_light = in_mode("light", logs.ui)
    log_dark = in_mode("dark", logs.ui)
    check("LogContainer 浅色 ERROR 行取浅色档 text", find_text(log_light, logs.logs[0]).color, light.text("danger"))
    check("LogContainer 深色 ERROR 行取深色档 text", find_text(log_dark, logs.logs[0]).color, dark.text("danger"))
finally:
    theme_state().mode = "system"
    theme_state().platform_brightness = "light"

# ---------------------------------------------------------------------------
section("对比度：两档下文字压淡底 / 前景压实底都 ≥ 4.5（WCAG AA）")
# ---------------------------------------------------------------------------
from ui.core import color  # noqa: E402
from ui.core import palette as pl  # noqa: E402


def _tint(fg: str, bg: str, alpha: float) -> str:
    fr, fg_, fb = color.parse(fg)
    br, bg_, bb = color.parse(bg)
    return color.to_hex(
        (
            fr * alpha + br * (1 - alpha),
            fg_ * alpha + bg_ * (1 - alpha),
            fb * alpha + bb * (1 - alpha),
        )
    )


for mode in THEME_MODES:
    surface = pl.build_scheme("#1F6FEB", mode)["surface"]
    for role in SEMANTIC_ROLES:
        tone = THEME_COLORS[mode].tone(role)
        check(
            f"{mode}/{role} 文字压自身 12% 淡底 ≥ 4.5",
            round(color.contrast(str(tone.text), _tint(str(tone.text), surface, SEMANTIC_TINT)), 2) >= 4.5,
            True,
        )
        check(
            f"{mode}/{role} 前景压实底 ≥ 4.5",
            round(color.contrast(str(tone.on), str(tone.fill)), 2) >= 4.5,
            True,
        )
        check(
            f"{mode}/{role} 文字压页面表面 ≥ 4.5",
            round(color.contrast(str(tone.text), surface), 2) >= 4.5,
            True,
        )
        check(
            f"{mode}/{role} 实底压页面表面 ≥ 4.5",
            round(color.contrast(str(tone.fill), surface), 2) >= 4.5,
            True,
        )

# ---------------------------------------------------------------------------
print(
    f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
    f"  (passed={_passed})"
)
for failure in _fails:
    print("  -", failure)
sys.exit(1 if _fails else 0)
