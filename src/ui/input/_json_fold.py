"""JSON 折叠内核：把「JSON 文本」变成可折叠的节点与可见行。

这一层不碰控件树，只回答三个确定性很强的问题：**哪一行能折叠**、**折叠后还剩
哪几行**、**折叠出来的那一行长什么样**。渲染、状态、文案都在 :func:`ui.input.code.Json`
里；同样的输入在这里永远得到同样的输出，所以文档示例、单测和 Agent 可以逐字复算。

为什么不用 ``json.loads``
------------------------
折叠只需要括号的位置与行号。``json.loads`` 会丢掉字符偏移，还得把原文重新序列化
才能对上行号（缩进一变，行号全错）；而浏览器里复制出来的 JSON 常带注释、尾逗号、
或者干脆被截断 —— 解析失败不等于不能折叠。这里用一个**引号感知的单遍扫描**
（O(n)）只认 ``{`` / ``[`` 的配对，因此对 JSONC 与不完整 JSON 同样有效。

三条不变量（改实现前先读）
--------------------------
1. 只产出**多行**容器，且**开启括号必须是所在行最后一个非空白字符**。折叠后的那一行
   用「开启行前缀 + … + 收尾行后缀」拼成，收尾后缀从收尾括号一直取到行尾 ——
   括号、尾逗号、同一行后面跟着的兄弟键都会原样保留。只卡开启行是因为那一侧
   一旦有多余内容（``"a": [1,``），收起就等于把它默默删了，那才是失真。
2. :func:`scan_folds` 的结果按 ``open_line`` 升序、每行最多一个节点；嵌套节点各自
   独立记录，折叠父节点只是让子节点暂时不可见，展开后子节点的折叠状态还在。
3. :func:`fold_row_spans` 的输入输出都是「逐行分词结果」，颜色仍只由语义类别决定；
   折叠占位符与摘要统一用 ``COMMENT``（配色里最弱的一档），不与任何 JSON 值混淆。
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache

from ._code_text import COMMENT

__all__ = [
    "ARRAY",
    "ELLIPSIS",
    "MAX_SCAN_CHARS",
    "OBJECT",
    "DisplayRow",
    "FoldNode",
    "fold_index",
    "fold_row_spans",
    "scan_folds",
    "visible_lines",
]

OBJECT = "object"
ARRAY = "array"

#: 扫描上限：再长就不是"看一眼结构"，而是日志流；此时退回纯文本浏览更划算。
MAX_SCAN_CHARS = 200_000
#: 扫描缓存条数。键是整段文本，不宜留太多（每条约等于原文大小）。
_CACHE_LIMIT = 8
#: 折叠占位符：两侧留空格，等宽字体下与相邻 token 视线分离。
ELLIPSIS = " … "

_PAIRS = {"{": "}", "[": "]"}


@dataclass(frozen=True, slots=True)
class FoldNode:
    """一个可折叠容器：开启行有折叠柄，收起时只留「前缀 … 后缀 + 摘要」。

    ``open_col`` / ``close_col`` 是括号在**本行**内的字符下标（不是全文字符偏移）：
    渲染层按行切片，行内下标才是它需要的坐标。
    """

    open_line: int
    close_line: int
    open_col: int
    close_col: int
    depth: int
    kind: str
    count: int

    @property
    def is_object(self) -> bool:
        """对象（按「键」计数）还是数组（按「项」计数）—— 只影响摘要文案。"""
        return self.kind == OBJECT


@dataclass(frozen=True, slots=True)
class DisplayRow:
    """一行可见内容。``line`` 始终是原文的逻辑行号，折叠不重排编号。

    ``node`` 只在容器的开启行出现：渲染层据此画折叠柄，**非开启行没有柄**，
    连空槽都不画——否则光标、缩进与复制出来的文本都会多出一列。
    """

    line: int
    node: FoldNode | None = None
    folded: bool = False


@dataclass(slots=True)
class _Frame:
    """扫描栈上的一层：容器开了头，还没等到收尾括号。"""

    char: str
    line: int
    col: int
    depth: int
    count: int = 0
    has_item: bool = False


def _touch(stack: list[_Frame]) -> None:
    """当前层出现了一个直接成员：同一成员只算一次（``"a": 1`` 里的 ``"a"`` 与 ``1``）。"""
    if not stack:
        return
    top = stack[-1]
    if not top.has_item:
        top.has_item = True
        top.count += 1


def _node(
    frame: _Frame,
    close_line: int,
    close_col: int,
    lines: Sequence[str],
) -> FoldNode | None:
    """收尾括号闭合时决定这一层能不能折叠；不能折就返回 ``None``。

    两道门槛都是“折叠后不许说谎”的直接推论：跨行才有东西可收；开启括号后面不能再有
    内容，否则收起时那段内容会静默消失。收尾行同一行后面的兄弟键则不需排除 ——
    它们由 ``fold_row_spans`` 的后缀切片原样带出来。
    """
    if close_line <= frame.line:
        return None
    if lines[frame.line][frame.col + 1 :].strip():
        return None
    return FoldNode(
        open_line=frame.line,
        close_line=close_line,
        open_col=frame.col,
        close_col=close_col,
        depth=frame.depth,
        kind=OBJECT if frame.char == "{" else ARRAY,
        count=frame.count,
    )


@lru_cache(maxsize=_CACHE_LIMIT)
def scan_folds(code: str) -> tuple[FoldNode, ...]:
    """扫描出全部可折叠容器，按 ``open_line`` 升序。空文本 / 超长文本返回 ``()``。"""
    if not code or len(code) > MAX_SCAN_CHARS:
        return ()
    lines = code.split("\n")
    if len(lines) < 2:
        return ()

    found: list[FoldNode] = []
    stack: list[_Frame] = []
    in_string = False
    escaped = False
    line = 0
    col = 0

    for ch in code:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            # 字符串是一个成员，内部的括号 / 逗号一概不算结构。
            in_string = True
            _touch(stack)
        elif ch in _PAIRS:
            _touch(stack)
            stack.append(_Frame(ch, line, col, len(stack)))
        elif ch in "}]":
            # 只在类型配得上时闭合；错配的括号当噪声忽略，不让一次手抖毁掉整份折叠。
            if stack and _PAIRS[stack[-1].char] == ch:
                node = _node(stack.pop(), line, col, lines)
                if node is not None:
                    found.append(node)
        elif ch == ",":
            if stack:
                stack[-1].has_item = False
        elif not ch.isspace():
            _touch(stack)

        if ch == "\n":
            line += 1
            col = 0
        else:
            col += 1

    found.sort(key=lambda n: n.open_line)
    return tuple(found)


def fold_index(code: str) -> dict[int, FoldNode]:
    """``开启行 → 节点``。渲染层用它做 O(1) 查表；构建成本与节点数同阶。"""
    return {node.open_line: node for node in scan_folds(code)}


def visible_lines(
    code: str,
    index: Mapping[int, FoldNode],
    folded: Collection[int],
) -> tuple[DisplayRow, ...]:
    """折叠之后还看得见的行（顺序即原文顺序）。

    ``folded`` 里的键是**开启行**；不在 ``index`` 里的键（例如 ``value`` 换过之后
    残留的行号）自然失配 —— 折叠状态因此不可能指向一个已经不存在的节点。
    """
    hidden_until = -1
    rows: list[DisplayRow] = []
    for i in range(code.count("\n") + 1):
        if i <= hidden_until:
            continue
        node = index.get(i)
        is_folded = node is not None and i in folded
        rows.append(DisplayRow(i, node, is_folded))
        if node is not None and is_folded:
            hidden_until = node.close_line
    return tuple(rows)


def _slice(
    spans: Sequence[tuple[str, str]],
    start: int,
    end: int | None,
) -> list[tuple[str, str]]:
    """按字符区间切一段 span（``end=None`` 表示到行尾）；越界自动夹紧。"""
    out: list[tuple[str, str]] = []
    pos = 0
    for text, kind in spans:
        stop = pos + len(text)
        lo = max(start, pos)
        hi = stop if end is None else min(end, stop)
        if lo < hi:
            out.append((text[lo - pos : hi - pos], kind))
        pos = stop
    return out


def _merge(spans: Sequence[tuple[str, str]]) -> tuple[tuple[str, str], ...]:
    """相邻同色片段合并：span 越多，Flutter 一次排版就越贵。"""
    merged: list[tuple[str, str]] = []
    for text, kind in spans:
        if not text:
            continue
        if merged and merged[-1][1] == kind:
            merged[-1] = (merged[-1][0] + text, kind)
        else:
            merged.append((text, kind))
    return tuple(merged)


def fold_row_spans(
    open_spans: Sequence[tuple[str, str]],
    close_spans: Sequence[tuple[str, str]],
    node: FoldNode,
    *,
    ellipsis: str = ELLIPSIS,
    summary: str = "",
) -> tuple[tuple[str, str], ...]:
    """折叠行的 span：开启行前缀 + ``…`` + 收尾行后缀（含逗号）+ 摘要。

    三段都来自真实的原文切片，缩进、括号、尾逗号保持原样；只有 ``…`` 与摘要
    是注释色（``COMMENT``），一眼能看出那不是 JSON 数据。
    """
    head = _slice(open_spans, 0, node.open_col + 1)
    tail = _slice(close_spans, node.close_col, None)
    spans = [*head, (ellipsis, COMMENT), *tail]
    if summary:
        spans.append((" " + summary, COMMENT))
    return _merge(spans)
