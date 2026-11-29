"""图标目录：构建、语义分类与检索 —— 只有数据与纯函数，没有控件。

这份逻辑提取自仓库根目录的 ``flet-icons/`` 演示程序（浏览、搜索、分类、复制），
搬进文档站时补了两件事：

1. **可复算** —— 分类词表、变体后缀、计数全部来自 flet 运行时，页面上的
   “8,825 / 1,322”不是写死的文案，换 flet 版本后重跑即对得上；
2. **可测试** —— 本模块不 import ``ui`` 的控件层，``scripts/_icons_logic.py``
   能在无窗口环境里把分类、检索、变体逐条断言完。

与 flet-icons 的关系：那边是独立小应用，继续保留；这里是文档站的唯一实现，
不反向依赖。改动分类词表时两处不会自动同步 —— 站点以本文件为准。
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from typing import Final

import flet as ft

# ---------------------------------------------------------------------------
# 图标集
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class IconSet:
    """一套图标：命名空间、常量前缀与展示名。"""

    key: str
    label_key: str
    #: 复制出去的常量前缀（``ft.Icons`` / ``ft.CupertinoIcons``）
    scope: str
    #: flet 里承载常量的命名空间对象
    namespace: object


ICON_SETS: Final[tuple[IconSet, ...]] = (
    IconSet("material", "icon.set.material", "ft.Icons", ft.Icons),
    IconSet("cupertino", "icon.set.cupertino", "ft.CupertinoIcons", ft.CupertinoIcons),
)

_SET_BY_KEY: Final[dict[str, IconSet]] = {spec.key: spec for spec in ICON_SETS}


def icon_set(key: str) -> IconSet:
    return _SET_BY_KEY[key]


@dataclass(frozen=True, slots=True)
class IconEntry:
    """一个图标常量。``key`` 是复制到剪贴板的完整写法。"""

    name: str
    scope: str
    category: str
    icon: ft.IconData

    @property
    def key(self) -> str:
        return f"{self.scope}.{self.name}"


# ---------------------------------------------------------------------------
# 语义分类
# ---------------------------------------------------------------------------
#: 浏览用的类别顺序。``other`` 兜底，必须最后。
CATEGORY_KEYS: Final[tuple[str, ...]] = (
    "communication",
    "media",
    "commerce",
    "transport",
    "places",
    "people",
    "accessibility",
    "life",
    "nature",
    "time",
    "work",
    "data",
    "computer",
    "system",
    "actions",
    "other",
)

#: 类别 → 名称里的语义词。整词命中（``chat_bubble`` 的 ``chat``）或带下划线的
#: 词根命中（``airplanemode_active``）都算；先列出的类别优先。
CATEGORY_TERMS: Final[dict[str, frozenset[str]]] = {
    "communication": frozenset(
        {
            "announcement", "broadcast", "call", "chat", "comment", "comments",
            "contact", "contacts", "dialer", "dialpad", "duo", "email", "fax",
            "feedback", "forum", "inbox", "mail", "message", "mic", "microphone",
            "notification", "phone", "sms", "support", "voice", "voicemail",
        }
    ),
    "media": frozenset(
        {
            "airplay", "album", "amp", "animation", "art", "aspect_ratio",
            "audio", "audiotrack", "blur", "branding", "burst", "camera",
            "cameraswitch", "caption", "center_focus", "closed_caption",
            "collection", "collections", "colorize", "deblur", "dehaze",
            "dirty_lens", "earbud", "eject", "equalizer", "exposure", "explicit",
            "fast_forward", "fast_rewind", "film", "gallery", "headphone",
            "headphones", "image", "movie", "mp", "music", "pause", "photo",
            "play", "playlist", "podcast", "radio", "speaker", "stories", "tv",
            "video", "videocam", "volume",
        }
    ),
    "commerce": frozenset(
        {
            "ad_units", "ads_click", "atm", "balance", "barcode", "bank", "card",
            "cart", "cash", "checkout", "coin", "contactless", "corporate",
            "credit", "currency", "discount", "euro", "finance", "giftcard",
            "loyalty", "money", "payment", "point", "pos", "price", "purchase",
            "receipt", "savings", "sell", "shopping", "store", "wallet",
        }
    ),
    "transport": frozenset(
        {
            "airline", "airlines", "airplane", "airplanemode", "airport", "bike",
            "bicycle", "boat", "bus", "car", "charging_station", "commute",
            "connecting_airports", "departure_board", "directions", "drive",
            "elevator", "escalator", "ev_station", "flight", "moped",
            "motorcycle", "pedestrian", "railway", "rickshaw",
            "road", "route", "scooter", "ship", "skiing", "subway", "taxi",
            "traffic", "train", "tram", "transit", "truck", "vehicle", "walk",
        }
    ),
    "places": frozenset(
        {
            "anchor", "apartment", "attractions", "beenhere", "castle", "church",
            "compass", "domain", "east", "explore", "fence", "flag", "gps",
            "landmark", "location", "map", "marker", "museum", "navigation",
            "pin", "place", "public", "signpost", "terrain", "west",
        }
    ),
    "people": frozenset(
        {
            "account", "back_hand", "ballot", "boy", "diversity",
            "elderly", "emoji", "face", "family", "female", "girl", "group",
            "man", "people", "person", "profile", "social", "supervisor",
            "woman",
        }
    ),
    "accessibility": frozenset(
        {
            "accessible", "accessibility", "assist", "blind", "braille", "deaf",
            "hearing", "mobility", "sign_language", "walker", "wheelchair",
        }
    ),
    "life": frozenset(
        {
            "agriculture", "all_inclusive", "baby_changing_station", "backpack",
            "balcony", "bath", "bathroom", "bathtub", "bed", "bedroom", "blender",
            "blinds", "book", "bungalow", "cabin", "cake", "casino",
            "bento", "bloodtype", "chair", "chalet", "checkroom", "child",
            "clean", "cleaning", "coffee", "cookie", "cook", "coronavirus",
            "cottage", "countertop", "crib", "cruelty_free", "curtain",
            "curtains", "deck", "dining", "door", "doorbell", "drink", "dry",
            "egg", "fastfood", "festival", "fitness", "food", "furniture",
            "grocery", "health", "home", "hotel", "house", "kitchen",
            "local_cafe", "local_dining", "medical", "pet", "restaurant",
            "school", "shower", "spa", "sport", "sports", "yard",
        }
    ),
    "nature": frozenset(
        {
            "ac_unit", "air", "beach", "biotech", "bolt", "cloud", "cloudy",
            "climate", "co2", "compost", "cyclone", "eco", "energy", "fire",
            "forest", "landscape", "nature", "park", "plant", "rain", "snow",
            "snowing", "sun", "sunny", "tree", "water", "weather", "wind",
        }
    ),
    "time": frozenset(
        {
            "alarm", "alarms", "bedtime", "calendar", "date", "event", "history",
            "hourglass", "schedule", "time", "timer", "watch",
        }
    ),
    "work": frozenset(
        {
            "all_inbox", "approval", "archive", "architecture", "article",
            "assignment", "attachment", "attribution", "book", "bookmark",
            "bookmarks", "briefcase", "business", "carpenter", "cases",
            "checklist", "clipboard", "class", "co_present", "commit",
            "construction", "content", "conveyor", "copy", "desk", "design",
            "description", "document", "download", "draft", "draw",
            "dynamic_form", "engineering", "extension", "factory", "file",
            "folder", "office", "paste", "print", "save", "task", "work",
        }
    ),
    "data": frozenset(
        {
            "addchart", "analytics", "assessment", "batch_prediction",
            "calculate", "chart", "data", "dataset", "dashboard", "difference",
            "donut", "graph", "insights", "poll", "query", "statistics",
            "table", "trending",
        }
    ),
    "computer": frozenset(
        {
            "adb", "android", "api", "app", "apps", "apple", "assistant",
            "bluetooth", "browser", "cable", "cast", "cell", "chip", "chrome",
            "code", "computer", "cpu", "css", "developer", "device", "devices",
            "desktop", "disc", "dns", "dock", "hardware", "keyboard", "laptop",
            "memory", "monitor", "mouse", "network", "scanner", "smartphone",
            "software", "storage", "tablet", "terminal", "usb", "web", "wifi",
            "window",
        }
    ),
    "system": frozenset(
        {
            "admin", "aod", "auto_mode", "autorenew", "backup", "badge", "battery",
            "brightness", "block", "bug", "build", "cached", "cancel",
            "circle_notifications", "contrast", "copyright", "crisis_alert",
            "dark_mode", "dangerous", "density", "disable", "disturb",
            "disabled", "emergency", "encrypt", "fingerprint", "key", "lock",
            "login", "logout", "password", "power", "privacy", "refresh",
            "restart", "scan", "security", "settings", "shield", "sync", "tune",
            "update", "visibility",
        }
    ),
    "actions": frozenset(
        {
            "add", "adjust", "align", "all_out", "arrow", "auto_awesome",
            "auto_fix", "backspace", "border", "brush", "category", "change",
            "check", "chevron", "circle", "clear", "close", "color", "compare",
            "compress", "create", "crop", "cut", "delete", "deselect", "done",
            "drag", "edit", "error", "expand", "filter", "help", "info",
            "link", "more", "open", "remove", "search", "select", "share",
            "sort", "star", "undo", "warning",
        }
    ),
}

#: 类别展示用的小图标（仅 Material 一套；逻辑测试会断言全部存在）。
CATEGORY_ICONS: Final[dict[str, ft.IconData]] = {
    "communication": ft.Icons.CHAT_BUBBLE_OUTLINE,
    "media": ft.Icons.PLAY_CIRCLE_OUTLINE,
    "commerce": ft.Icons.SHOPPING_BAG_OUTLINED,
    "transport": ft.Icons.DIRECTIONS_CAR_OUTLINED,
    "places": ft.Icons.PLACE_OUTLINED,
    "people": ft.Icons.PEOPLE_OUTLINE,
    "accessibility": ft.Icons.ACCESSIBILITY_NEW,
    "life": ft.Icons.HOME_OUTLINED,
    "nature": ft.Icons.ECO_OUTLINED,
    "time": ft.Icons.SCHEDULE,
    "work": ft.Icons.WORK_OUTLINE,
    "data": ft.Icons.INSIGHTS,
    "computer": ft.Icons.COMPUTER_OUTLINED,
    "system": ft.Icons.SECURITY,
    "actions": ft.Icons.TOUCH_APP,
    "other": ft.Icons.MORE_HORIZ,
}


def categorize(name: str) -> str:
    """按名字里的语义词归类；先列出的类别优先，未命中归 ``other``。"""
    normalized = name.lower()
    terms = set(normalized.split("_"))
    for category in CATEGORY_KEYS:
        category_terms = CATEGORY_TERMS.get(category)
        if not category_terms:
            continue
        if terms & category_terms or any(
            "_" in term and term in normalized for term in category_terms
        ):
            return category
    return "other"


# ---------------------------------------------------------------------------
# 目录构建与检索
# ---------------------------------------------------------------------------


@cache
def catalog(set_key: str) -> tuple[IconEntry, ...]:
    """某个图标集的全部常量，按名称排序。

    构建一次（``dir`` + 取属性，约 20ms）后由 ``cache`` 复用 —— 搜索、
    换分类、切标签都只是在同一个元组上做字符串过滤。
    """
    spec = icon_set(set_key)
    return tuple(
        IconEntry(
            name=name,
            scope=spec.scope,
            category=categorize(name),
            icon=getattr(spec.namespace, name),  # type: ignore[arg-type]
        )
        for name in sorted(
            name for name in dir(spec.namespace) if name.isupper() and not name.startswith("_")
        )
    )


def category_counts(entries: tuple[IconEntry, ...]) -> dict[str, int]:
    """每个类别的数量（没有命中的类别记 0，保证 16 项齐全）。"""
    counts = dict.fromkeys(CATEGORY_KEYS, 0)
    for entry in entries:
        counts[entry.category] += 1
    return counts


def _query_terms(query: str) -> tuple[str, ...]:
    """检索词：``*`` 表示不过滤；其余按空格分词、全部命中才算匹配。"""
    if "*" in query:
        return ()
    return tuple(query.upper().split())


def search(
    entries: tuple[IconEntry, ...],
    query: str = "",
    category: str = "all",
) -> tuple[IconEntry, ...]:
    """在一份目录里按关键词与类别过滤。

    关键词是**子串**（``chat`` 命中 ``CHAT_BUBBLE``），空格分词后是 AND 关系；
    空关键词与 ``*`` 都返回全部。结果保持目录原有顺序（按名称）。
    """
    terms = _query_terms(query)
    return tuple(
        entry
        for entry in entries
        if (category == "all" or entry.category == category)
        and all(term in entry.name for term in terms)
    )


# ---------------------------------------------------------------------------
# 命名变体
# ---------------------------------------------------------------------------
#: Material 的风格后缀。空串是填充（Filled），也是许多图标的默认写法。
VARIANT_STYLES: Final[tuple[tuple[str, str], ...]] = (
    ("", "filled"),
    ("_OUTLINED", "outlined"),
    ("_ROUNDED", "rounded"),
    ("_SHARP", "sharp"),
)

#: 变体展示优先挑这些常见语义；页面再按“四档是否齐全”过滤一遍。
FEATURED_FAMILIES: Final[tuple[str, ...]] = (
    "HOME",
    "SEARCH",
    "STAR",
    "FAVORITE",
    "PERSON",
    "SETTINGS",
)


@cache
def variants(
    base: str, set_key: str = "material"
) -> tuple[tuple[str, IconEntry | None], ...]:
    """某语义在四种风格下的真实常量；不存在的风格返回 ``None``。

    演示只画 ``None`` 之外的格子，所以不会出现“文档里有、代码里没有”的图标。
    """
    by_name = {entry.name: entry for entry in catalog(set_key)}
    base_name = base.upper()
    return tuple(
        (style, by_name.get(base_name + suffix)) for suffix, style in VARIANT_STYLES
    )


__all__ = [
    "CATEGORY_ICONS",
    "CATEGORY_KEYS",
    "CATEGORY_TERMS",
    "FEATURED_FAMILIES",
    "ICON_SETS",
    "VARIANT_STYLES",
    "IconEntry",
    "IconSet",
    "catalog",
    "categorize",
    "category_counts",
    "icon_set",
    "search",
    "variants",
]