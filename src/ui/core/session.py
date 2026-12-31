"""页面级 UI 会话（UiSession）：把主题、语言、响应式、动效偏好收进同一个容器。

为什么需要会话
--------------

主题 / 语言 / 响应式 / 减弱动效原先都是**进程级单例**。单页应用没问题，
但同一进程里同时开两个 ``ft.Page``（多窗口、预览面板、嵌入式 FletApp）时，
A 页切深色会把 B 页一起染黑 —— 因为这些设置本质上是**页面级**的。

现在每个页面通过 :func:`session_for` 拿到自己的 :class:`UiSession`::

    theme: ThemeState              明暗 / 主色 / 字体 / 表面策略
    i18n: I18nState                语言 / 回退链 / 缺键诊断
    responsive: ResponsiveState    窗口档位（compact / medium / expanded）
    viewport: Viewport             精确窗口尺寸快照（不触发重绘）
    motion_reduced: bool           减弱动效开关

绑定时机
--------

* :class:`~ui.App` 在根组件里绑定页面与会话，并把会话推入渲染上下文；
* :func:`~ui.core.theme.ThemeProvider`、:func:`~ui.core.i18n.I18nProvider`
  在根节点绑定页面，并把 ``theme / i18n / responsive`` 三份状态推入组件树，
  子树里的 ``use_theme()`` / ``use_i18n()`` / ``use_responsive()`` 因此只看到
  本页的状态；
* :func:`~ui.core.responsive.apply_responsive` 把该页的 ``on_resize`` 接到
  本页会话的 ``responsive + viewport``，不再写全局。

旧函数兼容
----------

:func:`~ui.core.theme.theme_state`、:func:`~ui.core.i18n.i18n_state`、
:func:`~ui.core.responsive.responsive_state` 仍然可用：**没有绑定页面时返回
默认会话**，所以单页代码与纯逻辑测试一行都不用改；在页面上下文（组件渲染、
事件回调、``page.render`` 期间）里调用时，返回当前页面的会话状态。

实现说明
--------

页面 → 会话的映射用弱引用保存，页面销毁后自动移除。``ft.Page`` 在 flet 1.2
里是不可哈希对象，直接塞进 ``WeakKeyDictionary`` 会抛 ``TypeError``；因此
可哈希的页面走 ``WeakKeyDictionary``，不可哈希的页面走「id + weakref.ref」
的等价弱表（同样不持有页面强引用）。
"""

from __future__ import annotations

import weakref
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Generic, TypeVar

import flet as ft

from ui.core._flet_compat import run_with_renderer_context

if TYPE_CHECKING:
    from ui.core.i18n import I18nState
    from ui.core.responsive import ResponsiveState, Viewport
    from ui.core.theme import ThemeState

    # 只在类型注解里出现的别名：写成真表达式会在导入期求值 ``ft.Page``，而
    # flet 的 ``ft.Page`` 是懒属性 —— 一求值就把 ``flet.controls.base_page``
    # （连带 view / device_info / keyboard_key，实测 ~45ms）拖进来，
    # 每个组件模块的冷启动都要白付一遍。
    _PageRef = weakref.ref[ft.Page] | Callable[[], ft.Page | None]

__all__ = [
    "SessionContext",
    "UiSession",
    "all_sessions",
    "bind_session",
    "current_session",
    "default_session",
    "provide_session",
    "session_for",
    "unbind_session",
]

_T = TypeVar("_T")
_R = TypeVar("_R")


# ---------------------------------------------------------------------------
# 默认部件：延迟导入，避免 ui.core.session ↔ theme/i18n/responsive 的循环导入
# ---------------------------------------------------------------------------
def _new_theme() -> ThemeState:
    """为独立会话创建一份全新的主题状态。"""
    from ui.core.theme import ThemeState

    return ThemeState()


def _new_i18n() -> I18nState:
    """为独立会话创建一份全新的多语言状态。"""
    from ui.core.i18n import I18nState

    return I18nState()


def _new_responsive() -> ResponsiveState:
    """为独立会话创建一份全新的响应式状态。"""
    from ui.core.responsive import ResponsiveState

    return ResponsiveState()


def _new_viewport() -> Viewport:
    """为独立会话创建一份全新的窗口尺寸快照（默认假设宽屏 1280×800）。"""
    from ui.core.responsive import Viewport

    return Viewport()


@dataclass(eq=False)
class UiSession:
    """一个页面的全部界面偏好。

    默认构造（``UiSession()``）得到一套**干净且互不共享**的部件，适合给新页面
    使用；默认会话（:func:`default_session`）例外 —— 它复用各模块原有的单例
    状态对象，这样 ``theme_state()`` / ``i18n_state()`` / ``responsive_state()``
    在没有页面上下文时与旧版完全等价。

    ``eq=False``：会话按对象身份比较、可弱引用（``WeakSet`` 需要），不按字段值
    比较 —— 两个页面即使设置碰巧一样也是两个会话。
    """

    theme: ThemeState = field(default_factory=_new_theme)
    i18n: I18nState = field(default_factory=_new_i18n)
    responsive: ResponsiveState = field(default_factory=_new_responsive)
    motion_reduced: bool = False
    viewport: Viewport = field(default_factory=_new_viewport)

    def snapshot(self) -> dict[str, str | bool]:
        """机器可读快照：便于日志、断言与 AI 智能体复算。"""
        return {
            "theme_mode": self.theme.mode_name,
            "theme_setting": self.theme.mode,
            "primary": self.theme.primary,
            "locale": self.i18n.locale,
            "size_class": self.responsive.size_class,
            "motion_reduced": self.motion_reduced,
        }


# ---------------------------------------------------------------------------
# 页面 → 会话的弱引用表
# ---------------------------------------------------------------------------
#: 可哈希页面（测试用 FakePage、未来 flet 若恢复可哈希）走标准弱键字典。
_SESSIONS: weakref.WeakKeyDictionary[ft.Page, UiSession] = (
    weakref.WeakKeyDictionary()
)

#: 不可哈希页面（flet 1.2 的 ft.Page：定义了 __eq__ 而 __hash__ 为 None）走
#: 「id → (弱引用, session)」。回调里核对 ref 身份，避免 id 复用误删新条目。
_UNHASHABLE: dict[int, tuple[_PageRef, UiSession]] = {}

_DEFAULT: UiSession | None = None


def default_session() -> UiSession:
    """进程级默认会话：没有页面/未绑定页面时的回退目标。

    复用 :mod:`ui.core.theme` / :mod:`ui.core.i18n` / :mod:`ui.core.responsive`
    的模块级单例状态，因此旧函数（无页面上下文时）返回的就是这些单例本身。
    """
    global _DEFAULT
    if _DEFAULT is None:
        from ui.core import i18n as _i18n
        from ui.core import responsive as _responsive
        from ui.core import theme as _theme

        _DEFAULT = UiSession(
            theme=_theme._state,
            i18n=_i18n._state,
            responsive=_responsive._state,
            viewport=_responsive.Viewport(),
            motion_reduced=False,
        )
    return _DEFAULT


def _context_page() -> ft.Page | None:
    """当前 flet 上下文绑定的页面；不在页面上下文（模块导入、纯函数测试）返回 ``None``。"""
    try:
        return ft.context.page
    except RuntimeError:
        return None


def _lookup(page: ft.Page) -> UiSession | None:
    """查页面已绑定的会话（不创建）；兼容可哈希与不可哈希页面。"""
    if type(page).__hash__ is not None:
        try:
            found = _SESSIONS.get(page)
        except TypeError:
            found = None
        if found is not None:
            return found
    entry = _UNHASHABLE.get(id(page))
    if entry is not None and entry[0]() is page:
        return entry[1]
    return None


def _store(page: ft.Page, session: UiSession) -> None:
    """把页面与会话写进弱引用表（同页重复写会覆盖为最新会话）。"""
    if type(page).__hash__ is not None:
        try:
            _SESSIONS[page] = session
            return
        except TypeError:
            pass
    page_id = id(page)

    def _cleanup(ref: weakref.ref[ft.Page]) -> None:
        entry = _UNHASHABLE.get(page_id)
        if entry is not None and entry[0] is ref:
            _UNHASHABLE.pop(page_id, None)

    try:
        ref: _PageRef = weakref.ref(page, _cleanup)
    except TypeError:
        # 极少数连弱引用都不支持的页面对象：退化为强引用回调。
        ref = lambda: page
    _UNHASHABLE[page_id] = (ref, session)


def _remove(page: ft.Page) -> UiSession | None:
    """移除页面绑定并返回旧会话（没有则 ``None``）。"""
    if type(page).__hash__ is not None:
        try:
            found = _SESSIONS.pop(page, None)
        except TypeError:
            found = None
        if found is not None:
            return found
    entry = _UNHASHABLE.pop(id(page), None)
    if entry is not None and entry[0]() is page:
        return entry[1]
    return None


def session_for(page: ft.Page | None = None) -> UiSession:
    """取得页面绑定的界面会话；没有就创建并绑定。

    Args:
        page: 目标页面。``None``（默认）表示「当前页面」：在组件渲染、事件回调
            与 ``page.render`` 期间取 ``ft.context.page``；不在任何页面上下文里
            时回退到 :func:`default_session`。

    Returns:
        该页面的 :class:`UiSession`（同一页面多次调用返回同一对象）。
    """
    target = _context_page() if page is None else page
    if target is None:
        return default_session()
    session = _lookup(target)
    if session is None:
        session = UiSession()
        _store(target, session)
    return session


def bind_session(page: ft.Page, session: UiSession | None = None) -> UiSession:
    """把页面显式绑定到会话（幂等）。

    通常不用手动调用：``App`` / ``ThemeProvider`` / ``I18nProvider`` /
    ``apply_responsive`` 在根节点自动完成。需要让页面复用某个既有会话（例如
    多窗口共享同一份主题配置）时可用它显式绑定。

    Args:
        page: 目标页面。
        session: 要绑定的会话；``None`` 表示复用该页已有会话（没有则新建）。

    Returns:
        绑定后的 :class:`UiSession`。
    """
    if session is None:
        return session_for(page)
    _store(page, session)
    return session


def unbind_session(page: ft.Page) -> UiSession | None:
    """解除页面与会话的绑定并返回旧会话（页面销毁会自动清理，一般不需要手动调用）。"""
    return _remove(page)


def current_session() -> UiSession:
    """当前页面上下文对应的会话；不在页面上下文时返回默认会话。"""
    return session_for()


def all_sessions() -> tuple[UiSession, ...]:
    """当前进程内所有活跃会话（默认会话在前，按页面去重）。"""
    default = default_session()
    seen: set[int] = {id(default)}
    result: list[UiSession] = [default]
    for session in list(_SESSIONS.values()):
        if id(session) not in seen:
            seen.add(id(session))
            result.append(session)
    for ref, session in list(_UNHASHABLE.values()):
        if ref() is not None and id(session) not in seen:
            seen.add(id(session))
            result.append(session)
    return tuple(result)


# ---------------------------------------------------------------------------
# 会话级 context：默认值按「当前页面的会话」动态解析
# ---------------------------------------------------------------------------
class SessionContext(Generic[_T]):
    """以当前页面会话为默认值的 flet context provider。

    与 ``ft.create_context`` 用法一致（可作为 ``ft.use_context`` 的入参，也可
    用 ``ctx(value, callback)`` 把显式值推给子树），区别只有一点：
    ``default_value`` 是**动态属性** —— 每次读取都按当前页面的会话解析，
    而不是构造时写死的一份全局状态。

    两层兜底因此成立：

    * Provider 在子树里显式推送了本页状态 → ``use_context`` 命中祖先上下文；
    * 没挂 Provider（旧单页代码、``apply_responsive`` 单独使用）→ 默认值动态
      落到当前页面会话的状态，同时照样登记 observable 订阅。
    """

    def __init__(
        self,
        resolve: Callable[[UiSession], _T],
        *,
        name: str = "",
    ) -> None:
        self._key: object = object()
        self._resolve: Callable[[UiSession], _T] = resolve
        self._name: str = name

    @property
    def default_value(self) -> _T:
        """当前页面会话对应的状态对象（可观察：``use_context`` 会挂订阅）。"""
        return self._resolve(current_session())

    def __call__(self, value: _T, callback: Callable[[], _R]) -> _R:
        """在当前渲染器的上下文栈里压入 ``value`` 执行 ``callback``。"""
        return run_with_renderer_context(self._key, value, callback)

    def __repr__(self) -> str:
        label = f" {self._name!r}" if self._name else ""
        return f"SessionContext({self._key!r}{label})"


def provide_session(session: UiSession, callback: Callable[[], _R]) -> _R:
    """把会话的 theme / i18n / responsive 三份状态推进当前渲染上下文。

    在组件渲染期间调用（``ThemeProvider`` / ``I18nProvider`` / ``App``），
    之后在 ``callback`` 里创建的组件都会把这三份状态记进自己的上下文快照，
    子树里的 ``use_theme()`` / ``use_i18n()`` / ``use_responsive()`` 直接命中。

    Args:
        session: 要下发的页面会话。
        callback: 在上下文内执行的构建函数（通常是 ``build()``）。

    Returns:
        ``callback`` 的返回值。
    """
    from ui.core.i18n import i18n_context
    from ui.core.responsive import responsive_context
    from ui.core.theme import theme_context

    return theme_context(
        session.theme,
        lambda: i18n_context(
            session.i18n,
            lambda: responsive_context(session.responsive, callback),
        ),
    )
