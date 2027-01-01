"""下拉选择 (SelectBox) —— 单选、可输入筛选，值落在 value 上。

下拉解决的是「选项太多，摆不下」。收起时只占一行，展开才铺出候选列表；选项超过
七八个、或者标签长到一行放不下时，它比一排单选点更省地方。``editable`` 打开后
可以直接在框里打字筛选（按文本忽略大小写匹配），候选多时不用滚着找。

值只有一个 ``value``：``None`` 表示未选，空态显示占位文案；选中项回填进框里，
调用方读 ``value`` 就是最新结果，不需要解析事件对象。

用法::

    city = SelectBox(label="城市", options=["北京", "上海", "广州"], value="上海")
    Column([city.ui()])
    print(city.value)
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import flet as ft

from ui.core.events import notify_change
from ui.core.i18n import t, use_t
from ui.core.icons import PANEL_CLOSE, PANEL_OPEN
from ui.core.responsive import adaptive_field, use_compact
from ui.core.spec import Api, Example, Spec, caption, info, run, tip, warn
from ui.core.styles import INPUT_RADIUS, menu_surface, outline_input
from ui.core.tokens import CONTROL_HEIGHT, FONT_SIZE, ICON_SIZE, SPACE
from ui.input.button import Button
from ui.input.input import Label
from ui.input.panel_field import DISABLED_FG

__all__ = ["SelectBox", "SelectOption"]

#: 框内左右留白：文字与箭头各自贴着它，不为箭头额外留一条。
PADDING = 10
#: 与输入框同高 —— 放在同一行表单里不能出现"台阶"。
#: 写死 42 就比 Input 的 32 高出一截。
INPUT_HEIGHT = CONTROL_HEIGHT["md"]
#: 默认宽度：下拉框不跟着最长选项撑开 —— 一个「中华人民共和国…」的选项
#: 会把整行表单顶出容器，而候选的完整文本在弹层里本来就能读到。
DEFAULT_WIDTH = 240
#: 标签与框之间：与 :class:`~ui.input.input.Input` 同一档，横排才能对齐。
SPACING = SPACE["2"]
#: 箭头尺寸：与 MultiSelect 的尾部箭头同一档（ICON_SIZE lg = 18）。
ARROW_SIZE = ICON_SIZE["lg"]
TEXT_SIZE = FONT_SIZE["body"]


@ft.control
class SelectOption(ft.DropdownOption):
    """下拉选项：与 :class:`flet.DropdownOption` 同构，key 是值、text 是显示文本。"""


@ft.observable
@dataclass
class SelectBox(Label):
    """下拉选择：单选，可输入筛选，值落在 ``value`` 上。

    Args:
        value: 选中项的 key；``None`` 表示未选，框里显示 ``hint_text``。
        options: 候选；字符串的文本即 key，``SelectOption`` 可让值与显示文本分家。
        dense: 紧凑排布，一行表单里不额外撑高度。
        filled: 是否铺底色；默认描边 + 透明底，和输入框、多选下拉保持一致。
        editable: 允许在框里打字筛选；关闭后只能点选。
        hint_text: 未选时的占位文案；留空跟随界面语言（请选择 / Select…）。
        label: 标签。默认放在框的**左侧**、右对齐（与 ``Input``、``FormRow``
            同一套排版）；``is_vertical=True`` 时改到框的上方。
        is_vertical: 标签放到框上方而不是左侧 —— 窄容器、设置项这类场景用。
        width: 框与弹层宽度；``None`` 表示吃掉剩余宽度（放进 ``FormRow``
            或拉伸的 Column 时用），默认 240 以免长选项把一行撑开。
        disabled: 禁用：框和箭头一起降灰，不响应点击。
        on_change: 选中变化回调，入参是最新的 ``value``（``str | None``）。
        on_change_event: ``on_change`` 的 deprecated 兼容别名，仍接收原始
            ``ft.ControlEvent``（旧行为）；新代码请用 ``on_change``。
    """

    value: str | None = None
    options: list[str | ft.DropdownOption] = field(default_factory=list)
    dense: bool = True
    filled: bool = False
    editable: bool = True
    hint_text: str | None = None
    width: int | None = DEFAULT_WIDTH
    disabled: bool = False
    #: 工具条内嵌的紧凑档：左 4 / 右 0、箭头 16px，76px 宽也能完整显示
    #: 两位数字；分页器「每页条数」直接复用它而不是另写裸 Dropdown。
    tight: bool = False
    on_change: Callable[[str | None], None] | None = None
    #: ``on_change`` 之前的「收原始事件」行为，保留为 deprecated 别名。
    on_change_event: Callable[[ft.ControlEvent], None] | None = None

    def _apply_change(self, e: ft.ControlEvent) -> None:
        """把选中的 key 写回 ``value``；没选时归 ``None`` 而不是空串。"""
        self.value = getattr(e.control, "value", None) or None
        self._emit_change(e)

    def _emit_change(self, e: ft.ControlEvent) -> None:
        """触发 ``on_change``（值）与兼容别名 ``on_change_event``（原始事件）。"""
        notify_change(self.value, self.on_change)
        if self.on_change_event is not None:
            self.on_change_event(e)

    def _dropdown_options(self) -> list[ft.DropdownOption]:
        """把字符串 / 选项对象统一成 ``DropdownOption``。"""
        out: list[ft.DropdownOption] = []
        for option in self.options:
            if isinstance(option, ft.DropdownOption):
                out.append(option)
            elif isinstance(option, str):
                out.append(ft.DropdownOption(key=option, text=option))
            else:
                out.append(ft.DropdownOption(key=str(option), text=str(option)))
        return out

    def _field(
        self,
        *,
        fill: bool,
        expand: bool,
        on_select: Callable[[ft.ControlEvent], None],
    ) -> ft.Dropdown:
        """输入框本体：原生 ``Dropdown``，展开 / 收起箭头也由它自己画。

        flet 1.2 在给了 ``height`` 之后把尾部箭头和文字一起居中（旧版那个
        偏到右下角的槽位已经修好），所以图标直接交给 ``trailing_icon`` /
        ``selected_trailing_icon``，不再另叠一层 ``Stack`` 手画。

        ``fill`` 时不写宽度：放进拉伸的父级（Column STRETCH）或带 ``expand``
        的 Row 里，它自己就铺满（1.2 的“贴父容器”行为）；``expand`` 只在
        Row 里用 —— 在 Column 里它拉的是纵向高度。
        """
        icon_color = (
            DISABLED_FG if self.disabled else ft.Colors.ON_SURFACE_VARIANT
        )
        arrow_size = ICON_SIZE["md"] if self.tight else ARROW_SIZE
        field_padding = (
            ft.Padding.only(left=SPACE["1"], right=0)
            if self.tight
            else ft.Padding.symmetric(horizontal=PADDING)
        )
        return ft.Dropdown(
            value=self.value,
            options=self._dropdown_options(),
            width=None if fill else self.width,
            expand=expand,
            height=INPUT_HEIGHT,
            text_size=TEXT_SIZE,
            dense=self.dense,
            filled=self.filled,
            disabled=self.disabled,
            hint_text=self.hint_text or t("ui.common.placeholder"),
            # 可编辑与筛选是一件事的两半：只开 editable，输入不会过滤候选；
            # 只开 enable_filter，框根本没法聚焦输入。
            editable=self.editable,
            enable_filter=self.editable,
            # 给了 height 之后只有左右内边距生效，文字在框里垂直居中（1.2）。
            content_padding=field_padding,
            trailing_icon=ft.Icon(PANEL_OPEN, size=arrow_size, color=icon_color),
            selected_trailing_icon=ft.Icon(
                PANEL_CLOSE, size=arrow_size, color=icon_color
            ),
            # 描边走角色色：GREY_200 这种定值在深色主题下是一块亮灰
            border=outline_input(
                INPUT_RADIUS, ft.Colors.OUTLINE_VARIANT, ft.Colors.PRIMARY
            ),
            menu_style=menu_surface(),
            on_select=on_select,
        )

    @ft.component
    def ui(self) -> ft.Control:
        """渲染下拉框：可选标签 + 一行输入区 + 可展开的候选列表。"""
        use_t()  # 订阅语言：默认占位文案跟着切

        def _on_select(e: ft.ControlEvent) -> None:
            self._apply_change(e)
            self.notify()  # type: ignore[attr-defined]

        # compact 档自动纵排并铺满；``width=None`` 在宽屏下也是铺满剩余宽度。
        compact = use_compact()
        vertical, fill = adaptive_field(self.is_vertical, self.width, compact=compact)
        label = self.label_control(vertical=vertical)

        if label is None:
            if not fill:
                return self._field(fill=False, expand=False, on_select=_on_select)
            return ft.Row(
                controls=[self._field(fill=True, expand=True, on_select=_on_select)]
            )
        if vertical:
            return ft.Column(
                controls=[
                    label,
                    self._field(fill=fill, expand=False, on_select=_on_select),
                ],
                spacing=SPACE["1"],
                horizontal_alignment=(
                    ft.CrossAxisAlignment.STRETCH
                    if fill
                    else ft.CrossAxisAlignment.START
                ),
            )
        # 横排：标签在左、框在右，和 Input / FormRow 同一套排版。
        # 不用 Dropdown 自带的浮动 label —— 那个标签会浮到边框上，
        # 和旁边同样"左标签"的输入框排在一起，一个浮一个不浮，像两种控件。
        v_ui = self._field(fill=fill, expand=fill, on_select=_on_select)
        return ft.Row(
            controls=[label, v_ui],
            spacing=SPACING,
            # 框要和标签中线对齐，否则标签浮在框顶
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            width=None if fill else self.label_width + SPACING + (self.width or 0),
        )


# ---------------------------------------------------------------------------
# 示例
# ---------------------------------------------------------------------------


@ft.component
def _basic() -> ft.Control:
    """直接打字就能筛：输入「杭」只剩杭州，回填的是选中项的 key。"""
    city, set_city = ft.use_state("上海")
    return ft.Column(
        spacing=12,
        controls=[
            SelectBox(
                label="城市",
                options=["北京", "上海", "广州", "深圳", "杭州", "成都"],
                value=city,
                width=220,
                on_change=set_city,
            ).ui(),
            caption(f"当前值：{city or '未选'}（可直接输入关键字筛选）"),
        ],
    )


@ft.component
def _many() -> ft.Control:
    """值与显示文本分开：框里读「华东 · 上海」，提交的是 sh。"""
    region, set_region = ft.use_state("sh")
    return ft.Column(
        spacing=12,
        controls=[
            SelectBox(
                label="常驻城市",
                options=[
                    SelectOption("bj", "华北 · 北京"),
                    SelectOption("sh", "华东 · 上海"),
                    SelectOption("gz", "华南 · 广州"),
                    SelectOption("sz", "华南 · 深圳"),
                    SelectOption("hz", "华东 · 杭州"),
                    SelectOption("cd", "西南 · 成都"),
                    SelectOption("wh", "华中 · 武汉"),
                    SelectOption("xa", "西北 · 西安"),
                    SelectOption("sy", "东北 · 沈阳"),
                    SelectOption("nj", "华东 · 南京"),
                    SelectOption("tj", "华北 · 天津"),
                    SelectOption("cq", "西南 · 重庆"),
                    SelectOption("cs", "华中 · 长沙"),
                    SelectOption("km", "西南 · 昆明"),
                    SelectOption("fz", "华东 · 福州"),
                    SelectOption("hf", "华东 · 合肥"),
                ],
                value=region,
                width=240,
                on_change=set_region,
            ).ui(),
            caption(f"提交的值：{region or '未选'}（显示文本不进 value）"),
        ],
    )


@ft.component
def _disabled_and_empty() -> ft.Control:
    """禁用只看不改；空态靠占位文案说清「还没选」，并给一个清空入口。"""
    project, set_project = ft.use_state(None)
    dept = SelectBox(
        label="所属部门",
        options=["研发中心", "设计中心", "市场部"],
        value="研发中心",
        disabled=True,
        width=220,
    )

    def clear(_e: ft.ControlEvent) -> None:
        set_project(None)

    return ft.Column(
        spacing=12,
        controls=[
            dept.ui(),
            SelectBox(
                label="负责项目",
                options=["数据中台", "客户门户", "计费系统"],
                value=project,
                width=220,
                on_change=set_project,
            ).ui(),
            Button("清空负责项目", plain=True, on_click=clear),
            caption(f"禁用项的值仍可读：{dept.value}；空态：{project or '未选'}"),
        ],
    )


_BASIC_CODE = """city = SelectBox(
    label="城市",
    options=["北京", "上海", "广州", "深圳", "杭州", "成都"],
    value="上海",
)
Column([city.ui(), Text(f"当前：{city.value}")])"""

_MANY_CODE = """SelectBox(
    label="常驻城市",
    options=[
        SelectOption("sh", "华东 · 上海"),   # key 提交，text 显示
        SelectOption("gz", "华南 · 广州"),
    ],
    value="sh",
).ui()"""


SPEC = Spec(
    name="SelectBox",
    summary="单选下拉：收起只占一行，展开才铺候选，还能直接打字筛选。",
    definition=(
        "下拉框把候选列表折进一行里，只在需要时展开 —— 选项超过七八个、或者标签长到"
        "一行放不下时，它比摊开的单选点省地方。值只有一个 ``value``：未选为 ``None``，"
        "选中后回填进框里。``editable`` 打开时可以直接在框内输入筛选，省掉在长列表里"
        "滚动查找的那几步。"
    ),
    anatomy=[
        (
            "标签",
            "框的左侧、右对齐并补冒号（与 Input 一致）；is_vertical 时挪到框上方。",
        ),
        ("输入区", "42px 高、6px 圆角、1px 描边；聚焦转主色，禁用整体降灰。"),
        ("选中值", "选中项回填进框里；未选时显示占位文案（默认跟随界面语言）。"),
        ("筛选输入", "editable 打开后可直接打字，候选按文本忽略大小写过滤。"),
        ("候选弹层", "点箭头或框展开，宽度与输入框同宽，超出屏幕高度时内部滚动。"),
        (
            "展开箭头",
            "固定在最右侧、按框中线摆正，悬浮时正好落在框内那圈浅灰圆心上；"
            "禁用时一起变灰 —— 灰箭头已经在说「点不开」。",
        ),
    ],
    when=[
        "选项超过七八个，摊开会把表单撑得很长",
        "选项文本较长（城市、部门、项目名），一行放不下几个",
        "候选多到需要输入关键字筛选（省份、物料、客户）",
    ],
    avoid=[
        "两三个短选项：用 Radio，多一次展开就多一次点击",
        "允许同时选多个：用 MultiSelect，单选下拉选第二个会替换第一个",
        "选项之间需要逐条比较说明：用 RadioCard，弹层里读不到那么多文字",
    ],
    examples=[
        Example(
            "基础下拉",
            _basic,
            hint="六个城市，输入「杭」即可筛出杭州；选中后 value 立刻回写。",
            code=_BASIC_CODE,
        ),
        Example(
            "大量选项",
            _many,
            hint="十六个候选，值与显示文本分开：框里读「华东 · 上海」，value 是 sh。",
            code=_MANY_CODE,
        ),
        Example(
            "禁用与空态",
            _disabled_and_empty,
            hint="禁用项保留选中值但点不开；空态显示占位文案，可用按钮清空。",
        ),
    ],
    api=[
        Api("value", "str | None", "None", "选中项的 key；None 表示未选，显示占位"),
        Api(
            "options",
            "list[str | ft.DropdownOption]",
            "[]",
            "候选；字符串的文本即 key，用 SelectOption 可分离值与文本",
        ),
        Api("editable", "bool", "True", "允许在框里打字筛选；关掉只能点选"),
        Api("hint_text", "str | None", "None", "未选时的占位文案；留空跟随界面语言"),
        Api("label", "str | None", "None", "标签文案；横排右对齐补冒号，纵排在上方"),
        Api(
            "label_width",
            "int",
            "150",
            "横排时标签列宽，一列表单项靠它对齐（取自 Label）",
        ),
        Api(
            "width",
            "int | None",
            "240",
            "框与弹层宽度；None 吃掉剩余宽度，compact 档自动纵排并铺满",
        ),
        Api("dense", "bool", "True", "紧凑排布，避免一行表单被撑高"),
        Api("filled", "bool", "False", "是否铺底色；默认描边 + 透明底"),
        Api("disabled", "bool", "False", "禁用：框与箭头一起降灰，不响应点击"),
        Api(
            "on_change",
            "Callable[[str | None], None] | None",
            "None",
            "选中变化回调，入参是最新的 value（未选为 None）",
        ),
        Api(
            "on_change_event",
            "Callable[[ControlEvent], None] | None",
            "None",
            "on_change 的 deprecated 兼容别名，仍接收原始 flet 事件",
        ),
    ],
    notes=[
        tip(
            "``editable`` 与筛选必须一起给：只开 editable，输入不会过滤候选；"
            "只开 enable_filter，框根本没法聚焦输入。"
        ),
        info(
            "``on_change`` 收到的是归一后的 ``value``（清空为 ``None``）；"
            "需要原始事件对象时用 deprecated 别名 ``on_change_event``。"
        ),
        warn(
            "``value`` 必须是某个选项的 key。传了候选里没有的值，框里会是空的 ——"
            "Flutter 侧按 key 匹配，匹配不到就不显示。"
        ),
    ],
    tags=("下拉", "选择器", "select", "dropdown", "表单"),
)


if __name__ == "__main__":
    run(SPEC)
