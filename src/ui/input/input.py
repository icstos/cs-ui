"""文本输入 (Input) —— 标签、占位提示、前后缀与失焦校验。

``Input`` 不是 :class:`flet.TextField` 的薄封装：它把「标签 + 输入框」的排版、
32px 基线、描边状态色一起定死，让一列表单控件不必各自调内边距。标签放在左侧还是
上方由 ``is_vertical`` 决定，冒号自动补（``label`` 自带 ``:`` 时不重复），必填只在
标签前加一枚 ``*``。

输入内容始终写回 ``self.value``：组件是受控的，调用方读 ``value`` 就是最新值，不需要
关心 flet 的事件对象。数字类型（``data_type="int" / "float"``）不在这里处理，直接转交
:class:`~ui.input.number_input.NumberInput` —— 两套数值逻辑各自漂移过一次，代价是
范围与精度在两处行为不一致。

用法::

    name = Input(label="用户名", hint_text="6-20 位字母或数字", is_required=True)
    Column([name.ui()])
    print(name.value)
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

import flet as ft

from ui.core.constants import DEFAULT_FORM_HEIGHT
from ui.core.events import notify_change, truthy
from ui.core.i18n import t, use_t
from ui.core.responsive import adaptive_field, use_compact
from ui.core.spec import Api, Example, Spec, caption, info, run, tip, warn
from ui.core.styles import outline_input, outline_input_padding_y
from ui.core.tokens import (
    CONTROL_HEIGHT,
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    disabled_layer,
    state_layer,
)
from ui.input.button import Button

__all__ = ["Input", "Label", "field_label"]

if TYPE_CHECKING:
    from ui.input.number_input import NumberInput

#: 单行输入框的上下内边距。Flet 1.2 的 ``TextField.height`` 不生效，
#: 实际高度由行盒 + ``content_padding`` 撑出；按 :func:`~ui.core.styles.outline_input_padding_y`
#: 反推，让输入框精确落在 32px 基线上，与按钮 / 下拉 / 数字框等高。
INPUT_PADDING_Y = outline_input_padding_y(DEFAULT_FORM_HEIGHT)
#: 装饰高度锁死在 32px：``prefix_icon`` / ``suffix`` 里较高的控件
#: （例如清除按钮、文件图标容器）不会把输入框顶成更高一档。
#: 注意：带 helper / error 时不能下发给 ``size_constraints`` —— Flutter 在
#: 「紧高度 + 副文本」下会把 helper 翻到框上方并把框压扁，此时只靠
#: :data:`INPUT_PADDING_Y` 撑高。
INPUT_CONSTRAINTS = ft.BoxConstraints(
    min_height=DEFAULT_FORM_HEIGHT, max_height=DEFAULT_FORM_HEIGHT
)

#: 字段前缀图标（文件选择那类）：与 body 文字（14）同行，取 md 档 16。
FIELD_ICON_SIZE = ICON_SIZE["md"]
#: 标签与正文同档（14）—— 表单里标签和输入值本来就该一样大。
#: 层级靠**字重**而不是字号：medium 的标签压得住，又不会像 16 那样两行
#: 挤在一起读起来像两个标题。
LABEL_SIZE = FONT_SIZE["body"]
LABEL_WEIGHT = FONT_WEIGHT["medium"]
BORDER_RADIUS = RADIUS["md"]  # 6，与按钮 / 下拉 / 数字框同一档
SPACING = SPACE["2"]  # 标签与输入框之间
#: 横排标签列的默认宽度。150 是按「推送所有远程：」这类**成句**的标签定的 ——
#: Switch / Chip / Checkbox 的标签常常是一句话，收窄就会折行。
#: 整张表单请用 :class:`~ui.layout.form_row.FormRow`：它把这一列收到 96，
#: 因为表单里的标签只是字段名，控件才是要读的内容。
LABEL_WIDTH = 150

#: 必填星号相对自身高度的下移比例。星号字形在字体里贴着字母上沿，和汉字排在同一
#: 基线上时会浮在左上角；拆成独立控件后整行按中线对齐也只能对齐"行框"，星号的
#: 墨迹仍偏上几像素。按 AlibabaPuHuiTi 实测，下移自身高度的 15% 后，星号墨迹的
#: 视觉中心才落在汉字墨迹的中线上。
REQUIRED_MARK_OFFSET = 0.15

def input_content_padding(
    *,
    multiline: bool = False,
    prefix: bool = False,
    suffix: bool = False,
    file_picker: bool = False,
) -> ft.Padding:
    """按前后缀与行数构造 ``TextField`` 的内边距。

    横向给前后缀让位（图标 / 协议 / 清除键贴边，正文保持舒适留白）；
    纵向统一补到 :data:`INPUT_PADDING_Y`，让单行输入框落在 32px 基线上。
    多行由内容撑高，不再补垂直内边距。

    Args:
        multiline: 是否多行输入。
        prefix: 是否带前缀控件。
        suffix: 是否带后缀控件。
        file_picker: 是否为文件 / 目录选择（左侧是固定图标按钮）。

    Returns:
        可直接赋给 ``ft.TextField.content_padding`` 的 :class:`ft.Padding`。
    """
    pad_y = 0 if multiline else INPUT_PADDING_Y
    if file_picker:
        return ft.Padding.only(left=6, right=10, top=pad_y, bottom=pad_y)
    if prefix or suffix:
        return ft.Padding.symmetric(horizontal=10, vertical=pad_y)
    return ft.Padding.symmetric(horizontal=SPACE["3"], vertical=pad_y)


_ALIGN_TO_MAIN: dict[ft.TextAlign, ft.MainAxisAlignment] = {
    ft.TextAlign.START: ft.MainAxisAlignment.START,
    ft.TextAlign.CENTER: ft.MainAxisAlignment.CENTER,
    ft.TextAlign.END: ft.MainAxisAlignment.END,
    ft.TextAlign.JUSTIFY: ft.MainAxisAlignment.SPACE_BETWEEN,
}


def _required_mark() -> ft.Control:
    """必填星号：走 ERROR 角色色，独立成格并与标签文字竖直居中。"""
    return ft.Container(
        content=ft.Text(
            "*",
            size=LABEL_SIZE,
            weight=LABEL_WEIGHT,
            color=ft.Colors.ERROR,
        ),
        offset=ft.Offset(0, REQUIRED_MARK_OFFSET),
    )


def field_label(
    text: str,
    *,
    width: int | None = LABEL_WIDTH,
    required: bool = False,
    align: ft.TextAlign = ft.TextAlign.END,
    colon: bool = True,
    disabled: bool = False,
) -> ft.Control:
    """一行表单标签：星号 + 文案 + 冒号，颜色取次级前景。

    :attr:`Label.v_label` 与 :class:`~ui.layout.form_row.FormRow` 都从这里出 ——
    「自带标签的输入框」和「给原生控件补标签」必须是同一种观感，否则同一张表单里
    会并排出现两种字重、两种颜色，甚至一边有冒号一边没有。

    必填星号不并进文案的 ``TextSpan``：内联排布只能按基线对齐，星号字形贴着字母
    上沿，和汉字并排时明显浮在左上角。这里把星号拆成独立控件放进同一行、按
    ``CENTER`` 竖直对齐，再按 :data:`REQUIRED_MARK_OFFSET` 微调，视觉中心与标签
    文字中线齐平；固定 ``width`` 时文案用宽松伸缩，短标签保持贴近星号右对齐，
    长标签仍在标签列内折行。

    颜色取 ``ON_SURFACE_VARIANT`` 而不是正文色：标签是**指路牌**，填进去的值才是
    内容，两者同色时视线没有落点。
    """
    plain = text.rstrip()
    has_colon = colon and not plain.endswith((":", "："))
    color = disabled_layer() if disabled else ft.Colors.ON_SURFACE_VARIANT

    if not required:
        spans: list[ft.TextSpan] = [ft.TextSpan(text=plain)]
        if has_colon:
            spans.append(ft.TextSpan(text="："))
        return ft.Text(
            spans=spans,
            text_align=align,
            width=width,
            size=LABEL_SIZE,
            weight=LABEL_WEIGHT,
            color=color,
        )

    label = ft.Text(
        f"{plain}：" if has_colon else plain,
        text_align=align,
        size=LABEL_SIZE,
        weight=LABEL_WEIGHT,
        color=color,
    )
    if width is None:
        return ft.Row(
            spacing=0,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[_required_mark(), label],
        )
    # expand_loose：短标签保持自身宽度（星号紧贴文字），超宽标签才在列内折行
    label.expand = 1
    label.expand_loose = True
    return ft.Row(
        width=width,
        spacing=0,
        alignment=_ALIGN_TO_MAIN.get(align, ft.MainAxisAlignment.START),
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[_required_mark(), label],
    )


@ft.observable
@dataclass
class Label:
    label: str | None = None
    label_width: int = LABEL_WIDTH
    is_vertical: bool = False
    is_required: bool = False
    spacing: ft.Number = 10
    run_spacing: ft.Number = 10

    def label_control(self, *, vertical: bool | None = None) -> ft.Control | None:
        """按排版方向渲染标签控件。

        文案与样式统一走 :func:`field_label`；横排补冒号（右对齐时冒号是"值在
        右边"的视觉锚点）并锁一列固定宽度，纵排不锁宽度也不补冒号 —— 标签就在
        控件正上方，冒号只会多一个顿点。``vertical=None`` 跟随 ``is_vertical``；
        窄屏自动纵排时由调用方显式传 ``True``。

        Args:
            vertical: ``True`` 标签在上、``False`` 标签在左；``None`` 取实例设置。
        """
        if self.label is None:
            return None
        stacked = self.is_vertical if vertical is None else bool(vertical)
        return field_label(
            self.label,
            width=None if stacked else self.label_width,
            required=self.is_required,
            align=ft.TextAlign.START if stacked else ft.TextAlign.END,
            colon=not stacked,
            disabled=getattr(self, "disabled", False),
        )

    def label_slot(
        self,
        *,
        vertical: bool | None = None,
        height: float = CONTROL_HEIGHT["md"],
    ) -> ft.Control | None:
        """横向排版时把标签放进至少一整个控件高的垂直居中槽。

        纵向排版原样返回标签；横向用 ``min_height`` 而不是固定高度 —— 单行
        标签精确落在控件中线，多行长标签仍可向下撑开而不被裁切。外层 Row 保持
        START，这样流内展开面板把主体拉高时，标签仍对齐字段本体的首行中线。
        """
        stacked = self.is_vertical if vertical is None else bool(vertical)
        label = self.label_control(vertical=stacked)
        if label is None or stacked:
            return label
        return ft.Container(
            min_height=height,
            content=ft.Row(
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[label],
            ),
        )

    @property
    def v_label(self) -> ft.Control | None:
        """默认排版下的标签控件（``vertical`` 沿用 ``is_vertical``）。"""
        return self.label_control()


@ft.observable
@dataclass
class Input(Label):
    """单行 / 多行文本输入：标签、占位提示、前后缀、帮助与错误文案。

    Args:
        value: 当前值。``None`` 与空串等价，都会显示 ``hint_text``。
        hint_text: 空值时的占位提示，写"应该填什么"，不要写"请输入"。
        helper_text: 输入框下方的常驻说明；有 ``error_text`` 时让位给错误。
        error_text: 校验失败文案；非空时描边走 ``ERROR`` 状态并显示这一行。
        password: 密码框，内容以圆点显示，并可点眼睛临时查看。
        disabled: 整体禁用；``None`` 值仍会以 ``""`` 显示。
        on_change: 文本变化回调，入参是当前文本（``str``）。
        on_submit: 回车时回调，入参是当前文本。
        on_blur: 失焦时回调，入参是当前文本；校验通常挂在这里。
        width: 输入框宽度，默认 500；``None`` 表示铺满父容器可用宽度。
            窄屏（compact 档）下自动把标签移到上方并铺满，不再钉死像素宽度。
    """

    value: int | float | Decimal | str | Path | None = None
    last_value: int | float | Decimal | str | Path | None = None
    hint_text: str | None = None
    multiline: bool = False
    data_type: str = "str"
    step: int | float = 0.01
    width: int | None = 500
    helper_text: str | None = None
    error_text: str | None = None
    password: bool = False
    disabled: bool = False
    #: 文本对齐方式；分页跳页框等窄控件用 ``CENTER``，普通表单保持 ``START``。
    text_align: ft.TextAlign = ft.TextAlign.START
    #: 工具条内嵌的紧凑档：横向内边距收到 4px，保留 32px 高与描边圆角，
    #: 供 Pagination 等窄槽位复用标准 Input，而不是另写一张裸 TextField。
    tight: bool = False
    on_change: Callable[[str], None] | None = None
    on_submit: Callable[[str], None] | None = None
    on_blur: Callable[[str], None] | None = None

    def __post_init__(self) -> None:
        self.last_value = self.value
        # 数字类型（int / float）的实现在 NumberInput 里，这里只持有实例并桥接取值。
        self._num: NumberInput | None = None

    # min_value: ft.Number = -math.inf
    # max_value: ft.Number = math.inf
    @property
    def path(self) -> Path | None:
        if self.value is None or len(str(self.value).strip()) == 0:
            return None
        else:
            return Path(str(self.value).strip().strip('"').strip("'"))

    def _apply_change(self, e: ft.ControlEvent) -> None:
        """文本类输入的回写（数字类型走 :meth:`_on_number_change`）。

        不再占用 ``on_change`` 这个名字：``on_change`` 是公开回调字段。
        """
        self.value = e.data

    def _text(self) -> str:
        return "" if self.value is None else str(self.value)

    def _emit_change(self) -> None:
        """向 ``on_change`` 广播当前文本（空值统一成 ``""``）。"""
        notify_change(self._text(), self.on_change)

    def _on_number_change(self, value: float | None) -> None:
        """NumberInput 的值回写到 ``Input.value``，外部读到的始终是最新值。"""
        self.value = value
        self.last_value = value
        self._emit_change()
        self.notify()

    def _number_ui(self) -> ft.Control:
        """数字类型：渲染交给 :class:`~ui.input.number_input.NumberInput`。

        步进 / 精度 / 范围 / 单位都在那边实现，这里只做「标签参数 + 值」的搬运，
        避免两套数值处理逻辑各自漂移。

        ``NumberInput`` 继承自本模块的 :class:`Label`，所以在函数内延迟导入，
        避免模块级循环依赖。
        """
        from ui.input.number_input import NumberInput

        if self._num is None:
            self._num = NumberInput(
                label=self.label,
                label_width=self.label_width,
                is_vertical=self.is_vertical,
                is_required=self.is_required,
                spacing=self.spacing,
                run_spacing=self.run_spacing,
                value=self.value,
                step=1 if self.data_type == "int" else (self.step or 0.01),
                precision=0 if self.data_type == "int" else None,
                width=self.width,
                hint_text=self.hint_text,
                disabled=self.disabled,
                on_change=self._on_number_change,
            )
        # 外部改了 Input.value 时同步下来；值没变时 set_value 内部直接返回
        self._num.set_value(self.value)
        return self._num.ui()

    async def handle_file_picker(self, e: ft.ControlEvent) -> None:
        self.selected_files = await e.control.pick_files(allow_multiple=False)
        if self.selected_files is not None and len(self.selected_files) > 0:
            self.value = str(self.selected_files[0].path)
            self._emit_change()

    @ft.component
    def ui(
        self,
        prefix: ft.Control | None = None,
        suffix: ft.Control | None = None,
        prefix_icon: ft.Control | None = None,
    ) -> ft.Control:
        """构建输入控件。

        数字类型（``data_type="int"/"float"``）直接交给
        :class:`~ui.input.number_input.NumberInput`，``prefix`` / ``suffix`` /
        ``prefix_icon`` 只对文本与文件类型生效 —— 数字框的单位请用
        ``NumberInput`` 的 ``prefix`` / ``suffix`` 字符串参数。
        """
        compact = use_compact()
        use_t()  # 订阅语言：文件 / 目录按钮的 tooltip 跟着切
        if self.data_type == "int" or self.data_type == "float":
            return self._number_ui()

        # 前后缀统一进装饰器的 icon 槽位（prefix_icon / suffix_icon）：
        # 1. inline prefix / suffix 在 Flutter 里跟随聚焦态显隐，未聚焦时整段消失；
        #    icon 槽位始终可见；
        # 2. inline 前缀按文字基线对齐，16px 图标会被顶到行盒上方约 4px；icon 槽位
        #    由 InputDecorator 垂直居中；
        # 3. 去掉 icon 槽位默认 48px 最小宽，按内容宽度收紧，不挤占 32px 控件空间。
        slot_constraints = ft.BoxConstraints(
            min_width=0,
            min_height=0,
            max_height=CONTROL_HEIGHT["md"],
        )
        prefix_icon_size_constraints: ft.BoxConstraints | None = None
        suffix_icon_size_constraints: ft.BoxConstraints | None = None
        suffix_icon: ft.Control | None = None
        def centering_slot(control: ft.Control, pad: ft.Padding) -> ft.Container:
            """把前后缀装进 32px 高的居中槽：宽度按内容收紧，高度占满以垂直居中。"""
            return ft.Container(
                height=CONTROL_HEIGHT["md"],
                padding=pad,
                content=ft.Row(
                    tight=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[control],
                ),
            )

        if prefix is not None and prefix_icon is None:
            prefix_icon = centering_slot(
                prefix,
                ft.Padding.only(left=SPACE["3"], right=SPACE["2"]),
            )
            prefix = None
            prefix_icon_size_constraints = slot_constraints
        suffix_icon: ft.Control | None = None
        if suffix is not None:
            suffix_icon = centering_slot(
                suffix,
                ft.Padding.only(left=SPACE["2"], right=SPACE["3"]),
            )
            suffix = None
            suffix_icon_size_constraints = slot_constraints

        keyboard_type: ft.KeyboardType = ft.KeyboardType.TEXT
        content_padding = input_content_padding(
            multiline=self.multiline,
            prefix=prefix is not None,
            suffix=suffix is not None,
            file_picker=self.data_type in ("file", "dir"),
        )
        if self.tight and not self.multiline and prefix is None and suffix is None:
            # 窄槽位（分页跳页框等）复用标准 Input：高度 / 圆角 / 填色都不变，
            # 只把左右留白从 12 收到 4，48px 宽也能完整放下 3~4 位页码。
            content_padding = ft.Padding.symmetric(
                horizontal=SPACE["1"], vertical=INPUT_PADDING_Y
            )
        if self.data_type == "file" or self.data_type == "dir":
            is_pick, set_is_pick = ft.use_state(False)

            async def handle_file_picker(e: ft.ControlEvent) -> None:
                selected_files = await v_file_picker.pick_files(allow_multiple=False)
                if selected_files is not None and len(selected_files) > 0:
                    self.value = str(selected_files[0].path)
                    self._emit_change()
                    # 选完文件立刻重绘，否则框里还是旧路径（取值成功但界面不动）
                    self.notify()

            async def handle_dir_picker(e: ft.ControlEvent) -> None:
                seleted_dir = await v_file_picker.get_directory_path()
                if seleted_dir is not None:
                    self.value = str(seleted_dir)
                    self._emit_change()
                    self.notify()

            v_file_picker = ft.FilePicker()
            # NOTE: prefix的话，需要移到上面才会显示
            prefix_icon = ft.Container(
                content=ft.Icon(
                    icon=ft.Icons.FILE_OPEN_OUTLINED
                    if self.data_type == "file"
                    else ft.Icons.FOLDER_OPEN_OUTLINED,
                    size=FIELD_ICON_SIZE,
                    color=ft.Colors.PRIMARY if not self.disabled else disabled_layer(),
                ),
                tooltip=t(
                    "ui.common.pick_file"
                    if self.data_type == "file"
                    else "ui.common.pick_dir"
                ),
                on_click=None
                if self.disabled
                else handle_file_picker
                if self.data_type == "file"
                else handle_dir_picker,
                bgcolor=state_layer("hover", role=ft.Colors.PRIMARY)
                if is_pick and not self.disabled
                else None,
                # e.data 是 "true"/"false" 字符串，直接塞进 state 会让"离开"也被当成 True
                on_hover=None
                if self.disabled
                else lambda e: set_is_pick(truthy(e.data)),
                border_radius=ft.BorderRadius(
                    top_left=BORDER_RADIUS,
                    top_right=0,
                    bottom_left=BORDER_RADIUS,
                    bottom_right=0,
                ),
            )

        def _on_change(e: ft.ControlEvent) -> None:
            self._apply_change(e)
            self._emit_change()
            self.notify()

        def _on_submit(e: ft.ControlEvent) -> None:
            if self.on_submit is not None:
                self.on_submit(self._text())

        def _on_blur(e: ft.ControlEvent) -> None:
            if self.on_blur is not None:
                self.on_blur(self._text())

        vertical, fill = adaptive_field(self.is_vertical, self.width, compact=compact)
        has_message = bool(self.helper_text or self.error_text)
        v_ui = ft.TextField(
            value=self._text(),
            cursor_color=ft.Colors.PRIMARY,
            selection_color=ft.Colors.with_opacity(0.24, ft.Colors.PRIMARY),
            hover_color=state_layer("hover", role=ft.Colors.PRIMARY),
            border=outline_input(
                BORDER_RADIUS, ft.Colors.OUTLINE_VARIANT, ft.Colors.PRIMARY
            ),
            cursor_width=1,
            hint_text=self.hint_text,
            helper=self.helper_text,
            error=self.error_text,
            multiline=self.multiline,
            min_lines=3 if self.multiline else None,
            # 描边 + 透明底。铺 ``SURFACE_CONTAINER_HIGHEST`` 会出问题：那是 M3
            # 里最重的一档容器色，在中性表面下就成了一块灰 —— 和卡片底、
            # 和旁边的只读框全糊在一起，边界只剩一圈比它更淡的线。
            filled=False,
            # 显式 dense + 内边距 + 装饰约束：Flet 1.2 忽略 TextField.height，
            # 这三者一起把单行框稳定钉在 DEFAULT_FORM_HEIGHT，不随前后缀漂移。
            # 带 helper / error 时放弃紧约束（见 INPUT_CONSTRAINTS 注释）。
            dense=True,
            content_padding=content_padding,
            size_constraints=(
                None if self.multiline or has_message else INPUT_CONSTRAINTS
            ),
            text_align=self.text_align,
            keyboard_type=keyboard_type,
            suffix=suffix,
            suffix_icon=suffix_icon,
            suffix_icon_size_constraints=suffix_icon_size_constraints,
            prefix=prefix,
            prefix_icon=prefix_icon,
            prefix_icon_size_constraints=prefix_icon_size_constraints,
            password=self.password,
            can_reveal_password=self.password,
            disabled=self.disabled,
            on_change=None if self.disabled else _on_change,
            on_submit=None if self.disabled else _on_submit,
            on_blur=None if self.disabled else _on_blur,
            width=None if fill else self.width,
        )
        label = self.label_control(vertical=vertical)
        if label is None:
            return ft.Row(controls=[ft.Container(expand=True, content=v_ui)]) if fill else v_ui
        if vertical:
            return ft.Column(
                controls=[label, v_ui],
                spacing=SPACE["1"],
                # 铺满模式下纵向拉伸，字段接收父容器的完整宽度
                horizontal_alignment=(
                    ft.CrossAxisAlignment.STRETCH
                    if fill
                    else ft.CrossAxisAlignment.START
                ),
            )
        if fill:
            return ft.Row(
                controls=[label, ft.Container(expand=True, content=v_ui)],
                spacing=SPACING,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        # 固定宽模式保留原来的 标签列 + 输入框 + 间距 总宽
        fixed = self.label_width + int(self.width or 0) + SPACING
        return ft.Row(
            controls=[label, v_ui],
            spacing=SPACING,
            # 32 高的输入框要跟标签的中线对齐；默认 START 时标签会浮在框顶
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            width=fixed,
        )


# ---------------------------------------------------------------------------
# 示例
# ---------------------------------------------------------------------------


@ft.component
def _basic() -> ft.Control:
    """标签 + 占位提示 + 帮助文字；密码框是同一套输入框的另一种形态。"""
    username = ft.use_memo(
        lambda: Input(
            label="用户名",
            hint_text="6-20 位字母或数字",
            helper_text="登录后不可修改",
            is_required=True,
            width=300,
        ),
        [],
    )
    password = ft.use_memo(
        lambda: Input(
            label="密码",
            hint_text="至少 8 位",
            password=True,
            width=300,
        ),
        [],
    )
    return ft.Column(
        spacing=14,
        controls=[
            username.ui(),
            password.ui(),
            caption(
                f"用户名「{username.value or ''}」 · 密码 {len(str(password.value or ''))} 位"
            ),
        ],
    )


@ft.component
def _affixes() -> ft.Control:
    """前缀给语义（搜索图标 / 协议），后缀做清除 —— 都长在框里，不额外占一行。"""
    keyword = ft.use_memo(
        lambda: Input(label="关键词", hint_text="搜索项目名称", width=320),
        [],
    )
    site = ft.use_memo(
        lambda: Input(label="站点", hint_text="example", width=320),
        [],
    )

    def clear(_e: ft.ControlEvent) -> None:
        keyword.value = ""
        keyword.notify()

    # 没内容时不显示清除键：一个点了没反应的叉，比没有更差
    suffix = (
        ft.IconButton(
            icon=ft.Icons.CLOSE,
            icon_size=14,
            width=24,
            height=24,
            tooltip="清空",
            style=ft.ButtonStyle(padding=ft.Padding.all(0)),
            on_click=clear,
        )
        if keyword.value
        else None
    )

    return ft.Column(
        spacing=14,
        controls=[
            keyword.ui(
                prefix=ft.Icon(
                    ft.Icons.SEARCH, size=16, color=ft.Colors.ON_SURFACE_VARIANT
                ),
                suffix=suffix,
            ),
            site.ui(
                prefix=ft.Text(
                    "https://",
                    size=FONT_SIZE["small"],
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                suffix=ft.Text(
                    ".com", size=FONT_SIZE["small"], color=ft.Colors.ON_SURFACE_VARIANT
                ),
            ),
            caption("前缀写协议或图标；后缀只做展示与清空，不进入 value。"),
        ],
    )


def _email_input() -> Input:
    field = Input(
        label="邮箱",
        hint_text="name@example.com",
        helper_text="用于接收通知",
        is_required=True,
        width=300,
    )

    def check(_value: str = "") -> None:
        text = str(field.value or "").strip()
        if not text:
            field.error_text = "请填写邮箱"
        elif "@" not in text or "." not in text.rsplit("@", 1)[-1]:
            field.error_text = "邮箱格式不正确"
        else:
            field.error_text = None
        field.notify()  # type: ignore[attr-defined]

    # 失焦与回车各校验一次；边敲边报错会把用户按在错误里
    field.on_blur = check
    field.on_submit = check
    return field


def _staff_input() -> Input:
    field = Input(label="工号", hint_text="A-1024", width=300)

    def check(_value: str = "") -> None:
        text = str(field.value or "").strip()
        field.error_text = None if text.upper().startswith("A-") else "工号以 A- 开头"
        field.notify()  # type: ignore[attr-defined]

    field.on_blur = check
    field.on_submit = check
    return field


@ft.component
def _validation() -> ft.Control:
    """校验失败态：错误文案走 ERROR 角色色，描边同时切成错误色。"""
    email = ft.use_memo(_email_input, [])
    staff = ft.use_memo(_staff_input, [])

    def reset(_e: ft.ControlEvent) -> None:
        for field in (email, staff):
            field.value = ""
            field.error_text = None
            field.notify()  # type: ignore[attr-defined]

    return ft.Column(
        spacing=14,
        controls=[
            email.ui(),
            staff.ui(),
            ft.Row(
                controls=[Button("重置", plain=True, on_click=reset)],
            ),
            caption("失焦或回车才校验：空值报「请填写邮箱」，缺域名报格式错误。"),
        ],
    )


_BASIC_CODE = """username = Input(
    label="用户名",
    hint_text="6-20 位字母或数字",
    helper_text="登录后不可修改",
    is_required=True,
    width=300,
    on_change=lambda text: print("输入：", text),   # 收到纯字符串
)
Column([username.ui()])"""

_AFFIX_CODE = """def clear(_e):
    keyword.value = ""
    keyword.notify()

keyword = Input(label="关键词", hint_text="搜索项目名称", width=320)
Column([
    keyword.ui(
        prefix=ft.Icon(ft.Icons.SEARCH, size=16),
        suffix=ft.IconButton(icon=ft.Icons.CLOSE, icon_size=14, on_click=clear),
    ),
])"""

_VALIDATION_CODE = """email = Input(
    label="邮箱", hint_text="name@example.com", is_required=True, width=300,
)

def validate(_value: str = "") -> None:
    text = str(email.value or "").strip()
    if not text:
        email.error_text = "请填写邮箱"
    elif "@" not in text or "." not in text.rsplit("@", 1)[-1]:
        email.error_text = "邮箱格式不正确"
    else:
        email.error_text = None
    email.notify()

email.on_blur = validate      # 离开输入框
email.on_submit = validate    # 回车"""


SPEC = Spec(
    name="Input",
    summary="单行文本输入：标签、占位提示、前后缀，以及失焦时的校验。",
    definition=(
        "文本框负责收一段自由文本。它把标签排版、32px 基线与四种描边状态一起收进"
        "组件，表单里并排的字段才不会一行高一行矮。值始终落在 ``value`` 上，改动"
        "即回写，调用方不需要从事件对象里再取一次。错误文案不是另贴一行红字，而是"
        "交给输入框自己的 error 行 —— 边框、文案、间距一起进入失败态。"
    ),
    anatomy=[
        ("标签", "左侧或上方，冒号自动补；必填只在标签前加一枚星号，不另占一行。"),
        ("输入框", "默认 32px 高、6px 圆角、1px 描边；聚焦转主色，失败转错误色。"),
        (
            "占位提示",
            "空值时才出现，写清格式（「6-20 位字母或数字」），而不是重复标签。",
        ),
        (
            "前后缀",
            "前缀放图标或协议（https://），后缀放单位或清除键；它们不进入 value。",
        ),
        (
            "帮助 / 错误行",
            "输入框下方一行小字：常态是帮助，校验失败时换成错误并改用错误色。",
        ),
    ],
    when=[
        "用户名、邮箱、标题这类自由文本，长度或格式需要提示",
        "表单里要一列左标签、右输入框的整齐排版",
        "需要在框内提示输入范围（域名前缀、搜索图标、清空键）",
    ],
    avoid=[
        "数字、金额、百分比：用 NumberInput，它有步进、精度和范围夹紧",
        "只能在几个固定值里选：用 SelectBox / Radio，文本框会让人以为可以随便填",
        "需要边输入边筛选的弹层选择：用 SelectBox / MultiSelect，别自己拼下拉",
    ],
    examples=[
        Example(
            "基础与密码",
            _basic,
            hint="标签、占位提示、帮助文字各一层；密码框复用同一个组件，眼睛可临时查看。",
            code=_BASIC_CODE,
        ),
        Example(
            "前后缀与清除",
            _affixes,
            hint="前缀给语义，后缀放清除键；没有内容时清除键不出现，避免空点。",
            code=_AFFIX_CODE,
        ),
        Example(
            "失焦校验",
            _validation,
            hint="空值与格式错误分别给文案；修正后再次失焦即恢复常态。",
            code=_VALIDATION_CODE,
        ),
    ],
    api=[
        Api(
            "value",
            "str | int | float | Path | None",
            "None",
            "当前值；改动即回写，读它就是最新文本",
        ),
        Api("label", "str | None", "None", "标签文案；冒号自动补，自带冒号不重复"),
        Api(
            "data_type",
            "str",
            "'str'",
            "str / int / float / file / dir；数字类型转交 NumberInput",
        ),
        Api(
            "hint_text", "str | None", "None", "空值时的占位提示，写格式而非「请输入」"
        ),
        Api("helper_text", "str | None", "None", "框下常驻说明；有错误时让位给错误"),
        Api("error_text", "str | None", "None", "失败文案；非空时描边切成错误色"),
        Api("password", "bool", "False", "密码框，圆点显示并带「眼睛」临时查看"),
        Api(
            "width",
            "int | None",
            "500",
            "输入框宽度；None 铺满父容器，compact 档自动纵排并铺满",
        ),
        Api("label_width", "int", "150", "横排时标签列宽；一列表单项靠它对齐"),
        Api("is_required", "bool", "False", "标签前加星号；校验仍由调用方决定"),
        Api(
            "on_change",
            "Callable[[str], None] | None",
            "None",
            "文本变化回调，入参是当前文本（``str``）",
        ),
        Api(
            "on_submit",
            "Callable[[str], None] | None",
            "None",
            "回车提交回调，入参为当前文本",
        ),
        Api(
            "on_blur",
            "Callable[[str], None] | None",
            "None",
            "失焦回调，入参为当前文本；回车校验用 on_submit，签名相同",
        ),
    ],
    notes=[
        info(
            "输入框本体始终锁定 32px 高，和按钮、下拉框、数字框对齐；"
            "helper / error 排在框体下方，不会把输入框顶高，也不会被裁掉。"
        ),
        tip(
            "校验挂在 on_blur / on_submit，而不是 on_change。边敲边报错会让用户"
            "在还没输完时就看到失败；失焦才判定，符合「填完这一格」的心理节奏。"
        ),
        warn(
            "数字类型别指望这里的 prefix / suffix：data_type 是 int / float 时"
            "整段渲染交给 NumberInput，单位请用它自己的 prefix / suffix。"
        ),
    ],
    tags=("输入", "文本框", "input", "textfield", "表单"),
)


if __name__ == "__main__":
    run(SPEC)
