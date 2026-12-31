"""ProgressBar 进度条。

两种形态，靠 ``progress`` 是否为空区分：

* **确定进度** —— ``progress`` 给 0–1 的小数或 0–100 的整数，条子按比例填满，
  用户知道"还要多久"；
* **不确定** —— ``progress=None``，一段来回滑动的动画，只说明"在做事"，
  不承诺完成时间。

用法::

    ProgressBar(progress=0.62)        # 62%
    ProgressBar(progress=62)          # 也是 62%
    ProgressBar(progress=86, role="warning")   # 语义色随 theme_mode 自动换档
    ProgressBar()                     # 不确定动画

设计取舍
--------
- **整数一律是百分比，小数一律是比例**：``progress=1`` 是 1%，``1.0`` 才是满格。
  旧实现把整数 1 也当成满格，滑块拖到 1% 时进度条会突然跳到 100%。
- **轨道跟随前景色**：前景取到色（``color`` 或 ``role``）就用同色的 15% 画轨道。
  写死 ``GREY_700`` 的轨道在深色主题下是一条突出的灰杠。
- **语义色给 ``role`` 不给色值**：``color=semantic_text("success")`` 是在调用
  那一刻定格的具体 hex，切到深色不会变；``role="success"`` 由组件在渲染时
  按当前 ``theme_mode`` 取色，明暗切换自动重绘。
"""

from __future__ import annotations

import flet as ft

from ui.core.spec import Api, Example, Spec, caption, info, run, tip, warn
from ui.core.theme import themed
from ui.core.tokens import FONT_SIZE, FONT_WEIGHT, SPACE, ThemeModeColors
from ui.input.slider import Slider

__all__ = ["ProgressBar"]

#: 轨道相对前景色的透明度：跟随前景、又能看出"还没走到"的部分。
TRACK_ALPHA: float = 0.15


def _as_ratio(progress: int | float | None) -> float | None:
    """把百分比或比例统一成 flet 要的 0–1，并夹到合法区间。

    整数按百分比（``62`` → 0.62），小数按比例（``0.62`` → 0.62）。
    不夹的话，调用方传了 120 会直接触发 flet 的校验。
    """
    if progress is None:
        return None
    if isinstance(progress, int) and not isinstance(progress, bool):
        return min(max(progress, 0), 100) / 100
    return min(max(float(progress), 0.0), 1.0)


def _build_progress(
    colors: ThemeModeColors,
    progress: int | float | None,
    role: str | None,
    color: ft.ColorValue | None,
    bgcolor: ft.ColorValue | None,
    bar_height: int | float | None,
    border_radius: ft.BorderRadiusValue | None,
    width: int | float | None,
    height: int | float | None,
    semantics_label: str | None,
    semantics_value: str | None,
) -> ft.ProgressBar:
    """纯构造函数：给定一档 ``theme_mode`` 的配色配置，产出进度条控件。"""
    # 显式 color 最优先；只给 role 时从当前档的强调色配置里取文字档色值。
    fill: ft.ColorValue | None = color
    if fill is None and role is not None:
        fill = colors.text(role)
    track: ft.ColorValue | None = bgcolor
    if track is None and fill is not None:
        # 轨道 = 同一个颜色的 15%。比固定灰更贴主题，也顺带说明了"这条是谁的"
        track = ft.Colors.with_opacity(TRACK_ALPHA, fill)
    return ft.ProgressBar(
        value=_as_ratio(progress),
        color=fill,
        bgcolor=track,
        bar_height=bar_height,
        border_radius=border_radius,
        width=width,
        height=height,
        semantics_label=semantics_label,
        semantics_value=semantics_value,
    )


def ProgressBar(
    progress: int | float | None = None,
    *,
    role: str | None = None,
    color: ft.ColorValue | None = None,
    bgcolor: ft.ColorValue | None = None,
    bar_height: int | float | None = None,
    border_radius: ft.BorderRadiusValue | None = None,
    width: int | float | None = None,
    height: int | float | None = None,
    semantics_label: str | None = None,
    semantics_value: str | None = None,
) -> ft.Control:
    """横向进度条：确定进度按比例填满，``progress=None`` 时来回滑动。

    Args:
        progress: 0–1 的比例或 0–100 的百分比；``None`` 为不确定动画。
        role: 语义角色名（``success`` / ``warning`` / ``danger`` / ``info`` /
            ``neutral`` / ``primary`` …）。给了它，前景按当前 ``theme_mode``
            取色并在明暗切换时自动重绘；未知值退回 ``neutral``。
        color: 显式填充色（优先于 ``role``）。给了它就不再跟随主题配色 ——
            要跟随明暗请改用 ``role``。
        bgcolor: 显式轨道色；``None`` 时跟随前景色的 15%。
        bar_height: 条子粗细；``None`` 跟随主题。
        border_radius: 两端圆角；``None`` 为直角。
        width: 宽度；``None`` 跟随父容器。
        height: 高度；``None`` 跟随主题。
        semantics_label: 读屏软件念的名称，如「上传进度」。
        semantics_value: 读屏软件念的进度值，如「62%」。

    Returns:
        随 ``theme_mode`` 自动重绘的控件节点。
    """
    return themed(
        lambda colors: _build_progress(
            colors,
            progress,
            role,
            color,
            bgcolor,
            bar_height,
            border_radius,
            width,
            height,
            semantics_label,
            semantics_value,
        )
    )


# ---------------------------------------------------------------------------
# 示例
# ---------------------------------------------------------------------------


def _label(text: str) -> ft.Control:
    return ft.Text(text, size=FONT_SIZE["body"], color=ft.Colors.ON_SURFACE)


def _percent_label(value: int) -> ft.Control:
    return ft.Text(
        f"{value}%",
        size=FONT_SIZE["body"],
        color=ft.Colors.ON_SURFACE_VARIANT,
        weight=FONT_WEIGHT["medium"],
    )


@ft.component
def _determinate() -> ft.Control:
    """拖滑块，进度与百分比标签一起动。"""
    percent, set_percent = ft.use_state(62)

    def _set_percent(value: float) -> None:
        set_percent(round(value))

    return ft.Column(
        spacing=SPACE["2"],
        controls=[
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[_label("正在上传 12 个文件"), _percent_label(percent)],
            ),
            ProgressBar(progress=percent),
            Slider(
                value=percent,
                min=0,
                max=100,
                divisions=100,
                slider_label="{value}%",
                on_value_change=_set_percent,
            ).ui(),
            caption("整数按百分比解释：0 是空条、100 是满格，1 就是 1%。"),
        ],
    )


@ft.component
def _indeterminate() -> ft.Control:
    """不知道要多久时才用：动画只说「在做事」。"""
    return ft.Column(
        spacing=SPACE["2"],
        controls=[
            _label("正在连接服务器…"),
            ProgressBar(),
            caption(
                "progress=None：一段来回滑动的动画，不表达进度。"
                "既然不知道还要多久，就别在旁边写百分比。"
            ),
        ],
    )


@ft.component
def _semantic_colors() -> ft.Control:
    """颜色表达状态，高度表达层级：同一条进度条换个 role 就能读成「成功 / 警告」。"""
    return ft.Column(
        spacing=SPACE["4"],
        controls=[
            _tone("主色 · 默认", 42, None),
            _tone("成功 · 已完成", 100, "success"),
            _tone("警告 · 接近配额", 86, "warning"),
            caption(
                "role 取当前 theme_mode 的语义色，轨道自动取同色的 15%；"
                "切到深色会自动换成深色档，不会出现一条突兀的灰底。"
            ),
        ],
    )


def _tone(title: str, percent: int, role: str | None) -> ft.Control:
    return ft.Column(
        spacing=SPACE["1"] + 2,
        controls=[
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[_label(title), _percent_label(percent)],
            ),
            ProgressBar(progress=percent, role=role, bar_height=6),
        ],
    )


_DETERMINATE_CODE = """from ui.feedback import ProgressBar

ProgressBar(progress=0.62)     # 62%
ProgressBar(progress=62)       # 同样 62%，整数按百分比

# 跟着业务状态走：data 变，控件就重建
ProgressBar(progress=uploaded / total, bar_height=6)"""

_INDETERMINATE_CODE = """# 不知道还要多久：给 None，条子自己来回滑
ProgressBar()

# 需要语义色时传 role：按当前 theme_mode 取色，切明暗自动换档
ProgressBar(role="success")"""


SPEC = Spec(
    name="ProgressBar",
    summary="一条横向进度：确定进度按比例填满，不确定时来回滑动。",
    definition=(
        "ProgressBar 回答的是「还要多久」。能算出百分比时它是一条按比例填充的横条，"
        "算不出来时退化成来回滑动的动画。判断标准只有一条：进度是不是真的可测 —— "
        "可测就给数字，不可测就别给，一条走到 90% 停住的进度条比转圈更让人焦虑。"
    ),
    anatomy=[
        (
            "填充段",
            "从左侧按 value（0–1）铺开，颜色默认主色，也可用 role 换成语义色。",
        ),
        (
            "轨道",
            "填充段还没走到的部分。给了 color / role 时自动取同色的 15%，否则跟随主题。",
        ),
        (
            "高度",
            (
                "bar_height 控制条子粗细，默认跟随主题；嵌在卡片里时 4–8px 就够，"
                "再粗会抢标题。"
            ),
        ),
        (
            "不确定动画",
            "progress=None 时的一段往返滑动。它没有终点，只表示任务还在跑。",
        ),
    ],
    when=[
        "上传、下载、导入这类能算出百分比的长任务",
        "步骤明确的流程：3 / 5 步，条子跟着走",
        "批量操作里需要让用户看到「确实在动」",
    ],
    avoid=[
        "几秒内就结束的请求：一闪而过的进度条只是闪烁，用 Loading 转圈",
        "没有真实进度却硬填数字：会走到 99% 卡住，比不确定动画更糟",
        "只需说明「在做事」：用 Loading，圆环比方条更不占横向空间",
    ],
    examples=[
        Example(
            "确定进度",
            _determinate,
            hint="拖滑块：进度与右侧百分比一起变，整数按百分比解释。",
            code=_DETERMINATE_CODE,
        ),
        Example(
            "不确定动画",
            _indeterminate,
            hint="progress=None：只说「在做事」，不承诺完成时间。",
            code=_INDETERMINATE_CODE,
        ),
        Example(
            "语义色与高度",
            _semantic_colors,
            hint="成功 / 警告换个 role 就能读懂状态；切深色自动换到深色档。",
        ),
    ],
    api=[
        Api(
            "progress",
            "int | float | None",
            "None",
            "0–1 的比例或 0–100 的百分比；None 为不确定动画",
        ),
        Api(
            "role",
            "str | None",
            "None",
            "语义角色名；按当前 theme_mode 取色，明暗切换自动重绘",
        ),
        Api("color", "str | None", "None", "显式填充色（优先于 role）；轨道自动取同色的 15%"),
        Api("bgcolor", "str | None", "None", "显式轨道色；None 时跟随前景色的 15%"),
        Api("bar_height", "int | None", "None", "条子粗细，默认跟随主题"),
        Api("border_radius", "int | None", "None", "两端圆角，默认直角"),
        Api(
            "semantics_label", "str | None", "None", "读屏软件念的名称，如「上传进度」"
        ),
        Api("semantics_value", "str | None", "None", "读屏软件念的进度值，如「62%」"),
    ],
    notes=[
        tip(
            "整数按百分比、小数按比例：progress=1 是 1%，progress=1.0 才是满格。"
            "旧实现把整数 1 也当满格，滑块拖到 1% 时条子会突然跳满。"
        ),
        info(
            "要跟随明暗就用 role 而不是 color=semantic_text(...)：前者在渲染期按"
            "当前 theme_mode 取色，后者在调用那一刻就定格了具体 hex。"
        ),
        info(
            "轨道跟随前景色（同色 15%）—— 不再写死 GREY_700，"
            "深色主题下不会出现一条比页面还亮的灰杠。"
        ),
        warn(
            "不确定形态不要配百分比文案：动画本身不表达进度，旁边写「62%」会让人"
            "以为它卡住了。要么给真实数字，要么只写「正在处理」。"
        ),
    ],
    tags=("进度条", "progress", "进度", "加载", "反馈"),
)


if __name__ == "__main__":
    run(SPEC)
