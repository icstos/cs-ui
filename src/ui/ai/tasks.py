"""AI 任务列表 (Tasks) —— 把 Agent 的执行过程摊成一条可读的日志。

回答是一次性的，工作不是。搜索、读取、调用工具、生成 —— 每一步都值得被看见，
否则用户只能盯着一个转圈等结果。Tasks 把过程按「任务 → 步骤」组织：

1. **任务头**：状态标记 + 标题 + 步骤计数 + 展开箭头，整行可点。运行中的任务
   用 ``running_title`` 顶替标题（"正在写入…"），一眼看出此刻在做什么。
2. **步骤轨**：每个步骤一行，左侧状态点 / 运行环 / 对勾用 1px 竖线串成时间线；
   步骤接触过的文件以 chip 内联在文字后面，长名截断不换行。
3. **展开策略**：运行中与失败的任务默认展开，完成后自动收起 —— 日志在跑的时候
   是主角，跑完之后是历史。用户点过标题就覆盖默认值，直到该项被移除。

视觉上只有一处强色：运行中的环。失败用语义红，其余全部中性 —— 用户扫一眼就能
定位「正在发生什么」和「哪里出了问题」，而不是被一排彩色图标淹没。

``Tasks`` 是 ``@ft.component`` 函数组件：展开状态用 ``use_state`` 自管，控件树
只在数据变化时整体重建，不在组件里做任何 ``control.update()``。

用法::

    Tasks(
        [
            TaskItem(
                "scan",
                "搜索项目文件",
                status="done",
                steps=[TaskStep("扫描 52 个文件")],
            ),
            TaskItem(
                "write",
                "撰写摘要",
                status="running",
                running_title="正在撰写摘要…",
            ),
        ],
        title="执行日志",
    )
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import flet as ft

from ui.core.events import truthy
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
from ui.feedback.progress_bar import ProgressBar

__all__ = ["TaskChip", "TaskItem", "TaskStep", "Tasks"]

_MUTED = ft.Colors.ON_SURFACE_VARIANT
_LINE = ft.Colors.OUTLINE_VARIANT

#: 任务级状态。未知值按 ``done`` 处理 —— 状态错一次的代价远小于让整块日志消失。
_TASK_STATUSES = frozenset({"queued", "running", "done", "error", "cancelled"})
#: 步骤级状态。
_STEP_STATUSES = frozenset({"pending", "running", "done", "error"})

#: 任务头与步骤标记的槽宽：两者共用整数，标题与内容才对得上。
_MARKER_BOX = 18
#: 步骤轨的竖线所在的列宽。
_RAIL = ICON_SIZE["md"]
#: 步骤体相对卡片的缩进 = 头部内边距 + 标记槽 + 间距。
_INDENT = SPACE["2"] + _MARKER_BOX + SPACE["2"]


@dataclass(frozen=True, slots=True)
class TaskChip:
    """步骤触碰到的文件 / 资源，内联在步骤文字后。

    Args:
        label: 展示名，过长时省略号截断。
        icon: 文件类型图标，默认文档。
    """

    label: str
    icon: ft.IconData = ft.Icons.DESCRIPTION_OUTLINED


@dataclass(frozen=True, slots=True)
class TaskStep:
    """任务里的一个步骤。

    Args:
        label: 这一步做了什么（"读取"、"扫描 52 个文件"）。
        status: ``pending`` / ``running`` / ``done`` / ``error``，默认已完成。
        chips: 这一步接触到的资源，排在 label 后。
    """

    label: str
    status: str = "done"
    chips: Sequence[TaskChip] = ()


@dataclass(frozen=True, slots=True)
class TaskItem:
    """一个任务。

    Args:
        id: 稳定标识，展开状态靠它定位。
        title: 任务名。
        status: ``queued`` / ``running`` / ``done`` / ``error`` / ``cancelled``。
        steps: 执行步骤；为空时任务不可展开。
        running_title: 运行中顶替 ``title`` 的文案（"正在搜索…"）。
        meta: 标题右侧的摘要（耗时、环境…）；留空时自动显示步骤计数。
        detail: 展开后显示在步骤下方的补充说明，失败原因写这里。
    """

    id: str
    title: str
    status: str = "done"
    steps: Sequence[TaskStep] = ()
    running_title: str = ""
    meta: str = ""
    detail: str = ""


def _task_status(task: TaskItem) -> str:
    return task.status if task.status in _TASK_STATUSES else "done"


def _step_status(step: TaskStep) -> str:
    return step.status if step.status in _STEP_STATUSES else "done"


def _has_body(task: TaskItem) -> bool:
    return bool(task.steps) or bool(task.detail)


def _default_open(task: TaskItem, running: bool, errors: bool) -> bool:
    status = _task_status(task)
    return (status == "running" and running) or (status == "error" and errors)


def _task_marker(status: str, colors: ThemeModeColors) -> ft.Control:
    """任务头左侧的状态标记：运行环是整块日志唯一的主色，失败用当前档语义红。"""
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
    if status == "cancelled":
        return ft.Icon(
            ft.Icons.REMOVE_CIRCLE_OUTLINED, size=ICON_SIZE["lg"], color=_MUTED
        )
    if status == "queued":
        return ft.Icon(
            ft.Icons.RADIO_BUTTON_UNCHECKED,
            size=ICON_SIZE["md"],
            color=_MUTED,
        )
    return ft.Icon(
        ft.Icons.CHECK_CIRCLE_ROUNDED, size=ICON_SIZE["lg"], color=_MUTED
    )


def _step_marker(status: str, colors: ThemeModeColors) -> ft.Control:
    if status == "running":
        return ft.ProgressRing(width=12, height=12, stroke_width=1.8, color=ft.Colors.PRIMARY)
    if status == "error":
        return ft.Icon(
            ft.Icons.ERROR_ROUNDED,
            size=ICON_SIZE["sm"],
            color=colors.text("danger"),
        )
    if status == "pending":
        return ft.Container(
            width=7,
            height=7,
            border_radius=RADIUS["full"],
            border=ft.Border.all(1, ft.Colors.OUTLINE),
        )
    return ft.Icon(ft.Icons.CHECK_ROUNDED, size=ICON_SIZE["sm"], color=_MUTED)


def _chip(chip: TaskChip) -> ft.Container:
    return ft.Container(
        height=20,
        padding=ft.Padding.symmetric(horizontal=SPACE["1"]),
        border_radius=RADIUS["sm"],
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        content=ft.Row(
            spacing=SPACE["1"],
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(chip.icon, size=ICON_SIZE["xs"], color=_MUTED),
                ft.Container(
                    max_width=160,
                    content=ft.Text(
                        chip.label,
                        size=FONT_SIZE["caption"],
                        color=_MUTED,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                ),
            ],
        ),
    )


def _step_row(step: TaskStep, last: bool, colors: ThemeModeColors) -> ft.Row:
    status = _step_status(step)
    if status == "error":
        label_color: ft.ColorValue = colors.text("danger")
    elif status == "running":
        label_color = ft.Colors.ON_SURFACE
    else:
        label_color = _MUTED

    rail: list[ft.Control] = [
        ft.Container(
            height=_MARKER_BOX,
            alignment=ft.Alignment.CENTER,
            content=_step_marker(status, colors),
        )
    ]
    if not last:
        rail.append(ft.Container(expand=True, width=1, bgcolor=_LINE))

    line = [
        ft.Text(
            step.label,
            size=FONT_SIZE["small"],
            color=label_color,
            weight=FONT_WEIGHT["medium"] if status == "running" else None,
            style=ft.TextStyle(height=1.5),
        ),
        *[_chip(item) for item in step.chips],
    ]

    return ft.Row(
        spacing=SPACE["2"],
        # intrinsic_height + STRETCH：轴的展开容器固有高度是 0，
        # 先按文字量出整行高度，竖线才能拉满这一行。
        intrinsic_height=True,
        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[
            ft.Column(
                width=_RAIL,
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=rail,
            ),
            ft.Container(
                expand=True,
                padding=ft.Padding.only(bottom=0 if last else SPACE["2"]),
                content=ft.Row(
                    spacing=SPACE["1"],
                    run_spacing=SPACE["1"],
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=line,
                ),
            ),
        ],
    )


def _task_body(task: TaskItem, colors: ThemeModeColors) -> ft.Container:
    status = _task_status(task)
    rows: list[ft.Control] = [
        _step_row(step, index == len(task.steps) - 1, colors)
        for index, step in enumerate(task.steps)
    ]
    if task.detail:
        rows.append(
            ft.Container(
                padding=ft.Padding.only(left=_RAIL + SPACE["2"], top=SPACE["2"]),
                content=ft.Text(
                    task.detail,
                    size=FONT_SIZE["small"],
                    color=(
                        colors.text("danger") if status == "error" else _MUTED
                    ),
                    style=ft.TextStyle(height=1.5),
                ),
            )
        )
    return ft.Container(
        padding=ft.Padding.only(
            left=_INDENT, right=SPACE["2"], bottom=SPACE["2"]
        ),
        content=ft.Column(
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=rows,
        ),
    )


def _task_header(
    task: TaskItem,
    *,
    open_now: bool,
    interactive: bool,
    hovered: bool,
    colors: ThemeModeColors,
    on_click: Callable[[], None] | None,
    on_hover: Callable[[ft.Event[ft.Container]], None] | None,
) -> ft.Container:
    status = _task_status(task)
    title = (
        task.running_title
        if status == "running" and task.running_title
        else task.title
    )
    title_color = _MUTED if status in ("queued", "cancelled") else ft.Colors.ON_SURFACE
    done = sum(1 for step in task.steps if _step_status(step) == "done")
    meta = task.meta or (f"{done}/{len(task.steps)}" if task.steps else "")

    controls: list[ft.Control] = [
        ft.Container(
            width=_MARKER_BOX,
            height=_MARKER_BOX,
            alignment=ft.Alignment.CENTER,
            content=_task_marker(status, colors),
        ),
        ft.Container(
            expand=True,
            content=ft.Text(
                title,
                size=FONT_SIZE["body"],
                weight=FONT_WEIGHT["medium"],
                color=title_color,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
        ),
    ]
    if meta:
        controls.append(
            ft.Text(meta, size=FONT_SIZE["caption"], color=_MUTED)
        )
    if interactive:
        controls.append(
            ft.Icon(
                ft.Icons.EXPAND_LESS_ROUNDED if open_now else ft.Icons.EXPAND_MORE_ROUNDED,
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


def _overall(
    title: str, tasks: Sequence[TaskItem], tr: Translator
) -> list[ft.Control]:
    done = sum(1 for task in tasks if _task_status(task) == "done")
    total = len(tasks)
    head = ft.Container(
        padding=ft.Padding.only(
            left=SPACE["2"], right=SPACE["2"], top=SPACE["3"], bottom=SPACE["2"]
        ),
        content=ft.Row(
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text(
                    title,
                    size=FONT_SIZE["body"],
                    weight=FONT_WEIGHT["semibold"],
                    color=ft.Colors.ON_SURFACE,
                ),
                ft.Container(expand=True),
                ft.Text(
                    tr("ui.ai.tasks.progress", done=done, total=total),
                    size=FONT_SIZE["caption"],
                    color=_MUTED,
                ),
            ],
        ),
    )
    if not tasks:
        return [head]
    return [
        head,
        ft.Container(
            padding=ft.Padding.only(
                left=SPACE["2"], right=SPACE["2"], bottom=SPACE["2"]
            ),
            content=ProgressBar(
                # 复用框架 ProgressBar：轨道自动取主色 15% 透明度，深浅主题一致。
                progress=done / total,
                bar_height=2,
                border_radius=RADIUS["full"],
                color=ft.Colors.PRIMARY,
            ),
        ),
    ]


@ft.component
def Tasks(
    tasks: Sequence[TaskItem],
    *,
    title: str = "",
    expanded: Sequence[str] | None = None,
    on_toggle: Callable[[str, bool], None] | None = None,
    auto_expand_running: bool = True,
    auto_expand_errors: bool = True,
    empty: str = "",
    width: float | None = None,
) -> ft.Control:
    """AI 执行日志：任务逐条展开步骤，运行中自动展开、完成后自动收起。

    受控 / 非受控二选一：传 ``expanded`` 即受控（展开集合由应用持有，配合
    ``on_toggle``）；不传则组件内部自管，运行中与失败的任务默认展开。

    Args:
        tasks: 任务列表，顺序即展示顺序。
        title: 卡片标题；有值才显示头部与 2px 总进度条。
        expanded: 受控的展开任务 id；``None`` 时组件自管。
        on_toggle: 点击任务头，收到 ``(id, 是否展开)``。
        auto_expand_running: 运行中的任务默认展开。
        auto_expand_errors: 失败的任务默认展开，把 ``detail`` 亮出来。
        empty: 列表为空时的占位文案；留空用当前语言的默认文案。
        width: 卡片宽度；``None`` 跟随父容器。
    """
    overrides, set_overrides = ft.use_state(lambda: {})
    hovered, set_hovered = ft.use_state("")
    tr = use_t()  # 订阅语言：完成计数与空态占位跟着切
    colors = use_theme_colors()  # 订阅主题：语义红等按当前 theme_mode 取色

    blocks: list[ft.Control] = []
    if title:
        blocks.extend(_overall(title, tasks, tr))

    if not tasks:
        blocks.append(
            ft.Container(
                padding=ft.Padding.only(
                    left=SPACE["2"], right=SPACE["2"], top=SPACE["1"], bottom=SPACE["3"]
                ),
                content=ft.Text(
                    empty or tr("ui.ai.tasks.empty"),
                    size=FONT_SIZE["small"],
                    color=_MUTED,
                ),
            )
        )

    for index, task in enumerate(tasks):
        if index:
            blocks.append(
                ft.Container(
                    height=1,
                    bgcolor=_LINE,
                    margin=ft.Padding.symmetric(horizontal=SPACE["2"]),
                )
            )

        has_body = _has_body(task)
        if expanded is not None:
            open_now = task.id in expanded
        else:
            open_now = overrides.get(
                task.id,
                _default_open(task, auto_expand_running, auto_expand_errors),
            )
        interactive = has_body and (expanded is None or on_toggle is not None)

        def _toggle(task_id: str = task.id, now: bool = open_now) -> None:
            if on_toggle is not None:
                on_toggle(task_id, not now)
            else:
                set_overrides({**overrides, task_id: not now})

        def _hover(
            event: ft.Event[ft.Container], task_id: str = task.id
        ) -> None:
            entering = truthy(getattr(event, "data", None))
            if entering:
                if hovered != task_id:
                    set_hovered(task_id)
            elif hovered == task_id:
                set_hovered("")

        blocks.append(
            _task_header(
                task,
                open_now=open_now,
                interactive=interactive,
                hovered=hovered == task.id,
                colors=colors,
                on_click=_toggle if interactive else None,
                on_hover=_hover if interactive else None,
            )
        )
        if open_now and has_body:
            blocks.append(_task_body(task, colors))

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
_CODE_ICON = ft.Icons.CODE


@ft.component
def _basic() -> ft.Control:
    return Tasks(
        [
            TaskItem(
                "scan",
                "搜索项目文件",
                status="done",
                meta="1.4s",
                steps=[
                    TaskStep("搜索 “app/page.tsx、components 目录”"),
                    TaskStep(
                        "读取",
                        chips=[
                            TaskChip("page.tsx", _CODE_ICON),
                            TaskChip("layout.tsx", _CODE_ICON),
                        ],
                    ),
                    TaskStep("扫描 52 个文件"),
                    TaskStep("读取", chips=[TaskChip("layout.tsx", _CODE_ICON)]),
                ],
            ),
            TaskItem(
                "write",
                "撰写变更摘要",
                status="running",
                running_title="正在撰写变更摘要…",
                steps=[
                    TaskStep("汇总 3 个模块的改动"),
                    TaskStep("生成摘要", status="running"),
                ],
            ),
            TaskItem("test", "运行回归测试", status="queued"),
        ],
        title="执行日志",
    )


_STREAM = (
    (
        "scan",
        "搜索项目文件",
        "正在搜索项目文件…",
        (
            ("搜索 “app/page.tsx、components 目录”", ()),
            (
                "读取",
                (
                    TaskChip("page.tsx", _CODE_ICON),
                    TaskChip("layout.tsx", _CODE_ICON),
                ),
            ),
            ("扫描 52 个文件", ()),
        ),
    ),
    (
        "write",
        "撰写变更摘要",
        "正在撰写变更摘要…",
        (("汇总 3 个模块的改动", ()), ("生成摘要", ())),
    ),
)

_TOTAL_STEPS = sum(len(item[3]) for item in _STREAM)


def _stream_task(index: int, seen: int) -> TaskItem:
    task_id, title, running_title, steps = _STREAM[index]
    start = sum(len(item[3]) for item in _STREAM[:index])
    items: list[TaskStep] = []
    for offset, (label, chips) in enumerate(steps):
        position = start + offset
        if position < seen:
            status = "done"
        elif position == seen:
            status = "running"
        else:
            status = "pending"
        items.append(TaskStep(label, status=status, chips=chips))
    if seen >= start + len(steps):
        task_status = "done"
    elif seen >= start:
        task_status = "running"
    else:
        task_status = "queued"
    return TaskItem(
        task_id,
        title,
        status=task_status,
        running_title=running_title,
        steps=items,
    )


@ft.component
def _streaming() -> ft.Control:
    seen, set_seen = ft.use_state(0)
    revision, set_revision = ft.use_state(0)
    token = ft.use_ref(None)

    def _schedule() -> None:
        current = object()
        token.current = current

        async def tick() -> None:
            await asyncio.sleep(0.9 if seen < _TOTAL_STEPS else 2.4)
            if token.current is not current:
                return
            with contextlib.suppress(Exception):  # 页面切走后的计时直接作废
                if seen < _TOTAL_STEPS:
                    set_seen(seen + 1)
                else:
                    set_seen(0)
                    set_revision(revision + 1)

        with contextlib.suppress(Exception):  # 纯文档环境里没有页面也能渲染
            ft.context.page.run_task(tick)

    ft.use_effect(_schedule, [seen, revision])
    return Tasks(
        (_stream_task(0, seen), _stream_task(1, seen)),
        title="执行日志（实时）",
    )


@ft.component
def _failures() -> ft.Control:
    return Tasks(
        [
            TaskItem(
                "deploy",
                "部署到生产环境",
                status="error",
                meta="已回滚",
                steps=[
                    TaskStep("安装依赖"),
                    TaskStep("构建产物"),
                    TaskStep("推送镜像", status="error"),
                ],
                detail="构建失败：依赖 lockfile 冲突，已回滚到上一个版本。",
            ),
            TaskItem(
                "clean",
                "清理旧构建产物",
                status="cancelled",
                meta="已取消",
                steps=[TaskStep("列出 12 个旧产物")],
            ),
        ],
        title="发布任务",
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
                            "帮我把首页的加载速度优化一下",
                            size=FONT_SIZE["body"],
                            color=ft.Colors.ON_PRIMARY_CONTAINER,
                        ),
                    )
                ],
            ),
            Tasks(
                [
                    TaskItem(
                        "audit",
                        "分析首页性能",
                        status="done",
                        steps=[
                            TaskStep("读取", chips=[TaskChip("page.tsx", _CODE_ICON)]),
                            TaskStep("发现 3 处阻塞渲染的请求"),
                        ],
                    ),
                    TaskItem(
                        "optimize",
                        "优化首屏加载",
                        status="running",
                        running_title="正在拆分非关键请求…",
                        steps=[
                            TaskStep("首屏图片改为懒加载"),
                            TaskStep("合并重复请求", status="running"),
                        ],
                    ),
                ],
                title="执行日志",
            ),
            ft.Text(
                "已完成 2 项优化，正在处理最后一项；汇总报告会在任务结束后给出。",
                size=FONT_SIZE["body"],
                color=ft.Colors.ON_SURFACE,
                style=ft.TextStyle(height=1.6),
            ),
        ],
    )


_BASIC_CODE = '''\
Tasks(
    [
        TaskItem("scan", "搜索项目文件", status="done", steps=[...]),
        TaskItem(
            "write",
            "撰写摘要",
            status="running",
            running_title="正在撰写摘要…",
            steps=[
                TaskStep("梳理关键模块"),
                TaskStep("生成回答", status="running"),
            ],
        ),
        TaskItem("test", "运行回归测试", status="queued"),
    ],
    title="执行日志",
)
'''


SPEC = Spec(
    name="Tasks",
    summary="AI 执行日志：任务逐条展开步骤与资源，运行中自动展开、完成后自动收起。",
    definition=(
        "Agent 的工作不是一次回答，而是一串动作：搜索、读取、调用工具、生成。"
        "Tasks 把这段过程按「任务 → 步骤」摆成一条可读的日志：运行中的任务自动展开、"
        "标题实时切换，完成的自动收起，失败的原位展开并给出原因。用户扫一眼就知道"
        "AI 现在在做什么、做到哪一步、哪里出了问题，而不用从一段长文本里找。"
    ),
    anatomy=[
        ("整体头（可选）", "标题 + 完成计数 + 2px 总进度条，只在传 title 时出现。"),
        ("任务头", "状态标记 + 标题（运行中换成 running_title）+ 步骤计数 + 展开箭头，整行可点。"),
        ("步骤轨", "状态点 / 运行环 / 对勾，用 1px 竖线串成时间线。"),
        ("资源 chip", "步骤文字后内联的文件名 chip，长名截断不换行。"),
        ("失败说明", "失败任务展开后在步骤下方给出原因，语义红只用于这里和技术状态。"),
    ],
    when=[
        "展示 AI / Agent 的工具调用与执行过程",
        "长任务拆成多步，需要逐步推进的可见性",
        "聊天里跟在用户消息后、回答之前的执行日志",
    ],
    avoid=[
        "静态待办 / 任务管理：用 Checkbox、ListTile 或 Table，它们支持勾选与编辑",
        "流程总览（阶段条）：用 Step，它表达固定阶段而不是流式日志",
        "单纯的大段输出：用 Text / Markdown，不要把每行都包成任务",
    ],
    examples=[
        Example(
            "基础执行日志",
            _basic,
            hint="已完成、运行中、排队三种状态；点任务头可展开收起，运行中的默认展开。",
            code=_BASIC_CODE,
        ),
        Example(
            "实时推进",
            _streaming,
            hint="每 0.9 秒落一步：运行中的任务自动展开，完成后自动收起，跑完 2.4 秒后重播。",
        ),
        Example(
            "失败与取消",
            _failures,
            hint="失败任务默认展开并给出 detail；取消的任务收成一行，仍可点开查看步骤。",
        ),
        Example(
            "对话中的任务日志",
            _in_chat,
            hint="跟在用户消息后、回答之前：完成的任务收起，运行中的保持展开。",
        ),
    ],
    api=[
        Api("tasks", "Sequence[TaskItem]", "", "任务列表，顺序即展示顺序"),
        Api("title", "str", "''", "卡片标题；有值才显示头部与总进度"),
        Api("expanded", "Sequence[str] | None", "None", "受控展开的任务 id；None 时组件自管"),
        Api("on_toggle", "Callable[[str, bool], None] | None", "None", "点击任务头，收到 id 与是否展开"),
        Api("auto_expand_running", "bool", "True", "运行中的任务默认展开"),
        Api("auto_expand_errors", "bool", "True", "失败的任务默认展开"),
        Api("empty", "str", "''", "空列表占位文案；留空用当前语言默认"),
        Api("width", "float | None", "None", "卡片宽度；None 跟随父容器"),
    ],
    notes=[
        tip(
            "运行中的任务默认展开，完成后如果用户没点过标题会自动收起；"
            "手动点开或收起会覆盖默认值，直到该项从列表里移除。"
        ),
        info(
            "任务状态与步骤状态分开传：任务头说「整体到哪了」，步骤说「这一步到哪了」。"
            "步骤里出现 error 不会自动把任务标成失败，由应用统一决定。"
        ),
        warn(
            "流式更新时每次都传完整的 tasks 列表，不要持有 TaskItem 再原地改字段 ——"
            " frozen dataclass 防的就是「数据变了但控件没重绘」。"
        ),
    ],
    tags=(
        "AI",
        "任务",
        "日志",
        "执行",
        "流式",
        "agent",
        "task",
        "streaming",
        "步骤",
        "工具调用",
    ),
)


if __name__ == "__main__":
    run(SPEC)
