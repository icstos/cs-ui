"""按钮 (Button) —— 实心 / 描边 / 轻底 / 文字四款，带语义色、尺寸与轻量动效。

``style_type`` 决定语义色，``variant`` 决定视觉款式，两者可以自由组合。
不传 ``variant`` 时保留原有推断：DEFAULT 是文字按钮，``plain=True`` 是描边，
其余有色按钮是实心。``size`` 一次配齐高度、字号、图标与内边距。

默认无投影；悬停、聚焦与按下使用统一的 150ms ease-out 状态过渡（motion.state），
圆角按钮在按下时轻微收圆，反馈跟手但不改变布局尺寸。

用法::

    Button("保存", style_type=StyleType.PRIMARY)
    Button("取消", style_type=StyleType.PRIMARY, variant=ButtonVariant.OUTLINE)
    Button("已完成", style_type=StyleType.SUCCESS, variant=ButtonVariant.SOFT)
    Button("了解更多", size=ButtonSize.SMALL)
"""

from __future__ import annotations

import asyncio
from dataclasses import field

import flet as ft

from ui.core import fonts
from ui.core.constants import ButtonShape, ButtonSize, ButtonVariant, StyleType
from ui.core.doc import Api, Example, Spec, caption, info, run, tip, warn
from ui.core.motion import duration_of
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
from ui.feedback._look import feedback_style

__all__ = ["Button"]

BORDER_RADIUS = RADIUS["md"]  # 6，与输入框一致
BUTTON_HEIGHT = CONTROL_HEIGHT["md"]  # 与输入框同高，一行表单里不会参差
#: 按钮内图标：比正文（14）大一档，与字排在一起时不会显得"缩"。
#: 不要再在模块里另开一个 ``ICON_SIZE`` —— 那会盖掉令牌名，让"图标该多大"
#: 又变成各处自说自话。
BTN_ICON_SIZE = ICON_SIZE["md"]

#: 每一档 = (高度, 字号, 图标, 横向内边距, 纵向内边距)。
#: 高度取 CONTROL_HEIGHT 的 24 / 32 / 40；固定高度 + Alignment.CENTER 负责
#: 垂直居中，纵向内边距因此收为 0，避免文字被双侧 padding 二次挤压。
_SIZE_STYLES: dict[ButtonSize, tuple[int, int, int, int, int]] = {
    ButtonSize.SMALL: (
        CONTROL_HEIGHT["sm"],
        FONT_SIZE["small"],
        ICON_SIZE["sm"],
        SPACE["2"],
        SPACE["0"],
    ),
    ButtonSize.MEDIUM: (
        CONTROL_HEIGHT["md"],
        FONT_SIZE["body"],
        ICON_SIZE["md"],
        SPACE["3"],
        SPACE["0"],
    ),
    ButtonSize.LARGE: (
        CONTROL_HEIGHT["lg"],
        FONT_SIZE["title"],
        ICON_SIZE["lg"],
        SPACE["4"],
        SPACE["0"],
    ),
}

#: 禁用态：统一用 on-surface 的两档透明度。写死 GREY_300 + 白字时，浅色主题下
#: 白字压在浅灰上几乎看不见；走角色透明度还能自动适配深色主题。
DISABLED_BG = disabled_layer("container")
DISABLED_FG = disabled_layer()
DISABLED_SIDE = disabled_layer("container")


def _overlay_states(
    role: ft.ColorValue = ft.Colors.ON_SURFACE,
) -> dict[ft.ControlState, str]:
    """统一悬停 / 聚焦 / 按下三层反馈，禁用态不叠状态层。"""
    return {
        ft.ControlState.DEFAULT: ft.Colors.TRANSPARENT,
        ft.ControlState.HOVERED: state_layer("hover", role=role),
        ft.ControlState.FOCUSED: state_layer("focus", role=role),
        ft.ControlState.PRESSED: state_layer("pressed", role=role),
    }


def _merge_states(
    value: object, defaults: dict[ft.ControlState, str]
) -> dict[ft.ControlState, str]:
    """把调用方显式指定的状态值叠加到默认状态表上。

    传单值时视作 DEFAULT/HOVERED/PRESSED 三态取同一个颜色（悬停反馈仍由
    overlay_color 提供），DISABLED 保留默认灰；传字典时逐键覆盖。
    这样调用方定制配色时不会因为预设色板被强制写回而出现「白底白字」。
    """
    merged = dict(defaults)
    if value is None:
        return merged
    if isinstance(value, dict):
        merged.update(value)
        return merged
    merged[ft.ControlState.DEFAULT] = value
    merged[ft.ControlState.HOVERED] = value
    merged[ft.ControlState.PRESSED] = value
    return merged


@ft.control
class Button(ft.Button):
    # 注意：基类的 height 是 kw_only 字段；子类若用裸注解重新声明，
    # dataclasses 会把它换成 kw_only=False 的新 Field，而位置仍沿用基类顺序 ——
    # 结果是 height 抢到第 0 个位置参数，Button("文字") 会把文字塞进 height。
    # 因此重新声明继承字段时必须显式 kw_only=True。
    height: int = field(default=BUTTON_HEIGHT, kw_only=True)
    elevation: int | float = 0

    style_type: StyleType = StyleType.DEFAULT
    variant: ButtonVariant | None = None
    size: ButtonSize | None = None
    shape: ButtonShape = ButtonShape.ROUND
    plain: bool = False  # 中心是否镂空
    is_primary: bool = False

    def init(self) -> None:
        if self.is_primary:
            self.style_type = StyleType.PRIMARY
        if self.variant is None:
            if self.plain:
                self.variant = ButtonVariant.OUTLINE
            elif self.style_type == StyleType.DEFAULT:
                self.variant = ButtonVariant.TEXT
            else:
                self.variant = ButtonVariant.SOLID
        size_style = _SIZE_STYLES.get(self.size) if self.size is not None else None
        if size_style is not None:
            self.height, font_size, icon_size, horizontal, vertical = size_style
        else:
            font_size = FONT_SIZE["body"]
            icon_size = BTN_ICON_SIZE
            horizontal = SPACE["3"]
            vertical = SPACE["0"]
        # 四色一次解析好：实底 / 实底前景 / 表面上的文字 / 淡底。
        # 唯一来源是 ui.feedback._look —— 与 Message / Notification / AlertDialog
        # 共用同一套语义色，于是"成功"按钮和"成功"提示条是同一个绿。
        self._style = feedback_style(self.style_type)
        self.style = self.style or ft.ButtonStyle()
        if self.style.padding is None:
            self.style.padding = ft.Padding.symmetric(
                horizontal=horizontal, vertical=vertical
            )
        if self.style.alignment is None:
            self.style.alignment = ft.Alignment.CENTER
        if self.style.animation_duration is None:
            self.style.animation_duration = duration_of("state")
        # 按钮文字的字形：字号 / 字重之外，**字体族必须一起写**。
        # flet 下发 TextStyle 是整体替换而不是合并 —— 一个只写了 size / weight
        # 的样式会把主题里的 fontFamily 一起清掉，按钮文字于是静默退回平台
        # 默认字体（"新建任务"看着就是另一种字）；同一个坑还会清掉 color。
        # 族名由 :mod:`ui.core.fonts` 统一给出，按字重落到 Regular / Bold 字面。
        default_text = ft.TextStyle(
            size=font_size,
            weight=FONT_WEIGHT["medium"],
            font_family=fonts.family_for_weight(FONT_WEIGHT["medium"]),
            font_family_fallback=fonts.body_font_fallback(),
        )
        if self.style.text_style is None:
            self.style.text_style = default_text
        else:
            # 调用方给了样式：字号字重照旧归它，但**没显式指定字体族时**把族
            # 补回去 —— 否则"我只想改字号"的调用方也会连带丢掉字体。
            if getattr(self.style.text_style, "font_family", None) is None:
                self.style.text_style.font_family = default_text.font_family
            if not getattr(self.style.text_style, "font_family_fallback", None):
                self.style.text_style.font_family_fallback = (
                    default_text.font_family_fallback
                )
        if self.style.icon_size is None:
            self.style.icon_size = icon_size
        if self.style.mouse_cursor is None:
            self.style.mouse_cursor = ft.MouseCursor.CLICK
        accent = self._style.text
        if self.variant == ButtonVariant.TEXT:
            text_color = (
                ft.Colors.ON_SURFACE if self.style_type == StyleType.DEFAULT else accent
            )
            overlay_role = (
                ft.Colors.ON_SURFACE if self.style_type == StyleType.DEFAULT else accent
            )
            self.style.color = self.style.color or {
                ft.ControlState.DEFAULT: text_color,
                ft.ControlState.DISABLED: DISABLED_FG,
            }
            self.style.overlay_color = self.style.overlay_color or _overlay_states(
                overlay_role
            )
        elif self.variant == ButtonVariant.OUTLINE:
            self.style.bgcolor = _merge_states(
                self.style.bgcolor,
                {
                    ft.ControlState.DEFAULT: ft.Colors.SURFACE,
                    ft.ControlState.DISABLED: DISABLED_BG,
                },
            )
            self.style.overlay_color = self.style.overlay_color or _overlay_states(
                accent
            )
            self.style.side = self.style.side or {
                ft.ControlState.DEFAULT: ft.BorderSide(1, accent),
                ft.ControlState.DISABLED: ft.BorderSide(1, DISABLED_SIDE),
            }
            self.style.color = self.style.color or {
                ft.ControlState.DEFAULT: accent,
                ft.ControlState.DISABLED: DISABLED_FG,
            }
        elif self.variant == ButtonVariant.SOFT:
            self.style.color = self.style.color or {
                ft.ControlState.DEFAULT: accent,
                ft.ControlState.DISABLED: DISABLED_FG,
            }
            self.style.bgcolor = _merge_states(
                self.style.bgcolor,
                {
                    ft.ControlState.DEFAULT: self._style.soft,
                    ft.ControlState.DISABLED: DISABLED_BG,
                },
            )
            self.style.overlay_color = self.style.overlay_color or _overlay_states(
                accent
            )
        else:
            self.style.color = self.style.color or {
                ft.ControlState.DEFAULT: self._style.on,
                ft.ControlState.DISABLED: DISABLED_FG,
            }
            self.style.bgcolor = _merge_states(
                self.style.bgcolor,
                {
                    ft.ControlState.DEFAULT: self._style.fill,
                    ft.ControlState.DISABLED: DISABLED_BG,
                },
            )
            self.style.overlay_color = self.style.overlay_color or _overlay_states(
                self._style.on
            )
            self.style.side = self.style.side or {
                ft.ControlState.DISABLED: ft.BorderSide(1, DISABLED_SIDE),
            }

        # WCAG 2.2 AA 1.4.11 / 2.4.7：所有按钮键盘聚焦时统一 2px 描边。
        # 实心按钮用「实底上的前景色」描边（与实底 ≥4.5:1），其余用主色描边
        # （与表面 ≥5:1）；只写 FOCUSED 一态，不覆盖调用方给出的其它状态。
        focus_side = ft.BorderSide(
            2, self._style.on if self.variant == ButtonVariant.SOLID else ft.Colors.PRIMARY
        )
        if self.style.side is None:
            self.style.side = {ft.ControlState.FOCUSED: focus_side}
        elif isinstance(self.style.side, dict):
            self.style.side.setdefault(ft.ControlState.FOCUSED, focus_side)

        if self.style.shape is None:
            if self.shape == ButtonShape.RECTANGLE:
                self.style.shape = ft.ContinuousRectangleBorder()
            elif self.shape == ButtonShape.ROUND:
                self.style.shape = {
                    ft.ControlState.DEFAULT: ft.RoundedRectangleBorder(
                        radius=BORDER_RADIUS
                    ),
                    ft.ControlState.PRESSED: ft.RoundedRectangleBorder(
                        radius=RADIUS["sm"]
                    ),
                }
            elif self.shape == ButtonShape.CIRCLE:
                self.style.shape = ft.StadiumBorder()


# ---------------------------------------------------------------------------
# 示例
# ---------------------------------------------------------------------------


def _showcase_row(title: str, controls: list[ft.Control]) -> ft.Control:
    return ft.Column(
        spacing=SPACE["2"],
        controls=[
            caption(title),
            ft.Row(
                spacing=SPACE["2"],
                run_spacing=SPACE["2"],
                wrap=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=controls,
            ),
        ],
    )


@ft.component
def _variants() -> ft.Control:
    """四款视觉 × 语义色：同一套颜色，不同的视觉重量。"""
    styles = (
        (StyleType.PRIMARY, "主要"),
        (StyleType.INFO, "信息"),
        (StyleType.SUCCESS, "成功"),
        (StyleType.WARNING, "警告"),
        (StyleType.ERROR, "错误"),
    )
    return ft.Column(
        spacing=SPACE["5"],
        controls=[
            _showcase_row(
                "实心 SOLID · 当前页最重要的动作",
                [Button(label, style_type=style) for style, label in styles],
            ),
            _showcase_row(
                "描边 OUTLINE · 并列的次要动作",
                [
                    Button("默认", variant=ButtonVariant.OUTLINE),
                    *[
                        Button(label, style_type=style, variant=ButtonVariant.OUTLINE)
                        for style, label in styles
                    ],
                ],
            ),
            _showcase_row(
                "轻底 SOFT · 强调语义但不抢主操作",
                [
                    Button(label, style_type=style, variant=ButtonVariant.SOFT)
                    for style, label in styles
                ],
            ),
            _showcase_row(
                "文字 TEXT · 最低视觉重量",
                [
                    Button("默认", variant=ButtonVariant.TEXT),
                    Button(
                        "主要", style_type=StyleType.PRIMARY, variant=ButtonVariant.TEXT
                    ),
                    Button(
                        "成功", style_type=StyleType.SUCCESS, variant=ButtonVariant.TEXT
                    ),
                    Button(
                        "错误", style_type=StyleType.ERROR, variant=ButtonVariant.TEXT
                    ),
                ],
            ),
        ],
    )


@ft.component
def _icons_sizes() -> ft.Control:
    """尺寸与图标位：size 一次配齐高度、字号、图标和内边距。"""
    return ft.Column(
        spacing=SPACE["5"],
        controls=[
            _showcase_row(
                "三档尺寸 · 24 / 32 / 40，与表单控件高度刻度一致",
                [
                    Button("小", size=ButtonSize.SMALL, style_type=StyleType.PRIMARY),
                    Button("中", size=ButtonSize.MEDIUM, style_type=StyleType.PRIMARY),
                    Button("大", size=ButtonSize.LARGE, style_type=StyleType.PRIMARY),
                ],
            ),
            _showcase_row(
                "前导图标 · 语义明确时优先使用",
                [
                    Button(
                        "新增",
                        icon=ft.Icons.ADD,
                        style_type=StyleType.PRIMARY,
                    ),
                    Button(
                        "导入",
                        icon=ft.Icons.UPLOAD_FILE,
                        style_type=StyleType.PRIMARY,
                        variant=ButtonVariant.OUTLINE,
                    ),
                ],
            ),
            _showcase_row(
                "尾部图标与纯图标 · 用 content 自由组合",
                [
                    Button(
                        content=ft.Row(
                            tight=True,
                            spacing=SPACE["2"],
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text("下一步", color=ft.Colors.ON_PRIMARY),
                                ft.Icon(
                                    ft.Icons.ARROW_FORWARD, color=ft.Colors.ON_PRIMARY
                                ),
                            ],
                        ),
                        style_type=StyleType.PRIMARY,
                    ),
                    Button(
                        content=ft.Icon(ft.Icons.REFRESH, color=ft.Colors.ON_PRIMARY),
                        width=CONTROL_HEIGHT["md"],
                        height=CONTROL_HEIGHT["md"],
                        tooltip="刷新",
                        style=ft.ButtonStyle(padding=ft.Padding.all(0)),
                        style_type=StyleType.PRIMARY,
                        shape=ButtonShape.CIRCLE,
                    ),
                ],
            ),
        ],
    )


@ft.component
def _states() -> ft.Control:
    """禁用与加载：加载中保留主色、摘掉点击；禁用才是真的变灰。"""
    loading, set_loading = ft.use_state(False)

    async def save(_event: ft.ControlEvent) -> None:
        if loading:
            return
        set_loading(True)
        await asyncio.sleep(1.2)
        set_loading(False)

    spinner = ft.Row(
        tight=True,
        spacing=SPACE["2"],
        alignment=ft.MainAxisAlignment.CENTER,
        controls=[
            ft.ProgressRing(width=14, height=14, stroke_width=2, color=ft.Colors.WHITE),
            ft.Text("保存中", size=FONT_SIZE["body"], color=ft.Colors.WHITE),
        ],
    )

    return ft.Column(
        spacing=SPACE["4"],
        controls=[
            ft.Row(
                spacing=SPACE["3"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    Button(
                        content=spinner if loading else "保存",
                        style_type=StyleType.PRIMARY,
                        # 加载中直接摘掉回调：用 disabled 会把主色压成灰色，
                        # 看起来像「不可用」，而不是「正在处理」。
                        on_click=None if loading else save,
                    ),
                    Button("禁用主按钮", style_type=StyleType.PRIMARY, disabled=True),
                    Button(
                        "禁用描边",
                        style_type=StyleType.PRIMARY,
                        variant=ButtonVariant.OUTLINE,
                        disabled=True,
                    ),
                    Button(
                        "禁用轻底",
                        style_type=StyleType.SUCCESS,
                        variant=ButtonVariant.SOFT,
                        disabled=True,
                    ),
                    Button("禁用文字按钮", disabled=True),
                ],
            ),
            caption("点「保存」看加载态；右侧四款是禁用态，颜色随主题自动变灰。"),
        ],
    )


@ft.component
def _shapes() -> ft.Control:
    """形状只改变轮廓，不改变按钮的语义与状态反馈。"""
    return _showcase_row(
        "圆角 / 直角 / 胶囊 · 纯图标必须配 tooltip",
        [
            Button("圆角", style_type=StyleType.PRIMARY),
            Button(
                "直角",
                style_type=StyleType.PRIMARY,
                shape=ButtonShape.RECTANGLE,
            ),
            Button(
                "胶囊",
                style_type=StyleType.PRIMARY,
                shape=ButtonShape.CIRCLE,
            ),
            Button(
                content=ft.Icon(ft.Icons.FAVORITE, color=ft.Colors.ON_PRIMARY),
                width=CONTROL_HEIGHT["md"],
                height=CONTROL_HEIGHT["md"],
                tooltip="收藏",
                style=ft.ButtonStyle(padding=ft.Padding.all(0)),
                style_type=StyleType.PRIMARY,
                shape=ButtonShape.CIRCLE,
            ),
        ],
    )


@ft.component
def _custom() -> ft.Control:
    """自定义配色：显式 style 优先，组件只补齐未指定的状态。"""
    return _showcase_row(
        "自定义颜色 · 显式 style 覆盖预设色板",
        [
            Button(
                "品牌色",
                style_type=StyleType.PRIMARY,
                style=ft.ButtonStyle(
                    bgcolor=ft.Colors.TERTIARY,
                    color=ft.Colors.ON_TERTIARY,
                ),
            ),
            Button(
                "自定义描边",
                style_type=StyleType.PRIMARY,
                variant=ButtonVariant.OUTLINE,
                style=ft.ButtonStyle(
                    side=ft.BorderSide(1, ft.Colors.TERTIARY),
                    color=ft.Colors.TERTIARY,
                ),
            ),
        ],
    )


_VARIANTS_CODE = """Button("保存", style_type=StyleType.PRIMARY)
Button("取消", style_type=StyleType.PRIMARY, variant=ButtonVariant.OUTLINE)
Button("已完成", style_type=StyleType.SUCCESS, variant=ButtonVariant.SOFT)
Button("了解更多", variant=ButtonVariant.TEXT)

Button("小号保存", size=ButtonSize.SMALL, style_type=StyleType.PRIMARY)
Button("胶囊保存", shape=ButtonShape.CIRCLE, style_type=StyleType.PRIMARY)"""


SPEC = Spec(
    name="Button",
    summary="触发一个动作：实心、描边、轻底、文字四款，可组合语义色、尺寸与形状。",
    definition=(
        "按钮是界面上最小的承诺：点下去就会发生一件事。style_type 决定语义色，"
        "variant 决定视觉重量：实心用于主操作，描边用于并列动作，轻底强调语义，"
        "文字最低调。同一屏里实心按钮只该有一个，否则「主」就不成立了。"
    ),
    anatomy=[
        (
            "款式与语义",
            "实心用语义实底与反白字；描边用表面底、语义文字与 1px 描边；轻底用 12% 淡底与语义文字；文字款无填充无描边。",
        ),
        (
            "文字与图标",
            "图标只能放在左侧，flet 只提供前导图标；需要尾部箭头时用 content 自己拼一行。",
        ),
        (
            "尺寸",
            "size 一次配齐 24 / 32 / 40 三档高度、12 / 14 / 16 字号、图标与内边距；不传时沿用 32px 默认高度。",
        ),
        (
            "状态",
            (
                "默认无投影；悬停叠 8% 前景色，聚焦与按下叠 12%，状态层以 150ms ease-out"
                "（motion.state）过渡。圆角按钮按下时从 6px 轻收到 4px，只动形状、不占布局空间。"
                "禁用态用 on-surface 的 12% / 38% 两档透明度。"
            ),
        ),
        (
            "加载态",
            "转圈 + 「保存中」，期间不响应点击，但保留主色 —— 它是在处理，不是不可用。",
        ),
    ],
    when=[
        "提交表单、确认弹窗里的「确定 / 取消」",
        "工具栏上的单个动作：新增、刷新、导出",
        "空状态里引导用户完成第一步",
    ],
    avoid=[
        "页面跳转：用链接或列表项，按钮会让人以为要提交什么",
        "一屏并列五六个同等重要的操作：收进菜单，别让主次失效",
        "开关型状态：用 Switch / Checkbox，按钮说不清「现在是开还是关」",
    ],
    examples=[
        Example(
            "款式矩阵",
            _variants,
            hint="实心、描边、轻底、文字四款 × 五类语义色；同一颜色在不同款式里保持同一身份。",
            code=_VARIANTS_CODE,
        ),
        Example(
            "尺寸与图标",
            _icons_sizes,
            hint="size 一次配齐高度、字号、图标与内边距；尾部图标和纯图标用 content 组合。",
        ),
        Example(
            "形状",
            _shapes,
            hint="圆角、直角、胶囊只改变轮廓；纯图标按钮必须提供 tooltip。",
        ),
        Example(
            "自定义配色",
            _custom,
            hint="显式 style 优先；只传部分样式时，其余尺寸、动效与状态色仍由组件补齐。",
        ),
        Example(
            "禁用与加载",
            _states,
            hint="点「保存」看加载态：转圈期间摘掉 on_click，按钮仍是主色。",
        ),
    ],
    api=[
        Api("content", "str | Control | None", "None", "按钮内容：文字或自定义控件"),
        Api("icon", "IconData | Control | None", "None", "前导图标，显示在文字左侧"),
        Api("icon_color", "ColorValue | None", "None", "图标颜色，默认跟随文字颜色"),
        Api(
            "style_type",
            "StyleType",
            "StyleType.DEFAULT",
            "语义色板：DEFAULT / PRIMARY / INFO / SUCCESS / WARNING / ERROR",
        ),
        Api(
            "variant",
            "ButtonVariant | None",
            "None",
            "实心 / 描边 / 轻底 / 文字；默认按 style_type 与 plain 推断",
        ),
        Api(
            "size",
            "ButtonSize | None",
            "None",
            "三档尺寸；一次配齐高度、字号、图标与内边距",
        ),
        Api("plain", "bool", "False", "中心是否镂空；旧用法的描边快捷方式"),
        Api("is_primary", "bool", "False", "快捷开关，等价于 style_type=PRIMARY"),
        Api("shape", "ButtonShape", "ButtonShape.ROUND", "圆角 / 直角 / 胶囊三种外形"),
        Api("height", "int", "32", "不传 size 时使用；传入 size 时由尺寸档位接管"),
        Api("elevation", "int | float", "0", "默认无投影；显式抬高才出现阴影"),
        Api(
            "style",
            "ButtonStyle | None",
            "None",
            "整体覆盖样式；只传 padding 时其余默认仍生效",
        ),
        Api(
            "on_click", "Callable | None", "None", "点击回调；加载中可传 None 暂时摘掉"
        ),
    ],
    notes=[
        tip(
            "height 是关键字参数。子类重声明继承字段时漏掉 kw_only=True，它会抢到"
            '第 0 个位置参数，Button("文字") 就把文字塞进高度里了。'
        ),
        info(
            "style_type 只决定语义色，variant 才决定视觉重量：实心用于唯一主操作，"
            "描边用于并列动作，轻底强调语义，文字最低调。不传 variant 时，"
            "DEFAULT 推断为文字款，有色语义推断为实心款。"
        ),
        info(
            "plain=True 保留为旧的描边快捷方式；显式 variant 优先。"
            "size 一次配齐高度、字号、图标与内边距，不要只改 height。"
        ),
        warn(
            "组件没有 loading 参数。别用 disabled 做加载态 —— 那会把主色压成灰色，"
            "用户读到的是「不可用」。正确做法是把 content 换成转圈并摘掉 on_click。"
        ),
    ],
    tags=("按钮", "button", "操作", "提交", "款式", "尺寸", "语义色"),
)


if __name__ == "__main__":
    run(SPEC)
