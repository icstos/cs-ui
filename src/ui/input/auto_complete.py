"""自动完成输入框 (AutoComplete) —— 继承 flet 的原生内核，套上 cs-ui 的外壳。

flet 的 :class:`flet.AutoComplete` 只暴露 ``value`` / ``suggestions`` /
``on_select`` / ``on_change``（1.2 起另有 ``text_input_action``），Dart 侧的
``fieldViewBuilder`` 是一张**没有 InputDecoration 的裸 TextField**：没有 label、
没有 placeholder、没有描边，也没有办法从 Python 给它加。直接把它丢进页面会像
一行没画完的输入框。

本模块分两层：

1. :class:`AutoCompleteCore` **继承** ``ft.AutoComplete``，只做语义适配 —— 默认
   列表高度走项目令牌，原生事件可以多接一路「纯文本 / 业务选项」回调。底层
   仍然由 Flutter 的 ``Autocomplete`` 管候选浮层、方向键与回车，不重复造轮子。
2. :class:`AutoComplete` 是 ``@ft.component`` 函数组件，负责看得见的部分：标签、
   占位文案、描边填底、清空按钮、辅助/错误文案。控件级 ``ft.Theme`` 把原生
   TextField 的边框抹掉，外壳 ``Container`` 是唯一的着色来源 —— 与
   :func:`ui.SearchField` 同一条律。

性能口径：候选数据先在本地建一次索引（``use_memo`` 跟着 options 走），每次
输入只做一次线性打分并**只下发前 N 条**（默认 8）。一万个城市名也不会把整张
表塞进 patch；Flutter 侧的第二遍过滤仍由 suggestion 的 ``key`` 兜住。

用法::

    opts = [AutoCompleteOption("bj", "北京", ("beijing", "BJ"))]
    AutoComplete(options=opts, label="城市", on_select=lambda opt: print(opt.value))
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

import flet as ft

from ui.core.i18n import use_t
from ui.core.spec import Api, Example, Spec, info, run, tip, warn
from ui.core.tokens import (
    CONTROL_HEIGHT,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    disabled_layer,
)
from ui.core.typography import text_style

__all__ = [
    "AutoComplete",
    "AutoCompleteCore",
    "AutoCompleteOption",
    "AutoCompletePalette",
    "filter_index",
    "index_options",
    "input_padding_y",
    "make_suggestions",
]

#: 候选列表默认露出五行：再高就压住下面的表单字段了。
SUGGESTION_ROWS = 5
DEFAULT_LIST_HEIGHT = CONTROL_HEIGHT["sm"] * SUGGESTION_ROWS + SPACE["1"]

#: 一次最多下发多少条候选。这是性能闸门，不是"最多显示几条"——Flutter 还会
#: 再按输入过滤一遍；把 N 设大只会增加每帧序列化量。
DEFAULT_MAX_SUGGESTIONS = 8


# ---------------------------------------------------------------------------
# 数据：纯逻辑，可独立断言
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class AutoCompleteOption:
    """一条候选项。

    Args:
        value: 业务值，选中后交给 ``on_select`` 的就是它。
        label: 显示文案；留空则显示 ``value``。
        keywords: 额外检索词（别名 / 拼音 / 编号），参与匹配但不显示。
    """

    value: str
    label: str = ""
    keywords: tuple[str, ...] = ()

    @property
    def display(self) -> str:
        """输入框里看到的文字。"""
        return self.label or self.value


@dataclass(frozen=True, slots=True)
class AutoCompletePalette:
    """一套配色，七个性格；默认全部走 M3 角色色，随主题切换零重渲染。"""

    fill: str = ft.Colors.SURFACE
    fill_hover: str = ft.Colors.SURFACE_CONTAINER_LOW
    border: str = ft.Colors.OUTLINE_VARIANT
    error: str = ft.Colors.ERROR
    accent: str = ft.Colors.PRIMARY
    text: str = ft.Colors.ON_SURFACE
    hint: str = ft.Colors.ON_SURFACE_VARIANT


@dataclass(frozen=True, slots=True)
class _IndexedOption:
    """预处理后的候选：把每次输入都要做的归一化提前算好。"""

    option: AutoCompleteOption
    display: str
    key: str
    primary: tuple[str, ...]
    aliases: tuple[str, ...]


def _text(value: object) -> str:
    return "" if value is None else str(value)


def _norm(value: object) -> str:
    """flet 原生过滤也是 case-insensitive，这里跟它对齐，别自己发明大小写规则。"""
    return _text(value).strip().casefold()


def _coerce(raw: str | AutoCompleteOption) -> AutoCompleteOption:
    return raw if isinstance(raw, AutoCompleteOption) else AutoCompleteOption(_text(raw))


def index_options(
    options: Iterable[str | AutoCompleteOption],
) -> tuple[_IndexedOption, ...]:
    """建索引：归一化 + 生成唯一 key。

    key 里拼进显示文案、业务值和检索词，是因为 Flutter 侧用 ``key`` 做
    ``contains`` 过滤（见 flet 的 ``selectionString()``）；如果只拿业务值当 key，
    "北京 / bj" 这种中文显示 + 拼音检索的组合会被原生那一遍直接滤掉。
    末尾的序号保证显示文案相同的两条候选不会撞 key。
    """
    out: list[_IndexedOption] = []
    for index, raw in enumerate(options):
        option = _coerce(raw)
        display = option.display
        searchable = " ".join(
            _text(part) for part in (display, option.value, *option.keywords)
        )
        out.append(
            _IndexedOption(
                option=option,
                display=display,
                key=f"{searchable}#{index}",
                primary=(_norm(display), _norm(option.value)),
                aliases=tuple(_norm(word) for word in option.keywords),
            )
        )
    return tuple(out)


def _rank(item: _IndexedOption, query: str) -> int | None:
    """打分：显示/业务值前缀 0 > 包含 1 > 别名前缀 2 > 别名包含 3。"""
    if not query:
        return 0
    for text in item.primary:
        if text.startswith(query):
            return 0
    for text in item.primary:
        if query in text:
            return 1
    for text in item.aliases:
        if text.startswith(query):
            return 2
    for text in item.aliases:
        if query in text:
            return 3
    return None


def filter_index(
    index: Sequence[_IndexedOption],
    query: str,
    limit: int = DEFAULT_MAX_SUGGESTIONS,
) -> tuple[_IndexedOption, ...]:
    """按输入筛选并限量；同分保持原始顺序，不猜用户偏好。"""
    if not index:
        return ()
    cap = max(1, limit)
    needle = _norm(query)
    if not needle:
        return tuple(index[:cap])
    scored: list[tuple[int, int, _IndexedOption]] = []
    for position, item in enumerate(index):
        score = _rank(item, needle)
        if score is not None:
            scored.append((score, position, item))
    scored.sort(key=lambda row: (row[0], row[1]))
    return tuple(item for _, _, item in scored[:cap])


def make_suggestions(
    items: Sequence[_IndexedOption],
) -> list[ft.AutoCompleteSuggestion]:
    """翻成 flet 的 suggestion：key 管过滤，value 管显示。"""
    return [ft.AutoCompleteSuggestion(key=item.key, value=item.display) for item in items]


def input_padding_y(
    size: float,
    height_ratio: float,
    shell_height: float = CONTROL_HEIGHT["md"],
) -> float:
    """原生输入行上下应补的内边距，让它在外壳里垂直居中。

    flet 的 AutoComplete 内部是一张没有 ``height`` 的裸 TextField：
    ``content_padding=0`` 时它只有一行行高（body = 14×1.618 ≈ 22.65px），
    顶在 ``CONTROL_HEIGHT["md"]``（32px）的外壳里明显偏上；而占位层是我们用
    ``Alignment.CENTER_LEFT`` 居中画的。上下各补 ``(外壳 - 行高)/2``，输入文字
    才会和占位文字落在同一条基线上。行高已超过外壳时不补（返回 0）。
    """
    return max(0.0, (shell_height - size * height_ratio) / 2)


# ---------------------------------------------------------------------------
# 内核：继承 flet.AutoComplete，只补项目语义
# ---------------------------------------------------------------------------
@ft.control
class AutoCompleteCore(ft.AutoComplete):
    """继承 ``ft.AutoComplete`` 的底层控件。

    候选浮层、键盘上下选、回车确认仍由 Flutter 的 ``Autocomplete`` 负责；这里
    只把默认列表高度换成项目令牌，并提供两路可选的「去事件化」回调。日常请用
    :func:`AutoComplete`；需要自己画外壳时可以直接用这个控件。
    """

    suggestions_max_height: float = DEFAULT_LIST_HEIGHT
    on_change_text: Callable[[str], None] | None = None
    on_select_option: Callable[[AutoCompleteOption], None] | None = None

    # 私有运行时状态不带类型注解：@ft.control 会把注解变 dataclass 字段并当子控件挂。
    _option_map = None
    _user_change = None
    _user_select = None

    def init(self) -> None:
        super().init()
        # 原生回调照旧生效：接管后再转给调用方，不夺走 ft.AutoComplete 的语义。
        self._user_change = self.on_change
        self._user_select = self.on_select
        self.on_change = self._handle_change
        self.on_select = self._handle_select

    def _handle_change(self, e: ft.ControlEvent) -> None:
        text = e.data if isinstance(e.data, str) else _text(getattr(e.control, "value", ""))
        if self._user_change is not None:
            self._user_change(e)
        if self.on_change_text is not None:
            self.on_change_text(text)

    def _handle_select(self, e: ft.AutoCompleteSelectEvent) -> None:
        if self._user_select is not None:
            self._user_select(e)
        option = (self._option_map or {}).get(e.selection.key)
        if option is not None and self.on_select_option is not None:
            self.on_select_option(option)


# ---------------------------------------------------------------------------
# 外观
# ---------------------------------------------------------------------------
@ft.component
def AutoComplete(
    options: Iterable[str | AutoCompleteOption] = (),
    *,
    value: str = "",
    on_change: Callable[[str], None] | None = None,
    on_select: Callable[[AutoCompleteOption], None] | None = None,
    label: str | None = None,
    placeholder: str = "",
    helper_text: str | None = None,
    error_text: str | None = None,
    leading_icon: ft.IconData | None = None,
    clearable: bool = True,
    max_suggestions: int = DEFAULT_MAX_SUGGESTIONS,
    min_chars: int = 1,
    width: float | None = None,
    disabled: bool = False,
    suggestions_max_height: float | None = None,
    palette: AutoCompletePalette | None = None,
) -> ft.Control:
    """带标签 / 占位文案 / 描边 / 清空按钮的自动完成输入框。

    Args:
        options: 字符串或 :class:`AutoCompleteOption`；后者可给显示文案与检索词。
        value: 初始文本；调用方随后更新它会同步进输入框。
        on_change: 输入文本变化，收到纯字符串。
        on_select: 选中候选项，收到 :class:`AutoCompleteOption`。
        label / placeholder: 标签与占位文案；占位留空用当前语言默认。
        helper_text / error_text: 底部说明；给了 ``error_text`` 就按错误态描边。
        leading_icon: 左侧图标；``None`` 表示不占那一列。
        clearable: 非空时是否给清空按钮。
        max_suggestions: 本地最多下发几条候选，默认 8。
        min_chars: 至少输入几个字才筛；默认 1（flet 原生空输入本就不出候选）。
        width / disabled: 最大宽度与禁用态（窄容器里自动收窄，不溢出）。
        suggestions_max_height: 候选浮层最大高度；``None`` 走五行令牌高度。
        palette: 七色配色；``None`` 走 M3 角色色。
    """
    query, set_query = ft.use_state(value)
    hovered, set_hovered = ft.use_state(False)
    tr = use_t()  # 订阅语言：占位文案与清空按钮提示跟着切
    p = palette or AutoCompletePalette()

    ft.use_effect(lambda: set_query(value), dependencies=(value,))

    snapshot = tuple(options)
    index = ft.use_memo(lambda: index_options(snapshot), dependencies=(snapshot,))

    if len(query.strip()) >= max(0, min_chars):
        shown = filter_index(index, query, max_suggestions)
    else:
        shown = ()
    option_map = {item.key: item.option for item in shown}

    def _changed(text: str) -> None:
        set_query(text)
        if on_change is not None:
            on_change(text)

    def _selected(option: AutoCompleteOption) -> None:
        set_query(option.display)
        if on_select is not None:
            on_select(option)

    def _clear(e: ft.ControlEvent) -> None:
        set_query("")
        if on_change is not None:
            on_change("")

    core = AutoCompleteCore(
        value=query,
        suggestions=make_suggestions(shown),
        suggestions_max_height=suggestions_max_height or DEFAULT_LIST_HEIGHT,
        disabled=disabled,
        expand=True,
        on_change_text=_changed,
        on_select_option=_selected,
    )
    # 在返回给 flet 之前挂好映射：控件一旦进冻结树就不能再写属性了。
    core._option_map = option_map

    row: list[ft.Control] = []
    disabled_fg: ft.ColorValue = disabled_layer()
    disabled_bg: ft.ColorValue = disabled_layer("container")
    if leading_icon is not None:
        row.append(
            ft.Icon(
                leading_icon,
                size=ICON_SIZE["md"],
                color=disabled_fg if disabled else p.accent,
            )
        )

    # 占位文案垫在底层；原生 TextField 透明且盖在上层，点击照旧落进输入框。
    # 用 opacity 而不是 visible：组件重渲染时属性补丁一定上屏，结构切换不保证。
    hint = ft.Container(
        left=0,
        top=0,
        right=0,
        bottom=0,
        alignment=ft.Alignment.CENTER_LEFT,
        content=ft.Text(
            placeholder or tr("ui.autocomplete.placeholder"),
            style=text_style(
                "body",
                color=disabled_fg if disabled else p.hint,
            ),
            opacity=1 if not query else 0,
        ),
    )
    # 原生 TextField 没有 height：content_padding=0 时行盒只有 text_style("body")
    # 的 22.65px，顶在 32px 的外壳里会偏上。用装饰的垂直内边距把行盒补到外壳
    # 高度，文字才和占位层（Alignment.CENTER_LEFT）落在同一条基线上。
    body = text_style("body", color=disabled_fg if disabled else p.text)
    pad_y = input_padding_y(body.size, body.height)
    # 原生 TextField 的字体基线比占位层（Alignment.CENTER_LEFT）高约 1.5px：
    # 总补高不变，把 1.5px 从下内边距挪到上内边距，文字整体下移后才与占位层同中线。
    nudge = 1.5
    themed = ft.Container(
        theme=ft.Theme(
            input_decoration_theme=ft.InputDecorationTheme(
                border=ft.NoInputBorder(),
                content_padding=ft.Padding(
                    left=0,
                    top=pad_y + nudge,
                    right=0,
                    bottom=max(0.0, pad_y - nudge),
                ),
                dense=True,
                filled=False,
            ),
            text_theme=ft.TextTheme(body_medium=body),
        ),
        content=core,
        expand=True,
    )
    row.append(
        ft.Stack(
            controls=[hint, themed],
            fit=ft.StackFit.EXPAND,
            height=CONTROL_HEIGHT["md"],
            expand=True,
        )
    )
    row.append(
        ft.IconButton(
            icon=ft.Icons.CLOSE,
            icon_size=ICON_SIZE["sm"],
            width=SPACE["6"],
            height=SPACE["6"],
            # 24×24 的紧凑按钮：清掉 IconButton 默认的 8px 内边距并显式居中，
            # 否则 14px 图标 + 16px padding 会被 24px 盒裁向右下，错误态多一行
            # 底部文案时看起来就偏下。
            padding=ft.Padding.all(0),
            alignment=ft.Alignment.CENTER,
            style=ft.ButtonStyle(
                padding=ft.Padding.all(0),
                alignment=ft.Alignment.CENTER,
            ),
            tooltip=tr("ui.common.clear") if query else None,
            opacity=1 if query else 0,
            disabled=disabled or not query,
            on_click=_clear if clearable else None,
        )
    )

    shell = ft.Container(
        height=CONTROL_HEIGHT["md"],
        bgcolor=disabled_bg
        if disabled
        else p.fill_hover
        if hovered
        else p.fill,
        border=ft.Border.all(
            1,
            p.border if disabled else p.error if error_text else p.border,
        ),
        border_radius=RADIUS["md"],
        padding=ft.Padding.symmetric(horizontal=SPACE["3"]),
        content=ft.Row(
            controls=row,
            spacing=SPACE["2"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )

    controls: list[ft.Control] = []
    if label:
        controls.append(
            ft.Text(
                label,
                style=text_style(
                    "small",
                    color=disabled_fg if disabled else p.text,
                    weight=FONT_WEIGHT["medium"],
                ),
            )
        )
    controls.append(
        ft.GestureDetector(
            on_enter=lambda e: set_hovered(True),
            on_exit=lambda e: set_hovered(False),
            content=shell,
        )
    )
    footer = error_text or helper_text
    if footer:
        controls.append(
            ft.Text(
                footer,
                style=text_style(
                    "caption",
                    color=disabled_fg
                    if disabled
                    else p.error
                    if error_text
                    else p.hint,
                ),
            )
        )
    return ft.Column(
        controls=controls,
        spacing=SPACE["1"],
        width=None,
        max_width=width,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )


# ---------------------------------------------------------------------------
# 文档演示
# ---------------------------------------------------------------------------
_DEMO_CITIES: tuple[AutoCompleteOption, ...] = (
    AutoCompleteOption("bj", "北京", ("beijing", "BJ", "首都")),
    AutoCompleteOption("sh", "上海", ("shanghai", "SH", "魔都")),
    AutoCompleteOption("gz", "广州", ("guangzhou", "GZ")),
    AutoCompleteOption("sz", "深圳", ("shenzhen", "SZ")),
    AutoCompleteOption("cd", "成都", ("chengdu", "CD")),
    AutoCompleteOption("hz", "杭州", ("hangzhou", "HZ")),
)


@ft.component
def _basic() -> ft.Control:
    picked, set_picked = ft.use_state("尚未选择")

    def _on_select(option: AutoCompleteOption) -> None:
        set_picked(f"{option.display} → {option.value}")

    return ft.Column(
        spacing=SPACE["3"],
        controls=[
            AutoComplete(
                options=_DEMO_CITIES,
                label="城市",
                placeholder="试试中文、拼音或缩写…",
                helper_text="显示中文，选中的是业务值；拼音与缩写也能搜到。",
                width=360,
                on_select=_on_select,
            ),
            ft.Text(
                f"当前选择：{picked}",
                style=text_style("small", color=AutoCompletePalette().hint),
            ),
        ],
    )


@ft.component
def _states() -> ft.Control:
    return ft.Column(
        spacing=SPACE["4"],
        controls=[
            AutoComplete(
                options=_DEMO_CITIES,
                label="带图标 + 最多三条",
                placeholder="输入城市名…",
                leading_icon=ft.Icons.LOCATION_CITY_OUTLINED,
                max_suggestions=3,
                width=360,
            ),
            AutoComplete(
                options=_DEMO_CITIES,
                label="错误态",
                value="火星",
                error_text="请从候选列表中选择一个城市",
                width=360,
            ),
            AutoComplete(
                options=_DEMO_CITIES,
                label="禁用态",
                disabled=True,
                width=360,
            ),
        ],
    )


_BASIC_CODE = '''\
cities = [
    AutoCompleteOption("bj", "北京", ("beijing", "BJ")),
    AutoCompleteOption("sh", "上海", ("shanghai", "SH")),
]

AutoComplete(
    options=cities,
    label="城市",
    placeholder="试试中文、拼音或缩写…",
    on_select=lambda option: print(option.value),
)
'''

SPEC = Spec(
    name="AutoComplete",
    summary="自动完成输入框：继承 flet 原生内核，套上带标签、占位与错误态的 cs-ui 外壳。",
    definition=(
        "自动完成要解决两件事：让用户少打字，以及让他知道选中的是哪一条。cs-ui 的 "
        "AutoComplete 用 AutoCompleteCore 继承 ft.AutoComplete，候选浮层、上下键与回车"
        "仍交给 Flutter 原生实现；Python 侧只做一次本地索引与限量下发，再把标签、占位"
        "文案、描边填底、清空按钮和辅助/错误文案包成一层外壳。原生没有 InputDecoration，"
        "控件级 Theme 把它的边框抹掉，外壳 Container 是唯一着色来源。"
    ),
    anatomy=[
        ("标签", "字段上方的小字，说明要填什么；错误态时仍保持常规色。"),
        ("外壳 Container", "填底、1px 描边、圆角与悬停换色的唯一来源。"),
        ("占位文案", "垫在原生 TextField 下方，输入后以透明度退出，不切结构。"),
        ("AutoCompleteCore", "继承 ft.AutoComplete；候选浮层与键盘由 Flutter 管。"),
        ("清空按钮 / 底部文案", "有内容时才亮起的清空键；辅助文案或错误提示。"),
    ],
    when=[
        "城市、标签、文件名这类候选较多，但允许用户输入自定义文本",
        "候选项的显示文案和提交值不同（显示中文、提交编码），还要支持拼音/别名检索",
        "表单里需要和 Input / SelectBox 对齐高度、标签位与错误态的输入框",
    ],
    avoid=[
        "只允许从固定集合里选一个：用 SelectBox，别让用户提交不存在的自由文本",
        "需要多级联动：用 Cascader，它不是一次输入能表达的关系",
        "只做一次性过滤、不显示候选浮层：用 SearchField 或 Input 即可",
    ],
    examples=[
        Example(
            "基础用法",
            _basic,
            hint="中文、拼音、缩写都能命中；显示文案与业务值分开回传。",
            code=_BASIC_CODE,
        ),
        Example(
            "图标 / 错误态 / 禁用态",
            _states,
            hint="同一套外壳在三种状态下的样子；错误态只换描边与底部文案。",
        ),
    ],
    api=[
        Api("options", "Iterable[str | AutoCompleteOption]", "()", "候选数据"),
        Api("value", "str", "''", "初始文本；外部更新会同步进输入框"),
        Api("on_change", "Callable[[str], None] | None", "None", "文本变化，收到纯字符串"),
        Api("on_select", "Callable[[AutoCompleteOption], None] | None", "None", "选中候选项"),
        Api("label / placeholder", "str | None / str", "None / ''", "标签与占位文案；占位留空用当前语言默认"),
        Api("helper_text / error_text", "str | None", "None", "底部说明；错误文案会改描边"),
        Api("leading_icon", "ft.IconData | None", "None", "左侧图标"),
        Api("clearable", "bool", "True", "非空时是否显示清空按钮"),
        Api("max_suggestions", "int", "8", "本地最多下发几条候选"),
        Api("min_chars", "int", "1", "至少输入几个字才筛选"),
        Api("width / disabled", "float | None / bool", "None / False", "宽度与禁用态"),
        Api("suggestions_max_height", "float | None", "None", "浮层最大高度；None = 五行"),
        Api("palette", "AutoCompletePalette | None", "None", "七色配色；None 走 M3 角色色"),
        Api("AutoCompleteCore", "ft.AutoComplete 子类", "—", "可独立使用的原生内核"),
    ],
    notes=[
        tip(
            "候选项建议用 AutoCompleteOption：显示文案、业务值与检索词分开写。"
            "纯字符串也可以，只是三者在索引里相同。"
        ),
        info(
            "筛选在本地完成且只下发前 N 条，N 由 max_suggestions 控制；"
            "再大也不会每敲一个字就把整张表推给客户端。"
        ),
        warn(
            "flet 原生的候选过滤永远大小写不敏感，且空输入不出候选；"
            "min_chars 只管 Python 这一遍，别指望它改变原生行为。"
        ),
    ],
    tags=("自动完成", "输入提示", "联想输入", "补全", "autocomplete", "suggest"),
)


if __name__ == "__main__":
    run(SPEC)
