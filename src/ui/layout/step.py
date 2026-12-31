"""步骤条组件 (Step)。

把"一件事分几步、做到第几步"讲清楚。参考 layui-vue ``lay-step`` 与
Element Plus ``el-steps`` 的共识能力，收敛成桌面端形态：

- **状态机**：每步只会是 ``wait`` / ``process`` / ``finish`` / ``error`` 之一。
  默认按 ``active`` 推导（``index < active`` 已完成、``== active`` 进行中、
  ``> active`` 未开始），也可以在 :class:`StepItem` 上用 ``status`` 单独钉死；
- **两种排布**：``horizontal``（横向平铺，默认）/ ``vertical``（左侧轴轨）；
- **简洁模式**：``simple=True`` 收成一行 "① 标题 › ② 标题"，适合放在工具栏或
  页面顶部，点击即跳转；
- **进度着色**：只给"已经走过"的连接段上色，没走到的是灰线 —— 进度感来自颜色，
  不靠额外装饰；
- **可点击**：``clickable=True``（简洁模式默认开）时整步都是热区，回传
  ``on_change(index)``。

.. note::
    组件是**纯受控**的函数组件：``active`` 是唯一真源，由使用方持有；点击只回调
    ``on_change(index)``，组件自己不持有也不修改 ``active``。父组件在回调里更新
    ``active`` 后重新渲染，它就会派生出新的状态、颜色与连接线。

.. note::
    圆点永远与**标题首行**垂直居中：横向时标题块顶在圆点行下沿，垂直时标题装进
    与圆点等高的行盒。所以改 ``dot_size`` 轴线也不会歪。

.. note::
    flet 没有"边框虚线"，也未提供步骤条原生控件，连接线由两侧 ``expand`` 的
    半段线拼成 —— 圆点因此在格心，改步骤数量也不会跑偏。

用法::

    @ft.component
    def Wizard() -> ft.Control:
        active, set_active = ft.use_state(1)
        return Step(
            steps=[
                StepItem("填写信息", "账号与联系方式"),
                StepItem("验证邮箱", "点击邮件里的链接"),
                StepItem("完成", "开始使用"),
            ],
            active=active,
            clickable=True,
            on_change=set_active,
        )
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import flet as ft

from ui.core.spec import Api, Example, Spec, info, run, tip
from ui.core.tokens import FONT_SIZE, accent_soft, state_layer

__all__ = ["Step", "StepItem"]

# ---------------------------------------------------------------------------
# 尺寸
# ---------------------------------------------------------------------------
DOT = 28  # 圆点直径（4px 网格，16px 图标/序号四周各留 6）
DOT_SMALL = 24  # 简洁模式的序号徽章
LINE = 2  # 连接线粗细

TITLE_SIZE = FONT_SIZE["body"]  # 14
DESC_SIZE = FONT_SIZE["small"]  # 12
TEXT_GAP = 8  # 圆点行与标题的间距（8px 网格）
DESC_GAP = 4  # 标题与描述的间距

ROW_GAP = 24  # 垂直模式每步的下边距
RAIL_GAP = 12  # 垂直模式轴轨与文字的间距

MUTED = ft.Colors.ON_SURFACE_VARIANT
HIDDEN = ft.Colors.TRANSPARENT

#: 步骤状态：``wait`` 未开始 / ``process`` 进行中 / ``finish`` 已完成 / ``error`` 出错。
STATUSES = ("wait", "process", "finish", "error")

#: 状态 → 文字色（``finish`` 落回常规前景色）。
TEXT_COLORS: dict[str, ft.ColorValue] = {
    "process": ft.Colors.PRIMARY,
    "error": ft.Colors.ERROR,
    "wait": ft.Colors.ON_SURFACE_VARIANT,
}


@dataclass
class StepItem:
    """一个步骤。

    Args:
        title: 步骤标题（一句话说清这一步做什么）。
        description: 次要说明，显示在标题下方。
        icon: 圆点里的图标。不给时按状态自动取：已完成对勾、出错叉、其余用序号。
        status: 钉死该步状态（``wait`` / ``process`` / ``finish`` / ``error``），
            不给则跟随 :attr:`Step.active` 推导。
    """

    title: str
    description: str = ""
    icon: ft.IconData | None = None
    status: str | None = None


# ---------------------------------------------------------------------------
# 纯状态推导（不依赖控件实例）
# ---------------------------------------------------------------------------
def _current(items: Sequence[StepItem], active: int) -> int:
    """当前步下标，自动夹在 ``[-1, len-1]`` 内。"""
    if not items:
        return -1
    return max(-1, min(active, len(items) - 1))


def _status(
    items: Sequence[StepItem],
    index: int,
    active: int,
    *,
    process_status: str = "process",
    finish_status: str = "finish",
) -> str:
    """该步状态：显式 ``status`` 优先，否则按与 active 的位置关系推导。"""
    pinned = _norm_status(items[index].status)
    if pinned is not None:
        return pinned
    current = _current(items, active)
    if index < current:
        return _norm_status(finish_status) or "finish"
    if index == current:
        return _norm_status(process_status) or "process"
    return "wait"


def _line_color(
    items: Sequence[StepItem], segment: int, active: int
) -> ft.ColorValue | None:
    """第 ``segment`` 段（连接 ``segment-1`` 与 ``segment``）的颜色。

    ``None`` 表示这一段不存在 —— 首步左边、末步右边都该空着，但**占位宽度
    要留着**，否则圆点会往一侧偏。已经走过的段用主色，其余灰。
    """
    if segment <= 0 or segment >= len(items):
        return None
    return (
        ft.Colors.PRIMARY
        if _current(items, active) >= segment
        else ft.Colors.OUTLINE_VARIANT
    )


def _centered(align_center: bool, simple: bool, direction: str) -> bool:
    """文字是否居中 —— 只有横向平铺才居中；垂直轴轨和简洁模式一律左对齐。"""
    return align_center and not simple and direction != "vertical"


def _interactive(
    simple: bool, clickable: bool, on_change: Callable[[int], None] | None
) -> bool:
    return bool(simple or clickable) and on_change is not None


@dataclass(frozen=True)
class _StepModel:
    """步骤条的不可变模型：状态推导与控件树派生都不依赖控件实例。"""

    items: tuple[StepItem, ...]
    active: int = 0
    direction: str = "horizontal"
    process_status: str = "process"
    finish_status: str = "finish"
    align_center: bool = True
    simple: bool = False
    clickable: bool = False
    on_change: Callable[[int], None] | None = None
    dot_size: int = DOT

    @classmethod
    def of(
        cls,
        steps: list[StepItem | dict[str, Any]] | None = None,
        *,
        active: int = 0,
        direction: str = "horizontal",
        process_status: str = "process",
        finish_status: str = "finish",
        align_center: bool = True,
        simple: bool = False,
        clickable: bool = False,
        on_change: Callable[[int], None] | None = None,
        dot_size: int = DOT,
    ) -> "_StepModel":
        return cls(
            items=tuple(_as_item(s) for s in (steps or ())),
            active=active,
            direction=direction,
            process_status=process_status,
            finish_status=finish_status,
            align_center=align_center,
            simple=simple,
            clickable=clickable,
            on_change=on_change,
            dot_size=dot_size,
        )

    @property
    def current(self) -> int:
        return _current(self.items, self.active)

    @property
    def centered(self) -> bool:
        return _centered(self.align_center, self.simple, self.direction)

    @property
    def interactive(self) -> bool:
        return _interactive(self.simple, self.clickable, self.on_change)

    def status(self, index: int) -> str:
        return _status(
            self.items,
            index,
            self.active,
            process_status=self.process_status,
            finish_status=self.finish_status,
        )

    def line_color(self, segment: int) -> ft.ColorValue | None:
        return _line_color(self.items, segment, self.active)

    def select(self, index: int) -> None:
        """纯受控点击：只在可交互且不是当前步时回调一次，不改任何状态。"""
        if not self.interactive or index == self.current:
            return
        if self.on_change is not None:
            self.on_change(index)

    def _hot_kwargs(self, index: int) -> dict[str, Any]:
        """可交互容器的点击属性；不可交互时返回空字典（与旧实现默认值一致）。"""
        if not self.interactive:
            return {}
        return {
            "ink": True,
            "ink_color": state_layer("hover", role=ft.Colors.PRIMARY),
            "on_click": lambda _e, i=index: self.select(i),
        }

    def _seg(self, segment: int) -> ft.Container:
        """横向的一段连接线（永远占位，只是可能透明）。"""
        return ft.Container(
            expand=True,
            height=LINE,
            bgcolor=self.line_color(segment) or HIDDEN,
        )

    def dot(self, index: int, status: str, side: float | None = None) -> ft.Container:
        """圆点 / 徽章：``finish`` 实心、``process`` 淡底描边、``error`` 实心红、``wait`` 灰描边。"""
        size = side or self.dot_size
        item = self.items[index]
        icon = item.icon or _default_icon(status)
        radius = ft.BorderRadius.all(size / 2)
        common = {"width": size, "height": size, "border_radius": radius}

        if status in ("finish", "error"):
            fill = ft.Colors.PRIMARY if status == "finish" else ft.Colors.ERROR
            on_fill = (
                ft.Colors.ON_PRIMARY if status == "finish" else ft.Colors.ON_ERROR
            )
            return ft.Container(
                **common,
                bgcolor=fill,
                alignment=ft.Alignment.CENTER,
                content=_glyph(icon, size, index, on_fill),
            )
        if status == "process":
            return ft.Container(
                **common,
                border=ft.Border.all(LINE, ft.Colors.PRIMARY),
                bgcolor=accent_soft("primary"),
                alignment=ft.Alignment.CENTER,
                content=_glyph(icon, size, index, ft.Colors.PRIMARY),
            )
        return ft.Container(
            **common,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            alignment=ft.Alignment.CENTER,
            content=_glyph(icon, size, index, ft.Colors.ON_SURFACE_VARIANT),
        )

    def _title(self, index: int, status: str, *, boxed: bool = False) -> ft.Control:
        """标题。``boxed`` 用于垂直模式：塞进与圆点等高的行盒，与圆点对中。"""
        text = ft.Text(
            self.items[index].title,
            size=TITLE_SIZE,
            weight=(ft.FontWeight.W_600 if status in ("process", "finish") else None),
            color=TEXT_COLORS.get(status, ft.Colors.ON_SURFACE),
            text_align=ft.TextAlign.CENTER if self.centered else ft.TextAlign.LEFT,
            no_wrap=True,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
        if boxed:
            return ft.Container(
                height=self.dot_size,
                alignment=ft.Alignment.CENTER_LEFT,
                content=text,
            )
        return ft.Container(
            alignment=(
                ft.Alignment.CENTER if self.centered else ft.Alignment.CENTER_LEFT
            ),
            content=text,
        )

    def _desc(self, index: int) -> ft.Control | None:
        """描述文字；空描述返回 ``None``（调用方直接跳过）。"""
        desc = self.items[index].description
        if not desc:
            return None
        return ft.Container(
            alignment=(
                ft.Alignment.CENTER if self.centered else ft.Alignment.CENTER_LEFT
            ),
            content=ft.Text(
                desc,
                size=DESC_SIZE,
                color=MUTED,
                text_align=ft.TextAlign.CENTER if self.centered else ft.TextAlign.LEFT,
                max_lines=2,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
        )

    # ------------------------------------------------------------------
    # 三种布局
    # ------------------------------------------------------------------
    def build(self) -> ft.Control:
        if not self.items:
            return ft.Row()
        if self.simple:
            return self._simple_row()
        if self.direction == "vertical":
            return self._vertical()
        return self._horizontal()

    def _horizontal(self) -> ft.Control:
        """横向：每步等宽，圆点在格心，相邻两半线拼成连续的一条。"""
        cells: list[ft.Control] = []
        for index in range(len(self.items)):
            status = self.status(index)
            head = ft.Row(
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    self._seg(index),
                    self.dot(index, status),
                    self._seg(index + 1),
                ],
            )
            cells.append(
                self._cell(
                    index,
                    ft.Column(
                        spacing=TEXT_GAP,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            c
                            for c in (
                                head,
                                self._title(index, status),
                                self._desc(index),
                            )
                            if c is not None
                        ],
                    ),
                )
            )
        return ft.Row(
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.START,
            controls=cells,
        )

    def _vertical(self) -> ft.Control:
        """垂直：左侧一条轴轨，圆点与标题首行居中对齐。"""
        rows: list[ft.Control] = []
        last = len(self.items) - 1
        for index in range(len(self.items)):
            status = self.status(index)
            side = self.dot_size
            rail = ft.Stack(
                width=side,
                controls=[
                    # 每格只画「离开这一步」的那段：从圆点下沿到行底。上一格
                    # 的那段正好停在本格圆点顶边，于是连线段两两相接、都不进
                    # 圆内 —— 半透明或空心的圆点里也就不会透出中轴线。
                    ft.Container(
                        left=(side - LINE) / 2,
                        top=side,
                        bottom=0,
                        width=LINE,
                        bgcolor=self.line_color(index + 1) or HIDDEN,
                    ),
                    ft.Container(
                        left=0,
                        top=0,
                        width=side,
                        height=side,
                        alignment=ft.Alignment.CENTER,
                        content=self.dot(index, status),
                    ),
                ],
            )
            body = ft.Container(
                expand=True,
                padding=ft.Padding.only(
                    left=RAIL_GAP, bottom=0 if index == last else ROW_GAP
                ),
                content=ft.Column(
                    spacing=DESC_GAP,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        c
                        for c in (
                            self._title(index, status, boxed=True),
                            self._desc(index),
                        )
                        if c is not None
                    ],
                ),
                **self._hot_kwargs(index),
            )
            rows.append(
                ft.Row(
                    spacing=0,
                    # intrinsic_height + STRETCH：轴轨 Stack 的固有高度是 0，
                    # 先按内容量出整行高度再把轴轨拉满；少了它整行会炸到无界高。
                    intrinsic_height=True,
                    vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[rail, body],
                )
            )
        return ft.Column(spacing=0, controls=rows)

    def _simple_row(self) -> ft.Control:
        """简洁模式：``① 标题 › ② 标题``，当前步高亮，整块可点。"""
        cells: list[ft.Control] = []
        for index in range(len(self.items)):
            status = self.status(index)
            chip = ft.Container(
                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                border_radius=8,
                content=ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        self.dot(index, status, side=DOT_SMALL),
                        ft.Text(
                            self.items[index].title,
                            size=TITLE_SIZE,
                            weight=(
                                ft.FontWeight.W_600
                                if status in ("process", "finish")
                                else None
                            ),
                            color=TEXT_COLORS.get(status, ft.Colors.ON_SURFACE),
                            no_wrap=True,
                        ),
                    ],
                ),
                **self._hot_kwargs(index),
            )
            cells.append(chip)
            if index < len(self.items) - 1:
                cells.append(
                    ft.Icon(
                        ft.Icons.CHEVRON_RIGHT,
                        size=16,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    )
                )
        # 不用 ``wrap``：Row 交给 Flutter 的是 Wrap，宽度约束是 loose 时会塌成
        # "一项一行"。步骤条本就该是一行，放不下时横向滚动更符合桌面直觉。
        return ft.Row(
            spacing=2,
            scroll=ft.ScrollMode.AUTO,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=cells,
        )

    def _cell(self, index: int, content: ft.Control) -> ft.Container:
        """横向的一格：本身是 Row 的 flex 子项（``expand``），所以整格等宽。

        横向不留内边距 —— 相邻两格各自的半段线要严丝合缝地对上，
        留一点缝就会露出断口。
        """
        return ft.Container(
            expand=True,
            padding=ft.Padding.only(top=4, bottom=8),
            border_radius=8,
            content=content,
            **self._hot_kwargs(index),
        )


@ft.component
def Step(
    steps: list[StepItem | dict[str, Any]] | None = None,
    active: int = 0,
    direction: str = "horizontal",
    process_status: str = "process",
    finish_status: str = "finish",
    align_center: bool = True,
    simple: bool = False,
    clickable: bool = False,
    on_change: Callable[[int], None] | None = None,
    dot_size: int = DOT,
) -> ft.Control:
    """步骤条：按 ``active`` 受控渲染，点击只回调 ``on_change``。

    Args:
        steps: :class:`StepItem` 列表，也接受 ``{"title": ..., "description": ...}``
            这种字典写法。
        active: 当前进行到第几步（从 0 开始）；``-1`` 表示一步都没开始。
        direction: ``horizontal``（默认）或 ``vertical``。
        process_status: 当前步的状态，默认 ``process``；想让当前步报错就给 ``error``。
        finish_status: 当前步之前那些步的状态，默认 ``finish``。
        align_center: 横向模式文字是否居中（默认 ``True``）；``False`` 时左对齐。
        simple: 简洁模式 —— 一行序号 + 标题，步骤间用 ``›`` 分隔。
        clickable: 整步可点（触发 :attr:`on_change`）；简洁模式默认开启。
        on_change: 点击回调，参数是被点中的步骤下标。
        dot_size: 圆点直径，默认 28。

    Notes:
        ``active`` 是唯一真源：组件不持有也不修改它。点击某一步只在可交互且
        不是当前步时调用一次 ``on_change(index)``；调用方更新 ``active`` 后本组件
        重渲染，状态、圆点、连接线与文字颜色随之重新派生。
    """
    return _StepModel.of(
        steps,
        active=active,
        direction=direction,
        process_status=process_status,
        finish_status=finish_status,
        align_center=align_center,
        simple=simple,
        clickable=clickable,
        on_change=on_change,
        dot_size=dot_size,
    ).build()

# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------
def _as_item(raw: StepItem | dict[str, Any]) -> StepItem:
    return raw if isinstance(raw, StepItem) else StepItem(**raw)


def _norm_status(value: str | None) -> str | None:
    """非法状态返回 ``None``。"""
    if not value:
        return None
    return value if value in STATUSES else None


def _default_icon(status: str) -> ft.IconData | None:
    if status == "finish":
        return ft.Icons.CHECK
    if status == "error":
        return ft.Icons.CLOSE
    return None


def _glyph(
    icon: ft.IconData | None, side: float, index: int, color: ft.ColorValue
) -> ft.Control:
    """圆点内容：有图标画图标，没有就画序号（从 1 开始）。"""
    if icon is not None:
        return ft.Icon(icon, size=side * 0.54, color=color)
    return ft.Text(
        str(index + 1),
        size=max(12.0, side * 0.46),
        weight=ft.FontWeight.W_600,
        color=color,
    )


# ---------------------------------------------------------------------------
# 示例（也是本组件的视觉验收页）
# ---------------------------------------------------------------------------
_MUTED = ft.Colors.ON_SURFACE_VARIANT


def _echo(active: int, steps: tuple[StepItem, ...]) -> ft.Control:
    """把当前步读出来 —— 步骤条是受控的，它只画「第几步」，流程归调用方。"""
    index = min(max(active, 0), len(steps) - 1)
    return ft.Text(
        f"active = {active} · 第 {index + 1} 步「{steps[index].title}」",
        size=FONT_SIZE["small"],
        color=_MUTED,
    )


_STEPS = (
    StepItem("填写信息", "账号与联系方式"),
    StepItem("验证邮箱", "点击邮件里的链接"),
    StepItem("设置偏好", "语言、时区与通知"),
    StepItem("完成", "开始使用"),
)


@ft.component
def _basic() -> ft.Control:
    """横向四步：已完成打勾，当前步高亮，点哪步跳哪步。"""
    active, set_active = ft.use_state(1)
    return ft.Column(
        spacing=16,
        controls=[
            Step(
                steps=list(_STEPS),
                active=active,
                clickable=True,
                on_change=set_active,
            ),
            _echo(active, _STEPS),
        ],
    )


_VERTICAL_STEPS = (
    StepItem("准备镜像", "约 1.2 GB，走内网仓库"),
    StepItem("构建容器", "缓存命中时约 30 秒"),
    StepItem("推送镜像", "推送到 registry.example"),
    StepItem("滚动更新", "每批 2 个实例，失败自动回滚"),
)


@ft.component
def _vertical() -> ft.Control:
    """竖向：左侧一条轴轨，描述跟在标题下面。"""
    active, set_active = ft.use_state(1)
    return ft.Column(
        spacing=12,
        controls=[
            ft.Container(
                max_width=360,
                alignment=ft.Alignment.TOP_LEFT,
                content=Step(
                    steps=list(_VERTICAL_STEPS),
                    active=active,
                    direction="vertical",
                    clickable=True,
                    on_change=set_active,
                ),
            ),
            _echo(active, _VERTICAL_STEPS),
        ],
    )


@ft.component
def _simple_and_error() -> ft.Control:
    """简洁模式收成一行；出错态把当前步换成红色叉。"""
    active, set_active = ft.use_state(2)
    return ft.Column(
        spacing=12,
        controls=[
            ft.Text(
                "simple：一行装下整条流程，适合放进工具栏",
                size=FONT_SIZE["small"],
                color=_MUTED,
            ),
            Step(steps=list(_STEPS), active=active, simple=True, on_change=set_active),
            ft.Text(
                "error：第 3 步失败，前面的步骤仍然算已完成",
                size=FONT_SIZE["small"],
                color=_MUTED,
            ),
            Step(
                steps=[
                    StepItem("校验文件"),
                    StepItem("上传"),
                    StepItem("写入", "磁盘已满", status="error"),
                    StepItem("完成"),
                ],
                active=2,
            ),
        ],
    )


_BASIC_CODE = """@ft.component
def Wizard():
    active, set_active = ft.use_state(1)
    return Step(
        steps=[
            StepItem("填写信息", "账号与联系方式"),
            StepItem("验证邮箱", "点击邮件里的链接"),
            StepItem("完成", "开始使用"),
        ],
        active=active,        # 下标小于它的步骤自动打勾
        clickable=True,       # 整步可点，回调给下标
        on_change=set_active,
    )"""

_VERTICAL_CODE = """@ft.component
def DeploySteps():
    active, set_active = ft.use_state(0)
    return Step(
        steps=[StepItem("准备镜像", "约 1.2 GB"), StepItem("构建容器", "约 30 秒")],
        active=active,
        direction="vertical",
        clickable=True,
        on_change=set_active,
    )"""

SPEC = Spec(
    name="Step",
    summary="把一件事拆成几步，并指出现在走到第几步。",
    definition=(
        "步骤条把有先后顺序的流程摊平：一步一个圆点，圆点之间用线连起来，颜色走过哪段就"
        "算到哪段。状态只有四种 —— 未开始、进行中、已完成、出错，默认按 active 的位置推导，"
        "也可以在单步上钉死。横向用于页头，竖向用于侧栏，简洁模式收成一行放进工具栏。"
    ),
    anatomy=[
        (
            "圆点",
            (
                "26px。进行中是淡主色底 + 主色描边，已完成主色实底 + 对勾，"
                "出错实底红 + 叉，未开始灰描边 + 序号。"
            ),
        ),
        (
            "连接线",
            (
                "2px。走过的段用主色，没走到的是 OUTLINE_VARIANT；"
                "首尾两端留空占位，圆点才不会偏向一侧。"
            ),
        ),
        (
            "标题",
            "当前步与已完成加粗，进行中转主色、出错转红；横向超长省略，不折行。",
        ),
        ("描述", "标题下方 12px 次要色，最多两行 —— 再多就把步骤条撑成正文了。"),
        (
            "序号与图标",
            "没给自定义图标时画 1、2、3；已完成与出错改用对勾 / 叉，避免和序号混着看。",
        ),
    ],
    when=[
        "注册、下单、部署这类有明确先后顺序的多步流程",
        "需要让用户知道「还剩几步」，而不只是「正在等」",
        "提交之后展示处理链路：校验 → 排队 → 执行 → 完成",
    ],
    avoid=[
        "只是并列的几个视图：用 Tabs，步骤条会让人以为其中有依赖关系",
        "回答「我在哪一层」：用面包屑，步骤条表达的是进度不是层级",
        "只有两步：一个按钮或一句说明更直接，两条连线的仪式感大于信息量",
    ],
    examples=[
        Example(
            "基础用法",
            _basic,
            hint="四步流程停在第 2 步；点任意一步即可跳转，state 跟着回写。",
            code=_BASIC_CODE,
        ),
        Example(
            "竖向",
            _vertical,
            hint="左侧一条轴轨，圆点与标题首行居中对齐；描述最多两行。",
            code=_VERTICAL_CODE,
        ),
        Example(
            "简洁模式与出错",
            _simple_and_error,
            hint="simple 收成一行「① 标题 › ② 标题」；第二条把第 3 步钉成 error。",
        ),
    ],
    api=[
        Api(
            "steps",
            "list[StepItem | dict]",
            "[]",
            '步骤列表；也接受 {"title": ...} 的字典写法',
        ),
        Api("active", "int", "0", "当前步下标（0 起）；-1 表示一步都没开始"),
        Api(
            "direction",
            "str",
            '"horizontal"',
            "horizontal 横向平铺 / vertical 左侧轴轨",
        ),
        Api("process_status", "str", '"process"', "当前步的状态；想报错就传 error"),
        Api("finish_status", "str", '"finish"', "当前步之前那些步的状态"),
        Api("align_center", "bool", "True", "横向时标题居中；竖向与简洁模式始终左对齐"),
        Api("simple", "bool", "False", "简洁模式：一行序号 + 标题，用 › 分隔"),
        Api(
            "clickable",
            "bool",
            "False",
            "整步可点；简洁模式下默认就是可点的（仍需接 on_change）",
        ),
        Api(
            "on_change",
            "Callable[[int], None] | None",
            "None",
            "点击回调，参数是被点中的下标",
        ),
        Api("dot_size", "int", "26", "圆点直径；改它轴轨仍与圆点对齐"),
    ],
    notes=[
        tip(
            "点击只调用一次 on_change(index)：组件内部不保存也不修改 active，"
            "重复点当前步、不可交互或未接 on_change 时都不回调。active 是真源，"
            "由调用方持有；在回调里 set_state 更新它，Step 随父组件重渲染派生出"
            "新的状态。"
        ),
        info(
            "竖向的连线逐格画：每格只画圆点下沿到行底这一段，所以线停在圆点边缘、"
            "不穿进圆内；颜色按「这一步是否已经走过」取值，当前步上方主色、下方灰色，"
            "与横向模式的进度一致。"
        ),
        info(
            "StepItem.status 钉死的状态优先于 active 推导，适合「流程停在第 3 步、但第 2 步"
            "其实已经失败」这种真实场景。"
        ),
    ],
    tags=("步骤", "步骤条", "流程", "steps", "wizard"),
)


if __name__ == "__main__":
    run(SPEC)
