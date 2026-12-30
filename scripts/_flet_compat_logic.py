"""flet 1.2 能力契约（不启窗口）。

版本守卫只回答"能不能跑"；这里回答"上游修好的东西真的在"——
observable 原地改动会通知、富文本省略号未被吞、DataTable 默认按需构建、
动画开关 False 不被当成真值、图标可按名字索引、``FletApp.storage_prefix``
可用于嵌入式存储隔离；1.2 起客户端回写受 ``ClientPolicy`` 控管、
``SegmentedButton.selected`` 是 ``set[str]``、``View.on_size_change`` 真的会触发；
1.2.1 起组件重渲染出错不再冻结整页（逐个更新并上报错误）且父先于子调度；
1.2.2 起 ``page.login()`` 的 OAuth 回调只认发起登录的浏览器（桌面端远程 Python
需在浏览器确认），``OAuthState`` 带上绑定字段、``page.login()`` 报出真实 redirect_uri。
任一条退化都会让界面静默变差（不抛异常），所以放进 `check_all` 当环境契约守着。

用法::

    python scripts/_flet_compat_logic.py
"""

from __future__ import annotations

import dataclasses
import inspect
import sys
from dataclasses import dataclass, field
from pathlib import Path

import flet as ft

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ui.version import FLET_MIN, FLET_VERSION, _parse  # noqa: E402

_passes = 0
_fails = 0


def check(name: str, got: object, want: object) -> None:
    global _fails, _passes
    if got == want:
        _passes += 1
        print(f"PASS  {name}")
    else:
        _fails += 1
        print(f"FAIL  {name}: got={got!r} want={want!r}")


print("=== 版本 ===")
check("运行时不低于 1.2.2 下限", _parse(FLET_VERSION) >= _parse(FLET_MIN), True)
check("下限就是正式版 1.2.2", FLET_MIN, "1.2.2")

print()
print("=== 1.2.1 正式版：重渲染容错 ===")
from flet.messaging.session import Session  # noqa: E402 - 1.2.1 新增的调度路径

check("Session 按父先于子调度更新", hasattr(Session, "_Session__depth"), True)
check("单个控件更新抛错不拖垮本轮", hasattr(Session, "_Session__run_update"), True)

print()
print("=== 1.2.2 正式版：OAuth 回调绑定发起浏览器 ===")
try:  # flet-web 随 flet[all] 安装；只装核心包时按缺能力处理，不中断整套检查
    from flet_web.fastapi.oauth_state import OAuthState  # noqa: E402 - 1.2.2 绑定字段
except ImportError:
    OAuthState = None  # type: ignore[assignment,misc]
_oauth_fields: set[str] = (
    {f.name for f in dataclasses.fields(OAuthState)} if OAuthState is not None else set()
)
check(
    "OAuthState 记录发起登录的浏览器",
    {"browser_id", "browser_id_cookie", "own_page"} <= _oauth_fields,
    True,
)
check(
    "OAuthState 支持远程 Python 桌面端确认页",
    {"confirm", "confirm_token", "same_machine"} <= _oauth_fields,
    True,
)
check(
    "page.login() 报出真实 redirect_uri",
    "redirectUrl" in inspect.getsource(ft.Page.login),
    True,
)

print()
print("=== observable 原地改动 ===")


@ft.observable
@dataclass
class Bag:
    items: list[int] = field(default_factory=list)
    meta: dict[str, int] = field(default_factory=dict)


bag = Bag()
seen: list[str | None] = []


def _on_change(_sender: object, name: str | None) -> None:
    seen.append(name)


dispose = bag.subscribe(_on_change)
seen.clear()
bag.items += [1]
check("列表 += 通知订阅者", seen, ["items"])
seen.clear()
bag.meta["n"] = 1
check("字典原地写入通知订阅者", seen, ["meta"])
dispose()

print()
print("=== 渲染契约 ===")
text = ft.Text(
    value="一行会被截断的说明文字",
    spans=[ft.TextSpan("重点")],
    overflow=ft.TextOverflow.ELLIPSIS,
    max_lines=1,
)
check("富文本保留 ELLIPSIS", text.overflow, ft.TextOverflow.ELLIPSIS)
check("富文本 spans 未被吞", len(text.spans), 1)

table = ft.DataTable(columns=[ft.DataColumn(ft.Text("列"))])
check("DataTable 默认按需构建行", table.build_rows_on_demand, True)
check("关闭动画用 False 而非真值", ft.Container(animate=False).animate, False)
check("图标可按名字索引", ft.Icons["HOME"], ft.Icons.HOME)
check("图标名可查询", "HOME" in ft.Icons, True)

print()
print("=== 嵌入式隔离：storage_prefix ===")
check(
    "FletApp 支持 storage_prefix",
    ft.FletApp(storage_prefix="app").storage_prefix,
    "app",
)

print()
print("=== 1.2 客户端回写与集合字段 ===")
check("ClientPolicy 存在", hasattr(ft, "ClientPolicy"), True)
check(
    "selected 允许客户端回写",
    "selected" in ft.SegmentedButton._client_writable,
    True,
)
segmented = ft.SegmentedButton(
    segments=[ft.Segment(value="a"), ft.Segment(value="b")],
    selected={"a"},
)
check("SegmentedButton.selected 收 set", segmented.selected, {"a"})
check("selected 仍是内置 set", isinstance(segmented.selected, set), True)

print()
print("=== 1.2 其它适配点 ===")
check("KeyboardKey 枚举存在", hasattr(ft, "KeyboardKey"), True)
check("KeyboardKey 能与字符串等值比较", ft.KeyboardKey.ESCAPE == "Escape", True)
check("use_page_size 钩子存在", hasattr(ft, "use_page_size"), True)
check(
    "View 声明 on_size_change",
    "on_size_change" in {f.name for f in dataclasses.fields(ft.View)},
    True,
)

print()
print("=== 1.2.0 正式版：组件库直接相关 ===")
check(
    "TextField 支持 clear / blur",
    all(hasattr(ft.TextField, m) for m in ("clear", "blur")),
    True,
)
check(
    "SearchBar / Dropdown 支持 blur",
    all(hasattr(cls, "blur") for cls in (ft.SearchBar, ft.Dropdown)),
    True,
)
scrolling = ft.DataTable(
    columns=[ft.DataColumn(ft.Text("列"))],
    scroll=ft.ScrollMode.AUTO,
    fixed_left_columns=1,
    min_content_width=800,
    fixed_columns_color=ft.Colors.SURFACE_CONTAINER_LOW,
)
check(
    "DataTable 滚动模式字段齐",
    (scrolling.scroll, scrolling.fixed_left_columns, scrolling.min_content_width),
    (ft.ScrollMode.AUTO, 1, 800),
)
dt_fields = {f.name for f in dataclasses.fields(ft.DataTable)}
row_fields = {f.name for f in dataclasses.fields(ft.DataRow)}
check(
    "DataTable 支持 empty / 冻结表头",
    {"empty", "fixed_top_rows", "scroll"} <= dt_fields,
    True,
)
check(
    "DataRow 支持行高 / 装饰 / 点击",
    {"height", "decoration", "on_tap"} <= row_fields,
    True,
)
check("DataColumn.size 枚举可用", hasattr(ft, "DataColumnSize"), True)

import flet_charts as fch  # noqa: E402 - 仅在图表兼容项里懒导入

check(
    "BarChartRod.label 存在（柱顶数值）",
    "label" in {f.name for f in dataclasses.fields(fch.BarChartRod)},
    True,
)
check(
    "BarChartRodStackItem.label 存在",
    "label" in {f.name for f in dataclasses.fields(fch.BarChartRodStackItem)},
    True,
)
check(
    "LineChartData.gradient_area 存在",
    "gradient_area" in {f.name for f in dataclasses.fields(fch.LineChartData)},
    True,
)
check("GaugeChart 可用", hasattr(fch, "GaugeChart"), True)

print()
print("==============================================")
print(f"{_passes} passed, {_fails} failed")
raise SystemExit(1 if _fails else 0)
