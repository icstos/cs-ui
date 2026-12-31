"""AI 工具调用卡 (Tool) —— 把一次工具调用摊成一张可折叠的小卡片。

对话里的工具调用不该是一段黑话：模型调了哪个工具、带什么参数、拿到什么结果、
有没有失败，都要能在一张卡片里读出来，而不是埋在正文或控制台里。

1. **折叠态即摘要**：状态标记 + 工具名 + 一行摘要（等待 / 执行中 / 已完成 / 失败），
   默认收起，只占一行；运行中的转圈是整张卡唯一的强色。
2. **展开看细节**：参数按「键 · 值」逐行列出，结果格式化后放在浅色代码块里，
   失败原因用语义红淡底原位展示；结果过长时限高滚动，不会把对话撑爆。
3. **展开策略**：失败默认展开把原因亮出来；用户点过标题后由用户说了算。

``Tool`` 是 ``@ft.component`` 函数组件：折叠状态用 ``use_state`` 自管，
控件树只在数据变化时整体重建，不在组件里做任何 ``control.update()``。

用法::

    Tool(
        ToolCall(
            "search_web",
            "done",
            input={"query": "cs-ui 设计令牌", "max_results": 2},
            output={"results": [{"title": "设计令牌", "url": "…"}]},
            summary="2 条结果",
        ),
    )
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import flet as ft

from ui.core.events import truthy
from ui.core.fonts import monospace_family, monospace_font_fallback
from ui.core.i18n import Translator, use_t
from ui.core.motion import animate
from ui.core.spec import Api, Example, Spec, info, run, tip, warn
from ui.core.theme import use_theme_colors
from ui.core.tokens import (
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    ThemeModeColors,
    state_layer,
)

__all__ = ["Tool", "ToolCall"]

_MUTED = ft.Colors.ON_SURFACE_VARIANT
_LINE = ft.Colors.OUTLINE_VARIANT

#: 调用状态。未知值按 ``done`` 处理 —— 状态错一次的代价远小于整张卡消失。
_STATUSES = frozenset({"pending", "running", "done", "error"})
#: 状态 → 语言包键。文案在渲染期查表，切语言即时生效。
_STATUS_KEYS: dict[str, str] = {
    "pending": "ui.ai.tool.status.pending",
    "running": "ui.ai.tool.status.running",
    "done": "ui.ai.tool.status.done",
    "error": "ui.ai.tool.status.error",
}

#: 状态标记的槽宽：与 Tasks 一致，工具名与正文对得上。
_MARKER_BOX = 18
#: 展开内容相对卡片的缩进 = 头部内边距 + 标记槽 + 间距。
_INDENT = SPACE["2"] + _MARKER_BOX + SPACE["2"]
#: 结果块超过这个行数就限高滚动。
_MAX_LINES = 12
#: 结果块的单行高度 = small 字号 × 1.5 行高。
_BLOCK_LINE = int(FONT_SIZE["small"] * 1.5)


@dataclass(frozen=True, slots=True)
class ToolCall:
    """一次工具调用。

    Args:
        name: 工具名（``search_web``、``read_file``…），等宽字体展示。
        status: ``pending`` / ``running`` / ``done`` / ``error``，默认已完成。
        input: 调用参数，映射按「键 · 值」逐行列出，字符串原样展示。
        output: 返回结果；映射 / 列表格式化为 JSON，字符串原样展示。
        error: 失败原因，``status="error"`` 时在展开区用语义红展示。
        call_id: 调用标识，有值时以小字附在展开区末尾。
        summary: 折叠态工具名后的摘要（"2 条结果"、"正在发送…"）；
            留空时显示状态文案（"执行中" / "已完成"…）。
    """

    name: str
    status: str = "done"
    input: Mapping[str, Any] | str | None = None
    output: Any = None
    error: str = ""
    call_id: str = ""
    summary: str = ""


def _status(call: ToolCall) -> str:
    return call.status if call.status in _STATUSES else "done"


def _has_input(call: ToolCall) -> bool:
    if call.input is None:
        return False
    if isinstance(call.input, Mapping):
        return bool(call.input)
    return bool(call.input)


def _has_body(call: ToolCall) -> bool:
    return _has_input(call) or call.output is not None or bool(call.error)


def _default_open(call: ToolCall, explicit: bool) -> bool:
    return explicit or (_status(call) == "error" and _has_body(call))


def _inline(value: Any) -> str:
    """参数里的一行值：字符串原样，其余按紧凑 JSON。"""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)


def _block_text(value: Any) -> str:
    """结果块的文本：字符串原样，其余按缩进 JSON。"""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)


def _marker(status: str, colors: ThemeModeColors) -> ft.Control:
    if status == "running":
        return ft.ProgressRing(
            width=16, height=16, stroke_width=2, color=ft.Colors.PRIMARY
        )
    if status == "error":
        return ft.Icon(
            ft.Icons.ERROR_ROUNDED,
            size=ICON_SIZE["lg"],
            color=colors.text("danger"),
        )
    if status == "pending":
        return ft.Icon(
            ft.Icons.TUNE_ROUNDED, size=ICON_SIZE["md"], color=_MUTED
        )
    return ft.Icon(
        ft.Icons.CHECK_CIRCLE_ROUNDED, size=ICON_SIZE["lg"], color=_MUTED
    )


def _mono(text: str, **kwargs: Any) -> ft.Text:
    return ft.Text(
        text,
        font_family=monospace_family(),
        font_family_fallback=monospace_font_fallback(),
        **kwargs,
    )


def _block(text: str, colors: ThemeModeColors, *, tone: str = "") -> ft.Container:
    """结果 / 错误块：浅色代码底，超过 _MAX_LINES 行时限高滚动。"""
    capped = text.count("\n") + 1 > _MAX_LINES
    return ft.Container(
        height=_MAX_LINES * _BLOCK_LINE + SPACE["4"] if capped else None,
        bgcolor=colors.wash(tone) if tone else ft.Colors.SURFACE_CONTAINER_LOW,
        border_radius=RADIUS["md"],
        padding=ft.Padding.symmetric(
            horizontal=SPACE["2"], vertical=SPACE["2"]
        ),
        content=ft.Column(
            spacing=0,
            tight=True,
            scroll=ft.ScrollMode.AUTO if capped else None,
            controls=[
                _mono(
                    text,
                    size=FONT_SIZE["small"],
                    color=colors.text(tone) if tone else ft.Colors.ON_SURFACE,
                    selectable=True,
                    style=ft.TextStyle(height=1.5),
                )
            ],
        ),
    )


def _input_view(value: Mapping[str, Any] | str, colors: ThemeModeColors) -> ft.Control:
    if not isinstance(value, Mapping):
        return _block(value, colors)
    rows: list[ft.Control] = []
    for key, item in value.items():
        rows.append(
            ft.Row(
                spacing=SPACE["1"],
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Container(
                        padding=ft.Padding.only(top=1),
                        content=_mono(
                            f"{key}:",
                            size=FONT_SIZE["caption"],
                            color=_MUTED,
                        ),
                    ),
                    ft.Container(
                        expand=True,
                        content=_mono(
                            _inline(item),
                            size=FONT_SIZE["small"],
                            color=ft.Colors.ON_SURFACE,
                            selectable=True,
                            style=ft.TextStyle(height=1.5),
                        ),
                    ),
                ],
            )
        )
    return ft.Column(
        spacing=SPACE["1"],
        tight=True,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=rows,
    )


def _section(label: str, control: ft.Control) -> ft.Column:
    return ft.Column(
        spacing=SPACE["1"],
        tight=True,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[
            ft.Text(
                label,
                size=FONT_SIZE["caption"],
                weight=FONT_WEIGHT["medium"],
                color=_MUTED,
            ),
            control,
        ],
    )


def _body(
    call: ToolCall, colors: ThemeModeColors, tr: Translator
) -> ft.Container:
    sections: list[ft.Control] = []
    if _has_input(call):
        sections.append(
            _section(tr("ui.ai.tool.input"), _input_view(call.input, colors))
        )
    if call.output is not None:
        sections.append(
            _section(
                tr("ui.ai.tool.output"), _block(_block_text(call.output), colors)
            )
        )
    if call.error:
        sections.append(
            _section(
                tr("ui.ai.tool.error"),
                _block(call.error, colors, tone="danger"),
            )
        )
    if call.call_id:
        sections.append(
            _mono(
                tr("ui.ai.tool.call_id", id=call.call_id),
                size=FONT_SIZE["caption"],
                color=_MUTED,
            )
        )
    return ft.Container(
        padding=ft.Padding.only(
            left=_INDENT, right=SPACE["2"], bottom=SPACE["2"]
        ),
        content=ft.Column(
            spacing=SPACE["3"],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=sections,
        ),
    )


def _header(
    call: ToolCall,
    *,
    open_now: bool,
    interactive: bool,
    hovered: bool,
    colors: ThemeModeColors,
    tr: Translator,
    on_click: Callable[[], None] | None,
    on_hover: Callable[[ft.Event[ft.Container]], None] | None,
) -> ft.Container:
    status = _status(call)
    meta = call.summary or tr(_STATUS_KEYS[status])

    controls: list[ft.Control] = [
        ft.Container(
            width=_MARKER_BOX,
            height=_MARKER_BOX,
            alignment=ft.Alignment.CENTER,
            content=_marker(status, colors),
        ),
        _mono(
            call.name,
            size=FONT_SIZE["small"],
            weight=FONT_WEIGHT["medium"],
            color=ft.Colors.ON_SURFACE,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
        ),
        ft.Container(
            expand=True,
            content=ft.Text(
                meta,
                size=FONT_SIZE["caption"],
                color=colors.text("danger") if status == "error" else _MUTED,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
        ),
    ]
    if interactive:
        controls.append(
            ft.Icon(
                ft.Icons.EXPAND_LESS_ROUNDED
                if open_now
                else ft.Icons.EXPAND_MORE_ROUNDED,
                size=ICON_SIZE["lg"],
                color=_MUTED,
            )
        )

    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=SPACE["2"], vertical=SPACE["2"]),
        border_radius=RADIUS["md"],
        bgcolor=state_layer("hover") if hovered else None,
        ink=interactive,
        animate=animate("state"),
        on_click=(lambda _e: on_click()) if on_click is not None else None,
        on_hover=on_hover,
        content=ft.Row(
            spacing=SPACE["2"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=controls,
        ),
    )


@ft.component
def Tool(
    call: ToolCall,
    *,
    default_open: bool = False,
    open: bool | None = None,
    on_toggle: Callable[[bool], None] | None = None,
    width: float | None = None,
) -> ft.Control:
    """AI 工具调用卡：折叠看状态与摘要，展开看参数、结果与错误。

    受控 / 非受控二选一：传 ``open`` 即受控（展开状态由应用持有，配合
    ``on_toggle``）；不传则组件自管，``default_open`` 只做初始值。

    Args:
        call: 这次调用的数据。
        default_open: 非受控时是否默认展开。
        open: 受控的展开状态；``None`` 时组件自管。
        on_toggle: 点击标题，收到点击后的展开状态。
        width: 卡片宽度；``None`` 跟随父容器。
    """
    override, set_override = ft.use_state(None)
    hovered, set_hovered = ft.use_state(False)
    tr = use_t()  # 订阅语言：状态摘要、分区标题与调用 ID 前缀跟着切
    colors = use_theme_colors()  # 订阅主题：语义红 / 错误淡底按当前 theme_mode 取色

    if open is not None:
        open_now = open
    elif override is not None:
        open_now = override
    else:
        open_now = _default_open(call, default_open)

    has_body = _has_body(call)
    interactive = has_body and (open is None or on_toggle is not None)

    def _toggle() -> None:
        target = not open_now
        if on_toggle is not None:
            on_toggle(target)
        if open is None:
            set_override(target)

    def _hover(event: ft.Event[ft.Container]) -> None:
        entering = truthy(getattr(event, "data", None))
        if entering != hovered:
            set_hovered(entering)

    blocks: list[ft.Control] = [
        _header(
            call,
            open_now=open_now,
            interactive=interactive,
            hovered=hovered,
            colors=colors,
            tr=tr,
            on_click=_toggle if interactive else None,
            on_hover=_hover if interactive else None,
        )
    ]
    if open_now and has_body:
        blocks.append(_body(call, colors, tr))

    return ft.Container(
        width=width,
        bgcolor=ft.Colors.SURFACE,
        border=ft.Border.all(1, _LINE),
        border_radius=RADIUS["xl"],
        padding=ft.Padding.all(SPACE["1"]),
        content=ft.Column(
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=blocks,
        ),
    )


# ---------------------------------------------------------------------------
# 文档演示
# ---------------------------------------------------------------------------
@ft.component
def _basic() -> ft.Control:
    return Tool(
        ToolCall(
            "search_web",
            "done",
            input={"query": "cs-ui 设计令牌", "max_results": 2},
            output={
                "results": [
                    {
                        "title": "设计令牌 · cs-ui",
                        "url": "https://example.com/docs/tokens",
                    },
                    {
                        "title": "五层配色模型",
                        "url": "https://example.com/docs/colors",
                    },
                ]
            },
            summary="2 条结果",
        ),
        default_open=True,
    )


@ft.component
def _states() -> ft.Control:
    return ft.Column(
        spacing=SPACE["2"],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[
            Tool(
                ToolCall(
                    "file_search",
                    "pending",
                    input={"pattern": "*.tsx", "directory": "/components"},
                )
            ),
            Tool(
                ToolCall(
                    "api_call",
                    "running",
                    input={"endpoint": "/api/users", "method": "GET"},
                )
            ),
            Tool(
                ToolCall(
                    "database_query",
                    "done",
                    input={"table": "users", "limit": 10},
                    output={"count": 42},
                )
            ),
            Tool(
                ToolCall(
                    "email_send",
                    "error",
                    input={"to": "user@example.com", "subject": "Welcome!"},
                    error="连接 SMTP 服务器失败：连接被拒绝（ECONNREFUSED）。",
                )
            ),
        ],
    )


_LIVE_INPUT = {"query": "杭州明天天气", "source": "weather.api"}
_LIVE_OUTPUT = {
    "city": "杭州",
    "date": "12-01",
    "weather": "多云",
    "temperature": "6~14°C",
}


@ft.component
def _live() -> ft.Control:
    phase, set_phase = ft.use_state(0)
    token = ft.use_ref(None)

    def _schedule() -> None:
        current = object()
        token.current = current

        async def tick() -> None:
            await asyncio.sleep(1.3 if phase < 2 else 2.6)
            if token.current is not current:
                return
            with contextlib.suppress(Exception):  # 页面切走后的计时直接作废
                set_phase((phase + 1) % 3)

        with contextlib.suppress(Exception):  # 纯文档环境里没有页面也能渲染
            ft.context.page.run_task(tick)

    ft.use_effect(_schedule, [phase])
    status = ("pending", "running", "done")[phase]
    return Tool(
        ToolCall(
            "weather_query",
            status,
            input=_LIVE_INPUT,
            output=_LIVE_OUTPUT if status == "done" else None,
            summary="" if status == "done" else "正在查询杭州天气…",
        ),
        default_open=True,
    )


@ft.component
def _in_chat() -> ft.Control:
    return ft.Column(
        spacing=SPACE["3"],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[
            ft.Row(
                alignment=ft.MainAxisAlignment.END,
                controls=[
                    ft.Container(
                        padding=ft.Padding.symmetric(
                            horizontal=SPACE["3"], vertical=SPACE["2"]
                        ),
                        border_radius=RADIUS["xl"],
                        bgcolor=ft.Colors.PRIMARY_CONTAINER,
                        content=ft.Text(
                            "查一下明天杭州的天气，然后提醒我带伞",
                            size=FONT_SIZE["body"],
                            color=ft.Colors.ON_PRIMARY_CONTAINER,
                        ),
                    )
                ],
            ),
            Tool(
                ToolCall(
                    "weather_query",
                    "done",
                    input=_LIVE_INPUT,
                    output=_LIVE_OUTPUT,
                    summary="多云 · 6~14°C",
                    call_id="call_a1",
                )
            ),
            Tool(
                ToolCall(
                    "create_reminder",
                    "running",
                    input={"time": "明天 08:00", "text": "带伞"},
                    summary="正在创建提醒…",
                    call_id="call_a2",
                )
            ),
            ft.Text(
                "明天杭州多云、6~14°C，没有降雨 —— 提醒照常创建，你出门前可以再确认一次。",
                size=FONT_SIZE["body"],
                color=ft.Colors.ON_SURFACE,
                style=ft.TextStyle(height=1.6),
            ),
        ],
    )


_BASIC_CODE = '''\
Tool(
    ToolCall(
        "search_web",
        "done",
        input={"query": "cs-ui 设计令牌", "max_results": 2},
        output={"results": [...]},
        summary="2 条结果",
    ),
    default_open=True,
)
'''


SPEC = Spec(
    name="Tool",
    summary="AI 工具调用卡：折叠看状态与摘要，展开看参数、结果与错误。",
    definition=(
        "模型调用工具时，用户需要知道它调了什么、带了什么参数、拿回了什么。"
        "Tool 把一次调用收成一张小卡片：折叠态只有状态标记与一行摘要，"
        "展开后按「参数 → 结果 → 错误」列出细节，失败默认展开。"
        "它让工具调用可读、可核对，而不是埋在正文里的一段黑话。"
    ),
    anatomy=[
        ("状态标记", "等待 / 执行中转圈 / 完成对勾 / 失败红叉，运行环是唯一强色。"),
        ("工具名与摘要", "等宽工具名 + 折叠态摘要；摘要留空时显示状态文案。"),
        ("展开箭头", "点击标题展开或收起参数与结果。"),
        ("参数区", "按「键 · 值」逐行列出调用参数，值可选中复制。"),
        ("结果区", "映射 / 列表格式化为 JSON 放在浅色代码块里，超 12 行限高滚动。"),
        ("错误区", "失败原因用语义红淡底展示，错误状态默认展开。"),
        ("调用 ID", "有值时以小字附在展开区末尾，便于对日志。"),
    ],
    when=[
        "AI 调用外部工具、API 或 MCP 服务，需要向用户展示调用过程",
        "用户要核对参数与返回值，或排查一次失败的调用",
        "对话里跟在回答旁、可折叠的工具调用记录",
    ],
    avoid=[
        "多步骤任务的过程日志：用 Tasks，它按阶段组织步骤与资源",
        "大段结果正文：用 Text / Markdown，不要把整篇内容塞进代码块",
        "固定表单与字段：用 TextField、Select 等输入控件",
    ],
    examples=[
        Example(
            "基础调用",
            _basic,
            hint="已完成调用展开的样子：参数逐行列出，结果格式化为 JSON；点标题可收起。",
            code=_BASIC_CODE,
        ),
        Example(
            "四种状态",
            _states,
            hint="等待、执行中、已完成、失败；失败默认展开并把原因亮出来。",
        ),
        Example(
            "实时推进",
            _live,
            hint="调用状态每 1.3 秒推进一步：等待 → 执行中 → 完成并给出结果，随后重播。",
        ),
        Example(
            "对话中的工具调用",
            _in_chat,
            hint="跟在用户消息后：完成的收起成一行摘要，执行中的转圈保持可见。",
        ),
    ],
    api=[
        Api("call", "ToolCall", "", "这次调用的数据：名称、状态、参数、结果与错误"),
        Api("default_open", "bool", "False", "非受控时是否默认展开"),
        Api("open", "bool | None", "None", "受控展开状态；None 时组件自管"),
        Api("on_toggle", "Callable[[bool], None] | None", "None", "点击标题，收到点击后的展开状态"),
        Api("width", "float | None", "None", "卡片宽度；None 跟随父容器"),
    ],
    notes=[
        tip(
            "失败调用默认展开，把 error 亮出来；运行中的转圈只在标题行，"
            "不要为了「有动效」把整张卡默认展开。"
        ),
        info(
            "output 为字符串时原样展示，映射 / 列表格式化为缩进 JSON；"
            "None 视为没有结果，不画结果区。参数值同样可选中复制。"
        ),
        warn(
            "状态由应用传入：流式更新时每次都构造新的 ToolCall，"
            "不要持有 frozen 对象再原地改字段，否则控件不会重绘。"
        ),
    ],
    tags=(
        "AI",
        "工具",
        "调用",
        "tool",
        "function",
        "mcp",
        "状态",
        "参数",
        "结果",
        "折叠",
    ),
)


if __name__ == "__main__":
    run(SPEC)
