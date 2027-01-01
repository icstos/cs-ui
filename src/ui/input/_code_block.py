"""只读代码块 Code：CodeEditor 的只读封装。"""

from __future__ import annotations

from typing import Any

import flet as ft

from ui.core.tokens import FONT_SIZE, SPACE

from ._code_editor import _MIN_CODE_HEIGHT, CodeEditor
from ._code_text import CodeLanguage, CodePalette, CodeTheme, GutterStyle

__all__ = ["Code"]

@ft.component
def Code(
    value: str = "",
    *,
    language: str | CodeLanguage = CodeLanguage.PYTHON,
    height: int | None = None,
    palette: CodePalette | None = None,
    gutter_style: GutterStyle | None = None,
    word_wrap: bool = True,
    font_size: float = FONT_SIZE["small"],
    font_family: str | None = None,
    theme: CodeTheme = CodeTheme.LIGHT,
    **kwargs: Any,
) -> ft.Control:
    """只读代码块：语法高亮、行号、折行开关；可选中复制，不可编辑。

    顶部行（语言 / 行数 / 折行 / 复制）按需传入 ``header``；不需要工具栏时不画。
    长行默认折行，用户也可以点顶部行那个折行图标换成横向滚动。
    """
    gut = gutter_style or GutterStyle()
    return CodeEditor(
        value,
        language=language,
        palette=palette,
        gutter_style=gut,
        word_wrap=word_wrap,
        font_size=font_size,
        font_family=font_family,
        height=height,
        min_height=_MIN_CODE_HEIGHT if height is None else None,
        padding=kwargs.pop("padding", ft.Padding.all(SPACE["3"])),
        read_only=True,
        **kwargs,
    )
