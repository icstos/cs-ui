"""事件契约辅助：载荷归一与「主回调 + 兼容别名」统一派发。

flet 1.x 的 ``on_hover`` 把是否进入的布尔值塞在 ``e.data`` 里，形态可能是
``True`` 也可能是字符串 ``"true"``；各组件拿它之前先过这里，避免每处各写一遍。

输入类组件的公开变化回调统一为 ``on_change: Callable[[T], None] | None``，
``T`` 与组件的 ``value`` 类型一致；旧回调名（``on_toggle`` / ``on_value_change``
/ ``on_select`` 等）保留为同签名 deprecated 别名。派发时统一走
:func:`notify_change`，保证值只写一次、新旧回调都收到同一个新值。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeAlias, TypeVar

__all__ = ["ChangeCallback", "notify_change", "truthy"]

T = TypeVar("T")

#: 值变化回调的统一形状：只接收一个与 ``value`` 同类型的新值。
ChangeCallback: TypeAlias = Callable[[T], None]


def truthy(value: object) -> bool:
    """把事件载荷归一成布尔：``True`` / ``"true"`` / ``"1"`` / ``"yes"`` 都为真。"""
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "yes"}


def notify_change(value: T, *callbacks: Callable[[T], None] | None) -> None:
    """依次触发主回调与兼容别名（跳过 ``None``）。

    Args:
        value: 已经写回组件的唯一新值。
        *callbacks: 主 ``on_change`` 与旧名别名，按声明顺序调用。
    """
    for callback in callbacks:
        if callback is not None:
            callback(value)
