"""八篇指南：架构、颜色、排版、图标、主题、多语言、响应式、性能。"""

from __future__ import annotations

import flet as ft

from docs.blocks import (
    Doc,
    code,
    custom,
    danger,
    demo,
    h2,
    h3,
    note,
    p,
    split,
    tip,
    ul,
    warn,
)
from docs.content.icon_browser import (
    category_overview,
    icon_browser,
    variant_specimen,
)
from docs.content.live import (
    color_role_playground,
    data_palette,
    flet_palette,
    flet_roles,
    font_specimen,
    heading_specimen,
    locale_playground,
    rhythm_scale,
    semantic_palette,
    state_layers,
    text_components,
    theme_playground,
    token_scales,
    type_scale,
)
from ui import Grid
from ui.core.tokens import FONT_SIZE, FONT_WEIGHT, RADIUS, SPACE, overlay

_MUTED = ft.Colors.ON_SURFACE_VARIANT

_TWO_KINDS = """# ① 静态控件：继承 Flet 原生控件，只改默认值
from ui import Card

Card(content=Text("Hello"), border_radius=12)


# ② 有状态组件：数据对象持有状态，ui() 负责渲染
from ui import Input


@ft.component
def Profile() -> ft.Control:
    name = ft.use_ref(lambda: Input(label="Name", width=240)).current
    return Column(spacing=12, controls=[name.ui()])"""

_PROVIDERS = '''@ft.component
def App() -> ft.Control:
    """语言最外层，主题其次，路由最内层。"""
    return I18nProvider(
        locale="zh-CN",
        build=lambda: ThemeProvider(build=router),
    )'''

_ROUTING = """ROUTES = [
    ft.Route(
        component=shell,              # 顶栏 + 侧边栏，切页不重建
        children=[
            ft.Route(index=True, component=HomePage),
            ft.Route(path="docs", component=DocsPage),
        ],
    ),
]


def main(page: ft.Page) -> None:
    page.render(
        lambda: ft.Router(ROUTES, not_found=NotFound, manage_views=False)
    )"""

_STATE = """@ft.component
def Orders() -> ft.Control:
    query, set_query = ft.use_state("")          # 局部状态
    rows = ft.use_memo(lambda: load(query), [query])   # 缓存昂贵计算
    table = ft.use_ref(lambda: Table(rows_per_page=10)).current  # 固定实例

    return Column(
        spacing=12,
        controls=[
            Input(label="Search", on_change=lambda e: set_query(e.control.value)).ui(),
            table,
        ],
    )"""

_THEME = """from ui import ThemeProvider, use_theme


@ft.component
def App() -> ft.Control:
    return ThemeProvider(build=shell)


@ft.component
def Palette() -> ft.Control:
    theme = use_theme()          # 订阅：切模式 / 换主色时重绘
    return Button(
        "Primary" if theme.is_dark else "Light",
        is_primary=True,
        on_click=lambda _: theme.toggle_mode(),
    )"""

_SURFACES = """from ui import theme_state

# 默认：灰里掺一丝品牌色相（浅色近白 / 深色深石板）
theme_state().set_surfaces("neutral")

# 更明显的着色表面：同一组色阶带上更多品牌色相
theme_state().set_surfaces("tonal")"""

_PALETTE = """from ui.core.palette import build_scheme, tonal

# 46 个角色一次算清（含明暗两套），直接下发给主题
ft.ColorScheme(**build_scheme("#1F6FEB", "light"))

# 十一档色阶：淡端淡而有色，深端沉而不浊，色相一度不漂
tonal("#1F6FEB")[600]      # '#246EE3'
tonal("#1F6FEB")[50]       # '#F4F8FF'"""

_TOKENS = """from ui import Container
from ui.core.tokens import RADIUS, SPACE, elevation

Container(
    padding=SPACE["4"],          # 16
    border_radius=RADIUS["md"],  # 6
    shadow=elevation(2),         # 临时浮层才需要轻阴影
)"""

_COLOR_ACCENTS = """from ui import accent_fill, accent_on, accent_text, accent_soft

role = "success"
ft.Container(
    bgcolor=accent_fill(role),
    content=ft.Text("已保存", color=accent_on(role)),
)
ft.Text("保存成功", color=accent_text(role))
ft.Container(bgcolor=accent_soft(role))"""

_COLOR_STATES = """from ui import disabled_layer, selected_layer, state_layer

state_layer("hover")             # 交互覆盖层 8%
state_layer("focus", role=ft.Colors.PRIMARY)
selected_layer("normal")         # 选中底 12%
disabled_layer("label")          # 禁用前景 38%"""

_COLOR_DATA = """from ui import semantic, use_theme
from ui.core.color import categorical, ramp

@ft.component
def ChartColors():
    theme = use_theme()          # 切明暗 / 换主色时重新计算
    series = categorical(theme.primary, 8, theme.mode_name)
    steps = ramp(semantic("success"), 5, theme.mode_name)"""

_COLOR_CONTRAST = """from ui import ft
from ui.core.color import contrast

contrast("#FFFFFF", "#1F6FEB")  # 普通正文至少 4.5:1
ft.Colors.with_opacity(0.08, ft.Colors.PRIMARY)"""

_TYPE_STYLE = """from ui import ft, text_style

ft.Text("正文", style=text_style("body"))
ft.Text("分区标题", style=text_style("display"))
ft.Text("长文引用", style=text_style("body", leading=1.75))"""

_HEADINGS = """from ui import Header_1, Header_2, Header_3

Header_1("页面标题")             # 36 / 1.222 / -0.80 / 700
Header_2("分区标题")             # 28 / 1.366 / -0.56 / 700
Header_3("小节标题")             # 24 / 1.438 / -0.36 / 600"""

_FONT_CONFIG = """from ui import theme_state

theme_state().font_family = "Microsoft YaHei"
# None：用随包的阿里巴巴普惠体（系统字体仍在回退链里）"""

_RHYTHM = """from ui import ft
from ui.core.typography import RHYTHM

ft.Column(
    spacing=RHYTHM["paragraph"],  # 12，段与段
    controls=[paragraph_a, paragraph_b],
)"""

_TEXT_COMPONENTS = """from ui import Header_5, Header_6, Quote, Text, text_style

Header_5("卡片标题")
Header_6("补充说明")
Text("正文使用 body 字阶。", style=text_style("body"))
Quote("引用使用更松的长文行高。", attribution="cs-ui")"""

_I18N_REGISTER = """from ui import register_messages

register_messages("zh-CN", {
    "app": {"title": "我的应用"},
    "hello": "你好，{name}",
    "cities": ["北京", "上海", "广州"],     # 成组文案：tr.list("cities")
})

register_messages("en-US", {
    "app.title": "My App",                  # 平铺写法等价
    "hello": "Hello, {name}",
    "cities": ["Beijing", "Shanghai", "Guangzhou"],
})"""

_I18N_USE = """from ui import use_t


@ft.component
def Greeting() -> ft.Control:
    tr = use_t()                    # 唯一的订阅点
    return Text(tr("hello", name="Shawn"))"""

_I18N_FORMAT = """from ui import calendar_title, format_date, format_number, weekday_names

format_number(1_287_640)          # 1,287,640   /   1,287,640
format_date(date(2026, 9, 26))    # 2026-09-26  /   09/26/2026
format_date(date(2026, 9, 26), long=True)
                                  # 2026年9月26日 / September 26, 2026
calendar_title(2026, 9)           # 2026年9月  /   September 2026
weekday_names()                   # ('一', …)   /   ('Mon', …)"""

_ICON_USAGE = """import flet as ft
from ui import Button, Icon

Icon(ft.Icons.SEARCH, size=20)
Button("搜索", icon=ft.Icons.SEARCH)
ft.IconButton(icon=ft.CupertinoIcons.SEARCH)"""

_ICON_BROWSER = """BATCH = 96


@ft.component
def IconBrowser() -> ft.Control:
    set_key, set_set_key = ft.use_state("material")
    query, set_query = ft.use_state("")
    category, set_category = ft.use_state("all")

    entries = catalog(set_key)                  # 构建一次，之后走缓存
    hits = search(entries, query, category)     # 只在元组上做字符串过滤

    return Column(controls=[
        Input(hint_text="chat", on_change=...).ui(),
        Grid(min_col_width=94, controls=[tile(hit) for hit in hits[:BATCH]]),
    ])"""

_ICON_VARIANTS = """ft.Icons.HOME           # 填充（默认）
ft.Icons.HOME_OUTLINED  # 描边
ft.Icons.HOME_ROUNDED   # 圆角
ft.Icons.HOME_SHARP     # 锐角"""

_ICON_SEARCH = """from docs.icon_catalog import catalog, search

entries = catalog("material")          # 构建一次，之后由 lru_cache 复用
hits = search(entries, "chat", "communication")
# → CHAT、CHAT_BUBBLE … 都直接来自真实的 ft.Icons 命名空间"""


ARCHITECTURE: Doc = (
    p("arch.intro"),
    h2("arch.layers.title"),
    p("arch.layers.desc"),
    ul(
        "arch.layers.point1",
        "arch.layers.point2",
        "arch.layers.point3",
        "arch.layers.point4",
    ),
    h2("arch.kinds.title"),
    p("arch.kinds.desc"),
    code(_TWO_KINDS),
    note("arch.kinds.note", "arch.kinds.note_title"),
    h2("arch.providers.title"),
    p("arch.providers.desc"),
    code(_PROVIDERS),
    tip("arch.providers.tip", "arch.providers.tip_title"),
    h2("arch.routing.title"),
    p("arch.routing.desc"),
    code(_ROUTING),
    danger("arch.routing.danger", "arch.routing.danger_title"),
    h2("arch.state.title"),
    p("arch.state.desc"),
    code(_STATE),
    h3("arch.state.hooks"),
    ul("arch.state.point1", "arch.state.point2", "arch.state.point3"),
    h2("arch.perf.title"),
    p("arch.perf.desc"),
    ul("arch.perf.point1", "arch.perf.point2", "arch.perf.point3"),
)

COLORS: Doc = (
    p("color.intro"),
    h2("color.layers.title"),
    p("color.layers.desc"),
    ul(
        "color.layers.point1",
        "color.layers.point2",
        "color.layers.point3",
        "color.layers.point4",
        "color.layers.point5",
    ),
    split(
        (
            h2("color.roles.title"),
            p("color.roles.desc"),
            p("color.roles.desc2"),
        ),
        color_role_playground,
    ),
    code(_COLOR_ACCENTS),
    h2("color.semantic.title"),
    p("color.semantic.desc"),
    split((p("color.semantic.desc2"),), semantic_palette),
    split(
        (
            h2("color.states.title"),
            p("color.states.desc"),
        ),
        state_layers,
    ),
    code(_COLOR_STATES),
    split(
        (
            h2("color.data.title"),
            p("color.data.desc"),
            p("color.data.desc2"),
        ),
        data_palette,
    ),
    code(_COLOR_DATA),
    h2("color.palette.title"),
    p("color.palette.desc"),
    custom(flet_palette),
    p("color.palette.desc2"),
    h2("color.roles.index.title"),
    p("color.roles.index.desc"),
    custom(flet_roles),
    h2("color.contrast.title"),
    p("color.contrast.desc"),
    ul(
        "color.contrast.point1",
        "color.contrast.point2",
        "color.contrast.point3",
    ),
    code(_COLOR_CONTRAST),
    tip("color.tip", "color.tip_title"),
)

TYPOGRAPHY: Doc = (
    p("type.intro"),
    split(
        (
            h2("type.scale.title"),
            p("type.scale.desc"),
            p("type.scale.desc2"),
        ),
        type_scale,
    ),
    h2("type.headings.title"),
    p("type.headings.desc"),
    demo(
        heading_specimen,
        title_key="type.headings.live",
        hint_key="type.headings.hint",
        code=_HEADINGS,
    ),
    h2("type.metrics.title"),
    p("type.metrics.desc"),
    ul(
        "type.metrics.point1",
        "type.metrics.point2",
        "type.metrics.point3",
    ),
    code(_TYPE_STYLE),
    split(
        (
            h2("type.fonts.title"),
            p("type.fonts.desc"),
            p("type.fonts.desc2"),
        ),
        font_specimen,
    ),
    code(_FONT_CONFIG),
    split(
        (
            h2("type.rhythm.title"),
            p("type.rhythm.desc"),
        ),
        rhythm_scale,
    ),
    code(_RHYTHM),
    h2("type.components.title"),
    p("type.components.desc"),
    demo(
        text_components,
        title_key="type.components.live",
        hint_key="type.components.hint",
        code=_TEXT_COMPONENTS,
    ),
    warn("type.trap", "type.trap_title"),
    tip("type.tip", "type.tip_title"),
)

ICONS: Doc = (
    p("icon.intro"),
    demo(
        icon_browser,
        title_key="icon.live.title",
        hint_key="icon.live.hint",
        code=_ICON_BROWSER,
    ),
    tip("icon.tip", "icon.tip_title"),
    h2("icon.sets.title"),
    p("icon.sets.desc"),
    code(_ICON_USAGE),
    tip("icon.sets.tip", "icon.sets.tip_title"),
    h2("icon.families.title"),
    split(
        (
            p("icon.families.desc"),
            p("icon.families.desc2"),
        ),
        variant_specimen,
    ),
    code(_ICON_VARIANTS),
    h2("icon.categories.title"),
    p("icon.categories.desc"),
    split((p("icon.categories.desc2"),), category_overview),
    h2("icon.performance.title"),
    p("icon.performance.desc"),
    ul(
        "icon.performance.point1",
        "icon.performance.point2",
        "icon.performance.point3",
    ),
    code(_ICON_SEARCH),
)


THEMING: Doc = (
    p("theme.intro"),
    split(
        (
            h2("theme.live.title"),
            p("theme.live.desc"),
            ul("theme.live.point1", "theme.live.point2"),
        ),
        theme_playground,
    ),
    h2("theme.tokens.title"),
    p("theme.tokens.desc"),
    code(_TOKENS),
    split(
        (
            h3("theme.tokens.scale"),
            p("theme.tokens.scale_desc"),
        ),
        token_scales,
    ),
    h2("theme.semantic.title"),
    p("theme.semantic.desc"),
    split((p("theme.semantic.desc2"),), semantic_palette),
    h2("theme.palette.title"),
    p("theme.palette.desc"),
    code(_PALETTE),
    p("theme.palette.desc2"),
    ul("theme.palette.point1", "theme.palette.point2", "theme.palette.point3"),
    h2("theme.modes.title"),
    p("theme.modes.desc"),
    code(_THEME),
    h2("theme.surfaces.title"),
    p("theme.surfaces.desc"),
    code(_SURFACES),
    p("theme.surfaces.tonal"),
    warn("theme.trap", "theme.trap_title"),
)

I18N: Doc = (
    p("i18n.intro"),
    split(
        (
            h2("i18n.live.title"),
            p("i18n.live.desc"),
            ul("i18n.live.point1", "i18n.live.point2"),
        ),
        locale_playground,
    ),
    h2("i18n.register.title"),
    p("i18n.register.desc"),
    code(_I18N_REGISTER),
    tip("i18n.register.tip", "i18n.register.tip_title"),
    h2("i18n.use.title"),
    p("i18n.use.desc"),
    code(_I18N_USE),
    h2("i18n.format.title"),
    p("i18n.format.desc"),
    code(_I18N_FORMAT),
    note("i18n.format.note", "i18n.format.note_title"),
    h2("i18n.fallback.title"),
    p("i18n.fallback.desc"),
    ul("i18n.fallback.point1", "i18n.fallback.point2", "i18n.fallback.point3"),
)


# ---------------------------------------------------------------------------
# 响应式
# ---------------------------------------------------------------------------
_RESP_GRID = """from ui import Grid

Grid(
    min_col_width=260,        # 一格至少多宽 —— 不是固定宽度
    max_cols=4,               # 再宽的屏也就 4 格
    controls=cards,           # 每个子项自动占一格
)"""

_RESP_HOOK = """from ui import use_responsive

@ft.component
def Shell() -> ft.Control:
    r = use_responsive()                  # 只在**跨档**时重绘
    return Row(controls=[
        None if r.is_compact else sidebar(),   # 窄屏收起侧栏
        content(expand=True),
    ])"""

_RESP_OWN = """# 部件量**自己**的宽度，不看窗口
PageLayout(
    title="用户管理",
    max_content_width="content",       # 宽屏居中限宽，窄屏自动失效
    controls=[table, Grid(min_col_width=240, controls=cards)],
)"""

_RESP_BREAK = """# 断点与 flet.ResponsiveRow 逐项相同（0 / 576 / 768 / 992 / 1200 / 1400）
size_class(700)    # 'compact'   —— 单列
size_class(900)    # 'medium'    —— 两列
size_class(1400)   # 'expanded'  —— 三栏 + 侧栏"""


@ft.component
def responsive_playground() -> ft.Control:
    """实时演示：拖滑块改容器宽度，栅格自己换列（换列在渲染层，Python 不算）。"""
    width, set_width = ft.use_state(720)
    tiles = [
        ft.Container(
            height=64,
            padding=SPACE["3"],
            border_radius=RADIUS["md"],
            bgcolor=overlay(0.05),
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            content=ft.Text(
                f"格 {i}",
                size=FONT_SIZE["body"],
                weight=FONT_WEIGHT["medium"],
            ),
        )
        for i in range(1, 7)
    ]
    return ft.Column(
        spacing=SPACE["3"],
        controls=[
            ft.Row(
                spacing=SPACE["3"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(
                        f"{width} px",
                        size=FONT_SIZE["body"],
                        weight=FONT_WEIGHT["semibold"],
                    ),
                    ft.Text(
                        "拖我改宽度 →",
                        size=FONT_SIZE["small"],
                        color=_MUTED,
                    ),
                ],
            ),
            ft.Slider(
                min=280,
                max=1100,
                value=width,
                label="{value} px",
                on_change=lambda e: set_width(int(float(e.control.value))),
            ),
            # 演示宽度可能拖到 1100：外层给一层横向滚动，窄窗口里宽预览不会
            # 撑出页面，而是像真实窗口一样横向查看。
            ft.Row(
                scroll=ft.ScrollMode.AUTO,
                controls=[
                    ft.Container(
                        width=width,
                        content=Grid(min_col_width=200, max_cols=4, controls=tiles),
                    )
                ],
            ),
        ],
    )


RESPONSIVE: Doc = (
    p("resp.intro"),
    h2("resp.rules.title"),
    p("resp.rules.desc"),
    ul(
        "resp.rules.point1",
        "resp.rules.point2",
        "resp.rules.point3",
        "resp.rules.point4",
    ),
    code(_RESP_BREAK),
    h2("resp.live.title"),
    split(
        (p("resp.live.desc"),),
        responsive_playground,
    ),
    h2("resp.grid.title"),
    p("resp.grid.desc"),
    code(_RESP_GRID),
    tip("resp.grid.tip", "resp.grid.tip_title"),
    h2("resp.hook.title"),
    p("resp.hook.desc"),
    code(_RESP_HOOK),
    warn("resp.hook.warn", "resp.hook.warn_title"),
    h2("resp.own.title"),
    p("resp.own.desc"),
    code(_RESP_OWN),
    note("resp.own.note", "resp.own.note_title"),
    h2("resp.fields.title"),
    p("resp.fields.desc"),
    ul(
        "resp.fields.point1",
        "resp.fields.point2",
        "resp.fields.point3",
        "resp.fields.point4",
        "resp.fields.point5",
    ),
    tip("resp.fields.tip", "resp.fields.tip_title"),
    h2("resp.boot.title"),
    p("resp.boot.desc"),
)

# ---------------------------------------------------------------------------
# 性能
# ---------------------------------------------------------------------------
_HOVER_SLOT = """@ft.component
def tree_row(tree: Tree, row: Row) -> ft.Control:
    hovered, set_hovered = ft.use_state(False)

    def on_enter(_e):
        if not hovered:
            set_hovered(True)

    def on_exit(_e):
        if hovered:
            set_hovered(False)

    return tree._row_control(
        row, hovered=hovered, on_enter=on_enter, on_exit=on_exit
    )
# 悬停状态属于行自己：划过一行只重绘那一行"""

_LAZY_PANEL = """show_panel = self.is_open and not self.disabled
panel = self._build_panel() if show_panel else ft.Container()
# 42 格月历 / 选项列表不参与收起态的每次重绘"""

_LEAN_ROW = """row = ft.Container(
    height=32,
    padding=_row_padding(depth * INDENT),  # 缩进折进内边距，不建占位格
    content=ft.Row(controls=[...]),       # 叶子行不放 18×18 空占位
    on_click=on_pick,                     # Container 自带 on_click / on_hover
    on_hover=on_hover,
)
# 只有需要右键回调（GestureDetector 独有）时才外包一层 GestureDetector"""

_PERF_VERIFY = """python scripts/bench.py --baseline scripts/bench_baseline.json   # 冷启动 / 构建 / 热路径
python scripts/_perf_logic.py                                  # 结构性性能契约
python scripts/check_all.py --stage fast                       # 静态门禁 + 一致性审计"""

PERFORMANCE: Doc = (
    p("perf.intro"),
    h2("perf.cost.title"),
    p("perf.cost.desc"),
    ul(
        "perf.cost.point1",
        "perf.cost.point2",
        "perf.cost.point3",
        "perf.cost.point4",
        "perf.cost.point5",
    ),
    h2("perf.hover.title"),
    p("perf.hover.desc"),
    code(_HOVER_SLOT),
    h2("perf.lazy.title"),
    p("perf.lazy.desc"),
    code(_LAZY_PANEL),
    h2("perf.rows.title"),
    p("perf.rows.desc"),
    code(_LEAN_ROW),
    h2("perf.verify.title"),
    p("perf.verify.desc"),
    code(_PERF_VERIFY, language="bash"),
    tip("perf.verify.tip", "perf.verify.tip_title"),
)
