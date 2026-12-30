"""浮层节点复用逻辑单测（不需要窗口）。

ColorPicker / DateInput / DateTimeInput / Cascader / MultiSelect 共用
``use_float_layer``。它挂在 ``@ft.component`` 的 ``on_updated`` 上，宿主每次
observable 变化（面板里敲一个字符）都会再跑一次。若每次都把整块浮层摘掉换成
新对象，面板内的 ``TextField`` 会被 remount —— 控件 ID 一变焦点就没了。

本测试锁住的状态机行为：

- 首次挂载建节点；连续重渲染复用**同一个**节点，只换内容（不丢焦点的关键）；
- 定位数值变化仍复用；遮罩孔洞 / 锚定方式 / 遮罩有无变化才重建；
- 收起与卸载都摘干净，重复操作幂等。

用法::

    python scripts/_float_layer_logic.py
"""

from __future__ import annotations

import dataclasses
import sys
import weakref
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402
from flet.controls.base_control import BaseControl  # noqa: E402
from flet.controls.object_patch import ObjectPatch  # noqa: E402

from ui.core.float_layer import _FloatLayer  # noqa: E402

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


class FakePage:
    """只提供 _FloatLayer 需要的两样东西：overlay 列表与 update()。"""

    def __init__(self) -> None:
        self.overlay: list[ft.Control] = []
        self.updates = 0

    def update(self) -> None:
        self.updates += 1


def pane(tag: str) -> ft.Control:
    return ft.Container(width=100, height=40, content=ft.Text(tag))


def dismiss() -> None:
    """占位的 dismiss 回调（每次取到的 bound/函数对象不同，签名只看有无）。"""


# ---------------------------------------------------------------------------
section("首次挂载")

page = FakePage()
layer = _FloatLayer(page)
p1 = pane("v1")
layer.sync(
    visible=True, left=10, top=100, bottom=None,
    content=p1, hole=None, on_dismiss=dismiss,
)
check("overlay 只挂一个节点", len(page.overlay), 1)
node = layer.node
check("浮层节点是 Stack", isinstance(node, ft.Stack), True)
check("有遮罩时遮罩 1 块 + 定位容器 = 2", len(node.controls), 2)  # type: ignore[union-attr]
box = node.controls[-1]  # type: ignore[union-attr]
check("定位容器吃下首帧内容", box.content is p1, True)
check("定位容器 left", box.left, 10)
check("定位容器 top", box.top, 100)


# ---------------------------------------------------------------------------
section("连续重渲染：复用节点（输入框不丢焦点的关键）")

last = None
for i in range(2, 9):
    last = pane(f"v{i}")
    layer.sync(
        visible=True, left=10, top=100, bottom=None,
        content=last, hole=None, on_dismiss=dismiss,
    )
check("连续 7 次重渲染后仍是同一个节点", layer.node is node, True)
check("overlay 里仍只有一个节点", len(page.overlay), 1)
check("内容换成最后一帧", box.content is last, True)
check("node 就是 overlay 里那一个", page.overlay[0] is node, True)

# 同一 content 对象 + 同一定位：整帧跳过（时间轮盘原地改字后的重渲染走这条）
_updates_before = page.updates
layer.sync(
    visible=True, left=10, top=100, bottom=None,
    content=last, hole=None, on_dismiss=dismiss,
)
check("同内容同定位的重渲染不触发 update", page.updates, _updates_before)
check("同内容同定位仍复用节点", layer.node is node, True)

# 定位数值变化不该触发重建
layer.sync(
    visible=True, left=25, top=140, bottom=None,
    content=pane("moved"), hole=None, on_dismiss=dismiss,
)
check("定位变化仍复用节点", layer.node is node, True)
check("left 已更新", box.left, 25)
check("top 已更新", box.top, 140)


# ---------------------------------------------------------------------------
section("结构性变化：重建节点")

old = layer.node
layer.sync(
    visible=True, left=25, top=140, bottom=None,
    content=pane("holed"), hole=(10, 20, 100, 40), on_dismiss=dismiss,
)
check("孔洞从无到有 -> 重建", layer.node is not old, True)
check("重建后 overlay 仍只有一个节点", len(page.overlay), 1)
check("有孔洞时遮罩 4 块 + 定位容器 = 5", len(layer.node.controls), 5)  # type: ignore[union-attr]

old = layer.node
layer.sync(
    visible=True, left=25, top=None, bottom=60,
    content=pane("flipped"), hole=(10, 20, 100, 40), on_dismiss=dismiss,
)
check("top → bottom 锚定翻转 -> 重建", layer.node is not old, True)
check("新节点用 bottom 锚定", layer.node.controls[-1].bottom, 60)  # type: ignore[union-attr]
check("新节点 top 为 None", layer.node.controls[-1].top, None)  # type: ignore[union-attr]
# 翻过来之后，同锚定下的连续重渲染依然复用
flipped = layer.node
layer.sync(
    visible=True, left=25, top=None, bottom=72,
    content=pane("flipped2"), hole=(10, 20, 100, 40), on_dismiss=dismiss,
)
check("bottom 模式下继续重渲染仍复用", layer.node is flipped, True)
check("bottom 数值已更新", flipped.controls[-1].bottom, 72)  # type: ignore[union-attr]

old = layer.node
layer.sync(
    visible=True, left=25, top=None, bottom=60,
    content=pane("plain"), hole=(10, 20, 100, 40), on_dismiss=None,
)
check("去掉遮罩 -> 重建", layer.node is not old, True)
check("无遮罩只剩定位容器", len(layer.node.controls), 1)  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
section("收起与卸载：摘干净且幂等")

before = page.updates
layer.sync(
    visible=False, left=25, top=None, bottom=60,
    content=pane("hidden"), hole=None, on_dismiss=None,
)
check("收起后 node 清空", layer.node, None)
check("收起后 overlay 为空", len(page.overlay), 0)
check("确实摘掉时发了一次 update", page.updates, before + 1)

before = page.updates
layer.sync(
    visible=False, left=25, top=None, bottom=60,
    content=pane("hidden2"), hole=None, on_dismiss=None,
)
check("重复收起不多发 update", page.updates, before)

layer.drop()
check("空浮层 drop 不抛也不发 update", page.updates, before)

# 重新挂载后 drop 能摘掉
layer.sync(
    visible=True, left=0, top=10, bottom=None,
    content=pane("again"), hole=None, on_dismiss=None,
)
mounted = layer.node
layer.drop()
check("drop 摘掉已挂载浮层", layer.node, None)
check("drop 后 overlay 为空", len(page.overlay), 0)
check("drop 前的节点确实从 overlay 消失", mounted not in page.overlay, True)


# ---------------------------------------------------------------------------
section("真实更新路径：page.update() 走 frozen=False，控件 ID 不变 = 焦点不丢")


def make_panel(value: str) -> ft.Control:
    """模拟 ColorPicker 面板里那几个联动输入框（每帧独立构造，就像 _build_panel）。"""
    return ft.Container(
        content=ft.Column(
            controls=[
                ft.TextField(value=value),
                ft.TextField(value="0"),
                ft.Row(controls=[ft.TextField(value="R"), ft.Text(value=value)]),
            ]
        )
    )


def text_field_ids(node: ft.Control) -> list[int]:
    ids: list[int] = []
    for f in dataclasses.fields(node):
        if f.metadata.get("skip", False):
            continue
        v = getattr(node, f.name, None)
        if isinstance(v, ft.TextField):
            ids.append(v._i)
        elif isinstance(v, (list, tuple)):
            for item in v:
                if isinstance(item, ft.TextField):
                    ids.append(item._i)
                elif isinstance(item, ft.Control):
                    ids.extend(text_field_ids(item))
        elif isinstance(v, ft.Control):
            ids.extend(text_field_ids(v))
    return ids


# 走真实的 _FloatLayer：它复用节点 + 借 carry_identities 迁移 ID。
# 每帧对「上一帧 content 树 vs 当前帧 content 树」跑 frozen=False diff ——
# 这正是 page.update()（patch_control 默认 frozen=False）对浮层 content 做的事。
# 判据：输入框不得出现在 added/removed 里（否则 session 会 remount、焦点丢失）。
dpage = FakePage()
dlayer = _FloatLayer(dpage)


def diff_tf(old: ft.Control, new: ft.Control) -> tuple[list[int], list[int]]:
    """返回 (added 输入框 ID, removed 输入框 ID)，走非冻结路径。"""
    _, added, removed = ObjectPatch.from_diff(
        old, new, control_cls=BaseControl, frozen=False
    )
    return (
        [c._i for c in added if isinstance(c, ft.TextField)],
        [c._i for c in removed if isinstance(c, ft.TextField)],
    )


prev = make_panel("#1F6FEB")
dlayer.sync(
    visible=True, left=10, top=100, bottom=None,
    content=prev, hole=None, on_dismiss=dismiss,
)
first_ids = text_field_ids(prev)
check("首帧 3 个输入框", len(first_ids), 3)

# 连续逐字输入：每帧新建面板树（真实 _build_panel 行为）
for text in ("#1", "#10", "#105", "#1055"):
    nxt = make_panel(text)
    # _FloatLayer.sync 内部已迁移 ID；复现它拿到的两棵树做同样迁移后再 diff。
    # 直接从节点里读回当前 content（sync 已赋值、已迁移）。
    dlayer.sync(
        visible=True, left=10, top=100, bottom=None,
        content=nxt, hole=None, on_dismiss=dismiss,
    )
    current = dlayer.node.controls[-1].content  # type: ignore[union-attr]
    check(f"键入 {text!r} 后 content 就是当帧新树", current is nxt, True)
    check(f"键入 {text!r} 后输入框 ID 不变", text_field_ids(current), first_ids)
    add, rem = diff_tf(prev, current)
    check(f"键入 {text!r} 后无输入框被 added", add, [])
    check(f"键入 {text!r} 后无输入框被 removed", rem, [])
    prev = current

# 反例：不迁移 ID 时，非冻结 diff 一定把整棵 content 当增删（焦点必丢）
raw_old, raw_new = make_panel("#1F6FEB"), make_panel("#10")
raw_old_ids = text_field_ids(raw_old)
ra, rr = diff_tf(raw_old, raw_new)
check("反例：added 的输入框全是新 ID（与旧树无交集）",
      set(ra).isdisjoint(raw_old_ids), True)
check("反例：removed 的输入框正是旧树的 ID", sorted(rr), sorted(raw_old_ids))
check("反例：不迁移时确实有输入框被 added", len(ra) > 0, True)


# ---------------------------------------------------------------------------
section("复用分支：新子树重绑父子链并登记 session 索引（事件不再静默丢失）")


class FakeSession:
    """只提供 flet Session 的控件索引（WeakValueDictionary）这一项。"""

    def __init__(self) -> None:
        self._Session__index: weakref.WeakValueDictionary[int, ft.Control] = (
            weakref.WeakValueDictionary()
        )


class IndexedPage(FakePage):
    """带 session 索引的页面桩：模拟事件护栏判定控件是否在索引里的那一份。"""

    def __init__(self) -> None:
        super().__init__()
        self.session = FakeSession()


def _click_row(tag: str) -> ft.Container:
    return ft.Container(on_click=lambda e: None, content=ft.Text(tag))


def _panel_with(tags: tuple[str, ...]) -> ft.Container:
    return ft.Container(
        content=ft.Column(controls=[_click_row(t) for t in tags])
    )


ipage = IndexedPage()
ilayer = _FloatLayer(ipage)
first_panel = _panel_with(("A", "B"))
ilayer.sync(
    visible=True, left=10, top=10, bottom=None,
    content=first_panel, hole=None, on_dismiss=dismiss,
)
first_rows = first_panel.content.controls  # type: ignore[union-attr]
first_id = first_rows[0]._i
index = ipage.session._Session__index
# 首帧由真实 session.patch_control 登记索引；FakePage 手动补上同一步
for c in [first_panel, first_panel.content, *first_rows]:
    index[c._i] = c

second_panel = _panel_with(("A2", "B2"))
ilayer.sync(
    visible=True, left=10, top=10, bottom=None,
    content=second_panel, hole=None, on_dismiss=dismiss,
)
second_rows = second_panel.content.controls  # type: ignore[union-attr]
check("复用后新行沿用旧控件 ID", second_rows[0]._i, first_id)
check(
    "复用后新行已登记进 session 索引（点击事件可解析）",
    index.get(first_id) is second_rows[0],
    True,
)
check(
    "复用后父子链已重新绑定",
    second_rows[0]._parent is not None
    and second_rows[0]._parent() is second_panel.content,
    True,
)


# ---------------------------------------------------------------------------
section("真实 Session：浮层内容改走增量 diff，不再整页 update")


class PatchSession:
    """带 ``patch_control`` 的 session 桩：真实页面走这条增量路径。"""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self._Session__index: weakref.WeakValueDictionary[int, ft.Control] = (
            weakref.WeakValueDictionary()
        )

    @staticmethod
    def _freeze(value: object) -> None:
        """模拟 flet：冻结 diff 登记新增控件时会给整棵新树打 ``_frozen``。"""
        if isinstance(value, ft.Control):
            if not hasattr(value, "_frozen"):
                object.__setattr__(value, "_frozen", True)
            for item in getattr(value, "_values", {}).values():
                PatchSession._freeze(item)
            for name in getattr(type(value), "_structural_fields", ()):
                if not name.startswith("_"):
                    child = getattr(value, name, None)
                    if isinstance(child, (ft.Control, list, tuple, dict)):
                        PatchSession._freeze(child)
        elif isinstance(value, dict):
            for item in value.values():
                PatchSession._freeze(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                PatchSession._freeze(item)

    def patch_control(self, **kwargs: object) -> None:
        self.calls.append(kwargs)
        if kwargs.get("frozen"):
            self._freeze(kwargs["control"].get("content"))


class DeltaPage(FakePage):
    def __init__(self) -> None:
        super().__init__()
        self.session = PatchSession()


dpage = DeltaPage()
dlayer = _FloatLayer(dpage)
dc1 = pane("A")
dlayer.sync(
    visible=True, left=10, top=10, bottom=None,
    content=dc1, hole=None, on_dismiss=dismiss,
)
_box = dlayer.node.controls[-1]  # type: ignore[union-attr]
_initial_calls = len(dpage.session.calls)
_updates_before = dpage.updates

dc2 = pane("B")
dlayer.sync(
    visible=True, left=10, top=10, bottom=None,
    content=dc2, hole=None, on_dismiss=dismiss,
)
check("内容变化走 session.patch_control 增量 diff", len(dpage.session.calls), _initial_calls + 1)
_call = dpage.session.calls[-1]
check("增量 diff 的 parent 是定位容器", _call["parent"] is _box, True)
check("增量 diff 用 frozen 比较", _call["frozen"], True)
check("增量 diff 后 box.content 换成新树", _box.content is dc2, True)
check("增量 diff 后不再调用整页 page.update()", dpage.updates, _updates_before)

# 冻结 diff 会把新增控件标 _frozen；浮层必须剥掉它，否则时间轮盘原地改属性会报错
check("增量 diff 后内容根控件恢复可写", hasattr(dc2, "_frozen"), False)
_child = dc2.content  # type: ignore[union-attr]
check("增量 diff 后子控件恢复可写", hasattr(_child, "_frozen"), False)

_updates_before = dpage.updates
dlayer.sync(
    visible=True, left=10, top=10, bottom=None,
    content=dc2, hole=None, on_dismiss=dismiss,
)
check("同内容二次 sync 连 patch_control 都不调", len(dpage.session.calls), _initial_calls + 1)
check("同内容二次 sync 不触发 page.update", dpage.updates, _updates_before)


# ---------------------------------------------------------------------------
section("行为：点击外部关闭 + 关闭后焦点归还触发按钮")


class FocusPage(FakePage):
    """只用于点击外部 / 焦点归还的页面桩。"""


fpage = FocusPage()
flayer = _FloatLayer(fpage)
dismissed: list[bool] = []
focus_calls: list[str] = []


def _dismiss() -> None:
    dismissed.append(True)


def _restore_focus() -> None:
    focus_calls.append("trigger-button")


body = pane("outside")
flayer.sync(
    visible=True, left=10, top=20, bottom=None,
    content=body, hole=None, on_dismiss=_dismiss,
    restore_focus=_restore_focus,
)
assert flayer.node is not None
barrier = flayer.node.controls[0]
check("外部遮罩存在且为可点击 Container", isinstance(barrier, ft.Container), True)
check(
    "遮罩四边铺满页面（参与命中测试，拦截外部点击）",
    (barrier.left, barrier.top, barrier.right, barrier.bottom),
    (0, 0, 0, 0),
)
check("遮罩挂了点击回调", callable(barrier.on_click), True)
barrier.on_click(None)  # type: ignore[union-attr]
check("点击面板外部触发 on_dismiss", dismissed, [True])

_updates_before = fpage.updates
flayer.sync(
    visible=False, left=10, top=20, bottom=None,
    content=body, hole=None, on_dismiss=_dismiss,
    restore_focus=_restore_focus,
)
check("关闭后浮层节点清空", (flayer.node, len(fpage.overlay)), (None, 0))
check("关闭后焦点归还触发按钮", focus_calls, ["trigger-button"])
check("关闭确实发了一次 page.update", fpage.updates, _updates_before + 1)

# 卸载路径不归还焦点（页面可能正在销毁，避免回调到已卸载的触发者）
flayer.sync(
    visible=True, left=10, top=20, bottom=None,
    content=pane("again"), hole=None, on_dismiss=_dismiss,
    restore_focus=_restore_focus,
)
flayer.drop()
check("drop 卸载不回调 restore_focus", focus_calls, ["trigger-button"])


# ---------------------------------------------------------------------------
section("行为：复用后事件控件可解析 control.page，点击不被事件护栏丢弃")


class EventPage(FakePage):
    """带会话控件索引的页面桩。"""

    def __init__(self) -> None:
        super().__init__()
        self.session = FakeSession()


def _event_panel(tag: str) -> tuple[ft.Container, ft.Container]:
    """返回 (面板根, 可点击行控件)。"""
    row = ft.Container(on_click=lambda e: None, content=ft.Text(tag))
    return ft.Container(content=ft.Column(controls=[row])), row


# flet 的 BaseControl.page 用 isinstance(parent, Page) 判定根，测试用真实 Page 实例占位
root_page = object.__new__(ft.Page)
epage = EventPage()
elayer = _FloatLayer(epage)
first_panel, first_row = _event_panel("A")
elayer.sync(
    visible=True, left=8, top=12, bottom=None,
    content=first_panel, hole=None, on_dismiss=dismiss,
)
assert elayer.node is not None
ebox = elayer.node.controls[-1]
# 真实挂载时 flet 会设置父链；这里补上「定位容器 → Page」这一段（测试豁免）
ebox._parent = weakref.ref(root_page)  # type: ignore[union-attr]
eindex = epage.session._Session__index
for item in (first_panel, first_panel.content, *first_panel.content.controls):  # type: ignore[union-attr]
    eindex[item._i] = item

second_panel, second_row = _event_panel("B")
elayer.sync(
    visible=True, left=8, top=12, bottom=None,
    content=second_panel, hole=None, on_dismiss=dismiss,
)
check("复用后新行沿用旧身份", second_row._i, first_row._i)
check("复用后新行已登记会话索引", eindex.get(second_row._i) is second_row, True)
check("复用后事件控件可解析 control.page", second_row.page is root_page, True)
check(
    "事件护栏按身份取到的是新控件且能解析 page",
    eindex.get(second_row._i).page is root_page,  # type: ignore[union-attr]
    True,
)
check("事件控件点击回调仍可用", callable(second_row.on_click), True)


# ---------------------------------------------------------------------------
section("行为：增量冻结 diff 连续输入时 TextField 不失焦")

frozen_prev = make_panel("#1F6FEB")
frozen_ids = text_field_ids(frozen_prev)
for typed in ("#1F6FE", "#1F6FEB2", "#1F6FEB20"):
    frozen_next = make_panel(typed)
    patch_obj, _added, _removed = ObjectPatch.from_diff(
        {"content": frozen_prev},
        {"content": frozen_next},
        control_cls=BaseControl,
        frozen=True,
    )
    patch_ops = patch_obj.patch
    check(
        f"键入 {typed!r} 后冻结 diff 自动沿用输入框身份",
        text_field_ids(frozen_next),
        frozen_ids,
    )
    value_paths = [
        op["path"] for op in patch_ops
        if isinstance(op.get("path"), list) and op["path"][-1] == "value"
    ]
    check(
        f"键入 {typed!r} 后 patch 只更新 value 字段（不重建输入框）",
        len(value_paths),
        2,
    )
    check(
        f"键入 {typed!r} 后没有非 value 字段被替换",
        all(
            not isinstance(op.get("path"), list) or op["path"][-1] == "value"
            for op in patch_ops
        ),
        True,
    )
    frozen_prev = frozen_next


# ---------------------------------------------------------------------------
print(f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
      f"  (passed={_passed})")
if _fails:
    for line in _fails:
        print("  -", line)
    sys.exit(1)
