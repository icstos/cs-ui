"""Rating 的行为不变量（纯逻辑，不需要窗口）。

Rating 已从「构造即完成的 ``@ft.control`` 控件」改成 observable 数据对象 +
``@ft.component`` 的 ``ui()``。这份测试守住三组不变量：

1. **状态派生** —— 处理器只挂可交互实例；归一 / 夹取 / 吸附 / 0→None；图标、
   颜色与缩放都由 ``ui()`` 从当前状态算出，不再原地改写控件属性。
2. **交互语义** —— 悬停放大预览、相邻切星不串档、点击落分、再点同档清空、
   点击后保持悬停放大；受控预览只走 ``on_preview`` 不改本地预览；
   ``on_hover_change`` 只在悬停星变化时触发一次；``set_value`` 不触发 ``on_change``。
3. **重渲染** —— 改状态 + ``notify()`` 后重新调 ``ui()`` 得到新树；旧树不被
   原地改写，也不再需要 frozen 树里的降级分支。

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
    DIMMED,
    EMPTY,
    FILLED,
    HOVER_SCALE,
    STAR_EMPTY,
    STAR_FULL,
    STAR_HALF,
    Rating,
)

from _harness import build  # noqa: E402 - scripts 目录在 sys.path（与其它逻辑测试一致）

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


def _row(rating: Rating) -> ft.Row:
    tree = build(lambda: rating.ui())
    assert isinstance(tree, ft.Row), f"ui() 应派生 ft.Row，得到 {type(tree)!r}"
    return tree


def _stars(rating: Rating) -> list[ft.Container]:
    return list(_row(rating).controls)


def _zoom(rating: Rating, index: int) -> ft.Container:
    zoom = _stars(rating)[index].content
    assert isinstance(zoom, ft.Container)
    return zoom


def _icon(rating: Rating, index: int) -> ft.Icon:
    icon = _zoom(rating, index).content
    assert isinstance(icon, ft.Icon)
    return icon


def _icons(rating: Rating) -> list[object]:
    return [_icon(rating, index).icon for index in range(rating.elements)]


def _colors(rating: Rating) -> list[object]:
    return [_icon(rating, index).color for index in range(rating.elements)]


def _scales(rating: Rating) -> list[float]:
    return [_zoom(rating, index).scale for index in range(rating.elements)]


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


def _watch(rating: Rating) -> tuple[list[str | None], object]:
    """订阅 observable 通知：返回 (收到的事件字段列表, 保持监听器存活的引用)。"""
    events: list[str | None] = []

    def listener(_sender: object, field: str | None) -> None:
        events.append(field)

    rating.subscribe(listener)
    return events, listener


# ---------------------------------------------------------------------------
section("组件形态与处理器挂载：可交互才挂")

live = Rating(value=3)
check_true("Rating 是 observable（有 subscribe / notify）", callable(getattr(live, "subscribe", None)) and callable(getattr(live, "notify", None)))
check_true("Rating 不再是 ft.Control 控件树", not isinstance(live, ft.Control))
live_row = _row(live)
check_true("ui() 派生 ft.Row 且 spacing=0", live_row.spacing == 0)
check("星星数量默认 5", len(live_row.controls), 5)
stars = list(live_row.controls)
check(
    "外层每颗星都是 32px 可点区",
    all(star.width == CELL and star.height == CELL for star in stars),
    True,
)
check("外层 data 标记 0 基索引", [star.data for star in stars], [0, 1, 2, 3, 4])
check(
    "可交互示例每颗星都挂了悬停",
    all(star.on_hover is not None for star in stars),
    True,
)
check(
    "可交互示例每颗星都挂了点击",
    all(star.on_tap_down is not None for star in stars),
    True,
)
check(
    "缩放动画走 motion.state",
    all(zoom.animate_scale == animate("state") for zoom in (_zoom(live, i) for i in range(5))),
    True,
)

for label, kwargs in (
    ("只读", {"readonly": True}),
    ("禁用", {"disabled": True}),
):
    quiet = Rating(value=4, **kwargs)
    quiet_stars = _stars(quiet)
    check_true(
        f"{label}不挂悬停",
        all(star.on_hover is None for star in quiet_stars),
    )
    check_true(
        f"{label}不挂点击",
        all(star.on_tap_down is None for star in quiet_stars),
    )
    quiet_preview = Rating(value=1, preview=4, **kwargs)
    check(
        f"{label}即使有 preview 也不放大",
        _scales(quiet_preview),
        [1.0] * 5,
    )

# ---------------------------------------------------------------------------
section("初始化归一：夹紧 / 吸附 / 0→None / hovered 夹取")

check("超上界夹到 elements", Rating(value=9).value, 5.0)
check("负数归一成未评分", Rating(value=-2).value, None)
check("0 归一成未评分", Rating(value=0).value, None)
check("整星精度下 3.6 吸附到 4", Rating(value=3.6).value, 4.0)
check("半星精度下 3.6 吸附到 3.5", Rating(value=3.6, precision=0.5).value, 3.5)
check(
    "precision 落在 (0,1) 一律按半星", Rating(value=3.4, precision=0.7).precision, 0.5
)
check("elements 至少为 1", Rating(value=1, elements=0).elements, 1)
check("preview 也会被归一", Rating(value=1, preview=9).preview, 5.0)
check("preview 为 0 归一成 None", Rating(value=1, preview=0).preview, None)
check("hovered 负索引夹到第一颗", Rating(hovered=-3).hovered, 0)
check("hovered 越界夹到最后一颗", Rating(hovered=99).hovered, 4)
check("hovered 初始化为第一颗", Rating(value=1, hovered=0)._hovered, 0)

shown = Rating(value=1)
check("_shown 默认取 value", shown._shown(), 1.0)
shown._local_preview = 2.5
check("_shown 本地预览优先于 value", shown._shown(), 2.5)
shown.preview = 4.0
check("_shown 受控 preview 优先于本地预览", shown._shown(), 4.0)
check("未评分时 _shown 为 0", Rating(value=None)._shown(), 0.0)

init_hover = Rating(value=1, hovered=3)
check("hovered 决定初始放大星", _scales(init_hover), [1.0, 1.0, 1.0, HOVER_SCALE, 1.0])
init_preview = Rating(value=1, preview=4)
check("preview 决定初始放大星", _scales(init_preview), [1.0, 1.0, 1.0, HOVER_SCALE, 1.0])
check(
    "preview 为半星时放大半星所在星",
    _scales(Rating(value=1, precision=0.5, preview=3.5)),
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)
check(
    "hovered 优先于 preview 决定初始放大星",
    Rating(value=1, hovered=1, preview=4)._hovered,
    1,
)
check("hovered 可脱离 preview 固定放大星", Rating(value=1, hovered=3)._hovered, 3)

# ---------------------------------------------------------------------------
section("图标与颜色：由状态派生")

icons = _icons(Rating(value=3.5, precision=0.5))
check(
    "3.5 分 = 3 整 + 1 半 + 1 空",
    icons,
    [STAR_FULL, STAR_FULL, STAR_FULL, STAR_HALF, STAR_EMPTY],
)
check(
    "半星及以上的颜色走 FILLED，空星走 EMPTY",
    _colors(Rating(value=3.5, precision=0.5)),
    [FILLED, FILLED, FILLED, FILLED, EMPTY],
)
check("5 分全是整星", _icons(Rating(value=5)), [STAR_FULL] * 5)
check("未评分全是空星", _icons(Rating(value=None)), [STAR_EMPTY] * 5)
check("元素个数可调", len(_stars(Rating(value=2, elements=3))), 3)
check(
    "disabled 时颜色统一降到 DIMMED",
    _colors(Rating(value=3, disabled=True)),
    [DIMMED] * 5,
)
check(
    "readonly 保留正常填色",
    _colors(Rating(value=3, readonly=True)),
    [FILLED, FILLED, FILLED, EMPTY, EMPTY],
)

# ---------------------------------------------------------------------------
section("悬停预览：只放大内层，切星不串档")

enlarged = Rating(value=2)
events, _keep_enlarged = _watch(enlarged)
_stars(enlarged)[3].on_hover(_hover_event(3, True))
check("进入第 4 颗记下本地预览", enlarged._local_preview, 4.0)
check("只通过 notify 通知一次（下划线字段不自动通知）", events, [None])
check_true("画的是预览而不是真实值", enlarged._shown() == 4.0)
check(
    "进入第 4 颗只放大第 4 颗",
    _scales(enlarged),
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)
check(
    "预览时画出 4 颗整星",
    _icons(enlarged),
    [STAR_FULL] * 4 + [STAR_EMPTY],
)
after_hover = _stars(enlarged)
check_true(
    "放大后外层点击区没有变化",
    after_hover[3].width == CELL and after_hover[3].height == CELL,
)
after_hover[3].on_hover(_hover_event(3, False))
check("移开清本地预览", enlarged._local_preview, None)
check_true("移开恢复真实值", enlarged._shown() == 2.0)
check("移开也 notify 一次", events, [None, None])
check("移开恢复缩放", _scales(enlarged), [1.0] * 5)
check(
    "移开恢复真实分数图标",
    _icons(enlarged),
    [STAR_FULL, STAR_FULL, STAR_EMPTY, STAR_EMPTY, STAR_EMPTY],
)

# 从第 3 颗滑到第 4 颗时，第 3 颗的「移出」不该抹掉第 4 颗刚点亮的预览
slide = Rating(value=0)
_stars(slide)[2].on_hover(_hover_event(2, True))
check("进入第 3 颗预览 3 分", slide._local_preview, 3.0)
_stars(slide)[3].on_hover(_hover_event(3, True))
_stars(slide)[2].on_hover(_hover_event(2, False))
check("相邻切星时预览不被前一颗的移出抹掉", slide._local_preview, 4.0)
check(
    "相邻切星时放大跟随当前悬停星",
    _scales(slide),
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)
check("相邻切星时画出新预览", _icons(slide), [STAR_FULL] * 4 + [STAR_EMPTY])

# ---------------------------------------------------------------------------
section("点击落分 / 再点同档清空 / 点击后保持悬停放大")

changed: list[float] = []
clicked = Rating(value=2, on_change=changed.append)
_stars(clicked)[3].on_hover(_hover_event(3, True))
check("悬停先预览 4 分", clicked._local_preview, 4.0)
_stars(clicked)[3].on_tap_down(_tap_event(3))
check("放大状态下点击仍落到第 4 分", clicked.value, 4.0)
check("放大状态下点击仍触发回调", changed, [4.0])
check("点击清空本地预览", clicked._local_preview, None)
check(
    "点击后立即画出真实分数",
    _icons(clicked),
    [STAR_FULL] * 4 + [STAR_EMPTY],
)
check(
    "点击后仍保持悬停放大",
    _scales(clicked),
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)
_stars(clicked)[3].on_hover(_hover_event(3, False))
check("落分后移出取消放大", _scales(clicked), [1.0] * 5)
check("落分后移出分数不变", clicked.value, 4.0)

order: list[tuple[str, object]] = []
ordered = Rating(
    value=1,
    on_change=lambda score: order.append(
        ("change", score, ordered.value, ordered._local_preview)
    ),
    on_preview=lambda preview: order.append(("preview", preview)),
)
_stars(ordered)[3].on_tap_down(_tap_event(3))
check(
    "回调顺序：先改 value 再 on_change，最后 on_preview(None)",
    order,
    [("change", 4.0, 4.0, None), ("preview", None)],
)

watch_tap = Rating(value=1)
tap_events, _keep_tap = _watch(watch_tap)
_stars(watch_tap)[3].on_tap_down(_tap_event(3))
check_true(
    "_set 只手动 notify 一次",
    tap_events.count(None) == 1,
    f"events={tap_events!r}",
)

cancel_changed: list[float] = []
cancel = Rating(value=4, on_change=cancel_changed.append)
_stars(cancel)[3].on_hover(_hover_event(3, True))
_stars(cancel)[3].on_tap_down(_tap_event(3))
check("再点同一档归一成未评分", cancel.value, None)
check("取消评分回调收到 0", cancel_changed, [0.0])
check("取消后画出空星", _icons(cancel), [STAR_EMPTY] * 5)
check(
    "取消后仍保持悬停放大",
    _scales(cancel),
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)

half_changed: list[float] = []
half_clicked = Rating(value=0, precision=0.5, on_change=half_changed.append)
_stars(half_clicked)[2].on_hover(_hover_event(2, True))
_stars(half_clicked)[2].on_tap_down(_tap_event(2, CELL / 4))
check("放大后点左半仍落到 2.5 分", half_clicked.value, 2.5)
check("半星点击仍触发回调", half_changed, [2.5])
check(
    "半星点击后立即画出半星",
    _icons(half_clicked),
    [STAR_FULL, STAR_FULL, STAR_HALF, STAR_EMPTY, STAR_EMPTY],
)
check("半星点击后仍保持放大", _scales(half_clicked)[2], HOVER_SCALE)
_stars(half_clicked)[2].on_tap_down(_tap_event(2, CELL * 3 / 4))
check("放大后点右半仍落到 3 分", half_clicked.value, 3.0)
check("半星连续点击回调", half_changed, [2.5, 3.0])
check(
    "3 分画出三颗整星",
    _icons(half_clicked),
    [STAR_FULL, STAR_FULL, STAR_FULL, STAR_EMPTY, STAR_EMPTY],
)

# ---------------------------------------------------------------------------
section("受控预览：只走 on_preview，不改本地预览")

seen: list[object] = []
controlled = Rating(value=1, on_preview=seen.append)
controlled_events, _keep_controlled = _watch(controlled)
_stars(controlled)[2].on_hover(_hover_event(2, True))
check("悬停把意图交给 on_preview", seen, [3.0])
check("受控模式下组件自己不记预览", controlled._local_preview, None)
check("受控模式下组件不改本地悬停星", controlled._hovered, None)
check("受控模式下悬停不触发本地通知", controlled_events, [])
check(
    "受控模式不改本地树，仍按真实值显示",
    _icons(controlled),
    [STAR_FULL, STAR_EMPTY, STAR_EMPTY, STAR_EMPTY, STAR_EMPTY],
)

check_true("preview 参数生效", Rating(value=1, preview=4)._shown() == 4.0)
check("preview 也会被归一", Rating(value=1, preview=9).preview, 5.0)
check(
    "受控 preview=4 初始化时第 4 颗直接处于放大态",
    _scales(Rating(value=1, preview=4)),
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)
check(
    "preview 为半星时放大半星所在星",
    _scales(Rating(value=1, precision=0.5, preview=3.5)),
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)

frozen_like_previews: list[object] = []
controlled_zoom = Rating(value=1, preview=3, on_preview=frozen_like_previews.append)
_stars(controlled_zoom)[3].on_hover(_hover_event(3, True))
check("受控实例悬停仍把新意图交给外部", frozen_like_previews, [4.0])
check("受控实例不写本地预览", controlled_zoom._local_preview, None)
check(
    "受控实例不擅自改写旧放大态（等外部更新 preview）",
    _scales(controlled_zoom),
    [1.0, 1.0, HOVER_SCALE, 1.0, 1.0],
)

# ---------------------------------------------------------------------------
section("受控点击：立即清预览，但保持悬停放大与外部重渲染")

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
_stars(controlled_click)[3].on_tap_down(_tap_event(3, CELL / 4))
check("受控半星点击立即写值", controlled_click.value, 3.5)
check(
    "受控半星点击先提交再清预览",
    controlled_events,
    [("change", 3.5), ("preview", None)],
)
check("受控点击保留悬停索引以保持放大", controlled_click._hovered, 3)
check("受控点击清本地预览", controlled_click._local_preview, None)
check("点击不清除受控悬停状态", controlled_hover_events, [])

# 调用方响应 on_preview(None) 清掉 preview 后，新树立即显示刚提交的半星
controlled_click.preview = None
check(
    "清掉 preview 后画出刚提交的半星",
    _icons(controlled_click),
    [STAR_FULL, STAR_FULL, STAR_FULL, STAR_HALF, STAR_EMPTY],
)
check(
    "受控点击后仍保持悬停放大",
    _scales(controlled_click),
    [1.0, 1.0, 1.0, HOVER_SCALE, 1.0],
)
_stars(controlled_click)[3].on_tap_down(_tap_event(3, CELL / 4))
check("受控模式再点同一档立即清空", controlled_click.value, None)
check(
    "受控清空同样结束预览",
    controlled_events[-2:],
    [("change", 0), ("preview", None)],
)
check("受控清空后立即画出空星", _icons(controlled_click), [STAR_EMPTY] * 5)
check(
    "受控清空后仍保持放大",
    _scales(controlled_click)[3],
    HOVER_SCALE,
)

full_events: list[tuple[str, object]] = []
controlled_full = Rating(
    value=2,
    preview=4,
    hovered=3,
    on_change=lambda score: full_events.append(("change", score)),
    on_preview=lambda preview: full_events.append(("preview", preview)),
)
_stars(controlled_full)[3].on_tap_down(_tap_event(3))
check("受控整星点击立即落到第 4 分", controlled_full.value, 4.0)
check(
    "受控整星点击也清预览",
    full_events,
    [("change", 4.0), ("preview", None)],
)
controlled_full.preview = None
check(
    "清 preview 后立即画出四颗整星",
    _icons(controlled_full),
    [STAR_FULL] * 4 + [STAR_EMPTY],
)
check("受控整星点击后仍保持放大", _scales(controlled_full)[3], HOVER_SCALE)

leave_previews: list[object] = []
leave_hovered: list[object] = []
leave_controlled = Rating(
    value=3.5,
    precision=0.5,
    hovered=3,
    on_preview=leave_previews.append,
    on_hover_change=leave_hovered.append,
)
_stars(leave_controlled)[3].on_hover(_hover_event(3, False))
check("预览已清时移出不重复通知 on_preview", leave_previews, [])
check("指针移出才清除受控悬停放大", leave_hovered, [None])
check(
    "移出后的新实例恢复正常缩放",
    _scales(Rating(value=3.5, precision=0.5)),
    [1.0] * 5,
)

leave2_previews: list[object] = []
leave2_hovered: list[object] = []
leave_while_preview = Rating(
    value=1,
    preview=3,
    on_preview=leave2_previews.append,
    on_hover_change=leave2_hovered.append,
)
_stars(leave_while_preview)[2].on_hover(_hover_event(2, False))
check("离开当前放大星且预览仍在时通知清预览", leave2_previews, [None])
check("离开当前放大星上报悬停结束", leave2_hovered, [None])

# ---------------------------------------------------------------------------
section("on_hover_change 只在悬停星真的变化时触发")

hover_events: list[object] = []
hover_rating = Rating(value=1, on_hover_change=hover_events.append)
_stars(hover_rating)[2].on_hover(_hover_event(2, True))
check("悬停进入上报 0 基索引", hover_events, [2])
_stars(hover_rating)[2].on_hover(_hover_event(2, True))
check("同一颗重复进入不重复上报", hover_events, [2])
_stars(hover_rating)[3].on_hover(_hover_event(3, True))
check("切到另一颗才上报新索引", hover_events, [2, 3])
_stars(hover_rating)[2].on_hover(_hover_event(2, False))
check("非当前悬停星的移出不误报", hover_events, [2, 3])
_stars(hover_rating)[3].on_hover(_hover_event(3, False))
check("当前悬停星移出上报 None", hover_events, [2, 3, None])
_stars(hover_rating)[3].on_hover(_hover_event(3, False))
check("重复移出不重复上报", hover_events, [2, 3, None])

controlled_hover: list[object] = []
hovered_controlled = Rating(
    value=1,
    hovered=2,
    on_preview=lambda _preview: None,
    on_hover_change=controlled_hover.append,
)
_stars(hovered_controlled)[2].on_hover(_hover_event(2, True))
check("受控 hovered 已指向当前星时不重复上报", controlled_hover, [])
_stars(hovered_controlled)[2].on_hover(_hover_event(2, False))
check("受控悬停星移出时上报 None", controlled_hover, [None])

# ---------------------------------------------------------------------------
section("set_value：归一重绘，不触发 on_change")

sv_changes: list[float] = []
sv = Rating(value=1, on_change=sv_changes.append)
_stars(sv)[1].on_hover(_hover_event(1, True))
sv_events, _keep_sv = _watch(sv)
sv.set_value(9)
check("set_value 夹到 elements", sv.value, 5.0)
check("set_value 清本地预览", sv._local_preview, None)
check("set_value 不触发 on_change", sv_changes, [])
check("set_value 后画出新分数", _icons(sv), [STAR_FULL] * 5)
check_true("set_value 通过 notify 通知", sv_events.count(None) == 1)
sv.set_value(0)
check("set_value(0) 归一成未评分", sv.value, None)
check("set_value 再次不触发 on_change", sv_changes, [])
check("set_value(0) 画出空星", _icons(sv), [STAR_EMPTY] * 5)
half_sv = Rating(value=1, precision=0.5)
half_sv.set_value(3.6)
check("set_value 按精度吸附", half_sv.value, 3.5)

# ---------------------------------------------------------------------------
section("改状态 + notify 后重新 ui() 得到新树")

rebuild = Rating(value=1)
before_tree = _row(rebuild)
before_icons = [star.content.content.icon for star in before_tree.controls]
check("改状态前 1 颗整星", before_icons, [STAR_FULL] + [STAR_EMPTY] * 4)
rebuild.value = 4
rebuild.notify()
after_tree = _row(rebuild)
check_true("重新 ui() 得到新树", after_tree is not before_tree)
check(
    "改 value + notify 后画出 4 颗整星",
    [star.content.content.icon for star in after_tree.controls],
    [STAR_FULL] * 4 + [STAR_EMPTY],
)
check(
    "旧树不被原地改写",
    [star.content.content.icon for star in before_tree.controls],
    [STAR_FULL] + [STAR_EMPTY] * 4,
)
rebuild._hovered = 2
rebuild.notify()
hovered_tree = _row(rebuild)
check(
    "改 _hovered + notify 后重新派生缩放",
    [star.content.scale for star in hovered_tree.controls],
    [1.0, 1.0, HOVER_SCALE, 1.0, 1.0],
)
rebuild._local_preview = 1.0
rebuild.notify()
check("改 _local_preview + notify 后画出预览", _icons(rebuild), [STAR_FULL] + [STAR_EMPTY] * 4)
rebuild._local_preview = None
rebuild.notify()
check("清本地预览恢复 value", _icons(rebuild), [STAR_FULL] * 4 + [STAR_EMPTY])

# ---------------------------------------------------------------------------
section("disabled / readonly：无处理器，也不响应")

for label, kwargs in (
    ("只读", {"readonly": True}),
    ("禁用", {"disabled": True}),
):
    quiet_changes: list[float] = []
    quiet_hover: list[object] = []
    quiet = Rating(
        value=2,
        on_change=quiet_changes.append,
        on_hover_change=quiet_hover.append,
        **kwargs,
    )
    quiet._handle_hover(_hover_event(3, True))
    quiet._handle_tap(_tap_event(3))
    check(
        f"{label}不响应悬停与点击",
        (quiet.value, quiet._local_preview, quiet._hovered, quiet_changes, quiet_hover),
        (2.0, None, None, [], []),
    )
    quiet_stars = _stars(quiet)
    check(
        f"{label}所有星都不挂处理器",
        all(
            star.on_hover is None and star.on_tap_down is None
            for star in quiet_stars
        ),
        True,
    )

# ---------------------------------------------------------------------------
print(f"\n{_passed} passed, {len(_fails)} failed")
if _fails:
    for f in _fails:
        print("  -", f)
    raise SystemExit(1)