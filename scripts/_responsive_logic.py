"""响应式引擎契约测试：断点、档位、跨档重绘与两个组件的重排行为。

断言的取向与配色那套一致 —— 不写"某个宽度必须得到某个数字"这种一看就懂但
改一次就废的东西，而是写**不变量**：

* 断点表必须与 ``flet.ResponsiveRow`` 的默认表逐项相同 —— 两套边界错位会让
  「栅格已经换列、页面还以为自己是窄屏」，这是最难查的一类布局 bug；
* ``size_class`` 单调不减、边界左闭右开 —— 窗口只能变宽变窄，档位不该来回抖；
* 跨档才通知 —— 拖动窗口时每像素重绘一次会把界面拖成幻灯片；
* 栅格列数永远落在 ``[1, max_cols]``、子项跨度恒为 1 —— 这保证"一行 n 格等宽"；
* 组件在自己的宽度跨档时重排、同档内不重排 —— 前者是需求，后者是性能。

用法::

    python scripts/_responsive_logic.py
"""

from __future__ import annotations

import dataclasses
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402

from ui.core import responsive as r  # noqa: E402
from ui.core import tokens  # noqa: E402
from ui.display.descriptions import Descriptions  # noqa: E402
from ui.layout.grid import Grid, fit_columns  # noqa: E402
from ui.layout.page import (  # noqa: E402
    PageLayout,
    _layout_for,
    _should_set_width,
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


def ok(name: str, cond: bool, detail: str = "") -> None:
    check(f"{name}{(' ' + detail) if detail else ''}", bool(cond), True)




# ---------------------------------------------------------------------------
print("-- 断点表与 flet 同源 --")
# ---------------------------------------------------------------------------
#: flet 的默认断点表（ResponsiveRow.breakpoints 的默认值）。
#: 键是 ``ResponsiveRowBreakpoint`` 枚举，值取 ``.value`` 才是我们用的字符串。
flet_bp = {bp.value: int(px) for bp, px in ft.ResponsiveRow().breakpoints.items()}
check("BREAKPOINT 的键与 flet 完全一致", tuple(tokens.BREAKPOINT), tuple(flet_bp))
check(
    "BREAKPOINT 的值与 flet 逐项相同",
    dict(tokens.BREAKPOINT),
    flet_bp,
)
_bps = list(tokens.BREAKPOINT.values())
ok("断点严格递增（无并列值）", all(b > a for a, b in zip(_bps, _bps[1:])))
check("xs 从 0 开始", tokens.BREAKPOINT["xs"], 0)


# ---------------------------------------------------------------------------
print()
print("-- size_class：三档、单调、边界左闭右开 --")
# ---------------------------------------------------------------------------
check("SIZE_CLASSES 由窄到宽", r.SIZE_CLASSES, ("compact", "medium", "expanded"))
check("COLUMNS 是 M3 的 4 / 8 / 12", r.COLUMNS, {"compact": 4, "medium": 8, "expanded": 12})
check("每个档位都有列数", sorted(r.COLUMNS), sorted(r.SIZE_CLASSES))

md = tokens.BREAKPOINT["md"]
xl = tokens.BREAKPOINT["xl"]
check("md-1 是 compact", r.size_class(md - 1), "compact")
check("md 是 medium（边界归宽的那档）", r.size_class(md), "medium")
check("xl-1 是 medium", r.size_class(xl - 1), "medium")
check("xl 是 expanded", r.size_class(xl), "expanded")

widths = list(range(0, 2000, 7))
classes = [r.SIZE_CLASSES.index(r.size_class(w)) for w in widths]
ok("宽度递增时档位不回头（单调不减）", all(b >= a for a, b in zip(classes, classes[1:])))
ok("三档都能到达", set(classes) == {0, 1, 2})

for bad in (None, "", "abc", -1, float("nan")):
    ok(f"非法宽度 {bad!r} 不抛并退回默认假设",
       r.size_class(bad) == "expanded")


# ---------------------------------------------------------------------------
print()
print("-- pick / resolve：缺档沿窄档继承 --")
# ---------------------------------------------------------------------------
check("窄档取值", r.pick(600, compact=1, medium=2, expanded=3), 1)
check("中档取值", r.pick(900, compact=1, medium=2, expanded=3), 2)
check("宽档取值", r.pick(1400, compact=1, medium=2, expanded=3), 3)
check("没给中档时继承窄档", r.pick(900, compact=1, expanded=3), 1)
check("没给宽档时继承中档", r.pick(1400, compact=1, medium=2), 2)
check("只给窄档就三档同值", r.pick(1400, compact=1), 1)

check("resolve 标量原样返回", r.resolve(2, 1400), 2)
check("resolve 字典取当前档", r.resolve({"compact": 1, "expanded": 3}, 600), 1)
check("resolve 字典取宽档", r.resolve({"compact": 1, "expanded": 3}, 1400), 3)
check("resolve 字典缺档继承", r.resolve({"compact": 1, "expanded": 3}, 900), 1)
check("resolve 大小写与空格容错", r.resolve({" Expanded ": 5}, 1400), 5)


# ---------------------------------------------------------------------------
print()
print("-- adaptive_field：表单字段的统一响应式决策 --")
# ---------------------------------------------------------------------------
check("宽屏横排固定宽", r.adaptive_field(False, 300, compact=False), (False, False))
check("宽屏纵排固定宽", r.adaptive_field(True, 300, compact=False), (True, False))
check("宽屏 width=None 铺满", r.adaptive_field(False, None, compact=False), (False, True))
check("compact 自动纵排并铺满", r.adaptive_field(False, 300, compact=True), (True, True))
check("compact 显式纵排仍铺满", r.adaptive_field(True, 300, compact=True), (True, True))
check("compact width=None 仍铺满", r.adaptive_field(False, None, compact=True), (True, True))

r.reset()
r.update(700, 900)
ok("is_compact() 读当前 viewport（700）", r.is_compact())
r.update(1400, 900)
ok("is_compact() 读当前 viewport（1400）不误报", not r.is_compact())
ok("is_compact(width) 显式宽度优先", r.is_compact(600) and not r.is_compact(900))
r.reset()

print()
print("-- use_page_size：页面尺寸上报 → 档位 --")


class _PageSize:
    """假的 ``ft.Size``（``ft.use_page_size`` 的 select 只读 width）。"""

    def __init__(self, width: float | None) -> None:
        self.width = width


check("页面未布局（0）退回默认宽屏假设", r._page_width(_PageSize(0)), r._DEFAULT_WIDTH)
check("页面未布局（None）不误报 compact", r._page_is_compact(_PageSize(None)), False)
check("700 → compact", r._page_is_compact(_PageSize(700)), True)
check("900 → 非 compact", r._page_is_compact(_PageSize(900)), False)
check("1400 → 非 compact", r._page_is_compact(_PageSize(1400)), False)

from _harness import build  # noqa: E402 - 无页面构建工具（scripts 在 sys.path）


@ft.component
def _compact_probe() -> ft.Text:
    return ft.Text(value="c" if r.use_compact() else "e")


r.update(700, 900)
check(
    "无页面环境下 use_compact 退回全局状态（compact）",
    build(_compact_probe).value,
    "c",
)
r.update(1400, 900)
check(
    "无页面环境下 use_compact 退回全局状态（expanded）",
    build(_compact_probe).value,
    "e",
)
r.reset()


# ---------------------------------------------------------------------------
print()
print("-- at_least --")
# ---------------------------------------------------------------------------
ok("恰好等于断点算达到", r.at_least(tokens.BREAKPOINT["lg"], "lg"))
ok("差 1px 不算达到", not r.at_least(tokens.BREAKPOINT["lg"] - 1, "lg"))
ok("未知断点名返回 False 而不是抛", not r.at_least(2000, "huge"))
ok("断点名大小写不敏感", r.at_least(2000, "LG"))


# ---------------------------------------------------------------------------
print()
print("-- 只在跨档时通知（性能契约） --")
# ---------------------------------------------------------------------------
r.reset()
calls: list[str] = []
_unsub = r.responsive_state().subscribe(lambda *_a: calls.append("notify"))

r.update(1400, 900)
check("同档内多次 update 不通知", len(calls), 0)

r.update(1399, 900)
r.update(1300, 900)
r.update(1250, 900)
check("一路缩到 1250 仍在 expanded，不通知", len(calls), 0)

r.update(1100, 900)
check("跨到 medium 通知一次", len(calls), 1)
check("状态已更新", r.responsive_state().size_class, "medium")

r.update(1090, 900)
r.update(1000, 900)
check("medium 内部继续缩放，不再通知", len(calls), 1)

r.update(700, 900)
check("跨到 compact 再通知一次", len(calls), 2)
check("viewport 反映最新宽度", r.viewport().width, 700)

r.update(700, 500)
check("只改高度不通知", len(calls), 2)
check("高度已记录", r.viewport().height, 500)

_unsub()
r.update(1400, 900)
check("退订后不再通知", len(calls), 2)

r.reset()
check("reset 回到 expanded", r.responsive_state().size_class, "expanded")
check("reset 清掉 viewport", (r.viewport().width, r.viewport().height), (1280, 800))
check("响应式单例是同一个对象", r.responsive_state() is r.responsive_state(), True)


# ---------------------------------------------------------------------------
print()
print("-- fit_columns：放得下几格 --")
# ---------------------------------------------------------------------------
check("窄到只剩一格", fit_columns(200, 260, 16, 4), 1)
check("刚好两格", fit_columns(260 * 2 + 16, 260, 16, 4), 2)
check("差 1px 放不下两格", fit_columns(260 * 2 + 15, 260, 16, 4), 1)
check("上限 max_cols 生效", fit_columns(4000, 260, 16, 4), 4)
check("0 宽也给一格（不是 0）", fit_columns(0, 260, 16, 4), 1)
check("min_col_width 非法时退回 max_cols", fit_columns(800, 0, 16, 3), 3)

counts = [fit_columns(w, 240, 16, 5) for w in range(0, 2400, 10)]
ok("宽度增加时格数不减", all(b >= a for a, b in zip(counts, counts[1:])))
ok("格数始终在 [1, max_cols]", all(1 <= n <= 5 for n in counts))


# ---------------------------------------------------------------------------
print()
print("-- Grid：列数下发、子项跨度 --")
# ---------------------------------------------------------------------------
g = Grid(min_col_width=200, max_cols=4, controls=[ft.Text(str(i)) for i in range(6)])
check("columns 的键覆盖全部断点", tuple(g.columns), tuple(tokens.BREAKPOINT))
check("每档列数都在 [1, max_cols]", all(1 <= n <= 4 for n in g.columns.values()), True)
check("窄屏一格", g.columns["xs"], 1)
ok("宽屏多于窄屏", g.columns["xxl"] > g.columns["xs"])
check("子项全部占一格", [c.col for c in g.controls], [1] * 6)
check("断点表用的是框架那份", g.breakpoints, dict(tokens.BREAKPOINT))
check("间距同时作为行距", (g.spacing, g.run_spacing), (16, 16))

explicit = ft.Container(col=2, content=ft.Text("wide"))
g2 = Grid(min_col_width=160, max_cols=3, controls=[ft.Text("a"), explicit])
check("子项自己声明的跨度不被覆盖", explicit.col, 2)
check("没声明的仍然是 1", g2.controls[0].col, 1)

g3 = Grid(per_row={"compact": 1, "expanded": 3}, controls=[ft.Text("a")])
check("per_row 字典：窄档继承到中档", (g3.columns["xs"], g3.columns["sm"], g3.columns["md"]), (1, 1, 1))
check("per_row 字典：宽档生效", (g3.columns["xl"], g3.columns["xxl"]), (3, 3))

g4 = Grid(per_row={"xs": 2, "lg": 3}, controls=[ft.Text("a")])
check("per_row 也接受断点名", (g4.columns["xs"], g4.columns["lg"]), (2, 3))
check("per_row 整数对所有档位生效", set(Grid(per_row=2, controls=[]).columns.values()), {2})
check("max_cols 小于 1 时也不会出 0 列", min(Grid(min_col_width=100, max_cols=0, controls=[]).columns.values()) >= 1, True)


# ---------------------------------------------------------------------------
print()
print("-- PageLayout：纯函数折算三档的内边距 / 限宽 / 页头排布 --")
# ---------------------------------------------------------------------------
xl = tokens.BREAKPOINT["xl"]
md = tokens.BREAKPOINT["md"]

wide_cls, wide_pad, wide_limit, wide_compact = _layout_for(
    xl + 100, None, "content", has_actions=True
)
check("宽档 → expanded", wide_cls, "expanded")
check("宽档内边距 32", wide_pad, ft.Padding.all(32))
check("宽档限宽取 content 上限", wide_limit, tokens.CONTENT_MAX["content"])
check("宽档有操作时页头不折行", wide_compact, False)

mid_cls, mid_pad, mid_limit, mid_compact = _layout_for(
    md + 10, None, "content", has_actions=True
)
check("中档 → medium", mid_cls, "medium")
check("中档内边距 24", mid_pad, ft.Padding.all(24))
check("中档有操作时页头不折行", mid_compact, False)
check(
    "中档限宽按可用宽度让位并量化 8px",
    mid_limit,
    ((md + 10 - 48) // 8) * 8,
)

narrow_w = md - 10
narrow_cls, narrow_pad, narrow_limit, narrow_compact = _layout_for(
    narrow_w, None, "content", has_actions=True
)
check("窄档 → compact", narrow_cls, "compact")
check("窄档内边距 16", narrow_pad, ft.Padding.all(16))
check("窄档且有操作时页头折成 Column（header_compact=True）", narrow_compact, True)
check(
    "窄档限宽自动让位到可用宽度（不再溢出）",
    narrow_limit,
    ((narrow_w - 32) // 8) * 8,
)
ok("窄档限宽确实小于 content 上限", narrow_limit < tokens.CONTENT_MAX["content"])
check(
    "compact 但没有 actions 时页头不折行",
    _layout_for(narrow_w, None, None, has_actions=False)[3],
    False,
)

quant = _layout_for(1000, None, "content")[2]
check("限宽取 8px 整数倍（量化，避免每像素重绘）", quant % 8, 0)
check("同一 8px 桶内限宽不变", _layout_for(1003, None, "content")[2], quant)
ok("跨过 8px 桶限宽才变", _layout_for(1009, None, "content")[2] != quant)

explicit_pad = ft.Padding.all(7)
check(
    "显式给的内边距不被档位覆盖（宽档）",
    _layout_for(xl + 100, explicit_pad, None)[1],
    explicit_pad,
)
check(
    "显式给的内边距不被档位覆盖（窄档）",
    _layout_for(500, explicit_pad, None)[1],
    explicit_pad,
)
check(
    "显式内边距也参与限宽的可用宽度",
    _layout_for(600, explicit_pad, "reading")[2],
    ((600 - 14) // 8) * 8,
)

check(
    "未量到宽度时 limit 先按 reading 上限",
    _layout_for(None, None, "reading")[2],
    tokens.CONTENT_MAX["reading"],
)
check(
    "宽屏 reading 取上限",
    _layout_for(2000, None, "reading")[2],
    tokens.CONTENT_MAX["reading"],
)
check(
    "窄容器上 reading 上限自然让位（min 的结果，不是特判）",
    _layout_for(600, None, "reading")[2],
    ((600 - 32) // 8) * 8,
)
ok(
    "让位后确实小于 reading 上限",
    _layout_for(600, None, "reading")[2] < tokens.CONTENT_MAX["reading"],
)
check("max_content_width 可用像素值", _layout_for(2000, None, 800)[2], 800)
check("max_content_width=None 不限宽", _layout_for(1000, None, None)[2], None)

check(
    "首次上报：视口猜成宽档但自身是窄容器 → 写 width",
    _should_set_width(None, 600, None, None, guess_width=1400, has_actions=True),
    True,
)
check(
    "同一档内拖动且不限宽 → 不写 width",
    _should_set_width(900, 901, None, None, guess_width=1400),
    False,
)
check(
    "跨档 → 写 width",
    _should_set_width(900, 700, None, None, guess_width=1400),
    True,
)
check(
    "同档且 8px 量化后的限宽不变 → 不写 width",
    _should_set_width(900, 901, None, "wide", guess_width=1400),
    False,
)
check(
    "同档但 8px 量化后的限宽变化 → 写 width",
    _should_set_width(900, 908, None, "wide", guess_width=1400),
    True,
)
check(
    "首次上报恰好命中上限且同档 → 不写 width",
    _should_set_width(None, 2000, None, "content", guess_width=1400),
    False,
)

# 组件快照冒烟：初始渲染（尚未量到自身宽度，档位按视口猜）
r.update(1400, 900)
wide_ui = build(
    lambda: PageLayout(
        title="标题",
        subtitle="副标题",
        actions=[ft.Button("操作")],
        controls=[ft.Text("内容")],
        max_content_width="content",
        spacing=18,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        bgcolor="#123456",
    )
)
ok("初始渲染得到根 Container", isinstance(wide_ui, ft.Container))
check("宽档初始 padding 32", wide_ui.padding, ft.Padding.all(32))
check("expand=None 默认 True", wide_ui.expand, True)
check("bgcolor 透传到根 Container", wide_ui.bgcolor, "#123456")
ok("根 Container 挂了 on_size_change", wide_ui.on_size_change is not None)
ok("要求限宽时外层套居中 Row", isinstance(wide_ui.content, ft.Row))
wide_row = wide_ui.content
check(
    "居中 Row：水平居中 + 纵向拉伸 + expand",
    (wide_row.alignment, wide_row.vertical_alignment, wide_row.expand),
    (ft.MainAxisAlignment.CENTER, ft.CrossAxisAlignment.STRETCH, True),
)
wide_inner = wide_row.controls[0]
ok("Row 内是限宽 Container", isinstance(wide_inner, ft.Container))
check("初始未量宽时限宽容器取上限", wide_inner.width, tokens.CONTENT_MAX["content"])
ok("限宽容器内是内容 Column", isinstance(wide_inner.content, ft.Column))
wide_col = wide_inner.content
check(
    "内容 Column：spacing / 对齐 / 滚动 / expand",
    (wide_col.spacing, wide_col.horizontal_alignment, wide_col.scroll, wide_col.expand),
    (18, ft.CrossAxisAlignment.STRETCH, ft.ScrollMode.AUTO, True),
)
check("Column 依次是页头 + 内容", len(wide_col.controls), 2)
ok("宽档页头是 Row", isinstance(wide_col.controls[0], ft.Row))
wide_title_block = wide_col.controls[0].controls[0]
wide_title = wide_title_block.controls[0]
check(
    "标题单行省略",
    (wide_title.no_wrap, wide_title.overflow, wide_title.size),
    (True, ft.TextOverflow.ELLIPSIS, 20),
)
wide_subtitle = wide_title_block.controls[1]
check(
    "副标题单行省略",
    (wide_subtitle.no_wrap, wide_subtitle.overflow, wide_subtitle.size),
    (True, ft.TextOverflow.ELLIPSIS, 14),
)

r.update(600, 900)
narrow_ui = build(
    lambda: PageLayout(
        title="标题",
        subtitle="副标题",
        actions=[ft.Button("操作")],
        controls=[ft.Text("内容")],
        max_content_width="reading",
    )
)
check("窄档初始 padding 16", narrow_ui.padding, ft.Padding.all(16))
ok("窄档仍套限宽 Row", isinstance(narrow_ui.content, ft.Row))
narrow_row = narrow_ui.content
narrow_col = narrow_row.controls[0].content
ok("窄档 + 有操作时页头折成 Column", isinstance(narrow_col.controls[0], ft.Column))
narrow_header = narrow_col.controls[0]
check("折行页头两段：标题块 + 操作行", len(narrow_header.controls), 2)
ok("操作行是 wrap Row", isinstance(narrow_header.controls[1], ft.Row))
check("折行后标题块不再 expand", narrow_header.controls[0].expand, False)
check(
    "窄档初始未量宽时仍先按 reading 上限",
    narrow_row.controls[0].width,
    tokens.CONTENT_MAX["reading"],
)

plain_ui = build(lambda: PageLayout(title="标题", controls=[ft.Text("内容")]))
check("max_content_width=None 不套居中 Row", isinstance(plain_ui.content, ft.Column), True)
check("无操作时页头仍是 Row", isinstance(plain_ui.content.controls[0], ft.Row), True)

no_header_ui = build(lambda: PageLayout(controls=[ft.Text("内容")]))
check(
    "无标题无操作时页头不渲染，只剩内容",
    len(no_header_ui.content.controls),
    1,
)
check(
    "显式 padding 优先于档位（组件）",
    build(lambda: PageLayout(padding=ft.Padding.all(7))).padding,
    ft.Padding.all(7),
)
check("expand=False 原样保留", build(lambda: PageLayout(expand=False)).expand, False)
check("expand=int 原样保留", build(lambda: PageLayout(expand=2)).expand, 2)


# ---------------------------------------------------------------------------
print()
print("-- Descriptions：按断点给列数 --")
# ---------------------------------------------------------------------------
_spec = {"compact": 1, "medium": 2, "expanded": 3}
_items = [{"label": "a", "value": "1"}, {"label": "b", "value": "2"}]

r.update(1400)
wide = Descriptions(items=_items, column=_spec)
check("宽档构建 → 三列", wide.column, 3)
r.update(900)
mid = Descriptions(items=_items, column=_spec)
check("中档构建 → 两列", mid.column, 2)
r.update(640)
narrow = Descriptions(items=_items, column=_spec)
check("窄档构建 → 一列", narrow.column, 1)
check("换列数是结构变化，不挂运行期监听", narrow.on_size_change, None)
r.update(1280)

static = Descriptions(items=_items, column=2)
check("给 int 的列数原样生效", static.column, 2)
check("给 int 也不挂监听", static.on_size_change, None)

# 行切分必须跟着列数走：6 个字段、2 列 → 3 行，且末行补满
r.update(900)
mid2 = Descriptions(
    items=[{"label": f"L{i}", "value": f"V{i}"} for i in range(6)], column=_spec
)
check("两列时切成 3 行", [len(row) for row in mid2._rows()], [2, 2, 2])
check("一列时切成 6 行", [len(row) for row in mid2._rows(1)], [1] * 6)


# ---------------------------------------------------------------------------
print()
print("-- 挂载页面：启动宽度与幂等 --")
# ---------------------------------------------------------------------------


class _FakePage:
    """只够 ``apply_responsive`` 用：尺寸、on_resize、run_task。"""

    def __init__(self, width: float, height: float = 800.0) -> None:
        self.width = width
        self.height = height
        self.on_resize = None
        self.tasks: list = []

    def run_task(self, handler: Callable[[], object]) -> None:
        self.tasks.append(handler)


# 启动宽度读不到时（客户端还没布局，page.width 是 0）不能写状态：
# 0 在断点表里是合法值（xs），写进去会把整页判成 compact，然后再跳回宽屏。
r.reset()
r._read(_FakePage(0))
check("宽度 0 不写状态", r.responsive_state().size_class, "expanded")

r._read(_FakePage(900))
check("读到 900 → medium", r.responsive_state().size_class, "medium")

# 幂等：挂两次不该串出两层 on_resize（否则一次拖动会写两次状态）。
r.reset()
page = _FakePage(1400)
r.apply_responsive(page)
first = page.on_resize
r.apply_responsive(page)
check("重复挂载不换处理器", page.on_resize is first, True)
check("挂载后补读任务已排", len(page.tasks), 1)


# ---------------------------------------------------------------------------
print()
print("-- 私有运行时字段不得成为 dataclass 字段 --")
# ---------------------------------------------------------------------------
# ``@ft.control`` 会把带注解的字段变成本控件的属性，而 flet 序列化时会遍历所有
# ``ft.Control`` 类型的字段 —— 私有控件一旦带注解，就会被当成"另一个子控件"再挂
# 一次。于是 Python 侧状态全对、屏幕纹丝不动（补丁打到了那份看不见的副本上）。
# 只看真正的实例字段：flet 1.2 在基类上用 ClassVar 声明 ``_client_writable`` 等
# 运行时规则，它们会出现在 ``__dataclass_fields__`` 里，但不是本类声明的字段。
_FLET_FIELDS = {"_values", "_dirty", "_i", "_c", "_internals"}
for _cls in (Descriptions, Grid):
    _bad = [
        f.name
        for f in dataclasses.fields(_cls)
        if f.name.startswith("_")
        and not f.name.startswith("__")
        and f.name not in _FLET_FIELDS
    ]
    check(f"{_cls.__name__} 没有注解型私有字段", _bad, [])


# ---------------------------------------------------------------------------
print()
print(f"RESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}  (passed={_passed})")
if _fails:
    for line in _fails:
        print("  -", line)
    sys.exit(1)
