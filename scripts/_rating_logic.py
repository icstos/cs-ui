"""Rating 的行为不变量（纯逻辑，不需要窗口）。

这一份主要守住一个**曾经反掉的判断**：星标回调的挂载条件写成了
``None if self._interactive else handler`` —— 可交互的星一个处理器都没有，
只读/禁用的反而全挂上。于是文档站里悬停「只读展示」示例时会进 ``_handle_hover``，
而那时整棵 component 树是冻结的，``icon.icon = ...`` 直接抛
``Frozen controls cannot be updated``。

要测的不是色值，而是四件事：

1. **谁能挂处理器** —— 只有可交互的实例挂，只读/禁用一个都不挂；
2. **悬停只放大内层** —— 外层 32px 点击区与半星 local_position 判定保持不变；
3. **冻结时不写自己** —— 冻结树里写属性会抛异常，且 patch 会跳过整棵子树，
   此时只能把结果交给 ``on_change`` / ``on_preview``；
4. **分数归一** —— 夹紧、按精度吸附、0 归一成未评分；
5. **点击后保持编辑态** —— 预览立即让位给真实分数，但放大持续到指针移出。

用法::

    python scripts/_rating_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft

from ui.core.motion import animate
from ui.input.rating import (
    CELL,
    HOVER_SCALE,
    STAR_EMPTY,
    STAR_FULL,
    STAR_HALF,
    Rating,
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


def check_true(name: str, ok: bool, detail: str = "") -> None:
    global _passed
    if ok:
        _passed += 1
        print(f"PASS  {name}{('  ' + detail) if detail else ''}")
    else:
        _fails.append(f"{name}{('  ' + detail) if detail else ''}")
        print(f"FAIL  {name}{('  ' + detail) if detail else ''}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


def _freeze(*controls: ft.Control) -> None:
    """模拟 flet 在 @ft.component 渲染后给整棵子树打的冻结标记。"""
    for control in controls:
        object.__setattr__(control, "_frozen", True)


def _hover_event(index: int, entering: bool) -> SimpleNamespace:
    return SimpleNamespace(
        data="true" if entering else "false",
        control=SimpleNamespace(data=index),
    )


def _tap_event(index: int, x: float = CELL - 1) -> SimpleNamespace:
    return SimpleNamespace(
        control=SimpleNamespace(data=index),
        local_position=SimpleNamespace(x=x),
    )


def _stub_update(control: Rating) -> list[int]:
    """把 ``update()`` 打桩：未挂到 page 的控件调它必抛，这里只关心调用次数。"""
    calls: list[int] = []
    control.update = lambda: calls.append(1)  # type: ignore[method-assign]
    return calls


# ---------------------------------------------------------------------------
section("处理器挂载：可交互才挂（曾经反了）")

live = Rating(value=3)
check_true(
    "可交互示例每颗星都挂了悬停",
    all(star.on_hover is not None for star in live.controls),
)
check_true(
    "可交互示例每颗星都挂了点击",
    all(star.on_tap_down is not None for star in live.controls),
)

for label, kwargs in (
    ("只读", {"readonly": True}),
    ("禁用", {"disabled": True}),
):
    quiet = Rating(value=4, **kwargs)
    check_true(
        f"{label}不挂悬停（否则会在冻结树里撞上写属性）",
        all(star.on_hover is None for star in quiet.controls),
    )
    check_true(
        f"{label}不挂点击",
        all(star.on_tap_down is None for star in quiet.controls),
    )

# ---------------------------------------------------------------------------
section("悬停放大：只放大内层，点击区与半星坐标不变")

enlarged = Rating(value=2)
_stub_update(enlarged)
check_true(
    "外层仍是固定 32px 点击区",
    all(star.width == CELL and star.height == CELL for star in enlarged.controls),
)
check_true(
    "缩放动画走 motion.state（150ms ease-out）",
    all(zoom.animate_scale == animate("state") for zoom in enlarged._zooms),
)
check("初始所有星都不放大", [zoom.scale for zoom in enlarged._zooms], [1.0] * 5)

enlarged._handle_hover(_hover_event(3, True))
check(
    "进入第 4 颗只放大第 4 颗",
    [zoom.scale for zoom in enlarged._zooms],
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)
check_true(
    "放大后外层点击区没有变化",
    enlarged.controls[3].width == CELL and enlarged.controls[3].height == CELL,
)

changed: list[float] = []
clicked = Rating(value=2, on_change=changed.append)
_stub_update(clicked)
clicked._handle_hover(_hover_event(3, True))
clicked._handle_tap(_tap_event(3))
check("放大状态下点击仍落到第 4 分", clicked.value, 4.0)
check("放大状态下点击仍触发回调", changed, [4.0])
check(
    "点击后立即画出真实分数",
    [icon.icon for icon in clicked._icons],
    [STAR_FULL] * 4 + [STAR_EMPTY],
)
check(
    "点击后仍保持悬停放大",
    [zoom.scale for zoom in clicked._zooms],
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)
clicked._handle_hover(_hover_event(3, False))
check("落分后移出仍能取消放大", clicked._zooms[3].scale, 1.0)

half_changed: list[float] = []
half_clicked = Rating(value=0, precision=0.5, on_change=half_changed.append)
_stub_update(half_clicked)
half_clicked._handle_hover(_hover_event(2, True))
half_clicked._handle_tap(_tap_event(2, CELL / 4))
check("放大后点左半仍落到 2.5 分", half_clicked.value, 2.5)
check("半星点击仍触发回调", half_changed, [2.5])
check(
    "半星点击后立即画出半星",
    [icon.icon for icon in half_clicked._icons],
    [STAR_FULL, STAR_FULL, STAR_HALF, STAR_EMPTY, STAR_EMPTY],
)
check("半星点击后仍保持放大", half_clicked._zooms[2].scale, HOVER_SCALE)
half_clicked._handle_tap(_tap_event(2, CELL * 3 / 4))
check("放大后点右半仍落到 3 分", half_clicked.value, 3.0)

for label, kwargs in (
    ("只读", {"readonly": True}),
    ("禁用", {"disabled": True}),
):
    quiet_zoom = Rating(value=1, preview=4, **kwargs)
    check(
        f"{label}即使有 preview 也不放大",
        [zoom.scale for zoom in quiet_zoom._zooms],
        [1.0] * 5,
    )

controlled_zoom = Rating(value=1, preview=4)
check(
    "受控 preview=4 重建时第 4 颗直接处于放大态",
    [zoom.scale for zoom in controlled_zoom._zooms],
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)
check(
    "preview 为半星时放大半星所在星",
    Rating(value=1, precision=0.5, preview=3.5)._zooms[3].scale,
    HOVER_SCALE,
)
check(
    "hovered 可脱离 preview 固定放大星",
    Rating(value=1, hovered=3)._zooms[3].scale,
    HOVER_SCALE,
)
check("hovered 负索引夹到第一颗", Rating(hovered=-3).hovered, 0)
check("hovered 越界夹到最后一颗", Rating(hovered=99).hovered, 4)

# ---------------------------------------------------------------------------
section("分数归一：夹紧 / 吸附 / 0 归一")

check("超上界夹到 elements", Rating(value=9).value, 5.0)
check("负数归一成未评分", Rating(value=-2).value, None)
check("0 归一成未评分", Rating(value=0).value, None)
check("整星精度下 3.6 吸附到 4", Rating(value=3.6).value, 4.0)
check("半星精度下 3.6 吸附到 3.5", Rating(value=3.6, precision=0.5).value, 3.5)
check(
    "precision 落在 (0,1) 一律按半星", Rating(value=3.4, precision=0.7).precision, 0.5
)

# ---------------------------------------------------------------------------
section("图标：按剩余量分档")

icons = [icon.icon for icon in Rating(value=3.5, precision=0.5)._icons]
check(
    "3.5 分 = 3 整 + 1 半 + 1 空",
    icons,
    [STAR_FULL, STAR_FULL, STAR_FULL, STAR_HALF, STAR_EMPTY],
)
check("5 分全是整星", [icon.icon for icon in Rating(value=5)._icons], [STAR_FULL] * 5)
check(
    "未评分全是空星",
    [icon.icon for icon in Rating(value=None)._icons],
    [STAR_EMPTY] * 5,
)
check("元素个数可调", len(Rating(value=2, elements=3)._icons), 3)

# ---------------------------------------------------------------------------
section("冻结树里不写自己，把结果交给回调")

got: list[object] = []
frozen = Rating(value=2, on_change=got.append)
_freeze(frozen)
check_true("确实处于冻结态", frozen._frozen_tree)
frozen._set(4.0)
check("冻结时 value 不被改写（写了会抛异常）", frozen.value, 2.0)
check("冻结时回调照常收到分数", got, [4.0])

# ---------------------------------------------------------------------------
section("冻结 + 无受控通道：悬停静默降级，不抛异常")

froze = Rating(value=1)
_freeze(froze)
froze._handle_hover(_hover_event(2, True))
check("没有炸，也没有留下本地预览", froze._local_preview, None)
check_true("画的仍是真实值", froze._shown() == 1.0)

# ---------------------------------------------------------------------------
section("受控预览：外部给什么就画什么")

seen: list[object] = []
controlled = Rating(value=1, on_preview=seen.append)
controlled._handle_hover(_hover_event(2, True))
check("悬停把意图交给 on_preview", seen, [3.0])
check("受控模式下组件自己不记预览", controlled._local_preview, None)
check_true("preview 参数生效", Rating(value=1, preview=4)._shown() == 4.0)
check("preview 也会被归一", Rating(value=1, preview=9).preview, 5.0)

frozen_preview: list[object] = []
frozen_controlled = Rating(value=1, preview=3, on_preview=frozen_preview.append)
_freeze(frozen_controlled)
check_true(
    "冻结受控树按 preview 初始化放大态",
    frozen_controlled._zooms[2].scale == HOVER_SCALE,
)
frozen_controlled._handle_hover(_hover_event(3, True))
check("冻结受控树悬停仍把新意图交给外部", frozen_preview, [4.0])
check_true(
    "冻结受控树不擅自改写旧实例的放大态",
    frozen_controlled._zooms[2].scale == HOVER_SCALE
    and frozen_controlled._zooms[3].scale == 1.0,
)

# ---------------------------------------------------------------------------
section("受控点击：立即清预览，但保持悬停放大")

enter_previews: list[object] = []
enter_hovered: list[object] = []
controlled_enter = Rating(
    value=1,
    on_preview=enter_previews.append,
    on_hover_change=enter_hovered.append,
)
controlled_enter._handle_hover(_hover_event(2, True))
check("受控进入同时通知预览与悬停星", enter_previews, [3.0])
check("受控进入上报 0 基悬停索引", enter_hovered, [2])

controlled_events: list[tuple[str, object]] = []
controlled_hover_events: list[object] = []
controlled_click = Rating(
    value=1,
    precision=0.5,
    preview=4,
    hovered=3,
    on_change=lambda score: controlled_events.append(("change", score)),
    on_preview=lambda preview: controlled_events.append(("preview", preview)),
    on_hover_change=controlled_hover_events.append,
)
controlled_updates = _stub_update(controlled_click)
controlled_click._handle_tap(_tap_event(3, CELL / 4))
check("受控半星点击立即写值", controlled_click.value, 3.5)
check(
    "受控半星点击先提交再清预览",
    controlled_events,
    [("change", 3.5), ("preview", None)],
)
check(
    "旧 preview 不再盖住刚提交的半星",
    [icon.icon for icon in controlled_click._icons],
    [STAR_FULL, STAR_FULL, STAR_FULL, STAR_HALF, STAR_EMPTY],
)
check(
    "受控点击后仍保持悬停放大",
    [zoom.scale for zoom in controlled_click._zooms],
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)
check("点击不清除受控悬停状态", controlled_hover_events, [])
check("受控点击立即重绘一次", len(controlled_updates), 1)
controlled_click._handle_tap(_tap_event(3, CELL / 4))
check("受控模式再点同一档立即清空", controlled_click.value, None)
check(
    "受控清空后立即画出空星",
    [icon.icon for icon in controlled_click._icons],
    [STAR_EMPTY] * 5,
)
check(
    "受控清空同样结束预览",
    controlled_events[-2:],
    [("change", 0), ("preview", None)],
)
check("受控清空后仍保持放大", controlled_click._zooms[3].scale, HOVER_SCALE)

full_events: list[tuple[str, object]] = []
controlled_full = Rating(
    value=2,
    preview=4,
    hovered=3,
    on_change=lambda score: full_events.append(("change", score)),
    on_preview=lambda preview: full_events.append(("preview", preview)),
)
_stub_update(controlled_full)
controlled_full._handle_tap(_tap_event(3))
check("受控整星点击立即落到第 4 分", controlled_full.value, 4.0)
check(
    "受控整星点击立即画出四颗整星",
    [icon.icon for icon in controlled_full._icons],
    [STAR_FULL] * 4 + [STAR_EMPTY],
)
check(
    "受控整星点击也清预览",
    full_events,
    [("change", 4.0), ("preview", None)],
)
check("受控整星点击后仍保持放大", controlled_full._zooms[3].scale, HOVER_SCALE)

frozen_click_events: list[tuple[str, object]] = []
frozen_hover_events: list[object] = []
frozen_click = Rating(
    value=1,
    precision=0.5,
    preview=4,
    hovered=3,
    on_change=lambda score: frozen_click_events.append(("change", score)),
    on_preview=lambda preview: frozen_click_events.append(("preview", preview)),
    on_hover_change=frozen_hover_events.append,
)
_freeze(frozen_click)
frozen_click._handle_tap(_tap_event(3, CELL / 4))
check(
    "冻结受控点击把提交与清预览交给外部",
    frozen_click_events,
    [("change", 3.5), ("preview", None)],
)
check("冻结受控点击不改写旧实例 value", frozen_click.value, 1.0)
check("冻结受控点击不清除旧实例放大态", frozen_click._zooms[3].scale, HOVER_SCALE)
check("冻结受控点击不上报悬停离开", frozen_hover_events, [])
rebuilt = Rating(value=3.5, precision=0.5, hovered=3)
check(
    "外部重渲染后立即显示刚提交的半星",
    [icon.icon for icon in rebuilt._icons],
    [STAR_FULL, STAR_FULL, STAR_FULL, STAR_HALF, STAR_EMPTY],
)
check("外部重渲染后仍保持放大", rebuilt._zooms[3].scale, HOVER_SCALE)

leave_previews: list[object] = []
leave_hovered: list[object] = []
leave_controlled = Rating(
    value=3.5,
    precision=0.5,
    hovered=3,
    on_preview=leave_previews.append,
    on_hover_change=leave_hovered.append,
)
leave_controlled._handle_hover(_hover_event(3, False))
check("预览已清时移出不重复通知 on_preview", leave_previews, [])
check("指针移出才清除受控悬停放大", leave_hovered, [None])
check(
    "移出后的新实例恢复正常缩放",
    [zoom.scale for zoom in Rating(value=3.5, precision=0.5)._zooms],
    [1.0] * 5,
)

# ---------------------------------------------------------------------------
section("非冻结路径：预览与落分都会重画自己")

plain = Rating(value=2)
updates = _stub_update(plain)
plain._handle_hover(_hover_event(3, True))
check("本地预览记下了第 4 颗", plain._local_preview, 4.0)
check_true("画的是预览而不是真实值", plain._shown() == 4.0)
check("悬停触发一次重绘", len(updates), 1)
plain._handle_hover(_hover_event(3, False))
check("移开恢复到真实值", plain._local_preview, None)
check_true("恢复后画真实值", plain._shown() == 2.0)
check("移开也重绘一次", len(updates), 2)

# 从第 3 颗滑到第 4 颗时，第 3 颗的「移出」不该抹掉第 4 颗刚点亮的预览
slide = Rating(value=0)
_stub_update(slide)
slide._handle_hover(_hover_event(2, True))
slide._handle_hover(_hover_event(3, True))
slide._handle_hover(_hover_event(2, False))
check("相邻切星时预览不被前一颗的移出抹掉", slide._local_preview, 4.0)
check(
    "相邻切星时放大跟随当前悬停星",
    [zoom.scale for zoom in slide._zooms],
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)

# ---------------------------------------------------------------------------
print(f"\n{_passed} passed, {len(_fails)} failed")
if _fails:
    for f in _fails:
        print("  -", f)
    raise SystemExit(1)
