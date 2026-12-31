"""应用入口：把主题、响应式、路由三件「页面级、只做一次」的事合成一个对象。

``App.run()`` 就是 ``ft.run(lambda page: page.render(self._app))`` —— 唯一的要求是
根视图走 ``page.render`` + ``Router(manage_views=False)``（见 :mod:`ui.core.float_layer`：
视图栈会盖住 ``page.overlay``，浮层面板全部失灵）。

启动期异常不静默失败：首次渲染抛出的异常会被记录到日志、在页面上渲染错误控件
（摘要 + 可滚动 traceback），应用退出后 ``App.run()`` 以 ``SystemExit(1)``
结束进程；``ft.run`` 自身在启动前抛出的异常则原样向上抛，不再被吞掉。
"""

from __future__ import annotations

import contextlib
import importlib
import sys
import traceback
from collections.abc import Sequence
from importlib.util import module_from_spec, spec_from_file_location
from inspect import getmembers
from pathlib import Path
from types import ModuleType

import flet as ft

from ui.core import fonts
from ui.core.config import logger
from ui.core.constants import StyleType
from ui.core.i18n import t, use_t
from ui.core.responsive import apply_responsive
from ui.core.session import provide_session, session_for
from ui.core.theme import apply_theme
from ui.core.tokens import (
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    elevation,
)
from ui.input.button import Button


@ft.component
def Home() -> ft.Control:
    return ft.Column(
        controls=[
            Button(
                "About",
                plain=True,
                on_click=lambda _: ft.context.page.navigate("/about"),
            ),
            ft.Text("Welcome home", size=FONT_SIZE["headline_lg"]),
        ]
    )


@ft.component
def About() -> ft.Control:
    return ft.Column(
        controls=[
            Button(
                "home",
                plain=True,
                on_click=lambda _: ft.context.page.navigate("/"),
            ),
            ft.Text("About us", size=24),
        ]
    )


@ft.component
def Contact() -> ft.Control:
    return ft.Column(controls=[ft.Text("Contact page", size=24)])


@ft.component
def Template() -> ft.Control:
    outlet = ft.use_route_outlet()

    # 注意：这里返回普通控件而不是 ft.View。根视图模式（page.render +
    # Router(manage_views=False)）下，View 被当成普通控件渲染会让整页变灰块
    # （Flutter 抛 Bad state: No element）。而这正是为了让页面浮层
    # （page.overlay / show_dialog）可用的唯一路径，详见 ui.core.float_layer。
    return ft.Container(content=outlet, expand=True, padding=20)


@ft.component
def NotFoundView() -> ft.Control:
    tr = use_t()  # 订阅本页语言：用户切语言时这一页也要跟着变
    return ft.Container(
        content=ft.Column(
            controls=[
                ft.Text("404", size=90),
                ft.Text(tr("ui.app.not_found")),
                Button(
                    tr("ui.app.back_home"),
                    style_type=StyleType.PRIMARY,
                    width=200,
                    on_click=lambda _: ft.context.page.navigate("/"),
                ),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=ft.Colors.SURFACE_CONTAINER,
        padding=20,
        border_radius=RADIUS["lg"],
    )


# ---------------------------------------------------------------------------
# 启动失败错误页（异常时替换整页，保证用户看得见、程序不假装成功）
# ---------------------------------------------------------------------------
def _error_text(error: BaseException) -> tuple[str, str]:
    """把异常整理成 ``(单行摘要, 完整 traceback)``，供错误控件展示。"""
    summary = f"{type(error).__name__}: {error}"
    trace = "".join(
        traceback.format_exception(type(error), error, error.__traceback__)
    ).strip()
    return summary, trace


def _routes_of(module: ModuleType) -> list[ft.Route]:
    """返回模块顶层声明的全部 ``ft.Route`` 实例（按成员名排序）。"""
    return [obj for _, obj in getmembers(module) if isinstance(obj, ft.Route)]


def _error_view(error: BaseException) -> ft.Control:
    """启动渲染失败时展示的错误控件：错误摘要、说明与可滚动的 traceback。

    不依赖主题会话 / 语言 hook（失败可能就出在主题或路由初始化上）：
    只用设计令牌与 Flutter 能解析的语义色角色，保证错误页本身不会再抛。
    """
    summary, trace = _error_text(error)
    return ft.Container(
        expand=True,
        alignment=ft.Alignment.CENTER,
        padding=ft.Padding.all(SPACE["6"]),
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        content=ft.Container(
            width=760,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOWEST,
            border=ft.Border.all(1, ft.Colors.ERROR),
            border_radius=ft.BorderRadius.all(RADIUS["lg"]),
            padding=ft.Padding.all(SPACE["6"]),
            shadow=elevation(3),
            content=ft.Column(
                tight=True,
                spacing=SPACE["3"],
                horizontal_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Row(
                        spacing=SPACE["3"],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=36,
                                height=36,
                                alignment=ft.Alignment.CENTER,
                                border_radius=ft.BorderRadius.all(RADIUS["sm"]),
                                bgcolor=ft.Colors.with_opacity(0.12, ft.Colors.ERROR),
                                content=ft.Icon(
                                    ft.Icons.ERROR_OUTLINE_ROUNDED,
                                    size=ICON_SIZE["lg"],
                                    color=ft.Colors.ERROR,
                                ),
                            ),
                            ft.Column(
                                tight=True,
                                spacing=2,
                                controls=[
                                    ft.Text(
                                        t("ui.app.error_title"),
                                        size=FONT_SIZE["title"],
                                        weight=FONT_WEIGHT["semibold"],
                                        color=ft.Colors.ON_SURFACE,
                                    ),
                                    ft.Text(
                                        summary,
                                        size=FONT_SIZE["body"],
                                        color=ft.Colors.ERROR,
                                        selectable=True,
                                        max_lines=3,
                                        overflow=ft.TextOverflow.ELLIPSIS,
                                    ),
                                ],
                            ),
                        ],
                    ),
                    ft.Text(
                        t("ui.app.error_hint"),
                        size=FONT_SIZE["small"],
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                    ft.Container(
                        width=712,
                        height=340,
                        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                        border_radius=ft.BorderRadius.all(RADIUS["md"]),
                        padding=ft.Padding.all(SPACE["3"]),
                        clip_behavior=ft.ClipBehavior.HARD_EDGE,
                        content=ft.Column(
                            scroll=ft.ScrollMode.AUTO,
                            spacing=0,
                            controls=[
                                ft.Text(
                                    trace,
                                    size=FONT_SIZE["small"],
                                    color=ft.Colors.ON_SURFACE_VARIANT,
                                    selectable=True,
                                ),
                            ],
                        ),
                    ),
                ],
            ),
        ),
    )


class App:
    """应用骨架：起页面、铺主题、挂路由。

    ``host`` / ``port`` / ``view`` / ``assets_dir`` / ``upload_dir`` /
    ``web_renderer`` / ``route_url_strategy`` / ``no_cdn`` / ``export_asgi_app``
    原样透传给 ``ft.run``。

    Args:
        name: 窗口标题，同时作为 ``ft.run(name=...)`` 的值。
        with_auto_routing: 是否扫描 ``views/`` 目录自动收集 ``ft.Route``。
    """

    def __init__(
        self,
        name: str = "CS-UI App",
        host: None | str = None,
        port: int = 0,
        view: None | ft.AppView = ft.AppView.FLET_APP,
        assets_dir: None | str = "assets",
        upload_dir: None | str = None,
        web_renderer: ft.WebRenderer = ft.WebRenderer.AUTO,
        route_url_strategy: ft.RouteUrlStrategy = ft.RouteUrlStrategy.PATH,
        no_cdn: None | bool = False,
        export_asgi_app: None | bool = False,
        with_auto_routing: bool = True,
    ) -> None:
        self.name = name
        self.host = host
        self.port = port
        self.view = view
        self.assets_dir = assets_dir
        self.upload_dir = upload_dir
        self.web_renderer = web_renderer
        self.route_url_strategy = route_url_strategy
        self.no_cdn = no_cdn
        self.export_asgi_app = export_asgi_app

        self.with_auto_routing = with_auto_routing
        self.route = ft.Route(component=Template, outlet=True, children=[])

    @ft.component
    def _app(self) -> ft.Control:
        page = ft.context.page
        page.title = self.name
        # 根节点绑定页面 ↔ 会话：主题 / 语言 / 响应式 / 减弱动效都按页隔离。
        session = session_for(page)
        # 主题的事实源是会话里的 ThemeState。apply_theme 同时写下明暗两套 ——
        # 只写 page.theme 的话深色模式没有为深色准备的那棵树。
        apply_theme(page, session.theme)
        # 响应式与主题同一个位置：都是"页面级、框架级、只做一次"的事。
        # 宽度只在**跨档**时触发重绘，拖动窗口不会变成幻灯片。
        apply_responsive(page)
        if self.with_auto_routing:
            self.auto_routing()
        # manage_views=False + page.render（根视图）：视图栈会盖住页面浮层，
        # MultiSelect 这类需要悬挂面板的组件会失效。相应地，页面组件必须返回
        # 普通控件而不是 ft.View。把本页会话推进渲染上下文，子树里的
        # use_theme() / use_i18n() / use_responsive() 只看到本页状态。
        return provide_session(
            session,
            lambda: ft.Router([self.route], not_found=NotFoundView, manage_views=False),
        )

    def add_route(self, route: ft.Route | list[ft.Route]) -> None:
        if isinstance(route, ft.Route):
            route = [route]
        if self.route.children is None:
            logger.error("route.children is None")
            return
        self.route.children.extend(route)

    def auto_routing(
        self,
        file_dir: str | Path | None = None,
        *,
        base_dir: str | Path | None = None,
        modules: Sequence[str] | None = None,
    ) -> None:
        """扫描 ``file_dir`` 目录或导入 ``modules``，收集其中的 ``ft.Route`` 实例。

        相对路径的 ``file_dir`` 以 ``base_dir`` 为基准，而不是进程当前工作目录；
        ``base_dir`` 缺省取入口脚本所在目录（``Path(sys.argv[0]).resolve().parent``），
        避免从其它目录启动时找不到 ``views/``。

        Args:
            file_dir: 路由文件目录，缺省为 ``"views"``；相对路径按 ``base_dir`` 解析。
            base_dir: 相对 ``file_dir`` 的基准目录；缺省为入口脚本所在目录。
            modules: 直接给出的模块名列表；提供时只导入这些模块，不扫描磁盘。

        Raises:
            FileNotFoundError: 磁盘扫描模式下 ``file_dir`` 指向的目录不存在。
        """
        routes: list[ft.Route] = []
        if modules is not None:
            for name in modules:
                routes.extend(_routes_of(importlib.import_module(name)))
            if not routes:
                logger.warning(
                    "No ft.Route found in modules: %s",
                    ", ".join(modules) or "(empty)",
                )
            self.add_route(routes)
            return

        raw_dir = Path(file_dir) if file_dir is not None else Path("views")
        if raw_dir.is_absolute():
            directory = raw_dir.resolve()
        else:
            root = (
                Path(base_dir).resolve()
                if base_dir is not None
                else Path(sys.argv[0]).resolve().parent
            )
            directory = (root / raw_dir).resolve()
        if not directory.is_dir():
            raise FileNotFoundError(
                f"auto_routing directory not found: {directory} "
                f"(file_dir={raw_dir}); pass an existing file_dir / base_dir "
                "or modules=[...]"
            )

        for file in directory.rglob("*.py"):
            if file.name == "__init__.py":
                continue
            spec = spec_from_file_location(file.stem, file)
            if spec is None:
                continue
            module = module_from_spec(spec)
            if spec.loader is not None:
                spec.loader.exec_module(module)
            routes.extend(_routes_of(module))
        if not routes:
            logger.warning("No ft.Route found in %s", directory)
        self.add_route(routes)

    def _show_error(self, page: ft.Page, error: BaseException) -> None:
        """在页面上渲染启动错误控件。

        失败渲染可能已经往 ``page.overlay`` 挂了半个浮层；先清掉，再把整页
        替换成错误控件（摘要 + 可滚动 traceback），让用户直接看到失败原因。
        """
        with contextlib.suppress(Exception):
            page.overlay.clear()
        with contextlib.suppress(Exception):
            page.title = f"{self.name} · {t('ui.app.error_title')}"
        page.render(lambda: _error_view(error))

    def run(self) -> None:
        """启动应用并阻塞到窗口关闭。

        启动期异常不会被吞掉：首次渲染 ``_app`` 失败时记录日志并在页面上渲染
        错误控件；窗口关闭、``ft.run`` 返回后抛 ``SystemExit(1)``，保证进程
        以非零退出码结束。``ft.run`` 自身（启动前配置）抛出的异常记录日志后
        原样向上抛，绝不静默当成成功。

        Raises:
            SystemExit: 启动渲染失败且应用退出后，退出码为 ``1``（``__cause__``
                是原始异常）。
        """
        # 浏览器读不到服务端文件系统：随包字体必须先铺到 assets 目录，Web 端才按
        # 相对路径取得到（桌面端直接用绝对路径，不必复制）。这一步要在 ft.run 之前，
        # 否则静态资源目录已经映射完了。
        if self.view == ft.AppView.WEB_BROWSER and self.assets_dir:
            fonts.stage_fonts(self.assets_dir)
        failure: BaseException | None = None

        def boot(page: ft.Page) -> None:
            """页面会话入口：把启动渲染失败转成错误页，并记下原始异常。"""
            nonlocal failure
            try:
                page.render(self._app)
            except Exception as exc:  # noqa: BLE001 - 任何启动异常都要上屏并记录退出码
                failure = exc
                with contextlib.suppress(Exception):
                    logger.error("App startup failed: %s", exc, exc_info=exc)
                self._show_error(page, exc)

        try:
            ft.run(
                boot,
                name=self.name,
                host=self.host,
                port=self.port,
                view=self.view,
                assets_dir=self.assets_dir,
                upload_dir=self.upload_dir,
                web_renderer=self.web_renderer,
                route_url_strategy=self.route_url_strategy,
                no_cdn=self.no_cdn,
                export_asgi_app=self.export_asgi_app,
            )
        except Exception as exc:
            with contextlib.suppress(Exception):
                logger.error("App failed to launch: %s", exc, exc_info=exc)
            raise
        if failure is not None:
            raise SystemExit(1) from failure


if __name__ == "__main__":
    app = App(name="CS-UI App")
    route = [
        ft.Route(index=True, component=Home),
        ft.Route(path="about", component=About),
        ft.Route(path="contact", component=Contact),
    ]
    app.add_route(route)
    app.run()
