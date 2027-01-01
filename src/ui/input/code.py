"""代码类组件 (Code / Json / CodeEditor / CodeView) —— 纯 Flet 实现。

对外门面与兼容 re-export：实现按职责拆在同包模块里 ——

* :mod:`._code_highlight`：Pygments 分词、语义类别与语法色；
* :mod:`._code_text`：数据模型、字体度量、折行与命中；
* :mod:`._code_editor`：CodeEditor 与共享顶部行 / 色板构件；
* :mod:`._code_block`：只读封装 Code；
* :mod:`._code_json`：JSON 查看器 Json；
* :mod:`._code_view`：源码面板 CodeView；
* :mod:`._code_spec`：四份 SPEC 与示例（``__getattr__`` 按需加载，导入不构建 Spec）。
"""

from __future__ import annotations

from typing import Any

from ._code_block import Code
from ._code_editor import (
    _CTRL_KEYS as _CTRL_KEYS,
    _EDIT_MIN_WIDTH as _EDIT_MIN_WIDTH,
    _FOLD_W as _FOLD_W,
    _GAP_LG as _GAP_LG,
    _GAP_MD as _GAP_MD,
    _GAP_SM as _GAP_SM,
    _GAP_XS as _GAP_XS,
    _HEADER_BUTTON as _HEADER_BUTTON,
    _HEADER_H as _HEADER_H,
    _LANGUAGE_LABELS as _LANGUAGE_LABELS,
    _MIN_CODE_HEIGHT as _MIN_CODE_HEIGHT,
    _SHIFT_KEYS as _SHIFT_KEYS,
    _build_header as _build_header,
    _copy_icon as _copy_icon,
    _default_palette as _default_palette,
    _is_dark as _is_dark,
    _key_down_state as _key_down_state,
    _log as _log,
    _only_border as _only_border,
    _wrap_toggle as _wrap_toggle,
    CodeEditor,
)
from ._code_highlight import (
    CODE_SYNTAX_DARK,
    CODE_SYNTAX_LIGHT,
    COMMENT,
    COMMON_LANGUAGES as COMMON_LANGUAGES,
    DEFAULT,
    ERROR,
    FUNCTION,
    KEYWORD,
    NUMBER,
    OPERATOR,
    STRING,
    TYPE,
    VARIABLE,
    clear_highlight_cache,
    highlight_lines,
)
from ._code_json import Json
from ._code_text import (
    CODE_PALETTE_DARK,
    LINE_HEIGHT,
    CodeHeader,
    CodeLanguage,
    CodeLineDecor,
    CodePalette,
    CodeTextLayout,
    CodeTheme,
    GutterStyle,
)
from ._code_view import CodeView

__all__ = [
    "CODE_PALETTE_DARK",
    "LINE_HEIGHT",
    "CODE_SPEC",
    "CODE_SYNTAX_DARK",
    "CODE_SYNTAX_LIGHT",
    "COMMENT",
    "DEFAULT",
    "EDITOR_SPEC",
    "ERROR",
    "FUNCTION",
    "JSON_SPEC",
    "KEYWORD",
    "NUMBER",
    "OPERATOR",
    "SPECS",
    "STRING",
    "TYPE",
    "VARIABLE",
    "VIEW_SPEC",
    "Code",
    "CodeEditor",
    "CodeHeader",
    "CodeLanguage",
    "CodeLineDecor",
    "CodePalette",
    "CodeTextLayout",
    "CodeTheme",
    "CodeView",
    "GutterStyle",
    "Json",
    "clear_highlight_cache",
    "highlight_lines",
]

#: 惰性 SPEC 导出：导入组件不构造任何 ``Spec`` / ``Example`` 对象。
_SPEC_EXPORTS: tuple[str, ...] = (
    "CODE_SPEC",
    "SPEC",
    "SPECS",
    "EDITOR_SPEC",
    "JSON_SPEC",
    "VIEW_SPEC",
)


def __getattr__(name: str) -> Any:
    """按需加载 ``SPEC`` / ``SPECS`` 与四份 SPEC（PEP 562），加载后缓存。"""
    if name in _SPEC_EXPORTS:
        from ui.input import _code_spec

        for export in _SPEC_EXPORTS:
            value = getattr(_code_spec, export, None)
            if value is not None:
                globals()[export] = value
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_SPEC_EXPORTS))


if __name__ == "__main__":
    from ui.core.spec import run

    run(__getattr__("CODE_SPEC"))
