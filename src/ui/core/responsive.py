"""响应式：窗口宽度 → 三档布局策略。

为什么是"三档"而不是六档
------------------------

:data:`~ui.core.tokens.BREAKPOINT` 里有六个断点（xs…xxl），那是**栅格换列**需要的
粒度；布局**策略**只要三档就够了，而且再多就是把同一件事切成碎片：

=========  ==================  ================================================
窗口类      宽度                布局上真正变了什么
=========  ==================  ================================================
compact    < 768               单列；侧栏收起；页头操作折到第二行；内边距 16
medium     768 – 1199          两列；侧栏可常驻；内边距 24
expanded   ≥ 1200              侧栏 + 内容 + 大纲三栏；内边距 32；内容居中限宽
=========  ==================  ================================================

六个断点里的 md(768) 与 xl(1200) 正好是这三档的分界，所以「组件认为自己是窄屏」
与「ResponsiveRow 已经换列」永远同步 —— 这一条比多一档粒度重要得多。

性能：只在**跨档**时通知
------------------------

``page.on_resize`` 每拖一个像素就触发一次。若把宽度写进 observable，每次都会通知
订阅者重绘整棵子树 —— 拖动窗口时画面会变成幻灯片。所以：

* :class:`ResponsiveState` 只有 ``size_class`` 一个字段，**赋值前先比较**，
  跨档才写（写 observable 字段即通知）；
* 精确宽度放在 :func:`viewport` 返回的不可变快照里，更新它**不触发任何重绘**；
* 需要"跟着像素连续变化"的东西（图片宽度、图表画布）**不要**走这里 ——
  交给 Flutter 的 ``expand`` / ``ResponsiveRow`` / ``on_size_change``，
  那是在渲染层解决的，不经过 Python。

一句话：**结构性变化走 Python（跨档，罕见），连续性变化走 Flutter（每帧，免费）。**

用法::

    from ui import use_responsive, Grid, PageLayout

    @ft.component
    def Page() -> ft.Control:
        r = use_responsive()            # 跨档时本组件重绘
        return PageLayout(
            title="用户管理",
            controls=[
                Grid(min_col_width=260, controls=cards),   # 换列在 Flutter 侧
                ViewPanel if r.size_class != "compact" else None,
            ],
        )
"""

from __future__ import annotations

import asyncio
import contextlib
import weakref
from dataclasses import dataclass
from typing import Any

import flet as ft

from ui.core.session import (
    SessionContext,
    UiSession,
    current_session,
    default_session,
    session_for,
)
from ui.core.tokens import BREAKPOINT

__all__ = [
    "COLUMNS",
    "SIZE_CLASSES",
    "ResponsiveState",
    "Viewport",
    "adaptive_field",
    "apply_responsive",
    "at_least",
    "is_compact",
    "pick",
    "reset",
    "resolve",
    "responsive_context",
    "responsive_state",
    "size_class",
    "update",
    "use_compact",
    "use_responsive",
    "viewport",
]

#: 三档窗口类，窄 → 宽。顺序即"能力递增"，取值时可以直接比下标。
SIZE_CLASSES: tuple[str, ...] = ("compact", "medium", "expanded")

#: 每档的栅格列数 —— 正好是 Material 3 的 4 / 8 / 12 列。
#: 卡片墙、表单、统计块都按这个数算 `col`，于是"一屏几列"在框架里只有一个答案。
COLUMNS: dict[str, int] = {"compact": 4, "medium": 8, "expanded": 12}

#: 窗口类分界：与 :data:`BREAKPOINT` 的 md / xl 同源，不另写数字。
_BOUNDS: tuple[tuple[str, int], ...] = (
    ("expanded", BREAKPOINT["xl"]),
    ("medium", BREAKPOINT["md"]),
)

#: 宽度未知时的假设值。宁可假设成"宽敞"也不假设成"紧凑"：
#: 猜宽了最多是多留一点白，猜窄了会把侧栏永久收起来、让用户以为功能没了。
_DEFAULT_WIDTH: float = 1280.0
_DEFAULT_HEIGHT: float = 800.0


# ---------------------------------------------------------------------------
# 纯函数：给定宽度，回答"算哪一档"
# ---------------------------------------------------------------------------
def size_class(width: float | int | None) -> str:
    """宽度 → ``compact`` / ``medium`` / ``expanded``。

    边界取**左闭右开**（``>= 768`` 即 medium）：断点值本身属于更宽的那一档。
    这样 768 整的窗口不会因为浮点误差在两档之间抖动。
    """
    w = _coerce(width)
    for name, lower in _BOUNDS:
        if w >= lower:
            return name
    return "compact"


def at_least(width: float | int | None, breakpoint: str) -> bool:
    """宽度是否达到某个断点（``"sm"`` / ``"md"`` / …）。

    给"只要一个阈值"的场合用：比如窄屏隐藏次要操作、宽屏才显示大纲栏。
    非法断点名返回 ``False``（而不是抛）—— 布局判断不该让整页起不来。
    """
    floor = BREAKPOINT.get(str(breakpoint).strip().lower())
    if floor is None:
        return False
    return _coerce(width) >= floor


def pick[T](
    width: float | int | None,
    *,
    compact: T,
    medium: T | None = None,
    expanded: T | None = None,
) -> T:
    """按当前档取值，未给出的宽档**沿窄档继承**。

    ``pick(w, compact=1, expanded=3)`` 在中等窗口上得到 1 —— 这是"渐进增强"的
    默认语义：先保证窄屏能看，再给宽屏加成，不必把三档都写满。
    """
    cls = size_class(width)
    if cls == "expanded":
        return expanded if expanded is not None else (
            medium if medium is not None else compact
        )
    if cls == "medium":
        return medium if medium is not None else compact
    return compact


def resolve(value: Any, width: float | int | None = None) -> Any:
    """把 ``int | {"compact": 1, "medium": 2, "expanded": 3}`` 解析成当前档的值。

    组件属性想支持"按断点给不同值"时，只要在构建时过一遍这个函数；字典里缺的
    档位同样沿窄档继承（``{"compact": 1, "expanded": 3}`` 在中等屏上是 1）。
    """
    if not isinstance(value, dict):
        return value
    table = {str(k).strip().lower(): v for k, v in value.items()}
    base = table.get("compact", next(iter(table.values()), None))
    return pick(
        width if width is not None else viewport().width,
        compact=base,
        medium=table.get("medium"),
        expanded=table.get("expanded"),
    )


def is_compact(width: float | int | None = None) -> bool:
    """宽度是否落在 ``compact`` 档；不传宽度时读当前 :func:`viewport`。

    与 :func:`size_class` 同一边界，只是把最常见的那句判断收成一个名字 ——
    组件里读起来是「窄屏吗」，而不是「档位字符串等于什么」。
    """
    return size_class(viewport().width if width is None else width) == "compact"


def adaptive_field(
    vertical: bool,
    width: float | int | None,
    *,
    compact: bool,
) -> tuple[bool, bool]:
    """表单字段的统一响应式布局决策：返回 ``(vertical, fill)``。

    这是 Input / SelectBox / NumberInput / MultiSelect / PanelField 等
    「标签 + 字段」控件共用的一条纯规则 —— 规则只有一处，组件之间就不会各
    自漂移：

    * **compact**：标签挪到控件上方、字段铺满可用宽度（``fill=True``）。
      窄屏里左侧 150px 的标签列会把 320px 的内容区切掉一半，横排再宽一点
      就直接溢出；上下排布把整幅宽度留给控件，这是移动端表单的常态。
    * **非 compact**：保持调用方给的 ``vertical``；显式 ``width=None`` 也铺满。

    Args:
        vertical: 调用方显式要求「标签在上」。
        width: 调用方给的字段宽度；``None`` 表示「跟随父容器铺满」。
        compact: 当前是否为 compact 档（由 :func:`use_compact` 或窗口类得到）。

    Returns:
        ``(vertical, fill)``：前者决定标签位置，后者决定字段是否取消固定宽度。
    """
    return (bool(vertical) or bool(compact), width is None or bool(compact))


# ---------------------------------------------------------------------------
# 状态
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Viewport:
    """窗口尺寸快照。**不可变**：换尺寸就换一个新的，避免"读一半被改掉"。"""

    width: float = _DEFAULT_WIDTH
    height: float = _DEFAULT_HEIGHT

    @property
    def size_class(self) -> str:
        return size_class(self.width)

    @property
    def columns(self) -> int:
        return COLUMNS[self.size_class]

    @property
    def is_compact(self) -> bool:
        return self.size_class == "compact"


@ft.observable
@dataclass
class ResponsiveState:
    """页面响应式状态（档位）。

    每个页面由 :class:`~ui.core.session.UiSession` 持有一份自己的
    :class:`ResponsiveState`；:func:`responsive_state` 在没有页面上下文时
    回退到默认会话。**只有一个 observable 字段**是有意的：``size_class``
    赋值即通知，所以只要保证"值没变就不赋值"，就不会出现拖动窗口时每像素
    重绘一次。精确宽度放在会话的 :attr:`UiSession.viewport` 里，更新它不触发
    重绘。
    """

    size_class: str = "expanded"

    # ---- 查询 ----

    @property
    def columns(self) -> int:
        """当前档的栅格列数（4 / 8 / 12）。"""
        return COLUMNS[self.size_class]

    @property
    def is_compact(self) -> bool:
        return self.size_class == "compact"

    @property
    def is_expanded(self) -> bool:
        return self.size_class == "expanded"


#: 默认会话的响应式状态（无页面上下文时 :func:`responsive_state` 返回它）
_state = ResponsiveState()


class _BoundPages:
    """已挂过 ``on_resize`` 的页面集合（按对象身份弱持有）。

    不能直接用 ``weakref.WeakSet[ft.Page]``：flet 1.2 的 ``ft.Page`` 定义了
    ``__eq__`` 而 ``__hash__`` 为 ``None``（不可哈希），放进 ``WeakSet`` 会抛
    ``TypeError``。这里用「id → weakref.ref」达到同样效果：不持有页面强引用，
    页面销毁自动清理；比较时核对 ``ref() is page`` 防止 id 复用误判。
    """

    def __init__(self) -> None:
        self._refs: dict[int, weakref.ref[ft.Page]] = {}

    def __contains__(self, page: object) -> bool:
        ref = self._refs.get(id(page))
        return ref is not None and ref() is page

    def add(self, page: ft.Page) -> None:
        page_id = id(page)

        def _cleanup(ref: weakref.ref[ft.Page]) -> None:
            current = self._refs.get(page_id)
            if current is ref:
                self._refs.pop(page_id, None)

        self._refs[page_id] = weakref.ref(page, _cleanup)


_BOUND_PAGES = _BoundPages()

#: 供 :func:`use_responsive` 订阅；默认值按当前页面会话动态解析，所以没挂
#: Provider 的孤立组件也能拿到状态（与 :data:`ui.core.theme.theme_context` 同一套做法）。
responsive_context: SessionContext[ResponsiveState] = SessionContext(
    lambda session: session.responsive, name="responsive"
)


def responsive_state(page: ft.Page | None = None) -> ResponsiveState:
    """拿到页面的响应式状态。

    Args:
        page: 目标页面；``None`` 取当前页面的会话，不在页面上下文时回退默认会话。

    组件里请用 :func:`use_responsive` —— 它会自动订阅，跨档时重绘。这个函数
    只给**非组件环境**（启动代码、纯控件 ``init()``、单测）用。
    """
    return session_for(page).responsive


def viewport(page: ft.Page | None = None) -> Viewport:
    """当前页面会话的窗口尺寸快照（不订阅、不重绘）。"""
    return session_for(page).viewport


def use_responsive() -> ResponsiveState:
    """订阅当前页面的响应式状态。**必须在组件体内调用**。

    返回的对象一跨档就换值，本组件随之重绘 —— 所以调用方可以放心地用它做
    "窄屏换成另一种布局"这类结构性判断（``if r.is_compact: ...``）。
    但**不要**用它做逐像素的算术（``width * 0.5``）：那是 Flutter 的活。
    """
    return ft.use_context(responsive_context)


def use_compact() -> bool:
    """组件体内判断当前是否 compact，并订阅跨档重绘。

    ``use_responsive().is_compact`` 的语义糖：表单类组件只需要回答「窄屏吗」，
    在 ``ui()`` 开头调用一次即可，跨档时组件自动重绘到新布局。

    走 ``ft.use_page_size(select)``：按组件订阅页面宽度、只在跨过边界时重渲染，
    不占用 ``page.on_resize`` 这个单槽位，因此**不依赖 ``apply_responsive(page)``
    也能响应窗口档位变化**。尚未挂到页面上的环境（单元测试 / 无头构建）里退回
    全局 :func:`use_responsive`，与走全局状态时一致。
    """
    try:
        page = ft.context.page
    except RuntimeError:
        page = None
    if page is None:
        return use_responsive().is_compact
    return bool(ft.use_page_size(_page_is_compact))


def _page_width(size: object) -> float:
    """从页面尺寸上报里取宽度；尚未布局（``<= 0`` / 缺失）时退回默认假设。

    ``ft.use_page_size`` 首帧读的是 ``page.width``，客户端还没布局时它是 0。
    0 在断点表里是合法值（``xs``），直接拿去分档会把整页判成 compact 再跳回宽屏，
    所以这里与 :func:`_coerce` 的「宁宽勿窄」策略保持同一条线。
    """
    width = getattr(size, "width", None)
    return _DEFAULT_WIDTH if not width or width <= 0 else float(width)


def _page_is_compact(size: object) -> bool:
    """页面尺寸上报 → 是否 compact（``use_page_size`` 的 select 纯函数）。"""
    return size_class(_page_width(size)) == "compact"


# ---------------------------------------------------------------------------
# 更新
# ---------------------------------------------------------------------------
def _coerce(value: Any) -> float:
    """把任意输入变成合理的宽度值：非数字 / None / 负数都退回默认假设。

    **0 是合法宽度**（``BREAKPOINT["xs"]`` 就是 0，断点表要用它算归类），
    所以只把负数与 NaN 当成"没量到"。
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        return _DEFAULT_WIDTH
    if number != number or number < 0:  # NaN / 负数
        return _DEFAULT_WIDTH
    return number


def _update_session(
    session: UiSession,
    width: float | int | None,
    height: float | int | None = None,
) -> str:
    """把新尺寸写进指定会话，返回新档位。**跨档才会触发重绘**。"""
    w = _coerce(width)
    h = _coerce(height)
    session.viewport = Viewport(w, h)
    cls = size_class(w)
    # 先比较再赋值：observable 的"赋值即通知"没有去重，无条件写就是每像素一帧。
    if cls != session.responsive.size_class:
        session.responsive.size_class = cls
    return cls


def update(width: float | int | None, height: float | int | None = None) -> str:
    """写入新窗口尺寸，返回新档位。**跨档才会触发重绘**。

    作用于**当前页面的会话**（不在页面上下文时为默认会话）。这是响应式体系
    唯一的公开写入口 —— 启动时写一次，``page.on_resize`` 每次触发时再写一次，
    除此之外没有别的路径，所以"什么时候重绘"是可以静态推理的。
    """
    return _update_session(current_session(), width, height)


def reset(page: ft.Page | None = None) -> None:
    """把页面会话复位到初始假设（测试用；正常运行时不需要）。"""
    session = session_for(page)
    session.viewport = Viewport()
    if session.responsive.size_class != "expanded":
        session.responsive.size_class = "expanded"


def apply_responsive(page: ft.Page) -> None:
    """把响应式状态挂到页面上：读一次初始宽度，之后跟着 ``on_resize`` 走。

    幂等：重复调用不会叠加重绘（页面记在一个弱集合里，页面销毁即自动移除）。
    若页面上已有别人写的 ``on_resize``，会被**串起来**（先更新状态，再跑原来那个），
    不会被覆盖掉。

    为什么还要"首帧后补读"
    ----------------------
    窗口的**启动尺寸**不会触发 ``on_resize``：flet 建窗时客户端已经按参数把窗口
    画好了，而 Python 侧的 ``page.width`` 在 ``main()`` 里读到的还是上一次的尺寸
    （实测 640 的窗口读到 1266）。所以"启动即窄屏"的应用如果只读一次，就会按
    expanded 建整页 —— 侧栏常驻、页头不折行，之后怎么拖都不会回来（跨档才通知，
    而它一开始就被记成 expanded）。

    首帧之后 ``page.width`` 才是真正的逻辑像素宽度，这里补读几次（0 / 50 / 150 /
    400 ms）。读到的宽度稳定就停；跨档时照常只通知一次。
    """

    session = session_for(page)  # 根节点绑定页面 ↔ 会话
    _read(page, session)
    if page in _BOUND_PAGES:
        return

    previous = getattr(page, "on_resize", None)

    def _on_resize(e: ft.PageResizeEvent) -> None:
        _update_session(
            session_for(page),
            getattr(e, "width", None),
            getattr(e, "height", None),
        )
        if previous is not None:
            previous(e)

    page.on_resize = _on_resize
    _BOUND_PAGES.add(page)

    async def _settle() -> None:
        last = session.viewport.width
        for delay in (0.0, 0.05, 0.15, 0.4):
            await asyncio.sleep(delay)
            _read(page, session)
            if abs(session.viewport.width - last) < 1:
                return  # 宽度不再变，说明已经拿到真实值
            last = session.viewport.width

    with contextlib.suppress(Exception):  # 页面还没挂上事件循环时不需要补读
        page.run_task(_settle)


def _read(page: ft.Page, session: UiSession | None = None) -> None:
    """读一次页面尺寸并写入指定会话（``session=None`` 时写默认会话，兼容旧测试）。

    只接受 **> 0** 的宽度：``page.width`` 在客户端布局之前是 0，而 ``0`` 在断点
    表里是合法值（``xs``），直接写进去会把档位判成 compact —— 页面会先按窄屏
    建一次再跳回宽屏。
    """
    width = getattr(page, "width", None)
    if not width or width <= 0:
        return
    target = session if session is not None else default_session()
    _update_session(target, width, getattr(page, "height", None))

