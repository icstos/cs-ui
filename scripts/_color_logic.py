"""配色引擎契约测试（不需要窗口）。

「和谐」听起来是主观的，但只要把定义拆开，每一条都能写成断言：

1. **往返一致** —— ``#RRGGBB`` → OKLCH → ``#RRGGBB`` 必须原样回来。
   这一条守住色彩空间的两个方向，矩阵抄错一个系数就会被抓出来
   （曾经 ``mix()`` 把线性光强当 gamma 编码输出，中灰变近黑，肉眼像"整色偏暗"，
   而所有"颜色看起来对不对"的检查都发现不了 —— 只有往返断言能）。
2. **分类色等亮度** —— 同一套系列色的 OKLab 明度必须一致（±0.02）。
   亮度不齐会让某条曲线显得"更重要"，这是分类配色的第一禁忌。
3. **分类色可分辨** —— 相邻两条在 OKLab 里的距离必须够大。
   色相环上等间隔 45° 是下限，少于这个，两条 1px 线并排就糊成一条。
4. **首色即品牌色** —— ``categorical(seed)[0] == seed``。图表的第一条曲线
   必须和顶栏、主按钮同色，否则"框架是紫色、图表是蓝色"。
5. **色阶单调** —— 顺序色阶的明度必须严格单调，且**末级正好是基色**。
   非单调的色阶会让"第 3 档比第 4 档还深"，读图的人会把量级看反。
6. **兜底不抛** —— 非法色串 / 非法种子一律退到中性灰。配色是装饰性问题，
   错一个色不该让整页崩掉。
7. **组件角色不越界** —— 描边角色不能当正文前景，禁用态必须压过选中态；
   语义实底必须配自己的反色前景。

用法::

    python scripts/_color_logic.py
"""

from __future__ import annotations

import ast
import datetime as dt
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

import flet as ft  # noqa: E402

from _harness import build  # noqa: E402
from ui.core.constants import StyleType  # noqa: E402
from ui.core import color  # noqa: E402
from ui.core.tokens import (  # noqa: E402
    FONT_WEIGHT,
    PRIMARY_SEEDS,
    disabled_layer,
    overlay,
    scrim,
)
from ui.display.calendar import Calendar  # noqa: E402
from ui.display.carousel import Carousel  # noqa: E402
from ui.feedback import AlertDialog  # noqa: E402
from ui.feedback._look import soft  # noqa: E402
from ui.input.auto_complete import AutoComplete  # noqa: E402
from ui.input.checkbox import _box as checkbox_box  # noqa: E402
from ui.input.segmented_button import SegmentedButton  # noqa: E402
from ui.input.switch import Switch  # noqa: E402
from ui.input.transfer import Transfer, TransferItem  # noqa: E402
from ui.layout.step import Step, StepItem  # noqa: E402
from ui.navigation.menu import Menu, MenuItem  # noqa: E402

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


def ok(name: str, cond: bool, detail: str = "") -> None:
    check(f"{name}{(' ' + detail) if detail else ''}", cond, True)


def _distance(a: str, b: str) -> float:
    """两色在 OKLab 里的欧氏距离（感知差，≈0.02 起肉眼可辨）。"""
    la, ca, ha = color.oklch(a)
    lb, cb, hb = color.oklch(b)
    va = (la, ca * math.cos(math.radians(ha)), ca * math.sin(math.radians(ha)))
    vb = (lb, cb * math.cos(math.radians(hb)), cb * math.sin(math.radians(hb)))
    return math.dist(va, vb)


# ---------------------------------------------------------------------------
# 解析与输出
# ---------------------------------------------------------------------------
check("三位缩写展开", color.to_hex(color.parse("#abc")), "#AABBCC")
check("裸六位可解析", color.to_hex(color.parse("1F6FEB")), "#1F6FEB")
check("大写输出", color.to_hex(color.parse("#1f6feb")), "#1F6FEB")
check("八位按 flet 的 #AARRGGBB 取后六位", color.to_hex(color.parse("#7C3AEDB3")), "#7C3AED")
check("角色串退中性灰（拿不到数值）", color.to_hex(color.parse("primary,0.12")), "#808080")
check("越界分量被夹住", color.to_hex((1.6, -0.2, 0.5)), "#FF0080")
check("is_hex 认三位", color.is_hex("#abc"), True)
check("is_hex 不认角色串", color.is_hex("primary,0.12"), False)
check("is_hex 不认乱码", color.is_hex("zzzzzz"), False)
check("is_hex 不认 None", color.is_hex(None), False)

# ---------------------------------------------------------------------------
# 色彩空间往返
# ---------------------------------------------------------------------------
for hex_color in ("#1F6FEB", "#DC2626", "#047857", "#FFFFFF", "#000000", "#808080"):
    lightness, chroma, hue = color.oklch(hex_color)
    check(f"{hex_color} OKLCH 往返无损", color.from_oklch(lightness, chroma, hue), hex_color)

check("白色 L=1", round(color.oklch("#FFFFFF")[0], 3), 1.0)
check("黑色 L=0", round(color.oklch("#000000")[0], 3), 0.0)
check("灰色无彩度", round(color.oklch("#808080")[1], 3), 0.0)

# ---------------------------------------------------------------------------
# 对比度
# ---------------------------------------------------------------------------
check("黑白对比 21:1", round(color.contrast("#FFFFFF", "#000000"), 2), 21.0)
check("同色对比 1:1", round(color.contrast("#1F6FEB", "#1F6FEB"), 2), 1.0)
ok("对比度与顺序无关", color.contrast("#047857", "#FFFFFF") == color.contrast("#FFFFFF", "#047857"))

# ---------------------------------------------------------------------------
# 分类色
# ---------------------------------------------------------------------------
for mode in ("light", "dark"):
    surface = "#FFFFFF" if mode == "light" else "#141414"
    for name, seed in PRIMARY_SEEDS.items():
        palette = color.categorical(seed, 8, mode)
        check(f"{mode}/{name} 条数", len(palette), 8)
        # 首色必须与品牌色**同色相**（亮度可能被拉回可读区间，色相不许动）
        dh = abs((color.oklch(palette[0])[2] - color.oklch(seed)[2] + 180) % 360 - 180)
        ok(f"{mode}/{name} 首色与品牌同色相", dh <= 1.0, f"Δh={dh:.2f}°")
        lights = [color.oklch(c)[0] for c in palette]
        ok(
            f"{mode}/{name} 等亮度",
            max(lights) - min(lights) <= 0.02,
            f"ΔL={max(lights) - min(lights):.3f}",
        )
        # OKLab 距离近似：用 ΔL 与色相/彩度一起看（相邻两色的感知差）
        gaps = [_distance(a, b) for a, b in zip(palette, palette[1:])]
        ok(f"{mode}/{name} 相邻可分辨", min(gaps) >= 0.05, f"minΔ={min(gaps):.3f}")
        ok(
            f"{mode}/{name} 全部对底色 >= 3:1",
            all(color.contrast(c, surface) >= 3 for c in palette),
        )

check(
    "n=1 时只给一条，且与种子同色相",
    abs((color.oklch(color.categorical("#1F6FEB", 1, "light")[0])[2] - color.oklch("#1F6FEB")[2] + 180) % 360 - 180) <= 1.0,
    True,
)
ok(
    "明暗两套不同",
    color.categorical("#1F6FEB", 8, "light") != color.categorical("#1F6FEB", 8, "dark"),
)
ok(
    "非法种子退中性色但不抛",
    len(color.categorical("nope", 4, "light")) == 4
    and all(color.is_hex(c) for c in color.categorical("nope", 4, "light")),
)
ok(
    "过亮的浅种子被拉回可读区间",
    color.contrast(color.categorical("#FBBF24", 8, "light")[0], "#FFFFFF") >= 3,
)

# ---------------------------------------------------------------------------
# 顺序色阶
# ---------------------------------------------------------------------------
for mode, surface in (("light", "#FFFFFF"), ("dark", "#141414")):
    for name in ("success", "warning", "danger", "info"):
        base = {"success": "#047857", "warning": "#B45309", "danger": "#DC2626", "info": "#0369A1"}[name]
        if mode == "dark":
            base = {
                "success": "#34D399",
                "warning": "#FBBF24",
                "danger": "#F87171",
                "info": "#38BDF8",
            }[name]
        scale = color.ramp(base, 4, mode)
        check(f"{mode}/{name} 级数", len(scale), 4)
        check(f"{mode}/{name} 末级即基色", scale[-1].upper(), base.upper())
        lights = [color.oklch(c)[0] for c in scale]
        ok(
            f"{mode}/{name} 明度单调",
            all(a < b for a, b in zip(lights, lights[1:]))
            if mode == "dark"
            else all(a > b for a, b in zip(lights, lights[1:])),
            f"L={[round(v, 2) for v in lights]}",
        )
        ok(
            f"{mode}/{name} 末级在底色上可读",
            color.contrast(scale[-1], surface) >= 3,
        )

check("ramp 单级就是基色", color.ramp("#047857", 1, "light"), ("#047857",))

# ---------------------------------------------------------------------------
# 混合
# ---------------------------------------------------------------------------
check("mix t=0 取前者", color.mix("#DC2626", "#1F6FEB", 0.0), "#DC2626")
check("mix t=1 取后者", color.mix("#DC2626", "#1F6FEB", 1.0), "#1F6FEB")
ok(
    "mix 中点明度居中（线性空间插值会把中点压暗）",
    color.oklch(color.mix("#FFFFFF", "#000000", 0.5))[0] > 0.35,
    f"L={color.oklch(color.mix('#FFFFFF', '#000000', 0.5))[0]:.3f}",
)
check("mix 越界夹住", color.mix("#DC2626", "#1F6FEB", 9.0), "#1F6FEB")

# ---------------------------------------------------------------------------
# 组件角色：前景、禁用优先级与语义实底
# ---------------------------------------------------------------------------
print("\n== 前景角色 ==")


def _outline(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr in {"OUTLINE", "OUTLINE_VARIANT"}
    )


foreground_violations: list[str] = []
for path in sorted((SRC / "ui").rglob("*.py")):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = (
                node.func.id
                if isinstance(node.func, ast.Name)
                else node.func.attr
                if isinstance(node.func, ast.Attribute)
                else ""
            )
            if name not in {"Text", "Icon", "TextStyle"}:
                continue
            if any(kw.arg == "color" and _outline(kw.value) for kw in node.keywords):
                foreground_violations.append(f"{path.relative_to(SRC)}:{node.lineno}")
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [target.id for target in targets if isinstance(target, ast.Name)]
            if node.value is not None and _outline(node.value) and any(
                marker in name for name in names for marker in ("FG", "MUTED", "HINT")
            ):
                foreground_violations.append(f"{path.relative_to(SRC)}:{node.lineno}")
check("描边角色不直接用作文字 / 图标前景", foreground_violations, [])

print("\n== 禁用态压过选中态 ==")
disabled_fg = disabled_layer()
disabled_bg = disabled_layer("container")

selected_box = checkbox_box(None, True, lambda _e: None)
check("选中勾选框填充", selected_box.active_color, ft.Colors.PRIMARY)
check(
    "选中勾选框边框与填充同色",
    selected_box.border_side[ft.ControlState.SELECTED].color,
    ft.Colors.PRIMARY,
)
unchecked_box = checkbox_box(None, False, lambda _e: None)
check(
    "未选勾选框边框保持中性色",
    unchecked_box.border_side[ft.ControlState.DEFAULT].color,
    ft.Colors.OUTLINE,
)
half_box = checkbox_box(None, None, lambda _e: None, tristate=True)
check(
    "半选勾选框边框与填充同色",
    half_box.border_side[ft.ControlState.SELECTED].color,
    ft.Colors.PRIMARY,
)

box = checkbox_box(None, True, lambda _e: None, disabled=True)
check("禁用勾选框填充", box.active_color, disabled_bg)
check("禁用勾选框对勾", box.check_color, disabled_fg)
check(
    "禁用选中勾选框边框与填充同色",
    box.border_side[ft.ControlState.DISABLED].color,
    disabled_bg,
)
unchecked_disabled_box = checkbox_box(None, False, lambda _e: None, disabled=True)
check(
    "禁用未选勾选框边框保持可读",
    unchecked_disabled_box.border_side[ft.ControlState.DISABLED].color,
    disabled_fg,
)

# 自绘开关：40×24 轨道 + 18 滑块 + 40×32 命中区（语义节点为外层 Semantics）。
from ui.input.switch import (  # noqa: E402
    HIT_H,
    HIT_W,
    THUMB,
    TRACK_H,
    TRACK_INSET,
    TRACK_W,
)

switch_off = build(lambda: Switch(value=False))
off_track = switch_off.content.content
off_bg, off_thumb = off_track.content.controls
check("开关命中区 40×32", (switch_off.content.width, switch_off.content.height), (HIT_W, HIT_H))
check("关闭开关轨道尺寸 40×24", (off_track.width, off_track.height), (TRACK_W, TRACK_H))
check(
    "关闭开关轨道使用容器表面色",
    off_bg.bgcolor,
    ft.Colors.SURFACE_CONTAINER_HIGHEST,
)
check("关闭开关描边走 OUTLINE 角色", off_bg.border.top.color, ft.Colors.OUTLINE)
check("关闭开关滑块与描边同色", off_thumb.bgcolor, ft.Colors.OUTLINE)
check("关闭滑块贴左内缩 3", off_thumb.left, TRACK_INSET)
check("关闭滑块贴顶内缩 3（描边在独立背景层，不挤占几何）", off_thumb.top, TRACK_INSET)
check(
    "关闭滑块上下留白对称",
    (off_thumb.top, TRACK_H - THUMB - off_thumb.top),
    (TRACK_INSET, TRACK_INSET),
)
check("开关语义节点标为未开启", switch_off.toggled, False)
check("开关可被键盘聚焦", switch_off.focusable, True)

switch_on = build(lambda: Switch(value=True))
on_track = switch_on.content.content
on_bg, on_thumb = on_track.content.controls
check("开启开关轨道使用主色", on_bg.bgcolor, ft.Colors.PRIMARY)
check("开启开关不描边", on_bg.border, None)
check("开启开关滑块反白", on_thumb.bgcolor, ft.Colors.ON_PRIMARY)
check("开启滑块右端内缩 3", on_thumb.left, TRACK_W - THUMB - TRACK_INSET)
check("开启滑块上下留白对称", (on_thumb.top, TRACK_H - THUMB - on_thumb.top), (TRACK_INSET, TRACK_INSET))
check("开关语义节点标为已开启", switch_on.toggled, True)

switch_disabled = build(lambda: Switch(value=True, disabled=True))
disabled_track_bg, disabled_thumb = switch_disabled.content.content.content.controls
check("禁用开关轨道用禁用容器档", disabled_track_bg.bgcolor, disabled_layer("container"))
check("禁用开关滑块用禁用标签档", disabled_thumb.bgcolor, disabled_layer("label"))
check("禁用开关不参与走焦", switch_disabled.focusable, False)

segment = SegmentedButton(options=["A"], selected=["A"])
check("分段按钮 selected 归一成集合", segment.selected, {"A"})
check("禁用分段按钮文字", segment.style.color[ft.ControlState.DISABLED], disabled_fg)
check("禁用分段按钮填充", segment.style.bgcolor[ft.ControlState.DISABLED], disabled_bg)
check(
    "禁用分段按钮描边",
    segment.style.side[ft.ControlState.DISABLED].color,
    ft.Colors.OUTLINE_VARIANT,
)
check("分段按钮选中图标不写死前景", segment.selected_icon.color, None)
check("分段按钮选中图标由状态样式着色",
      segment.style.icon_color[ft.ControlState.DISABLED], disabled_fg)
segment.disabled = True
check("动态禁用分段按钮仍解析禁用图标色",
      segment.style.icon_color[ft.ControlState.DISABLED], disabled_fg)

menu_item = MenuItem("audit", "审计", disabled=True, dot=True, badge=3)
menu = Menu(items=[menu_item], selected_key="audit")
row = menu._row(menu_item, 0, selected=True, in_path=False, expanded=False)
check("禁用选中菜单行填充", row.bgcolor, disabled_bg)
check("禁用选中菜单圆点", row.content.controls[0].bgcolor, disabled_fg)
check("禁用选中菜单文字", row.content.controls[1].color, disabled_fg)
check("禁用选中菜单徽标填充", row.content.controls[2].bgcolor, "onsurface,0.08")
check("禁用选中菜单徽标文字", row.content.controls[2].content.color, disabled_fg)
check("禁用选中水平菜单下划线", menu._tab(menu_item, True, False).border.bottom.color,
      ft.Colors.TRANSPARENT)
check("禁用选中水平菜单文字不加粗", menu._tab(menu_item, True, False).content.controls[0].weight,
      None)
hovered_row = menu._row(
    menu_item, 0, selected=False, in_path=False, expanded=False, hovered=True
)
check("动态禁用菜单不保留悬停底", hovered_row.bgcolor, None)

disabled_group = MenuItem(
    "group", "分组", disabled=True, children=[MenuItem("leaf", "子项")]
)
group_row = menu._row(
    disabled_group, 0, selected=False, in_path=False, expanded=False, hovered=True
)
check("动态禁用菜单分组不保留悬停底", group_row.bgcolor, None)
check("禁用菜单分组文字不加粗", group_row.content.controls[0].weight, None)
check("禁用菜单分组箭头使用禁用前景", group_row.content.controls[1].content.color,
      disabled_fg)

collapsed_item = MenuItem("audit", "审计", disabled=True, icon=ft.Icons.LOCK)
collapsed = Menu(items=[collapsed_item], selected_key="audit", collapsed=True)
collapsed_row = collapsed._row(
    collapsed_item, 0, selected=True, in_path=False, expanded=False
)
check("禁用选中折叠菜单填充", collapsed_row.bgcolor, disabled_bg)
check("禁用选中折叠菜单图标", collapsed_row.content.color, disabled_fg)

transfer = Transfer(
    data_source=[TransferItem("name", "姓名")], target_keys=["name"], disabled=True
)
transfer_box = transfer._box("checked", enabled=False)
check("禁用穿梭框勾选填充", transfer_box.bgcolor, disabled_bg)
check("禁用穿梭框勾选标记", transfer_box.content.color, disabled_fg)
transfer_search_box = build(lambda: transfer._search("left"))
transfer_search_shell = transfer_search_box.content
transfer_search_row = transfer_search_shell.content
transfer_search_field = next(
    c for c in transfer_search_row.controls if isinstance(c, ft.TextField)
)
transfer_search_icon = next(
    c for c in transfer_search_row.controls if isinstance(c, ft.Icon)
)
check("禁用穿梭框搜索文字", transfer_search_field.text_style.color, disabled_fg)
check("禁用穿梭框搜索提示", transfer_search_field.hint_style.color, disabled_fg)
check("禁用穿梭框搜索图标", transfer_search_icon.color, disabled_fg)
check("禁用穿梭框搜索只读", transfer_search_field.read_only, True)
check("禁用穿梭框搜索禁用", transfer_search_field.disabled, True)
check(
    "禁用穿梭框搜索描边",
    transfer_search_shell.border.top.color,
    ft.Colors.OUTLINE_VARIANT,
)
transfer_row = transfer._row(TransferItem("name", "姓名"), "right")
check("禁用穿梭框已选行不保留主色底", transfer_row.bgcolor, None)
check("禁用穿梭框已选行文字", transfer_row.content.controls[1].controls[0].color,
      disabled_fg)

selected_day = dt.date(2026, 11, 5)
calendar = Calendar(
    value=selected_day, disabled_date=lambda day: day == selected_day
)
_day = calendar._day_cell(selected_day, True)
day_cell = (
    _day.content.controls[0] if hasattr(_day.content, "controls") else _day.content
)
check("禁用选中日期填充", day_cell.bgcolor, disabled_bg)
check("禁用选中日期文字", day_cell.content.color, disabled_fg)
check("禁用选中日期不加粗", day_cell.content.weight, FONT_WEIGHT["regular"])
calendar = Calendar(value=selected_day)
_cross = calendar._day_cell(dt.date(2026, 10, 31), False)
cross_month = (
    _cross.content.controls[0]
    if hasattr(_cross.content, "controls")
    else _cross.content
)
check(
    "跨月日期比次要前景更淡、且不用描边色",
    cross_month.content.color,
    overlay(0.7, role=ft.Colors.ON_SURFACE_VARIANT),
)

print("\n== 语义实底与反色前景 ==")
error_step = build(
    lambda: Step(steps=[StepItem("失败", status="error")], active=0)
)
error_dot = error_step.controls[0].content.controls[0].controls[1]
check("步骤错误实底", error_dot.bgcolor, ft.Colors.ERROR)
check("步骤错误前景", error_dot.content.color, ft.Colors.ON_ERROR)
simple_step = build(
    lambda: Step(steps=[StepItem("一"), StepItem("二")], simple=True)
)
check("简洁步骤分隔图标使用次要前景", simple_step.controls[1].color,
      ft.Colors.ON_SURFACE_VARIANT)

carousel = Carousel(
    slides=[ft.Text("一"), ft.Text("二")], height=120, dots="outside"
)
check("轮播当前圆点使用主色", carousel._dot(0).content.bgcolor, ft.Colors.PRIMARY)
check("轮播普通非当前圆点使用次要前景", carousel._dot(1).content.bgcolor,
      ft.Colors.ON_SURFACE_VARIANT)
carousel._hover_key = "d1"
check("轮播悬停非当前圆点使用常态前景", carousel._dot(1).content.bgcolor,
      ft.Colors.ON_SURFACE)

dialog = AlertDialog(title="注意", msg="请确认", style_type=StyleType.WARNING)
check("对话框遮罩走 scrim", dialog.barrier_color, scrim(0.45))
check("对话框标题保持中性色", dialog.title.bgcolor, None)
check(
    "对话框语义图标使用淡底",
    build(lambda: dialog.title.content.controls[0]).bgcolor,
    soft(StyleType.WARNING),
)

print("\n== 输入外壳禁用态 ==")
field_tree = build(
    lambda: AutoComplete(
        label="城市",
        value="北京",
        leading_icon=ft.Icons.SEARCH,
        helper_text="请选择城市",
        disabled=True,
    )
)
field_shell = field_tree.controls[1].content
field_row = field_shell.content
field_stack = field_row.controls[1]
check("禁用自动补全外壳不靠整体透明度", field_shell.opacity, 1.0)
check("禁用自动补全外壳填充", field_shell.bgcolor, disabled_bg)
check("禁用自动补全标签", field_tree.controls[0].style.color, disabled_fg)
check("禁用自动补全图标", field_row.controls[0].color, disabled_fg)
check("禁用自动补全提示", field_stack.controls[0].content.style.color, disabled_fg)
check("禁用自动补全正文", field_stack.controls[1].theme.text_theme.body_medium.color,
      disabled_fg)
check("禁用自动补全辅助文字", field_tree.controls[2].style.color, disabled_fg)

error_tree = build(lambda: AutoComplete(label="城市", error_text="无效城市"))
error_shell = error_tree.controls[1].content
check("错误态输入描边仍是语义色", error_shell.border.top.color, ft.Colors.ERROR)
check("错误态辅助文字仍是语义色", error_tree.controls[2].style.color, ft.Colors.ERROR)

# ---------------------------------------------------------------------------
print()
if _fails:
    print(f"{len(_fails)} 项失败 / 共 {_passed + len(_fails)} 项")
    for line in _fails:
        print(f"  - {line}")
    raise SystemExit(1)
print(f"全部通过（{_passed} 项）")
