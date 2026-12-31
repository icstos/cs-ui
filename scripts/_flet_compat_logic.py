"""flet 1.2 能力契约（不启窗口）。

版本守卫只回答"能不能跑"；这里回答"上游修好的东西真的在"——
observable 原地改动会通知、富文本省略号未被吞、DataTable 默认按需构建、
动画开关 False 不被当成真值、图标可按名字索引、``FletApp.storage_prefix``
可用于嵌入式存储隔离；1.2 起客户端回写受 ``ClientPolicy`` 控管、
``SegmentedButton.selected`` 是 ``set[str]``、``View.on_size_change`` 真的会触发；
1.2.1 起组件重渲染出错不再冻结整页（逐个更新并上报错误）且父先于子调度；
1.2.2 起 ``page.login()`` 的 OAuth 回调只认发起登录的浏览器（桌面端远程 Python
需在浏览器确认），``OAuthState`` 带上绑定字段、``page.login()`` 报出真实 redirect_uri；
1.2.3 是纯修复版（Python API 无变化），补上嵌入 ``FletApp`` 的键盘事件焦点契约：
``page.on_keyboard_event`` 只在焦点位于嵌入应用内或无人持有焦点时收到按键。
任一条退化都会让界面静默变差（不抛异常），所以放进 `check_all` 当环境契约守着。

用法::

    python scripts/_flet_compat_logic.py
"""

from __future__ import annotations

import ast
import dataclasses
import inspect
import logging
import sys
import weakref
from dataclasses import dataclass, field
from pathlib import Path

import flet as ft

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ui.version import FLET_MIN, FLET_VERSION, _parse  # noqa: E402
from ui.core import _flet_compat as compat  # noqa: E402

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
check("运行时不低于 1.2.3 下限", _parse(FLET_VERSION) >= _parse(FLET_MIN), True)
check("下限就是正式版 1.2.3", FLET_MIN, "1.2.3")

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
print("=== 1.2.3 正式版：嵌入键盘焦点契约 ===")
_page_source = " ".join(inspect.getsource(ft.Page).split())
check(
    "on_keyboard_event 声明嵌入 FletApp 的焦点规则",
    "FletApp" in _page_source and "nothing has the focus" in _page_source,
    True,
)
check(
    "点击 / 轻点嵌入应用会拿到焦点",
    "A click or tap in it gives it the focus" in _page_source,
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
print("=== flet 私有能力适配层（_flet_compat） ===")

caps = compat.flet_compat_capabilities(refresh=True)
check(
    "能力探测：当前 flet 私有能力齐全",
    all(caps.to_dict().values()),
    True,
)
check(
    "能力探测：报告字段固定且可 JSON 化",
    sorted(caps.to_dict()),
    sorted([
        "control_identity",
        "control_parent",
        "control_frozen",
        "control_values",
        "structural_fields",
        "component_renderer",
        "renderer_context",
    ]),
)
check("能力报告支持 to_dict", isinstance(caps.to_dict()["control_identity"], bool), True)

print()
print("--- 语义函数：身份迁移 ---")
old_ctrl = ft.Text("old")
new_ctrl = ft.Text("new")
old_id = old_ctrl._i
new_id = new_ctrl._i
check("carry_control_identity 同型迁移成功", compat.carry_control_identity(old_ctrl, new_ctrl), True)
check("carry_control_identity 新控件沿用旧身份", new_ctrl._i, old_id)
check("carry_control_identity 旧控件身份不变", old_ctrl._i, old_id)
check("carry_control_identity 不同型不配对", compat.carry_control_identity(old_ctrl, ft.Container()), False)
check("carry_control_identity 非控件安全返回", compat.carry_control_identity(object(), object()), False)

old_tree = ft.Container(content=ft.Column(controls=[ft.TextField(value="a"), ft.Text("b")]))
new_tree = ft.Container(content=ft.Column(controls=[ft.TextField(value="a2"), ft.Text("b2")]))
old_tree_ids = [
    old_tree._i,
    old_tree.content._i,
    *[item._i for item in old_tree.content.controls],
]
check("carry_control_identities 递归迁移成功", compat.carry_control_identities(old_tree, new_tree), True)
new_tree_ids = [
    new_tree._i,
    new_tree.content._i,
    *[item._i for item in new_tree.content.controls],
]
check("carry_control_identities 全树身份与旧树一致", new_tree_ids, old_tree_ids)

print()
print("--- 语义函数：解冻 / 重绑 / 增量 diff ---")
panel = ft.Container(content=ft.Column(controls=[ft.TextField(value="x")]))
panel_nodes = [panel, panel.content, panel.content.controls[0]]
for node in panel_nodes:
    object.__setattr__(node, "_frozen", True)
check("冻结标记预置生效", all(hasattr(node, "_frozen") for node in panel_nodes), True)
check("unfreeze_overlay_tree 成功", compat.unfreeze_overlay_tree(panel), True)
check("unfreeze_overlay_tree 剥离整棵树冻结标记", any(hasattr(node, "_frozen") for node in panel_nodes), False)
panel.content.controls[0].value = "y"
check("解冻后控件可原地改属性", panel.content.controls[0].value, "y")

root_page = object.__new__(ft.Page)
host_box = ft.Container()
host_box._parent = weakref.ref(root_page)
rebind_panel = ft.Container(
    content=ft.Column(
        controls=[
            ft.Container(on_click=lambda e: None, content=ft.Text("点我")),
            ft.Text("说明"),
        ]
    )
)
rebind_index: weakref.WeakValueDictionary[int, ft.Control] = weakref.WeakValueDictionary()
check(
    "rebind_overlay_parents 成功",
    compat.rebind_overlay_parents(rebind_panel, host_box, rebind_index),
    True,
)
rebind_column = rebind_panel.content
rebind_button = rebind_column.controls[0]
check(
    "父子链逐层重绑到宿主",
    (
        rebind_panel._parent() is host_box,
        rebind_column._parent() is rebind_panel,
        rebind_button._parent() is rebind_column,
    ),
    (True, True, True),
)
check(
    "会话索引按控件身份登记新对象",
    (
        rebind_index.get(rebind_panel._i) is rebind_panel,
        rebind_index.get(rebind_button._i) is rebind_button,
    ),
    (True, True),
)
check("重绑后事件控件可解析 control.page", rebind_button.page is root_page, True)


class _PatchSession:
    """只提供 patch_control 与控件索引的会话桩。"""

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self._Session__index: weakref.WeakValueDictionary[int, ft.Control] = (
            weakref.WeakValueDictionary()
        )

    def patch_control(self, **kwargs: object) -> None:
        self.calls.append(kwargs)


patch_session = _PatchSession()
patch_parent = ft.Container()
patch_ok = compat.patch_overlay_session(
    patch_session,
    prev_control={"left": 0, "top": 0, "bottom": None},
    control={"left": 10, "top": 0, "bottom": None},
    parent=patch_parent,
    path=[],
    frozen=True,
)
check("patch_overlay_session 调用成功", patch_ok, True)
patch_call = patch_session.calls[-1]
check(
    "patch_overlay_session 透传字段快照与参数",
    (
        patch_call["prev_control"],
        patch_call["control"],
        patch_call["parent"] is patch_parent,
        patch_call["path"],
        patch_call["frozen"],
    ),
    (
        {"left": 0, "top": 0, "bottom": None},
        {"left": 10, "top": 0, "bottom": None},
        True,
        [],
        True,
    ),
)
check(
    "overlay_session_index 取到会话索引",
    compat.overlay_session_index(patch_session) is patch_session._Session__index,
    True,
)

print()
print("--- 能力缺失：明确日志 + 安全降级（不半成功） ---")


class _ListLogHandler(logging.Handler):
    """把 WARNING 及以上日志收进列表（替换 loguru sink 的标准库写法）。"""

    def __init__(self, out: list[str]) -> None:
        super().__init__(level=logging.WARNING)
        self.out = out

    def emit(self, record: logging.LogRecord) -> None:
        self.out.append(record.getMessage())


saved_caps = compat._CAPABILITIES
saved_warned = set(compat._WARNED)
try:
    compat._WARNED.clear()
    compat._CAPABILITIES = compat.FletCompatCapabilities(
        control_identity=False,
        control_parent=False,
        control_frozen=False,
        control_values=False,
        structural_fields=False,
        component_renderer=False,
        renderer_context=False,
    )
    messages: list[str] = []
    log_handler = _ListLogHandler(messages)
    compat.logger.logger.addHandler(log_handler)
    try:
        degraded_old = ft.Text("old")
        degraded_new = ft.Text("new")
        degraded_before = degraded_new._i
        check(
            "降级：身份迁移返回 False",
            compat.carry_control_identity(degraded_old, degraded_new),
            False,
        )
        check("降级：控件身份未被半迁移", degraded_new._i, degraded_before)

        degraded_tree = ft.Container(content=ft.Text("frozen"))
        object.__setattr__(degraded_tree, "_frozen", True)
        check("降级：解冻返回 False", compat.unfreeze_overlay_tree(degraded_tree), False)
        check("降级：冻结标记未被半剥离", hasattr(degraded_tree, "_frozen"), True)
        delattr(degraded_tree, "_frozen")

        check(
            "降级：重绑父子链返回 False",
            compat.rebind_overlay_parents(ft.Container(content=ft.Text("x")), ft.Container(), None),
            False,
        )

        class _MiniPage:
            def __init__(self) -> None:
                self.overlay: list[ft.Control] = []
                self.updates = 0

            def update(self) -> None:
                self.updates += 1

        from ui.core.float_layer import _FloatLayer

        mini_page = _MiniPage()
        degraded_layer = _FloatLayer(mini_page)  # type: ignore[arg-type]
        first_content = ft.Container(content=ft.TextField(value="a"))
        degraded_layer.sync(
            visible=True, left=0, top=0, bottom=None,
            content=first_content, hole=None, on_dismiss=None,
        )
        first_node = degraded_layer.node
        second_content = ft.Container(content=ft.TextField(value="ab"))
        degraded_layer.sync(
            visible=True, left=0, top=0, bottom=None,
            content=second_content, hole=None, on_dismiss=None,
        )
        check("降级：浮层整块重建而不是部分修改", degraded_layer.node is not first_node, True)
        check("降级：overlay 仍只有一个浮层节点", len(mini_page.overlay), 1)
        check(
            "降级：新内容完整挂到重建后的节点",
            degraded_layer.node.controls[-1].content is second_content,  # type: ignore[union-attr]
            True,
        )
        check(
            "降级：产生明确 warning 日志",
            any("flet 兼容层能力缺失" in message for message in messages),
            True,
        )
    finally:
        compat.logger.logger.removeHandler(log_handler)
finally:
    compat._CAPABILITIES = saved_caps
    compat._WARNED.clear()
    compat._WARNED.update(saved_warned)
    compat.reset_flet_compat_cache()
    compat.flet_compat_capabilities()

# 会话索引缺失时的日志（仅清对应去重键，其余保持）
saved_warned = set(compat._WARNED)
try:
    compat._WARNED.discard("session_index")
    index_messages: list[str] = []
    index_handler = _ListLogHandler(index_messages)
    compat.logger.logger.addHandler(index_handler)
    try:
        check("缺控件索引的会话返回 None", compat.overlay_session_index(object()), None)
    finally:
        compat.logger.logger.removeHandler(index_handler)
    check(
        "缺控件索引记录明确 warning",
        any("session_index" in message for message in index_messages),
        True,
    )
finally:
    compat._WARNED.clear()
    compat._WARNED.update(saved_warned)

print()
print("--- AST 静态检查：私有 flet 标识只能出现在 _flet_compat.py ---")
FORBIDDEN_IDENTIFIERS = frozenset({
    "_i",
    "_frozen",
    "_parent",
    "_values",
    "_structural_fields",
    "patch_control",
    "_migrate_state",
    "_Session__index",
    "_dataclass_added",
    "_subscribe_observable_args",
    "__component_impl__",
})
ALLOWED_PRIVATE_FILE = (ROOT / "src" / "ui" / "core" / "_flet_compat.py").resolve()
violations: list[str] = []
for source_path in sorted((ROOT / "src" / "ui").rglob("*.py")):
    if source_path.resolve() == ALLOWED_PRIVATE_FILE:
        continue
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    relative = source_path.relative_to(ROOT).as_posix()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_IDENTIFIERS:
            violations.append(f"{relative}:{node.lineno} attr {node.attr}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_IDENTIFIERS:
            violations.append(f"{relative}:{node.lineno} name {node.id}")
        elif isinstance(node, ast.arg) and node.arg in FORBIDDEN_IDENTIFIERS:
            violations.append(f"{relative}:{node.lineno} arg {node.arg}")
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("flet."):
            violations.append(f"{relative}:{node.lineno} import {node.module}")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("flet."):
                    violations.append(f"{relative}:{node.lineno} import {alias.name}")
check("生产代码直接访问 flet 私有实现仅限 _flet_compat.py", violations, [])

# _flet_compat.py 的每个函数（含嵌套/私有）都必须有完整类型注解
compat_tree = ast.parse(ALLOWED_PRIVATE_FILE.read_text(encoding="utf-8"))
annotation_missing: list[str] = []
for node in ast.walk(compat_tree):
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        continue
    if node.returns is None:
        annotation_missing.append(f"{node.name}: return")
    for argument in [
        *node.args.posonlyargs,
        *node.args.args,
        *node.args.kwonlyargs,
    ]:
        if argument.arg in ("self", "cls"):
            continue
        if argument.annotation is None:
            annotation_missing.append(f"{node.name}: {argument.arg}")
    if node.args.vararg is not None and node.args.vararg.annotation is None:
        annotation_missing.append(f"{node.name}: *{node.args.vararg.arg}")
    if node.args.kwarg is not None and node.args.kwarg.annotation is None:
        annotation_missing.append(f"{node.name}: **{node.args.kwarg.arg}")
check("_flet_compat 所有函数参数与返回值均有类型注解", annotation_missing, [])

print()
print("==============================================")
print(f"{_passes} passed, {_fails} failed")
raise SystemExit(1 if _fails else 0)
