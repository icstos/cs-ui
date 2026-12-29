"""页面级浮层 (floating layer)。

有些面板必须"悬挂"在页面之上：下拉框的选项面板、气泡提示、二级菜单。
它们不能占据布局空间，否则会把下方内容推下去。

.. note::
    在 flet 里，浮层**只有一条路可走**，两条看似可行的路都已实测排除：

    1. **``Stack(clip_behavior=NONE)`` 让面板溢出绘制** —— 画得出来，但**点不到**。
       Flutter 的 ``RenderBox.hitTest`` 会拒绝自身 ``size`` 之外的坐标，
       所以溢出的那部分永远收不到点击。
    2. **``page.overlay``** —— 唯一同时满足"不占布局"和"可交互"的层。
       但它**只在 ``page.render``（根视图）路径下渲染**；
       用 ``page.render_views``（Router 的 ``manage_views=True`` 视图栈）时，
       View 会把它整层盖住 —— 不报错、Python 侧 ``len(page.overlay)`` 正确、
       回调照常触发，但**零像素变化**。``page.show_dialog`` 同样如此。

    :func:`overlay_usable` 用来探测当前处于哪条路径，调用方可据此降级。

用法::

    from ui.core.float_layer import use_float_layer

    @ft.component
    def Widget(self):
        page = ft.context.page
        use_float_layer(
            page=page,
            visible=self.is_open,
            left=80,
            top=140,
            content=self._build_panel(),
            on_dismiss=self.close,
        )
        return self._build_field()
"""

from __future__ import annotations

import contextlib
import dataclasses
import weakref
from collections.abc import Callable, MutableMapping
from typing import Any

import flet as ft

from ui.core.a11y import normalize_key

__all__ = ["BARRIER_COLOR", "carry_identities", "overlay_usable", "use_float_layer"]

#: 遮罩颜色：几乎全透明，但足以参与命中测试（拦截"点击外部"）。
BARRIER_COLOR = ft.Colors.with_opacity(0.01, ft.Colors.BLACK)


def carry_identities(old: object, new: object) -> None:
    """把旧控件树里每个控件的 ``_i`` 按结构位置搬到新树的同型控件上。

    这是保住面板内 ``TextField`` 焦点的**关键**，需要理解 flet 的两条 diff 路径：

    * ``@ft.component`` 重渲染走 ``patch_control(frozen=True)``：frozen 比较会
      对每个新控件调 ``_migrate_state`` 继承旧 ``_i``，身份天然保住；
    * 浮层面板不在这条路径里 —— 它是 ``page.overlay`` 下的裸控件树，靠
      ``page.update()``（``frozen=False``）刷新。非冻结比较只认 ``src is dst``，
      两棵独立构造的树必然 ``src is not dst``，于是整块 ``content`` 被 ``replace``：
      ``added`` / ``removed`` 集合里的控件 ID 全不一样，session 会把它们
      ``will_unmount`` / ``did_mount`` —— Flutter 侧 ``TextField`` 被重建，焦点丢失。
      表现为每敲一个字符就失焦、必须重新点一次输入框。

    所以复用节点时先把旧树的 ID 迁移到新树，让 ``page.update()`` 看到的
    ``added`` / ``removed`` ID 集合一致（session 中互相抵消、不触发 remount），
    最终只剩属性级 ``replace``。只搬 ``_i``、**不打 ``_frozen`` 标记** ——
    后者会让协议序列化跳过 ``__prev_*`` 快照，害得下一帧无法再 diff。

    配对规则：深度优先、同类型才迁移。控件数量/类型变了（比如切格式、隐藏
    透明度条）时，能配对的配对、多出来的保留新 ID，交给 flet 正常地增删。
    """
    if not dataclasses.is_dataclass(new):
        return
    if (
        isinstance(new, ft.Control)
        and isinstance(old, ft.Control)
        and type(old) is type(new)
    ):
        new._i = old._i
    for field in dataclasses.fields(new):
        if field.metadata.get("skip", False):
            continue
        nv = getattr(new, field.name, None)
        ov = getattr(old, field.name, None) if dataclasses.is_dataclass(old) else None
        if isinstance(nv, ft.Control):
            carry_identities(ov, nv)
        elif isinstance(nv, (list, tuple)) and nv:
            if not isinstance(ov, (list, tuple)):
                continue
            for i, item in enumerate(nv):
                if i < len(ov) and (
                    isinstance(item, ft.Control) or dataclasses.is_dataclass(item)
                ):
                    carry_identities(ov[i], item)
        elif dataclasses.is_dataclass(nv) and not isinstance(nv, ft.Control):
            carry_identities(ov, nv)


def _unfreeze_tree(value: object, seen: set[int] | None = None) -> None:
    """剥掉冻结 diff 给新浮层内容打上的 ``_frozen`` 标记。

    ``session.patch_control(..., frozen=True)`` 在登记新增控件时会把整棵新树
    标成 frozen（见 flet ``DiffBuilder._dataclass_added``），之后组件想原地
    改某几个控件的属性（时间轮盘行文字 / 悬停底色）就会被 ``Prop.__set__``
    拒绝。浮层面板本来就是服务端自己维护的可变控件树，这里在增量补丁发出后
    恢复可写状态。
    """
    if isinstance(value, ft.Control):
        if seen is None:
            seen = set()
        if id(value) in seen:
            return
        seen.add(id(value))
        if hasattr(value, "_frozen"):
            with contextlib.suppress(AttributeError):
                delattr(value, "_frozen")
        for item in getattr(value, "_values", {}).values():
            _unfreeze_tree(item, seen)
        for name in getattr(type(value), "_structural_fields", ()):
            if name.startswith("_"):
                continue
            child = getattr(value, name, None)
            if isinstance(child, (ft.Control, list, tuple, dict)):
                _unfreeze_tree(child, seen)
    elif isinstance(value, dict):
        for item in value.values():
            _unfreeze_tree(item, seen)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _unfreeze_tree(item, seen)


def bind_subtree_controls(
    value: object,
    parent: ft.Control | None,
    index: MutableMapping[int, Any] | None = None,
) -> None:
    """把新子树里每个控件的 ``_parent`` 链重新绑定到宿主，并（可选）登记进 session 索引。

    浮层复用节点时新子树是本次渲染新造的控件：``carry_identities`` 只迁移 ``_i``，
    不会补父子链；而 ``page.update()`` 的非冻结 diff 见到相同 ``_i`` 会当成同一个
    控件、不把新对象当「新增」来 index —— 结果新控件既没有 ``_parent``（事件解析
    ``control.page`` 抛 "must be added to the page first"），也不在 session 索引里
    （事件护栏把点击直接判为已卸载丢弃，界面表现为「点了菜单没反应、也没报错」）。
    本函数按树逐层重绑 ``_parent`` 并把控件按当前 ``_i`` 写回索引。
    """
    if dataclasses.is_dataclass(value):
        if isinstance(value, ft.Control):
            if parent is not None and parent is not value:
                value._parent = weakref.ref(parent)
            if index is not None:
                index[value._i] = value
            parent = value
        for field in dataclasses.fields(value):
            if field.metadata.get("skip", False) or field.name == "_parent":
                continue
            child = getattr(value, field.name, None)
            if (
                isinstance(child, ft.Control)
                or dataclasses.is_dataclass(child)
                or isinstance(child, (list, tuple, dict))
            ):
                bind_subtree_controls(child, parent, index)
    elif isinstance(value, dict):
        for item in value.values():
            bind_subtree_controls(item, parent, index)
    elif isinstance(value, (list, tuple)):
        for item in value:
            bind_subtree_controls(item, parent, index)


def overlay_usable(page: ft.Page) -> bool:
    """当前渲染路径下 ``page.overlay`` 是否真的会显示。

    ``page.render`` 把组件渲染进根视图，``page.views`` 保持为 ``[View]``；
    ``page.render_views`` 则把渲染结果整体赋给 ``page.views``，此时它是
    一个未展开的组件对象而不是列表 —— 浮层层被视图栈遮住。

    这个判断是**行为性**的（而非读取某个内部开关），但它只用来决定
    "用浮层还是退化成流内展开"，判错的最坏结果是多占一点高度，不会失效。
    """
    try:
        return isinstance(page.views, list)
    except Exception:  # noqa: BLE001 - 拿不到 views 时按不可用处理
        return False


class _FloatLayer:
    """浮层节点的状态机：管理挂在 ``page.overlay`` 上的那一块 ``Stack``。

    宿主是 ``@ft.component``：任何 observable 变化（比如在面板里敲一个字符）都会
    让 ``use_float_layer`` 的 ``on_updated`` 回调再跑一次。若每次都把浮层整块摘掉
    换成新对象，面板内的 ``TextField`` 会被 remount —— 控件 ID 一变焦点就没了，
    用户只能敲一个字符点一次输入框。

    所以结构没变时**复用同一个节点**，只改定位与 ``content``，并借
    :func:`carry_identities` 把旧树控件 ID 迁移到新树 —— 这一步不能省：浮层走的是
    ``page.update()``（非冻结 diff），不认组件重渲染那套自动 ``_migrate_state``，
    不迁移就会把整棵 content 当作增删、remount 掉面板里的 ``TextField``。
    只有遮罩孔洞 / 锚定方式这类结构性变化才重建 —— 那种情况控件树本来就要换形，
    重建才是正确行为。

    ``page`` 只用到 ``overlay``（list）与 ``update()``，可用假对象单测。
    """

    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.node: ft.Control | None = None
        self.sig: tuple | None = None
        self.content: ft.Control | None = None
        self.restore_focus: Callable[[], None] | None = None

    def remove(self, *, restore: bool = False) -> bool:
        """摘掉浮层节点，返回是否真的摘掉过。

        ``restore=True`` 时把键盘焦点归还触发者（Radix DismissableLayer /
        WCAG 2.4.3）；卸载路径传 ``False``，避免在页面已销毁时回调。
        """
        node = self.node
        self.node = None
        self.sig = None
        self.content = None
        if node is None:
            return False
        try:
            for i, item in enumerate(self.page.overlay):
                if item is node:  # 按身份删，避免控件的按值相等误伤别的浮层
                    del self.page.overlay[i]
                    break
        except Exception:  # noqa: BLE001 - 页面已销毁等情况
            pass
        if restore and self.restore_focus is not None:
            with contextlib.suppress(Exception):  # 触发者可能已卸载
                self.restore_focus()
        return True

    def sync(
        self,
        *,
        visible: bool,
        left: float,
        top: float | None,
        bottom: float | None,
        content: ft.Control,
        hole: tuple[float, float, float, float] | None,
        on_dismiss: Callable[[], None] | None,
        restore_focus: Callable[[], None] | None = None,
        escape_dismiss: bool = False,
    ) -> None:
        """把浮层同步到目标状态；结构不变时复用节点（保住面板内输入框的焦点）。"""
        self.restore_focus = restore_focus
        if not visible:
            if self.remove(restore=True):
                self.page.update()
            return

        # on_dismiss 通常是 bound method，每次渲染都是新对象，只能记"有没有"。
        sig = (hole, on_dismiss is not None, top is not None, escape_dismiss)
        if self.node is not None and self.sig == sig:
            box = self.node.controls[-1]  # 定位容器永远排在遮罩之后，即最后一项
            if (
                content is self.content
                and box.left == left
                and box.top == top
                and box.bottom == bottom
            ):
                # 内容与定位都没变（例如时间轮盘已在原地更新过）：整帧零成本跳过，
                # 不做 carry / diff / page.update。
                return
            session = getattr(self.page, "session", None)
            if hasattr(session, "patch_control"):
                # 增量路径：直接对 box 做一次冻结 diff，只发变化字段。
                # 旧做法是「换掉 box.content + page.update()」：非冻结 diff 会把
                # 整棵新 content 判成 replace，每次交互都把 200+ 控件重新序列化。
                same_content = content is self.content
                if same_content:
                    prev = {"left": box.left, "top": box.top, "bottom": box.bottom}
                    curr = {"left": left, "top": top, "bottom": bottom}
                else:
                    wrapped = _wrap_dismissable(content, on_dismiss, escape_dismiss)
                    prev = {
                        "content": box.content,
                        "left": box.left,
                        "top": box.top,
                        "bottom": box.bottom,
                    }
                    curr = {
                        "content": wrapped,
                        "left": left,
                        "top": top,
                        "bottom": bottom,
                    }
                    box.content = wrapped
                session.patch_control(
                    prev_control=prev,
                    control=curr,
                    parent=box,
                    path=[],
                    frozen=True,
                )
                if not same_content:
                    _unfreeze_tree(wrapped)
                box.left = left
                box.top = top
                box.bottom = bottom
                self.content = content
                return

            wrapped = _wrap_dismissable(content, on_dismiss, escape_dismiss)
            box.left = left
            if top is not None:
                box.top, box.bottom = top, None
            else:
                box.bottom, box.top = bottom, None
            # 漏了这一步，page.update()（非冻结 diff）会把整棵 content 当增删
            # 处理、remount 掉面板里的 TextField —— 焦点丢失。
            if isinstance(box.content, ft.Control):
                carry_identities(box.content, wrapped)
            box.content = wrapped
            self.page.update()
            # 复用分支：新子树沿用旧 _i 走非冻结 diff，不会被当成「新增」重新挂载；
            # 必须显式补回父子链与 session 索引，否则浮层内控件点击会被事件护栏丢弃。
            index = (
                getattr(session, "_Session__index", None)
                if session is not None
                else None
            )
            bind_subtree_controls(wrapped, box, index)
            self.content = content
            return

        # 结构变了（首次挂载、遮罩孔洞、锚定方式）只能整块重建。
        self.remove()
        wrapped = _wrap_dismissable(content, on_dismiss, escape_dismiss)
        barrier = _barrier_blocks(hole, on_dismiss) if on_dismiss is not None else []
        anchor = {"top": top} if top is not None else {"bottom": bottom}
        node = ft.Stack(
            left=0,
            top=0,
            right=0,
            bottom=0,
            clip_behavior=ft.ClipBehavior.NONE,
            controls=[
                *barrier,
                ft.Container(left=left, content=wrapped, **anchor),
            ],
        )
        self.node, self.sig, self.content = node, sig, content
        self.page.overlay.append(node)
        self.page.update()

    def drop(self) -> None:
        """组件卸载：摘掉浮层（页面可能已关，吞掉 update 异常）。"""
        if not self.remove():
            return
        with contextlib.suppress(Exception):  # 卸载途中页面可能已关闭
            self.page.update()


def use_float_layer(
    *,
    page: ft.Page,
    visible: bool,
    left: float,
    content: ft.Control,
    top: float | None = None,
    bottom: float | None = None,
    on_dismiss: Callable[[], None] | None = None,
    hole: tuple[float, float, float, float] | None = None,
    restore_focus: Callable[[], None] | None = None,
    escape_dismiss: bool = False,
) -> None:
    """把 ``content`` 挂到页面浮层，并带一层全屏透明遮罩。

    必须在组件渲染期间调用（它是一个 hook 集合，依赖当前组件上下文）。

    Args:
        page: 目标页面。
        visible: 是否显示。``False`` 时浮层会被移除。
        left: 面板左边缘相对页面客户区的横坐标（逻辑像素）。
        content: 浮层内容。
        top: 面板**上**边缘的纵坐标（逻辑像素）。与 ``bottom`` 二选一。
        bottom: 面板**下**边缘到页面底部的距离（逻辑像素）。与 ``top`` 二选一。
            "向上翻转"的下拉面板用 ``bottom`` 定位更稳：面板实际高度不必预知，
            多高都自动贴着锚点，不会因为高度估算误差而离出一条缝。
        on_dismiss: 点击遮罩（面板外部）时触发，通常用于收起重置状态。
            为 ``None`` 时不加遮罩，浮层只作展示用。
        hole: 可选，遮罩上挖出的孔洞 ``(x, y, w, h)``。用来放行锚点控件自身
            （比如输入框）——否则遮罩会盖住它，它上面的按钮（Chip 的 ``×``）
            就永远点不到，点击只会变成"点外部关闭"。
        restore_focus: 浮层收起时把焦点归还给触发者的回调（如 ``anchor.focus``）。
            对应 Radix DismissableLayer 与 WCAG 2.4.3 的焦点顺序要求；为 ``None``
            时不主动抢焦点，保持原有行为。
        escape_dismiss: 为 ``True`` 时给面板包一层 ``KeyboardListener``，按 Escape
            触发 ``on_dismiss``（WCAG 2.1.2）。默认 ``False`` 保持原控件树形状，
            避免影响面板内输入框的焦点迁移路径。

    .. note::
        本函数每次组件重渲染都会执行，但只在首次挂载或遮罩 / 锚定结构变化时
        重建浮层节点；其余情况复用同一节点、只更新定位与 ``content``，并把旧树
        控件 ID 迁移到新树。两步缺一不可：换节点或漏迁移 ID 都会让面板内的
        ``TextField`` 在逐字输入时被 remount、焦点丢失。
    """
    if (top is None) == (bottom is None):
        raise ValueError("use_float_layer 需要 top / bottom 二选一")

    layer = ft.use_ref(lambda: _FloatLayer(page))

    def sync() -> None:
        layer.current.sync(
            visible=visible,
            left=left,
            top=top,
            bottom=bottom,
            content=content,
            hole=hole,
            on_dismiss=on_dismiss,
            restore_focus=restore_focus,
            escape_dismiss=escape_dismiss,
        )

    def drop() -> None:
        layer.current.drop()

    ft.on_updated(sync)
    ft.on_unmounted(drop)


def _wrap_dismissable(
    content: ft.Control,
    on_dismiss: Callable[[], None] | None,
    escape_dismiss: bool = False,
) -> ft.Control:
    """给可关闭浮层补一条 Escape 退路（WCAG 2.1.2 无键盘陷阱）。

    只在 ``on_dismiss`` 且 ``escape_dismiss`` 同时为真时包一层 ``KeyboardListener``；
    ``autofocus=False``，不抢面板内输入框的焦点，也不拦截其它按键。
    """
    if on_dismiss is None or not escape_dismiss:
        return content

    def on_key_down(e: ft.KeyboardEvent) -> None:
        if normalize_key(getattr(e, "key", e)) == "ESCAPE":
            on_dismiss()

    return ft.KeyboardListener(content=content, on_key_down=on_key_down)


def _barrier_blocks(
    hole: tuple[float, float, float, float] | None,
    on_dismiss: Callable[[], None],
) -> list[ft.Control]:
    """遮罩矩形。给了 ``hole`` 就围出孔洞，否则整块铺满。"""

    def block(**bounds: float) -> ft.Control | None:
        # 只丢真正没有尺寸的块；left/top 为 0 是正常的位置，不是"零尺寸"。
        for key in ("width", "height"):
            if key in bounds and bounds[key] <= 0:
                return None
        return ft.Container(
            bgcolor=BARRIER_COLOR,
            on_click=lambda _e: on_dismiss(),
            **bounds,  # type: ignore[arg-type]
        )

    def keep(items: list[ft.Control | None]) -> list[ft.Control]:
        return [it for it in items if it is not None]

    if hole is None:
        return keep([block(left=0, top=0, right=0, bottom=0)])

    x, y, w, h = hole
    return keep(
        [
            block(left=0, top=0, right=0, height=y),  # 孔洞上方
            block(left=0, top=y + h, right=0, bottom=0),  # 孔洞下方
            block(left=0, top=y, width=x, height=h),  # 孔洞左侧
            block(left=x + w, top=y, right=0, height=h),  # 孔洞右侧
        ]
    )

