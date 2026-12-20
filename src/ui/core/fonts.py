"""框架字体：随包字体打底，平台系统字体排在回退链后面。

正文用随包的阿里巴巴普惠体 3.0（``AlibabaPuHuiTi-3-55-Regular.otf``），粗体用同族
的 85 Bold（``AlibabaPuHuiTi-3-85-Bold.otf``），等宽用随包的 JetBrains Mono
（``JetBrainsMono-Regular.otf``）；三个文件都放在 ``ui/data/fonts`` 里随包分发，
装完即用，应用不必自己去找、去登记。
**字体是"会失败"的资源**，所以这里给的不是一个字体名，而是一条链：

    font_family = 随包字体族  →  font_family_fallback = 该平台原有的系统字体

桌面端 ``page.fonts`` 用绝对路径登记，客户端直接读盘；Web 端浏览器读不到服务端
文件系统，只能按 ``assets`` 目录下的相对路径取（:func:`stage_fonts` 负责把字体
铺进去）。任一端取不到时，Flutter 不会报错，只会静默退回系统字体 —— 这正是把
原来的系统字体留在回退链里、而不是删掉的原因：缺字体时界面仍然排得对，只是少
了这一层"自己的字"。

回退链的**顺序**也不是随手排的：先本平台的正文字体（Windows 的 Segoe UI、
macOS 的 Helvetica Neue），再中文屏显字体（微软雅黑 / 苹方 / Noto CJK），最后
落 ``sans-serif`` / ``monospace`` 这个通用族。等宽字体一样，但顺序多一层：
JetBrains Mono 没有 CJK 字形，所以它的回退链**最先接随包的阿里巴巴普惠体**
（Regular / Bold 按字重选），中文在代码里也延续整页的字体风格；随后才是
Consolas / Menlo / Courier New 等系统等宽字体，以及雅黑 / 苹方等系统中文兜底。

**粗体是真的另一个字面**（:data:`BOLD_FAMILY`）。Flutter **不会合成粗体**：请求
weight 700 而族里只有 Regular 字面时，它就按 Regular 画 —— 标题"加粗"只是自欺。
而 flet 的 ``page.fonts`` 一个族名只能登记一个文件，且 Bold 文件内部的 family
name 与 Regular 完全相同（都是 ``Alibaba PuHuiTi 3.0``），所以 Bold 必须用**另一个
族名**登记，再由框架按字重选族::

    字重 < 600  →  Alibaba PuHuiTi 3.0        （55 Regular 字面）
    字重 ≥ 600  →  Alibaba PuHuiTi 3.0 Bold   （85 Bold 字面）
    等宽        →  JetBrains Mono             （不参与，随包只有 Regular）

选族是**按语义自动**发生的（:func:`family_for_weight` + :func:`install_weight_hook`），
调用方不用在每一处文字上写 ``font_family``：写 ``ft.Text("标题", weight=ft.FontWeight.BOLD)``
就够了。应用显式指定了自己的字体族时框架不插手 —— 换字体的人自己知道自己在干什么。
"""

from __future__ import annotations

import logging
import shutil
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TypedDict

import flet as ft

logger = logging.getLogger(__name__)

__all__ = [
    "BOLD_FAMILY",
    "BOLD_FONT_FILE",
    "BOLD_WEIGHT_MIN",
    "BODY_FAMILY",
    "BODY_FONT_FILE",
    "FONT_ASSETS_DIR",
    "FONT_DIR",
    "MONO_FAMILY",
    "MONO_FONT_FILE",
    "active_family",
    "apply_fonts",
    "body_font_fallback",
    "cjk_advance_em",
    "family_for_weight",
    "font_sources",
    "get_body_font_config",
    "get_monospace_font_config",
    "install_weight_hook",
    "is_bold_weight",
    "mono_advance_em",
    "monospace_family",
    "monospace_font_fallback",
    "register_fonts",
    "stage_fonts",
]


class FontConfig(TypedDict):
    font_family: str
    fallback: list[str]


#: 随包正文字体族名。取的是字体文件内部的 family name（``name`` 表 nameID 1），
#: 不是文件名 —— 同一个字体如果被系统装过，这个名字在客户端也能直接命中，
#: 相当于多了一层免费的回退。
BODY_FAMILY = "Alibaba PuHuiTi 3.0"
#: 随包粗体族名。**不能**沿用文件内部的 family name：``AlibabaPuHuiTi-3-85-Bold.otf``
#: 的 nameID 1 与 Regular 一模一样，登记到同一个族名上只会互相覆盖。客户端按
#: ``page.fonts`` 的键加载字体，键是自定义的也不会有问题。
BOLD_FAMILY = "Alibaba PuHuiTi 3.0 Bold"
#: 随包等宽字体族名（同上，``JetBrains Mono`` 是文件内的 family name）。
MONO_FAMILY = "JetBrains Mono"

#: 字体文件所在目录（随包分发，见 ``pyproject.toml`` 的 package-data 约定）。
FONT_DIR = Path(__file__).resolve().parents[1] / "data" / "fonts"
BODY_FONT_FILE = FONT_DIR / "AlibabaPuHuiTi-3-55-Regular.otf"
BOLD_FONT_FILE = FONT_DIR / "AlibabaPuHuiTi-3-85-Bold.otf"
MONO_FONT_FILE = FONT_DIR / "JetBrainsMono-Regular.otf"

#: 落到 Bold 字面的最低字重。随包只有 55 Regular 与 85 Bold 两个字面，600/700
#: 都映射到 85 Bold —— 600 与 700 的层级差交给字号去表达（见
#: :mod:`ui.core.typography` 的字重分配），换来"粗体是真粗体"这件事。
BOLD_WEIGHT_MIN = 600

#: 随包字体清单：``(族名, 文件)``。登记、staging、选族都从这一张表出发。
_BUNDLED: tuple[tuple[str, Path], ...] = (
    (BODY_FAMILY, BODY_FONT_FILE),
    (BOLD_FAMILY, BOLD_FONT_FILE),
    (MONO_FAMILY, MONO_FONT_FILE),
)

#: Web 端字体在 assets 目录下的子目录名。:func:`stage_fonts` 写它、
#: :func:`font_sources` 引用它，两边必须是同一个字符串。
FONT_ASSETS_DIR = "fonts"

#: 各平台**原有**的系统正文字体（曾经是首选）。现在是回退链的前半段：
#: 随包字体加载失败、或某个字符它没有覆盖时，落到这里。
_SYSTEM_BODY: dict[str, list[str]] = {
    "windows": ["Segoe UI", "Microsoft YaHei"],
    "macos": ["Helvetica Neue", "PingFang SC"],
    "ios": ["Helvetica Neue", "PingFang SC"],
    "android": ["Roboto", "Source Han Sans CN"],
    "linux": ["DejaVu Sans", "Noto Sans CJK SC"],
    "web": [
        "system-ui",
        "-apple-system",
        "BlinkMacSystemFont",
        "Segoe UI",
        "Roboto",
        "Helvetica Neue",
        "Arial",
        "Microsoft YaHei",
    ],
}

#: 各平台**原有**的系统等宽字体。排在随包中文（普惠体）之后兜底，顺序保持原来的偏好。
_SYSTEM_MONO: dict[str, list[str]] = {
    "windows": ["Consolas", "Microsoft YaHei"],
    "macos": ["Menlo", "PingFang SC"],
    "ios": ["Menlo", "PingFang SC"],
    "android": ["Droid Sans Mono", "Roboto Mono", "Source Han Sans CN"],
    "linux": ["DejaVu Sans Mono", "Noto Sans CJK SC"],
    "web": ["Consolas", "Menlo", "Monaco", "Courier New", "Microsoft YaHei"],
}

#: 平台未知（还没调过 :func:`apply_fonts`，或跑在不认识的平台上）时的回退链。
#: 把三大平台的代表字体都列上，比给一条空链更能兜住"字从哪来"。
_GENERIC_TAIL: dict[str, list[str]] = {
    "sans-serif": [
        "Segoe UI",
        "Helvetica Neue",
        "Microsoft YaHei",
        "PingFang SC",
        "Noto Sans CJK SC",
    ],
    "monospace": [
        "Consolas",
        "Menlo",
        "Monaco",
        "Courier New",
        "Microsoft YaHei",
        "PingFang SC",
        "Noto Sans CJK SC",
    ],
}

#: 常见等宽字体的单字前进宽度（em）。注入精确测量器时用不上；没有测量器时
#: 光标定位、行号列宽都靠它估算，差 0.1em 就是每行几十像素的偏移。
#: 键是字体族名去掉空格与连字符后的小写形式。
_MONO_ADVANCE_EM: dict[str, float] = {
    "jetbrainsmono": 0.6,
    "consolas": 0.55,
    "menlo": 0.6,
    "monaco": 0.6,
    "couriernew": 0.6,
    "dejavusansmono": 0.6,
    "droidsansmono": 0.6,
    "robotomono": 0.6,
    "sourcecodepro": 0.6,
    "firacode": 0.6,
    "cascadiacode": 0.6,
    "cascadiamono": 0.6,
    "sfmono": 0.6,
    "hack": 0.6,
    "ubuntumono": 0.5,
}
#: 查不到字体时的默认单字宽度。0.6 覆盖绝大多数编程字体（Consolas 是唯一的
#: 常见例外），比 0.5 更接近真实排版。
_DEFAULT_MONO_EM = 0.6

_platform: ft.PagePlatform | str | None = None


# ---------------------------------------------------------------------------
# 族名 → 回退链
# ---------------------------------------------------------------------------
def _platform_key(platform: ft.PagePlatform | str | None) -> str:
    value = getattr(platform, "value", platform)
    return str(value).lower() if value is not None else ""


def _chain(
    primary: str,
    systems: list[str],
    generic: str,
    prefer: Sequence[str] = (),
) -> list[str]:
    """拼回退链：随包优先字体 → 系统字体 → 通用族（``sans-serif`` / ``monospace``）。

    ``prefer`` 用于等宽族的随包中文回退（JetBrains Mono 缺 CJK 字形时优先落到
    普惠体）。去重与"别把自己写进回退链"都在这里做：``font_family`` 与
    ``font_family_fallback`` 里出现同一个名字时，Flutter 会在两者间反复试，
    白白多一次查找。
    """
    tail = systems or _GENERIC_TAIL.get(generic, [])
    out: list[str] = []
    for name in [*prefer, *tail, generic]:
        if name and name != primary and name not in out:
            out.append(name)
    return out


def get_body_font_config(platform: ft.PagePlatform | str | None) -> FontConfig:
    """获取正文字体族（随包阿里巴巴普惠体）及平台系统回退链。"""
    return {
        "font_family": BODY_FAMILY,
        "fallback": _chain(
            BODY_FAMILY, _SYSTEM_BODY.get(_platform_key(platform), []), "sans-serif"
        ),
    }


def _cjk_fallback_pair(
    weight: ft.FontWeight | str | int | None = None,
) -> list[str]:
    """等宽族缺 CJK 字形时的随包中文回退面：按字重把 Regular / Bold 排到前面。

    Flutter 不会在 fallback 链里按字重改挑另一个族：粗体中文必须显式把
    :data:`BOLD_FAMILY` 放首位，否则会落到 Regular 字面。另一字面紧随其后，
    兜住单侧缺字；系统字体仍排在后面。
    """
    if is_bold_weight(weight):
        return [BOLD_FAMILY, BODY_FAMILY]
    return [BODY_FAMILY, BOLD_FAMILY]


def get_monospace_font_config(
    platform: ft.PagePlatform | str | None,
    weight: ft.FontWeight | str | int | None = None,
) -> FontConfig:
    """获取等宽字体族（随包 JetBrains Mono）及回退链。

    回退链最前面是随包中文普惠体（按 ``weight`` 选 Regular / Bold）：JetBrains
    Mono 不含 CJK 字形，中文因此沿用整页的字体风格；系统等宽与中文屏显字体随后兜底。
    """
    return {
        "font_family": MONO_FAMILY,
        "fallback": _chain(
            MONO_FAMILY,
            _SYSTEM_MONO.get(_platform_key(platform), []),
            "monospace",
            prefer=_cjk_fallback_pair(weight),
        ),
    }


def body_font_fallback() -> list[str]:
    """获取当前平台正文字体回退族。"""
    return get_body_font_config(_platform)["fallback"]


def monospace_family() -> str:
    """获取当前平台的首选等宽字体族（随包 JetBrains Mono）。"""
    return get_monospace_font_config(_platform)["font_family"]


def monospace_font_fallback(
    weight: ft.FontWeight | str | int | None = None,
) -> list[str]:
    """获取当前平台等宽字体回退族；``weight`` 决定随包中文用 Regular 还是 Bold。"""
    return get_monospace_font_config(_platform, weight)["fallback"]


def active_family() -> str:
    """获取当前正文字体族，优先使用应用显式设置的字体。

    没显式设置时就是随包字体 —— 回退链是**另一条**信息（:func:`body_font_fallback`），
    由调用方一并写进 ``font_family_fallback``。应用把 ``theme_state().font_family``
    设成别的族时，回退链不变，仍然兜得住。
    """
    from ui.core.theme import theme_state

    return theme_state().font_family or get_body_font_config(_platform)["font_family"]


# ---------------------------------------------------------------------------
# 字重 → 字体族
# ---------------------------------------------------------------------------
#: flet 的 ``FontWeight`` 是字符串枚举（``normal`` / ``bold`` / ``w100``…``w900``），
#: 要比较大小就得先换成数字。
_WEIGHT_ALIAS: dict[str, int] = {"normal": 400, "regular": 400, "bold": 700}


def weight_number(weight: ft.FontWeight | str | int | None) -> int:
    """把字重换成数字（``w600`` → ``600``）。认不出的一律按 400 算。

    只做一件事：让"够不够粗"可以比较。非法值退到 400 而不是抛错 —— 一个写错的
    字重不该让整页起不来。
    """
    if isinstance(weight, int):
        return weight
    text = str(getattr(weight, "value", weight) or "normal").lower()
    if text in _WEIGHT_ALIAS:
        return _WEIGHT_ALIAS[text]
    digits = text[1:] if text[:1] == "w" else text
    return int(digits) if digits.isdigit() else 400


def is_bold_weight(weight: ft.FontWeight | str | int | None) -> bool:
    """该字重是否落到随包 Bold 字面（``>= BOLD_WEIGHT_MIN``）。"""
    return weight_number(weight) >= BOLD_WEIGHT_MIN


def family_for_weight(
    weight: ft.FontWeight | str | int | None,
    base: str | None = None,
) -> str:
    """按字重挑字体族 —— 框架里"粗体该用哪个文件"的唯一答案。

    只有**随包正文字体**参与：应用显式换了自己的字体族（``base`` 不是
    :data:`BODY_FAMILY`）、或本就是等宽族时，原样返回 —— 框架不替人改字体。

    Args:
        weight: 字重。``None`` 按 400 处理。
        base: 基准族名。``None`` 取当前生效的正文族（:func:`active_family`）。

    Returns:
        该用的族名：够粗给 :data:`BOLD_FAMILY`，否则给 ``base``。
    """
    if base is None:
        base = active_family()
    if base != BODY_FAMILY:
        return base
    return BOLD_FAMILY if is_bold_weight(weight) else BODY_FAMILY


#: 随包中文（阿里巴巴普惠体）的汉字 advance（em）：upem=1000、advance=984。
#: 等宽族缺 CJK 字形时中文回退到它；没有精确测量器的场合按此估宽，不能按 1em。
_BUNDLED_CJK_ADVANCE_EM = 0.984


def cjk_advance_em() -> float:
    """中文回退字形的单字前进宽度（em）。

    等宽/未知字体族缺 CJK 字形时，中文落到回退链首位的随包普惠体（汉字 0.984em），
    而不是系统中文屏显字体的 1.0em。没有精确测量器时按这个值估算，含中文的折行与
    点击定位才不会随字数线性偏移。随包字体文件缺失时退回系统字体的 1em 假设。
    """
    return _BUNDLED_CJK_ADVANCE_EM if BODY_FONT_FILE.exists() else 1.0


def mono_advance_em(family: str | None) -> float:
    """等宽字体单字前进宽度（em）：按字体名查表，未知字体给 ``0.6``。

    只有"没有精确测量器"的场合才需要它（代码编辑器估算光标位置、行号列宽），
    但它决定了点击定位准不准 —— 用 0.5 去算 0.6em 的 JetBrains Mono，光标会
    每行偏掉 16%。
    """
    key = "".join(ch for ch in str(family or "").lower() if ch.isalnum())
    return _MONO_ADVANCE_EM.get(key, _DEFAULT_MONO_EM)


# ---------------------------------------------------------------------------
# 字体文件登记
# ---------------------------------------------------------------------------
def font_sources(web: bool = False) -> dict[str, str]:
    """字体族名 → 字体文件来源。

    Args:
        web: 是否 Web 端。桌面客户端能直接读盘，所以给**绝对路径**；
            Web 端只能取 assets 目录下的资源，给 ``fonts/<文件名>`` 相对路径
            （需要 :func:`stage_fonts` 先把文件铺到 assets 目录）。

    Returns:
        ``{族名: 来源}``，可直接并进 ``page.fonts``。文件不在盘上的族不会出现
        （打包漏了字体时，那一族静默退回系统字体，而不是让客户端报一次错）。
    """
    if web:
        return {
            family: f"{FONT_ASSETS_DIR}/{source.name}"
            for family, source in _BUNDLED
            if source.exists()
        }
    return {family: str(source) for family, source in _BUNDLED if source.exists()}


def stage_fonts(
    dest_dir: str | Path, *, subdir: str = FONT_ASSETS_DIR
) -> dict[str, str]:
    """把随包字体铺进 assets 目录，Web 端才取得到。

    Web 端的字体是浏览器按 URL 拉的，服务端文件系统对它不可见 —— 字体必须先
    落到 ``assets`` 目录（也就是 ``ft.run(assets_dir=...)`` 指向的那个目录），
    否则 ``page.fonts`` 里那条相对路径会 404，界面静默退回系统字体。

    幂等：目标文件大小一致就不再复制，重复启动不会每次写 7MB。

    Args:
        dest_dir: assets 目录（不要求已存在，会自动建）。
        subdir: 相对于该目录的子目录名，与 :func:`font_sources` 必须一致。

    Returns:
        ``{族名: 相对来源}``；某个文件写不进去时不含它（界面退回系统字体）。
    """
    target = Path(dest_dir) / subdir
    staged: dict[str, str] = {}
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as err:
        logger.warning("字体目录 %s 建不出来，Web 端将使用系统字体：%s", target, err)
        return staged

    for family, source in _BUNDLED:
        if not source.exists():  # 打包漏了字体文件：不拦启动，退回系统字体。
            logger.warning("随包字体缺失：%s", source)
            continue
        dest = target / source.name
        try:
            if not dest.exists() or dest.stat().st_size != source.stat().st_size:
                shutil.copy2(source, dest)
        except OSError as err:
            logger.warning("字体 %s 没能写进 assets：%s", source.name, err)
            continue
        staged[family] = f"{subdir}/{source.name}"
    return staged


def register_fonts(page: ft.Page) -> dict[str, str]:
    """把随包字体登记到 ``page.fonts``，返回登记后的整张表。

    用 ``setdefault`` 合并：应用自己声明过的族名（同名的换成自己的字体文件）
    优先，框架只补缺的那几个。桌面端用绝对路径，Web 端用 assets 相对路径
    （见 :func:`font_sources` 与 :func:`stage_fonts`）。
    """
    registered = dict(getattr(page, "fonts", None) or {})
    web = bool(getattr(page, "web", False))
    for family, source in font_sources(web).items():
        registered.setdefault(family, source)
    if getattr(page, "fonts", None) != registered:
        try:
            page.fonts = registered
        except AttributeError:  # 测试替身 / 探针里的鸭子类型页面：能读不能写
            pass
    return registered


def apply_fonts(page: ft.Page, family: str | None = None) -> str:
    """记录页面平台、登记随包字体，返回正文字体族。

    平台决定**回退链**（:func:`get_body_font_config`），登记决定**首选字体能不
    能用**，两件事都必须在首帧之前做：``Theme`` 与各文本样式要共用同一组族名。
    ``family`` 可用于返回应用显式指定的字体（主题状态里的覆盖值）。
    """
    global _platform
    _platform = (
        "web" if getattr(page, "web", False) else getattr(page, "platform", None)
    )
    install_weight_hook()
    register_fonts(page)
    if family:
        return family
    return active_family()


# ---------------------------------------------------------------------------
# 字重钩子：写 ``weight`` 就能拿到粗体字面，不必在每一处文字上写族名
# ---------------------------------------------------------------------------
#: 钩子只装一次。重复安装等于把 ``before_update`` 套两层，纯属浪费。
_hook_installed = False


def _bolden_style(style: ft.TextStyle) -> None:
    """样式里够粗却没指定字体族（或指定的是随包正文族）时，改成 Bold 族。

    显式指定了别的族（等宽、应用自己的字体）一律不动 —— 框架只补"没写"和
    "写的是自己的正文族"这两种。
    """
    family = getattr(style, "font_family", None)
    if family is not None and family != BODY_FAMILY:
        return
    if not is_bold_weight(getattr(style, "weight", None)):
        return
    style.font_family = BOLD_FAMILY
    if not getattr(style, "font_family_fallback", None):
        style.font_family_fallback = body_font_fallback()


def _bolden_text(text: ft.Text) -> None:
    """``ft.Text`` 顶层 ``weight`` / ``style.weight`` 都算数。

    走 ``before_update`` 而不是 ``__init__`` 有两个原因：一是控制实例在
    ``__init__`` 之后就被冻结，属性写不进去，而 flet 在调 ``before_update``
    前会临时解冻（见 ``BaseControl._before_update_safe``）；二是用户可以在
    构造之后才改字重，钩子要在**下发之前**最后看一眼。

    顶层属性在 Flutter 侧**压过** ``style``，所以顶层字重变细时要把样式里的
    Bold 族拉回 Regular —— 否则会出现"粗字面配细字重"，字还是粗的。
    """
    style = getattr(text, "style", None)
    own_family = getattr(text, "font_family", None)
    family = own_family or getattr(style, "font_family", None)
    if family is not None and family not in (BODY_FAMILY, BOLD_FAMILY):
        return  # 等宽族 / 应用自己的字体：不插手
    weight = getattr(text, "weight", None) or getattr(style, "weight", None)
    bold = is_bold_weight(weight)
    if family is None and not bold:
        return  # 没写族也不够粗：交给主题，不必显式写一遍 Regular
    wanted = BOLD_FAMILY if bold else BODY_FAMILY
    if own_family != wanted:
        text.font_family = wanted
    if wanted == BOLD_FAMILY and not getattr(text, "font_family_fallback", None):
        text.font_family_fallback = body_font_fallback()


def _bolden_span(span: ft.TextSpan) -> None:
    """``TextSpan`` 只有 ``style`` 一个入口（富文本里的加粗片段走这里）。"""
    style = getattr(span, "style", None)
    if style is not None:
        _bolden_style(style)


def _wrap_before_update(cls: type, hook: Callable[[ft.Control], None]) -> None:
    """给控件类的 ``before_update`` 追加一步，保留原来的实现。"""
    original = cls.before_update

    def before_update(self) -> None:
        original(self)
        hook(self)

    before_update.__name__ = "before_update"
    before_update.__qualname__ = f"{cls.__name__}.before_update"
    cls.before_update = before_update


def install_weight_hook() -> bool:
    """安装"按字重自动落到 Bold 字面"的全局钩子，幂等。

    三个入口都要接：``TextStyle``（样式对象本身，覆盖主题槽位与控件内建样式）、
    ``ft.Text``（裸写 ``weight=`` 的那几百处）、``ft.TextSpan``（富文本片段）。

    装不上（flet 内部结构变了）时只记一条警告并返回 ``False``：界面退回
    "粗体不粗"的旧观感，而不是让应用起不来。

    Returns:
        是否已生效。
    """
    global _hook_installed
    if _hook_installed:
        return True
    try:
        original_init = ft.TextStyle.__init__

        def __init__(self, *args: object, **kwargs: object) -> None:
            original_init(self, *args, **kwargs)
            _bolden_style(self)

        __init__.__qualname__ = "TextStyle.__init__"
        ft.TextStyle.__init__ = __init__

        _wrap_before_update(ft.Text, _bolden_text)
        _wrap_before_update(ft.TextSpan, _bolden_span)
    except Exception as err:  # noqa: BLE001 —— 钩子失败绝不能连累应用启动
        logger.warning("粗体钩子装不上，标题将退回 Regular 字面：%s", err)
        return False
    _hook_installed = True
    return True


#: 装完即用：``import ui`` 之后不必等首帧，写 ``weight=`` 就是粗体字面。
install_weight_hook()
