"""控件样式工厂。

输入类控件的 ``border_radius`` / ``border_color`` / ``border_width`` /
``focused_border_*`` 等零散字段在 flet 里已弃用，
统一收敛到 ``border`` 字段（``OutlineInputBorder`` / ``UnderlineInputBorder``）。

本模块提供风格统一的构造器，供输入类控件与弹出菜单复用，避免样式散落各处。

.. important::
    ``OutlineInputBorder.side`` 的类型是 **单个** ``BorderSide``，
    「按状态给不同边框」必须把状态字典交给 ``FormFieldControl.border`` 本身::

        # 正确
        ft.TextField(border={ft.ControlState.FOCUSED: ft.OutlineInputBorder(...)})

        # 错误——side 收到 dict 后无法解析，静默退回 BorderSide 默认值（黑色）
        ft.OutlineInputBorder(side={ft.ControlState.FOCUSED: ...})

    因此本模块的 :func:`outline_input` / :func:`underline_input`
    返回的是 ``dict[ControlState, InputBorder]``，而不是 ``InputBorder``。

.. note::
    受支持的 ``ControlState`` 仅有 ``DEFAULT`` / ``FOCUSED`` / ``ERROR`` /
    ``DISABLED``（见 ``FormFieldControl.border`` 文档）；未声明的状态回落到
    ``DEFAULT``。``HOVERED`` 对输入边框不生效，悬停反馈请用
    ``FormFieldControl.hover_color``（填充色）。

.. warning::
    字典形式下，某个状态若**未显式**给出 ``side``，它会继承 ``DEFAULT`` 条目的
    ``side``。所以只想改常规色、其余交给主题时，不要给 ``DEFAULT`` 传 ``side``，
    即 ``color=None``。

.. note::
    **结果按入参缓存，调用方按只读值使用。** 输入框、下拉框、分页器每次重渲染
    都会来取这几份样式；一次 ``outline_input`` 要新建 3~4 个边框对象，实测
    18µs —— 与新建一个 ``Container`` 同价。样式全是纯值对象，序列化到 Flutter
    后才解析角色色，所以提前建好共享不会把配色固定在某个主题上。不要修改返回
    的字典 / 对象（与 ``ui.core.tokens`` 里共享的色串同一约定）。
"""

from __future__ import annotations

import flet as ft

from ui.core.tokens import CONTROL_HEIGHT, RADIUS, SPACE

__all__ = [
    "INPUT_BASE_HEIGHT",
    "INPUT_HEIGHT",
    "INPUT_RADIUS",
    "menu_surface",
    "outline_input",
    "outline_input_padding_y",
    "underline_input",
]

#: 输入类控件的默认圆角（= 令牌 ``RADIUS["md"]``）。
#: 不另给数字：同一个圆角写两处，改一处必然漂。
INPUT_RADIUS = RADIUS["md"]

#: 输入类控件的默认高度（= 令牌 ``CONTROL_HEIGHT["md"]``）。
INPUT_HEIGHT = CONTROL_HEIGHT["md"]

#: 描边 ``ft.TextField`` 在 dense + body(14) 下、垂直内边距为 0 时的实际行盒高度。
#: Flet 1.2 的客户端**不应用** ``TextField.height``（实测 32 与 48 渲染同高），
#: 真机截图量得 pad_y=0 → 22.86px、pad_y=10 → 35.43px，斜率恰为 2.0px/px，
#: 故零内边距截距为 15.43px。保留实测来源，让每一行补高都可复算。
#: 以 32px 为基线时上下各补 ``(32 - 15.4) / 2 = 8.3px``。
INPUT_BASE_HEIGHT = 15.4


def outline_input_padding_y(height: float = INPUT_HEIGHT) -> float:
    """让描边 ``ft.TextField`` 落到 ``height`` 基线所需的上下内边距。

    ``TextField.height`` 在 Flet 1.2 下不生效，高度由 ``InputDecorator`` 的
    行盒加 ``content_padding`` 撑出。用 :data:`INPUT_BASE_HEIGHT` 反推竖直
    内边距，输入框才能与同档按钮 / 下拉框 / 数字框严格等高，而不是矮一截。

    Args:
        height: 目标总高度（逻辑像素），默认 :data:`INPUT_HEIGHT`（32px）。

    Returns:
        上下各应补的逻辑像素数；目标高度不超过基础行盒时返回 0。
    """
    return max(0.0, (height - INPUT_BASE_HEIGHT) / 2)


DEFAULT_FOCUSED_COLOR = ft.Colors.PRIMARY

DEFAULT_ERROR_COLOR = ft.Colors.ERROR


#: 菜单表面缓存：``Alignment`` 是可变值对象（不可哈希），所以把坐标拆出来当键。
_MENU_SURFACE_CACHE: dict[tuple, ft.MenuStyle] = {}


def menu_surface(
    *,
    alignment: ft.Alignment | None = None,
    min_width: float = 0,
    elevation: int | float = 3,
) -> ft.MenuStyle:
    """构造近白底、发丝描边与轻阴影的弹出菜单表面（按入参缓存）。"""
    key = (
        min_width,
        elevation,
        None
        if alignment is None
        else (getattr(alignment, "x", 0), getattr(alignment, "y", 0)),
    )
    cached = _MENU_SURFACE_CACHE.get(key)
    if cached is not None:
        return cached
    surface = ft.MenuStyle(
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        shadow_color=ft.Colors.SHADOW,
        elevation=elevation,
        shape=ft.RoundedRectangleBorder(radius=RADIUS["lg"]),
        side=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT),
        padding=ft.Padding.symmetric(vertical=SPACE["1"]),
        min_size=ft.Size(min_width, 0),
        alignment=alignment,
    )
    _MENU_SURFACE_CACHE[key] = surface
    return surface


def _state_borders(
    factory: type,
    *,
    color: ft.ColorValue | None,
    focused_color: ft.ColorValue | None,
    error_color: ft.ColorValue | None,
    width: float,
    focused_width: float,
    shape: dict,
) -> dict[ft.ControlState, ft.InputBorder]:
    """把「常规色 / 聚焦色 / 错误色」摊平成 ``ControlState → InputBorder``。

    ``color`` 为 ``None`` 时不写 ``DEFAULT.side``，让 Material 主题自行决定
    各状态的颜色（字典中未显式声明 ``side`` 的条目会继承 ``DEFAULT``；此处
    ``DEFAULT`` 也没有 ``side``，因此所有状态都回到主题解析）。
    """
    normal = None if color is None else ft.BorderSide(width, color)
    active = ft.BorderSide(
        focused_width,
        focused_color if focused_color is not None else DEFAULT_FOCUSED_COLOR,
    )
    invalid = ft.BorderSide(
        width,
        error_color if error_color is not None else DEFAULT_ERROR_COLOR,
    )

    borders: dict[ft.ControlState, ft.InputBorder] = {
        ft.ControlState.DEFAULT: factory(side=normal, **shape),
        ft.ControlState.FOCUSED: factory(side=active, **shape),
        ft.ControlState.ERROR: factory(side=invalid, **shape),
    }
    if normal is not None:
        # 显式禁用色，避免落到 FOCUSED 的继承链上
        borders[ft.ControlState.DISABLED] = factory(
            side=ft.BorderSide(width, ft.Colors.OUTLINE_VARIANT), **shape
        )
    return borders


#: 输入边框缓存。入参全部是数字 / 颜色串 / 枚举（可哈希），组合数是有限的
#: 十来种，缓存没有膨胀风险。
_INPUT_BORDER_CACHE: dict[tuple, dict[ft.ControlState, ft.InputBorder]] = {}


def outline_input(
    radius: float = INPUT_RADIUS,
    color: ft.ColorValue | None = None,
    focused_color: ft.ColorValue | None = None,
    width: float = 1.0,
    error_color: ft.ColorValue | None = None,
) -> dict[ft.ControlState, ft.InputBorder]:
    """构造统一样式的描边输入边框（状态 → 边框 映射）。

    直接赋给输入类控件的 ``border``::

        ft.TextField(border=outline_input(color=ft.Colors.OUTLINE_VARIANT))

    Args:
        color: 常规状态边框颜色。``None``（默认）交给主题解析，
            即色板里的 ``OUTLINE_VARIANT`` 一类的灰。
        focused_color: 聚焦状态边框颜色，默认主题主色。
        error_color: 错误状态边框颜色，默认主题的 ``ERROR``。

    Returns:
        ``{ControlState.DEFAULT | FOCUSED | ERROR | DISABLED: OutlineInputBorder}``。
    """
    key = (radius, color, focused_color, width, error_color)
    cached = _INPUT_BORDER_CACHE.get(key)
    if cached is not None:
        return cached
    borders = _state_borders(
        ft.OutlineInputBorder,
        color=color,
        focused_color=focused_color,
        error_color=error_color,
        width=width,
        focused_width=width,
        shape={"border_radius": ft.BorderRadius.all(radius)},
    )
    _INPUT_BORDER_CACHE[key] = borders
    return borders


def underline_input(
    color: ft.ColorValue | None = None,
    focused_color: ft.ColorValue | None = None,
    width: float = 1.0,
    error_color: ft.ColorValue | None = None,
) -> dict[ft.ControlState, ft.InputBorder]:
    """构造统一样式的下划线输入边框（状态 → 边框 映射）。

    聚焦态下划线加粗到 ``width * 2``，与 Material 规范一致。
    """
    key = (color, focused_color, width, error_color)
    cached = _INPUT_BORDER_CACHE.get(key)
    if cached is not None:
        return cached
    borders = _state_borders(
        ft.UnderlineInputBorder,
        color=color,
        focused_color=focused_color,
        error_color=error_color,
        width=width,
        focused_width=width * 2,
        shape={},
    )
    _INPUT_BORDER_CACHE[key] = borders
    return borders
