"""颜色选择器的纯逻辑：颜色数学、色值解析、预设色板与面板几何。

这一层不碰控件树，也不持有状态；输入是分量 / 颜色串 / 参数，输出是确定的
数值、字符串、列表或元组。``color_picker.py``（状态机）与
``_color_picker_view.py``（视图）都从这里取数，单测与 Agent 也可以直接
import 这些函数复算。

三件套分工：本模块（纯逻辑）→ ``_color_picker_view.py``（视图）→
``_color_picker_spec.py``（SPEC）；公开模块 ``color_picker.py`` 持有状态机并
统一 re-export 公开名字（``parse_color`` / ``hex6`` / ``native_color`` …）。
"""

from __future__ import annotations

import colorsys
import re
from collections.abc import Sequence
from typing import cast

import flet as ft

from ui.core.tokens import RADIUS

__all__ = [
    "DEFAULT_PRESETS",
    "alpha_from_point",
    "alpha_thumb_left",
    "formatted_hex",
    "hex6",
    "hex8",
    "hsl_to_rgb",
    "hsv_to_rgb",
    "hue_from_point",
    "hue_track_height",
    "hue_thumb_top",
    "native_color",
    "normalize_presets",
    "number_specs",
    "panel_height",
    "parse_color",
    "preset_height",
    "rgb_to_hsl",
    "rgb_to_hsv",
    "sv_from_point",
    "sv_thumb_xy",
    "with_channel",
]


# ---------------------------------------------------------------------------
# 面板尺寸与常量
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 面板尺寸
# ---------------------------------------------------------------------------
PANEL_W = 300  # 面板总宽
PANEL_PAD = 12  # 面板内边距
PANEL_BORDER = 1  # 面板描边
INNER_W = PANEL_W - PANEL_PAD * 2 - PANEL_BORDER * 2  # 面板内容宽 = 274

STRIP_W = 16  # 色相条宽
STRIP_GAP = 10  # 色相条与 SV 取色区的水平间距
ALPHA_H = 16  # 透明度条高
ALPHA_GAP = 10  # 透明度条与 SV 取色区的垂直间距
SV_H = 146  # SV 取色区高
SV_W = INNER_W - STRIP_W - STRIP_GAP  # SV 取色区宽 = 248

PANEL_RADIUS = RADIUS["md"]  # 取色区 / 色条圆角
CHIP_RADIUS = RADIUS["sm"]  # 小色块圆角
CURSOR = 14  # SV 光标直径
THUMB = 4  # 色条滑块厚度

ROW_GAP = 10  # 面板内的主要行距
ROW_H = 32  # 十六进制行 / 数值行高
COMPARE_W = 84  # 原 / 新对比块宽
FMT_W = 46  # 数值记法切换按钮宽
FOOTER_H = 36  # 页脚高

PRESET_COLS = 12  # 预设色板默认列数
PRESET_GAP = 4  # 预设色块间距

#: 十六进制输入框放行的字符（其余一律被 InputFilter 挡在门外）。
_HEX_ALLOWED = r"[0-9a-fA-F#x,\.]"

#: 默认色：面板在"当前没有值"时从它起步。
DEFAULT_COLOR = "#1F6FEB"

#: 连 ``default`` 都解析不了时的最后兜底（中性蓝）。
_FALLBACK = (31, 111, 235, 255)

#: 色相条渐变：7 个等距锚点绕色环一圈（0° → 360° 回到红）。
_HUE_STOPS = (
    "#FF0000",
    "#FFFF00",
    "#00FF00",
    "#00FFFF",
    "#0000FF",
    "#FF00FF",
    "#FF0000",
)

#: 数值三件套的记法顺序（点右上角按钮往后走一格，循环）。
_FORMATS = ("rgb", "hsl")

#: ``hex_alpha`` 的合法取值：``"last"`` = CSS ``#RRGGBBAA``；
#: ``"first"`` = flet / Flutter ``#AARRGGBB``。
_HEX_ORDERS = ("last", "first")

#: 预设色板默认四行：灰阶 / 主色 / 浅色 / 深色。
#: 色值取自 Ant Design 公开调色板的 day-6 / day-4 / day-7。
DEFAULT_PRESETS: tuple[tuple[str, ...], ...] = (
    (
        "#FFFFFF",
        "#FAFAFA",
        "#F5F5F5",
        "#E8E8E8",
        "#D9D9D9",
        "#C0C0C0",
        "#A6A6A6",
        "#8C8C8C",
        "#737373",
        "#595959",
        "#262626",
        "#000000",
    ),
    (
        "#F5222D",
        "#FA541C",
        "#FA8C16",
        "#FAAD14",
        "#FADB14",
        "#A0D911",
        "#52C41A",
        "#13C2C2",
        "#1890FF",
        "#2F54EB",
        "#722ED1",
        "#EB2F96",
    ),
    (
        "#FF7875",
        "#FF9C6E",
        "#FFC069",
        "#FFD666",
        "#FFF566",
        "#D3F261",
        "#95DE64",
        "#5CDBD3",
        "#69C0FF",
        "#85A5FF",
        "#B37FEB",
        "#FF85C0",
    ),
    (
        "#CF1322",
        "#D4380D",
        "#D46B08",
        "#D48806",
        "#D4B106",
        "#7CB305",
        "#389E0D",
        "#08979C",
        "#096DD9",
        "#1D39C4",
        "#531DAB",
        "#C41D7F",
    ),
)

#: ``ft.Colors`` 里那批 **Material 基础色**的十六进制值。
#:
#: 键是"去掉下划线的小写名"：``ft.Colors.LIGHT_BLUE`` → ``'lightblue'``。
#: 只收基础色（对应 Flutter 的 ``Colors.<name>``）—— 带色阶的（``RED_500``）、
#: 强调色（``RED_ACCENT``）以及 ``PRIMARY`` 这类**主题角色**在 Python 侧拿不到
#: 具体数值，统一走"原值透传"的降级路径（见模块 docstring）。
_MATERIAL: dict[str, str] = {
    "red": "#F44336",
    "pink": "#E91E63",
    "purple": "#9C27B0",
    "deeppurple": "#673AB7",
    "indigo": "#3F51B5",
    "blue": "#2196F3",
    "lightblue": "#03A9F4",
    "cyan": "#00BCD4",
    "teal": "#009688",
    "green": "#4CAF50",
    "lightgreen": "#8BC34A",
    "lime": "#CDDC39",
    "yellow": "#FFEB3B",
    "amber": "#FFC107",
    "orange": "#FF9800",
    "deeporange": "#FF5722",
    "brown": "#795548",
    "grey": "#9E9E9E",
    "gray": "#9E9E9E",
    "bluegrey": "#607D8B",
    "bluegray": "#607D8B",
    "black": "#000000",
    "white": "#FFFFFF",
}

_RGB_FN = re.compile(r"rgba?\(([^)]*)\)")
_HEX_DIGITS = re.compile(r"[0-9a-fA-F]+")

# ---------------------------------------------------------------------------
# 纯函数工具
# ---------------------------------------------------------------------------
def _clamp(value: float, lo: float, hi: float) -> float:
    """把 ``value`` 夹进 ``[lo, hi]``。"""
    if value < lo:
        return lo
    if value > hi:
        return hi
    return value


def _opt(value: object, allowed: Sequence[str], fallback: str) -> str:
    """枚举参数归一：不在 ``allowed`` 里就退回 ``fallback``。"""
    return value if value in allowed else fallback  # type: ignore[return-value]


def rgb_to_hsv(r: int, g: int, b: int) -> tuple[float, float, float]:
    """``(r, g, b)`` 0~255 → ``(h 0~360, s 0~1, v 0~1)``。"""
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    return h * 360, s, v


def hsv_to_rgb(h: float, s: float, v: float) -> tuple[int, int, int]:
    """``(h 0~360, s 0~1, v 0~1)`` → ``(r, g, b)`` 0~255。"""
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360, s, v)
    return round(r * 255), round(g * 255), round(b * 255)


def rgb_to_hsl(r: int, g: int, b: int) -> tuple[float, float, float]:
    """``(r, g, b)`` 0~255 → ``(h 0~360, s 0~1, l 0~1)``。"""
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return h * 360, s, l


def hsl_to_rgb(h: float, s: float, l: float) -> tuple[int, int, int]:
    """``(h 0~360, s 0~1, l 0~1)`` → ``(r, g, b)`` 0~255。"""
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360, l, s)
    return round(r * 255), round(g * 255), round(b * 255)


def hex6(r: int, g: int, b: int) -> str:
    """``(r, g, b)`` → ``"#RRGGBB"``（大写）。"""
    return f"#{r:02X}{g:02X}{b:02X}"


def hex8(r: int, g: int, b: int, a: int, order: str = "last") -> str:
    """``(r, g, b, a)`` → 8 位十六进制；``order`` 决定透明度在前还是在后。"""
    rgb, alpha = f"{r:02X}{g:02X}{b:02X}", f"{a:02X}"
    return f"#{alpha}{rgb}" if order == "first" else f"#{rgb}{alpha}"


def native_color(r: int, g: int, b: int, a: int = 255) -> str:
    """转成 **flet 原生色串**：不透明是 ``#RRGGBB``，带透明度是 ``#RRGGBB,0.8``。"""
    base = hex6(r, g, b)
    return base if a >= 255 else ft.Colors.with_opacity(round(a / 255, 3), base)


def parse_color(
    text: object, *, hex_alpha: str = "last"
) -> tuple[int, int, int, int] | None:
    """尽力把颜色串解析成 ``(r, g, b, a)``（分量 0~255），失败返回 ``None``。

    接受：``#RGB`` / ``#RGBA`` / ``#RRGGBB`` / 8 位十六进制（顺序由 ``hex_alpha``
    决定）、``rgb(31,111,235)`` / ``rgba(31,111,235,0.8)``（分量可带 ``%``）、
    ``ft.Colors.with_opacity`` 的产物 ``#RRGGBB,0.8``、``ft.Colors`` 里的
    Material 基础色名与 ``transparent``。
    """
    if text is None:
        return None
    if isinstance(text, ft.Colors):
        text = text.value  # 'red' / 'red500' / 'primary' …

    s = str(text).strip()
    if not s:
        return None
    low = s.lower()

    # rgb() / rgba()：串里本来就有逗号，必须排在"逗号分隔透明度"前面判。
    m = _RGB_FN.fullmatch(low)
    if m:
        parts = [p.strip() for p in m.group(1).split(",")]
        if len(parts) not in (3, 4):
            return None
        try:
            vals = [
                round(_clamp(float(p[:-1]), 0, 100) * 2.55)
                if p.endswith("%")
                else round(_clamp(float(p), 0, 255))
                for p in parts[:3]
            ]
            alpha = 255
            if len(parts) == 4:
                p = parts[3]
                if p.endswith("%"):
                    raw = _clamp(float(p[:-1]), 0, 100) / 100
                else:
                    raw = _clamp(float(p), 0, 1)
                alpha = round(raw * 255)
        except ValueError:
            return None
        return vals[0], vals[1], vals[2], alpha

    # ft.Colors.with_opacity 的产物："#RRGGBB,0.8" / "#RRGGBB,1.0"
    if "," in low:
        head, _, tail = low.rpartition(",")
        base = parse_color(head, hex_alpha=hex_alpha)
        if base is None:
            return None
        try:
            raw = float(tail)
        except ValueError:
            return None
        if raw > 1:  # 也认 0~255 的写法
            raw /= 255
        return base[0], base[1], base[2], round(_clamp(raw, 0.0, 1.0) * 255)

    if low == "transparent":
        return 0, 0, 0, 0
    named = _MATERIAL.get(low.replace("_", ""))
    if named:
        return int(named[1:3], 16), int(named[3:5], 16), int(named[5:7], 16), 255

    digits = low.removeprefix("#")
    if not _HEX_DIGITS.fullmatch(digits):
        return None
    if len(digits) == 3:
        return (
            int(digits[0] * 2, 16),
            int(digits[1] * 2, 16),
            int(digits[2] * 2, 16),
            255,
        )
    if len(digits) == 4:
        return (
            int(digits[0] * 2, 16),
            int(digits[1] * 2, 16),
            int(digits[2] * 2, 16),
            int(digits[3] * 2, 16),
        )
    if len(digits) == 6:
        return (
            int(digits[0:2], 16),
            int(digits[2:4], 16),
            int(digits[4:6], 16),
            255,
        )
    if len(digits) == 8:
        if hex_alpha == "first":  # flet / Flutter：透明在前
            return (
                int(digits[2:4], 16),
                int(digits[4:6], 16),
                int(digits[6:8], 16),
                int(digits[0:2], 16),
            )
        return (  # CSS：透明在后
            int(digits[0:2], 16),
            int(digits[2:4], 16),
            int(digits[4:6], 16),
            int(digits[6:8], 16),
        )
    return None

# ---------------------------------------------------------------------------
# 状态推导：把面板当前位置 / 参数换算成可复算的数值（状态机只负责落地）
# ---------------------------------------------------------------------------
def normalize_presets(
    presets: Sequence[str] | Sequence[Sequence[str]] | None,
    preset_cols: int | None,
) -> list[list[str]]:
    """归一预设色板为按行排列的列表。

    嵌套列表按行原样铺开；扁平列表按 ``preset_cols`` 折行（``None`` / 非正数
    用默认 12 列）；``None`` 或空返回空表（整块色板隐藏）。
    """
    if not presets:
        return []
    if isinstance(presets[0], (list, tuple)):
        rows = cast(Sequence[Sequence[str]], presets)
        return [[str(color) for color in row] for row in rows]
    cols = preset_cols if preset_cols and preset_cols > 0 else PRESET_COLS
    flat = [str(color) for color in cast(Sequence[str], presets)]
    return [flat[i : i + cols] for i in range(0, len(flat), cols)]


def preset_height(cols: int) -> int:
    """预设色块的边长：按列数把内容宽摊平，保持正方形（最少 8px）。"""
    if cols < 1:
        return 0
    return max(8, int((INNER_W - (cols - 1) * PRESET_GAP) / cols))


def hue_track_height(allow_alpha: bool) -> int:
    """色相条高：允许透明度时贯穿「SV 区 + 间距 + 透明度条」。"""
    return SV_H + (ALPHA_GAP + ALPHA_H if allow_alpha else 0)


def panel_height(allow_alpha: bool, rows: Sequence[Sequence[str]]) -> float:
    """面板高度估算 —— ``place_panel`` 靠它决定「向下弹还是向上翻」。"""
    height = float(PANEL_PAD * 2 + PANEL_BORDER * 2)
    height += hue_track_height(allow_alpha)
    height += (ROW_GAP + ROW_H) * 2  # 十六进制行 + 数值行
    if rows:
        height += ROW_GAP * 2 + 1
        height += sum(preset_height(len(row)) for row in rows)
        height += PRESET_GAP * (len(rows) - 1)
    height += ROW_GAP + 1 + FOOTER_H  # 分隔线 + 页脚
    return height


def number_specs(
    rgba: tuple[int, int, int, int],
    fmt: str,
    allow_alpha: bool,
) -> list[tuple[str, str, int, int]]:
    """数值框规格 ``(key, 前缀, 当前值, 上界)`` —— 下界恒为 0，所以只带上界。"""
    r, g, b, a = rgba
    if fmt == "hsl":
        h, s, light = rgb_to_hsl(r, g, b)
        specs = [
            ("h", "H", round(h), 360),
            ("s", "S", round(s * 100), 100),
            ("l", "L", round(light * 100), 100),
        ]
    else:
        specs = [("r", "R", r, 255), ("g", "G", g, 255), ("b", "B", b, 255)]
    if allow_alpha:
        specs.append(("a", "A", round(a / 255 * 100), 100))
    return specs


def with_channel(
    rgba: tuple[int, int, int, int],
    key: str,
    value: int,
) -> tuple[int, int, int, int]:
    """把一个数值框的新值并进当前颜色（越界自动夹回，输出恒为 4 元组）。"""
    r, g, b, a = rgba
    if key == "a":
        return r, g, b, round(_clamp(value, 0, 100) / 100 * 255)
    if key in ("r", "g", "b"):
        channel = {"r": r, "g": g, "b": b}
        channel[key] = round(_clamp(value, 0, 255))
        return channel["r"], channel["g"], channel["b"], a
    h, s, light = rgb_to_hsl(r, g, b)
    if key == "h":
        h = _clamp(value, 0, 360)
    elif key == "s":
        s = _clamp(value, 0, 100) / 100
    else:
        light = _clamp(value, 0, 100) / 100
    return (*hsl_to_rgb(h, s, light), a)


def sv_thumb_xy(h: float, s: float, v: float) -> tuple[float, float]:
    """SV 取色区光标左上角坐标（区坐标，已夹在区内）。"""
    del h  # 光标位置只由饱和度 / 明度决定；保留参数与 HSV 三元组调用对齐
    x = _clamp(s * SV_W - CURSOR / 2, 0, SV_W - CURSOR)
    y = _clamp((1 - v) * SV_H - CURSOR / 2, 0, SV_H - CURSOR)
    return x, y


def hue_thumb_top(h: float, track_h: float) -> float:
    """色相条滑块的上边距（0° 在上、360° 在下）。"""
    return _clamp(h / 360 * track_h - THUMB / 2, 0, track_h - THUMB)


def alpha_thumb_left(a: int) -> float:
    """透明度条滑块的左边距（0 全透明在左、255 在右）。"""
    return _clamp(a / 255 * SV_W - THUMB / 2, 0, SV_W - THUMB)


def sv_from_point(x: float, y: float) -> tuple[float, float]:
    """SV 取色区的区内坐标 → ``(饱和度 0~1, 明度 0~1)``。"""
    return _clamp(x / SV_W, 0.0, 1.0), 1 - _clamp(y / SV_H, 0.0, 1.0)


def hue_from_point(y: float, track_h: float) -> float:
    """色相条的纵向坐标 → 色相 ``0~360``。"""
    return _clamp(y / track_h, 0.0, 1.0) * 360


def alpha_from_point(x: float) -> int:
    """透明度条的横向坐标 → alpha ``0~255``。"""
    return round(_clamp(x / SV_W, 0.0, 1.0) * 255)


def formatted_hex(
    rgba: tuple[int, int, int, int],
    *,
    allow_alpha: bool,
    hex_alpha: str = "last",
) -> str:
    """把 ``(r, g, b, a)`` 写成显示文本：不透明 / 禁用透明度用 6 位，否则 8 位。"""
    r, g, b, a = rgba
    if not allow_alpha or a >= 255:
        return hex6(r, g, b)
    return hex8(r, g, b, a, hex_alpha)

