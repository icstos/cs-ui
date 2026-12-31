"""页面布局容器 (PageLayout)。

把一个页面的内容统一收敛到「页头 + 可滚动的内容列」的标准骨架，避免每个页面
重复书写 padding / spacing / scroll。侧栏与页脚不在它里面 —— 那是外壳的事，
套一层 Row / Column 就好。

.. note::
   这里刻意命名为 ``PageLayout`` 而非 ``Page``，以免在 ``from ui import *``
   时覆盖 Flet 原生的 :class:`flet.Page`。

用法::

    @ft.component
    def UsersPage() -> ft.Control:
        return PageLayout(
            title="用户管理",
            subtitle="管理系统用户、角色与权限",
            controls=[user_table, Pagination(...)],
        )

PageLayout 是 ``@ft.component`` 函数组件：根 ``ft.Container`` 的 ``on_size_change``
把实测宽度交给 ``use_state``，宽度跨档或限宽按 8px 变化时触发组件重渲染，重新
派生内边距、页头排布与限宽容器 —— 量的是**自己**，不是窗口。
"""

from __future__ import annotations

import flet as ft

from ui.core.constants import StyleType
from ui.core.responsive import size_class, viewport
from ui.core.spec import Api, Example, Spec, info, run, tip
from ui.core.tokens import (
    CONTENT_MAX,
    FONT_SIZE,
    FONT_WEIGHT,
    PAGE_PAD,
    RADIUS,
    SPACE,
    overlay,
)
from ui.display.list_tile import ListTile
from ui.input.button import Button

__all__ = ["PageLayout"]

#: 页头字号：标题走 headline 档，副标题与正文同号。
TITLE_SIZE = FONT_SIZE["headline"]
SUBTITLE_SIZE = FONT_SIZE["body"]


def _hpad(pad: ft.PaddingValue) -> int:
    """左右内边距之和。``padding`` 允许是 int / Padding / 字符串，都得认。"""
    if isinstance(pad, (int, float)):
        return int(pad) * 2
    if isinstance(pad, ft.Padding):
        return int(pad.left or 0) + int(pad.right or 0)
    return 0


def _limit_for(
    width: float | int | None,
    pad: ft.PaddingValue,
    max_content_width: int | str | None,
) -> int | None:
    """内容宽度：不超过 ``max_content_width``，也不超过自己装得下的宽度。

    没量到自身宽度（``width is None``）时先退回上限 ``cap``；量到之后按
    ``avail = width - 左右内边距`` 夹取，并量化到 8px 网格避免每像素重渲染。
    窄容器上 ``cap`` 被可用宽度压住，所以"窄容器自动失效"不是特判，是 min() 的
    必然结果 —— 也就不会出现"宽度钉死、内容溢出"。
    """
    value = max_content_width
    if value is None:
        return None
    cap = (
        CONTENT_MAX.get(value.strip().lower())
        if isinstance(value, str)
        else int(value)
    )
    if cap is None:
        return None
    if width is None:
        return cap
    avail = int(max(0, float(width) - _hpad(pad)))
    # 8px 量化：一整段拖动只改上百次，而不是每像素一次。
    return max(8, min(int(cap), avail) // 8 * 8)


def _layout_for(
    width: float | int | None,
    padding: ft.PaddingValue | None,
    max_content_width: int | str | None,
    *,
    guess_width: float | int | None = None,
    has_actions: bool = False,
) -> tuple[str, ft.PaddingValue, int | None, bool]:
    """把「自身宽度 + 公开 props」折算成渲染所需的纯结果。

    返回 ``(cls, pad, limit, header_compact)``：

    * ``width=None`` 表示还没量到自身宽度，档位先按 ``guess_width``（通常是当前
      ``viewport().width``）猜一次，与旧 ``init()`` 的行为一致；
    * 显式 ``padding`` 优先，不被档位覆盖；
    * ``limit`` 按 :func:`_limit_for` 夹取，有宽度时量化到 8px；
    * ``header_compact`` 只在 compact 且有 actions 时为 True（页头折成 Column）。
    """
    basis = guess_width if width is None else width
    cls = size_class(basis)
    pad = padding if padding is not None else ft.Padding.all(PAGE_PAD[cls])
    limit = _limit_for(width, pad, max_content_width)
    header_compact = cls == "compact" and bool(has_actions)
    return cls, pad, limit, header_compact


def _should_set_width(
    old_width: float | int | None,
    new_width: float | int | None,
    padding: ft.PaddingValue | None,
    max_content_width: int | str | None,
    *,
    guess_width: float | int | None = None,
    has_actions: bool = False,
) -> bool:
    """自身宽度上报是否值得写进 ``use_state``。

    只在「size_class 变化」或「限宽存在且 8px 量化后的 limit 变化」时返回
    True；同一档内拖动且不影响限宽时不触发组件重渲染。
    """
    old_cls, _, old_limit, _ = _layout_for(
        old_width,
        padding,
        max_content_width,
        guess_width=guess_width,
        has_actions=has_actions,
    )
    new_cls, _, new_limit, _ = _layout_for(
        new_width,
        padding,
        max_content_width,
        guess_width=guess_width,
        has_actions=has_actions,
    )
    return new_cls != old_cls or (
        max_content_width is not None and new_limit != old_limit
    )


def _build_header(
    title: str,
    subtitle: str,
    actions: list[ft.Control],
    *,
    compact: bool,
) -> ft.Control | None:
    """构建标题区；无标题且无操作按钮时返回 None。"""
    has_title = bool(title or subtitle)
    if not has_title and not actions:
        return None

    left: list[ft.Control] = []
    if title:
        # 页头只允许一行：标题变长时该省略，而不是把右侧操作挤出屏幕，
        # 或者把页头撑成三行、把内容整体往下推。
        left.append(
            ft.Text(
                title,
                size=TITLE_SIZE,
                weight=FONT_WEIGHT["bold"],
                no_wrap=True,
                overflow=ft.TextOverflow.ELLIPSIS,
            )
        )
    if subtitle:
        left.append(
            ft.Text(
                subtitle,
                size=SUBTITLE_SIZE,
                color=ft.Colors.ON_SURFACE_VARIANT,
                no_wrap=True,
                overflow=ft.TextOverflow.ELLIPSIS,
            )
        )

    title_block = ft.Column(controls=left, spacing=2, expand=not compact)
    if compact and actions:
        # 窄窗口：操作折到标题下方一行。挤在同一行里，要么标题被压成省略号、
        # 要么按钮被裁掉一半 —— 都不如换行体面。
        return ft.Column(
            spacing=SPACE["2"],
            controls=[
                title_block,
                ft.Row(
                    controls=list(actions),
                    wrap=True,
                    spacing=SPACE["2"],
                    run_spacing=SPACE["2"],
                ),
            ],
        )

    return ft.Row(
        controls=[title_block, *actions],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=SPACE["3"],
    )


@ft.component
def PageLayout(
    title: str = "",
    subtitle: str = "",
    actions: list[ft.Control] | None = None,
    controls: list[ft.Control] | None = None,
    padding: ft.PaddingValue | None = None,
    max_content_width: int | str | None = None,
    spacing: int = SPACE["3"],
    scroll: ft.ScrollMode | None = ft.ScrollMode.AUTO,
    horizontal_alignment: ft.CrossAxisAlignment = ft.CrossAxisAlignment.START,
    bgcolor: ft.ColorValue = ft.Colors.TRANSPARENT,
    expand: bool | int | None = None,
) -> ft.Control:
    """标准页面骨架组件：页头 + 可滚动内容列，按自身宽度自适应。

    Args:
        title: 页面标题，为空则不渲染标题区。
        subtitle: 页面副标题。
        actions: 标题右侧的操作区控件（如按钮）；**窄容器自动折到标题下方**。
        controls: 页面内容控件列表。
        padding: 页面内边距；``None``（默认）表示跟着自身宽度档位走
            （16 / 24 / 32，见 :data:`~ui.core.tokens.PAGE_PAD`）。
        max_content_width: 内容最大宽度 —— ``"reading"``（720）/ ``"content"``（1120）/
            ``"wide"``（1440）/ 具体像素。``None`` 表示不限宽。窄容器下自动失效。
        spacing: 内容间距，默认 12。
        scroll: 滚动模式，默认 ``AUTO``；传 ``None`` 关闭滚动。
        horizontal_alignment: 内容水平对齐方式。
        bgcolor: 页面背景色。
        expand: 是否填满父容器剩余空间；``None``（默认）视作 ``True``。

    Notes:
        响应式只做三件事：换内边距、按上限居中、窄容器把页头操作折到第二行。
        根 ``ft.Container`` 用 ``on_size_change`` 量**自己**的宽度（不看窗口），
        只在跨档或限宽按 8px 变化时写回 ``use_state``；组件随之重渲染并重新派生
        等价的控件树。同一档内拖动不触发重渲染。
    """
    width, set_width = ft.use_state(None)
    guess_width = viewport().width
    action_list = list(actions) if actions else []
    control_list = list(controls) if controls else []
    cls, pad, limit, _ = _layout_for(
        width,
        padding,
        max_content_width,
        guess_width=guess_width,
        has_actions=bool(action_list),
    )

    def _on_self_size(e: ft.LayoutSizeChangeEvent) -> None:
        """自身宽度变了：跨档或限宽（8px 量化）变化时写回 state 触发重渲染。"""
        new_width = getattr(e, "width", None)
        if new_width is None:
            return
        if _should_set_width(
            width,
            new_width,
            padding,
            max_content_width,
            guess_width=guess_width,
            has_actions=bool(action_list),
        ):
            set_width(new_width)

    body: list[ft.Control] = []
    header = _build_header(title, subtitle, action_list, compact=cls == "compact")
    if header is not None:
        body.append(header)
    body.extend(control_list)

    column = ft.Column(
        controls=body,
        spacing=spacing,
        scroll=scroll,
        horizontal_alignment=horizontal_alignment,
        expand=True,
    )

    # 限宽只在**要求**限宽时才套一层 Row：不需要的页面不该多一次布局。
    content: ft.Control = column
    if max_content_width is not None:
        content = ft.Row(
            expand=True,
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[ft.Container(width=limit, content=column)],
        )

    return ft.Container(
        expand=True if expand is None else expand,
        padding=pad,
        bgcolor=bgcolor,
        on_size_change=_on_self_size,
        content=content,
    )


# ---------------------------------------------------------------------------
# 示例（也是本组件的视觉验收页）
# ---------------------------------------------------------------------------
_MUTED = ft.Colors.ON_SURFACE_VARIANT


def _frame(
    content: ft.Control, *, height: int | None = None, width: int | None = None
) -> ft.Container:
    """给示例裹一圈「窗口」：PageLayout 默认 expand，需要父级给边界。"""
    return ft.Container(
        height=height,
        width=width,
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        border_radius=RADIUS["lg"],
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=content,
    )


def _stat(label: str, value: str, color: ft.ColorValue) -> ft.Control:
    return ft.Container(
        padding=SPACE["4"],
        border_radius=RADIUS["lg"],
        bgcolor=ft.Colors.SURFACE,
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        content=ft.Column(
            spacing=2,
            controls=[
                ft.Text(
                    value,
                    size=FONT_SIZE["headline"],
                    weight=FONT_WEIGHT["bold"],
                    color=color,
                ),
                ft.Text(label, size=FONT_SIZE["small"], color=_MUTED),
            ],
        ),
    )


def _chip(text: str) -> ft.Control:
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        border_radius=RADIUS["full"],
        bgcolor=overlay(0.06),
        content=ft.Text(text, size=FONT_SIZE["small"], color=_MUTED),
    )


@ft.component
def _basic() -> ft.Control:
    """最常用的一段：页头 + 操作 + 内容列。"""
    return _frame(
        height=350,
        content=PageLayout(
            title="用户管理",
            subtitle="管理系统用户、角色与权限",
            actions=[
                Button("导出", plain=True),
                Button("新建用户", icon=ft.Icons.ADD, style_type=StyleType.PRIMARY),
            ],
            controls=[
                ft.Row(
                    wrap=True,
                    spacing=SPACE["3"],
                    run_spacing=SPACE["3"],
                    controls=[
                        _stat("总用户", "1,286", ft.Colors.PRIMARY),
                        _stat("活跃用户", "942", ft.Colors.TERTIARY),
                        _stat("待审核", "37", ft.Colors.SECONDARY),
                    ],
                ),
                ft.Divider(),
                ft.Text(
                    "最近登录",
                    size=FONT_SIZE["body"],
                    weight=FONT_WEIGHT["semibold"],
                ),
                ListTile(
                    title=ft.Text("内边距与间距只写一次"),
                    subtitle=ft.Text("每个页面不用再各自设 padding / spacing"),
                ),
                ListTile(
                    title=ft.Text("内容超长自动滚动"),
                    subtitle=ft.Text("scroll 默认 AUTO，要固定页头时传 None 自己接管"),
                ),
            ],
        ),
    )


_SIDE_ITEMS = ("总览", "用户", "角色", "审计日志")


def _sidebar() -> ft.Control:
    return ft.Column(
        spacing=2,
        controls=[
            ft.Container(
                padding=ft.Padding.only(
                    left=SPACE["4"], top=SPACE["4"], bottom=SPACE["2"]
                ),
                content=ft.Text(
                    "侧栏",
                    size=FONT_SIZE["caption"],
                    weight=FONT_WEIGHT["semibold"],
                    color=_MUTED,
                ),
            ),
            *[
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=SPACE["4"], vertical=8),
                    border_radius=RADIUS["sm"],
                    bgcolor=overlay(0.08) if name == "用户" else None,
                    content=ft.Text(
                        name,
                        size=FONT_SIZE["body"],
                        color=ft.Colors.PRIMARY
                        if name == "用户"
                        else ft.Colors.ON_SURFACE,
                    ),
                )
                for name in _SIDE_ITEMS
            ],
        ],
    )


@ft.component
def _skeleton() -> ft.Control:
    """完整骨架：侧栏 + 页头 + 内容 + 页脚，侧栏可折叠对比。"""
    collapsed, set_collapsed = ft.use_state(False)

    inner = ft.Container(
        expand=True,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
        content=PageLayout(
            title="用户管理",
            subtitle="页头由 PageLayout 出，侧栏与页脚在外面拼",
            actions=[
                ft.IconButton(
                    icon=ft.Icons.CHEVRON_LEFT
                    if not collapsed
                    else ft.Icons.CHEVRON_RIGHT,
                    icon_size=18,
                    tooltip="收起侧栏" if not collapsed else "展开侧栏",
                    on_click=lambda _e: set_collapsed(not collapsed),
                )
            ],
            controls=[
                ft.Text(
                    "内容区：表格、图表、表单都放这里，滚动由 PageLayout 负责。",
                    size=FONT_SIZE["body"],
                ),
                ft.Divider(),
                ft.Text(
                    "侧栏宽度从 164 收到 0，页头与内容自动补位 —— 它们本来就是兄弟关系。",
                    size=FONT_SIZE["body"],
                    color=_MUTED,
                ),
            ],
        ),
    )

    frame = _frame(
        height=380,
        content=ft.Column(
            spacing=0,
            controls=[
                ft.Row(
                    expand=True,
                    spacing=0,
                    controls=[
                        ft.Container(
                            width=0 if collapsed else 164,
                            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                            border=(
                                ft.Border(
                                    right=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)
                                )
                                if not collapsed
                                else None
                            ),
                            content=None if collapsed else _sidebar(),
                        ),
                        inner,
                    ],
                ),
                ft.Container(
                    height=36,
                    padding=ft.Padding.symmetric(horizontal=SPACE["4"]),
                    bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                    border=ft.Border(top=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
                    alignment=ft.Alignment.CENTER_LEFT,
                    content=ft.Text(
                        "页脚：拼在 PageLayout 外面，才不会跟着内容滚走",
                        size=FONT_SIZE["small"],
                        color=_MUTED,
                    ),
                ),
            ],
        ),
    )
    return ft.Column(
        spacing=SPACE["2"],
        controls=[
            frame,
            ft.Text(
                f"侧栏：{'收起' if collapsed else '展开'}（点右上角箭头切换）",
                size=FONT_SIZE["small"],
                color=_MUTED,
            ),
        ],
    )


@ft.component
def _narrow() -> ft.Control:
    """340px 宽的容器：标题省略、内容换行，页头不会长成三行。"""
    frame = _frame(
        height=300,
        width=340,
        content=PageLayout(
            title="标题很长也不会把右侧操作挤出去",
            subtitle="标题与副标题各占一行，超出部分省略",
            actions=[
                ft.IconButton(icon=ft.Icons.MORE_HORIZ, icon_size=18, tooltip="更多")
            ],
            controls=[
                ft.Row(
                    wrap=True,
                    spacing=SPACE["2"],
                    run_spacing=SPACE["2"],
                    controls=[
                        _chip("已启用"),
                        _chip("管理员"),
                        _chip("双因子"),
                        _chip("上次登录 2 小时前"),
                    ],
                ),
                ft.Text(
                    "内容按可用宽度换行，没必要为窄容器再写一套布局。",
                    size=FONT_SIZE["body"],
                    color=_MUTED,
                ),
            ],
        ),
    )
    return ft.Column(
        spacing=SPACE["2"],
        controls=[
            frame,
            ft.Text(
                "窄容器下的退化：页头保持两行，操作始终可见。",
                size=FONT_SIZE["small"],
                color=_MUTED,
            ),
        ],
    )


_BASIC_CODE = """PageLayout(
    title="用户管理",
    subtitle="管理系统用户、角色与权限",
    actions=[Button("新建用户", icon=Icons.ADD)],
    controls=[user_table, Pagination(state)],
)"""

_SKELETON_CODE = """ft.Column([
    ft.Row([
        sidebar,                                  # 收起到 width=0 即可
        ft.Container(
            expand=True,
            content=PageLayout(title="用户管理", controls=[...]),
        ),
    ], spacing=0, expand=True),
    footer,                                       # 固定页脚在 PageLayout 之外
])"""

SPEC = Spec(
    name="PageLayout",
    summary="页面骨架：页头 + 可滚动内容列，内边距与间距一次定好。",
    definition=(
        "每个业务页都长着同一副骨架：一行标题（配副标题与右侧操作），下面是一列内容，"
        "内容长了要能滚。PageLayout 把这层骨架固化下来，页面只需要交出 title 与 controls。"
        "它只管页头与内容列 —— 侧栏、页脚是外壳的事，在它外面套一层 Row / Column，"
        "切换折叠时互不影响。"
    ),
    anatomy=[
        (
            "标题",
            "页头最左边一行，headline 档 + 粗体；单行省略 —— 标题再长也不该把操作挤走。",
        ),
        ("副标题", "标题下方 12px 次要色，同样单行省略；留空则不占位。"),
        (
            "操作区",
            "标题右侧的一组控件，与标题垂直居中。超过两个就该考虑收进「更多」。",
        ),
        (
            "内容列",
            "controls 依次排下去，间距 12，四周留白按自身宽度在 16 / 24 / 32 之间取，"
            "默认 ScrollMode.AUTO。",
        ),
        (
            "边界",
            "expand 默认打开：它要填满父容器的剩余空间，所以父级必须给定高度。",
        ),
    ],
    when=[
        "每个业务页的根容器：标题 + 操作 + 内容一次写完",
        "内容长度不定、需要默认滚动而不是自己包一层 ListView",
        "多个页面要保持同样的留白与标题层级",
    ],
    avoid=[
        "页面里再套页面：只保留最外层一个 PageLayout，内层用 Column",
        "固定高度的看板/仪表盘：用 Row + Column 自己分栏，自带滚动会和外层打架",
        "弹窗、抽屉里的内容：父级没有剩余高度，用 Column 或面板组件",
    ],
    examples=[
        Example(
            "基础用法",
            _basic,
            hint="标题、副标题、两个操作，下面是统计卡 + 列表；内容超长时整列滚动。",
            code=_BASIC_CODE,
        ),
        Example(
            "完整骨架",
            _skeleton,
            hint="侧栏 + 页头 + 内容 + 页脚：点右上角箭头折叠侧栏，比较前后的补位效果。",
            code=_SKELETON_CODE,
        ),
        Example(
            "窄容器",
            _narrow,
            hint="340px 宽：标题省略、内容换行，页头始终是两行，操作不会被挤掉。",
        ),
    ],
    api=[
        Api("title", "str", "''", "页面标题；留空且无 actions 时整个页头不渲染"),
        Api("subtitle", "str", "''", "标题下方的说明，单行省略"),
        Api("actions", "list[ft.Control]", "[]", "页头右侧的操作控件；窄容器上折到标题下方"),
        Api("controls", "list[ft.Control]", "[]", "页面内容，按 spacing 依次排列"),
        Api(
            "padding",
            "ft.PaddingValue | None",
            "None",
            "四周留白；None = 跟着自身宽度档位走（16 / 24 / 32）",
        ),
        Api(
            "max_content_width",
            "int | str | None",
            "None",
            "内容最大宽度：reading(720) / content(1120) / wide(1440) / 像素值；窄容器自动失效",
        ),
        Api("spacing", "int", "12", "页头与内容、内容各块之间的行距"),
        Api("scroll", "ft.ScrollMode | None", "AUTO", "传 None 关闭滚动，由调用方接管"),
        Api(
            "horizontal_alignment",
            "ft.CrossAxisAlignment",
            "START",
            "内容列的水平对齐；表格这类要撑满的用 STRETCH",
        ),
        Api(
            "bgcolor",
            "ft.ColorValue",
            "TRANSPARENT",
            "页面底色；默认透明，露出外壳的背景",
        ),
    ],
    notes=[
        tip(
            "页头收进了设计令牌：标题从 22px 落到 headline 档（20），内边距与行距改走"
            " SPACE；标题与副标题都改成单行省略 —— 页面标题变长时，正确的结果是省略，"
            "而不是把右侧操作挤出屏幕、或把页头撑成三行。"
        ),
        info(
            "响应式量的是**自身宽度**（根 Container 的 on_size_change），不是窗口宽度。"
            "所以把它放进侧栏、分栏、对话框里同样正确：「窗口很宽，我很窄」时它会按窄的"
            "排版。处理器只在档位变化或 8px 量化后的限宽变化时把实测宽度写进 use_state，"
            "组件随即重渲染并重新派生 padding、页头形态与限宽容器；同一档内拖动不触发"
            "重渲染，也不原地改写已挂载的控件树。"
        ),
        info(
            "max_content_width 在窄容器上自动失效 —— 小屏幕上再限宽等于把内容挤没。"
            "宽屏上则相反：一行文字超过约 75 个字符就会难读，限宽居中比拉满更专业。"
        ),
        info(
            "侧栏与页脚不在这里。PageLayout 的职责只有「页头 + 可滚动内容」，侧栏用 Row "
            "放在它左边、页脚用 Column 放在它下面 —— 这样折叠侧栏不会牵连内容区。"
        ),
        info(
            "expand 默认为 True，父容器必须给定高度（固定高度的卡片、或填充整个视图）。"
            "放在无界高度里，内部的 Column 会拿到无穷大约束。"
        ),
    ],
    tags=("页面", "布局", "骨架", "页头", "page layout"),
)


if __name__ == "__main__":
    run(SPEC)
