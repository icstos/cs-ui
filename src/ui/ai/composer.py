"""对话输入框 (Composer) —— 多行自适应、Enter 发送、可带附件与模式切换。

和 :class:`ui.SearchField` 的分工：搜索框是"一行过滤"，Composer 是"一段话 +
一组上下文"（模型、模式、附件）。它把三件事收进同一张卡片：

1. **输入区**：无边框、随内容长高（``min_lines`` / ``max_lines``），到上限后
   内部滚动；``shift_enter=True`` 让 Enter 提交、Shift+Enter 换行 —— 这是聊天
   输入框的肌肉记忆，不要改成 Ctrl+Enter。
2. **上下文条**：模型 / 模式是两个下拉胶囊，附件是卡片顶部一行可移除的 chip。
   没有回调的能力不会画出来，避免出现点了没反应的死按钮。
3. **动作区**：左下是添加附件，右下是语音（可选）与发送。发送键是整张卡片唯一
   的主色实底，生成中变成停止键或转圈 —— 状态只走这一处，不铺满整卡。

``Composer`` 是 ``@ft.component`` 函数组件：草稿、聚焦态、模型/模式用
``use_state`` 管理，构造后直接放进控件树，不需要 ``.ui()``。

用法::

    draft, set_draft = ft.use_state("")

    Composer(
        value=draft,
        on_change=set_draft,
        on_submit=send_message,
        models=(ComposerOption("gpt-4o", "GPT-4o"),),
        model="gpt-4o",
        on_model_change=set_model,
    )
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum

import flet as ft

from ui.core.i18n import use_t
from ui.core.motion import animate
from ui.core.spec import Api, Example, Spec, info, run, tip, warn
from ui.core.tokens import (
    CONTROL_HEIGHT,
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    accent_on,
    accent_soft,
    disabled_layer,
    focus_ring,
    state_layer,
)

__all__ = ["Composer", "ComposerAttachment", "ComposerOption"]

_MUTED = ft.Colors.ON_SURFACE_VARIANT
_HAIRLINE = ft.Colors.OUTLINE_VARIANT


class _AutoHint(Enum):
    """``hint`` 未传时的占位：渲染期按当前语言取默认快捷键提示。

    ``None`` / ``""`` 仍表示「隐藏提示」，所以不能拿 ``None`` 当"未传"。
    """

    DEFAULT = "default"


@dataclass(frozen=True, slots=True)
class ComposerAttachment:
    """卡片顶部的一枚附件 chip。

    Args:
        id: 稳定标识，移除回调靠它定位（文件名可以重名）。
        name: 展示名，过长时省略号截断。
        icon: 文件类型图标，默认文档。
        detail: 悬停提示，例如大小、来源。
    """

    id: str
    name: str
    icon: ft.IconData = ft.Icons.DESCRIPTION_OUTLINED
    detail: str = ""


@dataclass(frozen=True, slots=True)
class ComposerOption:
    """模型 / 模式下拉里的一项。

    Args:
        value: 回传值。
        label: 胶囊上显示的名字。
        icon: 菜单项左侧图标；``None`` 时用该下拉的默认图标。
        detail: 菜单项副行（如"推理 · 较慢"）。
    """

    value: str
    label: str
    icon: ft.IconData | None = None
    detail: str = ""


def _icon_action(
    icon: ft.IconData,
    tooltip: str,
    *,
    on_click: Callable[[], None] | None = None,
    color: ft.ColorValue = _MUTED,
    bgcolor: ft.ColorValue | None = None,
    box: int = CONTROL_HEIGHT["md"],
    ink_color: ft.ColorValue | None = None,
    disabled: bool = False,
) -> ft.IconButton:
    """工具栏里的小圆按钮：悬停只铺一层状态色，不抢发送键的主色。"""
    return ft.IconButton(
        icon=icon,
        tooltip=tooltip,
        icon_size=ICON_SIZE["lg"],
        icon_color=color,
        disabled_color=color,
        bgcolor=bgcolor,
        disabled=disabled or on_click is None,
        width=box,
        height=box,
        padding=0,
        splash_radius=box / 2,
        style=ft.ButtonStyle(
            shape=ft.CircleBorder(),
            overlay_color=ink_color or state_layer("hover"),
        ),
        on_click=(lambda _e: on_click()) if on_click is not None else None,
    )


def _select_chip(
    *,
    icon: ft.IconData,
    options: Sequence[ComposerOption],
    value: str,
    on_pick: Callable[[str], None],
    tooltip: str,
    tinted: bool,
    disabled: bool = False,
) -> ft.PopupMenuButton:
    """下拉胶囊。``tinted`` 给模型用（淡主色底），模式用无底色的一档。"""
    selected = next(
        (option for option in options if option.value == value), options[0]
    )
    if disabled:
        label_color: ft.ColorValue = disabled_layer("label")
        icon_color: ft.ColorValue = disabled_layer("label")
    else:
        label_color = ft.Colors.ON_SURFACE if tinted else _MUTED
        icon_color = ft.Colors.PRIMARY if tinted else _MUTED

    items: list[ft.PopupMenuItem] = []
    for option in options:
        active = option.value == selected.value
        text_color = ft.Colors.PRIMARY if active else ft.Colors.ON_SURFACE
        weight = FONT_WEIGHT["semibold"] if active else FONT_WEIGHT["regular"]
        items.append(
            ft.PopupMenuItem(
                height=52 if option.detail else 36,
                content=ft.Row(
                    spacing=SPACE["2"],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(
                            option.icon or icon,
                            size=ICON_SIZE["md"],
                            color=ft.Colors.PRIMARY if active else _MUTED,
                        ),
                        ft.Column(
                            spacing=0,
                            tight=True,
                            controls=[
                                ft.Text(
                                    option.label,
                                    size=FONT_SIZE["body"],
                                    color=text_color,
                                    weight=weight,
                                ),
                                *(
                                    [
                                        ft.Text(
                                            option.detail,
                                            size=FONT_SIZE["caption"],
                                            color=_MUTED,
                                        )
                                    ]
                                    if option.detail
                                    else []
                                ),
                            ],
                        ),
                    ],
                ),
                on_click=lambda _e, picked=option.value: on_pick(picked),
            )
        )

    return ft.PopupMenuButton(
        content=ft.Container(
            height=26,
            padding=ft.Padding.symmetric(horizontal=SPACE["2"]),
            border_radius=RADIUS["full"],
            bgcolor=None if disabled else (accent_soft("primary") if tinted else None),
            content=ft.Row(
                spacing=SPACE["1"],
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(icon, size=ICON_SIZE["sm"], color=icon_color),
                    ft.Text(
                        selected.label,
                        size=FONT_SIZE["small"],
                        weight=FONT_WEIGHT["medium"],
                        color=label_color,
                    ),
                    ft.Icon(
                        ft.Icons.EXPAND_MORE_ROUNDED,
                        size=ICON_SIZE["sm"],
                        color=disabled_layer("label") if disabled else _MUTED,
                    ),
                ],
            ),
        ),
        items=items,
        tooltip=tooltip,
        disabled=disabled,
        menu_position=ft.PopupMenuPosition.UNDER,
        bgcolor=ft.Colors.SURFACE,
        elevation=2,
        padding=0,
        shape=ft.RoundedRectangleBorder(radius=RADIUS["lg"]),
        border_radius=RADIUS["full"],
    )


def _attachment_chip(
    attachment: ComposerAttachment,
    on_remove: Callable[[str], None] | None,
    remove_tooltip: str,
) -> ft.Container:
    controls: list[ft.Control] = [
        ft.Icon(attachment.icon, size=ICON_SIZE["sm"], color=_MUTED),
        ft.Container(
            max_width=200,
            content=ft.Text(
                attachment.name,
                size=FONT_SIZE["small"],
                color=ft.Colors.ON_SURFACE,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
        ),
    ]
    if on_remove is not None:
        controls.append(
            ft.Container(
                width=20,
                height=20,
                border_radius=RADIUS["full"],
                alignment=ft.Alignment.CENTER,
                ink=True,
                tooltip=remove_tooltip,
                on_click=lambda _e: on_remove(attachment.id),
                content=ft.Icon(
                    ft.Icons.CLOSE_ROUNDED, size=ICON_SIZE["sm"], color=_MUTED
                ),
            )
        )

    return ft.Container(
        height=26,
        padding=ft.Padding.only(
            left=SPACE["2"],
            right=SPACE["1"] if on_remove is not None else SPACE["2"],
        ),
        border_radius=RADIUS["md"],
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        border=ft.Border.all(1, _HAIRLINE),
        tooltip=attachment.detail or attachment.name,
        content=ft.Row(
            spacing=SPACE["1"],
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=controls,
        ),
    )


@ft.component
def Composer(
    value: str = "",
    *,
    on_change: Callable[[str], None] | None = None,
    on_submit: Callable[[str], None] | None = None,
    placeholder: str | None = None,
    attachments: Sequence[ComposerAttachment] = (),
    on_remove_attachment: Callable[[str], None] | None = None,
    on_attach: Callable[[], None] | None = None,
    models: Sequence[ComposerOption] = (),
    model: str = "",
    on_model_change: Callable[[str], None] | None = None,
    modes: Sequence[ComposerOption] = (),
    mode: str = "",
    on_mode_change: Callable[[str], None] | None = None,
    sending: bool = False,
    on_stop: Callable[[], None] | None = None,
    on_voice: Callable[[], None] | None = None,
    leading: Sequence[ft.Control] = (),
    trailing: Sequence[ft.Control] = (),
    hint: str | None | _AutoHint = _AutoHint.DEFAULT,
    min_lines: int = 1,
    max_lines: int = 8,
    disabled: bool = False,
    autofocus: bool = False,
    field_ref: ft.Ref | None = None,
    radius: float = RADIUS["xl"],
    width: float | None = None,
) -> ft.Control:
    """AI 对话输入卡。

    受控 / 非受控二选一：传 ``on_change`` 即受控（``value`` 由应用持有）；
    不传则组件内部自管草稿，``on_submit`` 后自动清空。

    Args:
        value: 当前草稿（受控）。
        on_change: 文本变化，收到纯字符串。
        on_submit: 发送，收到去首尾空白的文本；附件请从 ``attachments`` 读。
        placeholder: 输入区占位文案；``None`` / 空串时用当前语言的默认文案。
        attachments: 卡片顶部附件 chip；为空时不占位。
        on_remove_attachment: 点附件上的叉，收到附件 ``id``。
        on_attach: 有值才显示左下角的添加附件按钮。
        models: 模型下拉项；为空时不显示。
        model: 当前模型值；不传 ``on_model_change`` 时组件内部自管。
        on_model_change: 选中模型，收到 ``ComposerOption.value``。
        modes: 模式下拉项（快速 / 深度思考…）；为空时不显示。
        mode: 当前模式值；不传 ``on_mode_change`` 时组件内部自管。
        on_mode_change: 选中模式。
        sending: 生成中：发送键变成停止键（有 ``on_stop``）或转圈。
        on_voice: 有值才显示语音按钮。
        leading / trailing: 工具栏自定义控件，分别排在模型胶囊之后、发送键之前。
        hint: 卡片下方的快捷键提示；不传时按当前语言显示，传 ``None`` 或空串隐藏。
        min_lines / max_lines: 输入区行数；超过 ``max_lines`` 内部滚动。
        disabled: 整卡只读，发送键禁用。
        field_ref: 输入框引用，供快捷键把光标送进来。
        width: 卡片宽度；``None`` 跟随父容器。
    """
    draft, set_draft = ft.use_state(value)
    focused, set_focused = ft.use_state(False)
    inner_model, set_inner_model = ft.use_state(model)
    inner_mode, set_inner_mode = ft.use_state(mode)
    tr = use_t()  # 订阅语言：默认占位、提示与工具按钮的 tooltip 跟着切
    hint_text = (
        tr("ui.ai.composer.hint")
        if isinstance(hint, _AutoHint)
        else hint
    )

    text = value if on_change is not None else draft
    model_value = model if on_model_change is not None else inner_model
    if models and not model_value:
        model_value = models[0].value
    mode_value = mode if on_mode_change is not None else inner_mode
    if modes and not mode_value:
        mode_value = modes[0].value

    def _change(e: ft.Event[ft.TextField]) -> None:
        current = e.control.value or ""
        if on_change is not None:
            on_change(current)
        else:
            set_draft(current)

    def _pick_model(picked: str) -> None:
        if on_model_change is not None:
            on_model_change(picked)
        else:
            set_inner_model(picked)

    def _pick_mode(picked: str) -> None:
        if on_mode_change is not None:
            on_mode_change(picked)
        else:
            set_inner_mode(picked)

    can_send = not disabled and not sending and (
        bool(text.strip()) or bool(attachments)
    )

    def _submit() -> None:
        if not can_send:
            return
        if on_submit is not None:
            on_submit(text.strip())
        if on_change is None:
            set_draft("")

    if focused:
        border = ft.Border.all(1, ft.Colors.PRIMARY)
        shadow = [focus_ring()]
    else:
        border = ft.Border.all(1, _HAIRLINE)
        shadow = None

    field = ft.TextField(
        value=text,
        hint_text=placeholder or tr("ui.ai.composer.placeholder"),
        hint_style=ft.TextStyle(
            size=FONT_SIZE["body"], color=_MUTED, height=1.45
        ),
        text_style=ft.TextStyle(
            size=FONT_SIZE["body"], color=ft.Colors.ON_SURFACE, height=1.45
        ),
        multiline=True,
        min_lines=min_lines,
        max_lines=max_lines,
        shift_enter=True,
        dense=True,
        filled=False,
        border=ft.NoInputBorder(),
        content_padding=ft.Padding.symmetric(vertical=SPACE["1"]),
        cursor_color=ft.Colors.PRIMARY,
        disabled=disabled,
        autofocus=autofocus,
        ref=field_ref,
        on_change=_change,
        on_focus=lambda _e: set_focused(True),
        on_blur=lambda _e: set_focused(False),
        on_submit=lambda _e: _submit(),
    )

    leading_controls: list[ft.Control] = []
    if on_attach is not None:
        leading_controls.append(
            _icon_action(
                ft.Icons.ADD_ROUNDED,
                tr("ui.ai.composer.add_attachment"),
                on_click=on_attach,
                color=disabled_layer("label") if disabled else _MUTED,
                disabled=disabled,
            )
        )
    if models:
        leading_controls.append(
            _select_chip(
                icon=ft.Icons.AUTO_AWESOME,
                options=models,
                value=model_value,
                on_pick=_pick_model,
                tooltip=tr("ui.ai.composer.switch_model"),
                tinted=True,
                disabled=disabled,
            )
        )
    if modes:
        leading_controls.append(
            _select_chip(
                icon=ft.Icons.TUNE_ROUNDED,
                options=modes,
                value=mode_value,
                on_pick=_pick_mode,
                tooltip=tr("ui.ai.composer.switch_mode"),
                tinted=False,
                disabled=disabled,
            )
        )
    leading_controls.extend(leading)

    if sending:
        if on_stop is not None:
            send_button: ft.Control = _icon_action(
                ft.Icons.STOP_ROUNDED,
                tr("ui.ai.composer.stop"),
                on_click=on_stop,
                color=ft.Colors.ON_SURFACE,
                bgcolor=state_layer("pressed"),
                box=32,
            )
        else:
            send_button = ft.Container(
                width=32,
                height=32,
                border_radius=RADIUS["full"],
                bgcolor=ft.Colors.PRIMARY,
                alignment=ft.Alignment.CENTER,
                content=ft.ProgressRing(
                    width=16,
                    height=16,
                    stroke_width=2,
                    color=ft.Colors.ON_PRIMARY,
                ),
            )
    else:
        send_button = _icon_action(
            ft.Icons.ARROW_UPWARD_ROUNDED,
            tr("ui.ai.composer.send"),
            on_click=_submit,
            color=accent_on("primary") if can_send else disabled_layer("label"),
            bgcolor=ft.Colors.PRIMARY if can_send else disabled_layer("container"),
            box=32,
            ink_color=state_layer("hover", role=ft.Colors.ON_PRIMARY),
            disabled=not can_send,
        )

    trailing_controls: list[ft.Control] = list(trailing)
    if on_voice is not None:
        trailing_controls.append(
            _icon_action(
                ft.Icons.MIC_NONE_ROUNDED,
                tr("ui.ai.composer.voice"),
                on_click=on_voice,
                color=disabled_layer("label") if disabled else _MUTED,
                disabled=disabled,
            )
        )
    trailing_controls.append(send_button)

    toolbar = ft.Row(
        spacing=SPACE["1"],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            *leading_controls,
            ft.Container(expand=True),
            *trailing_controls,
        ],
    )

    inner: list[ft.Control] = []
    if attachments:
        inner.append(
            ft.Row(
                spacing=SPACE["1"],
                run_spacing=SPACE["1"],
                wrap=True,
                controls=[
                    _attachment_chip(
                        item,
                        on_remove_attachment,
                        tr("ui.ai.composer.remove_attachment"),
                    )
                    for item in attachments
                ],
            )
        )
    inner.extend([field, toolbar])

    card = ft.Container(
        width=width,
        bgcolor=ft.Colors.SURFACE,
        border=border,
        border_radius=radius,
        shadow=shadow,
        animate=animate("state"),
        padding=ft.Padding.only(
            left=SPACE["3"],
            right=SPACE["3"],
            top=SPACE["3"],
            bottom=SPACE["2"],
        ),
        content=ft.Column(
            spacing=SPACE["2"],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=inner,
        ),
    )

    outer: list[ft.Control] = [card]
    if hint_text:
        outer.append(
            ft.Container(
                padding=ft.Padding.only(left=SPACE["2"], top=SPACE["1"]),
                content=ft.Text(hint_text, size=FONT_SIZE["caption"], color=_MUTED),
            )
        )

    return ft.Column(width=width, spacing=0, controls=outer)


# ---------------------------------------------------------------------------
# 文档演示
# ---------------------------------------------------------------------------
@ft.component
def _basic() -> ft.Control:
    draft, set_draft = ft.use_state("")
    sent, set_sent = ft.use_state([])

    def _send(text: str) -> None:
        set_sent([*sent, text])
        set_draft("")

    return ft.Column(
        spacing=SPACE["3"],
        controls=[
            Composer(
                value=draft,
                on_change=set_draft,
                on_submit=_send,
                placeholder="问点什么…",
            ),
            ft.Text(
                f"已发送：{sent[-1]}" if sent else "按 Enter 发送，Shift+Enter 换行",
                size=FONT_SIZE["small"],
                color=_MUTED,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
        ],
    )


_MODELS = (
    ComposerOption("gpt-4o", "GPT-4o", ft.Icons.BOLT_ROUNDED, "通用 · 响应快"),
    ComposerOption("o3", "o3", ft.Icons.PSYCHOLOGY_OUTLINED, "推理 · 较慢但更严谨"),
)

_MODES = (
    ComposerOption("fast", "快速", ft.Icons.BOLT_ROUNDED),
    ComposerOption("deep", "深度思考", ft.Icons.LIGHTBULB_OUTLINE, "拆解问题再作答"),
)


@ft.component
def _pickers() -> ft.Control:
    draft, set_draft = ft.use_state("")
    model, set_model = ft.use_state("gpt-4o")
    mode, set_mode = ft.use_state("fast")
    sending, set_sending = ft.use_state(False)
    status, set_status = ft.use_state("")

    def _send(text: str) -> None:
        label = next(item.label for item in _MODELS if item.value == model)
        set_sending(True)
        set_status(f"{label} · {text}")
        set_draft("")

    def _stop() -> None:
        set_sending(False)
        set_status("已停止生成")

    return ft.Column(
        spacing=SPACE["3"],
        controls=[
            Composer(
                value=draft,
                on_change=set_draft,
                on_submit=_send,
                models=_MODELS,
                model=model,
                on_model_change=set_model,
                modes=_MODES,
                mode=mode,
                on_mode_change=set_mode,
                sending=sending,
                on_stop=_stop,
                on_voice=lambda: None,
                placeholder="描述你的任务…",
            ),
            ft.Text(
                status or "发送后进入生成态，发送键会变成停止键",
                size=FONT_SIZE["small"],
                color=_MUTED,
            ),
        ],
    )


@ft.component
def _attachments_demo() -> ft.Control:
    draft, set_draft = ft.use_state("")
    files, set_files = ft.use_state(
        [
            ComposerAttachment(
                "brief",
                "产品需求.pdf",
                ft.Icons.PICTURE_AS_PDF_OUTLINED,
                "2.4 MB · 昨天",
            )
        ]
    )
    seq, set_seq = ft.use_state(1)

    def _attach() -> None:
        index = seq + 1
        set_seq(index)
        set_files(
            [
                *files,
                ComposerAttachment(
                    f"file-{index}",
                    f"参考资料 {index}.md",
                    ft.Icons.DESCRIPTION_OUTLINED,
                    "模拟附件",
                ),
            ]
        )

    def _remove(file_id: str) -> None:
        set_files([item for item in files if item.id != file_id])

    return Composer(
        value=draft,
        on_change=set_draft,
        on_submit=lambda _text: set_draft(""),
        attachments=files,
        on_remove_attachment=_remove,
        on_attach=_attach,
        placeholder="把文件拖进来，或点左下角 + …",
    )


_BASIC_CODE = '''\
draft, set_draft = ft.use_state("")

Composer(
    value=draft,
    on_change=set_draft,
    on_submit=send_message,
)
'''


SPEC = Spec(
    name="Composer",
    summary="AI 对话输入卡：多行自适应、Enter 发送，模型 / 模式 / 附件一屏齐备。",
    definition=(
        "聊天输入框和普通文本框的差别不在行数，而在「一次输入要携带多少上下文」。"
        "Composer 把草稿、模型、模式、附件收进同一张卡片，发送键是整卡唯一的"
        "主色实底：用户扫一眼就知道话往哪写、用什么发、现在是不是在生成。"
        "输入区随内容长高，到上限后内部滚动，面板高度不会跟着聊天记录一起失控。"
    ),
    anatomy=[
        ("卡片外壳", "SURFACE 底 + 1px 描边；聚焦时描边换主色并加实心环。"),
        ("附件条", "卡顶一行可换行的 chip，带移除叉；为空时不占位。"),
        ("输入区", "无边框多行 TextField，1~8 行自适应，Enter 提交。"),
        ("工具栏", "左：附件、模型、模式；右：语音、（自定义）、发送。"),
        ("发送键", "32px 圆形主色实底；禁用、生成中、停止三态各自明确。"),
    ],
    when=[
        "应用内 AI 助手、Copilot 侧栏、对话页底部的常驻输入区",
        "一次输入要同时携带模型、模式、文件等上下文",
        "希望 Enter 发送、Shift+Enter 换行，贴近主流聊天工具",
    ],
    avoid=[
        "单行过滤 / 搜索：用 SearchField，它更矮也不会随内容长高",
        "带校验、标签、前后缀的表单字段：用 Input",
        "需要 @提及高亮、富文本 token 的编辑器：flet 无法内嵌片段，先用纯文本",
    ],
    examples=[
        Example(
            "基础发送",
            _basic,
            hint="受控 value + on_change；Enter 提交后清空草稿，下面回显最后一条。",
            code=_BASIC_CODE,
        ),
        Example(
            "模型 / 模式与生成中",
            _pickers,
            hint="两个下拉胶囊都可换；点发送进入生成态，发送键变成停止键。",
        ),
        Example(
            "附件条",
            _attachments_demo,
            hint="左下角 + 模拟添加附件，chip 上的叉移除；附件由应用持有。",
        ),
    ],
    api=[
        Api("value", "str", "''", "受控草稿"),
        Api("on_change", "Callable[[str], None] | None", "None", "文本变化；传了即受控"),
        Api("on_submit", "Callable[[str], None] | None", "None", "发送，收到去首尾空白的文本"),
        Api("placeholder", "str | None", "None", "占位文案；留空用当前语言默认"),
        Api("attachments", "Sequence[ComposerAttachment]", "()", "卡片顶部附件 chip"),
        Api("on_remove_attachment", "Callable[[str], None] | None", "None", "移除附件，收到 id"),
        Api("on_attach", "Callable[[], None] | None", "None", "有值才显示添加附件按钮"),
        Api("models / model", "Sequence[ComposerOption] / str", "() / ''", "模型下拉与当前值"),
        Api("on_model_change", "Callable[[str], None] | None", "None", "选中模型"),
        Api("modes / mode", "Sequence[ComposerOption] / str", "() / ''", "模式下拉与当前值"),
        Api("on_mode_change", "Callable[[str], None] | None", "None", "选中模式"),
        Api("sending", "bool", "False", "生成中：停止键或转圈"),
        Api("on_stop", "Callable[[], None] | None", "None", "停止生成"),
        Api("on_voice", "Callable[[], None] | None", "None", "有值才显示语音按钮"),
        Api("leading / trailing", "Sequence[Control]", "()", "工具栏自定义控件"),
        Api("hint", "str | None", "当前语言默认", "卡片下方提示；None / '' 隐藏"),
        Api("min_lines / max_lines", "int", "1 / 8", "输入区行数"),
        Api("disabled", "bool", "False", "整卡只读"),
        Api("autofocus", "bool", "False", "挂载后聚焦输入框"),
        Api("field_ref", "ft.Ref | None", "None", "输入框引用，供快捷键聚焦"),
        Api("radius / width", "float / float | None", "12 / None", "圆角与宽度"),
    ],
    notes=[
        tip(
            "Enter 发送、Shift+Enter 换行来自 TextField 的 shift_enter=True；"
            "别改成 Ctrl+Enter —— 主流聊天工具的肌肉记忆就是前者。"
        ),
        info(
            "模型与模式不传 on_*_change 时由组件内部自管（演示可以直接跑）；"
            "接入真实后端时传回调与当前值，保持受控。"
        ),
        warn(
            "生成中仍允许继续输入下一条，但发送键会被拦住。需要排队发送的应用，"
            "在 on_submit 里自行入队，不要靠反复点击发送键。"
        ),
    ],
    tags=(
        "AI",
        "对话",
        "输入框",
        "聊天",
        "composer",
        "chat",
        "prompt",
        "发送",
    ),
)


if __name__ == "__main__":
    run(SPEC)
