"""穿梭框 (Transfer) —— 两列清单之间搬条目。

参考 Ant Design ``Transfer``。它和 :class:`~ui.input.MultiSelect` 不是一回事：

================  ==================================  ==========================
                  ``MultiSelect``                       ``Transfer``
================  ==================================  ==========================
形态               折叠下拉框，点开才看得见              两列常驻并列
一次看到           已选项（其余要点开）                  「已选 vs 未选」全貌
适合               标签、筛选项这类轻量多选              权限、成员、可见列这类
                                                        需要**对比着挑**的场景
================  ==================================  ==========================

用法::

    tr = Transfer(
        label="可见列",
        data_source=[
            TransferItem("name", "姓名"),
            TransferItem("dept", "部门", description="一级部门 / 二级部门"),
            TransferItem("salary", "薪资", disabled=True),
        ],
        target_keys=["name", "dept"],
        on_change=lambda keys: print(keys),
    )
    Column([tr.ui()])

四条实现取舍（改前先读）
------------------------
1. **不做双击移动**。单击行 = 勾选（AntD 的行为），双击在 Flutter 里必须挂
   ``on_double_tap``，而它与 ``on_tap`` 共存时**单击要等双击判定超时**才触发
   （约 300ms），勾选会明显发木。与其让每一次勾选都慢半拍，不如只保留单击。
   搬条目一律走中间的箭头 —— 一次搬一批，比双击一条条搬更符合"穿梭"的原意。
2. **``target_keys`` 恒按 ``data_source`` 排序**。移入顺序不参与排序，右侧
   因此永远和数据源同序，对拍（diff）、持久化、断言都可重复。移入次序本身
   也没有信息量 —— 真要排序就该有显式的排序功能，而不是靠点击先后。
3. **勾选是全局的，搜索只影响可见性**。搜索时已勾选的项即便被过滤掉，仍然
   算勾选、仍会被搬走（AntD 同此语义）。头部全选框的三态只看**当前可见项**，
   因为点它是在"对眼前这批"下决定 —— 两个半径都说得通，跟主流保持一致。
4. **悬停只在"换行"时重绘**。每行各挂 ``on_enter`` / ``on_exit``，鼠标划过
   一列会来几十次事件；比较"当前悬停的那一行"，没变就 return。

视觉分层（M3 的一个坑）
-----------------------
别用 ``SURFACE`` → ``SURFACE_CONTAINER_LOW`` → ``..._CONTAINER`` 这条阶梯去
区分「面板 / 列头」：container 层级在浅色下逐级变灰、在暗色下逐级变亮，**方向
是反的**。按浅色挑好的档位，切到暗色时列头就和列表反过来，看起来像是漏了样式。
本组件统一用 :func:`~ui.core.tokens.overlay` 叠在面板色上 —— 同一个 alpha 在
浅色下变暗、暗色下变亮，"谁更靠前"这层关系两种模式都成立，幅度也由 alpha 直接
控制（列头 6%，悬停 8%，勾选行 8% 主色 —— 后两者分别取自 ``state_layer``
与 ``selected_layer``，与其他组件同一档）。

三处刻意的取舍：

* **搜索框是线框，不是色块**。``SURFACE_CONTAINER_HIGHEST`` 在窄列里会横出
  一条全列最重的色带，视线先落到搜索框而不是列表；改成"面板底 + 一圈细线"
  之后它退成了背景里的一个工具。
* **中间是两个 32px 方块，不是一条分段组**。两个箭头方向相反，本来就是两个
  互不相干的动作；连成 40×81 的竖条后既像"一个开关"，比例上也成了根柱子。
* **列表用 ``expand`` 吃剩余高度，不按 ``height - 列头 - 搜索`` 硬算**。
  ``TextField`` 的真实高度由 Flutter 的 ``InputDecorator`` 决定，未必等于传进去
  的 ``height``；算小了列表会顶出面板底边，空态会下沉几十像素。

性能：一次渲染约 ``2 × 行数`` 个行控件，行是"复选框 + 一到两段文字"的扁结构；
勾选一次重绘整棵树，实测 40 行 × 2 列约 2ms。列表超出高度时内部滚动，
**不做分页** —— 桌面端滚轮比翻页自然，需要分段时请配合 ``show_search``。

.. note::
    不做键盘导航，原因同 :class:`~ui.display.tree.Tree`：``KeyboardListener`` 在重绘后
    会把焦点交给兄弟节点，没有稳定的控件级按键钩子。
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

import flet as ft

from ui.core.empty import empty_block, empty_line
from ui.core.i18n import t, use_t
from ui.core.responsive import use_compact
from ui.core.spec import Api, Example, Spec, caption, info, run, tip, warn
from ui.core.theme import use_theme
from ui.core.tokens import (
    FONT_SIZE,
    FONT_WEIGHT,
    RADIUS,
    SPACE,
    disabled_layer,
    hairline,
    overlay,
    selected_layer,
    state_layer,
)
from ui.input.button import Button
from ui.input.input import Label
from ui.input.search_field import SearchField, SearchFieldPalette

__all__ = [
    "DIRECTIONS",
    "Transfer",
    "TransferItem",
    "check_state",
    "match_items",
    "move_targets",
    "split_items",
]

# ---------------------------------------------------------------------------
# 尺寸
#
# 横向只用一个栅格：面板内容左右各让 ``PAD`` 出去，所以搜索框、行色块、滚动条
# 全在同一条竖线上。列头再多让一个 ``PAD`` —— 它比行少一层内边距，多让这一档
# 才能让「全选框」和「行内复选框」落在同一条竖线上（差 4px 都看得出来）。
# ---------------------------------------------------------------------------
LIST_W = 240  # 单列宽度
LIST_H = 320  # 单列高度（列头 + 搜索 + 列表）
HEAD_H = 40  # 列头高度
SEARCH_H = 32  # 搜索框目标高度（与表单控件同基线）
SEARCH_PAD = SPACE["2"]  # 搜索区上下内边距
PAD = SPACE["2"]  # 8   面板内横向留白
HEAD_PAD = SPACE["3"]  # 12  列头内边距 = PAD + 行首缩进
ROW_PAD_V = SPACE["1"]  # 4  行上下内边距；正文行盒 22.65 + 8 ≈ 32 单行行高
ROW_GAP = 2  # 行与行之间的缝：没它时相邻两行的选中底色会连成一块
ARROW = 32  # 中间箭头按钮边长
BOX = 16  # 复选框边长
BOX_HIT = 24  # 复选框命中宽度
BOX_RADIUS = RADIUS["sm"]  # 4：复选框圆角

#: 允许的移动方向
DIRECTIONS: tuple[str, str] = ("left", "right")

# ---------------------------------------------------------------------------
# 配色
#
# 这里**不能**用 ``SURFACE`` → ``SURFACE_CONTAINER_LOW`` → ``..._CONTAINER``
# 这条阶梯做分层：M3 的 container 层级在浅色下是"越来越灰"，暗色下是"越来越
# 亮"，方向相反；一旦按浅色挑好档位，暗色下列头就会和列表反过来。
#
# 改用 ``overlay``：同一个 alpha 叠在面板色上，浅色下变暗、暗色下变亮，但两种
# 模式里"列头都比列表离背景更远"这层关系不变。幅度也由 alpha 直接控制。
# ---------------------------------------------------------------------------
#: 面板底 —— 近白面，靠 1px 描边与列头覆盖分出边界，不再用阴影托起。
PANEL_BG = ft.Colors.SURFACE_CONTAINER_LOWEST
#: 列头底：面板色 + 6% 覆盖（浅色下略深、暗色下略亮，始终"头在前"）
HEAD_BG = overlay(0.06)
#: 悬停行底色
HOVER_BG = state_layer("hover")
#: 禁用字色
DISABLED_FG = disabled_layer()
#: 勾选行底色（淡主色）：多选语义用 subtle 档，别自己挑一个 0.10
PICKED_BG = selected_layer("subtle")
#: 箭头点亮底色。比勾选行**实**一档：勾选是"状态"，点亮是"按钮可用"，
#: 两者同深浅时，用户会以为中间那格也被选中了。
ARROW_BG = overlay(0.14, role=ft.Colors.PRIMARY)
#: 箭头悬停底色
ARROW_BG_LIT = overlay(0.24, role=ft.Colors.PRIMARY)
#: 不可用箭头的图标色 —— 不可用时不该占视觉重量，淡到"知道它在"就行
FAINT = disabled_layer()


# ---------------------------------------------------------------------------
# 纯函数（逻辑单测的抓手，都不碰控件）
# ---------------------------------------------------------------------------
def split_items(
    items: Sequence[TransferItem], target_keys: Iterable[str]
) -> tuple[list[TransferItem], list[TransferItem]]:
    """按 ``target_keys`` 把条目分成 (待选, 已选)，两侧**都保持数据源原序**。"""
    chosen = set(target_keys)
    source: list[TransferItem] = []
    target: list[TransferItem] = []
    for item in items:
        (target if item.key in chosen else source).append(item)
    return source, target


def match_items(items: Sequence[TransferItem], query: str) -> list[TransferItem]:
    """按关键字过滤：命中标题或说明，大小写不敏感；空查询原样返回。"""
    keyword = query.strip().casefold()
    if not keyword:
        return list(items)
    return [
        item
        for item in items
        if keyword in item.title.casefold() or keyword in item.description.casefold()
    ]


def check_state(items: Sequence[TransferItem], picked: Iterable[str]) -> str:
    """三态：``"all"`` / ``"some"`` / ``"none"``。

    只看传进来的这批（调用方负责先过滤），因此搜索态下就是"可见项的选中情况"。
    **禁用项不要传进来**：它们搬不走，算进总数会让全选框永远停在"半选"。
    """
    chosen = set(picked)
    total = len(items)
    if total == 0:
        return "none"
    hit = sum(1 for item in items if item.key in chosen)
    if hit == 0:
        return "none"
    return "all" if hit == total else "some"


def move_targets(
    items: Sequence[TransferItem],
    target_keys: Iterable[str],
    keys: Iterable[str],
    direction: str,
) -> list[str]:
    """搬一批 key 到某一侧，返回**新的** ``target_keys``。

    - ``direction="right"``：并进已选；``"left"``：从已选里移出；
    - 数据源里没有的 key、以及 ``disabled`` 的条目**一律不动**（禁用项既搬不进
      也搬不出，否则"禁用"就只是画着好看）；
    - 结果按 ``data_source`` 排序，与 :func:`split_items` 的渲染顺序一致。
    """
    if direction not in DIRECTIONS:
        raise ValueError(f"direction 只能是 {DIRECTIONS}，收到 {direction!r}")
    by_key = {item.key: item for item in items}
    movable = [k for k in keys if k in by_key and not by_key[k].disabled]
    current = set(target_keys)
    if direction == "right":
        current.update(movable)
    else:
        current.difference_update(movable)
    wanted = set(current)
    return [item.key for item in items if item.key in wanted]


# ---------------------------------------------------------------------------
# 条目
# ---------------------------------------------------------------------------
@dataclass
class TransferItem:
    """一条可穿梭的数据。

    Args:
        key: 稳定标识，穿梭时搬的就是它。
        title: 主文本。
        description: 副文本（可选），用来放"部门 / 邮箱 / 备注"这类补充信息。
        disabled: 该条不可搬（两侧都搬不动，但仍然显示、仍然可以被全选到）。
    """

    key: str
    title: str
    description: str = ""
    disabled: bool = False


def _accepts_legacy_transfer_callback(
    callback: Callable[..., None],
) -> bool:
    """旧三参 ``on_change(targets, direction, moved)`` 兼容判定。

    单参回调是不含 varargs 且最多一个位置参数的可调用；其余（含
    ``lambda *args`` 与显式三参函数）按旧签名调用，保证已有调用方不破。
    """
    try:
        params = inspect.signature(callback).parameters.values()
    except (TypeError, ValueError):
        return False
    positional = [
        param
        for param in params
        if param.kind
        in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            inspect.Parameter.VAR_POSITIONAL,
        )
    ]
    if any(param.kind is inspect.Parameter.VAR_POSITIONAL for param in positional):
        return True
    return len(positional) >= 3


# ---------------------------------------------------------------------------
# 组件
# ---------------------------------------------------------------------------
@ft.observable
@dataclass
class Transfer(Label):
    """穿梭框。

    Args:
        data_source: 全部条目，左右两列都从它派生。
        target_keys: 已选条目的 key（对外受控值，按数据源序）。
        titles: 两列标题 ``(左, 右)``。``None`` 取语言包「待选 / 已选」。
        show_search: 每列是否带搜索框，默认 True。
        show_select_all: 列头是否显示全选框，默认 True。
        one_way: 单向模式，只允许从待选搬到已选（隐藏反向箭头），默认 False。
        list_width: 单列宽度，默认 240。
        height: 单列高度，默认 320（列头 + 搜索 + 列表）。
        disabled: 整体禁用。
        on_change: 搬运后回调，入参是新的 ``target_keys``（``list[str]``）。
            旧的三参数签名 ``(target_keys, direction, moved_keys)`` 仍兼容调用
            （deprecated），新代码请用单参回调。
        on_select_change: 勾选变化后回调 ``(left_picked, right_picked)``。
    """

    data_source: list[TransferItem] = field(default_factory=list)
    target_keys: list[str] = field(default_factory=list)
    titles: tuple[str, str] | None = None
    show_search: bool = True
    show_select_all: bool = True
    one_way: bool = False
    list_width: int | float = LIST_W
    height: int | float = LIST_H
    disabled: bool = False
    on_change: Callable[[list[str]], None] | None = None
    on_select_change: Callable[[list[str], list[str]], None] | None = None

    def __post_init__(self) -> None:
        # 运行期状态。下划线开头 => 不参与序列化，变更后靠 _repaint 触发重绘。
        self._picked: dict[str, set[str]] = {"left": set(), "right": set()}
        self._query: dict[str, str] = {"left": "", "right": ""}
        self._hover: str | None = None

    # ------------------------------------------------------------------
    # 派生数据
    # ------------------------------------------------------------------
    @property
    def source_items(self) -> list[TransferItem]:
        """待选条目（按数据源序）。"""
        return split_items(self.data_source, self.target_keys)[0]

    @property
    def selected_items(self) -> list[TransferItem]:
        """已选条目（按数据源序）。"""
        return split_items(self.data_source, self.target_keys)[1]

    def items(self, side: str) -> list[TransferItem]:
        """某一侧的**可见**条目（已套用该侧搜索词）。"""
        return match_items(self._side_items(side), self._query[side])

    def _side_items(self, side: str) -> list[TransferItem]:
        return self.source_items if side == "left" else self.selected_items

    def picked(self, side: str) -> list[str]:
        """某一侧已勾选的 key（按数据源序，只含仍然存在且合法的）。"""
        chosen = self._picked[side]
        return [item.key for item in self.data_source if item.key in chosen]

    def is_move_ready(self, direction: str) -> bool:
        """该方向现在是否有可搬的条目（决定箭头是否点亮）。"""
        side = "left" if direction == "right" else "right"
        return bool(self._movable(side))

    def _movable(self, side: str) -> list[str]:
        """某一侧已勾选且真的能搬的 key。"""
        by_key = {item.key: item for item in self.data_source}
        return [
            key
            for key in self.picked(side)
            if key in by_key and not by_key[key].disabled
        ]

    # ------------------------------------------------------------------
    # 对外动作（脚本可调）
    # ------------------------------------------------------------------
    def move(self, direction: str) -> list[str]:
        """把当前勾选的一批搬到 ``direction`` 一侧，返回新的 target_keys。"""
        side = "left" if direction == "right" else "right"
        keys = self._movable(side)
        if not keys or self.disabled:
            return list(self.target_keys)
        return self.move_keys(keys, direction)

    def move_keys(self, keys: Iterable[str], direction: str) -> list[str]:
        """搬指定的 key（不必先勾选），返回新的 target_keys。"""
        moved = [
            item.key
            for item in self.data_source
            if item.key in set(keys) and not item.disabled
        ]
        if direction == "left" and self.one_way:
            return list(self.target_keys)
        next_targets = move_targets(
            self.data_source, self.target_keys, moved, direction
        )
        if next_targets == self.target_keys:
            return list(self.target_keys)
        self.target_keys = next_targets
        # 搬走的条目不该还留在这侧的勾选里：用户下一次按箭头时，
        # 期望的是"搬刚勾的那批"，而不是重搬一批已经不在这边的东西。
        self._picked["left" if direction == "right" else "right"].difference_update(
            moved
        )
        self._repaint()
        self._emit_change(list(next_targets), direction, moved)
        return list(next_targets)

    def toggle(self, side: str, key: str) -> None:
        """勾选 / 取消勾选一条。"""
        if self.disabled:
            return
        chosen = self._picked[side]
        if key in chosen:
            chosen.discard(key)
        else:
            chosen.add(key)
        self._repaint()
        self._selection_changed()

    def toggle_all(self, side: str, on: bool | None = None) -> None:
        """整侧（当前可见项）全选 / 全不选。``on=None`` 按当前三态取反。

        只作用于**可搬**的可见项：禁用项勾上也搬不走，勾了只会让人困惑。
        条目本身禁用的不算，组件整体禁用时直接不响应。
        """
        if self.disabled:
            return
        visible = self._pickable(side)
        if not visible:
            return
        state = check_state(visible, self._picked[side])
        want = (state != "all") if on is None else bool(on)
        chosen = self._picked[side]
        keys = {item.key for item in visible}
        if want:
            chosen.update(keys)
        else:
            chosen.difference_update(keys)
        self._repaint()
        self._selection_changed()

    def _pickable(self, side: str) -> list[TransferItem]:
        """某一侧可见且**可以勾选**的条目（禁用项排除）。"""
        return [item for item in self.items(side) if not item.disabled]

    def clear_selection(self, side: str | None = None) -> None:
        """清空勾选（``None`` 清两侧）。搬完一批后自动做，一般不用手动调。"""
        sides = (side,) if side else DIRECTIONS
        for name in sides:
            self._picked[name].clear()
        self._repaint()
        self._selection_changed()

    def set_query(self, side: str, text: str) -> None:
        """设定某侧的搜索词。"""
        if self._query[side] == text:
            return
        self._query[side] = text
        self._repaint()

    def invalidate(self) -> None:
        """外部改过 ``data_source`` / ``target_keys`` 后调一次，重算派生状态。"""
        alive = {item.key for item in self.data_source}
        for chosen in self._picked.values():
            chosen.intersection_update(alive)
        self.target_keys = [k for k in self.target_keys if k in alive]
        self._repaint()

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------
    def _emit_change(
        self, targets: list[str], direction: str, moved: list[str]
    ) -> None:
        """触发 ``on_change``：新单参契约收 ``list[str]``，旧三参签名兼容调用。"""
        callback = self.on_change
        if callback is None:
            return
        if _accepts_legacy_transfer_callback(callback):
            callback(targets, direction, moved)
        else:
            callback(targets)

    def _selection_changed(self) -> None:
        if self.on_select_change is not None:
            self.on_select_change(self.picked("left"), self.picked("right"))

    def _repaint(self) -> None:
        """请求重绘；不能叫 ``_notify``，那是 observable 注入的方法。"""
        self.notify()

    def _hover_row(self, key: str, on: bool) -> None:
        """悬停换行才重绘：划一列会有几十次 enter/exit。"""
        if on:
            if self._hover == key:
                return
            self._hover = key
        else:
            if self._hover != key:  # 已经换到别的行了，旧行的 exit 直接忽略
                return
            self._hover = None
        self._repaint()

    def _head_titles(self) -> tuple[str, str]:
        if self.titles is not None:
            return self.titles
        return (t("ui.transfer.source"), t("ui.transfer.target"))

    # ------------------------------------------------------------------
    # 渲染
    # ------------------------------------------------------------------
    @ft.component
    def ui(self) -> ft.Control:
        """构建穿梭框；compact 档两列上下堆叠、中间箭头转为向下 / 向上。"""
        use_t()  # 订阅语言：列标题、空状态、搜索占位跟着切
        use_theme()  # 订阅主题：勾选底色 / 悬停底色都是角色色

        compact = use_compact()
        if compact:
            # 窄屏：两列各占满一行，箭头横排放在中间。两列各 240 + 箭头
            # 在 360 的窗口里必然溢出，上下堆叠后每列都有完整宽度。
            body: ft.Control = ft.Column(
                spacing=SPACE["2"],
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    self._column("left", fill=True),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.CENTER,
                        controls=[self._arrows(vertical=True)],
                    ),
                    self._column("right", fill=True),
                ],
            )
            return self._with_label(body, vertical=True, fill=True)
        body = ft.Row(
            spacing=SPACE["3"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                self._column("left"),
                self._arrows(),
                self._column("right"),
            ],
        )
        label = self.label_control(vertical=self.is_vertical)
        if label is None:
            return body
        if self.is_vertical:
            return ft.Column(
                spacing=self.spacing,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.START,
                controls=[label, body],
            )
        return ft.Row(
            spacing=self.spacing,
            vertical_alignment=ft.CrossAxisAlignment.START,
            controls=[label, body],
        )

    def _with_label(
        self, body: ft.Control, *, vertical: bool, fill: bool
    ) -> ft.Control:
        """compact 档的标签排版：标签在上，主体铺满可用宽度。"""
        label = self.label_control(vertical=vertical)
        if label is None:
            return body
        return ft.Column(
            spacing=self.spacing,
            tight=True,
            horizontal_alignment=(
                ft.CrossAxisAlignment.STRETCH
                if fill
                else ft.CrossAxisAlignment.START
            ),
            controls=[label, body],
        )

    def _column(self, side: str, *, fill: bool = False) -> ft.Control:
        """一列：列头 + 搜索（可选）+ 列表；compact 铺满时取消固定列宽。"""
        rows: list[ft.Control] = [self._head(side)]
        if self.show_search:
            rows.append(self._search(side))
        rows.append(self._list(side))
        return ft.Container(
            width=None if fill else self.list_width,
            height=self.height,
            bgcolor=PANEL_BG,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=RADIUS["lg"],
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            # 列表用 ``expand`` 吃掉剩余高度，**不要**按 ``height - 列头 - 搜索``
            # 去算：TextField 的真实高度由 Flutter 的 InputDecorator 决定，
            # 未必等于传进去的 ``height``（这里就多出约 6px）。算出来的值一旦偏小，
            # 列表会被顶出面板底边，空态则会下沉几十像素 —— 而且只在下沉时才看得出来。
            content=ft.Column(spacing=0, expand=True, controls=rows),
        )

    def _head(self, side: str) -> ft.Control:
        """列头：全选框 + 标题 + 右侧「勾了几 / 共几条」。"""
        visible = self.items(side)
        pickable = self._pickable(side)
        title = self._head_titles()[0 if side == "left" else 1]
        picked = sum(1 for item in visible if item.key in self._picked[side])

        # 常显 ``x / y``：只写 ``y`` 时读者要停下来判断这个数到底是总数还是已选数，
        # 而 ``x / y`` 自带语义，勾选与否宽度也不跳。
        counter = ft.Text(
            f"{picked} / {len(visible)}",
            size=FONT_SIZE["caption"],
            color=disabled_layer()
            if self.disabled
            else ft.Colors.PRIMARY
            if picked
            else DISABLED_FG,
            weight=FONT_WEIGHT["semibold"] if picked else None,
        )

        controls: list[ft.Control] = []
        if self.show_select_all:
            controls.append(
                self._box_hit(
                    check_state(pickable, self._picked[side]),
                    on_tap=lambda _e, s=side: self.toggle_all(s),
                    enabled=not self.disabled and bool(pickable),
                )
            )
        controls.append(
            ft.Text(
                title,
                size=FONT_SIZE["body"],
                weight=FONT_WEIGHT["semibold"],
                color=DISABLED_FG if self.disabled else ft.Colors.ON_SURFACE,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
            )
        )
        controls.append(ft.Container(expand=True))
        controls.append(counter)
        return ft.Container(
            height=HEAD_H,
            padding=ft.Padding.only(left=HEAD_PAD, right=SPACE["3"]),
            # 列头给一块独立底色：整列从此分成"头"和"身"两段，标题才站得住。
            bgcolor=HEAD_BG,
            border=ft.Border.only(bottom=hairline()),
            content=ft.Row(
                spacing=SPACE["2"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=controls,
            ),
        )

    def _search(self, side: str) -> ft.Control:
        """列内的搜索框：直接复用框架 :func:`~ui.input.search_field.SearchField`。

        面板底色 + 一圈细线，聚焦时图标 / 描边才切主色；禁用时只读且整体降灰。
        """
        palette = SearchFieldPalette(
            fill=PANEL_BG,
            focused_fill=PANEL_BG,
            border=ft.Colors.OUTLINE_VARIANT,
            accent=ft.Colors.PRIMARY,
            text=DISABLED_FG if self.disabled else ft.Colors.ON_SURFACE,
            hint=DISABLED_FG if self.disabled else ft.Colors.ON_SURFACE_VARIANT,
        )

        def _query_changed(text: str) -> None:
            self.set_query(side, text)

        return ft.Container(
            padding=ft.Padding.only(
                left=PAD, right=PAD, top=SEARCH_PAD, bottom=SEARCH_PAD
            ),
            content=SearchField(
                value=self._query[side],
                on_change=_query_changed,
                placeholder=t("ui.transfer.search"),
                height=SEARCH_H,
                palette=palette,
                padding=ft.Padding.symmetric(horizontal=SPACE["2"]),
                disabled=self.disabled,
            ),
        )

    def _list(self, side: str) -> ft.Control:
        """可滚动的行列表；空态给一句"为什么空、下一步做什么"。"""
        visible = self.items(side)
        if not visible:
            return ft.Container(
                expand=True,
                alignment=ft.Alignment.CENTER,
                content=self._empty(side),
            )
        return ft.Container(
            expand=True,
            content=ft.ListView(
                spacing=ROW_GAP,
                padding=ft.Padding.symmetric(horizontal=PAD, vertical=SEARCH_PAD),
                controls=[self._row(item, side) for item in visible],
            ),
        )

    def _empty(self, side: str) -> ft.Control:
        """空态：图标 + 一句主文 + 一句提示。

        图标垫一块圆形淡底：320px 高的空面板里，一枚 22px 的线框图标会飘得
        像渲染失败，给它一个"印章"就落地了。

        搜索无结果是另一种空：这时候说「可选项都已移到右侧」是假话 —— 东西是
        被筛掉了，不是被搬走了。这种情况只留一句「暂无数据」，不编下一步动作。
        """
        if self._query[side].strip():
            return empty_line(t("ui.common.empty"))
        if side == "left":
            icon = ft.Icons.INBOX
            main = t("ui.transfer.empty_source")
            hint = t("ui.transfer.empty_source_hint")
        else:
            icon = ft.Icons.ARROW_FORWARD
            main = t("ui.transfer.empty_target")
            hint = t("ui.transfer.empty_target_hint")
        # height=None：高度由外层 expand=True 的容器撑开，这里只负责内容居中。
        return empty_block(main, hint=hint, icon=icon, height=None)

    def _row(self, item: TransferItem, side: str) -> ft.Control:
        """一行：复选框 + 主文本（+ 副文本）。整行可点，点哪都算勾选。"""
        blocked = self.disabled or item.disabled
        picked = item.key in self._picked[side]
        hovered = self._hover == f"{side}:{item.key}" and not blocked

        bgcolor = None
        if picked and not blocked:
            bgcolor = PICKED_BG
        elif hovered:
            bgcolor = HOVER_BG

        text_color = DISABLED_FG if blocked else ft.Colors.ON_SURFACE
        lines: list[ft.Control] = [
            ft.Text(
                item.title,
                size=FONT_SIZE["body"],
                color=text_color,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
            )
        ]
        if item.description:
            lines.append(
                ft.Text(
                    item.description,
                    size=FONT_SIZE["caption"],
                    color=DISABLED_FG if blocked else ft.Colors.ON_SURFACE_VARIANT,
                    max_lines=2,
                    overflow=ft.TextOverflow.ELLIPSIS,
                )
            )

        box = ft.Container(
            padding=ft.Padding.symmetric(horizontal=PAD, vertical=ROW_PAD_V),
            border_radius=RADIUS["md"],
            bgcolor=bgcolor,
            content=ft.Row(
                spacing=SPACE["2"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        width=BOX_HIT,
                        alignment=ft.Alignment.CENTER_LEFT,
                        content=self._box(
                            "checked" if picked else "none", enabled=not blocked
                        ),
                    ),
                    ft.Column(spacing=0, tight=True, expand=True, controls=lines),
                ],
            ),
        )
        if blocked:
            return box
        # 整行一个 GestureDetector（复选框图形不单独挂事件）：内层再挂一个
        # 会和整行抢命中区，点方框边缘的手感就不一致了。
        return ft.GestureDetector(
            on_tap=lambda _e, s=side, k=item.key: self.toggle(s, k),
            on_enter=lambda _e, s=side, k=item.key: self._hover_row(f"{s}:{k}", True),
            on_exit=lambda _e, s=side, k=item.key: self._hover_row(f"{s}:{k}", False),
            content=box,
        )

    def _arrows(self, *, vertical: bool = False) -> ft.Control:
        """中间的两个箭头：宽屏竖排在两列之间，窄屏横排在上下两列之间。

        做成**两个独立方块**而不是一条竖排的分段组：两个箭头方向相反，本来就是
        两个互不相干的动作，连成一体反而像"一个开关"，而且 40×81 的竖条夹在
        320 高的两列之间，比例上就是根柱子的形状。

        右移（主操作）在上、左移在下 —— 和 AntD 的 ``>`` / ``<`` 同序，
        也和"先挑出去、再拿回来"的阅读顺序一致。
        """
        buttons: list[ft.Control] = [self._arrow("right", vertical=vertical)]
        if not self.one_way:
            buttons.append(self._arrow("left", vertical=vertical))
        if vertical:
            return ft.Row(spacing=SPACE["2"], tight=True, controls=buttons)
        # 不设高度、交给外层 Row 的 CENTER 对齐：定高再自己居中，会差那么
        # 十几像素（Row 里三列同高时，定高容器的"居中"其实是顶对齐）。
        return ft.Container(
            content=ft.Column(spacing=SPACE["2"], tight=True, controls=buttons),
        )

    def _arrow(self, direction: str, *, vertical: bool = False) -> ft.Control:
        """箭头按钮：有可搬的条目就点亮（淡主色底 + 主色图标），否则只剩淡灰图标。"""
        active = self.is_move_ready(direction) and not self.disabled
        key = f"arrow:{direction}"
        hovered = active and self._hover == key

        right = direction == "right"
        tip = t("ui.transfer.move_right" if right else "ui.transfer.move_left")
        box = ft.Container(
            width=ARROW,
            height=ARROW,
            border_radius=RADIUS["md"],
            bgcolor=(ARROW_BG_LIT if hovered else ARROW_BG) if active else None,
            border=ft.Border.all(
                1, ft.Colors.PRIMARY if active else ft.Colors.OUTLINE_VARIANT
            ),
            alignment=ft.Alignment.CENTER,
            tooltip=tip if active else None,
            content=ft.Icon(
                (
                    ft.Icons.CHEVRON_RIGHT
                    if right
                    else ft.Icons.CHEVRON_LEFT
                )
                if not vertical
                else (
                    ft.Icons.KEYBOARD_ARROW_DOWN
                    if right
                    else ft.Icons.KEYBOARD_ARROW_UP
                ),
                size=18,
                color=ft.Colors.PRIMARY if active else FAINT,
            ),
        )
        if not active:
            return box
        return ft.GestureDetector(
            on_tap=lambda _e, d=direction: self.move(d),
            on_enter=lambda _e, k=key: self._hover_row(k, True),
            on_exit=lambda _e, k=key: self._hover_row(k, False),
            content=box,
        )

    # ------------------------------------------------------------------
    # 复选框（自绘：16px 的方框比 ft.Checkbox 紧凑一半，且能画三态）
    # ------------------------------------------------------------------
    def _box(self, state: str, *, enabled: bool = True) -> ft.Control:
        """复选框图形。``state`` 取 ``"checked"`` / ``"some"`` / ``"none"``。

        未选中用 ``overlay(0.45)`` 而不是更淡的灰：复选框是**唯一**说明"这行能
        勾"的记号，框淡到快看不见时，整列看起来就只是几行字。
        """
        filled = state != "none"
        bgcolor = None
        # 禁用时框线也要退一档：整体 disabled 的穿梭框里如果复选框和平时一样
        # 清楚，用户会反复去点它，然后觉得"点了没反应"。
        border_color = overlay(0.45) if enabled else DISABLED_FG
        if filled:
            bgcolor = (
                ft.Colors.PRIMARY
                if enabled
                else disabled_layer("container")
            )
            border_color = bgcolor
        icon: ft.Control | None = None
        if state == "checked":
            icon = ft.Icon(
                ft.Icons.CHECK,
                size=12,
                color=DISABLED_FG if not enabled else ft.Colors.ON_PRIMARY,
            )
        elif state == "some":
            icon = ft.Icon(
                ft.Icons.REMOVE,
                size=12,
                color=DISABLED_FG if not enabled else ft.Colors.ON_PRIMARY,
            )
        return ft.Container(
            width=BOX,
            height=BOX,
            border_radius=BOX_RADIUS,
            bgcolor=bgcolor,
            border=ft.Border.all(1.5, border_color),
            alignment=ft.Alignment.CENTER,
            content=icon,
        )

    def _hit_shell(self, box: ft.Control) -> ft.Container:
        """把 16×16 的方框放进 24×24 命中区并居中，避免被父容器拉伸成矩形。"""
        return ft.Container(
            width=BOX_HIT,
            height=BOX_HIT,
            alignment=ft.Alignment.CENTER,
            content=box,
        )

    def _box_hit(
        self,
        state: str,
        *,
        on_tap: Callable[..., None],
        enabled: bool,
    ) -> ft.Control:
        """带命中区的复选框（列头的全选框；行内不需要，整行都是命中区）。

        命中区固定 24×24 并用 ``Alignment.CENTER`` 放松对子控件的约束：
        Flutter 的 Container 给了固定宽高又没有 alignment 时会把宽度收紧传给
        子树，16px 方框会被撑成 24px 宽的长方形。
        """
        hit = self._hit_shell(self._box(state, enabled=enabled))
        if not enabled:
            return hit
        return ft.GestureDetector(on_tap=on_tap, content=hit)


# ---------------------------------------------------------------------------
# 示例
# ---------------------------------------------------------------------------
_COLUMNS = [
    TransferItem("name", "姓名", "员工主数据"),
    TransferItem("dept", "部门", "一级 / 二级部门"),
    TransferItem("title", "职位"),
    TransferItem("email", "邮箱", "企业邮箱"),
    TransferItem("phone", "手机"),
    TransferItem("salary", "薪资", "敏感字段", disabled=True),
    TransferItem("job_no", "工号"),
    TransferItem("joined", "入职日期", "按自然日显示"),
]

_FIELDS = [
    TransferItem("name", "项目名称"),
    TransferItem("code", "项目编号", "对外唯一"),
    TransferItem("owner", "负责人"),
    TransferItem("members", "成员", "可多人"),
    TransferItem("start", "开始日期"),
    TransferItem("end", "结束日期"),
    TransferItem("budget", "预算", "财务口径"),
    TransferItem("cost", "成本", "财务口径"),
    TransferItem("status", "状态"),
    TransferItem("tags", "标签", "最多 5 个"),
    TransferItem("desc", "描述"),
    TransferItem("link", "关联需求", "内部链接"),
]


@ft.component
def _echo(tr: Transfer) -> ft.Control:
    """回显 target_keys：右侧看得见顺序，这一行看得见值。"""
    titles = "、".join(item.title for item in tr.selected_items)
    return caption(f"已选 {len(tr.target_keys)} 项：{titles or '空'}")


@ft.component
def _basic() -> ft.Control:
    """左待选、右已选；勾一批点箭头搬一批，标题栏的「x / y」跟着变。"""
    tr = ft.use_memo(
        lambda: Transfer(
            label="可见列",
            data_source=_COLUMNS,
            target_keys=["name", "dept"],
        ),
        [],
    )
    actions = ft.Row(
        spacing=6,
        controls=[
            Button("全选左侧", on_click=lambda _e: tr.toggle_all("left", True)),
            Button("清空勾选", on_click=lambda _e: tr.clear_selection()),
            Button(
                "全部移回",
                on_click=lambda _e: tr.move_keys(list(tr.target_keys), "left"),
            ),
        ],
    )
    return ft.Column(spacing=10, controls=[tr.ui(), actions, _echo(tr)])


@ft.component
def _titled() -> ft.Control:
    """自定义列头与列宽：12 项超出一屏，两列各自内部滚动。"""
    tr = ft.use_memo(
        lambda: Transfer(
            data_source=_FIELDS,
            target_keys=["name", "code", "owner"],
            titles=("可选字段", "已选字段"),
            list_width=220,
            height=300,
        ),
        [],
    )
    return ft.Column(spacing=10, controls=[tr.ui(), _echo(tr)])


@ft.component
def _disabled() -> ft.Control:
    """整体禁用：值仍然可读、顺序照旧，但行点不动、箭头不亮。"""
    tr = ft.use_memo(
        lambda: Transfer(
            label="已发布版本可见列",
            data_source=_COLUMNS,
            target_keys=["name", "title"],
            disabled=True,
        ),
        [],
    )
    return ft.Column(spacing=10, controls=[tr.ui(), _echo(tr)])


_BASIC_CODE = """tr = Transfer(
    label="可见列",
    data_source=[
        TransferItem("name", "姓名"),
        TransferItem("dept", "部门", description="一级 / 二级部门"),
        TransferItem("salary", "薪资", disabled=True),   # 两侧都搬不动
    ],
    target_keys=["name"],        # 右侧初始内容，恒按数据源排序
    on_change=lambda keys: print("已选：", keys),
)
Column([tr.ui(), Text(f"已选 {tr.target_keys}")])"""

_TITLED_CODE = """tr = Transfer(
    data_source=items,
    target_keys=["name", "code"],
    titles=("可选字段", "已选字段"),   # 留空则跟随语言包（待选 / 已选）
    list_width=220,
    height=300,
)"""

_DISABLED_CODE = """tr = Transfer(
    data_source=items,
    target_keys=["name", "title"],
    disabled=True,          # 只能看：行、箭头、全选框、搜索框都不响应
)"""


SPEC = Spec(
    name="Transfer",
    summary="两栏清单之间搬条目：左待选、右已选，中间箭头整批搬移。",
    definition=(
        "穿梭框把「可选」和「已选」并排摆出来，勾选之后用中间的箭头整批搬移。它要"
        "解决的是挑的时候需要对照：折叠式多选里只看得到已选项，判断「还差谁」得反复"
        "展开面板；两栏常驻时，剩下的与已选的同屏可见，挑一批、搬一批，动作有节奏，"
        "结果也一直摆在眼前。"
    ),
    anatomy=[
        (
            "列头",
            "全选框 + 标题 + 「勾了几 / 共几条」。常显分子分母，读者不用猜这个数是什么。",
        ),
        ("搜索", "每列顶部一条细线框，按标题与说明过滤；只改变可见性，不改勾选。"),
        ("行", "复选框 + 主文本（可选一行副文本），整行可点；勾选行铺 8% 主色。"),
        ("箭头", "两个 32px 方块：右移在上、左移在下。没有可搬项时只剩淡灰图标。"),
        ("空态", "图标 + 一句主文 + 一句提示，说明「为什么空、下一步做什么」。"),
    ],
    when=[
        "权限、可见列、成员这类需要对照着挑的集合",
        "已选与未选都要一直看得见，不能靠记忆比对",
        "条目自带补充信息（部门、邮箱、口径），需要两行排版",
    ],
    avoid=[
        "只挑三五个标签：用 MultiSelect，两栏 320 高只为选两个标签太重",
        "选项互斥只能留一个：用 SelectBox 或 Radio，两栏会让人以为能同时保留",
        "条目有层级：先用 Tree 定位到分支，再对结果做搬移",
    ],
    examples=[
        Example(
            "基础搬移",
            _basic,
            hint="勾一批点箭头；「薪资」是禁用条目，两侧都搬不动。下方按钮演示脚本调用的三个动作。",
            code=_BASIC_CODE,
        ),
        Example(
            "自定义列头",
            _titled,
            hint="titles 换掉默认的「待选 / 已选」，12 项在 300 高的列里各自滚动。",
            code=_TITLED_CODE,
        ),
        Example(
            "禁用态",
            _disabled,
            hint="整体禁用后仍是完整的两栏，只是不再接受任何操作。",
            code=_DISABLED_CODE,
        ),
    ],
    api=[
        Api("data_source", "list[TransferItem]", "[]", "全部条目，左右两列都从它派生"),
        Api("target_keys", "list[str]", "[]", "已选条目的 key；恒按数据源顺序排列"),
        Api(
            "titles",
            "tuple[str, str] | None",
            "None",
            "两列标题（左, 右）；留空取语言包",
        ),
        Api("show_search", "bool", "True", "每列是否带搜索框"),
        Api("show_select_all", "bool", "True", "列头是否显示全选框"),
        Api("one_way", "bool", "False", "单向模式：只能从待选搬到已选，隐藏反向箭头"),
        Api("list_width", "int | float", "240", "单列宽度"),
        Api("height", "int | float", "320", "单列高度（列头 + 搜索 + 列表）"),
        Api("disabled", "bool", "False", "整体禁用：行、箭头、全选框一起失效"),
        Api(
            "on_change",
            "Callable[[list[str]], None] | None",
            "None",
            "搬运后回调：新的 target_keys；旧三参 (targets, direction, moved) 仍兼容调用（deprecated）",
        ),
    ],
    notes=[
        tip(
            "不做双击移动：on_double_tap 与 on_tap 共存时，单击要等双击判定超时才"
            "触发（约 300ms），每次勾选都慢半拍。搬移一律走中间箭头。"
        ),
        info(
            "target_keys 恒按 data_source 排序，移入先后不参与排序 —— 右侧顺序因此"
            "可重复，便于 diff 与持久化。就地改过 data_source 后记得调 invalidate()。",
        ),
        info(
            "compact 档（窄窗口）两列自动上下堆叠、箭头改为向下 / 向上，"
            "每列占满可用宽度；list_width 只在宽屏生效，不必为窄屏另写一套布局。",
        ),
        warn(
            "搜索只影响可见性：被过滤掉的已勾项仍算勾选、仍会被搬走；列头全选框的三态"
            "则只看当前可见项。两个半径不同，改动前先想清楚要对齐哪一个。搜索无结果时"
            "空态只留「暂无数据」—— 这时说「都已移到右侧」是假话。"
        ),
    ],
    tags=("穿梭框", "搬移", "两栏", "transfer", "权限"),
)


if __name__ == "__main__":
    run(SPEC)
