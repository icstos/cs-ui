"""动效令牌与编排规范 (Motion Tokens & Choreography)。

组件里**不再写裸时长、裸曲线**（``ft.Animation(160, ...)``、``120``、``EASE_OUT``
散落在十几个文件里，曾同时出现 120 / 140 / 160 / 180 / 200 / 420 六种时长）。
现在一律按**交互意图**从这里取：

    from ui.core.motion import animate, animate_style, duration_of, curve_of

    ft.Container(animate=animate("state"), ...)              # 悬停 / 选中 / 开关
    ft.Container(animate_opacity=animate("enter"), ...)      # 浮层进场
    ft.Container(animation_style=animate_style("expand"))    # 折叠展开
    await control.scroll_to(duration=duration_of("move"), curve=curve_of("move"))

三层结构
--------

1. **时长刻度**（``ui.core.tokens.DURATION`` 唯一事实源）：
   ``instant 0`` / ``fast 150`` / ``normal 200`` / ``slow 320``（毫秒）。
2. **缓动刻度**（:data:`EASING`）：M3 的 emphasized / standard 与 Geist 的
   ease-out / ease-in 映射到 :class:`flet.AnimationCurve`（Flet 只接受枚举，
   表中注释给出各枚举背后的 cubic-bezier，便于与规范对照）。
3. **编排表**（:data:`MOTION`）：角色 → 时长档 + 缓动档 + 使用时机。
   组件只说"这是什么意图"，不关心具体数字。

编排表
------

=========  =============  ==============  ==================  ==============================================
角色        时长           缓动             模式                 用在哪
=========  =============  ==============  ==================  ==============================================
``state``   fast 150ms    ``ease_out``    状态层过渡           悬停 / 按下 / 焦点 / 选中 / 开关拨动 / 图标旋转
``enter``   normal 200ms  ``ease_out``    淡入 + 位移          提示条 / 通知 / 气泡 / 浮层 / 卡片进场
``exit``    fast 150ms    ``ease_in``     淡出 + 位移          浮层 / 提示 / 通知退场（比进场快一档）
``expand``  normal 200ms  ``ease_out``    容器展开             折叠面板展开 / 收起、尺寸变化
``move``    normal 200ms  ``emphasized``  共享轴位移           标签定位 / 指示条滑动 / 程序化滚动
``slide``   slow 320ms    ``standard``    整页切换             轮播整页切换等大面积内容移动
=========  =============  ==============  ==================  ==============================================

对标依据
--------

* **Material Design 3 Motion**：时长取 short3 (150) / short4 (200) 与 medium 档
  (320)；缓动沿用 Emphasized / Standard / Accelerate / Decelerate 的语义分工
  —— 进场减速（ease-out）、退场加速（ease-in）、大范围位移用强调曲线。
* **Vercel Geist**：状态反馈（hover / press）固定 **150ms ease-out**，
  对应 ``state`` 角色，不再各组件各写一个 120 / 140 / 160。

编排规则（改前先读）
--------------------

1. **按角色取，不写裸值**：所有 ``animate*`` / ``animation_style`` 字段都经
   :func:`animate` / :func:`animate_style`；只收时长的字段（``scroll_to``、
   ``ButtonStyle.animation_duration``、``AnimatedSwitcher``）走 :func:`duration_of`。
2. **成对属性共用一个角色**：``opacity`` 与 ``offset`` 必须用同一角色、同一
   ``ft.Animation`` 对象，否则淡入和位移会互相错位。
3. **退场更快**：``exit``（150ms ease-in）快于 ``enter``（200ms ease-out）——
   用户已经决定让它离开，不要拖泥带水。
4. **构建期求值**：组件里调用 ``animate(...)`` 而不是在 import 时缓存模块常量，
   :func:`set_reduced_motion` 才能在运行时把时长归零。
5. **只动可合成属性**：``opacity`` / ``offset`` / ``scale`` / ``rotate`` /
   ``position`` / 颜色——它们在 Flutter 端插值，不回传 Python 逐帧重绘。
6. **不排队、不阻塞**：隐式动画从当前值续到新目标，天然可打断；同一交互只
   编排一条主动画（hover 底色与文字色同属 ``state``，不用额外错峰）。
7. **克制**：产品界面只用上表五条曲线，不引入 bounce / elastic——桌面端的高频
   反馈要"跟手"，弹性曲线会显得玩具化。
8. **减弱动效**：应用可调用 ``set_reduced_motion(True)`` 关闭非必要动画，此时
   :func:`animate` / :func:`animate_style` 返回 0ms 实例、:func:`duration_of`
   返回 0（无障碍最佳实践；默认关闭，不改变既有行为）。

AI / 文档可复算：:func:`motion_table` 返回纯 JSON 可序列化的编排表，
``scripts/_motion_logic.py`` 把上表每一条契约（时长、缓动、同源、采纳率、
无裸 ``ft.Animation``）钉成断言。

边界：数值滚动（``NumberAnimation``）是数据呈现，不是交互过渡 —— 时长由调用方
按指标刷新频率给定（默认 1000ms），缓动是 Python 逐帧的粗粒度函数表，不并入本表。
"""

from __future__ import annotations

from dataclasses import dataclass

import flet as ft

from ui.core.session import current_session, session_for
from ui.core.tokens import DURATION

__all__ = [
    "DEFAULT_ROLE",
    "EASING",
    "FRAME_MS",
    "MOTION",
    "MOTION_ROLES",
    "MotionSpec",
    "animate",
    "animate_style",
    "curve_of",
    "duration_of",
    "motion_spec",
    "motion_table",
    "reduced_motion",
    "set_reduced_motion",
]

#: 一帧（60Hz ≈ 16.7ms 取整）。用于两处节奏：
#: 1. 浮层挂载后让出一帧，等 Flet 把「透明 + 偏移」下发后再改终值，否则两次
#:    赋值被合并成一次，隐式补间根本不会触发；
#: 2. 退场动画结束后多等的余量，确保 Flutter 已经画完最后一帧再移除节点。
FRAME_MS: int = 16

#: 默认角色：未知角色名一律退回它（与 ``state_layer()`` 退回 ``hover`` 同一兜底哲学）。
DEFAULT_ROLE: str = "state"

# ---------------------------------------------------------------------------
# 缓动刻度：名字按"怎么动"取，注释给出对应规范与 Flet 枚举的近似关系。
# ---------------------------------------------------------------------------
EASING: dict[str, ft.AnimationCurve] = {
    # M3 Emphasized：起步稳、中段快、收尾更稳。大范围位移 / 共享轴（标签指示条、
    # 程序化滚动）。Flet 枚举即 Flutter 的 easeInOutCubicEmphasized。
    "emphasized": ft.AnimationCurve.EASE_IN_OUT_CUBIC_EMPHASIZED,
    # Geist ease-out：CSS cubic-bezier(0, 0, 0.58, 1)，也是 Flet 的 EASE_OUT；
    # 最接近 M3 Emphasized Decelerate (0.05, 0.7, 0.1, 1)。状态反馈与进场的默认。
    "ease_out": ft.AnimationCurve.EASE_OUT,
    # M3 Accelerate 方向：CSS cubic-bezier(0.42, 0, 1, 1)，越走越快。只给退场。
    "ease_in": ft.AnimationCurve.EASE_IN,
    # M3 Standard / Flutter fastOutSlowIn：cubic-bezier(0.4, 0, 0.2, 1)，
    # 两头对称，适合整页 / 大块内容滑动。
    "standard": ft.AnimationCurve.FAST_OUT_SLOWIN,
    # 线性：进度、数值滚动等连续量，不做缓动修饰。
    "linear": ft.AnimationCurve.LINEAR,
}


@dataclass(frozen=True, slots=True)
class MotionSpec:
    """一条可执行的动效编排规则：一个语义角色对应一档时长与一条缓动。

    ``animation`` 与 ``style`` 在构造时一次建好并随规格缓存 —— 组件每次构建拿到的
    都是同一个不可变实例，不产生额外对象分配，可直接赋给 ``animate_*`` /
    ``animation_style`` 字段。
    """

    role: str
    duration_token: str
    duration_ms: int
    easing_token: str
    curve: ft.AnimationCurve
    animation: ft.Animation
    style: ft.AnimationStyle
    pattern: str
    usage: str

    def to_dict(self) -> dict[str, str | int]:
        """机器可读视图：角色、时长（档名 + 毫秒）、缓动（档名 + 枚举值）与用途。"""
        return {
            "role": self.role,
            "duration_token": self.duration_token,
            "duration_ms": self.duration_ms,
            "easing_token": self.easing_token,
            "curve": str(self.curve.value),
            "pattern": self.pattern,
            "usage": self.usage,
        }

    def __repr__(self) -> str:
        """紧凑单行表示：日志与 ui-mcp 常量索引都能一眼读完。"""
        return (
            f"MotionSpec({self.role!r}, {self.duration_ms}ms, {self.curve.name})"
        )


def _spec(
    role: str,
    duration_token: str,
    easing_token: str,
    pattern: str,
    usage: str,
) -> MotionSpec:
    """由时长档 + 缓动档组装一条 :class:`MotionSpec`（唯一的建表入口）。"""
    duration_ms = DURATION[duration_token]
    curve = EASING[easing_token]
    return MotionSpec(
        role=role,
        duration_token=duration_token,
        duration_ms=duration_ms,
        easing_token=easing_token,
        curve=curve,
        animation=ft.Animation(duration_ms, curve),
        style=ft.AnimationStyle(duration=duration_ms, curve=curve),
        pattern=pattern,
        usage=usage,
    )


#: 编排表：角色 → 规格。键顺序即文档 / 表格的阅读顺序。
MOTION: dict[str, MotionSpec] = {
    "state": _spec(
        "state",
        "fast",
        "ease_out",
        "状态层过渡",
        "悬停、按下、焦点、选中、开关拨动、图标旋转：同一元素的可逆微反馈。"
        "对标 Vercel Geist：150ms ease-out。",
    ),
    "enter": _spec(
        "enter",
        "normal",
        "ease_out",
        "淡入 + 位移",
        "提示条、通知、气泡、浮层、卡片进场。opacity 与 offset 共用一个 Animation，"
        "同起同落；挂载后先让出一帧（FRAME_MS）再写终值触发补间。",
    ),
    "exit": _spec(
        "exit",
        "fast",
        "ease_in",
        "淡出 + 位移",
        "浮层、提示、通知退场。比 enter 快一档并改用加速曲线，让已决定离开的元素干脆消失。",
    ),
    "expand": _spec(
        "expand",
        "normal",
        "ease_out",
        "容器展开",
        "折叠面板展开 / 收起、尺寸变化（ft.AnimationStyle）。只改尺寸，不移动兄弟节点。",
    ),
    "move": _spec(
        "move",
        "normal",
        "emphasized",
        "共享轴位移",
        "标签定位、指示条滑动、程序化滚动：元素在屏幕内的位置变化。",
    ),
    "slide": _spec(
        "slide",
        "slow",
        "standard",
        "整页切换",
        "轮播整页切换等大面积内容移动；小控件不要用这档，会显得拖沓。",
    ),
}

#: 合法角色名（顺序同 :data:`MOTION`）。
MOTION_ROLES: tuple[str, ...] = tuple(MOTION)

#: 自定义时长的缓存：``(角色, 毫秒) → ft.Animation / ft.AnimationStyle``。
#: 典型场景是组件对外暴露 ``duration`` 参数（如 Carousel），默认值走规格实例，
#: 只有调用方真的改时长才会新建，且同一组合只建一次。
_CUSTOM_ANIM: dict[tuple[str, int], ft.Animation] = {}
_CUSTOM_STYLE: dict[tuple[str, int], ft.AnimationStyle] = {}

#: 减弱动效开启时的共享实例：时长 0、线性（曲线已无意义）。
_INSTANT_ANIM: ft.Animation = ft.Animation(
    DURATION["instant"], EASING["linear"]
)
_INSTANT_STYLE: ft.AnimationStyle = ft.AnimationStyle(
    duration=DURATION["instant"], curve=EASING["linear"]
)


def _is_reduced() -> bool:
    """当前页面会话是否开启「减弱动效」（无页面上下文时看默认会话）。"""
    return current_session().motion_reduced


def motion_spec(role: str = DEFAULT_ROLE) -> MotionSpec:
    """按语义角色取编排规格；未知角色退回 ``state``，不抛异常。

    Args:
        role: 角色名，见 :data:`MOTION_ROLES`。

    Returns:
        对应的 :class:`MotionSpec`；未知名字返回 ``MOTION["state"]``。
    """
    return MOTION.get(role, MOTION[DEFAULT_ROLE])


def animate(role: str = DEFAULT_ROLE, *, duration: int | None = None) -> ft.Animation:
    """角色 → 可直接赋给 ``animate`` / ``animate_*`` 字段的 ``ft.Animation``。

    返回的是共享缓存实例（零分配）；开启减弱动效后返回 0ms 实例。

    Args:
        role: 角色名；未知角色退回 ``state``。
        duration: 可选的自定义毫秒数（组件暴露 ``duration`` 参数时用）；
            ``None`` 或等于规格时长时直接用角色自带的共享实例。

    Returns:
        缓存的 :class:`flet.Animation`，调用方不要原地修改它的字段。
    """
    if _is_reduced():
        return _INSTANT_ANIM
    target = motion_spec(role)
    if duration is None or int(duration) == target.duration_ms:
        return target.animation
    ms = max(0, int(duration))
    key = (target.role, ms)
    cached = _CUSTOM_ANIM.get(key)
    if cached is None:
        cached = ft.Animation(ms, target.curve)
        _CUSTOM_ANIM[key] = cached
    return cached


def animate_style(
    role: str = DEFAULT_ROLE, *, duration: int | None = None
) -> ft.AnimationStyle:
    """角色 → 可直接赋给 ``animation_style`` / ``popup_animation_style`` 的样式。

    Args:
        role: 角色名；未知角色退回 ``state``。
        duration: 可选的自定义毫秒数，语义同 :func:`animate`。

    Returns:
        缓存的 :class:`flet.AnimationStyle`。
    """
    if _is_reduced():
        return _INSTANT_STYLE
    target = motion_spec(role)
    if duration is None or int(duration) == target.duration_ms:
        return target.style
    ms = max(0, int(duration))
    key = (target.role, ms)
    cached = _CUSTOM_STYLE.get(key)
    if cached is None:
        cached = ft.AnimationStyle(duration=ms, curve=target.curve)
        _CUSTOM_STYLE[key] = cached
    return cached


def duration_of(role: str = DEFAULT_ROLE) -> int:
    """角色对应的毫秒时长，给只收时长的 API 用。

    典型调用：``scroll_to(duration=...)``、``ButtonStyle.animation_duration``、
    ``AnimatedSwitcher(duration=..., reverse_duration=...)``。
    开启减弱动效后恒为 0。

    Args:
        role: 角色名；未知角色退回 ``state``。

    Returns:
        毫秒时长（int）。
    """
    if _is_reduced():
        return DURATION["instant"]
    return motion_spec(role).duration_ms


def curve_of(role: str = DEFAULT_ROLE) -> ft.AnimationCurve:
    """角色对应的缓动曲线，给只收曲线的 API 用（如 ``scroll_to(curve=...)``）。

    曲线本身不受减弱动效影响；配套的 :func:`duration_of` 会归零，时长 0 时曲线
    不产生可见差异。

    Args:
        role: 角色名；未知角色退回 ``state``。

    Returns:
        :class:`flet.AnimationCurve` 枚举值。
    """
    return motion_spec(role).curve


def motion_table() -> tuple[dict[str, str | int], ...]:
    """整张编排表的 JSON 友好视图（一行一个角色，顺序同 :data:`MOTION`）。

    Returns:
        由 :meth:`MotionSpec.to_dict` 组成的元组，可直接 ``json.dumps``。
    """
    return tuple(item.to_dict() for item in MOTION.values())


def reduced_motion(page: ft.Page | None = None) -> bool:
    """当前页面会话是否开启了「减弱动效」（默认 ``False``）。

    Args:
        page: 目标页面；``None`` 取当前页面的会话，不在页面上下文时看默认会话。
    """
    return session_for(page).motion_reduced


def set_reduced_motion(enabled: bool, page: ft.Page | None = None) -> None:
    """设置页面会话的「减弱动效」开关：开启后该页通过本模块取到的动效时长归零。

    开关存在 :class:`~ui.core.session.UiSession` 里，因此 A 页开启不会影响 B 页。
    应在应用启动时按用户偏好 / 系统设置调用一次。已经建好的控件树不会自动
    重发属性，下一次构建（调用 :func:`animate` / :func:`animate_style`）生效。

    Args:
        enabled: ``True`` 关闭非必要动画，``False`` 恢复编排表时长。
        page: 目标页面；``None`` 作用于当前页面的会话，不在页面上下文时作用于
            默认会话（旧单页调用方式不变）。
    """
    session_for(page).motion_reduced = bool(enabled)