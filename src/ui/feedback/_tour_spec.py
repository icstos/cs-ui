"""漫游指引的 SPEC 与示例（文档站 / ``python tour.py`` 用）。

只放「文档数据 + 可交互演示」：演示看板、示例代码字符串与 ``SPEC``。
组件实现不依赖本模块；公开模块 ``ui.feedback.tour`` 用模块级 ``__getattr__``
按需加载 ``SPEC``，导入组件不会顺带构建示例。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import flet as ft

from ui.core.constants import ButtonSize, ButtonVariant, StyleType
from ui.core.spec import Example, Spec, caption, info, run, tip, warn
from ui.core.tokens import (
    CONTROL_HEIGHT,
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    hairline,
)
from ui.feedback.tour import Tour, TourAnchor, TourStep
from ui.feedback._look import accent as _accent
from ui.feedback.tour_logic import event_origin as _event_origin
from ui.input.button import Button
from ui.input.switch import Switch


# ---------------------------------------------------------------------------
# 示例
# ---------------------------------------------------------------------------
_BOARD_W = 544
_BOARD_H = 216
_BASIC_RECTS: tuple[tuple[float, float, float, float], ...] = (
    (16, 16, 160, 96),
    (184, 16, 160, 96),
    (352, 16, 160, 96),
    (16, 128, 512, 72),
)
_PLACE_W = 480
_PLACE_H = 240
_TILE_W = 216
_TILE_H = 96
_TILE_RECTS: tuple[tuple[float, float], ...] = (
    (16, 16),
    (248, 16),
    (16, 128),
    (248, 128),
)
_PLACEMENTS_DEMO = ("bottom", "top", "right", "left")
_PLACEMENT_LABELS = ("下方", "上方", "右侧", "左侧")
_PLACEMENT_ICONS = (
    ft.Icons.ARROW_DOWNWARD_ROUNDED,
    ft.Icons.ARROW_UPWARD_ROUNDED,
    ft.Icons.ARROW_FORWARD_ROUNDED,
    ft.Icons.ARROW_BACK_ROUNDED,
)
_TILE_STYLES = (
    StyleType.INFO,
    StyleType.SUCCESS,
    StyleType.WARNING,
    StyleType.PRIMARY,
)
_COUNTER_W = 352
_COUNTER_H = 168
_COUNTER_RECTS: tuple[tuple[float, float, float, float], ...] = (
    (16, 16, 232, 136),
    (264, 32, 72, 40),
)


def _with_tour(body: ft.Control, tour: Tour) -> ft.Control:
    """叠一个 0×0 的宿主：``Tour`` 的浮层不占布局，宿主只负责注册组件。"""
    return ft.Stack(controls=[body, tour.ui()])


def _board(width: float, height: float, cells: list[ft.Control]) -> ft.Control:
    return ft.Container(
        width=width,
        height=height,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["lg"]),
        content=ft.Stack(controls=cells),
    )


def _metric_card(
    rect: tuple[float, float, float, float],
    icon: ft.IconData,
    label: str,
    value: str,
    delta: str,
) -> ft.Control:
    x, y, w, h = rect
    return ft.Container(
        left=x,
        top=y,
        width=w,
        height=h,
        padding=ft.Padding.all(SPACE["3"]),
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        content=ft.Column(
            tight=True,
            spacing=SPACE["1"],
            controls=[
                ft.Row(
                    spacing=SPACE["2"],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(
                            icon,
                            size=ICON_SIZE["md"],
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                        ft.Text(
                            label,
                            size=FONT_SIZE["small"],
                            color=ft.Colors.ON_SURFACE_VARIANT,
                            no_wrap=True,
                        ),
                    ],
                ),
                ft.Text(
                    value,
                    size=FONT_SIZE["headline"],
                    weight=FONT_WEIGHT["semibold"],
                    color=ft.Colors.ON_SURFACE,
                ),
                ft.Text(
                    delta,
                    size=FONT_SIZE["caption"],
                    color=_accent(StyleType.SUCCESS),
                ),
            ],
        ),
    )


def _action_card(rect: tuple[float, float, float, float]) -> ft.Control:
    x, y, w, h = rect
    return ft.Container(
        left=x,
        top=y,
        width=w,
        height=h,
        padding=ft.Padding.symmetric(
            horizontal=SPACE["4"], vertical=SPACE["3"]
        ),
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        alignment=ft.Alignment.CENTER_LEFT,
        content=ft.Row(
            spacing=SPACE["3"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(
                    ft.Icons.TUNE_ROUNDED,
                    size=ICON_SIZE["xl"],
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                ft.Column(
                    tight=True,
                    spacing=2,
                    controls=[
                        ft.Text(
                            "快捷操作",
                            size=FONT_SIZE["body"],
                            weight=FONT_WEIGHT["semibold"],
                            color=ft.Colors.ON_SURFACE,
                        ),
                        ft.Text(
                            "导出数据 · 分享报告 · 调整时间范围",
                            size=FONT_SIZE["small"],
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                    ],
                ),
                ft.Container(expand=True),
                ft.Container(
                    padding=ft.Padding.symmetric(
                        horizontal=SPACE["3"], vertical=SPACE["1"]
                    ),
                    border_radius=ft.BorderRadius.all(RADIUS["full"]),
                    bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                    content=ft.Text(
                        "导出",
                        size=FONT_SIZE["small"],
                        color=_accent(StyleType.PRIMARY),
                    ),
                ),
            ],
        ),
    )


def _basic_board() -> ft.Control:
    return _board(
        _BOARD_W,
        _BOARD_H,
        [
            _metric_card(
                _BASIC_RECTS[0],
                ft.Icons.VISIBILITY_OUTLINED,
                "今日访问",
                "12,486",
                "较昨日 +8.2%",
            ),
            _metric_card(
                _BASIC_RECTS[1],
                ft.Icons.INSIGHTS_OUTLINED,
                "转化率",
                "4.7%",
                "连续 6 天上升",
            ),
            _metric_card(
                _BASIC_RECTS[2],
                ft.Icons.SAVINGS_OUTLINED,
                "今日收入",
                "¥ 86,204",
                "完成月度目标的 64%",
            ),
            _action_card(_BASIC_RECTS[3]),
        ],
    )


def _basic_tour(on_close: Callable[[int], None]) -> Tour:
    return Tour(
        steps=[
            TourStep(
                title="三个关键指标",
                content="访问、转化与收入并排放在首屏，数值每 5 分钟刷新一次。",
            ),
            TourStep(
                title="实时趋势",
                content="悬停任意曲线可以查看具体时刻；「导出」会把当前视图带走。",
            ),
            TourStep(
                title="快捷操作",
                content="漫游只高亮当前元素，其余页面被遮光盖住；点「完成」结束。",
                style_type=StyleType.INFO,
                placement="top",
            ),
        ],
        on_close=on_close,
    )


@ft.component
def _demo_basic() -> ft.Control:
    result, set_result = ft.use_state("")
    origin = ft.use_ref(lambda: {"xy": None}).current
    tour = ft.use_ref(
        lambda: _basic_tour(
            lambda index: set_result(f"漫游结束，停在第 {index + 1} 步")
        )
    ).current

    def capture(event: Any) -> None:
        xy = _event_origin(event)
        if xy is not None:
            origin["xy"] = xy

    def start(_e: Any = None) -> None:
        xy = origin["xy"]
        if xy is not None:
            bx = xy[0]
            by = xy[1] + CONTROL_HEIGHT["sm"] + SPACE["4"]
            targets = (_BASIC_RECTS[0], _BASIC_RECTS[1], _BASIC_RECTS[3])
            for step, rect in zip(tour.steps, targets, strict=True):
                step.anchor = TourAnchor(
                    bx + rect[0], by + rect[1], rect[2], rect[3]
                )
        tour.start()

    body = ft.Column(
        spacing=SPACE["4"],
        horizontal_alignment=ft.CrossAxisAlignment.START,
        controls=[
            ft.GestureDetector(
                on_hover=capture,
                on_tap_down=capture,
                content=Button(
                    "开始漫游",
                    style_type=StyleType.PRIMARY,
                    size=ButtonSize.SMALL,
                    on_click=start,
                ),
            ),
            _basic_board(),
            caption(
                result
                or "先把指针移到按钮上再点：锚点来自指针事件，不是自动测量。"
            ),
        ],
    )
    return _with_tour(body, tour)


_PLACEMENT_CONTENT = (
    "默认方位。卡片居中挂在锚点下面，箭头指向锚点中心。",
    "靠近页面底部时选上方；空间不够会自动翻到下侧。",
    "横向空间富余时更省纵向高度，长文案适合放在侧边。",
    "同样会在贴边时翻到右侧，并始终夹在页面安全边距内。",
)


def _placement_tour(on_close: Callable[[int], None]) -> Tour:
    return Tour(
        steps=[
            TourStep(
                title=f"{label}定位",
                content=content,
                placement=placement,
                style_type=style,
            )
            for label, content, placement, style in zip(
                _PLACEMENT_LABELS,
                _PLACEMENT_CONTENT,
                _PLACEMENTS_DEMO,
                _TILE_STYLES,
                strict=True,
            )
        ],
        width=280,
        sign_type="count",
        on_close=on_close,
    )


def _placement_tile(
    index: int, on_tap: Callable[[Any], None]
) -> ft.Control:
    x, y = _TILE_RECTS[index]
    style = _TILE_STYLES[index]
    return ft.Container(
        left=x,
        top=y,
        width=_TILE_W,
        height=_TILE_H,
        padding=ft.Padding.all(SPACE["4"]),
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        ink=True,
        on_tap_down=on_tap,
        tooltip=f"点击查看{_PLACEMENT_LABELS[index]}定位",
        content=ft.Row(
            spacing=SPACE["3"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(
                    _PLACEMENT_ICONS[index],
                    size=ICON_SIZE["xl"],
                    color=_accent(style),
                ),
                ft.Column(
                    tight=True,
                    spacing=2,
                    controls=[
                        ft.Text(
                            f"{_PLACEMENT_LABELS[index]}定位",
                            size=FONT_SIZE["title"],
                            weight=FONT_WEIGHT["semibold"],
                            color=ft.Colors.ON_SURFACE,
                        ),
                        ft.Text(
                            "点击从这里开始一步漫游",
                            size=FONT_SIZE["small"],
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                    ],
                ),
            ],
        ),
    )


@ft.component
def _demo_placement() -> ft.Control:
    result, set_result = ft.use_state("")
    tour = ft.use_ref(
        lambda: _placement_tour(
            lambda index: set_result(
                f"停在「{_PLACEMENT_LABELS[index]}」这一步"
            )
        )
    ).current

    def pick(index: int) -> Callable[[Any], None]:
        def handler(event: Any) -> None:
            anchor = TourAnchor.of_event(event, _TILE_W, _TILE_H)
            if anchor is not None:
                # 由被点的这一块反推出整块面板的原点，四步都带上自己的锚点，
                # 之后按「下一步」时卡片仍贴着对应方块，而不是退回居中。
                bx = anchor.x - _TILE_RECTS[index][0]
                by = anchor.y - _TILE_RECTS[index][1]
                for i, (x, y) in enumerate(_TILE_RECTS):
                    tour.steps[i].anchor = TourAnchor(
                        bx + x, by + y, _TILE_W, _TILE_H
                    )
            tour.start(index)

        return handler

    body = ft.Column(
        spacing=SPACE["4"],
        horizontal_alignment=ft.CrossAxisAlignment.START,
        controls=[
            _board(
                _PLACE_W,
                _PLACE_H,
                [
                    _placement_tile(i, pick(i))
                    for i in range(len(_TILE_RECTS))
                ],
            ),
            caption(
                result or "直接点任意一块：这一步的锚点就是被点的控件。"
            ),
        ],
    )
    return _with_tour(body, tour)


def _counter_tour(on_close: Callable[[int], None]) -> Tour:
    return Tour(
        steps=[
            TourStep(
                title="实时计数",
                content="遮罩只负责提示，不做拦截：右侧按钮在漫游中依然可以按。",
                placement="right",
                style_type=StyleType.INFO,
            ),
            TourStep(
                title="点击穿透",
                content=(
                    "按 + / −，数字会直接变化。背后页面始终能点到，"
                    "这就是 permeable=True。"
                ),
                placement="right",
                style_type=StyleType.SUCCESS,
            ),
        ],
        width=300,
        permeable=True,
        sign_type="bar",
        on_close=on_close,
    )


def _count_card(count: int) -> ft.Control:
    x, y, w, h = _COUNTER_RECTS[0]
    return ft.Container(
        left=x,
        top=y,
        width=w,
        height=h,
        padding=ft.Padding.all(SPACE["6"]),
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        content=ft.Column(
            tight=True,
            spacing=SPACE["1"],
            controls=[
                ft.Text(
                    "当前计数",
                    size=FONT_SIZE["small"],
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                ft.Text(
                    str(count),
                    size=FONT_SIZE["display"],
                    weight=FONT_WEIGHT["semibold"],
                    color=ft.Colors.ON_SURFACE,
                ),
                ft.Text(
                    "漫游期间也能按右侧按钮",
                    size=FONT_SIZE["caption"],
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
            ],
        ),
    )


def _step_button(
    top: float,
    icon: ft.IconData,
    tooltip: str,
    on_click: Callable[[Any], None],
    *,
    primary: bool = False,
) -> ft.Control:
    x, _, w, h = _COUNTER_RECTS[1]
    return ft.Container(
        left=x,
        top=top,
        width=w,
        height=h,
        alignment=ft.Alignment.CENTER,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        border=hairline(),
        border_radius=ft.BorderRadius.all(RADIUS["md"]),
        content=Button(
            icon=icon,
            tooltip=tooltip,
            size=ButtonSize.SMALL,
            style_type=StyleType.PRIMARY if primary else StyleType.DEFAULT,
            variant=(
                ButtonVariant.SOLID if primary else ButtonVariant.SOFT
            ),
            on_click=on_click,
        ),
    )


@ft.component
def _demo_permeable() -> ft.Control:
    count, set_count = ft.use_state(0)
    hide, set_hide = ft.use_state(False)
    result, set_result = ft.use_state("")
    origin = ft.use_ref(lambda: {"xy": None}).current
    tour = ft.use_ref(
        lambda: _counter_tour(
            lambda index: set_result(f"漫游结束，停在第 {index + 1} 步")
        )
    ).current

    def capture(event: Any) -> None:
        xy = _event_origin(event)
        if xy is not None:
            origin["xy"] = xy

    def start(_e: Any = None) -> None:
        xy = origin["xy"]
        if xy is not None:
            bx = xy[0]
            by = xy[1] + CONTROL_HEIGHT["sm"] + SPACE["4"]
            for step, rect in zip(tour.steps, _COUNTER_RECTS, strict=True):
                step.anchor = TourAnchor(
                    bx + rect[0], by + rect[1], rect[2], rect[3]
                )
        tour.start()

    def flip(value: bool) -> None:
        set_hide(value)
        tour.hide_mask = value

    board = _board(
        _COUNTER_W,
        _COUNTER_H,
        [
            _count_card(count),
            _step_button(
                _COUNTER_RECTS[1][1],
                ft.Icons.ADD_ROUNDED,
                "加一",
                lambda _e: set_count(count + 1),
                primary=True,
            ),
            _step_button(
                _COUNTER_RECTS[1][1] + _COUNTER_RECTS[1][3] + SPACE["4"],
                ft.Icons.REMOVE_ROUNDED,
                "减一",
                lambda _e: set_count(count - 1),
            ),
        ],
    )
    body = ft.Column(
        spacing=SPACE["4"],
        horizontal_alignment=ft.CrossAxisAlignment.START,
        controls=[
            ft.Row(
                spacing=SPACE["4"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.GestureDetector(
                        on_hover=capture,
                        on_tap_down=capture,
                        content=Button(
                            "开始漫游",
                            style_type=StyleType.PRIMARY,
                            size=ButtonSize.SMALL,
                            on_click=start,
                        ),
                    ),
                    ft.Row(
                        spacing=SPACE["2"],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            Switch(value=hide, on_toggle=flip).ui(),
                            ft.Text(
                                "隐藏遮罩",
                                size=FONT_SIZE["small"],
                                color=ft.Colors.ON_SURFACE_VARIANT,
                            ),
                        ],
                    ),
                ],
            ),
            board,
            caption(
                result
                or "漫游中直接点 + / −；勾选「隐藏遮罩」可以看 hide_mask 的形态。"
            ),
        ],
    )
    return _with_tour(body, tour)


_BASIC_CODE = """\
tour = Tour(
    steps=[
        TourStep(anchor=card_1, title="三个关键指标", content="…"),
        TourStep(anchor=card_2, title="实时趋势", content="…"),
        TourStep(anchor=actions, title="快捷操作", content="…", placement="top"),
    ],
    on_close=lambda index: print("停在", index + 1),
)
Column([Button("开始漫游", on_click=lambda _e: tour.start()), tour.ui()])
"""

_PLACEMENT_CODE = """\
tour = Tour(
    steps=[
        TourStep(anchor=a, title="下方定位", content="…", placement="bottom"),
        TourStep(anchor=b, title="上方定位", content="…", placement="top"),
        TourStep(anchor=c, title="右侧定位", content="…", placement="right",
                 style_type=StyleType.WARNING),
    ],
    sign_type="count",
    width=280,
)
"""

_PERMEABLE_CODE = """\
tour = Tour(
    steps=[
        TourStep(anchor=counter, title="实时计数", content="…", placement="right"),
        TourStep(anchor=plus, title="点击穿透", content="…", placement="right"),
    ],
    permeable=True,       # 漫游期间背后页面照样能点
    sign_type="bar",
)
tour.start()
"""

SPEC = Spec(
    name="Tour",
    summary="按顺序介绍界面上的几个位置：遮光聚光 + 跟随目标的步骤卡片。",
    definition=(
        "漫游指引解决的是「新功能在哪里、先后怎么用」：它把页面其余部分压暗，"
        "在目标控件周围留出一块聚光孔，再把一张带步骤进度的卡片摆到旁边。"
        "和一次性提示不同，它有明确的顺序与终点 —— 用户随时知道自己在第几步、"
        "还剩几步、怎么退出。"
    ),
    anatomy=[
        (
            "聚光孔",
            "遮罩上挖出的矩形，锚点元素保持原亮度；padding 控制外扩量，"
            "圆角与描边让孔和页面分隔得干净。",
        ),
        (
            "指引卡",
            "标题、正文、进度与操作。宽度会被页面收敛；高度跟着内容走，"
            "换步时贴边的一侧保持不动，卡片不会压到目标。",
        ),
        (
            "箭头",
            "从卡片边缘指向锚点的 45° 小方块；空间不够时整卡翻到另一侧，"
            "箭头随锚点中心落在卡片边上。",
        ),
        (
            "遮罩",
            "四块矩形围住聚光孔，只压孔外。permeable=True 时点击穿透，"
            "hide_mask=True 时遮罩与拦截一起消失。",
        ),
        ("进度", "dot / bar / count 三种形态，圆点也是可点的跳步入口。"),
    ],
    when=[
        "新功能首次上线，需要按顺序指出几个入口",
        "一个流程横跨多个控件，用户容易漏掉其中一步",
        "演示或培训界面，需要把注意力钉在指定区域",
    ],
    avoid=[
        "只有一句提示：用 Message / Tooltip，别为一行字铺全屏遮罩",
        "必须处理才能继续：用 AlertDialog 或模态表单，漫游只是可选引导",
        "目标会随滚动或布局频繁移动：先解决定位，再上漫游",
    ],
    examples=[
        Example(
            "基础漫游",
            _demo_basic,
            hint=(
                "三步走完一张仪表盘：聚光孔、位置切换、完成回调。"
                "锚点由按钮悬停事件采集。"
            ),
            code=_BASIC_CODE,
        ),
        Example(
            "定位与计数",
            _demo_placement,
            hint=(
                "点任意一块卡片，看聚光孔与卡片如何选边；"
                "计数标记同时回答「第几步 / 共几步」。"
            ),
            code=_PLACEMENT_CODE,
        ),
        Example(
            "点击穿透",
            _demo_permeable,
            hint=(
                "漫游期间 + / − 仍可点击，数字实时变化；"
                "勾选「隐藏遮罩」观察 hide_mask。"
            ),
            code=_PERMEABLE_CODE,
        ),
    ],
    target=Tour,
    notes=[
        tip(
            "锚点用 TourAnchor.of_event(e, w, h) 从指针事件采集；"
            "真实按钮建议包一层 GestureDetector(on_hover=…)，悬停不抢点击。"
        ),
        warn(
            "坐标是采集那一刻的页面坐标，漫游不跟随滚动与窗口缩放。"
            "布局变了就重新采集锚点，再调用 start()。"
        ),
        info(
            "hide_mask=True 会同时关闭点击拦截：看不见的遮罩不该让用户以为页面卡住。"
            "需要拦住背景时请保持遮罩打开。"
        ),
        info(
            "浮层挂在 page.overlay，只在 page.render / page.add 路径下显示；"
            "Router 的 manage_views=True 视图栈会盖住它（与本库所有浮层一致）。"
        ),
    ],
    tags=("漫游", "新手引导", "onboarding", "guide", "spotlight"),
)

if __name__ == "__main__":
    run(SPEC)
