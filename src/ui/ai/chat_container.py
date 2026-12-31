"""对话内容容器 (ChatContainer) —— AI 对话的滚动视口。

聊天界面里真正难的从来不是「气泡怎么画」，而是三条滚动规则：

1. **贴底**：新消息、正在流式增长的回复，视图都要停在末端；用户一旦上翻，
   跟随要立刻暂停 —— 否则用户正读历史，被新内容拽走。flet 的 ``auto_scroll``
   原生就是这个语义：新内容到达时贴底，用户离开底部时暂停，滚回底部再恢复。
2. **可回**：离开底部后，视口底部浮出一枚「回到最新」，点一下平滑回底并
   恢复跟随。它挂在 Stack 上，不占消息流的位置。
3. **限宽**：宽窗口把消息列居中限到 720px（``CONTENT_MAX["reading"]``），
   一行 60~75 字最好读；窄窗口自然收窄。

组件只负责这块「内容框架」，每条消息长什么样交给调用方：文本、Tool 卡、
Tasks 都能直接作为 children 放进来。

用法::

    ChatContainer(
        [
            ft.Row(alignment=ft.MainAxisAlignment.END, controls=[bubble]),
            ft.Text("你好，有什么可以帮你？"),
        ],
        height=420,
    )
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable, Sequence

import flet as ft

from ui.core.constants import StyleType
from ui.core.i18n import use_t
from ui.core.motion import animate, curve_of, duration_of
from ui.core.spec import Api, Example, Spec, info, run, tip, warn
from ui.input.button import Button
from ui.core.tokens import (
    CONTENT_MAX,
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    accent_soft,
    accent_text,
    elevation,
)

__all__ = ["ChatContainer"]

_MUTED = ft.Colors.ON_SURFACE_VARIANT
_LINE = ft.Colors.OUTLINE_VARIANT

#: 离末端这么近就算「在底部」：给阈值留一点余量，滚轮的最后一格不会
#: 卡在 1~2px 处让按钮闪一下又消失。
_BOTTOM_SLACK = 24


def _content(
    messages: Sequence[ft.Control],
    spacing: float,
    padding: float | ft.Padding,
    max_width: float | None,
) -> ft.Control:
    return ft.Container(
        max_width=max_width,
        padding=padding,
        content=ft.Column(
            spacing=spacing,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=list(messages),
        ),
    )


def _jump_button(
    visible: bool,
    label: str,
    on_click: Callable[[ft.Event[ft.Container]], None],
) -> ft.Container:
    """「回到最新」胶囊：离底时淡入并可点，贴底时透明且不吃点击。"""
    return ft.Container(
        opacity=1 if visible else 0,
        animate_opacity=animate("state"),
        border=ft.Border.all(1, _LINE),
        border_radius=RADIUS["full"],
        bgcolor=ft.Colors.SURFACE,
        shadow=elevation(2),
        padding=ft.Padding.symmetric(
            horizontal=SPACE["3"], vertical=SPACE["2"]
        ),
        ink=visible,
        on_click=on_click if visible else None,
        content=ft.Row(
            spacing=SPACE["1"],
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(
                    ft.Icons.ARROW_DOWNWARD_ROUNDED,
                    size=ICON_SIZE["md"],
                    color=_MUTED,
                ),
                ft.Text(
                    label,
                    size=FONT_SIZE["small"],
                    weight=FONT_WEIGHT["medium"],
                    color=ft.Colors.ON_SURFACE,
                ),
            ],
        ),
    )


@ft.component
def ChatContainer(
    messages: Sequence[ft.Control],
    *,
    height: float | None = None,
    spacing: float = SPACE["4"],
    padding: float | ft.Padding | None = None,
    max_width: float | None = CONTENT_MAX["reading"],
    auto_scroll: bool = True,
    show_scroll_button: bool = True,
) -> ft.Control:
    """AI 对话的滚动视口：贴底跟随、回到底部、居中限宽。

    Args:
        messages: 消息控件，按时间顺序排列；换新列表即触发重绘。
        height: 视口高度；``None`` 时撑满有界的父容器。
        padding: 视口内边距；``None`` 时为水平 / 垂直各 16。
        max_width: 消息列最大宽度并居中；``None`` 时铺满视口。
        auto_scroll: 是否贴底跟随（新内容到达时滚到末端）。
        show_scroll_button: 离开底部时是否浮出「回到最新」。
    """
    at_bottom, set_at_bottom = ft.use_state(True)
    scroll_ref = ft.use_ref(None)
    tr = use_t()  # 订阅语言：「回到最新」的胶囊文案跟着切

    def _measure(event: ft.OnScrollEvent) -> None:
        # 只认 END：滚轮一格、拖拽松手、惯性停下的那一帧才有稳定位置。
        # UPDATE 在自动贴底的动画里也会刷，跟着它切状态会让按钮闪。
        if event.event_type != ft.ScrollType.END:
            return
        near_end = event.max_scroll_extent - event.pixels <= _BOTTOM_SLACK
        if near_end != at_bottom:
            set_at_bottom(near_end)

    async def _to_latest(_event: ft.Event[ft.Container]) -> None:
        control = scroll_ref.current
        if control is None:
            return
        await control.scroll_to(
            offset=-1,
            duration=duration_of("move"),
            curve=curve_of("move"),
        )
        if not at_bottom:
            set_at_bottom(True)

    viewport = ft.Column(
        ref=scroll_ref,
        scroll=ft.ScrollMode.AUTO,
        auto_scroll=auto_scroll,
        # 默认 1s 缓动：挂载时从顶部慢慢滑下来，流式回复也一直「追」。
        # 对话要的是「永远已经到底」——贴底用 0，回底的平滑交给按钮。
        auto_scroll_animation=0,
        on_scroll=_measure if show_scroll_button else None,
        spacing=0,
        horizontal_alignment=(
            ft.CrossAxisAlignment.CENTER
            if max_width is not None
            else ft.CrossAxisAlignment.STRETCH
        ),
        controls=[
            _content(
                messages,
                spacing,
                padding
                if padding is not None
                else ft.Padding.symmetric(
                    horizontal=SPACE["4"], vertical=SPACE["4"]
                ),
                max_width,
            )
        ],
    )

    layers: list[ft.Control] = [viewport]
    if show_scroll_button:
        layers.append(
            ft.Container(
                left=0,
                right=0,
                bottom=SPACE["4"],
                alignment=ft.Alignment.CENTER,
                content=_jump_button(
                    not at_bottom,
                    tr("ui.ai.chat.jump_latest"),
                    _to_latest,
                ),
            )
        )

    return ft.Container(
        height=height,
        expand=height is None,
        content=ft.Stack(fit=ft.StackFit.EXPAND, controls=layers),
    )


# ---------------------------------------------------------------------------
# 文档演示
# ---------------------------------------------------------------------------
def _bubble(text: str) -> ft.Control:
    """用户消息：右对齐、主色淡底的气泡。"""
    return ft.Row(
        alignment=ft.MainAxisAlignment.END,
        controls=[
            ft.Container(
                max_width=460,
                padding=ft.Padding.symmetric(
                    horizontal=SPACE["3"], vertical=SPACE["2"]
                ),
                border_radius=RADIUS["xl"],
                bgcolor=ft.Colors.PRIMARY_CONTAINER,
                content=ft.Text(
                    text,
                    size=FONT_SIZE["body"],
                    color=ft.Colors.ON_PRIMARY_CONTAINER,
                    style=ft.TextStyle(height=1.55),
                ),
            )
        ],
    )


def _reply(text: str) -> ft.Control:
    """AI 回复：小头像 + 正文，左侧对齐。"""
    return ft.Row(
        spacing=SPACE["2"],
        vertical_alignment=ft.CrossAxisAlignment.START,
        controls=[
            ft.Container(
                width=26,
                height=26,
                border_radius=RADIUS["full"],
                bgcolor=accent_soft("primary"),
                alignment=ft.Alignment.CENTER,
                content=ft.Icon(
                    ft.Icons.AUTO_AWESOME_ROUNDED,
                    size=ICON_SIZE["sm"],
                    color=accent_text("primary"),
                ),
            ),
            ft.Container(
                expand=True,
                padding=ft.Padding.only(top=SPACE["1"]),
                content=ft.Text(
                    text,
                    size=FONT_SIZE["body"],
                    color=ft.Colors.ON_SURFACE,
                    style=ft.TextStyle(height=1.65),
                ),
            ),
        ],
    )


_INITIAL: tuple[ft.Control, ...] = (
    _bubble("帮我把这周的发布说明整理成一封邮件"),
    _reply(
        "已经整理好了：本周合并 12 个 PR，重点是列表滚动性能与两处配色修正。"
        "需要我按「变更 / 修复 / 风险」三段展开吗？"
    ),
    _bubble("按三段展开，语气正式一点"),
    _reply(
        "主题：本周发布说明（11-24 ~ 11-30）\n\n"
        "变更：列表滚动性能提升，长列表首屏更快；\n"
        "修复：修正深色主题下两处分隔线过亮；\n"
        "风险：滚动条样式在部分 Linux 发行版上仍是系统默认。"
    ),
)

_REPLIES: tuple[str, ...] = (
    "收到。需要我把它做成 .eml 附件，或者直接复制成纯文本？",
    "已经按你的要求调整：标题更短，正文保留三段结构。",
    "这一版发布说明还可以补一节「升级提示」，要加吗？",
)


@ft.component
def _basic() -> ft.Control:
    messages, set_messages = ft.use_state(list(_INITIAL))
    draft, set_draft = ft.use_state("")
    token = ft.use_ref(None)

    def _send(_event: ft.Event[Button] | None = None) -> None:
        text = draft.strip()
        if not text:
            return
        set_draft("")
        set_messages(lambda old: [*old, _bubble(text)])

        current = object()
        token.current = current

        async def reply() -> None:
            await asyncio.sleep(0.7)
            if token.current is not current:
                return
            with contextlib.suppress(Exception):  # 页面切走后计时作废
                set_messages(
                    lambda old: [
                        *old,
                        _reply(_REPLIES[(len(old) // 2) % len(_REPLIES)]),
                    ]
                )

        with contextlib.suppress(Exception):  # 纯文档环境里没有页面
            ft.context.page.run_task(reply)

    def _typed(event: ft.Event[ft.TextField]) -> None:
        set_draft(event.control.value or "")

    return ft.Column(
        spacing=SPACE["2"],
        controls=[
            ChatContainer(messages, height=280),
            ft.Row(
                spacing=SPACE["2"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.TextField(
                        value=draft,
                        hint_text="输入消息，回车发送",
                        dense=True,
                        expand=True,
                        on_change=_typed,
                        on_submit=_send,
                    ),
                    Button(
                        "发送",
                        style_type=StyleType.PRIMARY,
                        on_click=_send,
                        disabled=not draft.strip(),
                    ),
                ],
            ),
        ],
    )


_STREAM_TEXT = (
    "杭州明天多云，白天 6~14°C，降水概率 10%。"
    "早上风偏大，带一件外套就够了；如果骑车，注意背阴路段可能还湿着。"
)


@ft.component
def _stream() -> ft.Control:
    step, set_step = ft.use_state(len(_STREAM_TEXT))
    token = ft.use_ref(None)
    running = step < len(_STREAM_TEXT)

    def _replay(_event: ft.Event[Button]) -> None:
        set_step(0)
        current = object()
        token.current = current

        async def tick() -> None:
            i = 0
            while i < len(_STREAM_TEXT):
                await asyncio.sleep(0.05)
                if token.current is not current:
                    return
                i += 1
                try:
                    set_step(i)
                except Exception:  # noqa: BLE001 - 页面切走后计时作废
                    return

        with contextlib.suppress(Exception):  # 纯文档环境里没有页面
            ft.context.page.run_task(tick)

    messages = [
        _bubble("杭州明天什么天气？"),
        _reply(_STREAM_TEXT[:step] + ("▍" if running else "")),
    ]
    return ft.Column(
        spacing=SPACE["2"],
        controls=[
            ChatContainer(messages, height=230),
            ft.Row(
                spacing=SPACE["3"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    Button("重新演示", plain=True, on_click=_replay),
                    ft.Text(
                        "逐字增长时视图贴底；上翻会暂停跟随。",
                        size=FONT_SIZE["caption"],
                        color=_MUTED,
                    ),
                ],
            ),
        ],
    )


_LONG_QA: tuple[tuple[str, str], ...] = (
    ("导出按钮点了没反应", "先看网络面板：/api/export 有没有发出请求？"),
    ("列表里多了两条重复数据", "查一下分页游标，重复通常是 offset 与 cursor 混用。"),
    ("暗色主题下表格的线太亮", "分隔线不要再写固定灰色，换成 OUTLINE_VARIANT。"),
    ("切换页面后滚动位置丢了", "把滚动状态存在页面级，而不是组件内部。"),
    ("搜索框输入后不刷新结果", "确认 on_change 里拿到的是最新值，而不是闭包里的旧值。"),
    ("图片在窄屏被裁掉", "容器加 clip 的同时，图片用 BoxFit.CONTAIN。"),
    ("Tooltip 被面板挡住", "浮层要挂在页面级 Stack，而不是卡片的 Stack。"),
    ("长列表滚动卡顿", "ListView 默认按需构建；检查有没有在 item 里做重计算。"),
    ("切换主题后颜色没变", "颜色在渲染期取，不要模块加载时算成常量。"),
    ("输入框高度和按钮不齐", "统一用 CONTROL_HEIGHT，别各写一个字面量。"),
)


def _history() -> list[ft.Control]:
    rows: list[ft.Control] = []
    for question, answer in _LONG_QA:
        rows.append(_bubble(question))
        rows.append(_reply(answer))
    return rows


@ft.component
def _long() -> ft.Control:
    messages = ft.use_memo(_history, [])
    return ft.Column(
        spacing=SPACE["2"],
        controls=[
            ChatContainer(messages, height=300),
            ft.Text(
                "首次挂载即停在底部；往上翻出现「回到最新」，点一下平滑回底。",
                size=FONT_SIZE["caption"],
                color=_MUTED,
            ),
        ],
    )


_BASIC_CODE = '''\
messages, set_messages = use_state(initial_messages)

def send(e):
    set_messages(lambda old: [*old, bubble(draft)])   # 换新列表 → 重绘

ChatContainer(messages, height=280)'''
_LONG_CODE = '''\
ChatContainer(
    history,                     # 任意控件：Text、Tool、Tasks 都行
    height=300,                  # 或 height=None，撑满有界父容器
    max_width=720,               # 宽屏居中限宽；None 铺满
)'''

SPEC = Spec(
    name="ChatContainer",
    summary="AI 对话的滚动视口：贴底跟随、回到底部、居中限宽。",
    definition=(
        "ChatContainer 是对话内容的滚动框架，不定义消息长什么样。它把三件难做对的"
        "事收进一个控件：新内容到达时贴底、用户上翻时暂停跟随并可一键回底、宽窗口"
        "里消息列居中限宽。文本、工具调用卡、任务列表都能直接作为消息放进来。"
    ),
    anatomy=[
        ("视口", "高度由 height 或父容器决定，内容超出纵向滚动；不画底色与边框。"),
        ("消息列", "所有消息排成一列，垂直间距由 spacing 统一，不散落在每条消息里。"),
        ("限宽", "宽窗口把消息列居中限到 max_width（默认 720），窄窗口自然收窄。"),
        ("贴底跟随", "auto_scroll 让新消息与流式增长的正文停在末端；上翻暂停，回底恢复。"),
        ("回到最新", "离开底部时浮出胶囊按钮，点击平滑回底；贴在视口底部居中。"),
        ("内边距", "padding 给消息与视口边缘留白，默认水平 / 垂直各 16。"),
    ],
    when=[
        "AI 对话记录区，尤其是回复会逐字流式增长的场景",
        "用户需要自由回看历史，又随时能一键回到最新消息",
        "消息由多种控件拼装：文本、Tool 调用卡、Tasks 任务列表",
    ],
    avoid=[
        "单条消息的排版：ChatContainer 不管气泡样式，交给消息控件自己画",
        "一屏能看完的几行说明：直接 Column + Text，少一层滚动",
        "运行日志：用 LogContainer，它按行等宽着色并从顶部流",
        "多步骤任务的进度：用 Tasks，它按阶段组织步骤与状态",
    ],
    examples=[
        Example(
            "基础对话",
            _basic,
            hint="发送一条消息：视图贴在底部；往上翻再发，视图不会拽走，浮出「回到最新」。",
            code=_BASIC_CODE,
            height=380,
        ),
        Example(
            "流式回复",
            _stream,
            hint="点「重新演示」，回复逐字增长，视图始终贴底；中途上翻会暂停跟随。",
            height=330,
        ),
        Example(
            "长对话回看",
            _long,
            hint="挂载即停在底部；往上翻看历史，点「回到最新」平滑回底并恢复跟随。",
            code=_LONG_CODE,
            height=380,
        ),
    ],
    api=[
        Api("messages", "Sequence[Control]", "", "消息控件列表；换新列表触发重绘"),
        Api("height", "float | None", "None", "视口高度；None 时撑满有界父容器"),
        Api("spacing", "float", "16", "消息之间的垂直间距"),
        Api("padding", "float | Padding | None", "None", "视口内边距；None 为各 16"),
        Api("max_width", "float | None", "720", "消息列最大宽度并居中；None 铺满"),
        Api("auto_scroll", "bool", "True", "新内容到达时是否贴底跟随"),
        Api("show_scroll_button", "bool", "True", "离开底部时是否浮出「回到最新」"),
    ],
    notes=[
        tip(
            "视口必须有界：给 height，或把它放进有高度 / expand 的容器，"
            "否则滚动无从发生。height=None 时组件自身 expand。"
        ),
        info(
            "贴底用 auto_scroll 原生语义，不用自己算偏移：内容增长时自动贴底，"
            "用户上翻时 flet 会暂停跟随，滚回末端再恢复。「回到最新」调 "
            "scroll_to(offset=-1) 平滑回底。"
        ),
        warn(
            "判定「在不在底部」只信 on_scroll 的 END 事件（pixels 与 "
            "max_scroll_extent），阈值 24px；别在别处缓存滚动偏移 —— "
            "ScrollEvent 之外没有可靠的读取入口。"
        ),
        info(
            "auto_scroll_animation=0：挂载时瞬间到底、流式增长时紧跟；"
            "回底的平滑感由按钮那次 scroll_to（motion.move：200ms 强调曲线）提供。"
        ),
        warn(
            "消息列表不可原地改：append 后要 set_messages([*old, new]) 换新对象，"
            "否则组件收不到变化，视图与数据会脱节。"
        ),
    ],
    tags=(
        "AI",
        "对话",
        "聊天",
        "chat",
        "滚动",
        "贴底",
        "流式",
        "消息",
    ),
)


if __name__ == "__main__":
    run(SPEC)