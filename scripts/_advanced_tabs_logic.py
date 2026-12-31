"""高级标签页纯逻辑与状态机单测（不需要窗口）。

覆盖两层：
* ``ui.layout.advanced_tabs_logic`` 的纯函数：区域规范化、同区拖拽、固定 / 取消固定落点、
  关闭候选、关闭后激活下标、菜单禁用态、定宽布局、滚轮 / 揭示滚动、菜单夹边；
* ``ui.layout.advanced_tabs.AdvancedTabs`` 的状态变更：选中、重排、关闭（含
  ``on_close`` 返回 False 拦截、关当前后的右邻 / 左邻选择）、固定、静音、新建与
  ``update_tab`` / ``set_tabs``。

渲染、拖拽手感与菜单外观交给真机探针（不属于纯逻辑）。

用法::

    python scripts/_advanced_tabs_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ui.layout.advanced_tabs_logic import (  # noqa: E402
    active_after_removal,
    canonical_order,
    clamp_menu_position,
    clamp_scroll,
    close_candidates,
    drop_side,
    item_width,
    layout_positions,
    menu_state,
    move_tab,
    reposition_for_pin,
    reveal_scroll,
)
from ui.layout.advanced_tabs import (  # noqa: E402
    MENU_HEIGHT,
    MENU_ITEM_HEIGHT,
    MENU_PAD,
    MENU_SEP_HEIGHT,
    AdvancedTabs,
    TabItem,
    TabMenuItem,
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


# ---------------------------------------------------------------------------
section("区域规范化")
check(
    "固定项提到最左且各自保持相对顺序",
    canonical_order(["a", "p2", "b", "p1"], {"p1", "p2"}),
    ["p2", "p1", "a", "b"],
)
check("无固定项原样返回", canonical_order(["a", "b"], set()), ["a", "b"])
check("空列表", canonical_order([], {"p1"}), [])

# ---------------------------------------------------------------------------
section("同区拖拽")
_KEYS = ["p1", "p2", "a", "b", "c"]
_PINS = {"p1", "p2"}
check(
    "普通标签前插",
    move_tab(_KEYS, "a", "c", "before", _PINS),
    ["p1", "p2", "b", "a", "c"],
)
check(
    "普通标签后插",
    move_tab(_KEYS, "c", "a", "after", _PINS),
    ["p1", "p2", "a", "c", "b"],
)
check(
    "固定区内部重排",
    move_tab(_KEYS, "p1", "p2", "after", _PINS),
    ["p2", "p1", "a", "b", "c"],
)
check("普通标签不能进固定区", move_tab(_KEYS, "a", "p1", "after", _PINS), _KEYS)
check("固定标签不能出固定区", move_tab(_KEYS, "p1", "a", "before", _PINS), _KEYS)
check("拖到自己不变", move_tab(_KEYS, "a", "a", "after", _PINS), _KEYS)
check("未知目标/源不变", move_tab(_KEYS, "a", "zzz", "before", _PINS), _KEYS)
check("非法方向不变", move_tab(_KEYS, "a", "b", "over", _PINS), _KEYS)
check("输入列表不被修改", _KEYS, ["p1", "p2", "a", "b", "c"])
check(
    "拖拽结果仍保持固定区在前",
    canonical_order(move_tab(_KEYS, "c", "b", "before", _PINS), _PINS),
    ["p1", "p2", "a", "c", "b"],
)

# ---------------------------------------------------------------------------
section("固定 / 取消固定落点")
check(
    "普通标签固定到固定区末尾",
    reposition_for_pin(_KEYS, "b", True, _PINS),
    ["p1", "p2", "b", "a", "c"],
)
check(
    "固定标签取消后落到普通区最前",
    reposition_for_pin(_KEYS, "p2", False, _PINS),
    ["p1", "p2", "a", "b", "c"],
)
check(
    "中间固定标签取消后紧贴剩余固定区",
    reposition_for_pin(["p1", "p2", "p3", "a", "b"], "p2", False, {"p1", "p2", "p3"}),
    ["p1", "p3", "p2", "a", "b"],
)
check("固定不存在的键不变", reposition_for_pin(["a"], "zzz", True, set()), ["a"])

# ---------------------------------------------------------------------------
section("关闭候选")
_ORDER = ["p", "a", "b", "c", "d"]
_CLOSABLE = {"a", "b", "c", "d"}  # p 固定且不可关闭
check("关当前", close_candidates(_ORDER, 2, "current", _CLOSABLE), ["b"])
check("关当前（不可关闭时为空）", close_candidates(_ORDER, 0, "current", _CLOSABLE), [])
check(
    "关其他跳过不可关闭项",
    close_candidates(_ORDER, 2, "others", _CLOSABLE),
    ["a", "c", "d"],
)
check("关右侧", close_candidates(_ORDER, 1, "right", _CLOSABLE), ["b", "c", "d"])
check("关右侧（最后一个为空）", close_candidates(_ORDER, 4, "right", _CLOSABLE), [])
check("关左侧", close_candidates(_ORDER, 2, "left", _CLOSABLE), ["a"])
check("关左侧（第一个为空）", close_candidates(_ORDER, 0, "left", _CLOSABLE), [])
check("越界下标为空", close_candidates(_ORDER, 9, "current", _CLOSABLE), [])
check("未知模式为空", close_candidates(_ORDER, 2, "near", _CLOSABLE), [])

section("关闭后的激活下标")
check("原激活仍在：跟着走", active_after_removal(["a", "c"], "c", 2), 1)
check("原激活被关：取右邻", active_after_removal(["a", "c", "d"], "b", 1), 1)
check("原激活是最后一个：取左邻", active_after_removal(["a", "b"], "c", 2), 1)
check("全部关掉：-1", active_after_removal([], "a", 0), -1)
check("空列表且无激活：-1", active_after_removal([], None, -1), -1)

# ---------------------------------------------------------------------------
section("菜单禁用态")
_one = menu_state(["a"], 0, {"a"})
check(
    "仅 1 个：其他/右/左都禁用",
    (_one.close, _one.close_others, _one.close_right, _one.close_left),
    (False, True, True, True),
)
_first = menu_state(["a", "b", "c"], 0, {"a", "b", "c"})
check("第一个：右可用、左禁用", (_first.close_right, _first.close_left), (False, True))
_last = menu_state(["a", "b", "c"], 2, {"a", "b", "c"})
check("最后一个：右禁用、左可用", (_last.close_right, _last.close_left), (True, False))
_mid = menu_state(["a", "b", "c"], 1, {"a", "b", "c"})
check(
    "中间：全部可用",
    (_mid.close, _mid.close_others, _mid.close_right, _mid.close_left),
    (False, False, False, False),
)
_locked = menu_state(["a", "b"], 0, set())
check(
    "不可关闭：关闭当前置灰、其他项无可用项也置灰",
    (_locked.close, _locked.close_others),
    (True, True),
)
check("不存在的下标全部置灰", menu_state(["a"], 5, {"a"}).close_others, True)

# ---------------------------------------------------------------------------
section("定宽与布局")
check(
    "普通标签固定宽",
    item_width(
        pinned=False,
        closable=True,
        tab_width=168,
        pinned_width=40,
        pinned_closable_width=64,
    ),
    168,
)
check(
    "固定标签窄宽",
    item_width(
        pinned=True,
        closable=False,
        tab_width=168,
        pinned_width=40,
        pinned_closable_width=64,
    ),
    40,
)
check(
    "固定标签可关闭时让位",
    item_width(
        pinned=True,
        closable=True,
        tab_width=168,
        pinned_width=40,
        pinned_closable_width=64,
    ),
    64,
)

_WIDTHS = {"p": 40, "a": 168, "b": 168}
_layout = layout_positions(["p", "a", "b"], _WIDTHS, {"p"}, gap=2, zone_gap=12, pad=4)
check("固定区贴左（含 pad）", _layout.positions["p"], 4.0)
check("分隔区宽 12 后是普通区", _layout.positions["a"], 4.0 + 40 + 12)
check("同区间距 2", _layout.positions["b"], 4.0 + 40 + 12 + 168 + 2)
check("总宽含右侧 pad", _layout.total_width, 4 + 40 + 12 + 168 + 2 + 168 + 4)
check("区域分隔线在区间中央", _layout.divider_x, 4.0 + 40 + 6 - 0.5)
_empty = layout_positions([], {}, set(), gap=2, zone_gap=12, pad=4)
check(
    "空标签总宽 0",
    (_empty.positions, _empty.total_width, _empty.divider_x),
    ({}, 0.0, None),
)
_only_normal = layout_positions(["a"], {"a": 168}, set(), gap=2, zone_gap=12, pad=4)
check("只有普通区无分隔线", _only_normal.divider_x, None)
_only_pin = layout_positions(["p"], {"p": 40}, {"p"}, gap=2, zone_gap=12, pad=4)
check(
    "只有固定区无分隔线",
    (_only_pin.total_width, _only_pin.divider_x),
    (4 + 40 + 4, None),
)

section("插入左右半区（中心对中心）")
check("被拖标签中心在目标左侧：插前", drop_side(-10, 168, 168), "before")
check("被拖标签中心在目标右侧：插后", drop_side(10, 168, 168), "after")
check("中心对齐算右侧", drop_side(0, 168, 168), "after")
check("源更宽时阈值左移", drop_side(-20, 40, 64), "before")
check("源更宽且越过阈值", drop_side(-10, 40, 64), "after")
check("目标宽度为 0 兜底", drop_side(0, 0, 168), "before")

section("滚动与菜单夹边")
check("不溢出滚动为 0", clamp_scroll(50, 120, 300), 0.0)
check("夹到上限", clamp_scroll(999, 500, 300), 200.0)
check("夹掉负值", clamp_scroll(-8, 500, 300), 0.0)
check("视口未量到滚动归零", clamp_scroll(40, 500, 0), 0.0)
check("揭示左侧被裁部分", reveal_scroll(20, 100, 80, 300, 800), 20.0)
check("揭示右侧被裁部分", reveal_scroll(700, 100, 0, 300, 800), 500.0)
check("已在视口内不动", reveal_scroll(400, 100, 300, 300, 800), 300.0)
check("揭示后仍夹在总宽内", reveal_scroll(700, 100, 0, 300, 720), 420.0)
check(
    "菜单不越右/下边",
    clamp_menu_position(900, 700, 1000, 800, 212, 176, 8),
    (780.0, 616.0),
)
check(
    "菜单不越左/上边", clamp_menu_position(-20, -10, 1000, 800, 212, 176, 8), (8.0, 8.0)
)
check(
    "窗口尺寸未知保持鼠标位置",
    clamp_menu_position(120, 80, 0, 0, 212, 176, 8),
    (120.0, 80.0),
)

# ---------------------------------------------------------------------------
section("组件状态：初始化与选中")
events: list[object] = []


def make_tabs(**kwargs: object) -> AdvancedTabs:
    base = dict(
        tabs=[
            TabItem("概览", key="overview"),
            TabItem("明细", key="detail"),
            TabItem("设置", key="settings"),
        ],
        selected_index=0,
        on_change=lambda index: events.append(("change", index)),
        on_reorder=lambda keys: events.append(("reorder", list(keys))),
        on_close=lambda item, index: (events.append(("close", item.key, index)), None)[
            1
        ],
        on_new_tab=lambda: events.append(("new",)),
        on_pin_change=lambda item, pinned: events.append(("pin", item.key, pinned)),
        on_mute_change=lambda item, muted: events.append(("mute", item.key, muted)),
        content_height=140,
    )
    base.update(kwargs)
    return AdvancedTabs(**base)


tabs = make_tabs()
check("初始显示顺序", [i.key for i in tabs.items], ["overview", "detail", "settings"])
check("初始激活下标", tabs.active_index, 0)
check("初始激活键", tabs.active_key, "overview")
tabs.select("settings")
check("按 key 选中", tabs.active_index, 2)
check("选中回调只派发一次", events, [("change", 2)])
events.clear()
tabs.select(2)
check("重复选中不派发", events, [])
tabs.select("nope")
check("未知 key 忽略", tabs.active_index, 2)

section("组件状态：固定项规范化与落点")
tabs = make_tabs(
    tabs=[
        TabItem("普通 1", key="a", pinned=False),
        TabItem("固定 1", key="p1", pinned=True),
        TabItem("普通 2", key="b"),
        TabItem("固定 2", key="p2", pinned=True),
    ],
    selected_index=0,
)
check("固定项自动提到最左", [i.key for i in tabs.items], ["p1", "p2", "a", "b"])
check("选中按显示顺序", tabs.active_key, "p1")
events.clear()
tabs.toggle_pin("b")
check("普通标签固定到固定区末尾", [i.key for i in tabs.items], ["p1", "p2", "b", "a"])
check("固定回调", ("pin", "b", True) in events, True)
events.clear()
tabs.toggle_pin("p1")
check("取消固定落到普通区最前", [i.key for i in tabs.items], ["p2", "b", "p1", "a"])
check("取消固定回调", ("pin", "p1", False) in events, True)
check("激活跟着原标签走", tabs.active_key, "p1")
check("激活下标变化也派发 on_change", ("change", 2) in events, True)

section("组件状态：拖拽重排")
events.clear()
tabs = make_tabs(
    tabs=[
        TabItem("固定", key="p", pinned=True),
        TabItem("甲", key="a"),
        TabItem("乙", key="b"),
        TabItem("丙", key="c"),
    ],
    selected_index=2,
)
check("重排前激活", tabs.active_key, "b")
check("普通拖到丙之后", tabs.reorder("a", "c", "after"), True)
check("重排结果", [i.key for i in tabs.items], ["p", "b", "c", "a"])
check("on_reorder 收到新顺序", ("reorder", ["p", "b", "c", "a"]) in events, True)
check("激活标签跟着走", tabs.active_key, "b")
check("下标左移派发 on_change", ("change", 1) in events, True)
events.clear()
check("跨区拖拽被拒绝", tabs.reorder("a", "p", "after"), False)
check("跨区后顺序不变", [i.key for i in tabs.items], ["p", "b", "c", "a"])
check("固定拖出被拒绝", tabs.reorder("p", "a", "before"), False)
check("拒绝时不派发 on_reorder", events, [])
check("重排到同位置返回 False", tabs.reorder("b", "b", "before"), False)

section("组件状态：关闭与右 / 左邻激活")
events.clear()
tabs = make_tabs(
    tabs=[
        TabItem("固定", key="p", pinned=True, closable=False),
        TabItem("甲", key="a"),
        TabItem("乙", key="b"),
        TabItem("丙", key="c"),
    ],
    selected_index=2,
)
check("关当前激活（乙）→ 右邻丙", tabs.close_tab("b"), True)
check("剩余顺序", [i.key for i in tabs.items], ["p", "a", "c"])
check("右邻上位（原下标 2 夹到 2）", (tabs.active_key, tabs.active_index), ("c", 2))
check("on_change 派发到 2", ("change", 2) in events, True)
check("on_close 收到被关下标", ("close", "b", 2) in events, True)
events.clear()
check("关最后一个激活（丙）→ 左邻甲", tabs.close_tab("c"), True)
check("左邻上位", (tabs.active_key, tabs.active_index), ("a", 1))
check("关闭固定不可关闭项被拒绝", tabs.close_tab("p"), False)
check("顺序不变", [i.key for i in tabs.items], ["p", "a"])

events.clear()
tabs = make_tabs(
    tabs=[TabItem("甲", key="a"), TabItem("乙", key="b"), TabItem("丙", key="c")],
    selected_index=2,
)
check("关前面的非激活标签", tabs.close_tab("a"), True)
check("激活键不变但下标左移", (tabs.active_key, tabs.active_index), ("c", 1))
check("下标变化派发 on_change", ("change", 1) in events, True)

section("组件状态：on_close 返回 False 拦截")
events.clear()
tabs = make_tabs(
    tabs=[
        TabItem("甲", key="a"),
        TabItem("草稿", key="draft"),
        TabItem("丙", key="c"),
    ],
    selected_index=0,
    on_close=lambda item, index: False if item.key == "draft" else None,
)
check("被拦截时 close_tab 返回 False", tabs.close_tab("draft"), False)
check("被拦截后标签仍在", [i.key for i in tabs.items], ["a", "draft", "c"])
events.clear()
tabs = make_tabs(
    tabs=[TabItem("甲", key="a"), TabItem("草稿", key="draft"), TabItem("丙", key="c")],
    selected_index=0,
    on_close=lambda item, index: False if item.key == "draft" else None,
)
# 右键「关闭其他」：草稿在别处被拦截、其余照关；当前激活还在
tabs._open_menu("a", SimpleNamespace(global_position=SimpleNamespace(x=10, y=10)))
tabs._menu_action("close_others")
check("批量关闭跳过被拦截项", [i.key for i in tabs.items], ["a", "draft"])
check("关闭后菜单收起", tabs._menu_open, False)

section("组件状态：右键菜单动作")
tabs = make_tabs(
    tabs=[
        TabItem("甲", key="a"),
        TabItem("乙", key="b"),
        TabItem("丙", key="c"),
        TabItem("丁", key="d"),
    ],
    selected_index=1,
)
events.clear()
tabs._open_menu("b", SimpleNamespace(global_position=SimpleNamespace(x=300, y=200)))
check(
    "菜单打开记录锚点",
    (tabs._menu_open, tabs._menu_key, tabs._menu_x, tabs._menu_y),
    (True, "b", 300.0, 200.0),
)
tabs._menu_action("close_right")
check("关闭右侧", [i.key for i in tabs.items], ["a", "b"])
events.clear()
tabs._open_menu("b", SimpleNamespace(global_position=SimpleNamespace(x=300, y=200)))
tabs._menu_action("close_left")
check("关闭左侧", [i.key for i in tabs.items], ["b"])
check("剩下单个标签", tabs.active_key, "b")
check(
    "单标签菜单：其他 / 右 / 左都禁用",
    (
        menu_state([i.key for i in tabs.items], 0, set()).close_others,
        menu_state([i.key for i in tabs.items], 0, set()).close_right,
        menu_state([i.key for i in tabs.items], 0, set()).close_left,
    ),
    (True, True, True),
)
events.clear()
tabs._open_menu("b", SimpleNamespace(global_position=SimpleNamespace(x=300, y=200)))
tabs._menu_action("pin")
check(
    "菜单固定当前", (tabs.items[0].pinned, ("pin", "b", True) in events), (True, True)
)
check("菜单动作后自动收起", (tabs._menu_open, tabs._menu_key), (False, None))

section("组件状态：全部关闭与空态")
events.clear()
tabs = make_tabs(tabs=[TabItem("甲", key="a")], selected_index=0)
check("关闭最后一个标签", tabs.close_tab("a"), True)
check("空列表激活 -1", (tabs.items, tabs.active_index, tabs.active_key), ([], -1, None))
check("空列表派发 on_change(-1)", ("change", -1) in events, True)
tabs.add_tab(TabItem("新开", key="fresh"))
check("空态后新建并选中", (tabs.active_key, tabs.active_index), ("fresh", 0))
check("新建派发 on_change(0)", ("change", 0) in events, True)

section("组件状态：静音 / 更新 / 新建 / 替换")
events.clear()
tabs = make_tabs(tabs=[TabItem("会议", key="meet", audible=True)])
check("初始未静音", tabs.items[0].is_muted, False)
check("切换静音返回新状态", tabs.toggle_mute("meet"), True)
check("静音状态写回", tabs.items[0].is_muted, True)
check("on_mute_change 回调", ("mute", "meet", True) in events, True)
check("未知 key 切换静音返回 None", tabs.toggle_mute("nope"), None)
events.clear()
check("update_tab 成功", tabs.update_tab("meet", is_loading=True, is_unread=True), True)
check(
    "update_tab 写回", (tabs.items[0].is_loading, tabs.items[0].is_unread), (True, True)
)
check("update_tab 未知 key", tabs.update_tab("nope", title="x"), False)
try:
    tabs.update_tab("meet", key="other")
    key_error = "no-error"
except ValueError:
    key_error = "ValueError"
check("update_tab 禁止改 key", key_error, "ValueError")

tabs = make_tabs(tabs=[TabItem("固定", key="p", pinned=True), TabItem("普通", key="a")])
new_item = tabs.add_tab(TabItem("普通 2", key="b", pinned=False), select=False)
check("新建追加到普通区末尾", [i.key for i in tabs.items], ["p", "a", "b"])
check("select=False 不切换", tabs.active_key, "p")
added_pin = tabs.add_tab(TabItem("固定 2", pinned=True), select=True)
check("new without key 自动生成 key", bool(added_pin.key), True)
check(
    "固定新建插在固定区末尾",
    [i.key for i in tabs.items],
    ["p", added_pin.key, "a", "b"],
)
check("新建默认选中", tabs.active_key, added_pin.key)
try:
    tabs.add_tab(TabItem("重复", key="a"))
    dup = "no-error"
except ValueError:
    dup = "ValueError"
check("重复 key 抛 ValueError", dup, "ValueError")

tabs.set_tabs([TabItem("一", key="x"), TabItem("二", key="y")], selected_index=1)
check(
    "set_tabs 整体替换",
    ([i.key for i in tabs.items], tabs.active_key),
    (["x", "y"], "y"),
)

section("密度与逐项宽度（tab_height / TabItem.width）")
dense = make_tabs(tab_height=32)
check("紧凑：栏总高 = 标签高 + 1px 底线", dense._strip_height, 33)
check("紧凑：箭头 / 新建命中盒跟着收", dense._button_height, 28)
check("紧凑：关闭盒不超标签高（24 保持）", dense._close_box, 24)
check("紧凑：分隔线仍居中于 32 高", dense._divider_height, 20)
regular = make_tabs()
check("常规：栏总高 37（36 + 1px 底线）", regular._strip_height, 37)
check(
    "常规：按钮 / 关闭盒与改前一致",
    (regular._button_height, regular._close_box),
    (28, 24),
)
wide = make_tabs(
    tabs=[TabItem("双名", key="d", width=260), TabItem("甲", key="a")], tab_width=180
)
check("TabItem.width 覆盖固定宽", wide._width_of(wide.items[0]), 260.0)
check("未覆盖的标签仍按 tab_width", wide._width_of(wide.items[1]), 180.0)
check(
    "布局按各自宽度排（pad 4 + 260 + gap 2）",
    wide._layout().positions["a"],
    4.0 + 260 + 2,
)
check("总宽含覆盖宽度", wide._layout().total_width, 4 + 260 + 2 + 180 + 4)

section("仅标签栏（content_height=None）")
strip_only = make_tabs(content_height=None)
check(
    "content_height=None 时不构建内容区",
    strip_only._build_body(lambda k, **kw: k),
    None,
)
with_body = make_tabs(content_height=140)
check(
    "有内容区时仍构建面板容器",
    type(with_body._build_body(lambda k, **kw: k)).__name__,
    "Container",
)

section("自定义右键菜单（menu_items）")
fired: list[str] = []
custom = make_tabs(
    tabs=[TabItem("甲", key="a"), TabItem("乙", key="b")],
    menu_items=lambda item, index: [
        TabMenuItem("复制路径", on_click=lambda: fired.append(f"copy:{item.key}")),
        None,
        TabMenuItem("删除", disabled=True),
    ],
)
custom._open_menu("a", SimpleNamespace(global_position=SimpleNamespace(x=10, y=10)))
panel, height = custom._build_menu(0, lambda key, **kw: key)
rows = panel.content.controls
check("自定义菜单行数（含分隔线）", len(rows), 3)
check(
    "自定义菜单高度按行算（上下留白 + 2 行 + 1 分隔）",
    height,
    2 * MENU_PAD + 2 * MENU_ITEM_HEIGHT + MENU_SEP_HEIGHT,
)
check("可用项挂了点击回调", rows[0].on_click is not None, True)
check("禁用项没有点击回调", rows[2].on_click is None, True)
rows[0].on_click(None)
check("点击后执行条目回调", fired, ["copy:a"])
check("点击后菜单收起", (custom._menu_open, custom._menu_key), (False, None))
plain = make_tabs(tabs=[TabItem("甲", key="a"), TabItem("乙", key="b")])
panel_d, height_d = plain._build_menu(0, lambda key, **kw: key)
check(
    "未给 menu_items 仍是内置五项 + 1 分隔",
    (len(panel_d.content.controls), height_d),
    (6, MENU_HEIGHT),
)
check(
    "未给 menu_items 时菜单项仍走内置动作（工具条关闭右侧可用）",
    panel_d.content.controls[2].on_click is not None,
    True,
)

section("跨实例拖放（共享 drag_group）")
drop_events: list[tuple[str, int]] = []
left_tabs = make_tabs(
    tabs=[TabItem("甲", key="a"), TabItem("乙", key="b")],
    drag_group="split",
    on_tab_drop=lambda key, index: drop_events.append((key, index)),
)
right_tabs = make_tabs(
    tabs=[TabItem("丙", key="c"), TabItem("丁", key="d")],
    drag_group="split",
    on_tab_drop=lambda key, index: drop_events.append((key, index)),
)
check(
    "共享 drag_group 的两个实例使用同一拖拽组",
    left_tabs._zone_group(False),
    right_tabs._zone_group(False),
)
check(
    "固定区与普通区仍隔离",
    left_tabs._zone_group(True) == left_tabs._zone_group(False),
    False,
)
isolated_a = make_tabs(tabs=[TabItem("甲", key="a")])
isolated_b = make_tabs(tabs=[TabItem("乙", key="b")])
check(
    "未设置 drag_group 的实例各自独立",
    isolated_a._zone_group(False) == isolated_b._zone_group(False),
    False,
)


def drop_ev(key: str, x: float) -> SimpleNamespace:
    return SimpleNamespace(
        src=SimpleNamespace(data=key),
        local_position=SimpleNamespace(x=x),
    )


events.clear()
drop_events.clear()
right_tabs._on_move("d", drop_ev("a", -100))
check("外部标签悬停目标左侧 → 前插指示", (right_tabs._drop_key, right_tabs._drop_side), ("d", "before"))
right_tabs._on_accept("d", drop_ev("a", -100))
check("外部标签落在目标前 → 回调插入下标", drop_events, [("a", 1)])
check(
    "拖放后清空拖拽态",
    (right_tabs._drop_key, right_tabs._drop_side, right_tabs._drop_blank),
    (None, None, False),
)
drop_events.clear()
right_tabs._on_accept("d", drop_ev("b", 100))
check("外部标签落在目标后 → 回调插入下标", drop_events, [("b", 2)])
drop_events.clear()
right_tabs._on_blank_accept(SimpleNamespace(src=SimpleNamespace(data="a")))
check("外部标签落在空白区 → 回调末尾下标", drop_events, [("a", 2)])
right_tabs._on_blank_move(SimpleNamespace(src=SimpleNamespace(data="a")))
check("外部标签悬停空白区 → 空白高亮态", right_tabs._drop_blank, True)
right_tabs._on_blank_move(SimpleNamespace(src=SimpleNamespace(data="d")))
check("本实例标签悬停空白区不进入外部高亮", right_tabs._drop_blank, False)

drop_events.clear()
local_only = make_tabs(
    tabs=[TabItem("甲", key="a"), TabItem("乙", key="b")],
    on_tab_drop=lambda key, index: drop_events.append((key, index)),
)
local_only._on_accept("b", drop_ev("x", -10))
check("未设置 drag_group 时忽略其他实例的标签", drop_events, [])
check(
    "未设置 drag_group 时也不显示外部空白高亮",
    (local_only._on_blank_move(SimpleNamespace(src=SimpleNamespace(data="x"))), local_only._drop_blank)[-1],
    False,
)
events.clear()
local_reorder = make_tabs(tabs=[TabItem("甲", key="a"), TabItem("乙", key="b"), TabItem("丙", key="c")])
local_reorder._on_blank_accept(SimpleNamespace(src=SimpleNamespace(data="a")))
check("同栏标签落到空白区 → 追加到末尾", ("reorder", ["b", "c", "a"]) in events, True)
check(
    "同栏拖拽仍走 on_reorder 不触发 on_tab_drop",
    drop_events,
    [],
)
# 回归：跨实例拖放的空白区 DragTarget 必须留在 Stack 内部（定位容器里），
# 不能包在 viewport 外层 —— Flet/Flutter 下会让标签栏视口宽度塌成 0，拆分时
# 两侧标签全部看不见。
strip = left_tabs._build_strip(lambda k, **kw: k)
row_controls = strip.content.controls
viewport = next(
    c for c in row_controls if getattr(c, "on_size_change", None) is not None
)
check("跨实例拖放时视口仍是 Row 直接子项 Container", type(viewport).__name__, "Container")
stack = viewport.content.content
blank = stack.controls[0]
check("空白区定位容器内放了 DragTarget", type(blank.content).__name__, "DragTarget")
check(
    "空白区 DragTarget 与标签共用共享拖拽组",
    blank.content.group,
    left_tabs._zone_group(False),
)

# ---------------------------------------------------------------------------
print()
if _fails:
    print(f"FAILED {len(_fails)} / {_passed + len(_fails)}")
    for item in _fails:
        print(f"  - {item}")
    raise SystemExit(1)
print(f"全部 {_passed} 项通过")
