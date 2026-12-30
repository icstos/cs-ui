"""flet 事件载荷归一。

flet 1.x 的 ``on_hover`` 把是否进入的布尔值塞在 ``e.data`` 里，形态可能是
``True`` 也可能是字符串 ``"true"``；各组件拿它之前先过这里，避免每处各写一遍。
"""

from __future__ import annotations

__all__ = ["truthy"]


def truthy(value: object) -> bool:
    """把事件载荷归一成布尔：``True`` / ``"true"`` / ``"1"`` / ``"yes"`` 都为真。"""
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "yes"}
