"""docs「颜色」指南里的 Flet 命名色板：纯逻辑 + 渲染自检（不需要窗口）。

这块内容的价值全在**一个不少**：``ft.Colors`` 有 352 个成员，页面上少画一格
不会报错、也没人会在截图里数。所以把「分层要覆盖全部成员」写成断言，升级
flet 之后一跑就知道有没有新颜色被静默漏掉。

覆盖五块：

1. 覆盖性 —— 调色板 + 极值色 + 角色色三层并集等于 ``ft.Colors`` 的全部成员；
2. 族的切分 —— 19 族、``YELLOW`` 的档位顺序逐字相等；``BLUE`` 不吃掉
   ``BLUE_GREY``；无 Accent 的族（BROWN / GREY / BLUE_GREY）Accent 为空；
3. 色带 —— 主色不重复画（它已经是族名前那个圆点），档位严格由浅到深；
4. 角色分组 —— 每个角色恰好落在一组里，``ON_*`` 紧跟自己的基色；
5. 文案与渲染 —— 分组文案三语齐全，两个组件都能在渲染器上下文里构建出来。

用法::

    python scripts/_docs_palette_logic.py
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import flet as ft  # noqa: E402

from docs.content.live import (  # noqa: E402
    FAMILY_MAX_COLS,
    FAMILY_MIN_W,
    SWATCH_H,
    SWATCH_RADIUS,
    basic_groups,
    basic_names,
    flet_palette,
    flet_roles,
    palette_families,
    role_groups,
)
from _harness import build  # noqa: E402
from ui.core.i18n import load_catalogs  # noqa: E402

LANGS = ("zh_CN", "zh_TW", "en_US")
I18N_DIR = ROOT / "docs" / "i18n" / "site"
# 组件里的分组标题走 use_t()，不载入站点语言包就会把键名原样印出来。
load_catalogs(I18N_DIR)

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


def walk(control: object) -> Iterator[ft.Control]:
    stack = [control]
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
            continue
        if not isinstance(node, ft.Control):
            continue
        yield node
        for field in (
            "content",
            "controls",
            "title",
            "subtitle",
            "leading",
            "trailing",
        ):
            child = getattr(node, field, None)
            if isinstance(child, (list, ft.Control)):
                stack.append(child)


families = palette_families()
roles = role_groups()
basics = basic_names()
every = {member.name for member in ft.Colors}

# ---------------------------------------------------------------------------
section("覆盖性：三层并集 == ft.Colors 全部成员")
check("族数 19", len(families), 19)
palette_names = {name for family in families for name in family.all}
role_names = {name for group in roles for name in group.names}
check("调色板 + 角色 + 极值 = 全部", palette_names | role_names | set(basics), every)
check("三层互不重叠", len(palette_names) + len(role_names) + len(basics), len(every))
check("极值色 17 个（黑 7 + 白 9 + 透明 1）", len(basics), 17)
_basic = basic_groups()
check(
    "极值色三组：黑 / 白 / 透明，并集不丢不重",
    (tuple(key for key, _ in _basic), sorted(n for _, names in _basic for n in names)),
    (("black", "white", "none"), sorted(basics)),
)
check("白族单独一组（它的透明度档要压在深底上才看得见）", len(dict(_basic)["white"]), 9)

# ---------------------------------------------------------------------------
section("族的切分：档位顺序与前缀粘连")
yellow = next(family for family in families if family.name == "YELLOW")
check(
    "YELLOW 的明度档（主色在最前）",
    yellow.steps,
    (
        "YELLOW",
        "YELLOW_50",
        "YELLOW_100",
        "YELLOW_200",
        "YELLOW_300",
        "YELLOW_400",
        "YELLOW_500",
        "YELLOW_600",
        "YELLOW_700",
        "YELLOW_800",
        "YELLOW_900",
    ),
)
check(
    "YELLOW 的 Accent 档",
    yellow.accents,
    (
        "YELLOW_ACCENT",
        "YELLOW_ACCENT_100",
        "YELLOW_ACCENT_200",
        "YELLOW_ACCENT_400",
        "YELLOW_ACCENT_700",
    ),
)
blue = next(family for family in families if family.name == "BLUE")
check(
    "BLUE 不吃掉 BLUE_GREY",
    [name for name in blue.all if name.startswith("BLUE_GREY")],
    [],
)
check(
    "BLUE_GREY 自成一族",
    next(family for family in families if family.name == "BLUE_GREY").steps[0],
    "BLUE_GREY",
)
check(
    "无 Accent 的族",
    [family.name for family in families if not family.accents],
    ["BROWN", "GREY", "BLUE_GREY"],
)
check("族名展示：下划线换空格并首字母大写", blue.label, "Blue")

# ---------------------------------------------------------------------------
section("色带：主色不重复，档位由浅到深")
check(
    "色带不含主色本身",
    "YELLOW" in yellow.ladder,
    False,
)
check("色带长度 = 10 档", len(yellow.ladder), 10)
check(
    "色带起点是 50、终点是 900",
    (yellow.ladder[0], yellow.ladder[-1]),
    ("YELLOW_50", "YELLOW_900"),
)
check(
    "每族色带里的序号严格递增",
    all(
        [int(name.rsplit("_", 1)[1]) for name in family.ladder]
        == sorted(int(name.rsplit("_", 1)[1]) for name in family.ladder)
        for family in families
    ),
    True,
)
check(
    "每族色带都能反查回本族",
    all(
        name.startswith(family.name + "_")
        for family in families
        for name in family.ladder
    ),
    True,
)

# ---------------------------------------------------------------------------
section("角色分组：一个不漏，ON_* 挨着基色")
check("角色总数 46", sum(len(group.names) for group in roles), 46)
check(
    "没有 misc 兜底组（说明全部角色都归了类）",
    [group.key for group in roles],
    ["accent", "surface", "outline", "overlay", "error", "inverse"],
)
surface = next(group for group in roles if group.key == "surface")
check(
    "表面组以 SURFACE / ON_SURFACE 开头",
    surface.names[:2],
    ("SURFACE", "ON_SURFACE"),
)
accent_group = next(group for group in roles if group.key == "accent")
check(
    "主色组里 base 在 on-* 之前",
    accent_group.names[:2],
    ("PRIMARY", "ON_PRIMARY"),
)
check(
    "改色是否随主题解析：角色名在 ft.Colors 里",
    all(name in every for group in roles for name in group.names),
    True,
)
check(
    "极值色顺序：黑 → 白 → 透明",
    (basics[0][:5], basics[-2][:5], basics[-1]),
    ("BLACK", "WHITE", "TRANSPARENT"),
)


def _opacity(name: str) -> int:
    """``BLACK_26`` → 26；纯 ``BLACK`` / ``WHITE`` → 100（没有后缀就是全不透明）。"""
    tail = name.split("_", 1)[1] if "_" in name else ""
    return int(tail) if tail.isdigit() else 100


check(
    "黑族按不透明度递增，纯黑压在最后",
    [_opacity(name) for name in basics if name.startswith("BLACK")],
    [12, 26, 38, 45, 54, 87, 100],
)
check(
    "白族按不透明度递增，纯白压在最后",
    [_opacity(name) for name in basics if name.startswith("WHITE")],
    [10, 12, 24, 30, 38, 54, 60, 70, 100],
)

# ---------------------------------------------------------------------------
section("文案：分组的说明三语齐全")
catalogs = {
    lang: json.loads((I18N_DIR / f"{lang}.json").read_text(encoding="utf-8"))
    for lang in LANGS
}
group_keys = [f"color.roles.group.{group.key}" for group in roles]
check(
    "分组文案都有中文",
    [key for key in group_keys if not catalogs["zh_CN"].get(key)],
    [],
)
check(
    "分组文案三语键集一致",
    [lang for lang in LANGS if any(key not in catalogs[lang] for key in group_keys)],
    [],
)
check(
    "标题与说明三语齐全",
    [
        lang
        for lang in LANGS
        for key in (
            "color.palette.title",
            "color.palette.desc",
            "color.roles.index.desc",
        )
        if not catalogs[lang].get(key)
    ],
    [],
)

# ---------------------------------------------------------------------------
section("渲染：两个组件都能构建，且把每一格都画出来")
palette_control = build(flet_palette)
roles_control = build(flet_roles)
check("色板是一棵树（不是占位）", isinstance(palette_control, ft.Control), True)
check(
    "色块总数 = 全部色带档位 + 极值色",
    sum(
        1
        for node in walk(palette_control)
        if isinstance(node, ft.Container)
        and node.tooltip in every
        and node.height == SWATCH_H
    ),
    sum(len(family.ladder) + len(family.accents) for family in families) + len(basics),
)
shown = {
    node.value
    for node in walk(roles_control)
    if isinstance(node, ft.Text) and isinstance(node.value, str)
}
# 组件里还有六条分组标题（「表面」「边框」…），它们不是角色名，比之前先摘掉。
captions = {catalogs["zh_CN"][key] for key in group_keys}
check("角色全表把每个角色都印了一遍", role_names - shown, set())
check("角色全表没有多印不存在的名字", shown - captions - role_names, set())

# ---------------------------------------------------------------------------
section("可辨性下限：色块不能被改小")
# 一行最宽的那一族要挤下 10 明度 + 1 竖线 + 5 Accent。这里把“最窄情况下每格多宽”
# 算出来并卡住下限 —— 以后有人为了“放得下”去缩格子，这条会直接红。
_cells = max(len(f.ladder) + len(f.accents) for f in families)
_gaps = (_cells - 1) * 3  # 色块间距（_family_card 里的 spacing=3）
_cell_w = (FAMILY_MIN_W - 1 - _gaps) / _cells
check("色块高度 ≥ 32px", SWATCH_H >= 32, True)
check(f"最窄列宽下每格 ≥ 20px（实算 {_cell_w:.1f}px）", round(_cell_w, 1) >= 20, True)
check("族最多占 2 列（3 列时每格会缩到 13px）", FAMILY_MAX_COLS <= 2, True)
check(
    "极值色格与族色带同高（同行不错落）",
    {
        node.height
        for node in walk(palette_control)
        if isinstance(node, ft.Container)
        and node.tooltip in every
        and node.border_radius == SWATCH_RADIUS  # 排除族名前的小圆点
    },
    {SWATCH_H},
)

# ---------------------------------------------------------------------------
print()
if _fails:
    print(f"FAILED {len(_fails)} / {_passed + len(_fails)}")
    for line in _fails:
        print(f"  - {line}")
    sys.exit(1)
print(f"全部 {_passed} 项通过")
