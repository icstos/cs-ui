"""组件文档的**数据模型**（Spec / Example / Note / Api）与书写糖。

为什么单独成模块
----------------
``ui.core.doc`` 是文档**渲染器**（把一份 :class:`Spec` 画成页面 / 独立窗口），
它依赖 ``tokens`` / ``typography`` / ``fonts`` / ``responsive`` —— 导入一次约
18ms，连带把 ``ui.core.tokens``（语义色解算）与 ``ui.core.responsive`` 一起拉起来。

可组件实现文件在模块顶层写的 ``SPEC = Spec(...)`` 只需要**数据类**，不需要渲染器。
把数据模型放在这里，77 个组件模块的 ``from ui.core.spec import Spec, Example, run``
就只付 ~2ms（``dataclasses`` / ``inspect`` / ``pathlib`` 早已被 flet 加载），
渲染器 ``ui.core.doc`` 只在真正要画文档（``python 组件文件.py`` / 文档站）时才导入。

``ui.core.doc`` 仍然 re-export 这里的全部名字，``from ui.core.spec import Spec`` 照旧可用。
"""

from __future__ import annotations

import dataclasses
import inspect
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

import flet as ft

__all__ = [
    "Api",
    "Doc",
    "Example",
    "Note",
    "NoteKind",
    "Spec",
    "action",
    "api_rows",
    "caption",
    "danger",
    "info",
    "run",
    "tip",
    "warn",
]

#: 说明文字的弱化前景（与文档正文同一档灰）。
_MUTED = ft.Colors.ON_SURFACE_VARIANT


def caption(
    text: str,
    *,
    size: float | None = None,
    height: float | None = None,
) -> ft.Text:
    """组件示例共用的弱化说明文字。

    ``size=None`` 时取 ``FONT_SIZE["small"]`` —— 默认值不在函数签名里求值，
    这样导入本模块不必先加载 ``ui.core.tokens``。
    """
    if size is None:
        from ui.core.tokens import FONT_SIZE

        size = FONT_SIZE["small"]
    return ft.Text(
        text,
        size=size,
        color=_MUTED,
        style=ft.TextStyle(height=height) if height is not None else None,
    )


# 数据
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Api:
    """API 表的一行。字段顺序即表格列序。"""

    name: str
    type: str = ""
    default: str = ""
    desc: str = ""


@dataclass(frozen=True, slots=True)
class Example:
    """一个可交互的示例。

    Args:
        title: 示例标题（「基础用法」「受控选页」…）。
        view: 零参工厂，返回真正要展示的控件。用 ``@ft.component`` 函数或普通
            函数都可以 —— 后者每次重绘重建，适合无状态演示。
        hint: 标题下方的一句话说明：这个例子**演示了什么**。
        code: 「查看代码」里的源码。留空则不出现代码开关。
        padded: 舞台是否留 20px 内边距。贴边控件（表格、轮播）传 ``False``。
        height: 固定舞台高度。轮播、滚动列表这类"需要边界"的演示才用。
    """

    title: str
    view: Callable[[], ft.Control]
    hint: str = ""
    code: str = ""
    padded: bool = True
    height: int | None = None


type NoteKind = Literal["tip", "info", "warning", "danger"]


@dataclass(frozen=True, slots=True)
class Note:
    """页尾的一条备注。``kind`` 决定图标与语义色。"""

    kind: NoteKind
    text: str


@dataclass(frozen=True, slots=True)
class Spec:
    """一个组件的完整说明。

    Args:
        name: 组件名，与导入名一致（``"Pagination"``）。
        summary: 一句话定义，出现在标题下方与文档站卡片里。**唯一的必填项**。
        definition: 展开的「定义」：它是什么、解决什么问题。留空则用 ``summary``。
        anatomy: 组件构成 ``[(部件, 作用), ...]``。写的是"看得见的那几块"，
            不是内部类名 —— 读者要能对着截图一一对上。
        when: 什么时候用它。
        avoid: 什么时候**不要**用它（写清替代方案）。
        examples: 示例，按从简到繁排。
        api: 手写的 API 行。留空则从 ``target`` 内省。
        target: 内省对象（组件类 / 表单状态 dataclass）。``api`` 非空时忽略。
        notes: 备注、坑与设计取舍。
        tags: 检索别名（``("分页", "pager")``），进文档站搜索。
        key: 路由键。留空由调用方推断。
        group: 分类键。留空由调用方推断。
    """

    name: str
    summary: str
    definition: str = ""
    anatomy: tuple[tuple[str, str], ...] = ()
    when: tuple[str, ...] = ()
    avoid: tuple[str, ...] = ()
    examples: tuple[Example, ...] = ()
    #: 手写 API 行；元素可以是 :class:`Api`，也可以直接写 ``(name, type, default, desc)``
    api: tuple[Api | tuple[str, str, str, str], ...] = ()
    target: Any = None
    #: 备注；元素可以是 :class:`Note`、``(kind, text)`` 或一句纯文本
    notes: tuple[Note | tuple[str, str] | str, ...] = ()
    tags: tuple[str, ...] = ()
    key: str = ""
    group: str = ""
    source: str = field(default="", compare=False)

    # -- 归一：把"没写的"补齐，渲染层就不用到处判空 ------------------------
    def bound(self, *, key: str = "", group: str = "", source: str = "") -> Spec:
        """返回填好 key / group / source 的副本（原对象不可变）。

        顺手把作者写下的 list 归一成 tuple：``Spec`` 是 frozen dataclass，
        把可变容器留在里面迟早有人在渲染期改它。
        """
        return dataclasses.replace(
            self,
            key=self.key or key or _slug(self.name),
            group=self.group or group or "general",
            source=self.source or source,
            anatomy=tuple((part, desc) for part, desc in self.anatomy),
            when=tuple(self.when),
            avoid=tuple(self.avoid),
            examples=tuple(self.examples),
            # 允许把 API 行与备注写成裸元组 / 裸字符串：实现文件里少两个 import，
            # 表格也还能一行写完（``("size", "int", "40", "行高")``）。
            api=tuple(
                row if isinstance(row, Api) else Api(*row) for row in self.api
            ),
            notes=tuple(
                note
                if isinstance(note, Note)
                else (Note("info", note) if isinstance(note, str) else Note(*note))
                for note in self.notes
            ),
            tags=tuple(self.tags),
        )

    @property
    def definition_text(self) -> str:
        return self.definition or self.summary

    @property
    def rows(self) -> tuple[Api, ...]:
        """API 行：手写优先，否则从 :attr:`target` 内省。"""
        if self.api:
            return tuple(
                (row if isinstance(row, Api) else Api(*row)) for row in self.api
            )
        return api_rows(self.target) if self.target is not None else ()

    @property
    def notes_norm(self) -> tuple[Note, ...]:
        """备注归一：``str`` 当 info，``(kind, text)`` 当元组构造。"""
        out: list[Note] = []
        for note in self.notes:
            if isinstance(note, Note):
                out.append(note)
            elif isinstance(note, str):
                out.append(Note("info", note))
            else:
                out.append(Note(*note))  # type: ignore[arg-type]
        return tuple(out)


type Doc = Spec


# ---------------------------------------------------------------------------
# 书写糖
# ---------------------------------------------------------------------------
def tip(text: str) -> Note:
    return Note("tip", text)


def info(text: str) -> Note:
    return Note("info", text)


def warn(text: str) -> Note:
    return Note("warning", text)


def danger(text: str) -> Note:
    return Note("danger", text)


def action(name: str, type: str = "", default: str = "", desc: str = "") -> Api:
    """一行 API。位置参数顺序即表格列序，写起来像表格。"""
    return Api(name, type, default, desc)


def _slug(name: str) -> str:
    """``DateInput`` → ``date_input``（与模块名、路由键一致）。"""
    out: list[str] = []
    for index, char in enumerate(name):
        if char.isupper() and index and not name[index - 1].isupper():
            out.append("_")
        out.append(char.lower())
    return "".join(out)


# ---------------------------------------------------------------------------
# 内省：把构造参数变成 API 表
# ---------------------------------------------------------------------------
#: flet 的基础设施字段：每个控件都有，列在表里只是噪音
_PLUMBING: frozenset[str] = frozenset(
    {
        "key",
        "ref",
        "data",
        "expand",
        "visible",
        "disabled",
        "opacity",
        "tooltip",
        "adaptive",
        "rtl",
        "col",
        "bottom",
        "left",
        "right",
        "top",
        "width",
        "height",
    }
)

_GOOGLE_HEADS = {"args:", "arguments:", "params:", "parameters:"}


def _clean_type(annotation: Any) -> str:
    """注解 → 短串：去掉 ``typing.`` / ``<class '...'>`` / 引号。"""
    if annotation is inspect.Parameter.empty or annotation is inspect.Signature.empty:
        return ""
    text = annotation if isinstance(annotation, str) else getattr(annotation, "__name__", "")
    if not text:
        text = str(annotation)
    for junk in ("typing.", "<class '", "'>", "'", '"'):
        text = text.replace(junk, "")
    text = text.replace("NoneType", "None")
    return " ".join(text.split())


def _clean_default(value: Any) -> str:
    if value is inspect.Parameter.empty or value is dataclasses.MISSING:
        return ""
    if getattr(value, "__class__", None).__name__ in ("_MISSING_TYPE", "Factory"):
        return ""
    text = repr(value)
    if len(text) > 34:
        text = text[:31] + "…"
    return text


def _parse_args(doc: str | None) -> dict[str, str]:
    """从 docstring 里抠出 ``参数 → 说明``。

    两种主流写法都认：

    * Google —— ``Args:`` 段里的 ``name: 说明``，续行按缩进收；
    * NumPy —— ``Parameters`` + ``----------`` 下的 ``name : 类型``，说明在下一行。

    认不出来就返回空表：API 表退化成"只有名字和类型"，也不会报错。
    """
    if not doc:
        return {}

    lines = doc.expandtabs(4).splitlines()
    out: dict[str, str] = {}
    mode: str | None = None
    indent = 0
    name = ""

    def flush(text: list[str]) -> None:
        if name and text:
            out.setdefault(name, " ".join(" ".join(text).split()))

    buffer: list[str] = []
    for index, raw in enumerate(lines):
        stripped = raw.strip()
        pad = len(raw) - len(raw.lstrip())

        if stripped.lower() in _GOOGLE_HEADS:
            flush(buffer)
            buffer, name, mode = [], "", "google"
            continue
        if stripped.lower() == "parameters" and mode is None:
            if index + 1 < len(lines) and set(lines[index + 1].strip()) == {"-"}:
                flush(buffer)
                buffer, name, mode = [], "", "numpy"
            continue
        if set(stripped) == {"-"} and mode == "numpy" and not name:
            continue
        if mode is None:
            continue

        # 段落结束：出现新的顶层小节（Returns / Raises / Notes …）
        if stripped.endswith(":") and pad <= 4 and not stripped.endswith("::"):
            head = stripped[:-1].lower()
            if head in {"returns", "yields", "raises", "notes", "examples", "see also"}:
                flush(buffer)
                buffer, name, mode = [], "", None
                continue

        entry_indent = indent or 4
        if pad <= entry_indent and stripped and ":" in stripped:
            key_part, _, rest = stripped.partition(":")
            candidate = key_part.split("(")[0].split(" ")[0].strip()
            if candidate.isidentifier():
                flush(buffer)
                buffer, name, indent = [], candidate, pad
                rest = rest.strip()
                if mode == "google" and rest and not rest.startswith("..."):
                    buffer = [rest]
                continue
        if name and stripped:
            buffer.append(stripped)

    flush(buffer)
    return out


def api_rows(target: Any) -> tuple[Api, ...]:
    """把组件类 / 表单状态 / 普通函数内省成 API 行。

    * ``@ft.control`` 组件与 ``@ft.observable`` 状态都是 dataclass —— 只看**本类
      自己声明**的字段，继承来的 60 个 flet 属性是噪音；
    * 普通函数看签名，``self`` / ``*args`` / ``**kwargs`` 跳过。

    说明文字来自 docstring 的 ``Args:`` 段；没有就留空，表格照常能用。
    """
    if target is None:
        return ()

    docs = _parse_args(getattr(target, "__doc__", None))
    rows: list[Api] = []

    if dataclasses.is_dataclass(target):
        own = set(getattr(target, "__annotations__", {}))
        for item in dataclasses.fields(target):
            if item.name not in own or item.name in _PLUMBING:
                continue
            if item.name.startswith("_"):
                continue
            default = ""
            if item.default is not dataclasses.MISSING:
                default = _clean_default(item.default)
            elif item.default_factory is not dataclasses.MISSING:  # type: ignore[misc]
                default = "…"
            if item.default is False and "bool" in _clean_type(item.type):
                default = "False"
            rows.append(
                Api(
                    name=item.name,
                    type=_clean_type(item.type),
                    default=default,
                    desc=docs.get(item.name, ""),
                )
            )
        return tuple(rows)

    if callable(target):
        try:
            signature = inspect.signature(target)
        except (TypeError, ValueError):
            return ()
        for name, param in signature.parameters.items():
            if name == "self" or param.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue
            rows.append(
                Api(
                    name=name,
                    type=_clean_type(param.annotation),
                    default=_clean_default(param.default),
                    desc=docs.get(name, ""),
                )
            )
    return tuple(rows)



def run(
    *docs: Spec,
    dark: bool = False,
    width: int = 1120,
    height: int = 900,
) -> None:
    """把一份（或一个文件里的多份）:class:`Spec` 跑成独立窗口。

    ``group`` / ``key`` / ``source`` 由调用方文件路径补全；主题、字体、窗口尺寸
    都在这里定一次，实现文件里不必重复。传多份时窗口顶部多一排名字可切换 ——
    ``display/text.py`` 这类「一个文件多个组件」的模块用得上。

    Args:
        docs: 组件说明。多于一份时按 ``Spec.name`` 生成切换条。
        dark: 首帧就用深色（默认跟随浅色）。
        width: 初始窗口宽。
        height: 初始窗口高。
    """
    # 渲染器（页面 / 主题 / 字体）只在真要开窗口时才导入：组件模块顶层的
    # ``from ui.core.spec import run`` 不应为此付冷启动的钱。
    from ui.core.spec import _app, _caller_globals, _derive
    from ui.core.fonts import apply_fonts
    from ui.core.theme import theme_state

    if not docs:
        raise ValueError("run() 至少要一份 Spec")

    key, group, source = _derive(_caller_globals(2))
    # 单份时用文件名当 key（路径即约定）；多份时各自按类名推导，否则全撞一个键。
    single = len(docs) == 1
    specs = tuple(
        doc.bound(key=key if single else "", group=group, source=source) for doc in docs
    )

    def boot(target: ft.Page) -> None:
        target.title = (
            f"{specs[0].name} · cs-ui"
            if single
            else f"{' / '.join(item.name for item in specs)} · cs-ui"
        )
        target.padding = 0
        target.window.width = width
        target.window.height = height
        target.window.min_width = 720
        target.window.min_height = 560
        # 登记随包字体并记录当前平台：主题与文本样式据此选择字体族与回退链。
        apply_fonts(target)
        if dark:
            theme_state().set_mode("dark")
        target.render(_app(specs))

    ft.run(boot)
