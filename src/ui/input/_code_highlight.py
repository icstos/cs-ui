"""代码高亮内核：Pygments 分词、语义类别与内置语法色。

从 ``_code_text`` 拆出：这里只管「代码文本 → 逐行语义片段」，不碰字体度量与
控件树。Code / Json / CodeEditor / CodeView 共用这一层，也 re-export 语言清单与
内置亮 / 暗语法色。Pygments 是惰性依赖，缺失或未知语言回退纯文本。
"""

from __future__ import annotations

__all__ = [
    "CODE_SYNTAX_DARK",
    "CODE_SYNTAX_LIGHT",
    "COMMENT",
    "COMMON_LANGUAGES",
    "DEFAULT",
    "ERROR",
    "FUNCTION",
    "KEYWORD",
    "NUMBER",
    "OPERATOR",
    "STRING",
    "TYPE",
    "VARIABLE",
    "clear_highlight_cache",
    "highlight_lines",
    "lang_display",
    "lang_entries",
]

# 语义类别：CodeEditor 高亮层的唯一真源，宿主通过 palette.syntax 映射主题色。
DEFAULT = ""
KEYWORD = "kw"
STRING = "str"
COMMENT = "com"
NUMBER = "num"
FUNCTION = "fn"
TYPE = "type"
VARIABLE = "var"
OPERATOR = "op"
ERROR = "err"

#: 单次分词的最大字符数；超过即纯文本，防御病态输入。
_MAX_LEX_CHARS = 200_000
#: 分词缓存上限（FIFO）。
_CACHE_LIMIT = 48
_PLAIN_LANGS = frozenset({"", "text", "txt", "plain", "plaintext", "none"})

#: 围栏语言标识 → 人类写法。顺序即语言菜单顺序。
COMMON_LANGUAGES: tuple[tuple[str, str], ...] = (
    ("", "Plain text"),
    ("python", "Python"),
    ("javascript", "JavaScript"),
    ("typescript", "TypeScript"),
    ("java", "Java"),
    ("kotlin", "Kotlin"),
    ("swift", "Swift"),
    ("go", "Go"),
    ("rust", "Rust"),
    ("c", "C"),
    ("cpp", "C++"),
    ("csharp", "C#"),
    ("php", "PHP"),
    ("ruby", "Ruby"),
    ("html", "HTML"),
    ("css", "CSS"),
    ("json", "JSON"),
    ("yaml", "YAML"),
    ("xml", "XML"),
    ("sql", "SQL"),
    ("bash", "Bash / Shell"),
    ("powershell", "PowerShell"),
    ("markdown", "Markdown"),
    ("dockerfile", "Dockerfile"),
    ("ini", "INI"),
    ("diff", "Diff"),
)

# 语法高亮的唯一真源：语义类别 → 颜色（亮 / 暗各一套）。
# Pygments 负责切 token，这一层负责上色；宿主传 palette.syntax 时可整体覆盖。
# 色值沿用 GitHub Light / One Dark 色阶，主题切换只需换一套色板。
CODE_SYNTAX_LIGHT: dict[str, str] = {
    "kw": "#CF222E",  # 关键字、控制流
    "str": "#0A3069",  # 字符串
    "com": "#6E7781",  # 注释
    "num": "#0550AE",  # 数字、常量
    "fn": "#8250DF",  # 函数名、内置名
    "type": "#953800",  # 类、命名空间、装饰器
    "var": "#24292F",  # 变量、属性
    "op": "#57606A",  # 运算符、标点
    "err": "#CF222E",  # 词法错误
}
CODE_SYNTAX_DARK: dict[str, str] = {
    "kw": "#C08BD8",  # 关键字、控制流（柔紫）
    "str": "#8FBF7F",  # 字符串（柔绿）
    "com": "#6E7A86",  # 注释（中性灰，最弱）
    "num": "#D9A05B",  # 数字、常量（柔琥珀）
    "fn": "#7FB2E8",  # 函数名、内置名（柔蓝）
    "type": "#D8C078",  # 类、命名空间、装饰器（柔黄）
    "var": "#D98C8C",  # 变量、属性（柔珊瑚）
    "op": "#9AA4B0",  # 运算符、标点（中性）
    "err": "#D98C8C",  # 词法错误
}

# ---------------------------------------------------------------------------
# 分词
# ---------------------------------------------------------------------------
_cache: dict[tuple[str, str], tuple[tuple[tuple[str, str], ...], ...]] = {}
_pygments: object = None
_lexer_cache: dict[str, object] = {}


def _pygments_module() -> object | None:
    """惰性导入 Pygments；不可用时返回 None（回退纯文本）。"""
    global _pygments
    if _pygments is None:
        try:
            import pygments as mod
        except ImportError:  # pragma: no cover - 环境缺依赖时回退纯文本
            _pygments = False
        else:
            _pygments = mod
    return _pygments or None


def _get_lexer(lang: str) -> object | None:
    key = lang.strip().lower()
    if key in _lexer_cache:
        return _lexer_cache[key]
    lexer = None
    if _pygments_module() is not None:
        try:
            from pygments.lexers import get_lexer_by_name

            # 不得增删首尾换行，否则行数与原文不符。
            lexer = get_lexer_by_name(key, stripnl=False, ensurenl=False)
        except Exception:  # noqa: BLE001 - 第三方 lexer 插件可能抛任意异常，回退纯文本:
            lexer = None
    _lexer_cache[key] = lexer
    return lexer


def _kind_of(token_type: object) -> str:
    from pygments.token import Token

    if token_type in Token.Error:
        return ERROR
    if token_type in Token.Comment:
        return COMMENT
    if token_type in Token.Keyword:
        return KEYWORD
    if token_type in Token.Literal.String:
        return STRING
    if token_type in Token.Literal.Number:
        return NUMBER
    if token_type in Token.Name.Function or token_type in Token.Name.Builtin:
        return FUNCTION
    if (
        token_type in Token.Name.Class
        or token_type in Token.Name.Namespace
        or token_type in Token.Name.Decorator
    ):
        return TYPE
    if token_type in Token.Name.Attribute or token_type in Token.Name.Constant:
        return VARIABLE
    if token_type in Token.Operator or token_type in Token.Punctuation:
        return OPERATOR
    return DEFAULT


def _append(line: list[list], text: str, kind: str) -> None:
    if not text:
        return
    if line and line[-1][1] == kind:
        line[-1][0] += text
    else:
        line.append([text, kind])


def _lex_lines(
    code: str, lang: str
) -> tuple[tuple[tuple[str, str], ...], ...] | None:
    lexer = _get_lexer(lang)
    mod = _pygments_module()
    if lexer is None or mod is None:
        return None
    try:
        tokens = list(mod.lex(code, lexer))
    except Exception:  # noqa: BLE001 - lex 失败必须回退纯文本，不能让整块渲染崩掉:
        return None
    lines: list[list] = [[]]
    for token_type, text in tokens:
        if not text:
            continue
        kind = _kind_of(token_type)
        for i, part in enumerate(text.split("\n")):
            if i:
                lines.append([])
            _append(lines[-1], part, kind)
    return tuple(tuple((t, k) for t, k in line) for line in lines)


def _plain_lines(code: str) -> tuple[tuple[tuple[str, str], ...], ...]:
    return tuple(((line, DEFAULT),) if line else () for line in code.split("\n"))


def highlight_lines(code: str, lang: str) -> tuple[tuple[tuple[str, str], ...], ...]:
    """切成 ``逻辑行 → ((文本, 语义类别), …)``，行数与原文恒等。"""
    if not code:
        return ((),)
    key = (lang or "", code)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    result = None
    if (lang or "").strip().lower() not in _PLAIN_LANGS and len(code) <= _MAX_LEX_CHARS:
        result = _lex_lines(code, lang)
    if result is None or len(result) != code.count("\n") + 1:
        result = _plain_lines(code)

    if len(_cache) >= _CACHE_LIMIT:
        _cache.pop(next(iter(_cache)))
    _cache[key] = result
    return result


def clear_highlight_cache() -> None:
    """清空分词缓存（测试用）。"""
    _cache.clear()
    _lexer_cache.clear()


def lang_display(lang: str) -> str:
    """语言标识 → 展示名；未知标识原样回显（可能是 Pygments 别名）。"""
    if not lang:
        return dict(COMMON_LANGUAGES)[""]
    return dict(COMMON_LANGUAGES).get(lang, lang)


def lang_entries(current: str) -> list[tuple[str, str]]:
    """语言菜单项；当前值不在常用清单时补到末项，避免看不到当前选择。"""
    entries = list(COMMON_LANGUAGES)
    if current and current not in {k for k, _ in entries}:
        entries.append((current, current))
    return entries
