"""页面级会话（UiSession）隔离测试：同进程两个页面互不影响。

覆盖：
* ``UiSession`` 的四个部件（theme / i18n / responsive / motion_reduced）与 viewport；
* ``session_for`` 的按页绑定、复用、弱引用回收（含不可哈希页面，如真实 ft.Page）；
* 旧函数 ``theme_state()`` / ``i18n_state()`` / ``responsive_state()`` 在页面上下文
  取本页状态、无页面上下文回退默认会话；
* ``apply_responsive`` 把 ``on_resize`` 接到本页会话，不串页；
* ``ThemeProvider`` / ``I18nProvider`` 在根节点绑定并把会话推入上下文；
* 双页面隔离：A 切深色 / 中文 / 窄屏 / 减弱动效，B 仍是浅色 / 英文 / 宽屏 / 正常动效。

用法::

    python scripts/_session_logic.py
"""

from __future__ import annotations

import gc
import sys
import weakref
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import flet as ft  # noqa: E402
from flet.controls.context import _context_page  # noqa: E402

from ui.core import i18n as i18n_mod  # noqa: E402
from ui.core import motion as motion_mod  # noqa: E402
from ui.core import responsive as responsive_mod  # noqa: E402
from ui.core import theme as theme_mod  # noqa: E402
from ui.core.i18n import (  # noqa: E402
    I18nProvider,
    MemoryStore,
    i18n_state,
    use_i18n,
    use_t,
)
from ui.core.motion import (  # noqa: E402
    animate,
    animate_style,
    duration_of,
    reduced_motion,
    set_reduced_motion,
)
from ui.core.responsive import (  # noqa: E402
    apply_responsive,
    responsive_state,
    use_responsive,
    viewport,
)
from ui.core.session import (  # noqa: E402
    SessionContext,
    UiSession,
    all_sessions,
    bind_session,
    current_session,
    default_session,
    session_for,
    unbind_session,
)
from ui.core.theme import (  # noqa: E402
    ThemeProvider,
    current_mode,
    theme_state,
    use_theme,
)
from _harness import build  # noqa: E402

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: got={got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


class FakePage:
    """最小假页面：尺寸、on_resize 与 run_task（够 apply_responsive / Provider 用）。"""

    def __init__(self, width: float = 1280.0, height: float = 800.0) -> None:
        self.width = width
        self.height = height
        self.on_resize: Any = None
        self.tasks: list[Any] = []

    def run_task(self, handler: Any) -> None:
        self.tasks.append(handler)


class UnhashablePage(FakePage):
    """模拟真实 ``ft.Page``：定义了相等比较但不可哈希。"""

    __hash__ = None  # type: ignore[assignment]


@contextmanager
def active_page(page: object) -> Iterator[None]:
    """把 flet 的「当前页面」上下文临时指向 ``page``（模拟该页的渲染 / 事件任务）。"""
    token = _context_page.set(page)
    try:
        yield
    finally:
        _context_page.reset(token)


# ---------------------------------------------------------------------------
print("-- 默认会话与旧函数兼容 --")
# ---------------------------------------------------------------------------
default = default_session()
check("default_session 是单例", default_session() is default, True)
check("session_for() 无页面时返回默认会话", session_for() is default, True)
check("session_for(None) 返回默认会话", session_for(None) is default, True)
check(
    "默认会话复用旧单例状态",
    (
        default.theme is theme_mod._state,
        default.i18n is i18n_mod._state,
        default.responsive is responsive_mod._state,
    ),
    (True, True, True),
)
check(
    "旧函数无页面时返回旧单例",
    (
        theme_state() is default.theme,
        i18n_state() is default.i18n,
        responsive_state() is default.responsive,
    ),
    (True, True, True),
)
check("默认会话默认浅色", default.theme.mode_name, "light")
check("默认会话默认不减弱动效", default.motion_reduced, False)
check(
    "UiSession.snapshot 可复算",
    set(default.snapshot()),
    {"theme_mode", "theme_setting", "primary", "locale", "size_class", "motion_reduced"},
)


# ---------------------------------------------------------------------------
print()
print("-- 双页面隔离：A 深色/中文/窄屏，B 仍是浅色/英文/宽屏 --")
# ---------------------------------------------------------------------------
page_a = FakePage()
page_b = FakePage()
a = session_for(page_a)
b = session_for(page_b)

check("同一页面拿到同一会话", session_for(page_a) is a, True)
check("不同页面拿到不同会话", a is not b, True)
check(
    "会话各部件互不共享",
    (
        a.theme is not b.theme,
        a.i18n is not b.i18n,
        a.responsive is not b.responsive,
        a.viewport is not b.viewport,
    ),
    (True, True, True, True),
)

# B 的基线：浅色 / 英文 / 宽屏
b.theme.set_mode("light")
b.theme.platform_brightness = "light"
check("B 切英文成功", b.i18n.set_locale("en_US", persist=False), True)
check("B 基线为浅色/英文/宽屏", b.theme.mode_name, "light")
check("B 基线语言", b.i18n.locale, "en_US")
check("B 基线档位", b.responsive.size_class, "expanded")

# A 切深色 / 中文 / 窄屏
a.theme.set_mode("dark")
a.theme.platform_brightness = "dark"
check("A 切中文成功", a.i18n.set_locale("zh_CN", persist=False), True)
a.responsive.size_class = "compact"
a.viewport = responsive_mod.Viewport(600, 800)

check("A 主题=深色", a.theme.mode_name, "dark")
check("A 语言=中文", a.i18n.locale, "zh_CN")
check("A 档位=compact", (a.responsive.size_class, a.responsive.is_compact), ("compact", True))

check("B 主题仍为浅色", (b.theme.mode_name, b.theme.is_dark), ("light", False))
check("B 语言仍为英文", b.i18n.locale, "en_US")
check("B 档位仍为宽屏", (b.responsive.size_class, b.responsive.is_expanded), ("expanded", True))
check("B 视口尺寸未被 A 改写", (b.viewport.width, b.viewport.height), (1280, 800))

with active_page(page_a):
    check("A 页面上下文：theme_state 取 A 的状态", theme_state() is a.theme, True)
    check("A 页面上下文：i18n_state 取 A 的状态", i18n_state() is a.i18n, True)
    check("A 页面上下文：responsive_state 取 A 的状态", responsive_state() is a.responsive, True)
    check("A 页面上下文：current_session 是 A", current_session() is a, True)
    check("A 页面上下文：viewport 是 A 的", viewport() is a.viewport, True)
    check("A 页面上下文：current_mode 深色", current_mode(), "dark")
    check("A 页面上下文：t() 读中文文案", i18n_mod.t("ui.common.ok"), "确定")

with active_page(page_b):
    check("B 页面上下文：theme_state 取 B 的状态", theme_state() is b.theme, True)
    check("B 页面上下文：i18n_state 取 B 的状态", i18n_state() is b.i18n, True)
    check("B 页面上下文：responsive_state 取 B 的状态", responsive_state() is b.responsive, True)
    check("B 页面上下文：current_session 是 B", current_session() is b, True)
    check("B 页面上下文：current_mode 浅色", current_mode(), "light")
    check("B 页面上下文：t() 读英文文案", i18n_mod.t("ui.common.ok"), "OK")


# ---------------------------------------------------------------------------
print()
print("-- 减弱动效纳入会话：A 开启不影响 B --")
# ---------------------------------------------------------------------------
set_reduced_motion(True, page=page_a)
check("A 开启减弱动效", (a.motion_reduced, reduced_motion(page_a)), (True, True))
check("B 仍未开启", (b.motion_reduced, reduced_motion(page_b)), (False, False))

with active_page(page_a):
    check("A 上下文：reduced_motion() 为 True", reduced_motion(), True)
    check("A 上下文：animate() 返回 0ms", animate("enter").duration, 0)
    check("A 上下文：animate_style() 返回 0ms", animate_style("expand").duration, 0)
    check("A 上下文：duration_of() 为 0", duration_of("move"), 0)

with active_page(page_b):
    check("B 上下文：reduced_motion() 为 False", reduced_motion(), False)
    check("B 上下文：animate() 仍返回编排表实例",
          animate("enter") is motion_mod.MOTION["enter"].animation, True)
    check("B 上下文：duration_of() 仍为 200", duration_of("move"), 200)

# 旧全局函数无页面时作用于默认会话
set_reduced_motion(True)
check("无页面 set_reduced_motion 作用于默认会话",
      (default.motion_reduced, reduced_motion()), (True, True))
check("A/B 的减弱动效设置不受默认会话影响",
      (a.motion_reduced, b.motion_reduced), (True, False))
set_reduced_motion(False)
set_reduced_motion(False, page=page_a)
check("复原后默认会话关闭", default.motion_reduced, False)


# ---------------------------------------------------------------------------
print()
print("-- apply_responsive：每页各自的 resize 监听 --")
# ---------------------------------------------------------------------------
pa = FakePage(width=600, height=800)
pb = FakePage(width=1400, height=800)
apply_responsive(pa)
apply_responsive(pb)
sa = session_for(pa)
sb = session_for(pb)

check("A 启动宽度 600 → compact", sa.responsive.size_class, "compact")
check("B 启动宽度 1400 → expanded", sb.responsive.size_class, "expanded")
check("A 视口 600", sa.viewport.width, 600)
check("B 视口 1400", sb.viewport.width, 1400)
check("A 挂了 on_resize", callable(pa.on_resize), True)
check("B 挂了 on_resize", callable(pb.on_resize), True)
first_handler = pa.on_resize
apply_responsive(pa)
check("重复 apply_responsive 幂等（不换处理器）", pa.on_resize is first_handler, True)

# A 拉宽到 1300 → A expanded，但 B 不变
pa.on_resize(SimpleNamespace(width=1300, height=800))
check("A 拉宽到 1300 → expanded", sa.responsive.size_class, "expanded")
check("A 视口更新 1300", sa.viewport.width, 1300)
check("B 仍是 expanded 且视口 1400", (sb.responsive.size_class, sb.viewport.width),
      ("expanded", 1400))

# B 缩窄到 700 → B compact，但 A 不变
pb.on_resize(SimpleNamespace(width=700, height=800))
check("B 缩窄到 700 → compact", sb.responsive.size_class, "compact")
check("A 仍 expanded 且视口 1300", (sa.responsive.size_class, sa.viewport.width),
      ("expanded", 1300))
check("两个页面的回调互不相同", pa.on_resize is not pb.on_resize, True)


# ---------------------------------------------------------------------------
print()
print("-- Provider：根节点绑定并把会话推入组件上下文 --")
# ---------------------------------------------------------------------------


@ft.component
def _Probe() -> ft.Text:
    """读取三个 hook：输出 主题|语言|档位。"""
    th = use_theme()
    tr = use_t()
    resp = use_responsive()
    return ft.Text(f"{th.mode_name}|{tr.locale}|{resp.size_class}")


def render_probe(page: FakePage, locale: str) -> str:
    """在指定页面的上下文里渲染 Provider 树，返回 Probe 文本。"""

    def factory() -> ft.Control:
        return ThemeProvider(
            build=lambda: I18nProvider(
                build=_Probe,
                locale=locale,
                detect=False,
                store=MemoryStore(),
            )
        )

    with active_page(page):
        result = build(factory)
    assert isinstance(result, ft.Text)
    return str(result.value)


pa2 = FakePage()
pb2 = FakePage()
apply_responsive(pa2)  # 两个新页面先挂上各自尺寸
apply_responsive(pb2)
sa2 = session_for(pa2)
sb2 = session_for(pb2)
sa2.theme.set_mode("dark")
sa2.responsive.size_class = "compact"
sb2.theme.set_mode("light")
sb2.responsive.size_class = "expanded"

check("Provider 渲染 A → 深色|中文|compact", render_probe(pa2, "zh-CN"), "dark|zh_CN|compact")
check("A 的 I18nProvider 只改 A", sa2.i18n.locale, "zh_CN")
check("Provider 渲染 B → 浅色|英文|expanded", render_probe(pb2, "en-US"), "light|en_US|expanded")
check("A 仍是 深色|中文|compact（渲染 B 不影响 A）",
      (sa2.theme.mode_name, sa2.i18n.locale, sa2.responsive.size_class),
      ("dark", "zh_CN", "compact"))


# ---------------------------------------------------------------------------
print()
print("-- 弱引用回收与不可哈希页面 --")
# ---------------------------------------------------------------------------
p_tmp = FakePage()
s_tmp = session_for(p_tmp)
s_ref = weakref.ref(s_tmp)
del s_tmp
gc.collect()
check("页面存活时会话不被回收", s_ref() is not None, True)
del p_tmp
gc.collect()
check("页面销毁后会话自动回收（WeakKeyDictionary）", s_ref() is None, True)

# 真实 ft.Page 不可哈希：走 id + weakref 弱表，同样不抛、可隔离、可回收
ua, ub = UnhashablePage(), UnhashablePage()
usa = session_for(ua)
usb = session_for(ub)
check("不可哈希页面可绑定会话", session_for(ua) is usa, True)
check("两个不可哈希页面会话不同", usa is not usb, True)
usa.theme.set_mode("dark")
check("不可哈希页面 A 改主题不影响 B", (usa.theme.mode_name, usb.theme.mode_name),
      ("dark", "light"))
uref = weakref.ref(usa)
del ua, usa
gc.collect()
check("不可哈希页面销毁后会话自动回收", uref() is None, True)
del ub, usb

# bind_session / unbind_session 显式绑定
p_explicit = FakePage()
shared = UiSession()
check("bind_session 可显式绑定指定会话", bind_session(p_explicit, shared) is shared, True)
check("session_for 读回显式会话", session_for(p_explicit) is shared, True)
check("unbind_session 返回旧会话", unbind_session(p_explicit) is shared, True)
check("解绑后重新获得全新会话", session_for(p_explicit) is not shared, True)

# all_sessions 包含默认会话与活跃页面会话且按身份去重
live = all_sessions()
check("all_sessions 默认会话在前", live[0] is default, True)
ids = [id(item) for item in live]
check("all_sessions 无重复", len(ids), len(set(ids)))
check("all_sessions 包含活跃页面会话", a in live and b in live, True)

# SessionContext 默认值动态解析
ctx: SessionContext[str] = SessionContext(lambda session: session.theme.mode_name)
check("SessionContext 无页面默认值来自默认会话", ctx.default_value, default.theme.mode_name)
with active_page(page_a):
    check("SessionContext 在页面上下文落到该页", ctx.default_value, "dark")
with active_page(page_b):
    check("SessionContext 在 B 页面上下文落到 B", ctx.default_value, "light")


# ---------------------------------------------------------------------------
print()
print(f"RESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}  (passed={_passed})")
if _fails:
    for line in _fails:
        print("  -", line)
    sys.exit(1)
