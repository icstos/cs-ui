"""站点外壳：顶栏、侧边栏、本页目录、页脚与整体布局。

外壳只认 :mod:`docs.site` 的数据与 :mod:`docs.kit` 的视觉件，不认具体页面；
页面通过 :func:`site_layout` 的 ``outlet`` 进来。
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable, Sequence

import flet as ft

from docs import kit
from docs import search as search_api
from docs.content import DOCS
from docs.render import outline
from docs.search import SearchPalette
from docs.site import (
    DOCS_ROOT,
    FLET_VERSION,
    GITHUB_URL,
    LOGO_FILE,
    NAV_GROUPS,
    PACKAGE_VERSION,
    PAGES,
    PYTHON_VERSION,
    PageMeta,
    group_entries,
    page_after,
    page_before,
    page_for_route,
)
from ui import (
    LanguageSwitcher,
    Menu,
    MenuGroup,
    MenuItem,
    use_responsive,
    use_t,
)
from ui.core import catalog
from ui.core import doc as doc_kit
from ui.core.theme import use_theme
from ui.navigation import menu as menu_api

TOPBAR_HEIGHT = 60
SIDEBAR_WIDTH = 252
OUTLINE_WIDTH = 196

_MUTED = kit.MUTED
_BORDER = kit.BORDER

_CRUMB: dict[str, tuple[str, str]] = {
    "start": ("site.crumb.docs", "/docs/quickstart"),
    "guide": ("site.crumb.docs", "/docs/quickstart"),
    "components": ("site.crumb.components", "/components"),
    "project": ("site.crumb.docs", "/docs/quickstart"),
}


# ---------------------------------------------------------------------------
# 本页滚动：目录点击 → 平滑滚到锚点
# ---------------------------------------------------------------------------


class _Scroller:
    """当前文档页的滚动容器。

    目录与正文是两棵独立的控件树，靠模块级引用连接，比在控件树里逐层找
    scrollable 祖先更稳也更快。
    """

    control: ft.Column | None = None

    @classmethod
    def register(cls, control: ft.Column) -> None:
        cls.control = control

    @classmethod
    async def jump(cls, anchor: str) -> None:
        if cls.control is not None:
            await cls.control.scroll_to(scroll_key=anchor, duration=280)


def register_scroller(control: ft.Column) -> None:
    """由文档页在渲染时登记滚动容器。"""
    _Scroller.register(control)


async def _scroll_to_anchor(anchor: str) -> None:
    """指南标题结果跨页跳转后滚动到锚点（等路由页挂载滚动容器）。"""
    await asyncio.sleep(0.05)
    await _Scroller.jump(anchor)


# ---------------------------------------------------------------------------
# 顶栏
# ---------------------------------------------------------------------------


@ft.component
def _nav_item(label: str, route: str, *, active: bool) -> ft.Control:
    page = ft.context.page
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=11, vertical=5),
        border_radius=8,
        bgcolor=kit.RAISED if active else None,
        on_click=lambda _e: page.navigate(route),
        ink=True,
        content=ft.Text(
            label,
            size=13,
            weight=ft.FontWeight.W_600 if active else ft.FontWeight.W_400,
            color=ft.Colors.ON_SURFACE if active else _MUTED,
        ),
    )


@ft.component
def _search_trigger(
    *, on_click: Callable[[ft.ControlEvent], None], compact: bool = False
) -> ft.Control:
    """搜索入口。宽屏是一个"假输入框"，窄屏退成一个图标。

    206px 的假输入框在 640 的窗口里会把语言、主题、源码三个按钮一路挤出屏幕 ——
    顶栏宁可少一个视觉锚点，也不能有按不到的按钮。控件用 ``use_memo`` 钉住：
    每次父级重绘若换成新实例，关闭面板后拿到的焦点目标就不是页面上的那个按钮。
    """
    tr = use_t()

    def build() -> ft.Control:
        if compact:
            return ft.IconButton(
                icon=ft.Icons.SEARCH,
                icon_color=_MUTED,
                icon_size=19,
                tooltip=tr("site.search.placeholder"),
                on_click=on_click,
            )
        return ft.TextButton(
            width=206,
            height=32,
            tooltip=tr("site.search.tooltip"),
            on_click=on_click,
            style=ft.ButtonStyle(
                bgcolor=kit.RAISED,
                side=ft.BorderSide(1, _BORDER),
                shape=ft.RoundedRectangleBorder(radius=9),
                padding=ft.Padding.symmetric(horizontal=9),
                alignment=ft.Alignment.CENTER_LEFT,
            ),
            content=ft.Row(
                spacing=7,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.SEARCH, size=15, color=_MUTED),
                    ft.Text(tr("site.search.placeholder"), size=12, color=_MUTED),
                    ft.Container(expand=True),
                    kit.kbd("Ctrl K"),
                ],
            ),
        )

    control = ft.use_memo(build, [compact, tr.locale])
    # 关闭面板后焦点要回到这里：登记的是可聚焦的真实按钮（TextButton / IconButton）。
    search_api.bind_trigger(control)
    return control


@ft.component
def _theme_button() -> ft.Control:
    theme = use_theme()
    tr = use_t()
    dark = theme.is_dark
    return ft.IconButton(
        icon=ft.Icons.LIGHT_MODE_OUTLINED if dark else ft.Icons.DARK_MODE_OUTLINED,
        icon_color=_MUTED,
        icon_size=19,
        tooltip=tr("site.theme.to_light") if dark else tr("site.theme.to_dark"),
        on_click=lambda _e: theme.toggle_mode(),
    )


@ft.component
def _github_link() -> ft.Control:
    """顶栏源码入口：Material 图标集没有品牌图标，改用描边胶囊 + 代码图标。"""
    tr = use_t()
    return ft.Container(
        height=30,
        padding=ft.Padding.symmetric(horizontal=10),
        border_radius=8,
        border=ft.Border.all(1, _BORDER),
        ink=True,
        tooltip=tr("site.github"),
        action=ft.OpenUrl(GITHUB_URL, target=ft.UrlTarget.BLANK),
        content=ft.Row(
            spacing=6,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(ft.Icons.CODE, size=15, color=_MUTED),
                ft.Text(
                    "GitHub",
                    size=12.5,
                    weight=ft.FontWeight.W_600,
                    color=_MUTED,
                ),
            ],
        ),
    )


@ft.component
def top_bar(
    *, on_search: Callable[[ft.ControlEvent], None], on_nav: Callable[[ft.ControlEvent], None] | None = None
) -> ft.Control:
    tr = use_t()
    location = ft.use_route_location()
    page = ft.context.page
    compact = use_responsive().is_compact

    brand = ft.Container(
        on_click=lambda _e: page.navigate("/"),
        ink=True,
        border_radius=8,
        padding=ft.Padding.symmetric(horizontal=4, vertical=4),
        content=ft.Row(
            spacing=9,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Image(
                    src=str(LOGO_FILE), width=24, height=24, fit=ft.BoxFit.CONTAIN
                ),
                ft.Text("cs-ui", size=15.5, weight=ft.FontWeight.W_800),
                *(
                    []
                    if compact
                    else [
                        ft.Container(
                            padding=ft.Padding.symmetric(horizontal=7, vertical=1),
                            border_radius=999,
                            border=ft.Border.all(1, _BORDER),
                            content=ft.Text(
                                f"v{PACKAGE_VERSION}",
                                size=10,
                                color=_MUTED,
                                weight=ft.FontWeight.W_600,
                            ),
                        )
                    ]
                ),
            ],
        ),
    )

    return ft.Container(
        height=TOPBAR_HEIGHT,
        padding=ft.Padding.symmetric(horizontal=12 if compact else 18),
        bgcolor=ft.Colors.SURFACE,
        border=ft.Border(bottom=ft.BorderSide(1, _BORDER)),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Row(
                    spacing=6 if compact else 22,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        *(
                            []
                            if on_nav is None
                            else [
                                ft.IconButton(
                                    icon=ft.Icons.MENU,
                                    icon_size=20,
                                    tooltip=tr("site.nav.open"),
                                    on_click=lambda _e: on_nav(),
                                )
                            ]
                        ),
                        brand,
                        *(
                            []
                            if compact
                            else [
                                ft.Row(
                                    spacing=2,
                                    controls=[
                                        _nav_item(
                                            tr("site.tab.docs"),
                                            "/docs/quickstart",
                                            active=location.startswith("/docs"),
                                        ),
                                        _nav_item(
                                            tr("site.tab.components"),
                                            "/components",
                                            active=location.startswith("/components"),
                                        ),
                                        _nav_item(
                                            tr("site.tab.about"),
                                            "/about",
                                            active=location.startswith("/about"),
                                        ),
                                    ],
                                )
                            ]
                        ),
                    ],
                ),
                ft.Row(
                    spacing=2,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        _search_trigger(on_click=on_search, compact=compact),
                        ft.Container(width=0 if compact else 4),
                        LanguageSwitcher(compact=True),
                        _theme_button(),
                        *([] if compact else [_github_link()]),
                    ],
                ),
            ],
        ),
    )


# ---------------------------------------------------------------------------
# 侧边栏
# ---------------------------------------------------------------------------


def _menu_key(meta: PageMeta) -> str:
    """菜单里的键。

    分类页与"分类父项"必须分开：父项只负责展开，选中态要落在可点的那一行
    （``Menu.norm_selected`` 会把指向父项的键判为无效）。
    """
    return f"cat_{meta.key}" if meta.kind == "category" else meta.key


def _menu_state(location: str) -> tuple[str, tuple[str, ...]]:
    """当前路由 → ``(选中键, 展开键)``。"""
    meta = page_for_route(location)
    if meta is None or meta.kind != "component" and meta.kind != "category":
        return (_menu_key(meta) if meta else "", ())
    if meta.kind == "category":
        return (f"cat_{meta.key}", (f"grp_{meta.key}",))
    return (meta.key, (f"grp_{meta.parent}",))


def _menu_items(tr: Callable[..., str]) -> list[MenuItem | MenuGroup]:
    """把 :mod:`docs.site` 的数据摊成两级菜单。

    组件这一组是**两级**的：一级是分类（可展开、配图标），二级是具体组件
    （只有文字，靠缩进表达层级）。分类下第一项固定是「总览」，这样
    ``/components/form`` 这种分类页在菜单里也有落点，不会出现"当前页没高亮"。
    """
    items: list = []
    for group in NAV_GROUPS:
        if group.key != "components":
            items.append(
                MenuGroup(
                    tr(group.label_key),
                    [
                        MenuItem(
                            page.key,
                            page.title(tr),
                            icon=page.icon,
                            data=page.route,
                        )
                        for page in group.items
                    ],
                )
            )
            continue

        entries: list = [
            MenuItem(
                "components",
                tr("nav.components.title"),
                icon=ft.Icons.VIEW_QUILT_OUTLINED,
                data="/components",
            )
        ]
        for category in catalog.GROUPS:
            entries.append(
                MenuItem(
                    f"grp_{category.key}",
                    tr(f"nav.{category.key}.title"),
                    icon=category.icon,
                    children=[
                        MenuItem(
                            f"cat_{category.key}",
                            tr("site.overview"),
                            data=f"/components/{category.key}",
                        ),
                        # 走 group_entries，二级菜单与分类页、上一页/下一页同一顺序
                        # （英文名首字母），不直接照抄 catalog 的学习顺序。
                        *[
                            MenuItem(page.key, page.name, data=page.route)
                            for page in group_entries(category.key)
                        ],
                    ],
                )
            )
        items.append(MenuGroup(tr(group.label_key), entries))
    return items


@ft.component
def sidebar() -> ft.Control:
    """两级菜单：分类可展开，组件是叶子。

    菜单实例按 ``(路由, 语言)`` 缓存：换页时重建，选中态与展开态就永远是
    "当前这一页"的正确状态 —— 不用把 ``Menu`` 的可变字段跟路由对着同步
    （那种写法一旦漏一次，就会出现"高亮在上一页"）。
    """
    tr = use_t()
    location = ft.use_route_location()
    page = ft.context.page
    selected, expanded = _menu_state(location)

    menu = ft.use_memo(
        lambda: Menu(
            items=_menu_items(tr),
            selected_key=selected,
            expanded_keys=expanded,
            size="small",
            width=SIDEBAR_WIDTH - 24,
            on_select=lambda item: page.navigate(item.data),
        ),
        [location, tr.locale],
    )

    footer = ft.Container(
        margin=ft.Margin.only(top=14),
        padding=ft.Padding.symmetric(horizontal=11, vertical=10),
        border_radius=10,
        bgcolor=kit.RAISED,
        border=ft.Border.all(1, _BORDER),
        content=ft.Column(
            spacing=2,
            controls=[
                ft.Text(
                    tr(
                        "site.sidebar.runtime",
                        flet=FLET_VERSION,
                        python=PYTHON_VERSION,
                    ),
                    size=10.5,
                    color=_MUTED,
                ),
                ft.Text(tr("site.sidebar.license"), size=10.5, color=_MUTED),
            ],
        ),
    )

    # 菜单比侧栏高时要滚动；末尾垫一块空白，最后一行不至于贴着页脚。
    menu_scroll = ft.Column(
        expand=True,
        spacing=0,
        scroll=ft.ScrollMode.AUTO,
        controls=[menu.ui(), ft.Container(height=8)],
    )

    def _reveal_current() -> None:
        """把当前页那一行滚进视野。

        组件排在分类末尾时（``布局 › Table``、``表单 › SearchBar``）那一行本来
        落在可视区外，读者只能看到一条被裁掉的边 —— 高亮存在，但"我在哪"传达
        不到。这里在进入页面后滚一次。

        ``scroll_to`` 要等客户端把这一帧画完才认得出 key，所以前几帧重试；
        已经滚到位时再滚一次是无操作，不会抖。用 ``duration=0`` 直接跳，
        读者翻页时不该看见侧栏在滑。
        """

        async def jump() -> None:
            for delay in (0.0, 0.05, 0.15, 0.35):
                await asyncio.sleep(delay)
                # 首帧客户端还没布局完，认不出 key 是正常现象 —— 下一轮再试。
                with contextlib.suppress(Exception):
                    await menu_scroll.scroll_to(
                        scroll_key=menu_api.scroll_key(selected), duration=0
                    )

        ft.context.page.run_task(jump)

    ft.use_effect(_reveal_current, [location])

    return ft.Container(
        width=SIDEBAR_WIDTH,
        bgcolor=ft.Colors.SURFACE,
        border=ft.Border(right=ft.BorderSide(1, _BORDER)),
        padding=ft.Padding.only(left=12, right=12, top=6, bottom=12),
        content=ft.Column(
            expand=True,
            spacing=0,
            controls=[menu_scroll, footer],
        ),
    )


# ---------------------------------------------------------------------------
# 本页目录
# ---------------------------------------------------------------------------


@ft.component
def outline_rail(page_key: str) -> ft.Control:
    """本页目录。

    普通页从内容块的标题生成（文案是语言包键，这里翻译）；组件页从
    :func:`ui.core.doc.outline` 取（文案本来就是中文的人读文本）。
    两条来源在这里合流，外面只传一个页面 key。
    """
    tr = use_t()
    page = ft.context.page
    meta = PAGES[page_key]

    if meta.is_component:
        spec = catalog.load(page_key)
        headings = list(doc_kit.outline(spec))
        edit_url = f"{GITHUB_URL}/blob/main/{spec.source}"
    else:
        headings = [
            (head.anchor, tr(head.key)) for head in outline(DOCS.get(page_key, ()))
        ]
        edit_url = f"{GITHUB_URL}/blob/main/{DOCS_ROOT.name}"

    def jump(anchor: str) -> Callable[[ft.Event[ft.Container]], object]:
        async def handler(_: ft.Event[ft.Container]) -> None:
            await _Scroller.jump(anchor)

        return handler

    return ft.Container(
        width=OUTLINE_WIDTH,
        padding=ft.Padding.only(left=6, right=16, top=26, bottom=16),
        content=ft.Column(
            expand=True,
            spacing=2,
            scroll=ft.ScrollMode.AUTO,
            controls=[
                ft.Container(
                    padding=ft.Padding.only(left=9, bottom=6),
                    content=ft.Text(
                        tr("site.on_this_page").upper(),
                        size=10,
                        color=_MUTED,
                        weight=ft.FontWeight.W_700,
                        style=ft.TextStyle(letter_spacing=1.1),
                    ),
                ),
                *[
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=9, vertical=5),
                        border_radius=7,
                        on_click=jump(anchor),
                        ink=True,
                        content=ft.Text(
                            label,
                            size=12,
                            color=_MUTED,
                            max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                    )
                    for anchor, label in headings
                ],
                ft.Container(
                    margin=ft.Margin.only(top=14, left=9),
                    on_click=lambda _e: page.launch_url(edit_url),
                    content=ft.Text(tr("site.edit_page"), size=11.5, color=_MUTED),
                ),
            ],
        ),
    )


# ---------------------------------------------------------------------------
# 页头 / 上下页 / 页脚
# ---------------------------------------------------------------------------


@ft.component
def page_header(
    meta: PageMeta,
    *,
    badges: Sequence[ft.Control] = (),
    trail: Sequence[tuple[str, str]] = (),
    desc: str | None = None,
) -> ft.Control:
    """页头：面包屑 + 标题 + 摘要 + 徽标。

    Args:
        badges: 标题下方的徽标（数量、版本、标签）。
        trail: 面包屑中间层 ``[(文案, 路由), ...]`` —— 组件页用它插一级分类。
        desc: 覆盖摘要。组件页的摘要来自实现文件里的 ``SPEC.summary``，
            不是语言包（组件说明先只写中文）。
    """
    tr = use_t()
    page = ft.context.page
    responsive = use_responsive()
    # 窄屏把 32 的标题收到 26：32px 在 360 宽的窗口里一行只放得下五六个字，
    # 标题会折成两三行、把正文挤到首屏之外。
    title_size = (
        32
        if responsive.is_expanded
        else (30 if responsive.size_class == "medium" else 26)
    )
    crumb_key, crumb_route = _CRUMB[meta.group]
    title = meta.title(tr)
    subtitle = desc if desc is not None else meta.desc(tr)

    crumbs: list[ft.Control] = [
        ft.Container(
            on_click=lambda _e: page.navigate(crumb_route),
            content=ft.Text(tr(crumb_key), size=11.5, color=_MUTED),
        )
    ]
    for label, route in trail:
        crumbs.append(ft.Icon(ft.Icons.CHEVRON_RIGHT, size=12, color=_MUTED))
        crumbs.append(
            ft.Container(
                on_click=(lambda _e, _r=route: page.navigate(_r)) if route else None,
                content=ft.Text(
                    label,
                    size=11.5,
                    color=_MUTED if route else ft.Colors.ON_SURFACE,
                ),
            )
        )
    crumbs.append(ft.Icon(ft.Icons.CHEVRON_RIGHT, size=12, color=_MUTED))
    crumbs.append(ft.Text(title, size=11.5, color=ft.Colors.ON_SURFACE))

    return ft.Column(
        spacing=12,
        controls=[
            ft.Row(
                spacing=5,
                wrap=True,
                run_spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=crumbs,
            ),
            ft.Text(
                title,
                size=title_size,
                weight=ft.FontWeight.W_800,
                style=ft.TextStyle(
                    letter_spacing=-0.6 if title_size >= 30 else -0.3,
                    height=1.2,
                ),
            ),
            ft.Container(
                padding=ft.Padding.only(right=0 if responsive.is_compact else 24),
                content=ft.Text(
                    subtitle,
                    size=14 if responsive.is_compact else 15,
                    color=_MUTED,
                    style=ft.TextStyle(height=1.75),
                ),
            ),
            *([ft.Row(spacing=8, wrap=True, controls=list(badges))] if badges else []),
        ],
    )


@ft.component
def _step_card(meta: PageMeta, *, forward: bool) -> ft.Control:
    tr = use_t()
    page = ft.context.page
    edge = ft.CrossAxisAlignment.END if forward else ft.CrossAxisAlignment.START
    arrow = ft.Icon(
        ft.Icons.ARROW_FORWARD if forward else ft.Icons.ARROW_BACK,
        size=13,
        color=_MUTED,
    )
    return kit.hover_card(
        on_click=lambda _e: page.navigate(meta.route),
        padding=14,
        content=ft.Column(
            spacing=4,
            horizontal_alignment=edge,
            controls=[
                ft.Row(
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        *([] if forward else [arrow]),
                        ft.Text(
                            tr("site.next") if forward else tr("site.prev"),
                            size=10.5,
                            color=_MUTED,
                            weight=ft.FontWeight.W_600,
                        ),
                        *([arrow] if forward else []),
                    ],
                ),
                ft.Text(
                    meta.title(tr),
                    size=13.5,
                    weight=ft.FontWeight.W_600,
                    color=ft.Colors.PRIMARY,
                    text_align=ft.TextAlign.END if forward else ft.TextAlign.START,
                ),
            ],
        ),
    )


@ft.component
def step_nav(meta: PageMeta) -> ft.Control:
    """上一页 / 下一页。窄屏竖着放：两栏各占一半时，"上一页"的标题会被压成
    两三个字一行，反而不如各占一行好点。"""
    previous = page_before(meta.route)
    following = page_after(meta.route)
    prev_card = _step_card(previous, forward=False) if previous else None
    next_card = _step_card(following, forward=True) if following else None
    if use_responsive().is_compact:
        return ft.Column(
            spacing=10, controls=[c for c in (prev_card, next_card) if c is not None]
        )
    return ft.Row(
        spacing=12,
        controls=[
            ft.Container(expand=True, content=prev_card),
            ft.Container(expand=True, content=next_card),
        ],
    )


@ft.component
def site_footer() -> ft.Control:
    tr = use_t()
    page = ft.context.page
    link = ft.TextStyle(size=12, color=_MUTED)

    def _link(label: str, url: str) -> ft.Control:
        return ft.Container(
            ink=True,
            border_radius=4,
            on_click=lambda _e: page.launch_url(url),
            content=ft.Text(label, style=link),
        )

    return ft.Container(
        margin=ft.Margin.only(top=6),
        padding=ft.Padding.only(top=20),
        border=ft.Border(top=ft.BorderSide(1, _BORDER)),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
            run_spacing=10,
            controls=[
                ft.Column(
                    spacing=3,
                    controls=[
                        ft.Text("cs-ui", size=12.5, weight=ft.FontWeight.W_700),
                        ft.Text(tr("site.footer.tagline"), size=11.5, color=_MUTED),
                    ],
                ),
                ft.Row(
                    spacing=16,
                    controls=[
                        ft.Text(
                            tr("site.footer.license", version=PACKAGE_VERSION),
                            style=link,
                        ),
                        _link("GitHub", GITHUB_URL),
                        _link("Flet", "https://flet.dev"),
                    ],
                ),
            ],
        ),
    )


# ---------------------------------------------------------------------------
# 整体布局
# ---------------------------------------------------------------------------


@ft.component
def nav_drawer(*, on_close: Callable[[], None]) -> ft.Control:
    """窄屏导航抽屉：遮罩 + 从左侧贴边的侧栏。

    和命令面板同一套浮层写法（Stack + 遮罩），不在事件回调里手动建控件树 ——
    ``@ft.component`` 必须在渲染上下文里求值，从 ``on_click`` 直接调用
    ``sidebar()`` 会抛 "No current renderer is set"；放进组件树后，换页 /
    换语言时抽屉里的菜单也会跟着重绘。
    """
    return ft.Stack(
        expand=True,
        controls=[
            ft.Container(
                left=0,
                top=0,
                right=0,
                bottom=0,
                bgcolor=ft.Colors.with_opacity(0.42, ft.Colors.BLACK),
                on_click=lambda _e: on_close(),
            ),
            ft.Container(
                left=0,
                top=0,
                bottom=0,
                width=SIDEBAR_WIDTH,
                shadow=ft.BoxShadow(
                    blur_radius=28,
                    spread_radius=-6,
                    color=ft.Colors.with_opacity(0.28, ft.Colors.BLACK),
                    offset=ft.Offset(8, 0),
                ),
                clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                content=sidebar(),
            ),
        ],
    )




@ft.component
def site_layout() -> ft.Control:
    """顶栏 + （侧边栏 | 正文 | 本页目录），外加命令面板浮层。

    窄窗口（compact）下侧栏与本页目录都收起来：侧栏改走顶栏的抽屉按钮，
    正文独占整幅宽度 —— 三栏挤在 700px 里，正文只剩一半，读起来比翻菜单更累。
    """
    outlet = ft.use_route_outlet()
    location = ft.use_route_location()
    page = ft.context.page
    open_search, set_open_search = ft.use_state(False)
    open_nav, set_open_nav = ft.use_state(False)
    responsive = use_responsive()
    compact = responsive.is_compact

    search_api.bind(lambda: set_open_search(True))
    search_api.bind_anchor_jump(
        lambda anchor: page.run_task(_scroll_to_anchor, anchor)
    )
    ft.use_effect(lambda: search_api.flush_pending_anchor(location), [location])

    def _close_search() -> None:
        set_open_search(False)
        search_api.restore_trigger_focus(page)

    def _on_page_key(event: ft.KeyboardEvent) -> None:
        search_api.handle_page_key(event, on_open=lambda: set_open_search(True))

    ft.use_effect(
        lambda: search_api.install_page_key_handler(page, _on_page_key), []
    )

    def _close_nav() -> None:
        set_open_nav(False)

    # 换页（点抽屉里的菜单）或窗口变宽后抽屉自动收起：抽屉只在 compact 档
    # 存在，留在状态里再变宽会让"打开着"的旧状态在下次变窄时突然弹出来。
    ft.use_effect(lambda: set_open_nav(False), [location, compact])

    meta = page_for_route(location)
    is_home = meta is None or meta.key == "home"
    # 组件页永远有目录（定义 / 构成 / 何时使用 / 示例 / API）；普通页只有标题
    # 才生成目录，没有就不占右边那一栏 —— 空栏比没有更让人分心。
    has_outline = (
        meta is not None
        and not is_home
        and (meta.is_component or bool(outline_of(meta.key)))
    )

    body = ft.Row(
        expand=True,
        spacing=0,
        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[
            *([] if is_home or compact else [sidebar()]),
            ft.Container(expand=True, bgcolor=kit.PAGE_BG, content=outlet),
            *(
                # 本页目录只在真正宽的时候占一栏：medium（768–1199）里侧栏 252 +
                # 目录 196 之后，正文只剩 450 —— 一行二十来字，比没有目录更难读。
                [outline_rail(meta.key)]
                if has_outline and meta is not None and responsive.is_expanded
                else []
            ),
        ],
    )

    shell = ft.Container(
        expand=True,
        bgcolor=kit.PAGE_BG,
        content=ft.Column(
            expand=True,
            spacing=0,
            controls=[
                top_bar(
                    on_search=lambda _e: set_open_search(True),
                    on_nav=None if (is_home or not compact) else lambda: set_open_nav(True),
                ),
                body,
            ],
        ),
    )

    layers: list[ft.Control] = [shell]
    if compact and open_nav and not is_home:
        layers.append(nav_drawer(on_close=_close_nav))
    if open_search:
        layers.append(SearchPalette(on_close=_close_search))
    if len(layers) == 1:
        return shell
    return ft.Stack(expand=True, controls=layers)


def outline_of(key: str) -> tuple[tuple[str, str], ...]:
    """按页面 key 取 ``(锚点, 文案键)``。内容层是纯数据，所以能静态算出来。"""
    from docs.content import DOCS

    return tuple(
        (heading.anchor, heading.key) for heading in outline(DOCS.get(key, ()))
    )


__all__ = [
    "OUTLINE_WIDTH",
    "SIDEBAR_WIDTH",
    "TOPBAR_HEIGHT",
    "nav_drawer",
    "outline_of",
    "outline_rail",
    "page_header",
    "register_scroller",
    "sidebar",
    "site_footer",
    "site_layout",
    "step_nav",
    "top_bar",
]
