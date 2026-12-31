"""AI 提问卡 (Questionnaire) —— Agent 动手前，先把意图问清楚。

好的 Agent 不靠猜。范围、风格、优先级，这些只有用户知道；与其先做一版再
返工，不如先递一张卡片把问题问完。Questionnaire 把这件事压进一张卡里：

1. **一题一步**：题干在顶部，选项是整行可点的边框卡。多选行首是复选框，
   单选行首换成数字键 —— 点选后 0.18 秒自动进入下一题，选择被看见。
2. **其他行**：需要自由文本的题目在选项后追加一行输入框，输入即视作选中，
   Enter 提交；多选下可以和其他选项并存，单选下与选项互斥。
3. **页脚导航**：左侧上一步，右侧可点击的步骤胶囊与「下一步 / 完成」。
   胶囊能直接跳到任意一题，来回切换时答案完好保留。

``Questionnaire`` 是 ``@ft.component`` 函数组件：题号、答案、悬停与聚焦态用
``use_state`` 自管；传入 ``step`` / ``answers`` 与对应回调则切换为受控。
完整答案在最后一题点「完成」时一次交给 ``on_complete``，卡片留在原地由父级
决定换成回复还是收起。

用法::

    Questionnaire(
        [
            Question(
                "scope",
                "这次改动要覆盖哪些范围？",
                options=[
                    QuestionOption("layout", "页面布局", "栅格、间距与对齐"),
                    QuestionOption("tokens", "设计令牌", "颜色、字重与圆角"),
                ],
                other="补充其他范围",
            ),
            Question(
                "priority",
                "先做哪一项？",
                select="single",
                options=[
                    QuestionOption("layout", "页面布局"),
                    QuestionOption("tokens", "设计令牌"),
                ],
            ),
        ],
        on_complete=submit_plan,
    )
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import flet as ft

from ui.core.events import truthy
from ui.core.i18n import use_t
from ui.core.spec import Api, Example, Spec, info, run, tip, warn
from ui.core.tokens import (
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    accent_on,
    accent_soft,
    disabled_layer,
    selected_layer,
    state_layer,
)

__all__ = ["Question", "QuestionAnswer", "QuestionOption", "Questionnaire"]

_MUTED = ft.Colors.ON_SURFACE_VARIANT
_LINE = ft.Colors.OUTLINE_VARIANT

#: 选择模式；未知值按多选处理，问卷不该因为一个拼写错误打不开。
_SELECTS = frozenset({"multiple", "single"})
#: 行首指示器的槽宽：复选框与数字键共用，两行文字才对得齐。
_KEY_BOX = 18


@dataclass(frozen=True, slots=True)
class QuestionOption:
    """一个可选回答。

    Args:
        value: 稳定值，答案里保存的就是它。
        label: 主文案。
        description: 副行说明，可选。
    """

    value: str
    label: str
    description: str = ""


@dataclass(frozen=True, slots=True)
class Question:
    """问卷里的一题。

    Args:
        id: 稳定标识，答案以它为键。
        prompt: 题干。
        options: 选项，顺序即展示顺序。
        select: ``multiple`` / ``single``；留空跟随卡片默认。
        other: 非空时在选项后显示自由文本行，值作为输入框占位文案。
        step_label: 底部步骤胶囊的文案，默认「第 n 步」。
    """

    id: str
    prompt: str
    options: Sequence[QuestionOption] = ()
    select: str = ""
    other: str = ""
    step_label: str = ""


@dataclass(frozen=True, slots=True)
class QuestionAnswer:
    """一题的答案。

    Args:
        values: 选中的选项值；多选可多个，按选项顺序输出。
        other: 自由文本行的内容，空白视作未填。
    """

    values: tuple[str, ...] = ()
    other: str = ""


_EMPTY = QuestionAnswer()


def _mode(question: Question, default: str) -> str:
    choice = question.select or default
    return choice if choice in _SELECTS else "multiple"


def _ordered(question: Question, values: Sequence[str]) -> tuple[str, ...]:
    """按选项顺序排列答案，未知值保序追加 —— 输出稳定，消费方可直接比较。"""
    known = {option.value for option in question.options}
    head = [option.value for option in question.options if option.value in values]
    tail = [value for value in values if value not in known]
    return tuple(head + tail)


def _check_box(selected: bool) -> ft.Container:
    return ft.Container(
        width=_KEY_BOX,
        height=_KEY_BOX,
        border_radius=RADIUS["sm"],
        border=ft.Border.all(1, ft.Colors.PRIMARY if selected else _LINE),
        bgcolor=ft.Colors.PRIMARY if selected else None,
        alignment=ft.Alignment.CENTER,
        content=(
            ft.Icon(
                ft.Icons.CHECK_ROUNDED,
                size=ICON_SIZE["xs"],
                color=ft.Colors.ON_PRIMARY,
            )
            if selected
            else None
        ),
    )


def _number_key(index: int, selected: bool) -> ft.Container:
    return ft.Container(
        width=_KEY_BOX,
        height=_KEY_BOX,
        border_radius=RADIUS["sm"],
        border=ft.Border.all(1, ft.Colors.PRIMARY if selected else _LINE),
        bgcolor=ft.Colors.PRIMARY if selected else None,
        alignment=ft.Alignment.CENTER,
        content=ft.Text(
            str(index),
            size=FONT_SIZE["caption"],
            weight=(
                FONT_WEIGHT["semibold"] if selected else FONT_WEIGHT["medium"]
            ),
            color=ft.Colors.ON_PRIMARY if selected else _MUTED,
        ),
    )


def _row(
    indicator: ft.Control,
    label: str,
    description: str,
    *,
    selected: bool,
    hovered: bool,
    on_click: Callable[[ft.Event[ft.Container]], None],
    on_hover: Callable[[ft.Event[ft.Container]], None],
) -> ft.Container:
    text: list[ft.Control] = [
        ft.Text(
            label,
            size=FONT_SIZE["body"],
            weight=FONT_WEIGHT["medium"],
            color=ft.Colors.ON_SURFACE,
            style=ft.TextStyle(height=1.4),
        )
    ]
    if description:
        text.append(
            ft.Text(
                description,
                size=FONT_SIZE["small"],
                color=_MUTED,
                style=ft.TextStyle(height=1.45),
            )
        )
    if selected:
        bgcolor: ft.ColorValue = selected_layer("subtle")
    elif hovered:
        bgcolor = state_layer("hover")
    else:
        bgcolor = None
    return ft.Container(
        padding=ft.Padding.symmetric(
            horizontal=SPACE["3"], vertical=SPACE["2"]
        ),
        border_radius=RADIUS["md"],
        border=ft.Border.all(1, ft.Colors.PRIMARY if selected else _LINE),
        bgcolor=bgcolor,
        ink=True,
        on_click=on_click,
        on_hover=on_hover,
        content=ft.Row(
            spacing=SPACE["2"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                indicator,
                ft.Column(
                    spacing=0,
                    tight=True,
                    expand=True,
                    controls=text,
                ),
            ],
        ),
    )


def _other_row(
    question: Question,
    mode: str,
    key_index: int,
    value: str,
    *,
    focused: bool,
    hovered: bool,
    label: str,
    on_change: Callable[[ft.Event[ft.TextField]], None],
    on_submit: Callable[[ft.Event[ft.TextField]], None],
    on_focus: Callable[[ft.Event[ft.TextField]], None],
    on_blur: Callable[[ft.Event[ft.TextField]], None],
    on_hover: Callable[[ft.Event[ft.Container]], None],
) -> ft.Container:
    active = bool(value.strip())
    if active:
        bgcolor: ft.ColorValue = selected_layer("subtle")
    elif hovered:
        bgcolor = state_layer("hover")
    else:
        bgcolor = None
    return ft.Container(
        padding=ft.Padding.symmetric(
            horizontal=SPACE["3"], vertical=SPACE["2"]
        ),
        border_radius=RADIUS["md"],
        border=ft.Border.all(
            1, ft.Colors.PRIMARY if active or focused else _LINE
        ),
        bgcolor=bgcolor,
        on_hover=on_hover,
        content=ft.Row(
            spacing=SPACE["2"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                (
                    _check_box(active)
                    if mode == "multiple"
                    else _number_key(key_index, active)
                ),
                ft.Text(
                    label,
                    size=FONT_SIZE["body"],
                    weight=FONT_WEIGHT["medium"],
                    color=ft.Colors.ON_SURFACE,
                    style=ft.TextStyle(height=1.4),
                ),
                ft.TextField(
                    value=value,
                    hint_text=question.other,
                    hint_style=ft.TextStyle(
                        size=FONT_SIZE["body"], color=_MUTED
                    ),
                    text_style=ft.TextStyle(
                        size=FONT_SIZE["body"],
                        color=ft.Colors.ON_SURFACE,
                        height=1.4,
                    ),
                    dense=True,
                    filled=False,
                    border=ft.NoInputBorder(),
                    content_padding=ft.Padding.symmetric(
                        vertical=SPACE["1"]
                    ),
                    cursor_color=ft.Colors.PRIMARY,
                    on_change=on_change,
                    on_submit=on_submit,
                    on_focus=on_focus,
                    on_blur=on_blur,
                    expand=True,
                ),
            ],
        ),
    )


def _text_action(
    label: str,
    *,
    enabled: bool,
    on_click: Callable[[ft.Event[ft.Container]], None] | None,
) -> ft.Container:
    return ft.Container(
        height=32,
        padding=ft.Padding.symmetric(horizontal=SPACE["2"]),
        border_radius=RADIUS["md"],
        alignment=ft.Alignment.CENTER,
        ink=enabled,
        on_click=on_click if enabled else None,
        content=ft.Text(
            label,
            size=FONT_SIZE["small"],
            weight=FONT_WEIGHT["medium"],
            color=ft.Colors.ON_SURFACE if enabled else disabled_layer("label"),
        ),
    )


def _primary_action(
    label: str,
    *,
    done: bool,
    on_click: Callable[[], None],
) -> ft.Container:
    color = accent_on("primary")
    return ft.Container(
        height=32,
        padding=ft.Padding.symmetric(horizontal=SPACE["3"]),
        border_radius=RADIUS["full"],
        bgcolor=ft.Colors.PRIMARY,
        alignment=ft.Alignment.CENTER,
        ink=True,
        ink_color=state_layer("hover", role=ft.Colors.ON_PRIMARY),
        on_click=lambda _e: on_click(),
        content=ft.Row(
            spacing=SPACE["1"],
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text(
                    label,
                    size=FONT_SIZE["small"],
                    weight=FONT_WEIGHT["medium"],
                    color=color,
                ),
                ft.Icon(
                    (
                        ft.Icons.CHECK_ROUNDED
                        if done
                        else ft.Icons.ARROW_FORWARD_ROUNDED
                    ),
                    size=ICON_SIZE["sm"],
                    color=color,
                ),
            ],
        ),
    )


@ft.component
def Questionnaire(
    questions: Sequence[Question],
    *,
    select: str = "multiple",
    on_complete: Callable[[dict[str, QuestionAnswer]], None] | None = None,
    on_dismiss: Callable[[], None] | None = None,
    step: int | None = None,
    on_step_change: Callable[[int], None] | None = None,
    answers: Mapping[str, QuestionAnswer] | None = None,
    on_answers_change: (
        Callable[[dict[str, QuestionAnswer]], None] | None
    ) = None,
    default_step: int = 0,
    default_answers: Mapping[str, QuestionAnswer] | None = None,
    advance_delay: float = 0.18,
    previous_label: str = "",
    next_label: str = "",
    complete_label: str = "",
    other_label: str = "",
    width: float | None = None,
) -> ft.Control:
    """AI 提问卡：一题一步、逐步回答、完成时一次性提交。

    受控 / 非受控二选一：传 ``on_step_change`` 与 ``on_answers_change`` 即受控
    （题号与答案由应用持有）；不传则组件内部自管，``default_*`` 只做初始值。

    Args:
        questions: 题目列表，顺序即步骤顺序。
        select: 卡片默认选择模式，``multiple`` / ``single``。
        on_complete: 最后一题点「完成」，收到按题目 id 键控的完整答案。
        on_dismiss: 有值才显示右上角关闭键。
        step: 受控当前题号（0 起）。
        on_step_change: 切题回调；与 ``step`` 搭配即受控。
        answers: 受控答案。
        on_answers_change: 答案变化回调；传入即进入受控模式。
        default_step: 非受控初始题号。
        default_answers: 非受控初始答案。
        advance_delay: 单选点选后自动切题的延迟（秒）。
        previous_label / next_label / complete_label: 页脚按钮文案；留空用当前语言默认。
        other_label: 自由文本行的行首文案；留空用当前语言默认。
        width: 卡片宽度；``None`` 跟随父容器。
    """
    total = len(questions)
    inner_step, set_inner_step = ft.use_state(default_step)
    inner_answers, set_inner_answers = ft.use_state(
        lambda: dict(default_answers or {})
    )
    hovered, set_hovered = ft.use_state("")
    focused, set_focused = ft.use_state("")
    pending = ft.use_ref(None)
    tr = use_t()  # 订阅语言：页脚按钮、步骤胶囊与空态占位跟着切

    previous_text = previous_label or tr("ui.ai.questionnaire.previous")
    next_text = next_label or tr("ui.ai.questionnaire.next")
    complete_text = complete_label or tr("ui.ai.questionnaire.complete")
    other_text = other_label or tr("ui.ai.questionnaire.other")

    if total == 0:
        return ft.Container(
            width=width,
            bgcolor=ft.Colors.SURFACE,
            border=ft.Border.all(1, _LINE),
            border_radius=RADIUS["xl"],
            padding=ft.Padding.all(SPACE["3"]),
            content=ft.Text(
                tr("ui.ai.questionnaire.empty"),
                size=FONT_SIZE["small"],
                color=_MUTED,
            ),
        )

    if on_answers_change is not None:
        current_answers: Mapping[str, QuestionAnswer] = answers or {}
    else:
        current_answers = inner_answers

    current = (
        step if on_step_change is not None and step is not None else inner_step
    )
    current = max(0, min(current, total - 1))
    question = questions[current]
    mode = _mode(question, select)
    answer = current_answers.get(question.id, _EMPTY)

    def _write(updated: dict[str, QuestionAnswer]) -> None:
        if on_answers_change is not None:
            on_answers_change(updated)
        else:
            set_inner_answers(updated)

    def _go(target: int) -> None:
        pending.current = None
        target = max(0, min(target, total - 1))
        if on_step_change is not None:
            on_step_change(target)
        else:
            set_inner_step(target)

    def _finish() -> None:
        if on_complete is None:
            return
        packed: dict[str, QuestionAnswer] = {}
        for item in questions:
            picked = current_answers.get(item.id)
            if picked is None:
                continue
            values = _ordered(item, picked.values)
            other = picked.other.strip()
            if values or other:
                packed[item.id] = QuestionAnswer(values, other)
        on_complete(packed)

    def _next() -> None:
        if current >= total - 1:
            _finish()
        else:
            _go(current + 1)

    def _advance_later() -> None:
        if advance_delay <= 0:
            _go(current + 1)
            return
        token = object()
        pending.current = token

        async def tick() -> None:
            await asyncio.sleep(advance_delay)
            if pending.current is not token:
                return
            with contextlib.suppress(Exception):  # 页面切走后的计时直接作废
                _go(current + 1)

        with contextlib.suppress(Exception):  # 纯文档环境里没有页面也能渲染
            ft.context.page.run_task(tick)

    def _pick(item: Question, value: str) -> None:
        picked = current_answers.get(item.id, _EMPTY)
        if _mode(item, select) == "single":
            _write({**current_answers, item.id: QuestionAnswer((value,))})
            if current < total - 1:
                _advance_later()
            return
        values = (
            tuple(kept for kept in picked.values if kept != value)
            if value in picked.values
            else (*picked.values, value)
        )
        _write(
            {
                **current_answers,
                item.id: QuestionAnswer(values, picked.other),
            }
        )

    def _edit_other(item: Question, text: str) -> None:
        picked = current_answers.get(item.id, _EMPTY)
        if _mode(item, select) == "single":
            _write({**current_answers, item.id: QuestionAnswer((), text)})
        else:
            _write(
                {
                    **current_answers,
                    item.id: QuestionAnswer(picked.values, text),
                }
            )

    def _on_hover(key: str) -> Callable[[ft.Event[ft.Container]], None]:
        def handler(event: ft.Event[ft.Container]) -> None:
            entering = truthy(getattr(event, "data", None))
            if entering:
                if hovered != key:
                    set_hovered(key)
            elif hovered == key:
                set_hovered("")

        return handler

    rows: list[ft.Control] = []
    for index, option in enumerate(question.options):
        key = f"{question.id}:{option.value}"
        selected = option.value in answer.values
        rows.append(
            _row(
                (
                    _number_key(index + 1, selected)
                    if mode == "single"
                    else _check_box(selected)
                ),
                option.label,
                option.description,
                selected=selected,
                hovered=hovered == key,
                on_click=lambda _e, value=option.value: _pick(
                    question, value
                ),
                on_hover=_on_hover(key),
            )
        )

    if question.other:
        key = f"{question.id}:other"
        rows.append(
            _other_row(
                question,
                mode,
                len(question.options) + 1,
                answer.other,
                focused=focused == question.id,
                hovered=hovered == key,
                label=other_text,
                on_change=lambda _e, item=question: _edit_other(
                    item, _e.control.value or ""
                ),
                on_submit=lambda _e: _next(),
                on_focus=lambda _e: set_focused(question.id),
                on_blur=lambda _e: (
                    set_focused("") if focused == question.id else None
                ),
                on_hover=_on_hover(key),
            )
        )

    header: list[ft.Control] = [
        ft.Container(
            expand=True,
            content=ft.Text(
                question.prompt,
                size=FONT_SIZE["title"],
                weight=FONT_WEIGHT["semibold"],
                color=ft.Colors.ON_SURFACE,
                style=ft.TextStyle(height=1.45),
            ),
        )
    ]
    if on_dismiss is not None:
        header.append(
            ft.Container(
                width=26,
                height=26,
                border_radius=RADIUS["full"],
                alignment=ft.Alignment.CENTER,
                ink=True,
                tooltip=tr("ui.ai.questionnaire.close"),
                on_click=lambda _e: on_dismiss(),
                content=ft.Icon(
                    ft.Icons.CLOSE_ROUNDED, size=ICON_SIZE["sm"], color=_MUTED
                ),
            )
        )

    pills: list[ft.Control] = []
    if total > 1:
        for index, item in enumerate(questions):
            active = index == current
            pills.append(
                ft.Container(
                    height=22,
                    padding=ft.Padding.symmetric(horizontal=SPACE["2"]),
                    border_radius=RADIUS["full"],
                    bgcolor=accent_soft("primary") if active else None,
                    ink=not active,
                    on_click=(
                        None
                        if active
                        else (lambda _e, target=index: _go(target))
                    ),
                    content=ft.Text(
                        item.step_label
                        or tr("ui.ai.questionnaire.step", n=index + 1),
                        size=FONT_SIZE["caption"],
                        weight=(
                            FONT_WEIGHT["semibold"]
                            if active
                            else FONT_WEIGHT["regular"]
                        ),
                        color=ft.Colors.PRIMARY if active else _MUTED,
                    ),
                )
            )

    footer = ft.Row(
        spacing=SPACE["2"],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            _text_action(
                previous_text,
                enabled=current > 0,
                on_click=lambda _e: _go(current - 1),
            ),
            ft.Container(expand=True),
            *pills,
            _primary_action(
                complete_text if current >= total - 1 else next_text,
                done=current >= total - 1,
                on_click=_next,
            ),
        ],
    )

    return ft.Container(
        width=width,
        bgcolor=ft.Colors.SURFACE,
        border=ft.Border.all(1, _LINE),
        border_radius=RADIUS["xl"],
        padding=ft.Padding.only(
            left=SPACE["3"],
            right=SPACE["3"],
            top=SPACE["3"],
            bottom=SPACE["2"],
        ),
        content=ft.Column(
            spacing=SPACE["3"],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                ft.Row(
                    spacing=SPACE["2"],
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=header,
                ),
                ft.Column(
                    spacing=SPACE["2"],
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=rows,
                ),
                footer,
            ],
        ),
    )


# ---------------------------------------------------------------------------
# 文档演示
# ---------------------------------------------------------------------------
_SCOPE = Question(
    "scope",
    "这次改动要覆盖哪些范围？",
    options=(
        QuestionOption("layout", "页面布局", "栅格、间距与对齐"),
        QuestionOption("tokens", "设计令牌", "颜色、字重与圆角"),
        QuestionOption("docs", "文档示例", "同步示例与截图"),
    ),
    other="补充其他范围",
)

_VERIFY = Question(
    "verify",
    "提交前要跑哪些验证？",
    options=(
        QuestionOption("logic", "逻辑断言", "组件与令牌的纯逻辑脚本"),
        QuestionOption("docs", "文档门禁", "SPEC、导出与语言包"),
        QuestionOption("shots", "视觉截图", "明暗两套逐像素核查"),
    ),
    other="其他检查",
    step_label="验证",
)

_BASIC_QUESTIONS = (_SCOPE, _VERIFY)


def _answer_text(
    question: Question, answer: QuestionAnswer | None
) -> str:
    if answer is None:
        return "未回答"
    labels = [
        option.label
        for option in question.options
        if option.value in answer.values
    ]
    extra = answer.other.strip()
    if extra:
        labels.append(f"其他：{extra}")
    return "、".join(labels) if labels else "未回答"


def _recap(
    questions: Sequence[Question],
    answers: Mapping[str, QuestionAnswer],
    on_reset: Callable[[], None],
) -> ft.Container:
    rows = [
        ft.Row(
            spacing=SPACE["3"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Container(
                    expand=True,
                    content=ft.Text(
                        question.prompt,
                        size=FONT_SIZE["small"],
                        color=_MUTED,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                ),
                ft.Text(
                    _answer_text(question, answers.get(question.id)),
                    size=FONT_SIZE["small"],
                    weight=FONT_WEIGHT["medium"],
                    color=ft.Colors.ON_SURFACE,
                ),
            ],
        )
        for question in questions
    ]
    return ft.Container(
        bgcolor=ft.Colors.SURFACE,
        border=ft.Border.all(1, _LINE),
        border_radius=RADIUS["xl"],
        padding=ft.Padding.all(SPACE["3"]),
        content=ft.Column(
            spacing=SPACE["2"],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                ft.Row(
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(
                            ft.Icons.CHECK_CIRCLE_ROUNDED,
                            size=ICON_SIZE["lg"],
                            color=ft.Colors.PRIMARY,
                        ),
                        ft.Text(
                            "已提交",
                            size=FONT_SIZE["body"],
                            weight=FONT_WEIGHT["medium"],
                            color=ft.Colors.ON_SURFACE,
                        ),
                        ft.Container(expand=True),
                        _text_action(
                            "重新填写",
                            enabled=True,
                            on_click=lambda _e: on_reset(),
                        ),
                    ],
                ),
                *rows,
            ],
        ),
    )


@ft.component
def _basic() -> ft.Control:
    result, set_result = ft.use_state(None)
    if result is None:
        return Questionnaire(_BASIC_QUESTIONS, on_complete=set_result)
    return _recap(_BASIC_QUESTIONS, result, lambda: set_result(None))


_PAGE = Question(
    "page",
    "先改哪个页面？",
    select="single",
    options=(
        QuestionOption("home", "首页", "首屏与推荐区"),
        QuestionOption("docs", "文档站", "组件页与指南"),
        QuestionOption("all", "全部页面", "统一替换"),
    ),
    other="输入页面名",
    step_label="页面",
)

_STYLE = Question(
    "style",
    "视觉方向选哪一档？",
    select="single",
    options=(
        QuestionOption("quiet", "更克制", "减少装饰，留白优先"),
        QuestionOption("bold", "更醒目", "放大标题与主色"),
    ),
    step_label="风格",
)

_EXTRA = Question(
    "extra",
    "还要附带哪些工作？",
    select="multiple",
    options=(
        QuestionOption("motion", "补动效", "悬停、按压、聚焦"),
        QuestionOption("test", "补测试", "逻辑脚本与截图核查"),
        QuestionOption("docs", "更新文档", "SPEC 与示例"),
    ),
    other="其他工作",
    step_label="附加",
)

_SINGLE_QUESTIONS = (_PAGE, _STYLE, _EXTRA)


@ft.component
def _single() -> ft.Control:
    result, set_result = ft.use_state(None)
    if result is None:
        return Questionnaire(
            _SINGLE_QUESTIONS, select="single", on_complete=set_result
        )
    return _recap(_SINGLE_QUESTIONS, result, lambda: set_result(None))


@ft.component
def _controlled() -> ft.Control:
    step, set_step = ft.use_state(0)
    answers, set_answers = ft.use_state({})
    return ft.Column(
        spacing=SPACE["2"],
        controls=[
            Questionnaire(
                _BASIC_QUESTIONS,
                step=step,
                on_step_change=set_step,
                answers=answers,
                on_answers_change=set_answers,
            ),
            ft.Text(
                f"外部状态：第 {step + 1} 题 · 已答 {len(answers)} 题",
                size=FONT_SIZE["small"],
                color=_MUTED,
            ),
        ],
    )


_CHAT = (
    Question(
        "modules",
        "新页面需要哪些模块？",
        options=(
            QuestionOption("preview", "示例预览"),
            QuestionOption("api", "API 表"),
            QuestionOption("links", "相关链接", "延伸阅读"),
        ),
        other="补充模块",
        step_label="模块",
    ),
    Question(
        "first",
        "先做哪一块？",
        select="single",
        options=(
            QuestionOption("preview", "示例预览"),
            QuestionOption("api", "API 表"),
        ),
        step_label="顺序",
    ),
)


@ft.component
def _in_chat() -> ft.Control:
    result, set_result = ft.use_state(None)
    blocks: list[ft.Control] = [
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
                        "帮文档站加一个“新页面”的组件页",
                        size=FONT_SIZE["body"],
                        color=ft.Colors.ON_PRIMARY_CONTAINER,
                    ),
                )
            ],
        )
    ]
    if result is None:
        blocks.append(Questionnaire(_CHAT, on_complete=set_result))
    else:
        blocks.append(_recap(_CHAT, result, lambda: set_result(None)))
        blocks.append(
            ft.Text(
                "收到，方案已记下。我先生成示例预览，再补 API 表与相关链接，"
                "完成后给出可点击的预览页面。",
                size=FONT_SIZE["body"],
                color=ft.Colors.ON_SURFACE,
                style=ft.TextStyle(height=1.6),
            )
        )
    return ft.Column(
        spacing=SPACE["3"],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=blocks,
    )


_BASIC_CODE = '''\
Questionnaire(
    [
        Question(
            "scope",
            "这次改动要覆盖哪些范围？",
            options=[
                QuestionOption("layout", "页面布局", "栅格、间距与对齐"),
                QuestionOption("tokens", "设计令牌", "颜色、字重与圆角"),
            ],
            other="补充其他范围",
        ),
        Question(
            "priority",
            "先做哪一项？",
            select="single",
            options=[
                QuestionOption("layout", "页面布局"),
                QuestionOption("tokens", "设计令牌"),
            ],
        ),
    ],
    on_complete=lambda answers: submit_plan(answers),
)
'''


SPEC = Spec(
    name="Questionnaire",
    summary="AI 提问卡：一题一步、多选 / 单选 / 自由文本，逐步回答后一次性提交。",
    definition=(
        "Agent 在动手前经常需要确认：改哪个范围、选哪种风格、先做哪一项。"
        "Questionnaire 把这些追问收进一张卡片：一题一步，选项是整行可点的边框卡，"
        "多选勾复选框、单选按数字键，需要时追加自由文本行；底部胶囊可跳到任意一题，"
        "来回切换答案不丢。最后一题点「完成」，完整答案一次交给应用，"
        "对话里不用再一轮轮打字澄清。"
    ),
    anatomy=[
        ("题干", "卡片顶部展示当前题目，一题一步，右上角可选关闭键。"),
        ("选项行", "整行可点：多选是复选框，单选是数字键，副行可带说明。"),
        ("其他行", "可选的自由文本行，输入即视作选中，Enter 提交。"),
        ("步骤胶囊", "页脚可点击的步骤标签，跳转任意一题且保留已答内容。"),
        ("页脚动作", "上一步 + 下一步；最后一题变为完成并触发 on_complete。"),
    ],
    when=[
        "Agent 动手前需要用户确认范围、偏好或约束",
        "需要结构化地收集几个问题的回答，而不是轮番打字",
        "聊天里先澄清再执行的对话场景",
    ],
    avoid=[
        "需要大量互相依赖的字段：用表单控件或独立设置页",
        "面向统计的调查问卷：用专门的问卷产品",
        "只需要一次是 / 否确认：用 AlertDialog 或按钮组",
    ],
    examples=[
        Example(
            "基础多选",
            _basic,
            hint=(
                "默认多选：整行可点、可勾多个；胶囊可跳题，最后一题按钮"
                "变为完成并给出回执。"
            ),
            code=_BASIC_CODE,
        ),
        Example(
            "单选自动前进",
            _single,
            hint=(
                "卡片默认单选时行首变成数字键，点选后 0.18 秒自动进入下一题；"
                "最后一题用 Question.select 覆盖回多选。"
            ),
        ),
        Example(
            "受控步进",
            _controlled,
            hint=(
                "传入 step / on_step_change 与 answers / on_answers_change，"
                "进度与答案由应用持有，下方文本跟随更新。"
            ),
        ),
        Example(
            "对话中的问卷",
            _in_chat,
            hint="在聊天里先提问再执行：提交后卡片换成回执与后续摘要。",
        ),
    ],
    api=[
        Api("questions", "Sequence[Question]", "", "题目列表，顺序即步骤顺序"),
        Api("select", "str", "'multiple'", "默认选择模式；单题可用 Question.select 覆盖"),
        Api(
            "on_complete",
            "Callable[[dict[str, QuestionAnswer]], None] | None",
            "None",
            "最后一题点完成，收到按题目 id 键控的答案",
        ),
        Api("on_dismiss", "Callable[[], None] | None", "None", "有值才显示右上角关闭键"),
        Api("step", "int | None", "None", "受控当前题号（0 起）"),
        Api("on_step_change", "Callable[[int], None] | None", "None", "切题回调；与 step 搭配即受控"),
        Api("answers", "Mapping[str, QuestionAnswer] | None", "None", "受控答案"),
        Api(
            "on_answers_change",
            "Callable[[dict[str, QuestionAnswer]], None] | None",
            "None",
            "答案变化回调；传入即进入受控模式",
        ),
        Api("default_step", "int", "0", "非受控初始题号"),
        Api("default_answers", "Mapping[str, QuestionAnswer] | None", "None", "非受控初始答案"),
        Api("advance_delay", "float", "0.18", "单选点选后自动切题的延迟（秒）"),
        Api("previous_label", "str", "''", "上一步按钮文案；留空用当前语言默认"),
        Api("next_label", "str", "''", "下一步按钮文案；留空用当前语言默认"),
        Api("complete_label", "str", "''", "最后一题的提交按钮文案；留空用当前语言默认"),
        Api("other_label", "str", "''", "自由文本行的行首文案；留空用当前语言默认"),
        Api("width", "float | None", "None", "卡片宽度；None 跟随父容器"),
    ],
    notes=[
        tip(
            "题目都是可选的，直接下一步即跳过；单选点选后会自动进入下一题，"
            "最后一题点完成才提交。"
        ),
        info(
            "on_complete 收到的字典按题目 id 键控：values 按选项顺序排列，"
            "other 是自由文本；未作答的题目不会出现在字典里。"
        ),
        warn(
            "完成回调只是通知，卡片不会自己消失 —— 由父级把问卷换成回复或收起。"
            "受控模式下不要在 on_complete 里清空答案，否则卡片会在最后一题被重置。"
        ),
    ],
    tags=(
        "AI",
        "问卷",
        "提问",
        "澄清",
        "单选",
        "多选",
        "agent",
        "questionnaire",
        "表单",
        "交互",
    ),
)


if __name__ == "__main__":
    run(SPEC)
