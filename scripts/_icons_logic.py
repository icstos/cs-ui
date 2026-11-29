"""图标目录、检索与站点接入的契约测试（不需要窗口）。

这一页的主演示是“现算”的：分类、计数、变体都来自正在运行的 flet。所以测试也
按可复算的方式写：

1. **目录与分类** —— 常量个数与 ``dir(ft.Icons)`` 对得上，16 个类别的计数之和
   等于总数，类别图标全部真实存在；
2. **检索语义** —— ``*`` / 空串返回全集、空格分词是 AND、类别过滤只留本类；
   这些是页面文案里承诺过的行为，改坏了用户会先发现；
3. **变体** —— 四档风格只画真实存在的常量，常见语义必须四档齐全；
4. **站点耦合** —— 路由、指南分组、前后页顺序、正文与页面文案键、截图路由。

用法::

    python scripts/_icons_logic.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts")]

import flet as ft  # noqa: E402

from docs import icon_catalog as ic  # noqa: E402
from docs.blocks import Bullets, Callout, Demo, Heading, Prose, Split  # noqa: E402
from docs.content import DOCS  # noqa: E402
from docs.content.guides import ICONS  # noqa: E402
from docs.site import PAGES, page_after, page_before  # noqa: E402

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: {got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def check_true(name: str, value: object) -> None:
    check(name, bool(value), True)


# ---------------------------------------------------------------------------
# 目录与分类
# ---------------------------------------------------------------------------
material = ic.catalog("material")
cupertino = ic.catalog("cupertino")

check("Material 常量数", len(material), len([n for n in dir(ft.Icons) if n.isupper()]))
check(
    "Cupertino 常量数",
    len(cupertino),
    len([n for n in dir(ft.CupertinoIcons) if n.isupper()]),
)
check("分类键个数", len(ic.CATEGORY_KEYS), 16)
check("other 在最后", ic.CATEGORY_KEYS[-1], "other")
check("分类词表覆盖全部类别", set(ic.CATEGORY_TERMS), set(ic.CATEGORY_KEYS) - {"other"})
check("分类图标一一对应", set(ic.CATEGORY_ICONS), set(ic.CATEGORY_KEYS))
check_true(
    "分类图标都是 IconData",
    all(isinstance(value, ft.IconData) for value in ic.CATEGORY_ICONS.values()),
)

counts = ic.category_counts(material)
check("分类计数键齐全", tuple(counts), ic.CATEGORY_KEYS)
check("分类计数之和等于总数", sum(counts.values()), len(material))
check("类别可检索数一致", len(ic.search(material, "", "communication")), counts["communication"])

check("CHAT 归通信", ic.categorize("CHAT"), "communication")
check("AIRPLANEMODE_ACTIVE 归交通", ic.categorize("AIRPLANEMODE_ACTIVE"), "transport")
check("HOME 归生活", ic.categorize("HOME"), "life")
check("顺序优先：PHONE_ANDROID 归通信", ic.categorize("PHONE_ANDROID"), "communication")
check("无语义归其他", ic.categorize("ZZZ_UNKNOWN"), "other")
check("大小写不敏感", ic.categorize("chat"), ic.categorize("CHAT"))

check("常量全名带前缀", material[0].key, f"ft.Icons.{material[0].name}")
check("Cupertino 常量前缀", cupertino[0].key, f"ft.CupertinoIcons.{cupertino[0].name}")
check_true(
    "目录按名称排序",
    [entry.name for entry in material] == sorted(entry.name for entry in material),
)


# ---------------------------------------------------------------------------
# 检索语义
# ---------------------------------------------------------------------------
check("星号返回全集", len(ic.search(material, "*")), len(material))
check("空关键词返回全集", len(ic.search(material, "")), len(material))
check("空白关键词返回全集", len(ic.search(material, "   ")), len(material))
check("子串命中 CHAT", "CHAT" in [e.name for e in ic.search(material, "chat")], True)
check_true(
    "检索大小写不敏感",
    [e.name for e in ic.search(material, "cHaT")]
    == [e.name for e in ic.search(material, "CHAT")],
)

multi = ic.search(material, "home outlined")
check_true(
    "空格分词是 AND",
    multi and all("HOME" in e.name and "OUTLINED" in e.name for e in multi),
)
check_true("AND 比单词更窄", len(multi) < len(ic.search(material, "home")))

communication = ic.search(material, "", "communication")
check_true("类别过滤只留本类", all(e.category == "communication" for e in communication))
check("未知类别为空", len(ic.search(material, "", "no-such-category")), 0)
check_true(
    "搜索结果保持目录顺序",
    ic.search(material, "chat") == tuple(e for e in material if "CHAT" in e.name),
)


# ---------------------------------------------------------------------------
# 命名变体
# ---------------------------------------------------------------------------
home = ic.variants("HOME")
check("风格顺序", [style for style, _entry in home], ["filled", "outlined", "rounded", "sharp"])
check(
    "HOME 四档齐全",
    [entry.name if entry else None for _style, entry in home],
    ["HOME", "HOME_OUTLINED", "HOME_ROUNDED", "HOME_SHARP"],
)
check(
    "不存在的语义全为 None",
    [entry for _style, entry in ic.variants("NO_SUCH_ICON_XYZ")],
    [None, None, None, None],
)
check_true(
    "常用语义四档齐全",
    all(
        all(entry is not None for _style, entry in ic.variants(base))
        for base in ic.FEATURED_FAMILIES
    ),
)
check("变体走缓存", ic.variants("HOME") is ic.variants("HOME"), True)
check("目录走缓存", ic.catalog("material") is material, True)


def _raises_key_error() -> bool:
    try:
        ic.icon_set("nope")
    except KeyError:
        return True
    return False


check("未知图标集报错", _raises_key_error(), True)


# ---------------------------------------------------------------------------
# 站点接入
# ---------------------------------------------------------------------------
check("页面已注册", PAGES["icons"].route, "/docs/icons")
check("归入指南分组", PAGES["icons"].group, "guide")
check("是文章页", PAGES["icons"].kind, "page")
check("正文已登记", "icons" in DOCS, True)
check("上一页是排版", page_before("/docs/icons").key, "typography")
check("下一页是主题", page_after("/docs/icons").key, "theming")


def _doc_keys(blocks: tuple) -> list[str]:
    keys: list[str] = []
    for block in blocks:
        if isinstance(block, (Heading, Prose)):
            keys.append(block.key)
        elif isinstance(block, Bullets):
            keys.extend(block.keys)
        elif isinstance(block, Callout):
            keys.append(block.body_key)
            if block.title_key:
                keys.append(block.title_key)
        elif isinstance(block, Demo):
            keys.extend(key for key in (block.title_key, block.hint_key) if key)
        elif isinstance(block, Split):
            keys.extend(_doc_keys(block.left))
    return keys


#: 浏览器等交互件里直接调用的文案键（事件里取不到 DOM，只能显式登记）。
UI_KEYS = (
    "nav.icons.title",
    "nav.icons.desc",
    "icon.search.hint",
    "icon.search.clear",
    "icon.category",
    "icon.category.all",
    "icon.count",
    "icon.empty",
    "icon.empty_hint",
    "icon.load_more",
    "icon.copied",
    "icon.copy_hint",
    "icon.categories.note",
    "icon.set.material",
    "icon.set.cupertino",
    *(f"icon.cat.{key}" for key in ic.CATEGORY_KEYS),
    *(f"icon.style.{style}" for _suffix, style in ic.VARIANT_STYLES),
)

PACKS = {}
for code in ("zh_CN", "zh_TW", "en_US"):
    PACKS[code] = json.loads(
        (ROOT / "docs" / "i18n" / "site" / f"{code}.json").read_text(encoding="utf-8")
    )

sizes = {code: len(table) for code, table in PACKS.items()}
check("三语键数一致", len(set(sizes.values())), 1)

used = _doc_keys(ICONS) + list(UI_KEYS)
for code, table in PACKS.items():
    missing = [key for key in used if key not in table]
    check(f"{code} 无缺键", missing, [])
    title = table["nav.icons.title"]
    check_true(
        f"{code} 标题可读", title.strip() and title != "nav.icons.title"
    )

check("英文与中文确有差异", PACKS["en_US"]["nav.icons.title"] != PACKS["zh_CN"]["nav.icons.title"], True)
check(
    "章节标题都进目录",
    [block.key for block in ICONS if isinstance(block, Heading)],
    ["icon.sets.title", "icon.families.title", "icon.categories.title", "icon.performance.title"],
)

from _visual_check import ROUTES, slug  # noqa: E402

check("截图路由覆盖图标页", "/docs/icons" in [route for route, _note in ROUTES], True)
check("截图文件名", slug("/docs/icons"), "docs_icons")


# ---------------------------------------------------------------------------
print()
if _fails:
    print(f"{len(_fails)} 项失败 / 共 {_passed + len(_fails)} 项")
    for line in _fails:
        print(f"  - {line}")
    raise SystemExit(1)
print(f"全部通过（{_passed} 项）")