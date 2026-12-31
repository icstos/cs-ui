"""漫游指引 (Tour) —— 按顺序把用户的注意力带到界面上的几个位置。

一份 :class:`Tour` 就是一组 :class:`TourStep`。每步记录"高亮哪儿、说什么"，
组件负责三件事：在遮罩上挖出聚光孔、把指引卡摆到孔旁边（空间不够就翻到另一
侧并画箭头）、把"上一步 / 下一步 / 完成"串成一条不会走丢的路径。

用法::

    tour = Tour(
        steps=[
            TourStep(anchor=TourAnchor.of_event(e, 120, 36), title="搜索", content="…"),
            TourStep(anchor=other, title="筛选", content="…", placement="bottom"),
        ],
        on_close=lambda index: print("停在", index + 1),
    )
    Column([Button("开始漫游", on_click=lambda _e: tour.start()), tour.ui()])

.. note::
    浮层挂在 ``page.overlay``，和本库所有浮层组件一样，只在 ``page.render`` /
    ``page.add`` 路径下显示；Router 的 ``manage_views=True`` 视图栈会把它盖住。

设计取舍
--------
- **锚点由指针事件给出，不做隐式测量**。Flet 没有"读取任意控件页面坐标"的
  接口；:meth:`TourAnchor.of_event` 用 ``global_position - local_position``
  还原原点，可复算、可单测。代价是页面滚动或窗口缩放后坐标会过期 —— 漫游
  不跟踪目标，重新采集一次再 ``start()`` 是调用方的责任。
- **一个页面只挂一个浮层节点**。节点与卡片外壳在首次显示时建好，之后只改
  位置与可见性；卡片内容按步整棵替换、**不迁移控件 ID**。浮层走
  ``page.update()`` 的非冻结 diff，把旧 ID 搬到新树上会让它把同 ID 控件当成
  "没变"而只补陈旧快照 —— 实测表现为第二步起按钮丢掉 cs-ui 样式退回 flet
  默认款。整树重建只是一张卡片十几个控件，换来每一步都按当前代码重新渲染。
- **遮罩是可点击穿透的选择，不是隐形的陷阱**。``permeable=True`` 时完全
  不拦点击；``hide_mask=True`` 时既隐藏遮罩也不拦点击 —— 看不见的屏障不该
  让用户以为页面卡住了。
- **聚光孔用四块遮罩围出来，不用超大投影**。投影的填充会透出透明盒子、把
  孔里也压暗；四块矩形只压孔外，边缘干净，也便于单测坐标。

模块分层（三件套 + 状态机门面）
------------------------------
* 纯逻辑 ``tour_logic.py``：锚点 / 卡片几何、选边翻转、遮罩与宿主矩形；
* 视图 ``_tour_view.py``：步骤卡片与 ``page.overlay`` 浮层（只读状态、不改状态）；
* 文档 ``_tour_spec.py``：示例、示例代码与 ``SPEC``（公开模块用 ``__getattr__``
  按需加载，导入组件不会构建示例）；
* 本模块：状态机与公开门面 —— 持有 ``active`` / ``index``、步骤流转与回调派发，
  并统一 re-export 公开名字。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import flet as ft

from ui.core.tokens import SPACE
from ui.feedback import _tour_view as _view
from ui.feedback._tour_view import _TourLayer as _TourLayer
from ui.feedback.tour_logic import (
    ARROW_INSET as ARROW_INSET,
    ARROW_SIZE as ARROW_SIZE,
    DOT_ACTIVE as DOT_ACTIVE,
    DOT_HIT as DOT_HIT,
    DOT_SIZE as DOT_SIZE,
    MASK_ALPHA as MASK_ALPHA,
    MAX_DOTS as MAX_DOTS,
    PLACEMENTS,
    RING_WIDTH as RING_WIDTH,
    SIGN_TYPES,
    SIGN_WIDTH as SIGN_WIDTH,
    TIP_GUESS as TIP_GUESS,
    TOOLTIP_GAP as TOOLTIP_GAP,
    TOOLTIP_MARGIN as TOOLTIP_MARGIN,
    TOOLTIP_WIDTH,
    TourAnchor,
    TourBox,
    TourStep,
    clamp_step,
    place_tooltip,
)

__all__ = [
    "PLACEMENTS",
    "SIGN_TYPES",
    "TourAnchor",
    "Tour",
    "TourBox",
    "TourStep",
    "place_tooltip",
]


# ---------------------------------------------------------------------------
# 组件（状态机）
# ---------------------------------------------------------------------------
@ft.observable
@dataclass
class Tour:
    """漫游指引：一组步骤按顺序把注意力带到页面的几个位置。

    Args:
        steps: 步骤列表。每步的锚点可以直接给，也可以在开始前用指针事件赋值。
        width: 指引卡宽度（会被页面宽度收敛）。
        padding: 聚光孔外扩量，默认 4px；每一步可用 ``TourStep.padding`` 覆盖。
        hide_mask: 隐藏遮罩与聚光孔描边，只剩卡片和箭头；同时关闭点击拦截。
        permeable: 允许点击穿到背后的页面。默认关闭 —— 引导期间误点背景
            通常不是用户想要的。
        closable: 卡片右上角是否有关闭按钮。
        sign_type: 头部标记，``dot``（圆点）/ ``bar``（竖条）/ ``count``（计数）。
        show_arrow: 是否画指向锚点的箭头；隐藏遮罩时可关掉。
        mask_color: 遮罩颜色；``None`` 用主题的 scrim（45%）。
        on_show: 首次打开时回调。
        on_change: 步骤切换回调，入参 ``(旧索引, 新索引)``。
        on_close: 关闭回调，入参关闭时所在的索引（从 0 数）。

    Notes:
        索引从 0 数；``current`` 返回当前 :class:`TourStep`，未打开时为 ``None``。
        最后一步的按钮文案自动变成"完成"，点击后关闭。
    """

    steps: Sequence[TourStep] = field(default_factory=list)
    width: float = TOOLTIP_WIDTH
    padding: float = SPACE["1"]
    hide_mask: bool = False
    permeable: bool = False
    closable: bool = True
    sign_type: str = "dot"
    show_arrow: bool = True
    mask_color: ft.ColorValue | None = None
    on_show: Callable[[], None] | None = None
    on_change: Callable[[int, int], None] | None = None
    on_close: Callable[[int], None] | None = None

    _active: bool = field(default=False, init=False, repr=False)
    _index: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.sign_type not in SIGN_TYPES:
            raise ValueError(
                f"sign_type 只能是 {SIGN_TYPES}，收到 {self.sign_type!r}"
            )
        if self.width <= 0:
            raise ValueError("width 必须大于 0")
        if self.padding < 0:
            raise ValueError("padding 不能为负")

    # ==================================================================
    # 对外查询
    # ==================================================================
    @property
    def active(self) -> bool:
        """漫游是否正打开着。"""
        return self._active

    @property
    def index(self) -> int:
        """当前第几步（从 0 数）。"""
        return self._index

    @property
    def current(self) -> TourStep | None:
        """当前这一步；未打开或没有步骤时为 ``None``。"""
        if not self._active or not self.steps:
            return None
        return self.steps[min(self._index, len(self.steps) - 1)]

    # ==================================================================
    # 状态变更（代码与卡片按钮共用）
    # ==================================================================
    def start(self, index: int = 0) -> None:
        """打开漫游并停在第 ``index`` 步；已打开时相当于跳步。"""
        target = clamp_step(index, len(self.steps))
        if target < 0:
            return
        was_active = self._active
        old = self._index
        self._active = True
        self._index = target
        self._repaint()
        if not was_active:
            if self.on_show is not None:
                self.on_show()
        elif target != old and self.on_change is not None:
            self.on_change(old, target)

    def go(self, index: int) -> None:
        """跳到第 ``index`` 步（越界夹到两端）；未打开时直接打开。"""
        if not self._active:
            self.start(index)
            return
        target = clamp_step(index, len(self.steps))
        if target < 0 or target == self._index:
            return
        old = self._index
        self._index = target
        self._repaint()
        if self.on_change is not None:
            self.on_change(old, target)

    def next(self) -> None:
        """下一步；最后一步时关闭。"""
        if not self._active:
            return
        if self._index >= len(self.steps) - 1:
            self.close()
            return
        self.go(self._index + 1)

    def prev(self) -> None:
        """上一步；已经在第一步时不动。"""
        if self._active and self._index > 0:
            self.go(self._index - 1)

    def close(self) -> None:
        """关闭漫游；把关闭时所在的索引交给 ``on_close``。"""
        if not self._active:
            return
        index = self._index
        self._active = False
        self._index = 0
        self._repaint()
        if self.on_close is not None:
            self.on_close(index)

    def toggle(self) -> None:
        """打开 / 关闭。"""
        if self._active:
            self.close()
        else:
            self.start()

    def _repaint(self) -> None:
        """请求重绘；不能叫 ``_notify``，那是 observable 注入的方法。"""
        self.notify()

    # ==================================================================
    # 渲染入口（实现见 _tour_view.py：只读状态，不改状态）
    # ==================================================================
    @ft.component
    def ui(self) -> ft.Control:
        """把浮层挂到页面上。``Tour`` 本身不占布局，宿主返回 0×0。"""
        return _view.render(self)

    def _build_tip(self, step: TourStep, tr: Any) -> ft.Control:
        """一张指引卡（单测与旧调用入口）；实现见视图层 ``build_tip``。"""
        return _view.build_tip(self, step, tr)


def __getattr__(name: str) -> Any:
    """按需加载 ``SPEC``（PEP 562）：导入组件不会顺带构建示例。"""
    if name == "SPEC":
        from ui.feedback._tour_spec import SPEC

        globals()["SPEC"] = SPEC
        return SPEC
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted({*globals(), "SPEC"})


if __name__ == "__main__":
    from ui.core.spec import run
    from ui.feedback._tour_spec import SPEC

    run(SPEC)
