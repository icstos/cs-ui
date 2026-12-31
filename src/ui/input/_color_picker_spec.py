"""颜色选择器的 SPEC 与示例（文档站 / ``python color_picker.py`` 用）。

只放「文档数据 + 可交互演示」：演示组件、示例代码字符串与 ``SPEC``。
组件实现不依赖本模块；公开模块 ``ui.input.color_picker`` 用模块级
``__getattr__`` 按需加载 ``SPEC``，导入组件不会顺带构建示例。
"""

from __future__ import annotations

import flet as ft

from ui.core.spec import Api, Example, Spec, caption, info, run, tip, warn
from ui.input.button import Button
from ui.input.color_picker import ColorPicker


# ---------------------------------------------------------------------------
# 独立运行：组件介绍 + 示例 + API
# ---------------------------------------------------------------------------
def _caption(text: str) -> ft.Control:
    return caption(text, height=1.6)


@ft.component
def _echo(field: ColorPicker) -> ft.Control:
    """把当前颜色读出来 —— ColorPicker 是 observable，拖动时这里跟着重绘。"""
    if field.value is None:
        detail = "（未选择）"
    else:
        detail = f"{field.value} · CSS 8 位 {field.hex8} · alpha {field.rgba[3]:.2f}"
    return ft.Row(
        spacing=10,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.Container(
                width=22,
                height=22,
                border_radius=ft.BorderRadius.all(4),
                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                bgcolor=field.value,
            ),
            _caption(detail),
        ],
    )


@ft.component
def _basic() -> ft.Control:
    field = ft.use_memo(
        lambda: ColorPicker(label="品牌色", value="#1F6FEB"),
        [],
    )
    return ft.Column(
        spacing=10,
        controls=[
            field.ui(),
            _echo(field),
            ft.Row(
                spacing=8,
                controls=[
                    Button(
                        "换成绿色",
                        plain=True,
                        on_click=lambda _: field.set_color("#10B981"),
                    ),
                    Button("清空", plain=True, on_click=lambda _: field.clear()),
                ],
            ),
        ],
    )


@ft.component
def _alpha() -> ft.Control:
    field = ft.use_memo(
        lambda: ColorPicker(
            label="叠加层",
            value="#7C3AEDB3",  # 8 位、hex_alpha="last" => #7C3AED 的 70%
            default="#7C3AED",
            format="hsl",
        ),
        [],
    )
    return ft.Column(
        spacing=10,
        controls=[
            field.ui(),
            _echo(field),
            Button(
                "降到 40% 不透明",
                plain=True,
                on_click=lambda _: field.set_color("#7C3AED66"),
            ),
        ],
    )


@ft.component
def _compact() -> ft.Control:
    swatch = ft.use_memo(
        lambda: ColorPicker(value="#EF4444", show_value=False, width=64),
        [],
    )
    picker = ft.use_memo(
        lambda: ColorPicker(label="无预设色板", value="#F59E0B", presets=None),
        [],
    )
    return ft.Column(
        spacing=12,
        controls=[
            ft.Row(
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[swatch.ui(), _caption("show_value=False：折叠成纯色块按钮")],
            ),
            picker.ui(),
            _echo(picker),
            _caption("presets=None 时整块预设色板隐藏，面板只剩取色区与数值行。"),
        ],
    )


_BASIC_CODE = """color = ColorPicker(label="品牌色", value="#1F6FEB")

Column([
    color.ui(),
    ft.Text(f"value = {color.value}"),   # flet 原生：#RRGGBB / #RRGGBB,0.8
    ft.Text(f"CSS 8 位 = {color.hex8}"),  # 需要 #RRGGBBAA 时读这个
])"""

SPEC = Spec(
    name="ColorPicker",
    summary="取色面板：SV 区、色相与透明度条、十六进制与 RGB/HSL 同屏联动。",
    definition=(
        "颜色选择器把「挑颜色」拆成互相联动的几块：SV 区定饱和度与明度，色相条定色相，"
        "透明度条定 alpha；下面的十六进制框与 RGB / HSL 数值框可以反过来精确输入。"
        "折叠态只是色块加当前色值，而 value 本身就是 flet 能直接用的颜色串，不需要再转一次。"
    ),
    anatomy=[
        ("折叠态", "22px 色块 + 十六进制文本 + 下拉箭头；半透明时色块垫棋盘格。"),
        (
            "取色区",
            "横轴饱和度、纵轴明度；右侧竖向色相条 0° → 360°。两处都能点、能拖。",
        ),
        (
            "透明度条",
            "棋盘格衬底 + 「全透明 → 当前色」渐变；allow_alpha=False 时整条与 A 框一起隐藏。",
        ),
        (
            "数值行",
            "十六进制 + R/G/B（或 H/S/L）+ A；边打字边生效，回车 / 失焦时归一。",
        ),
        (
            "原 / 新对比",
            "左半是打开面板那一刻的原色，点它还原；右半是当前色，改坏了有退路。",
        ),
        (
            "预设色板",
            "默认 12 × 4；点一下即选中并把透明度归 1。presets=None 时整块隐藏。",
        ),
    ],
    when=[
        "主题色、品牌色、标签色这类需要精确取值的字段",
        "需要从预设色板快速选一个，再微调饱和度 / 明度",
        "颜色带透明度（蒙层、背景高亮），并且要直接喂给 flet 控件",
    ],
    avoid=[
        "只有三五个固定颜色：用 SelectBox / Chip 列出来，打开整块取色面板是杀鸡用牛刀",
        "颜色由设计规范锁定、用户不能改：展示色块即可，别给可点入口",
        "要把 #RRGGBBAA 当 CSS 串落库：先读 hex8，value 是 flet 原生格式，直接当 CSS 会错位",
    ],
    examples=[
        Example(
            "基础用法",
            _basic,
            hint="受控色块 + 代码改色：按钮调 set_color / clear，色块与 hex8 读数一起更新。",
            code=_BASIC_CODE,
        ),
        Example(
            "透明度与 HSL",
            _alpha,
            hint="8 位十六进制按 CSS 顺序读入；面板里的数值行切到 HSL，透明度条可继续微调。",
        ),
        Example(
            "紧凑与无预设",
            _compact,
            hint="show_value=False 收成纯色块按钮；presets=None 隐藏整块色板，适合只做微调的面板。",
        ),
    ],
    api=[
        Api(
            "value",
            "str | None",
            "None",
            "当前颜色，flet 原生色串（#RRGGBB / #RRGGBB,0.8）",
        ),
        Api("default", "str", "'#1F6FEB'", "未选择时面板的起步色"),
        Api(
            "show_value", "bool", "True", "折叠态是否显示十六进制文本；False 时只剩色块"
        ),
        Api("allow_alpha", "bool", "True", "是否允许透明度；关闭后透明度条与 A 框隐藏"),
        Api(
            "hex_alpha",
            "str",
            "'last'",
            "8 位十六进制的顺序：last = CSS #RRGGBBAA，first = flet #AARRGGBB",
        ),
        Api("format", "str", "'rgb'", "数值三件套的记法：rgb / hsl，可在面板里切换"),
        Api(
            "presets",
            "Sequence | None",
            "DEFAULT_PRESETS",
            "预设色板；None 或空则整块隐藏",
        ),
        Api("preset_cols", "int | None", "None", "扁平 presets 每行几列；None 用 12"),
        Api("clearable", "bool", "True", "是否显示框内 × 与页脚「清除」"),
        Api(
            "on_change",
            "Callable[[str | None], None] | None",
            "None",
            "颜色变化回调，清空时收到 None；按值去重",
        ),
    ],
    notes=[
        info(
            "value 是 flet 原生色串：不透明是 #RRGGBB，带透明度是 #RRGGBB,0.8。"
            "需要 CSS 顺序的 #RRGGBBAA 读 hex8，不要把 value 原样当 CSS 串。"
        ),
        tip(
            "面板内部以 HSV 为主状态：拖到纯灰（s=0）或纯黑（v=0）时色相不会丢；"
            "只有外部换值时才从 RGB 反推一次，色相条不会在拖动中自己跳走。棋盘格与"
            "色相条保留固定 RGB —— 它们是颜色标尺，跟着主题变色会让同一色号看起来不同。"
        ),
        warn(
            "主题角色（ft.Colors.PRIMARY）在 Python 侧解析不出 RGB：折叠态照常把原值交给"
            "Flutter，面板以中性色起步；用户动一下之后值才会变成具体的十六进制。"
        ),
    ],
    tags=("颜色", "取色", "color", "picker", "hex", "alpha", "表单"),
)


if __name__ == "__main__":
    run(SPEC)
