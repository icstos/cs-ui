"""焦点与语义运行时原语（Flet 侧）。

:mod:`ui.core.a11y` 是**纯数据 + 纯算法**（不 import flet，Agent 可直接复算）；
本模块把那份契约落到控件树上，提供给自绘交互控件复用：

* :func:`use_focus_visible` —— 一对 ``on_did_gain_accessibility_focus`` /
  ``on_did_lose_accessibility_focus`` 回调，驱动键盘焦点环；
* :func:`semantic_button` —— 把 ``Container(on_click=...)`` 升级成
  「可访问名称 + 按钮角色 + 可聚焦 + 可见焦点环」的语义按钮；
* :func:`roving_key_handler` —— 把 :func:`ui.core.a11y.roving_next` 接到
  ``KeyboardListener.on_key_down``，让菜单 / 标签 / 网格共用一套方向键语义。

设计取舍
--------
Flet 1.2 没有 ``Focus`` widget，也不提供 ``page.focus`` 查询；可聚焦语义节点
由 :class:`flet.Semantics` 的 ``focusable=True`` 承担（配合 ``on_tap`` 接收
辅助技术与键盘激活），而指针点击仍由内层 ``Container.on_click`` 处理 —— 两条
路径各管各的，不会重复触发。焦点环由 ``focus_ring`` 单一令牌给出（2px 实心主色，
跨八套主色与明暗主题均为 ~5:1，满足 WCAG 2.2 AA 1.4.11 / 2.4.7）。

性能：所有值对象（``BoxShadow`` / ``BorderSide``）共享 :mod:`ui.core.tokens`
缓存，``use_focus_visible`` 只在焦点进出时触发一次局部重渲染，不增加按键监听。
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

import flet as ft

from ui.core.a11y import normalize_key, roving_next, trap_focus
from ui.core.tokens import focus_ring

__all__ = [
    "focus_indicator",
    "roving_key_handler",
    "semantic_button",
    "trap_key_handler",
    "use_focus_visible",
]

_FOCUS_GAIN = "on_did_gain_accessibility_focus"
_FOCUS_LOSE = "on_did_lose_accessibility_focus"


def focus_indicator(
    focused: bool, *, color: ft.ColorValue | None = None
) -> list[ft.BoxShadow] | None:
    """返回焦点环阴影列表；未聚焦时返回 ``None``（零额外绘制）。"""
    return [focus_ring(color)] if focused else None


def use_focus_visible() -> tuple[
    bool,
    Callable[[ft.ControlEvent], None],
    Callable[[ft.ControlEvent], None],
]:
    """组件内一对焦点进出回调；供 ``Semantics`` / ``Container.shadow`` 复用。

    返回 ``(focused, on_gain, on_lose)``。只能在 ``@ft.component`` 渲染期间调用。
    """
    focused, set_focused = ft.use_state(False)
    return focused, lambda _e: set_focused(True), lambda _e: set_focused(False)


@ft.component
def semantic_button(
    content: ft.Control,
    *,
    label: str,
    identifier: str | None = None,
    on_activate: Callable[[ft.ControlEvent], None] | None = None,
    selected: bool | None = None,
    expanded: bool | None = None,
    checked: bool | None = None,
    disabled: bool = False,
    tooltip: str | None = None,
    radius: float | None = None,
    focus_shadow: bool = True,
) -> ft.Control:
    """把自绘可点控件包成语义按钮（可访问名称 + 角色 + 焦点 + 焦点环）。

    ``content`` 上的 ``on_click`` 保留给指针；``Semantics.on_tap`` 负责辅助技术
    与键盘激活，两者不会互相触发。调用方若不需要额外 ``Container`` 包裹，可直接
    用 :func:`use_focus_visible` 与 :func:`focus_indicator` 自行组合。

    Args:
        content: 视觉内容（已含 ``on_click`` 的 ``Container`` 等）。
        label: 可访问名称（WCAG 2.5.3 / 4.1.2），建议包含可见文字。
        identifier: 稳定的语义标识，供原生自动化与测试按 ID 查找。
        on_activate: 键盘 / 辅助技术激活时调用，签名与 ``on_click`` 一致。
        selected / expanded / checked: 需要播报的状态（对应 ``4.1.2`` Value）。
        disabled: 禁用时关闭可聚焦与点击语义。
        tooltip: 同时给悬停提示（与 ``label`` 同源，避免两处文案漂移）。
        radius: 焦点环圆角；``None`` 时不额外加圆角容器。
        focus_shadow: 是否绘制 ``focus_ring`` 焦点环。
    """
    focused, on_gain, on_lose = use_focus_visible()
    shown = content
    if focus_shadow or radius is not None:
        shown = ft.Container(
            content=content,
            border_radius=radius,
            shadow=focus_indicator(focused) if focus_shadow else None,
        )
    return ft.Semantics(
        content=shown,
        label=label,
        identifier=identifier,
        button=True,
        focusable=not disabled,
        container=True,
        selected=selected,
        expanded=expanded,
        checked=checked,
        tooltip=tooltip or label,
        on_tap=None if (disabled or on_activate is None) else on_activate,
        on_did_gain_accessibility_focus=on_gain,
        on_did_lose_accessibility_focus=on_lose,
        exclude_semantics=False,
    )


def roving_key_handler(
    keys: Sequence[str],
    active: str | None,
    *,
    orientation: str = "vertical",
    loop: bool = True,
    disabled: Iterable[str] = (),
    on_move: Callable[[str], None] | None = None,
    on_activate: Callable[[str], None] | None = None,
    on_dismiss: Callable[[], None] | None = None,
    on_home: Callable[[], None] | None = None,
    on_end: Callable[[], None] | None = None,
) -> Callable[[Any], None]:
    """通用方向键分发器：把契约里的 ``roving_next`` 接到 ``KeyboardListener``。

    命中方向键 / Home / End 时调用 ``on_move(target)``；Enter / Space 调用
    ``on_activate(active)``；Escape 调 ``on_dismiss()``。未命中时**静默返回**，
    让事件继续流向内层 ``TextField`` 等原生控件（不吞输入）。
    """
    def handler(e: Any) -> None:
        name = normalize_key(getattr(e, "key", e))
        if name == "ESCAPE" and on_dismiss is not None:
            on_dismiss()
            return
        if name in ("ENTER", "SPACE") and on_activate is not None and active is not None:
            on_activate(active)
            return
        if name == "HOME" and on_home is not None:
            on_home()
            return
        if name == "END" and on_end is not None:
            on_end()
            return
        target = roving_next(
            keys, active, name,
            orientation=orientation, loop=loop, disabled=disabled,
        )
        if target is not None and target != active and on_move is not None:
            on_move(target)

    return handler


def trap_key_handler(
    focusables: Sequence[str],
    active: str | None,
    *,
    on_move: Callable[[str], None],
    on_dismiss: Callable[[], None] | None = None,
    loop: bool = True,
) -> Callable[[Any], None]:
    """模态焦点环的 Tab / Shift+Tab / Escape 分发器（Radix FocusTrap 对应物）。"""
    def handler(e: Any) -> None:
        target = trap_focus(focusables, active, e, loop=loop)
        if target is None:
            if on_dismiss is not None:
                on_dismiss()
            return
        if target != active:
            on_move(target)

    return handler
