"""高级标签页的 SPEC 与示例（文档站 / ``python advanced_tabs.py`` 用）。

只放「文档数据 + 可交互演示」：示例代码字符串、演示组件与 ``SPEC``。
组件实现不依赖本模块；公开模块 ``ui.layout.advanced_tabs`` 用模块级
``__getattr__`` 按需加载 ``SPEC``，导入组件不会顺带构建示例。
"""

from __future__ import annotations

import flet as ft

from ui.core.spec import Api, Example, Spec, info, run, tip, warn
from ui.core.tokens import FONT_SIZE, RADIUS, SPACE, accent_soft
from ui.layout.advanced_tabs import AdvancedTabs, TabItem, TabMenuItem
from ui.layout.advanced_tabs_logic import GAP


# ---------------------------------------------------------------------------
# 示例（也是本组件的视觉验收页）
# ---------------------------------------------------------------------------
_MUTED = ft.Colors.ON_SURFACE_VARIANT


def _panel(title: str, body: str) -> ft.Control:
    return ft.Column(
        spacing=GAP,
        tight=True,
        controls=[
            ft.Text(
                title,
                size=FONT_SIZE["title"],
                weight=ft.FontWeight.W_600,
                color=ft.Colors.ON_SURFACE,
            ),
            ft.Text(
                body,
                size=FONT_SIZE["body"],
                color=_MUTED,
            ),
        ],
    )


def _badge(text: str) -> ft.Control:
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=6, vertical=2),
        border_radius=ft.BorderRadius.all(RADIUS["full"]),
        bgcolor=accent_soft("primary"),
        content=ft.Text(
            text,
            size=FONT_SIZE["caption"],
            weight=ft.FontWeight.W_600,
            color=ft.Colors.PRIMARY,
        ),
    )


def _status(message: str) -> ft.Control:
    return ft.Text(
        message,
        size=FONT_SIZE["small"],
        color=_MUTED,
        max_lines=2,
        overflow=ft.TextOverflow.ELLIPSIS,
    )


@ft.component
def _drag_demo() -> ft.Control:
    """固定区 + 普通区：拖拽排序、固定隔离、新建与回调回显。"""
    message, set_message = ft.use_state(
        "拖动标签排序；固定标签只能在最左侧互拖，普通标签进不了固定区。"
    )
    counter = ft.use_ref(0)

    def build() -> AdvancedTabs:
        def new_tab() -> None:
            counter.current += 1
            number = counter.current
            tabs.add_tab(
                TabItem(
                    title=f"新标签 {number}",
                    key=f"new-{number}",
                    icon=ft.Icons.INSERT_DRIVE_FILE_OUTLINED,
                    content=_panel(
                        f"新标签 {number}",
                        "由「+」或双击标签栏空白处创建；右键可固定 / 关闭。",
                    ),
                )
            )
            set_message(f"已新建：新标签 {number}")

        tabs = AdvancedTabs(
            width=760,
            content_height=140,
            selected_index=2,
            tabs=[
                TabItem(
                    title="首页",
                    key="home",
                    icon=ft.Icons.HOME_OUTLINED,
                    pinned=True,
                    content=_panel("首页", "固定标签只显示图标，悬停可看完整标题。"),
                ),
                TabItem(
                    title="发布面板",
                    key="deploy",
                    icon=ft.Icons.ROCKET_LAUNCH_OUTLINED,
                    pinned=True,
                    content=_panel("发布面板", "固定标签按固定列表中的顺序排列。"),
                ),
                TabItem(
                    title="概览",
                    key="overview",
                    icon=ft.Icons.DASHBOARD_OUTLINED,
                    content=_panel("概览", "关键指标与近 7 天趋势都在这里。"),
                ),
                TabItem(
                    title="查询",
                    key="queries",
                    icon=ft.Icons.SEARCH,
                    content=_panel("查询", "保存的查询与最近执行记录。"),
                ),
                TabItem(
                    title="构建日志",
                    key="builds",
                    icon=ft.Icons.TERMINAL,
                    content=_panel("构建日志", "按时间倒序的构建输出。"),
                ),
            ],
            on_change=lambda index: set_message(f"当前选中下标：{index}"),
            on_reorder=lambda keys: set_message("新顺序：" + " → ".join(keys)),
            on_pin_change=lambda item, pinned: set_message(
                f"{item.title}：{'已固定' if pinned else '已取消固定'}"
            ),
            on_new_tab=new_tab,
        )
        return tabs

    tabs = ft.use_memo(build, [])
    return ft.Column(
        spacing=SPACE["2"],
        tight=True,
        controls=[tabs.ui(), _status(message)],
    )


@ft.component
def _state_demo() -> ft.Control:
    """逐标签状态：固定、加载、未读、静音、前缀 / 后缀插槽。"""
    message, set_message = ft.use_state(
        "点「视频会议」的喇叭切换静音；固定标签悬停看完整标题。"
    )

    def build() -> AdvancedTabs:
        return AdvancedTabs(
            width=760,
            tab_width=160,
            content_height=140,
            selected_index=1,
            tabs=[
                TabItem(
                    title="首页",
                    key="home",
                    icon=ft.Icons.HOME_OUTLINED,
                    pinned=True,
                    content=_panel(
                        "固定标签", "收缩为 40px 宽的图标标签，只在最左侧。"
                    ),
                ),
                TabItem(
                    title="数据报表",
                    key="report",
                    icon=ft.Icons.BAR_CHART_OUTLINED,
                    is_unread=True,
                    unread_color=ft.Colors.ERROR,
                    content=_panel(
                        "未读标记", "标题右侧红色圆点：is_unread + unread_color。"
                    ),
                ),
                TabItem(
                    title="视频会议",
                    key="meet",
                    icon=ft.Icons.VIDEOCAM_OUTLINED,
                    audible=True,
                    content=_panel(
                        "静音状态",
                        "喇叭图标可点：点击切换 is_muted，并回调 on_mute_change。",
                    ),
                ),
                TabItem(
                    title="后台导出",
                    key="export",
                    is_loading=True,
                    content=_panel("加载中", "标题前旋转加载圈：is_loading=True。"),
                ),
                TabItem(
                    title="审批",
                    key="review",
                    icon=ft.Icons.CHECKLIST_OUTLINED,
                    suffix_icon=ft.Icons.VERIFIED_OUTLINED,
                    suffix=_badge("3"),
                    content=_panel(
                        "前缀 / 后缀插槽",
                        "icon 是前缀图标，suffix_icon 与 suffix 可放后缀图标和任意控件。",
                    ),
                ),
            ],
            on_mute_change=lambda item, muted: set_message(
                f"{item.title}：{'已静音' if muted else '已取消静音'}"
            ),
            on_pin_change=lambda item, pinned: set_message(
                f"{item.title}：{'已固定' if pinned else '已取消固定'}"
            ),
            on_reorder=lambda keys: set_message("新顺序：" + " → ".join(keys)),
        )

    tabs = ft.use_memo(build, [])
    return ft.Column(
        spacing=SPACE["2"],
        tight=True,
        controls=[tabs.ui(), _status(message)],
    )


@ft.component
def _menu_demo() -> ft.Control:
    """右键菜单、关闭其他 / 左右，以及 on_close 返回 False 拦截关闭。"""
    message, set_message = ft.use_state(
        "右键任意标签打开菜单；「草稿」的 on_close 返回 False，关闭会被拦截。"
    )
    counter = ft.use_ref(0)

    def build() -> AdvancedTabs:
        def new_tab() -> None:
            counter.current += 1
            number = counter.current
            tabs.add_tab(
                TabItem(
                    title=f"临时 {number}",
                    key=f"temp-{number}",
                    icon=ft.Icons.NOTE_ADD_OUTLINED,
                    content=_panel(
                        f"临时 {number}", "从标签栏末端新建，右键可关闭其他。"
                    ),
                )
            )
            set_message(f"已新建：临时 {number}")

        def on_close(item: TabItem, index: int) -> bool | None:
            if item.key == "draft":
                set_message("已拦截关闭：草稿还有未保存内容（on_close 返回 False）")
                return False
            set_message(f"已关闭：「{item.title}」")
            return None

        tabs = AdvancedTabs(
            width=760,
            tab_width=160,
            content_height=140,
            selected_index=0,
            tabs=[
                TabItem(
                    title="概览",
                    key="overview",
                    icon=ft.Icons.DASHBOARD_OUTLINED,
                    content=_panel(
                        "概览", "右键菜单里可以关闭其他 / 右侧 / 左侧，或固定当前。"
                    ),
                ),
                TabItem(
                    title="明细",
                    key="detail",
                    icon=ft.Icons.TABLE_ROWS_OUTLINED,
                    content=_panel(
                        "明细",
                        "标签多起来后右键「关闭左侧」会一次关掉左边所有可关标签。",
                    ),
                ),
                TabItem(
                    title="草稿",
                    key="draft",
                    icon=ft.Icons.EDIT_NOTE,
                    content=_panel(
                        "草稿 · 未保存",
                        "关闭按钮与菜单都会先问 on_close，返回 False 就不删。",
                    ),
                ),
                TabItem(
                    title="日志",
                    key="logs",
                    icon=ft.Icons.RECEIPT_LONG_OUTLINED,
                    content=_panel(
                        "日志", "最后一个标签时菜单里的「关闭右侧」自动置灰。"
                    ),
                ),
            ],
            on_change=lambda index: set_message(f"当前选中下标：{index}"),
            on_reorder=lambda keys: set_message("新顺序：" + " → ".join(keys)),
            on_close=on_close,
            on_new_tab=new_tab,
        )
        return tabs

    tabs = ft.use_memo(build, [])
    return ft.Column(
        spacing=SPACE["2"],
        tight=True,
        controls=[tabs.ui(), _status(message)],
    )


@ft.component
def _overflow_demo() -> ft.Control:
    """窄容器里 9 个标签：出现左右滚动箭头，滚轮 / 箭头横向滚动。"""
    message, set_message = ft.use_state(
        "容器只有 460px：标签总宽超出后两侧出现箭头，滚轮可横向滚动。"
    )

    def build() -> AdvancedTabs:
        return AdvancedTabs(
            width=460,
            content_height=120,
            tab_width=140,
            selected_index=0,
            tabs=[
                TabItem(
                    title=f"工作区 {i}",
                    key=f"workspace-{i}",
                    icon=ft.Icons.FOLDER_OUTLINED,
                    content=_panel(f"工作区 {i}", "标签栏溢出时自动出现左右滚动箭头。"),
                )
                for i in range(1, 10)
            ],
            on_change=lambda index: set_message(f"当前选中下标：{index}"),
            on_new_tab=lambda: set_message("双击空白或点击 + 会触发 on_new_tab"),
        )

    tabs = ft.use_memo(build, [])
    return ft.Column(
        spacing=SPACE["2"],
        tight=True,
        controls=[tabs.ui(), _status(message)],
    )


@ft.component
def _strip_demo() -> ft.Control:
    """仅标签栏：``content_height=None``，内容区由调用方自己排布。"""
    message, set_message = ft.use_state(
        "content_height=None：只有标签栏；宽度按项覆盖；右键菜单由调用方给出。"
    )

    def build() -> AdvancedTabs:
        return AdvancedTabs(
            width=760,
            tab_height=32,  # 与应用其它顶栏同高
            content_height=None,  # 只画标签栏：不渲染内容区
            tabs=[
                TabItem("说明.md", key="readme"),
                TabItem(
                    "旧版 ⟷ 新版.md",
                    key="diff",
                    width=260,  # 个别标签加宽
                    icon=ft.Icons.COMPARE_ARROWS,
                ),
            ],
            selected_index=0,
            menu_items=lambda item, index: [
                TabMenuItem(
                    "复制路径",
                    icon=ft.Icons.CONTENT_COPY,
                    on_click=lambda: set_message(f"复制路径：{item.title}"),
                ),
                None,  # 分隔线
                TabMenuItem(
                    "删除",
                    icon=ft.Icons.DELETE_OUTLINE,
                    disabled=item.key == "readme",
                    on_click=lambda: set_message(f"删除：{item.title}"),
                ),
            ],
            on_change=lambda index: set_message(f"当前选中下标：{index}"),
            on_new_tab=lambda: set_message("新建标签"),
        )

    tabs = ft.use_memo(build, [])
    return ft.Column(
        spacing=SPACE["2"], tight=True, controls=[tabs.ui(), _status(message)]
    )


_STRIP_CODE = """AdvancedTabs(
    tab_height=32,             # 标签本体 32px（栏总高 = 32 + 1px 底边线）
    content_height=None,       # 只画标签栏；内容区由调用方自己排布
    tabs=[
        TabItem("说明.md", key="readme"),
        TabItem("旧版 ⟷ 新版.md", key="diff", width=260, icon=ft.Icons.COMPARE_ARROWS),
    ],
    menu_items=lambda item, index: [
        TabMenuItem("复制路径", icon=ft.Icons.CONTENT_COPY, on_click=lambda: ...),
        None,                  # 分隔线
        TabMenuItem("删除", icon=ft.Icons.DELETE_OUTLINE, disabled=item.key == "readme"),
    ],
    on_change=lambda index: ...,
    on_new_tab=lambda: ...,    # 不接就不画「+」
)"""

_DRAG_CODE = """tabs = AdvancedTabs(
    width=760,
    content_height=140,
    selected_index=2,
    tabs=[
        TabItem("首页", key="home", icon=ft.Icons.HOME_OUTLINED, pinned=True),
        TabItem("发布面板", key="deploy", icon=ft.Icons.ROCKET_LAUNCH_OUTLINED, pinned=True),
        TabItem("概览", key="overview", content=overview),
        TabItem("查询", key="queries", content=queries),
        TabItem("构建日志", key="builds", content=logs),
    ],
    on_change=lambda index: ...,
    on_reorder=lambda keys: print("新顺序", keys),
    on_new_tab=lambda: tabs.add_tab(TabItem("新标签", content=new_page)),
)"""

_STATE_CODE = """AdvancedTabs(
    tabs=[
        TabItem("首页", key="home", icon=ft.Icons.HOME_OUTLINED, pinned=True),
        TabItem("数据报表", key="report", is_unread=True, unread_color=ft.Colors.ERROR),
        TabItem("视频会议", key="meet", audible=True),          # 点喇叭切 is_muted
        TabItem("后台导出", key="export", is_loading=True),     # 标题前加载圈
        TabItem(
            "审批", key="review",
            icon=ft.Icons.CHECKLIST_OUTLINED,                 # 前缀图标
            suffix_icon=ft.Icons.VERIFIED_OUTLINED,           # 后缀图标
            suffix=badge("3"),                                # 后缀控件插槽
        ),
    ],
    on_mute_change=lambda item, muted: ...,
)"""

_MENU_CODE = """def on_close(item, index):
    if item.key == "draft":
        return False                 # 未保存内容：拦截关闭
    print("close", item.title, index)

tabs = AdvancedTabs(
    tabs=[TabItem("概览", key="overview"), TabItem("明细", key="detail"),
          TabItem("草稿", key="draft"), TabItem("日志", key="logs")],
    on_close=on_close,
    on_reorder=lambda keys: print("新顺序", keys),
    on_new_tab=lambda: tabs.add_tab(TabItem("临时", content=draft_page)),
)
# 右键任意标签：关闭当前 / 其他 / 右侧 / 左侧 / 固定标签，禁用态自动推导"""

_OVERFLOW_CODE = """AdvancedTabs(
    width=460,                  # 容器较窄
    tab_width=140,
    tabs=[TabItem(f"工作区 {i}", key=f"ws-{i}", content=page(i)) for i in range(1, 10)],
)
# 标签总宽超出容器时自动出现左右箭头；滚轮 / 箭头横向滚动；
# 双击空白区域或点末端「+」触发 on_new_tab"""


SPEC = Spec(
    name="AdvancedTabs",
    summary="浏览器式标签页：拖拽排序、固定、关闭、右键菜单、新建与溢出滚动。",
    definition=(
        "标签页解决的是「一次只看一组内容」，浏览器式标签栏还要解决「同时开很多组、"
        "怎么组织它们」：拖动换顺序、固定常用页、随手关闭、右键批量关闭、"
        "中途新建。AdvancedTabs 用自定义 TabStrip + 内容切换容器实现这套交互，"
        "但保留了原生 Tabs 的声明式构造：给一组 TabItem、给初始 selected_index，"
        "其余由组件管理并用回调通知。"
    ),
    anatomy=[
        (
            "标签栏",
            "顶部横条（高 tab_height，默认 36 + 1px 底边线）：固定区在最左，"
            "普通区在后，末端常驻「+」。",
        ),
        (
            "标签",
            (
                "固定宽 180px（固定标签 36px）：前缀图标 / 插槽、加载圈、标题、未读圆点、"
                "后缀图标 / 插槽、静音图标、关闭 ×。激活态淡主色底 + 2px 主色底线。"
            ),
        ),
        (
            "拖拽",
            "原生 Draggable + DragTarget：半透明预览 + 3px 插入指示线；"
            "共享 drag_group 的多个实例之间可互相拖入（on_tab_drop 回调）。",
        ),
        (
            "右键菜单",
            "页面浮层：默认五项（关闭当前 / 其他 / 右侧 / 左侧 / 固定）；"
            "禁用态自动推导。给了 menu_items 则整份换成调用方的条目。",
        ),
        (
            "溢出滚动",
            "标签总宽超出视口时两侧出现 28px 箭头；箭头到端点置灰，滚轮横向滚动。",
        ),
        (
            "内容区",
            "全部面板保持挂载，只切换可见性；高度由 content_height 显式给出；"
            "content_height=None 时不画内容区（仅标签栏）。",
        ),
    ],
    when=[
        "工作台 / IDE / 浏览器式多文档界面：用户会同时开很多标签并频繁整理",
        "固定常用入口（首页、概览）且希望它们一直贴在最左",
        "标签有加载中 / 未读 / 静音这类逐标签状态",
        "需要关闭前校验（未保存内容时阻止关闭）",
    ],
    avoid=[
        "只有两组内容的简单切换：用 Tabs，AdvancedTabs 的能力用不上",
        "有先后顺序的流程：用 Step，标签会让人以为可以随便跳",
        "内容其实属于不同页面、各带路由与标题：用导航，标签会误导成同一份数据",
    ],
    examples=[
        Example(
            "拖拽排序与固定隔离",
            _drag_demo,
            hint="固定标签只能和固定标签互拖，普通标签只能在普通区排序；拖完下方回显新顺序。",
            code=_DRAG_CODE,
        ),
        Example(
            "加载、未读、静音与插槽",
            _state_demo,
            hint="固定标签收成图标；加载圈、未读圆点（可改色）、可点击的喇叭、前缀 / 后缀插槽。",
            code=_STATE_CODE,
        ),
        Example(
            "右键菜单与关闭校验",
            _menu_demo,
            hint="右键任意标签：关闭当前 / 其他 / 右侧 / 左侧 / 固定；草稿标签返回 False 拦截关闭。",
            code=_MENU_CODE,
        ),
        Example(
            "仅标签栏、逐项宽度与自定义菜单",
            _strip_demo,
            hint=(
                "content_height=None → 只画标签栏（内容区归调用方）；tab_height=32 的"
                "紧凑密度；个别标签用 width 加宽；右键菜单整份由 menu_items 给出。"
            ),
            code=_STRIP_CODE,
        ),
        Example(
            "溢出滚动与新建",
            _overflow_demo,
            hint="窄容器里 9 个标签：两侧出现滚动箭头，滚轮可横向滚动；双击空白或点 + 新建。",
            code=_OVERFLOW_CODE,
            padded=True,
        ),
    ],
    api=[
        Api("tabs", "Sequence[TabItem]", "[]", "AdvancedTabs：标签列表；组件持有副本"),
        Api(
            "selected_index",
            "int",
            "0",
            "AdvancedTabs：初始选中下标（按显示顺序，固定区在前）",
        ),
        Api(
            "content_height",
            "int | None",
            "180",
            "AdvancedTabs：内容区高度（卡片里请显式给小值）；None = 只画标签栏",
        ),
        Api("tab_width", "int", "180", "AdvancedTabs：普通标签固定宽度"),
        Api(
            "tab_height",
            "int",
            "36",
            "AdvancedTabs：标签本体高度（栏总高 = 本值 + 1px 底边线）；紧凑界面可给 32",
        ),
        Api("pinned_width", "int", "36", "AdvancedTabs：固定标签仅图标时的宽度"),
        Api(
            "pinned_closable",
            "bool",
            "False",
            "AdvancedTabs：固定标签是否默认显示关闭按钮",
        ),
        Api("content_padding", "int", "16", "AdvancedTabs：内容区内边距"),
        Api(
            "width", "int | float | None", "None", "AdvancedTabs：宽度，None 跟随父容器"
        ),
        Api(
            "on_change",
            "Callable[[int], None] | None",
            "None",
            "AdvancedTabs：选中下标变化回调（空列表传 -1）",
        ),
        Api(
            "on_reorder",
            "Callable[[list[str]], None] | None",
            "None",
            "AdvancedTabs：拖拽排序后回调，入参新键顺序（固定区在前）",
        ),
        Api(
            "drag_group",
            "str | None",
            "None",
            "AdvancedTabs：跨实例共享拖拽组键；相同值的多个实例可互相拖入标签",
        ),
        Api(
            "on_tab_drop",
            "Callable[[str, int], None] | None",
            "None",
            "AdvancedTabs：外部标签拖入本实例回调（key, 插入下标）；空白区 = 末尾",
        ),
        Api(
            "on_close",
            "Callable[[TabItem, int], bool | None] | None",
            "None",
            "AdvancedTabs：关闭前回调；返回 False 阻止关闭",
        ),
        Api(
            "on_new_tab",
            "Callable[[], None] | None",
            "None",
            "AdvancedTabs：「+」/ 双击空白回调；为 None 时不画「+」",
        ),
        Api(
            "on_pin_change",
            "Callable[[TabItem, bool], None] | None",
            "None",
            "AdvancedTabs：固定状态变化回调",
        ),
        Api(
            "on_mute_change",
            "Callable[[TabItem, bool], None] | None",
            "None",
            "AdvancedTabs：点击喇叭切换静音后的回调",
        ),
        Api(
            "menu_items",
            "Callable[[TabItem, int], Sequence[TabMenuItem | None]] | None",
            "None",
            "AdvancedTabs：自定义右键菜单（None 项 = 分隔线）；None 用内置五项",
        ),
        Api("title", "str", "", "TabItem：标签标题（固定态作为 tooltip）"),
        Api("key", "str", '""', "TabItem：稳定标识；留空按位置生成"),
        Api(
            "content",
            "ft.Control | None",
            "None",
            "TabItem：内容控件，切换只隐藏不销毁",
        ),
        Api("icon", "ft.IconData | None", "None", "TabItem：前缀图标 / 固定标签图标"),
        Api(
            "prefix",
            "ft.Control | None",
            "None",
            "TabItem：自定义前缀控件插槽（替代 icon）",
        ),
        Api("suffix_icon", "ft.IconData | None", "None", "TabItem：后缀图标"),
        Api("suffix", "ft.Control | None", "None", "TabItem：自定义后缀控件插槽"),
        Api("pinned", "bool", "False", "TabItem：固定到左侧固定区"),
        Api(
            "closable",
            "bool | None",
            "None",
            "TabItem：是否显示关闭按钮；None 跟随全局规则",
        ),
        Api("is_loading", "bool", "False", "TabItem：标题前显示旋转加载圈"),
        Api("is_unread", "bool", "False", "TabItem：标题右侧显示未读圆点"),
        Api("unread_color", "ft.ColorValue | None", "None", "TabItem：未读圆点颜色"),
        Api("is_muted", "bool", "False", "TabItem：静音状态（显示静音图标）"),
        Api("audible", "bool", "False", "TabItem：是否显示声音图标（可点切换静音）"),
        Api("tooltip", "str", '""', "TabItem：悬停提示；固定标签没给时取 title"),
        Api("data", "Any", "None", "TabItem：业务载荷，组件原样不碰"),
        Api(
            "width",
            "float | None",
            "None",
            "TabItem：个别标签的宽度覆盖（None 跟随 tab_width / 固定区规则）",
        ),
        Api("TabMenuItem.label", "str", "", "TabMenuItem：菜单文字"),
        Api(
            "TabMenuItem.on_click",
            "Callable[[], None] | None",
            "None",
            "TabMenuItem：点击回调（菜单先收起再执行）",
        ),
        Api(
            "TabMenuItem.icon",
            "ft.IconData | None",
            "None",
            "TabMenuItem：左侧图标；None 不占图标位",
        ),
        Api("TabMenuItem.disabled", "bool", "False", "TabMenuItem：置灰不可点"),
        Api("add_tab", "method", "", "AdvancedTabs：追加标签并可选选中"),
        Api("update_tab", "method", "", "AdvancedTabs：按 key 修改标签字段"),
        Api("set_tabs", "method", "", "AdvancedTabs：整体替换标签列表"),
        Api("select", "method", "", "AdvancedTabs：选中指定下标或 key"),
        Api("close_tab", "method", "", "AdvancedTabs：关闭单个标签（遵循回调否决）"),
        Api("toggle_pin", "method", "", "AdvancedTabs：切换固定状态"),
        Api("reorder", "method", "", "AdvancedTabs：按 source / target / side 重排"),
    ],
    notes=[
        warn(
            "content_height 必须显式给：默认 180 只是兜底，内容多时不会自己撑开。"
            "内容面板全部保持挂载（切走再切回不丢输入框状态），但超出高度的部分会被裁掉。"
        ),
        info(
            "标签宽度是定值（tab_width / pinned_width）：标题超长时省略并在悬停时显示"
            "完整 tooltip。要放更长的标题或更多后缀，调大 tab_width 即可。"
        ),
        info(
            "固定区与普通区用不同的 Draggable / DragTarget group 物理隔离：跨区拖动"
            "不会触发插入指示线，也不会误改顺序。固定标签默认不显示关闭按钮，"
            "需要时开 pinned_closable 或在单个 TabItem 上设 closable=True。"
        ),
        tip(
            "右键菜单的禁用态是推导出来的：只有 1 个标签时「关闭其他」置灰、"
            "最后一个标签「关闭右侧」置灰、第一个标签「关闭左侧」置灰、"
            "不可关闭的标签「关闭当前」置灰。自定义逻辑集中在 on_close 一处即可。"
        ),
        info(
            "两处「应用自己接管的入口」：content_height=None 时不画内容区（内容与"
            "标签的对应关系由调用方管理，编辑器式标签栏就是这样用的）；"
            "menu_items 给了就整份替换内置右键菜单（文件操作、对比交换等应用级动作"
            "放这里，菜单的浮层定位 / 收起 / 点击执行仍由组件负责）。"
        ),
        info(
            "组件持有标签顺序、选中、关闭、固定与静音状态；结构变化先改内部列表再回调。"
            "回调为 None 时不画对应入口（例如没接 on_new_tab 就不出现「+」）。"
        ),
    ],
    tags=("高级标签页", "浏览器标签", "tab strip", "draggable tabs", "close", "pin"),
)


if __name__ == "__main__":
    run(SPEC)
