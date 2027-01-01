"""命令面板：一处输入框，搜遍页面、指南章节与组件。

做成浮层而不是独立页面 —— 桌面端"按一下就出来、选完就消失"更符合直觉，
也省掉一次路由往返。索引数据（组件别名 / 摘要 / 指南二级标题）来自构建期
生成的纯 JSON（见 ``scripts/build_docs_search_index.py``），运行期不 import
组件模块。
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable, Sequence
from typing import Any

import flet as ft

from docs import kit
from docs.site import Hit, build_index
from ui import use_t
from ui.core.a11y import normalize_key
from ui.core.focus import semantic_button
from ui.core.responsive import viewport

_PANEL_WIDTH = 560
#: 面板两侧至少留出的空当 —— 窄窗口里 560 会顶出屏幕，按可用宽度收。
_PANEL_MARGIN = 32
#: 结果区最多展示前 12 条；底部文案会写明总数与展示数。
_RESULT_LIMIT = 12
#: 无结果时推荐的热门组件（按目录键取，换成对应别名当推荐词）。
_HOT_KEYS: tuple[str, ...] = (
    "table",
    "select_box",
    "date_input",
    "notification",
    "file_picker",
)

#: 由外壳登记"打开面板"的方法，页面就不用知道面板挂在哪一层。
_open: Callable[[], None] | None = None
#: 当前搜索触发按钮（外壳渲染时登记）—— 关闭面板后把焦点还给它。
_trigger: ft.Control | None = None
#: 指南标题结果：外壳登记的锚点滚动方法 + 跨页待滚动锚点。
_anchor_jump: Callable[[str], None] | None = None
_pending_anchor: tuple[str, str] | None = None
#: 面板打开时挂上的按键处理器（由外壳的页面级键盘处理器分发）。
_palette_handler: Callable[[Any], None] | None = None


def bind(opener: Callable[[], None]) -> None:
    """登记打开命令面板的方法（外壳渲染时调用一次）。"""
    global _open
    _open = opener


def open_search() -> None:
    """打开命令面板。没有外壳时静默忽略。"""
    if _open is not None:
        _open()


def bind_trigger(trigger: ft.Control) -> None:
    """登记搜索触发按钮（顶栏渲染时调用）。"""
    global _trigger
    _trigger = trigger


def restore_trigger_focus(page: ft.Page) -> None:
    """面板关闭后把焦点移回触发按钮（按钮尚未挂载时短暂等待后重试）。"""
    trigger = _trigger
    focus = getattr(trigger, "focus", None)
    if trigger is None or not callable(focus):
        return

    async def _focus() -> None:
        # 声明式重渲染的瞬间，新按钮可能还没挂到页面树上；等几帧再聚焦，
        # 避免 ``Control must be added to the page first`` 冒成未处理任务异常。
        for _ in range(25):
            try:
                trigger.page
            except RuntimeError:
                await asyncio.sleep(0.02)
                continue
            try:
                await focus()
            except RuntimeError:
                return
            return

    page.run_task(_focus)


def bind_anchor_jump(jump: Callable[[str], None]) -> None:
    """登记滚动到指南锚点的方法（外壳渲染时调用）。"""
    global _anchor_jump
    _anchor_jump = jump


def flush_pending_anchor(location: str) -> None:
    """导航完成后若当前路由有待滚动锚点，执行滚动并清除。"""
    global _pending_anchor
    if _pending_anchor is None or _pending_anchor[0] != location:
        return
    anchor = _pending_anchor[1]
    _pending_anchor = None
    if _anchor_jump is not None:
        _anchor_jump(anchor)


def handle_page_key(event: Any, *, on_open: Callable[[], None]) -> None:
    """页面级键盘事件分发：面板打开时交给面板，否则响应 Ctrl/Cmd+K。"""
    if _palette_handler is not None:
        _palette_handler(event)
        return
    if is_open_shortcut(event):
        on_open()


def install_page_key_handler(
    page: ft.Page, handler: Callable[[Any], None]
) -> Callable[[], None]:
    """把页面键盘处理器接到 ``page.on_keyboard_event``，返回恢复原处理器的清理函数。"""
    previous = getattr(page, "on_keyboard_event", None)
    page.on_keyboard_event = handler

    def restore() -> None:
        page.on_keyboard_event = previous

    return restore


def install_palette_keys(handler: Callable[[Any], None]) -> Callable[[], None]:
    """登记打开中的面板按键处理器，返回注销清理函数。"""
    global _palette_handler
    _palette_handler = handler

    def cleanup() -> None:
        global _palette_handler
        if _palette_handler is handler:
            _palette_handler = None

    return cleanup


# ---------------------------------------------------------------------------
# 纯检索逻辑：分词 / 打分 / 排序 / 高亮 / 键盘选中
# ---------------------------------------------------------------------------
_ASCII_RE = re.compile(r"[a-z0-9]+")
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")

#: 字段基础权重：标题 > 别名 > 摘要 > 分类详情。
_TITLE_WEIGHT = 6.0
_ALIAS_WEIGHT = 4.5
_SUMMARY_WEIGHT = 2.0
_DETAIL_WEIGHT = 1.2
#: 同分时的条目类型优先级（组件优先于页面 / 标题）。
_KIND_ORDER: dict[str, int] = {
    "component": 0,
    "heading": 1,
    "page": 2,
    "category": 3,
}


def tokenize(text: str) -> tuple[str, ...]:
    """分词：ASCII 词 + 中文二元组 + 中文单字（去重保序）。

    Args:
        text: 查询或待索引文本。

    Returns:
        去重后的分词元组；二元组排在单字之前，便于后续按长度加权。
    """
    lowered = text.lower()
    tokens: list[str] = [match.group(0) for match in _ASCII_RE.finditer(lowered)]
    for match in _CJK_RE.finditer(lowered):
        run = match.group(0)
        tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
        tokens.extend(run)
    return tuple(dict.fromkeys(token for token in tokens if token))


def _token_weight(token: str) -> float:
    """词权重：多字符（中文二元组 / ASCII 词）比单字更可信。"""
    return 3.0 if len(token) >= 2 else 1.0


def _compact(text: str) -> str:
    """去掉空白并转小写，用于"连续整串命中"判断。"""
    return "".join(text.lower().split())


def score_hit(hit: Hit, query: str) -> float:
    """按分词命中给单条结果打分（0 表示不匹配）。

    Args:
        hit: 一条索引结果。
        query: 用户输入。

    Returns:
        得分；越高越靠前。
    """
    compact_query = _compact(query)
    if not compact_query:
        return 1.0
    tokens = tokenize(query)
    if not tokens:
        return 0.0
    title_l = hit.title.lower()
    aliases_l = [alias.lower() for alias in hit.aliases]
    summary_l = hit.summary.lower()
    detail_l = hit.detail.lower()
    score = 0.0
    for token in tokens:
        weight = _token_weight(token)
        if token in title_l:
            score += weight * _TITLE_WEIGHT
        elif any(token in alias for alias in aliases_l):
            score += weight * _ALIAS_WEIGHT
        if token in summary_l:
            score += weight * _SUMMARY_WEIGHT
        if token in detail_l:
            score += weight * _DETAIL_WEIGHT

    compact_title = _compact(hit.title)
    compact_aliases = [_compact(alias) for alias in hit.aliases]
    if compact_title == compact_query or compact_query in compact_aliases:
        score += 60.0
    elif compact_query in compact_title:
        score += 30.0
    elif any(compact_query in alias for alias in compact_aliases):
        score += 18.0
    elif compact_query in _compact(summary_l):
        score += 4.0
    return score


def search(
    hits: Sequence[Hit], query: str, *, limit: int | None = None
) -> list[Hit]:
    """按得分降序返回命中结果；空查询保持原顺序。

    Args:
        hits: 全量索引。
        query: 用户输入。
        limit: 最多返回条数；``None`` 表示全部。

    Returns:
        排序后的命中列表。
    """
    compact_query = _compact(query)
    if not compact_query:
        result = list(hits)
        return result if limit is None else result[:limit]
    scored: list[tuple[float, int, int, Hit]] = []
    for index, hit in enumerate(hits):
        score = score_hit(hit, query)
        if score <= 0.0:
            continue
        scored.append((-score, _KIND_ORDER.get(hit.kind, 9), index, hit))
    scored.sort(key=lambda item: (item[0], item[1], item[2]))
    result = [item[3] for item in scored]
    return result if limit is None else result[:limit]


def highlight_spans(text: str, query: str) -> tuple[tuple[str, bool], ...]:
    """把文本切成 ``(片段, 是否命中)``，命中片段按查询分词标亮。

    Args:
        text: 原始显示文本。
        query: 用户输入。

    Returns:
        有序片段元组；相邻命中区间会合并。
    """
    if not text:
        return ()
    tokens = tokenize(query)
    if not tokens:
        return ((text, False),)
    lowered = text.lower()
    intervals: list[tuple[int, int]] = []
    for token in tokens:
        start = 0
        while True:
            found = lowered.find(token, start)
            if found < 0:
                break
            intervals.append((found, found + len(token)))
            start = found + len(token)
    if not intervals:
        return ((text, False),)
    intervals.sort()
    merged: list[tuple[int, int]] = []
    for start, end in intervals:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    spans: list[tuple[str, bool]] = []
    cursor = 0
    for start, end in merged:
        if start > cursor:
            spans.append((text[cursor:start], False))
        spans.append((text[start:end], True))
        cursor = end
    if cursor < len(text):
        spans.append((text[cursor:], False))
    return tuple(spans)


def clamp_selection(current: int, total: int) -> int:
    """把选中索引夹到 ``0 .. total-1``；空列表返回 0。"""
    if total <= 0:
        return 0
    return max(0, min(total - 1, current))


def step_selection(current: int, delta: int, total: int) -> int:
    """在当前选中项上移动 ``delta`` 格，边界夹紧不越界。"""
    if total <= 0:
        return 0
    return clamp_selection(current + delta, total)


def key_action(key: object) -> str:
    """把按键归一到面板动作：``next`` / ``prev`` / ``open`` / ``close``。"""
    name = normalize_key(key).upper()
    if name == "ESCAPE":
        return "close"
    if name == "ARROW_DOWN":
        return "next"
    if name == "ARROW_UP":
        return "prev"
    if name in ("ENTER", "NUMPAD_ENTER"):
        return "open"
    return ""


def handle_palette_key(key: object, current: int, total: int) -> tuple[str, int]:
    """处理一个面板按键，返回 ``(动作, 新选中索引)``。

    动作取值：``move`` / ``open`` / ``close`` / ``none``；索引始终夹在
    ``0 .. total-1`` 边界内（``total=0`` 时为 0）。
    """
    action = key_action(key)
    if action == "next":
        return ("move", step_selection(current, 1, total))
    if action == "prev":
        return ("move", step_selection(current, -1, total))
    if action == "open":
        return ("open", clamp_selection(current, total))
    if action == "close":
        return ("close", clamp_selection(current, total))
    return ("none", clamp_selection(current, total))


def is_open_shortcut(event: object) -> bool:
    """是否为 Ctrl/Cmd+K 打开搜索的快捷键事件。"""
    ctrl = bool(getattr(event, "ctrl", False))
    meta = bool(getattr(event, "meta", False))
    if not (ctrl or meta):
        return False
    return normalize_key(getattr(event, "key", "")).upper() == "K"


# ---------------------------------------------------------------------------
# 结果渲染
# ---------------------------------------------------------------------------
def _highlight_text(
    text: str,
    query: str,
    *,
    size: float,
    color: Any = None,
    weight: ft.FontWeight | None = None,
    max_lines: int | None = 1,
) -> ft.Control:
    """渲染带命中高亮的文本片段。"""
    pieces = highlight_spans(text, query)
    overflow = (
        ft.TextOverflow.ELLIPSIS if max_lines is not None else ft.TextOverflow.CLIP
    )
    if not any(matched for _, matched in pieces):
        return ft.Text(
            text,
            size=size,
            color=color,
            weight=weight,
            max_lines=max_lines,
            overflow=overflow,
        )
    matched_style = ft.TextStyle(
        color=ft.Colors.PRIMARY,
        weight=ft.FontWeight.W_700,
        bgcolor=ft.Colors.with_opacity(0.14, ft.Colors.PRIMARY),
    )
    return ft.Text(
        spans=[
            ft.TextSpan(text=piece, style=matched_style if matched else None)
            for piece, matched in pieces
        ],
        size=size,
        color=color,
        weight=weight,
        max_lines=max_lines,
        overflow=overflow,
    )


def _hot_hits(hits: Sequence[Hit]) -> list[Hit]:
    """无结果时推荐的热门组件条目。"""
    by_key = {hit.key: hit for hit in hits if hit.kind == "component"}
    picked = [by_key[key] for key in _HOT_KEYS if key in by_key]
    if picked:
        return picked[:5]
    return [hit for hit in hits if hit.kind == "component"][:5]


def _hot_terms(hits: Sequence[Hit]) -> list[tuple[str, str]]:
    """热门组件 → ``(推荐词, 展示标题)``。"""
    out: list[tuple[str, str]] = []
    for hit in _hot_hits(hits):
        term = hit.aliases[0] if hit.aliases else hit.title
        out.append((term, hit.title))
    return out


@ft.component
def SearchPalette(*, on_close: Callable[[], None]) -> ft.Control:
    tr = use_t()
    page = ft.context.page
    location = ft.use_route_location()
    query, set_query = ft.use_state("")
    selected_state, set_selected = ft.use_state(0)
    hits = ft.use_memo(lambda: build_index(tr), [tr.locale])
    found = ft.use_memo(lambda: search(hits, query), [hits, query])
    shown = found[:_RESULT_LIMIT]
    selected = clamp_selection(selected_state, len(shown))
    handled = ft.use_ref(False)

    ft.use_effect(lambda: set_selected(0), [query])

    def activate(index: int) -> None:
        if handled.current or not shown:
            return
        hit = shown[clamp_selection(index, len(shown))]
        handled.current = True
        on_close()
        open_hit(page, hit, current_location=location)

    def close() -> None:
        handled.current = True
        on_close()

    def handle_key(event: Any) -> None:
        if is_open_shortcut(event):
            close()
            return
        action, index = handle_palette_key(
            getattr(event, "key", ""), selected, len(shown)
        )
        if action == "move":
            set_selected(index)
        elif action == "open":
            if shown:
                activate(index)
        elif action == "close":
            close()

    key_ref = ft.use_ref(None)
    key_ref.current = handle_key
    ft.use_effect(
        lambda: install_palette_keys(
            lambda event: key_ref.current(event) if callable(key_ref.current) else None
        ),
        [],
    )

    rows: list[ft.Control] = []
    for index, hit in enumerate(shown):
        active = index == selected
        content = ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            border_radius=9,
            bgcolor=ft.Colors.with_opacity(0.10, ft.Colors.PRIMARY) if active else None,
            border=ft.Border.all(1, ft.Colors.PRIMARY) if active else None,
            on_click=lambda _e, at=index: activate(at),
            ink=True,
            content=ft.Row(
                spacing=11,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    kit.icon_tile(hit.icon, tone="primary", size=30, icon_size=15),
                    ft.Column(
                        spacing=1,
                        expand=True,
                        controls=[
                            _highlight_text(
                                hit.title,
                                query,
                                size=13.5,
                                weight=ft.FontWeight.W_500,
                            ),
                            *(
                                [
                                    _highlight_text(
                                        hit.summary,
                                        query,
                                        size=11,
                                        color=kit.MUTED,
                                    )
                                ]
                                if hit.summary
                                else []
                            ),
                        ],
                    ),
                    ft.Text(tr(hit.category), size=11, color=kit.MUTED),
                ],
            ),
        )
        rows.append(
            semantic_button(
                content,
                label=f"{hit.title} · {tr(hit.category)}",
                identifier=f"search-hit-{index}",
                selected=active,
                on_activate=lambda _e, at=index: activate(at),
                radius=9,
            )
        )

    count_text = (
        tr("site.search.showing", total=len(found), shown=len(shown))
        if found
        else ""
    )

    if not rows:
        chips: list[ft.Control] = []
        for term, _title in _hot_terms(hits):
            chip_content = ft.Container(
                padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                border_radius=999,
                bgcolor=kit.RAISED,
                border=ft.Border.all(1, kit.BORDER),
                on_click=lambda _e, value=term: set_query(value),
                ink=True,
                content=ft.Text(
                    term,
                    size=12,
                    color=ft.Colors.ON_SURFACE,
                    weight=ft.FontWeight.W_500,
                ),
            )
            chips.append(
                semantic_button(
                    chip_content,
                    label=term,
                    identifier=f"search-suggest-{term}",
                    on_activate=lambda _e, value=term: set_query(value),
                    radius=999,
                )
            )
        rows.append(
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=12, vertical=20),
                content=ft.Column(
                    spacing=10,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(ft.Icons.SEARCH_OFF, size=22, color=kit.MUTED),
                        ft.Text(
                            tr("site.search.empty", query=query),
                            size=12.5,
                            color=kit.MUTED,
                        ),
                        *(
                            [
                                ft.Text(
                                    tr("site.search.suggest"),
                                    size=11.5,
                                    color=kit.MUTED,
                                ),
                                ft.Row(
                                    spacing=7,
                                    wrap=True,
                                    alignment=ft.MainAxisAlignment.CENTER,
                                    controls=chips,
                                ),
                            ]
                            if chips
                            else []
                        ),
                    ],
                ),
            )
        )

    list_height = min(420, 56 * len(shown) + 12) if shown else 190

    card = ft.Container(
        width=min(
            _PANEL_WIDTH, max(260, int(viewport().width) - _PANEL_MARGIN)
        ),
        border_radius=16,
        bgcolor=kit.SURFACE,
        border=ft.Border.all(1, kit.BORDER),
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        shadow=ft.BoxShadow(
            blur_radius=44,
            spread_radius=-10,
            color=ft.Colors.with_opacity(0.3, ft.Colors.BLACK),
            offset=ft.Offset(0, 18),
        ),
        content=ft.Column(
            spacing=0,
            controls=[
                ft.Container(
                    padding=ft.Padding.only(left=14, right=8, top=8, bottom=8),
                    border=ft.Border(bottom=ft.BorderSide(1, kit.BORDER)),
                    content=ft.Row(
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.TextField(
                                key="search-input",
                                autofocus=True,
                                value=query,
                                hint_text=tr("site.search.placeholder"),
                                border=ft.InputBorder.NONE,
                                dense=True,
                                text_size=14,
                                prefix_icon=ft.Icons.SEARCH,
                                content_padding=ft.Padding.symmetric(vertical=10),
                                expand=True,
                                on_change=lambda e: set_query(e.control.value),
                                on_submit=lambda _e: activate(selected),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.CLOSE,
                                icon_size=16,
                                icon_color=kit.MUTED,
                                tooltip=tr("site.search.close"),
                                on_click=lambda _e: close(),
                            ),
                        ],
                    ),
                ),
                ft.Container(
                    padding=ft.Padding.all(6),
                    height=list_height,
                    content=ft.Column(
                        spacing=0,
                        scroll=ft.ScrollMode.AUTO,
                        controls=rows,
                    ),
                ),
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=14, vertical=7),
                    bgcolor=kit.RAISED,
                    border=ft.Border(top=ft.BorderSide(1, kit.BORDER)),
                    content=ft.Row(
                        spacing=10,
                        controls=[
                            ft.Text(
                                tr("site.search.keys"),
                                size=10.5,
                                color=kit.MUTED,
                            ),
                            ft.Container(expand=True),
                            ft.Text(
                                count_text,
                                size=10.5,
                                color=kit.MUTED,
                            ),
                        ],
                    ),
                ),
            ],
        ),
    )

    # 遮罩与面板做兄弟节点：点遮罩关闭，点面板不会传下去。
    return ft.Stack(
        expand=True,
        controls=[
            ft.Container(
                left=0,
                top=0,
                right=0,
                bottom=0,
                bgcolor=ft.Colors.with_opacity(0.42, ft.Colors.BLACK),
                on_click=lambda _e: close(),
            ),
            ft.Container(
                left=0,
                right=0,
                top=76,
                alignment=ft.Alignment.TOP_CENTER,
                content=card,
            ),
        ],
    )


def open_hit(page: ft.Page, hit: Hit, *, current_location: str) -> None:
    """打开一条搜索结果：普通结果直接路由，指南标题先跳页再滚到锚点。"""
    if hit.anchor:
        if hit.route == current_location:
            if _anchor_jump is not None:
                _anchor_jump(hit.anchor)
        else:
            global _pending_anchor
            _pending_anchor = (hit.route, hit.anchor)
            page.navigate(hit.route)
        return
    page.navigate(hit.route)


__all__ = [
    "SearchPalette",
    "bind",
    "bind_anchor_jump",
    "bind_trigger",
    "clamp_selection",
    "flush_pending_anchor",
    "handle_page_key",
    "handle_palette_key",
    "highlight_spans",
    "install_page_key_handler",
    "install_palette_keys",
    "is_open_shortcut",
    "key_action",
    "open_hit",
    "open_search",
    "restore_trigger_focus",
    "score_hit",
    "search",
    "step_selection",
    "tokenize",
]
