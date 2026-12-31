"""代码控件的纯逻辑内核：分词、语义色、字体度量、点击定位。

这一层不碰控件树，只把"代码文本"变成可渲染、可命中的确定数据。放在 cs-ui
而不是应用里，是为了让 Code / Json / CodeEditor / CodeView 共用同一套度量——
高亮层与叠加编辑层只要有一个常量不同，光标就会随字符数累积漂移。

三条不变量（改实现前先读）：

1. ``highlight_lines(code, lang)`` 的行数恒等于 ``code.split("\\n")`` 的行数，
   且每行拼接回来等于原文。行号、点击定位、跳出边界都依赖它。
2. 字距默认 ``0.25``：Flet 的 ``TextStyle`` 默认值不是 Flutter 的 0，
   每字形加 0.25px。测量与渲染必须显式同值，否则折行点与光标逐字偏移。
3. 语义类别（``kw`` / ``str`` / …）只是中间表示，颜色由 ``CodePalette``
   决定；主题切换不需要重新分词。

Pygments 是**可选**依赖：首次出现代码控件时才惰性导入，缺失或语言未知一律
回退纯文本。缓存有上限（FIFO），避免病态输入让分词成为常驻内存泄漏。
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

import flet as ft

from ui.core.fonts import (
    BODY_FAMILY,
    BOLD_FAMILY,
    body_font_fallback,
    cjk_advance_em,
    mono_advance_em,
    monospace_font_fallback,
)

__all__ = [
    "COMMON_LANGUAGES",
    "DEFAULT",
    "ERROR",
    "FUNCTION",
    "INDENT",
    "KEYWORD",
    "NUMBER",
    "OPERATOR",
    "STRING",
    "TYPE",
    "VARIABLE",
    "CodeHeader",
    "CodeLanguage",
    "CodeLineDecor",
    "CodePalette",
    "CodeTextLayout",
    "CodeTheme",
    "GutterStyle",
    "VisualLine",
    "apply_indent",
    "caret_offset_in_code",
    "clear_highlight_cache",
    "code_line_h",
    "edit_strut",
    "emphasize_spec",
    "font_fallback",
    "highlight_lines",
    "hit_test_line_x_raw",
    "lang_display",
    "lang_entries",
    "line_visual_row_count",
    "measure_mono_width",
    "span_style",
    "wrap_offsets_into_visual_lines",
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

#: Flet 默认字距（非 Flutter 标准 0.0）。渲染与测量必须同值。
LETTER_SPACING = 0.25
#: 行盒高度 = 字号 × 该倍数；浏览态 span 与编辑态 strut 共用。
LINE_HEIGHT = 1.5
#: Tab 缩进单位：4 空格（Markdown 代码块的事实标准，不用制表符）。
INDENT = "    "
#: 单次分词的最大字符数；超过即纯文本，防御病态输入。
_MAX_LEX_CHARS = 200_000
#: 分词缓存上限（FIFO）。
_CACHE_LIMIT = 48
_PLAIN_LANGS = frozenset({"", "text", "txt", "plain", "plaintext", "none"})

_CJK_RE = re.compile(
    r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\ufeff\uff00-\uffef]"
)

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


@dataclass(frozen=True, slots=True)
class GutterStyle:
    """行号槽：开关与列宽。

    关掉行号（:class:`~ui.input.code.Json` 的默认）时整列不画，正文直接贴左侧内边距；
    行号不是信息，是坐标——需要按行报错时才打开。``width`` 只在开行号时生效。
    """

    show_line_numbers: bool = True
    width: int | None = None


@dataclass(frozen=True, slots=True)
class CodeHeader:
    """CodeEditor 顶部行配置：语言选择 + 行数 + 折行 + 复制 / 折叠。

    顶部行是完备代码控件的**内建能力**——语言标签、行数、折行、复制、折叠五件事
    都跟代码本体强相关，不该由每个宿主重新画一遍。宿主只需给出「要显示什么、点了
    通知谁」；布局、配色、文案与紧凑几何都由 :func:`CodeEditor` 统一负责。

    * ``language`` / ``line_count`` 由宿主传入（行数是代码事实，组件不猜）；
    * 三个 ``on_*`` 是**可选**回调：给了才画对应按钮，没给就不画，避免"看得见
      点不动"的假按钮。语言没有 ``on_change_language`` 时画成静态标签，不再
      用一个点了没反应的菜单假装可选；宿主既可用它把事件转发到自己的文档
      模型，也无需为了"一个能用的代码块"写任何胶水；
    * ``langs`` 为 ``None`` 时用 :data:`COMMON_LANGUAGES`；想要菜单里多一项别名
      就传 ``lang_entries(current)``。当前语言不在清单里时会自动追加末项，
      用户不会看到"菜单里没有当前选择"；
    * ``copied`` 是**受控反馈**：宿主在复制成功后置 True，组件只在那一瞬间把
      图标切成对钩 / tooltip 切成“已复制”。组件自身不管理定时器，免得与宿主
      的剪贴板服务各持一个状态机。
    * 折行开关默认就有（视图偏好不该要宿主先写胶水）；``on_wrap_change`` 不是
      控制权，而是**通知**：组件已经把视图切好了，回调只是告诉你新状态，好让你
      存进自己的偏好设置。

    Attributes:
        language: 围栏语言标识，展示名走 :func:`lang_display`；CodeEditor 自身
            ``language`` 为空时，正文高亮也回退到它。
        line_count: 逻辑行数；``0`` 表示不显示行数（如整篇纯文本视口）。
        langs: 语言菜单项 ``(标识, 展示名)``；``None`` 用常用清单。
        on_change_language: 选中菜单项 → 回调新标识；``None`` 则把语言画成静态标签。
        on_copy: 复制按钮点击；``None`` 时组件仍提供内置剪贴板复制。
        on_toggle_collapse: 折叠按钮点击；``None`` 则不画折叠按钮。
        on_wrap_change: 折行开关切换后的新状态；``None`` 也能切，只是不通知。
        copied: 复制成功后的瞬时反馈（对钩图标 + “已复制” tooltip）。
        collapsed: 当前是否折叠（决定折叠图标朝上/朝下与 tooltip）。
        fg / muted: 顶部行文字 / 次级图标颜色；``None`` 回退到 ``CodePalette``。
        *_label: 文案覆盖；``None`` 走 cs-ui i18n（默认 zh-CN）。宿主若已有自己的
            文案体系（如 Markdown 编辑器沿用既有中文串）可逐项覆盖，避免两处漂移。
    """

    language: str = ""
    line_count: int = 0
    langs: Sequence[tuple[str, str]] | None = None
    on_change_language: Callable[[str], None] | None = None
    on_copy: Callable[[], None] | None = None
    on_toggle_collapse: Callable[[], None] | None = None
    on_wrap_change: Callable[[bool], None] | None = None
    copied: bool = False
    collapsed: bool = False
    fg: str | None = None
    muted: str | None = None
    select_language_label: str | None = None
    fold_label: str | None = None
    unfold_label: str | None = None
    wrap_label: str | None = None
    nowrap_label: str | None = None
    copy_label: str | None = None
    copied_label: str | None = None
    lines_label: str | None = None


@dataclass(frozen=True, slots=True)
class CodePalette:
    """代码控件配色：语义色 + 结构色。不随 Pygments 走，由主题决定。

    ``header_bg`` 为空时顶部行透明（与正文同底）；固定深色面板场景给它单独一档，
    才会出现"工具栏 / 代码窗格"的分层。``success`` 是复制成功的对钩色，为空时
    按当前主题取语义成功色 —— 深色面板必须显式给值，否则浅色主题的成功色压在
    深底上几乎看不见。
    """

    fg: str = ft.Colors.ON_SURFACE
    bg: str = ft.Colors.SURFACE_CONTAINER_LOW
    header_bg: str = ""
    gutter_bg: str = ft.Colors.SURFACE_CONTAINER
    border: str = ft.Colors.OUTLINE_VARIANT
    current_line: str = ft.Colors.PRIMARY
    cursor: str = ft.Colors.PRIMARY
    selection: str = ft.Colors.PRIMARY_CONTAINER
    link: str = ft.Colors.PRIMARY
    muted: str = ft.Colors.ON_SURFACE_VARIANT
    success: str = ""
    syntax: Mapping[str, str] = field(default_factory=dict)

    def color(self, kind: str) -> str:
        """语义类别 → 颜色；未收录类别回退正文色。"""
        return self.syntax.get(kind, self.fg)


@dataclass(frozen=True, slots=True)
class CodeLineDecor:
    """逐行装饰：对比视图的差异底色、标记条、占位行与行内变更区间。

    四个映射的键都是**代码逻辑行下标**（``code.split("\\n")`` 的下标），
    与行号列同源。默认全空，普通代码块零开销。
    """

    backgrounds: Mapping[int, str] = field(default_factory=dict)
    gutter_marks: Mapping[int, str] = field(default_factory=dict)
    mark_colors: Mapping[str, str] = field(default_factory=dict)
    gap_lines: Mapping[int, Sequence[float]] = field(default_factory=dict)
    gap_background: str = ""
    char_ranges: Mapping[int, Sequence[tuple[int, int]]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CodeTextLayout:
    """外部注入的精确文本度量器。

    cs-ui 内置等宽估算已经够用；应用若用 HarfBuzz 等精确测量，把回调传进来
    即可让"点击定位"与自己的渲染层逐像素一致。两个回调都是可选的。
    """

    offsets: Callable[[str], Sequence[float]] | None = None
    width: Callable[[str], float] | None = None


class CodeLanguage(StrEnum):
    """常用语言标识。值是 Pygments 词法名，可直接当 ``language`` 传。"""

    PLAINTEXT = "plaintext"
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    JAVA = "java"
    KOTLIN = "kotlin"
    SWIFT = "swift"
    GO = "go"
    RUST = "rust"
    C = "c"
    CPP = "cpp"
    CS = "csharp"
    PHP = "php"
    RUBY = "ruby"
    HTML = "html"
    CSS = "css"
    JSON = "json"
    YAML = "yaml"
    XML = "xml"
    SQL = "sql"
    BASH = "bash"
    POWERSHELL = "powershell"
    MARKDOWN = "markdown"
    DOCKERFILE = "dockerfile"
    INI = "ini"
    DIFF = "diff"


class CodeTheme(StrEnum):
    """代码配色档位。语义色来自 CodePalette，这里只表达明暗倾向。"""

    LIGHT = "light"
    DARK = "dark"


@dataclass(frozen=True, slots=True)
class VisualLine:
    """一个逻辑行被切成单个视觉行。``end_raw`` 含端点。"""

    vline_idx: int
    start_raw: int
    end_raw: int
    offsets_x: list[float]
    width: float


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


# ---------------------------------------------------------------------------
# 字体度量与命中
# ---------------------------------------------------------------------------
def font_fallback(
    font_family: str | None,
    weight: ft.FontWeight | str | int | None = None,
) -> list[str]:
    """字体族 → cs-ui 对应回退链（字体配置 = 族名 + 平台回退链）。

    显式写了 ``font_family`` 的控件必须成对带 ``font_family_fallback``，否则
    中文/符号在等宽族（JetBrains Mono 无 CJK 字形）里会落到 Flutter 默认回退，
    绕过 cs-ui 的字体配置。正文两族走正文回退链；等宽及自定义族走等宽回退链，
    其中中文按 ``weight`` 优先落到随包普惠体 Regular / Bold，再落到系统字体。
    """
    if font_family in (BODY_FAMILY, BOLD_FAMILY):
        return body_font_fallback()
    return monospace_font_fallback(weight)


def span_style(
    color: str,
    size: float,
    height: float = LINE_HEIGHT,
    bgcolor: str | None = None,
    font_family: str | None = None,
    weight: ft.FontWeight | str | int | None = None,
) -> ft.TextStyle:
    """代码片段样式：显式字体 / 字号 / 字重 / 行高 / 字距，避免继承链漂移。

    ``weight`` 同时决定中文回退面：加粗片段缺 CJK 字形时优先落到普惠体 Bold，
    常规片段落到 Regular（见 :func:`font_fallback`）。
    """
    return ft.TextStyle(
        color=color,
        font_family=font_family,
        font_family_fallback=font_fallback(font_family, weight) if font_family else None,
        size=size,
        height=height,
        letter_spacing=LETTER_SPACING,
        bgcolor=bgcolor,
        weight=weight,
    )


def edit_strut(
    size: float,
    height: float = LINE_HEIGHT,
    font_family: str | None = None,
    *,
    force_strut_height: bool = False,
) -> ft.StrutStyle:
    """编辑框行盒。

    叠层编辑（默认 ``force_strut_height=False``）不能压掉 CJK 回退字形的行高，
    否则透明编辑框与底层可见 ``ft.Text`` 逐行错位；单层编辑（``simple_edit``）
    没有底层文本，改为强制固定行高，让独立行号槽与编辑框逐行严格对齐。
    """
    return ft.StrutStyle(
        font_family=font_family,
        size=size,
        height=height,
        force_strut_height=force_strut_height,
    )


def code_line_h(size: float, height: float = LINE_HEIGHT) -> int:
    """单个视觉行的像素高度。"""
    return max(1, round(size * height))


def measure_mono_width(
    text: str,
    size: float,
    font_family: str | None = None,
    layout: CodeTextLayout | None = None,
) -> float:
    """等宽文本宽度：注入的测量器优先，否则按等宽单字宽 + 中文回退字面估算。

    单字宽不写死 0.5em：JetBrains Mono 是 0.6em、Consolas 是 0.55em，用一个
    数字去量所有等宽字体，光标与折行点会随字符数线性漂（见
    :func:`ui.core.fonts.mono_advance_em`）；CJK/全角回退到随包普惠体，按
    0.984em 估算（见 :func:`ui.core.fonts.cjk_advance_em`）。
    """
    if not text:
        return 0.0
    if layout is not None and layout.width is not None:
        try:
            return float(layout.width(text))
        except Exception:  # noqa: BLE001, S110 - 外部测量器失效时回退等宽估算:
            pass
    return _plain_width(text, size, mono_advance_em(font_family), cjk_advance_em())


def _char_advance(ch: str, size: float, ratio: float, cjk_ratio: float) -> float:
    """单字符前进宽度：CJK/全角按随包中文宽（0.984em），其他宽字符 1em，拉丁按等宽比。"""
    if _CJK_RE.match(ch):
        return size * cjk_ratio
    return size if ord(ch) > 0xFF else size * ratio


def _plain_width(text: str, size: float, ratio: float, cjk_ratio: float) -> float:
    """无测量器时的逐字符宽度估算（等宽字体 + 中文回退字面）。"""
    return sum(_char_advance(ch, size, ratio, cjk_ratio) for ch in text)


def _default_offsets(
    text: str, size: float, ratio: float, cjk_ratio: float
) -> list[float]:
    out = [0.0]
    for ch in text:
        out.append(out[-1] + _char_advance(ch, size, ratio, cjk_ratio))
    return out


def _make_visual_line(
    vline_idx: int, start: int, end: int, offsets_x: Sequence[float]
) -> VisualLine:
    sub = [offsets_x[j] - offsets_x[start] for j in range(start, end + 1)]
    return VisualLine(vline_idx, start, end, sub, sub[-1] if sub else 0.0)


def wrap_offsets_into_visual_lines(
    offsets_x: Sequence[float],
    raw_text: str,
    wrap_width: float,
    min_break_off: int = 0,
) -> list[VisualLine]:
    """把 1D offsets 切成 N 个视觉行（渲染与命中共用同一算法）。"""
    n = len(offsets_x) - 1
    if n <= 0:
        return [VisualLine(0, 0, 0, [0.0], 0.0)]
    vlines: list[VisualLine] = []
    vline_start = 0
    last_break = 0
    i = 1
    while i <= n:
        advance = offsets_x[i] - offsets_x[vline_start]
        if advance > wrap_width:
            break_at = last_break if last_break > vline_start else i
            vlines.append(
                _make_visual_line(len(vlines), vline_start, break_at, offsets_x)
            )
            vline_start = break_at
            last_break = break_at
            if break_at == i:
                i += 1
            continue
        if i >= min_break_off and (
            i - 1 < n
            and raw_text[i - 1] in " \t"
            or i < n
            and _CJK_RE.match(raw_text[i])
        ):
            last_break = i
        i += 1
    if not vlines or vline_start < n:
        vlines.append(_make_visual_line(len(vlines), vline_start, n, offsets_x))
    return vlines


def line_visual_row_count(
    text: str,
    wrap_width: float,
    *,
    size: float,
    font_family: str | None = None,
    layout: CodeTextLayout | None = None,
) -> int:
    """一条逻辑行在 ``wrap_width`` 下占用的视觉行数（至少 1 行）。

    单层编辑态不再绘制高亮正文层，行号槽需要知道每行折成了几行才能与原生
    ``TextField`` 逐行对齐。折行判据与 :func:`caret_offset_in_code` 同源
    （注入的精确测量器优先，缺省回退等宽估算），保证点击定位与行号槽口径一致。
    """
    if not text or not math.isfinite(wrap_width) or wrap_width <= 0:
        return 1
    offsets: list[float] | None = None
    if layout is not None and layout.offsets is not None:
        try:
            offsets = list(layout.offsets(text))
        except Exception:  # noqa: BLE001 - 外部测量器失效时回退等宽估算
            offsets = None
    if offsets is None or len(offsets) != len(text) + 1:
        offsets = _default_offsets(
            text, size, mono_advance_em(font_family), cjk_advance_em()
        )
    return max(1, len(wrap_offsets_into_visual_lines(offsets, text, wrap_width)))


def hit_test_line_x_raw(offsets_x: Sequence[float], x: float) -> int:
    """X → 字符偏移：中点吸附，连续同 X 的折叠标记取最后一个。"""
    if not offsets_x:
        return 0
    if x <= 0:
        idx = 0
    elif x >= offsets_x[-1]:
        return len(offsets_x) - 1
    else:
        lo, hi = 0, len(offsets_x) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if offsets_x[mid] < x:
                lo = mid + 1
            else:
                hi = mid
        if lo > 0 and x < (offsets_x[lo - 1] + offsets_x[lo]) / 2:
            lo -= 1
        idx = lo
    while idx < len(offsets_x) - 1 and offsets_x[idx + 1] == offsets_x[idx]:
        idx += 1
    return idx


def caret_offset_in_code(
    code: str,
    row_idx: int,
    x: float,
    y: float,
    size: float,
    text_width: float,
    *,
    height: float = LINE_HEIGHT,
    layout: CodeTextLayout | None = None,
    font_family: str | None = None,
) -> int:
    """把代码文本区内的点击坐标映射为全文字符偏移。

    行由调用方给出（行容器闭包，精确）；行内用与渲染同源的折行 + 命中算法。
    ``font_family`` 只影响没有测量器时估算单字宽的那一步 —— 给错字体名会让
    光标逐行偏移（0.5em 与 0.6em 的差别）。
    """
    lines = code.split("\n")
    if not lines:
        return 0
    row_idx = max(0, min(int(row_idx), len(lines) - 1))
    row_text = lines[row_idx]
    base_off = sum(len(t) + 1 for t in lines[:row_idx])
    if not row_text:
        return min(base_off, len(code))

    ratio = mono_advance_em(font_family)
    cjk_ratio = cjk_advance_em()
    if layout is not None and layout.offsets is not None:
        try:
            offsets = list(layout.offsets(row_text))
        except Exception:  # noqa: BLE001 - 外部测量器失效时回退等宽估算:
            offsets = _default_offsets(row_text, size, ratio, cjk_ratio)
    else:
        offsets = _default_offsets(row_text, size, ratio, cjk_ratio)
    if len(offsets) != len(row_text) + 1:
        offsets = _default_offsets(row_text, size, ratio, cjk_ratio)

    vlines = wrap_offsets_into_visual_lines(offsets, row_text, text_width)
    vline_idx = max(0, min(int(y // code_line_h(size, height)), len(vlines) - 1))
    vline = vlines[vline_idx]
    local_x = [
        offsets[j] - offsets[vline.start_raw]
        for j in range(vline.start_raw, vline.end_raw + 1)
    ]
    local_off = hit_test_line_x_raw(local_x, x)
    return max(0, min(base_off + vline.start_raw + local_off, len(code)))


def _line_start(value: str, pos: int) -> int:
    return value.rfind("\n", 0, pos) + 1


def _dedent_width(value: str, start: int) -> int:
    """行首可删缩进宽度：制表符优先，否则至多 4 个空格。"""
    if value.startswith("\t", start):
        return 1
    width = 0
    while width < len(INDENT) and value.startswith(" ", start + width):
        width += 1
    return width


def _selected_line_starts(value: str, lo: int, hi: int) -> list[int]:
    """选区覆盖到的行首偏移；选区终点恰在行首时该行不计入。"""
    starts = [_line_start(value, lo)]
    nxt = value.find("\n", lo)
    while 0 <= nxt and nxt + 1 < hi:
        starts.append(nxt + 1)
        nxt = value.find("\n", nxt + 1)
    return starts


def apply_indent(
    value: str, base: int, extent: int, direction: int
) -> tuple[str, int, int]:
    """Tab（+1）/ Shift+Tab（-1）的纯文本变换，返回 (新文本, 新 base, 新 extent)。"""
    n = len(value)
    base = max(0, min(int(base), n))
    extent = max(0, min(int(extent), n))

    if base == extent:
        if direction > 0:
            caret = base + len(INDENT)
            return value[:base] + INDENT + value[base:], caret, caret
        start = _line_start(value, base)
        width = _dedent_width(value, start)
        if width == 0:
            return value, base, extent
        caret = base - min(width, base - start)
        return value[:start] + value[start + width :], caret, caret

    lo, hi = (base, extent) if base < extent else (extent, base)
    starts = _selected_line_starts(value, lo, hi)
    if direction > 0:
        new_value = value
        for start in reversed(starts):
            new_value = new_value[:start] + INDENT + new_value[start:]
        base_shift = len(INDENT) * sum(1 for s in starts if s <= base)
        extent_shift = len(INDENT) * sum(1 for s in starts if s <= extent)
        return new_value, base + base_shift, extent + extent_shift

    removals = [(s, _dedent_width(value, s)) for s in starts]
    new_value = value
    for start, width in reversed(removals):
        if width:
            new_value = new_value[:start] + new_value[start + width :]

    def _move(pos: int) -> int:
        delta = 0
        for start, width in removals:
            if not width:
                continue
            if pos >= start + width:
                delta -= width
            elif pos > start:
                delta -= pos - start
        return pos + delta

    return new_value, _move(base), _move(extent)


def emphasize_spec(
    spec: Sequence[tuple[str, str]],
    ranges: Sequence[tuple[int, int]],
) -> list[tuple[str, str, bool]]:
    """把分词结果按字符级变更区间再切成 ``(文本, 类别, 是否强调)``。"""
    if not ranges:
        return [(t, k, False) for t, k in spec]
    flagged: set[int] = set()
    for start, end in ranges:
        flagged.update(range(int(start), int(end)))
    out: list[tuple[str, str, bool]] = []
    pos = 0
    for text, kind in spec:
        run_start = 0
        for j in range(1, len(text) + 1):
            at_end = j == len(text)
            if at_end or ((pos + j) in flagged) != ((pos + run_start) in flagged):
                emph = (pos + run_start) in flagged
                chunk = text[run_start:j]
                if out and out[-1][1] == kind and out[-1][2] == emph:
                    out[-1] = (out[-1][0] + chunk, kind, emph)
                else:
                    out.append((chunk, kind, emph))
                run_start = j
        pos += len(text)
    return out
