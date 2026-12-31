"""兼容旧导入路径：纯逻辑内核已迁移到 :mod:`ui.layout.advanced_tabs_logic`。

``advanced_tabs`` 拆成「纯逻辑 + 视图 + SPEC」三件套后，原先的 ``_tab_logic``
与新模块是同一份实现。这里只做 re-export，保留旧导入路径
（``from ui.layout._tab_logic import layout_positions``）不断；新代码请直接
import :mod:`ui.layout.advanced_tabs_logic`。
"""

from __future__ import annotations

from ui.layout.advanced_tabs_logic import (
    LayoutResult,
    MenuState,
    active_after_removal,
    canonical_order,
    clamp_menu_position,
    clamp_scroll,
    close_candidates,
    drop_side,
    item_width,
    layout_positions,
    menu_state,
    move_tab,
    reposition_for_pin,
    reveal_scroll,
)

__all__ = [
    "LayoutResult",
    "MenuState",
    "active_after_removal",
    "canonical_order",
    "clamp_menu_position",
    "clamp_scroll",
    "close_candidates",
    "drop_side",
    "item_width",
    "layout_positions",
    "menu_state",
    "move_tab",
    "reposition_for_pin",
    "reveal_scroll",
]
