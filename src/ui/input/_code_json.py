"""JSON 查看器 Json：语法高亮 + 逐节点折叠。"""

from __future__ import annotations

from collections.abc import Callable, Collection
from typing import Any

import flet as ft

from ._code_block import Code
from ._code_text import CodeLanguage, CodePalette, GutterStyle
from ._json_fold import fold_index

__all__ = ["Json"]

@ft.component
def Json(
    value: str = "",
    *,
    height: int | None = None,
    palette: CodePalette | None = None,
    gutter_style: GutterStyle | None = None,
    foldable: bool = True,
    folded: Collection[int] | None = None,
    default_folded: Collection[int] = (),
    on_fold_change: Callable[[frozenset[int]], None] | None = None,
    **kwargs: Any,
) -> ft.Control:
    """JSON 查看器：语法高亮 + 逐节点折叠，长响应也能一眼看清结构。

    折叠是「看数据」的基本动作，不是编辑器彩蛋：每个多行容器（对象 / 数组）的开启行
    有一个折叠柄，收起后那一行显示 ``[ … ] 5 项``，括号、逗号仍是原文那一对。

    受控 / 非受控二选一（与 ``Questionnaire`` 同一套规矩）：传 ``on_fold_change``
    即受控（``folded`` 由应用持有）；不传则自管状态，``default_folded`` 只给初值。
    两者都以**开启行号**为键，所以 ``value`` 换代后失效的键自然被丢弃；但行号会把
    “同一个位置”当成“同一个节点”，内容频繁刷新、行号会漂移的场景请走受控模式。
    折叠只影响显示：标题栏的复制按钮与拖选拿到的仍是完整原文。
    """
    gut = gutter_style or GutterStyle(show_line_numbers=False)
    index = fold_index(value or "") if foldable else {}
    state, set_state = ft.use_state(frozenset(default_folded))
    current = frozenset(folded or ()) if on_fold_change is not None else state
    active = current.intersection(index)

    def _toggle(line: int) -> None:
        nxt = active ^ {line}
        if on_fold_change is not None:
            on_fold_change(nxt)
        else:
            set_state(nxt)

    return Code(
        value,
        language=CodeLanguage.JSON,
        height=height,
        palette=palette,
        gutter_style=gut,
        folds=index,
        folded=active,
        on_toggle_fold=_toggle,
        **kwargs,
    )
