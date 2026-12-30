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

浮层复用节点需要触碰 flet 的几项运行时细节（控件身份、冻结标记、父子链、
会话增量补丁）。这些访问全部收口在 :mod:`ui.core._flet_compat` 语义适配层：
每项能力都先探测，失败会记录 warning/error 并返回失败，本模块据此把浮层
**整块重建**（而不是留下半更新的节点），保证焦点与事件在 flet 升级后仍安全。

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
from collections.abc import Callable
from typing import Any

import flet as ft

from ui.core._flet_compat import (
    can_patch_overlay_tree,
    can_rebind_overlay_tree,
    carry_control_identities,
    overlay_session_index,
    patch_overlay_session,
    rebind_overlay_parents,
    unfreeze_overlay_tree,
)
from ui.core.a11y import normalize_key

__all__ = ["BARRIER_COLOR", "carry_identities", "overlay_usable", "use_float_layer"]

#: 遮罩颜色：几乎全透明，但足以参与命中测试（拦截"点击外部"）。
BARRIER_COLOR = ft.Colors.with_opacity(0.01, ft.Colors.BLACK)


def carry_identities(old: object, new: object) -> None:
    """把旧控件树里每个控件的身份按结构位置搬到新树的同型控件上。

    这是保住面板内 ``TextField`` 焦点的**关键**：浮层面板不在
    ``@ft.component`` 的冻结重渲染路径里，而是挂在 ``page.overlay`` 下的
    裸控件树、靠 ``page.update()`` 刷新；不迁移控件身份，两棵新造的树会被
    当成整块替换，输入框随之被重新挂载、每敲一个字符就失焦。

    配对规则：深度优先、同类型才迁移；控件数量/类型变了（比如切格式、隐藏
    透明度条）时能配对的配对、多出来的保留新身份，交给 flet 正常地增删。

    flet 私有细节的探测与失败回滚在 :func:`ui.core._flet_compat.carry_control_identities`；
    这里保留原公开入口，迁移失败时由调用方走整块重建。

    Args:
        old: 上一帧控件树。
        new: 当前帧控件树。
    """
    carry_control_identities(old, new)


def overlay_usable(page: ft.Page) -> bool:
    """当前渲染路径下 ``page.overlay`` 是否真的会显示。

    ``page.render`` 把组件渲染进根视图，``page.views`` 保持为 ``[View]``；
    ``page.render_views`` 则把渲染结果整体赋给 ``page.views``，此时它是
    一个未展开的组件对象而不是列表 —— 浮层被视图栈遮住。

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
    换成新对象，面板内的 ``TextField`` 会被 remount —— 控件身份一变焦点就没了，
    用户只能敲一个字符点一次输入框。

    所以结构没变时**复用同一个节点**，只改定位与 ``content``，并借
    :func:`carry_identities` 把旧树控件身份迁移到新树；复用路径按 flet 能力择优：
    真会话走冻结增量 diff（只发变化字段），否则走 ``page.update()`` 并重绑
    父子链/索引；任何一步能力缺失或失败都退化为**整块重建**，不留下半更新节点。
    只有遮罩孔洞 / 锚定方式这类结构性变化才必然重建 —— 那种情况控件树本来
    就要换形，重建才是正确行为。

    ``page`` 只用到 ``overlay``（list）与 ``update()``，可用假对象单测。
    """

    def __init__(self, page: ft.Page) -> None:
        """保存页面引用与当前挂载状态。"""
        self.page = page
        self.node: ft.Control | None = None
        self.sig: tuple[Any, ...] | None = None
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
        sig: tuple[Any, ...] = (
            hole,
            on_dismiss is not None,
            top is not None,
            escape_dismiss,
        )
        if self.node is not None and self.sig == sig:
            box = self.node.controls[-1]  # 定位容器永远排在遮罩之后，即最后一项
            if (
                content is self.content
                and box.left == left
                and box.top == top
                and box.bottom == bottom
            ):
                # 内容与定位都没变（例如时间轮盘已在原地更新过）：整帧零成本跳过，
                # 不做迁移 / diff / page.update。
                return
            if isinstance(box, ft.Container) and self._update_reused(
                box,
                content=content,
                left=left,
                top=top,
                bottom=bottom,
                on_dismiss=on_dismiss,
                escape_dismiss=escape_dismiss,
            ):
                return

        # 结构变了（首次挂载、遮罩孔洞、锚定方式）或复用能力降级：整块重建。
        self._rebuild(
            left=left,
            top=top,
            bottom=bottom,
            content=content,
            hole=hole,
            on_dismiss=on_dismiss,
            escape_dismiss=escape_dismiss,
            sig=sig,
        )

    def _update_reused(
        self,
        box: ft.Container,
        *,
        content: ft.Control,
        left: float,
        top: float | None,
        bottom: float | None,
        on_dismiss: Callable[[], None] | None,
        escape_dismiss: bool,
    ) -> bool:
        """复用现有定位容器；成功返回 ``True``，任何能力缺失/失败返回 ``False``。"""
        session = getattr(self.page, "session", None)
        if can_patch_overlay_tree(session):
            return self._patch_incremental(
                box,
                session,
                content=content,
                left=left,
                top=top,
                bottom=bottom,
                on_dismiss=on_dismiss,
                escape_dismiss=escape_dismiss,
            )
        if can_rebind_overlay_tree(session):
            return self._reuse_via_update(
                box,
                content=content,
                left=left,
                top=top,
                bottom=bottom,
                on_dismiss=on_dismiss,
                escape_dismiss=escape_dismiss,
            )
        return False

    def _patch_incremental(
        self,
        box: ft.Container,
        session: object,
        *,
        content: ft.Control,
        left: float,
        top: float | None,
        bottom: float | None,
        on_dismiss: Callable[[], None] | None,
        escape_dismiss: bool,
    ) -> bool:
        """增量路径：直接对定位容器做冻结 diff，只发变化字段。"""
        same_content = content is self.content
        previous_content = box.content
        if same_content:
            previous = {"left": box.left, "top": box.top, "bottom": box.bottom}
            current: dict[str, Any] = {
                "left": left,
                "top": top,
                "bottom": bottom,
            }
            wrapped: ft.Control | None = None
        else:
            wrapped = _wrap_dismissable(content, on_dismiss, escape_dismiss)
            previous = {
                "content": box.content,
                "left": box.left,
                "top": box.top,
                "bottom": box.bottom,
            }
            current = {
                "content": wrapped,
                "left": left,
                "top": top,
                "bottom": bottom,
            }
            box.content = wrapped
        if not patch_overlay_session(
            session,
            prev_control=previous,
            control=current,
            parent=box,
            path=[],
            frozen=True,
        ):
            box.content = previous_content
            return False
        if wrapped is not None and not unfreeze_overlay_tree(wrapped):
            # 补丁已发出但解冻失败：恢复定位容器内容，让调用方整块重建保证一致。
            box.content = previous_content
            return False
        box.left = left
        box.top = top
        box.bottom = bottom
        self.content = content
        return True

    def _reuse_via_update(
        self,
        box: ft.Container,
        *,
        content: ft.Control,
        left: float,
        top: float | None,
        bottom: float | None,
        on_dismiss: Callable[[], None] | None,
        escape_dismiss: bool,
    ) -> bool:
        """整页 diff 复用路径：迁移控件身份、重绑父子链与索引后再 ``page.update()``。"""
        wrapped = _wrap_dismissable(content, on_dismiss, escape_dismiss)
        old_content = box.content
        if isinstance(old_content, ft.Control):
            if not carry_control_identities(old_content, wrapped):
                return False
        old_left, old_top, old_bottom = box.left, box.top, box.bottom
        session = getattr(self.page, "session", None)
        index = overlay_session_index(session) if session is not None else None
        box.left = left
        if top is not None:
            box.top, box.bottom = top, None
        else:
            box.bottom, box.top = bottom, None
        box.content = wrapped
        # 新子树沿用旧身份走非冻结 diff，不会被当成「新增」重新挂载；
        # 必须显式补回父子链与 session 索引，否则浮层内控件点击会被事件护栏丢弃。
        if not rebind_overlay_parents(wrapped, box, index):
            box.left, box.top, box.bottom = old_left, old_top, old_bottom
            box.content = old_content
            return False
        self.page.update()
        self.content = content
        return True

    def _rebuild(
        self,
        *,
        left: float,
        top: float | None,
        bottom: float | None,
        content: ft.Control,
        hole: tuple[float, float, float, float] | None,
        on_dismiss: Callable[[], None] | None,
        escape_dismiss: bool,
        sig: tuple[Any, ...],
    ) -> None:
        """整块重建浮层节点（始终可用的安全路径）。"""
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
        控件身份迁移到新树。两步缺一不可：换节点或漏迁移身份都会让面板内的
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
