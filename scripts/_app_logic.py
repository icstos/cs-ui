"""``App.run()`` 启动错误处理单测（不需要窗口）。

守三件事：

1. **不吞异常**：``ft.run`` 自身抛出的异常原样上抛；启动渲染失败时，应用退出后
   以 ``SystemExit(1)`` 结束（``__cause__`` 是原始异常），不再静默返回 0。
2. **错误上屏**：启动渲染失败时清掉失败渲染留下的浮层，把整页替换成错误控件
   （异常摘要 + 可滚动 traceback + 提示），并用错误标题替换页面标题。
3. **正常路径不变**：参数原样透传给 ``ft.run``，成功启动不触发 ``SystemExit``。

用法::

    python scripts/_app_logic.py
"""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft  # noqa: E402

import ui.app as app_module  # noqa: E402
from ui.app import App, _error_view  # noqa: E402
from ui.core.i18n import t  # noqa: E402

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


def _texts(node: object) -> list[str]:
    """递归收集控件树里的所有 Text 文案（只走 content / controls 两个子槽）。"""
    found: list[str] = []
    if isinstance(node, ft.Text) and isinstance(node.value, str):
        found.append(node.value)
    if isinstance(node, list):
        for item in node:
            found.extend(_texts(item))
        return found
    content = getattr(node, "content", None)
    if content is not None:
        found.extend(_texts(content))
    controls = getattr(node, "controls", None)
    if controls is not None:
        found.extend(_texts(controls))
    return found


class _CaptureLogger:
    """只收集 warning 的假日志器，用于断言 auto_routing 的告警内容。"""

    def __init__(self) -> None:
        self.records: list[str] = []

    def warning(self, msg: str, *args: object, **kwargs: object) -> None:
        """记录格式化后的 warning 文案。"""
        self.records.append(msg % args if args else msg)


_ROUTE_MODULE = """\
import flet as ft


def Home() -> ft.Control:
    return ft.Text("home")


route = ft.Route(index=True, component=Home)
"""


def _make_error(message: str = "route exploded") -> Exception:
    try:
        raise ValueError(message)
    except ValueError as exc:
        return exc


class FakePage:
    """页面最小面：overlay / title / render（第一次可按需抛异常）。"""

    def __init__(
        self,
        *,
        fail_first: bool = False,
        error: Exception | None = None,
        invoke: bool = True,
    ) -> None:
        self.overlay: list[object] = [ft.Text("stale overlay")]
        self.title = "before"
        self.rendered: list[object] = []
        self.calls = 0
        self._fail_first = fail_first
        self._error = error or RuntimeError("view exploded")
        self._invoke = invoke

    def render(
        self,
        component: Callable[..., object],
        *args: object,
        **kwargs: object,
    ) -> None:
        self.calls += 1
        if self.calls == 1 and self._fail_first:
            raise self._error
        if self._invoke:
            self.rendered.append(component(*args, **kwargs))
        else:
            self.rendered.append(component)


_original_run = ft.run


def _with_run(fake: Callable[..., object], body: Callable[[], object]) -> object:
    """临时把 ``ft.run`` 换成假实现跑一段；返回 body 抛出的异常（没有则 None）。"""
    ft.run = fake  # type: ignore[assignment]
    try:
        body()
    except BaseException as exc:  # noqa: BLE001 - 单测要看具体抛出物
        return exc
    finally:
        ft.run = _original_run  # type: ignore[assignment]
    return None


# ---------------------------------------------------------------------------
section("错误控件：摘要 + traceback + 提示")
err = _make_error("route exploded")
view = _error_view(err)
texts = _texts(view)
check("包含异常类型与消息", any("ValueError: route exploded" in x for x in texts), True)
check(
    "包含完整 traceback",
    any("Traceback (most recent call last)" in x for x in texts),
    True,
)
check("包含标题", any(t("ui.app.error_title") == x for x in texts), True)
check("包含退出码提示", any(t("ui.app.error_hint") == x for x in texts), True)

# ---------------------------------------------------------------------------
section("启动渲染失败：错误上屏 + 退出码 1")

app = App(name="Demo", with_auto_routing=False)
startup_err = _make_error("view exploded")
page = FakePage(fail_first=True, error=startup_err)

launched: dict[str, object] = {}


def fake_run(main: Callable[..., object], **kwargs: object) -> None:
    launched.update(kwargs)
    main(page)


caught = _with_run(fake_run, app.run)
check("以 SystemExit 结束", isinstance(caught, SystemExit), True)
exit_code = caught.code if isinstance(caught, SystemExit) else None
check("退出码为 1（非零）", exit_code, 1)
cause = caught.__cause__ if isinstance(caught, SystemExit) else None
check("SystemExit.__cause__ 是原始异常", cause is startup_err, True)
check("首次渲染失败后改渲染错误页", (page.calls, len(page.rendered)), (2, 1))
page_texts = _texts(page.rendered)
check(
    "错误页显示异常摘要",
    any("ValueError: view exploded" in x for x in page_texts),
    True,
)
check(
    "错误页显示 traceback",
    any("Traceback (most recent call last)" in x for x in page_texts),
    True,
)
check("失败渲染留下的浮层已清空", page.overlay, [])
check(
    "页面标题带错误标题",
    page.title,
    f"Demo · {t('ui.app.error_title')}",
)
check("透传 name", launched.get("name"), "Demo")

# ---------------------------------------------------------------------------
section("ft.run 启动前异常：原样上抛，不吞")

launch_err = RuntimeError("launch failed")


def launch_boom(*_args: object, **_kwargs: object) -> None:
    raise launch_err


caught = _with_run(launch_boom, app.run)
check("ft.run 抛出的异常被重新抛出", caught is launch_err, True)

# ---------------------------------------------------------------------------
section("正常启动：透传参数且不触发 SystemExit")

ok_page = FakePage(fail_first=False, invoke=False)
seen: dict[str, object] = {}


def ok_run(main: Callable[..., object], **kwargs: object) -> None:
    seen.update(kwargs)
    main(ok_page)


caught = _with_run(ok_run, app.run)
check("正常启动无异常", caught, None)
check("未渲染错误页", len(ok_page.rendered), 1)
check("成功路径不改标题", ok_page.title, "before")
check("参数 name 透传", seen.get("name"), "Demo")
check("参数 view 透传", seen.get("view"), ft.AppView.FLET_APP)

# ---------------------------------------------------------------------------
section("auto_routing：基目录解析与失败语义")

with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp) / "project"
    views = base / "views"
    views.mkdir(parents=True)
    (views / "home.py").write_text(_ROUTE_MODULE, encoding="utf-8")
    elsewhere = Path(tmp) / "elsewhere"
    elsewhere.mkdir()
    original_cwd = Path.cwd()
    original_argv0 = sys.argv[0]
    try:
        os.chdir(elsewhere)

        by_base = App(name="ByBase", with_auto_routing=False)
        by_base.auto_routing("views", base_dir=base)
        check("cwd 在别处时仍按 base_dir 加载路由", len(by_base.route.children), 1)
        check("加载到的路由为 index", by_base.route.children[0].index, True)

        by_script = App(name="ByScript", with_auto_routing=False)
        sys.argv[0] = str(base / "main.py")
        by_script.auto_routing()
        check("缺省 base_dir 取入口脚本所在目录", len(by_script.route.children), 1)
        sys.argv[0] = original_argv0

        missing = App(name="Missing", with_auto_routing=False)
        caught_missing: BaseException | None = None
        try:
            missing.auto_routing("nope", base_dir=base)
        except FileNotFoundError as exc:
            caught_missing = exc
        check("目录缺失抛 FileNotFoundError", isinstance(caught_missing, FileNotFoundError), True)
        check(
            "缺失错误包含解析后的绝对路径",
            str((base / "nope").resolve()) in str(caught_missing),
            True,
        )

        empty_views = base / "empty_views"
        empty_views.mkdir()
        (empty_views / "__init__.py").write_text("", encoding="utf-8")
        capture = _CaptureLogger()
        original_logger = app_module.logger
        app_module.logger = capture  # type: ignore[assignment]
        try:
            empty_app = App(name="Empty", with_auto_routing=False)
            empty_app.auto_routing("empty_views", base_dir=base)
        finally:
            app_module.logger = original_logger
        check("0 路由仍保持 warning", len(capture.records), 1)
        check(
            "warning 含扫描目录的绝对路径",
            str(empty_views.resolve()) in capture.records[0],
            True,
        )
        check("0 路由不添加任何路由", empty_app.route.children, [])
    finally:
        os.chdir(original_cwd)
        sys.argv[0] = original_argv0

    mod_dir = Path(tmp) / "mods"
    mod_dir.mkdir()
    mod_name = f"_app_routes_{os.getpid()}"
    (mod_dir / f"{mod_name}.py").write_text(_ROUTE_MODULE, encoding="utf-8")
    sys.path.insert(0, str(mod_dir))
    try:
        importlib.invalidate_caches()
        by_modules = App(name="Modules", with_auto_routing=False)
        by_modules.auto_routing(modules=[mod_name])
        check("直接传 modules 时不扫盘也能加载路由", len(by_modules.route.children), 1)
    finally:
        sys.path.remove(str(mod_dir))
        sys.modules.pop(mod_name, None)

# ---------------------------------------------------------------------------
print()
if _fails:
    print(f"FAILED {len(_fails)} / {_passed + len(_fails)}")
    for item in _fails:
        print(f"  - {item}")
    raise SystemExit(1)
print(f"全部 {_passed} 项通过")
