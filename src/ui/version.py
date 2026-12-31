"""版本信息 —— 全仓唯一的版本事实源。

框架与 flet 之间是**紧耦合**的：组件直接实例化 ``ft.*`` 控件、直接读
``ColorScheme`` 角色，flet 一个小版本的行为变化（例如 1.1.0 把默认表面从
"带种子色偏的灰"换成中性灰、并引入带类型的 ``ScrollKey``）都会立刻体现在界面上。
所以版本不能散落在 pyproject / README / 文档站三处各写一遍 —— 那样必然漂移，
现实中已经漂过一次（``flet==1.1.0`` 与 ``__version__ = "0.0.5"`` 对不上
``pyproject`` 的 ``0.1.1``）。

本模块提供三个东西：

* :data:`__version__` / :data:`FLET_VERSION` —— **运行时实际**版本，给文档站页脚、
  "关于"页、日志用。读的是安装元数据，源码运行时也不会说谎。
* :data:`FLET_MIN` / :data:`FLET_SERIES` —— **受支持范围**，给依赖声明与版本守卫用。
* :func:`require_flet` —— 启动时的守卫，把"版本不对"变成一句能照着做的话，
  而不是若干层之后莫名其妙的 ``AttributeError``。

用法::

    from ui.version import FLET_VERSION, __version__

    print(f"cs-ui {__version__} on flet {FLET_VERSION}")
"""

from __future__ import annotations

import re

__all__ = [
    "FLET_MIN",
    "FLET_SERIES",
    "FLET_VERSION",
    "__version__",  # noqa: F822 - 由模块级 __getattr__ 提供（惰性），不是字面量
    "flet_version",
    "require_flet",
    "ui_version",
]

#: 受支持的 flet 最低版本。
#:
#: 1.2.0 收紧了客户端回写边界：控件字段用 ``Annotated[..., ft.ClientPolicy.WRITABLE]``
#: 声明 Flutter 能改哪些值，子类重声明字段时自己的注解说了算。cs-ui 大量继承
#: ``ft.*`` 控件，基线必须跟到这一版，否则「客户端改了、Python 里没变」会静默发生。
#: 同一版还把 ``SegmentedButton.selected`` 改回 ``set[str]``、``View`` 的布局属性
#: 标为弃用并修复 ``View.on_size_change``、新增 ``ft.KeyboardKey`` /
#: ``ft.use_page_size()`` / ``FileStorage``，以及 ``page.show_dialog()`` 等页面方法
#: 会顺带下发同一轮 handler 改动。1.2.0 正式版中与组件库直接相关的变化还有
#: ``DataTable`` 滚动模式（固定表头 / 冻结首列 / 空态）、``flet-charts`` 的柱顶
#: 标签、``TextField.clear()`` / ``blur()`` 等。1.1.x 已有的 observable 原地通知、
#: 富文本省略号、``DataTable.build_rows_on_demand`` 等仍然成立。
#: 1.2.1 修了声明式应用的一个静默故障：组件重渲染抛异常不再冻结整页，而是记录
#: 并展示错误、其余组件继续更新；同一轮待更新控件按父先于子的顺序执行，父组件
#: 即将移除的子树不会再用失效状态渲染。
#: 1.2.2 收紧了 ``page.login()`` 的 OAuth 回调：``/oauth_callback`` 只认发起登录的
#: 那个浏览器（同 host 的 ``redirect_url``，本机 ``localhost`` / ``127.0.0.1`` 互通），
#: 别的站点 iframe 里发起的登录直接拒绝；Python 在本机之外的桌面端会先在浏览器
#: 里弹出确认页。cs-ui 不封装登录，但依赖 flet 内置 ``page.login()`` 的应用必须
#: 跟到这个补丁版，否则回调可被别的浏览器顶替完成。
#: 1.2.3 是纯修复版，Python API 无变化：Web 端 ``FileStorage`` 在别的标签页 / 应用
#: 实例替换文件的瞬间读、``list()`` / ``exists()`` / ``size()`` 及配额内写入不再报
#: ``NotReadableError`` / ``NotFoundError``，Safari 上保存新文件不再报
#: ``TypeError``；用 ``FletApp`` 嵌入的页面里 ``page.on_keyboard_event`` 不再收到
#: 宿主应用里敲的键（只在焦点位于嵌入应用内或无人持有焦点时收到，点击 / 轻点嵌入
#: 应用会拿到焦点）；``flet build apk`` / ``aab`` 在配置了 WebAuth 回调 scheme 时
#: 不再因解析 ``AndroidManifest.xml`` 失败。
FLET_MIN: str = "1.2.3"

#: 受支持的 flet 次版本系列（``major.minor``）。
#:
#: 只锁到次版本而不是 ``==1.2.0``：同一系列内的补丁版只修 bug、
#: 不加破坏性 API，允许自动前进；跨系列（1.3 / 2.0）必须回来重新验证一遍再放行。
FLET_SERIES: str = "1.2"

#: 源码目录直接运行（尚未 ``pip install``）时的兜底版本，与 pyproject 保持一致。
#: cs-ui 的版本号自 1.1.4 起与所适配的 flet 基线对齐，便于一眼看出兼容性。
_FALLBACK_UI_VERSION: str = "1.2.3"

_VERSION_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")


def _parse(text: str) -> tuple[int, int, int] | None:
    """从任意版本串里取出 ``(major, minor, patch)``；解析不出返回 ``None``。

    刻意不用 ``packaging``：它是个真实依赖，而这里只需要"能比大小"。
    预发布/本地版本号（``1.2.0rc1``、``1.1.4+local``）也照前面三段取。
    """
    m = _VERSION_RE.search(str(text or ""))
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)


def _dist_version(name: str) -> str:
    """读安装元数据里的版本。**函数内导入** —— 见 :func:`ui_version` 的说明。"""
    from importlib.metadata import version

    return version(name)


def ui_version() -> str:
    """cs-ui 自身的版本。

    优先读安装元数据（``pip install -e .`` 与打包产物都对）；从源码目录直接跑
    （没装过）时退回 :data:`_FALLBACK_UI_VERSION`。

    ``importlib.metadata`` 在这里**才**导入：它是 ``ui_version`` 唯一需要它的地方，
    模块级的 ``from importlib.metadata import ...`` 会连带加载 ``email`` / ``zipfile`` /
    ``importlib.resources``（实测 36ms）。版本号不是启动关键路径，不该由它为整个框架的
    导入买单。
    """
    from importlib.metadata import PackageNotFoundError

    try:
        return _dist_version("cs-ui")
    except PackageNotFoundError:
        return _FALLBACK_UI_VERSION


def flet_version() -> str:
    """当前已加载的 flet 版本；取不到时返回空串，交给 :func:`require_flet` 报错。"""
    import flet as _flet

    return str(getattr(_flet, "__version__", "") or "")


#: 运行时实际 flet 版本（模块导入时取一次，够用；flet 不会在进程内变版本）。
FLET_VERSION: str = flet_version()


def __getattr__(name: str) -> str:
    """``__version__`` 惰性求值（PEP 562）。

    取自身的版本要走 ``importlib.metadata``，而**第一次**调用会连带加载整套元数据
    机制（约 37ms）。绝大多数进程从头到尾不显示版本号，没理由让每次启动都付这笔钱
    —— ``import ui`` 只做"能不能用"的判断（见 :func:`require_flet`），
    真正要版本号的人（关于页、CLI ``--version``）再触发。
    """
    if name == "__version__":
        value = ui_version()
        globals()["__version__"] = value  # 缓存：只算一次
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted({*globals(), "__version__"})


def _next_minor(series: str) -> str:
    """``"1.1"`` → ``"1.2"``（写依赖上界用，避免手写重复）。"""
    major, _, minor = series.partition(".")
    try:
        return f"{major}.{int(minor) + 1}"
    except ValueError:
        return f"{series}.999"


def require_flet() -> None:
    """校验 flet 版本，不合格就抛出**能照着做**的错误。

    Raises:
        ImportError: flet 未安装、版本无法识别，或不在受支持的 1.2.x 且 >= 1.2.3 范围内。
    """
    found = _parse(FLET_VERSION)
    if found is None:
        raise ImportError(
            "cs-ui 需要 flet，但没有检测到已安装的 flet。"
            f"请先安装：pip install 'flet[all]>={FLET_MIN},<{_next_minor(FLET_SERIES)}'"
        )

    if found < _parse(FLET_MIN) or f"{found[0]}.{found[1]}" != FLET_SERIES:
        raise ImportError(
            f"cs-ui 只支持 flet {FLET_SERIES}.x（>= {FLET_MIN}），"
            f"当前装的是 {FLET_VERSION}。\n"
            f"请安装受支持的范围：pip install 'flet[all]>={FLET_MIN},"
            f"<{_next_minor(FLET_SERIES)}'"
        )
