"""颜色选择器 (ColorPicker)。

参考 Element Plus ``el-color-picker`` / Ant Design ``ColorPicker`` / Figma 的取色面板，
按桌面端的直觉做了三处收敛：

- **面板即所见**：左侧一块 **SV 取色区**（横向 白 → 纯色相、纵向 透明 → 黑），
  右侧一整条**色相条**，下沿一条**透明度条**（棋盘格衬底）。三处都能点、都能拖，
  **即改即生效**，没有"待提交"状态 —— 中途关掉也不会丢操作；
- **三种记法同屏可编辑**：``#RRGGBB`` 十六进制输入框 + ``R / G / B``（点右侧按钮切
  ``H / S / L``）+ ``A``（0~100%）四个数值框，彼此实时联动。数值框边打字边生效，
  失焦 / 回车即归一（越界自动夹回）；敲非法内容回车时框体转红边并还原；
- **原 / 新对比**：面板左侧并排两块色 —— 左半是**打开面板那一刻**的原色（点它还原），
  右半是当前色。这是 Photoshop / Figma 的老规矩，也是"改坏了怎么回去"的出口。

再往下是 **预设色板**（默认 12 × 4，取自 Ant Design 的公开调色板：
灰阶 / 主色 / 浅色 / 深色）与页脚（``还原`` / ``清除`` / ``完成``）。

.. important::
    :attr:`ColorPicker.value` 是 **flet 原生色串**，可以直接喂给任意 flet 控件：

    * 不透明 → ``"#RRGGBB"``
    * 带透明度 → ``ft.Colors.with_opacity()`` 的产物 ``"#RRGGBB,0.8"``

    这是唯一能安全回灌进 flet 的写法。**不要**拿 ``#RRGGBBAA`` 去当 ``bgcolor``：
    flet / Flutter 的颜色串是 ``#AARRGGBB``，8 位会被读成"透明度在前"，颜色整个错掉。

    需要 CSS 顺序的 8 位十六进制（``#RRGGBBAA``）时读 :attr:`ColorPicker.hex8`；
    面板里的输入框显示的也是它。程序侧传进来的 8 位十六进制按 ``hex_alpha``
    解释（默认 ``"last"`` = CSS 顺序）。

.. note::
    ``value`` 无法解析时（比如 ``ft.Colors.PRIMARY`` 这类**主题角色** —— 它由
    Flutter 在运行时从主题解析，Python 侧拿不到 RGB）不会报错：折叠态的色块照常
    显示原值，面板以中性色起步；用户一旦在面板里动一下，值就被换成具体的十六进制。
    ``ft.Colors`` 里的 **Material 基础色名**（``red`` / ``teal`` / ``grey`` …）与
    ``transparent`` 是可以解析的。

.. note::
    面板挂在**页面浮层**（``page.overlay``）上，折叠态的高度就是整个组件占用布局的
    高度。浮层需要 ``page.render`` 这条根视图路径；``page.render_views``
    （``Router(manage_views=True)`` 视图栈）下会被视图盖住，此时自动降级为流内展开。
    见 :func:`ui.core.float_layer.overlay_usable`。

用法::

    c = ColorPicker(label="主题色", value="#1F6FEB", on_change=lambda v: print(v))
    ...
    container = c.ui()

模块分层（三件套 + 状态机门面）
------------------------------
* 纯逻辑 ``color_picker_logic.py``：颜色数学、色值解析、色板归一与面板几何；
* 视图 ``_color_picker_view.py``：折叠态 / 取色面板的 Flet 控件树（只读状态）；
* 文档 ``_color_picker_spec.py``：示例、示例代码与 ``SPEC``（公开模块用
  ``__getattr__`` 按需加载，导入组件不会构建示例）；
* 本模块：状态机与公开门面 —— 持有 ``value`` 与面板位置状态、处理输入事件与
  回调派发，并统一 re-export 公开名字（``parse_color`` / ``hex6`` 等）。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import flet as ft

from ui.input import _color_picker_view as _view
from ui.input.color_picker_logic import (
    _FALLBACK,
    _FORMATS,
    _HEX_ORDERS,
    DEFAULT_COLOR,
    DEFAULT_PRESETS,
    hex6,
    hex8,
    hsv_to_rgb,
    hue_from_point,
    hue_track_height,
    alpha_from_point,
    native_color,
    normalize_presets,
    number_specs,
    panel_height,
    parse_color,
    preset_height,
    rgb_to_hsl,
    rgb_to_hsv,
    sv_from_point,
    with_channel,
    _opt,
)
# 兼容旧导入路径：``color_picker`` 曾直接导出这些尺寸常量与转换函数，
# 测试与外部代码仍按原路径 import；新代码请直接用 color_picker_logic。
from ui.input.color_picker_logic import (
    ALPHA_GAP as ALPHA_GAP,
    ALPHA_H as ALPHA_H,
    CHIP_RADIUS as CHIP_RADIUS,
    COMPARE_W as COMPARE_W,
    CURSOR as CURSOR,
    FOOTER_H as FOOTER_H,
    FMT_W as FMT_W,
    INNER_W as INNER_W,
    hsl_to_rgb as hsl_to_rgb,
    PANEL_BORDER as PANEL_BORDER,
    PANEL_PAD as PANEL_PAD,
    PANEL_RADIUS as PANEL_RADIUS,
    PANEL_W as PANEL_W,
    PRESET_COLS as PRESET_COLS,
    PRESET_GAP as PRESET_GAP,
    ROW_GAP as ROW_GAP,
    ROW_H as ROW_H,
    STRIP_GAP as STRIP_GAP,
    STRIP_W as STRIP_W,
    SV_H as SV_H,
    SV_W as SV_W,
    THUMB as THUMB,
)
from ui.input.input import Label
from ui.input.panel_field import FIELD_HEIGHT, FIELD_WIDTH, PanelField

__all__ = ["DEFAULT_PRESETS", "ColorPicker"]


# ---------------------------------------------------------------------------
# 组件（状态机）
# ---------------------------------------------------------------------------
@ft.observable
@dataclass
class ColorPicker(PanelField, Label):
    """颜色选择器：色块输入框 + 悬浮取色面板。

    Args:
        value: 当前颜色，**flet 原生色串**（``"#RRGGBB"``，或
            ``ft.Colors.with_opacity()`` 的产物 ``"#RRGGBB,0.8"``）。
            ``None`` 表示未选择（显示 ``placeholder``）。
        default: 未选择时面板的起步色。
        placeholder: 未选择时的占位文本。``None``（默认）取语言包。
        width: 输入框宽度，默认 240。``show_value=False`` 时可调窄成纯色块按钮。
        height: 输入框高度，默认 40。
        show_value: 折叠态是否显示十六进制文本；``False`` 时只留色块与下拉箭头。
        allow_alpha: 是否允许透明度。关掉则透明度条与 ``A`` 框一并隐藏，值恒为不透明。
        hex_alpha: 8 位十六进制的顺序。``"last"``（默认）= CSS ``#RRGGBBAA``；
            ``"first"`` = flet / Flutter ``#AARRGGBB``。只影响 8 位写法 ——
            :attr:`value` 始终是 flet 原生色串。
        format: ``"rgb"``（默认）/ ``"hsl"`` —— 数值三件套的记法，面板里可随时切换。
        presets: 预设色板。``None`` 或空则整块隐藏；扁平列表按 ``preset_cols``
            折行，嵌套列表按行原样铺开。
        preset_cols: 扁平 ``presets`` 的列数，默认 12。
        clearable: 是否允许清空（框内 × 与页脚「清除」），默认 True。
        disabled: 是否禁用。
        is_open: 面板是否展开（运行期状态，可代码控制）。
        float_panel: 面板是否走页面浮层。``None``（默认）表示自动：浮层可用时
            悬挂，否则退化为流内展开。``True`` / ``False`` 强制指定。
        on_change: 颜色变化回调，接收最新的 flet 原生色串（清空时是 ``None``）。
            按值去重，同一个颜色只回调一次。
    """

    value: str | None = None
    default: str = DEFAULT_COLOR
    placeholder: str | None = None
    width: int | float = FIELD_WIDTH
    height: int | float = FIELD_HEIGHT
    show_value: bool = True
    allow_alpha: bool = True
    hex_alpha: str = "last"
    format: str = "rgb"
    presets: Sequence[str] | Sequence[Sequence[str]] | None = DEFAULT_PRESETS
    preset_cols: int | None = None
    clearable: bool = True
    disabled: bool = False
    is_open: bool = False
    float_panel: bool | None = None
    on_change: Callable[[str | None], None] | None = None

    def __post_init__(self) -> None:
        # 运行期状态：下划线开头 => 不参与序列化，变更后靠 notify() 重绘。
        self._hover: str | None = None  # 当前悬停元素的 key
        self._anchor: tuple[float, float] | None = None  # 输入框左上角页面坐标
        self._field_w: float = float(self.width)  # 输入框实测宽（on_size_change 上报）
        self._field_h: float = float(self.height)
        self._invalid: bool = False  # 键入内容非法（框体转红边）
        self._editing: dict[str, str] = {}  # 正在键入的原文（key -> text）
        self._unsupported: str | None = None  # 解析不了的原值（主题角色等）
        self._emitted: str | None = self.value  # 上次广播出去的值
        self._orig: tuple[int, int, int, int] | None = None  # 展开面板那一刻的原色
        # 面板的**规范状态**是 h / s / v / a —— 拖动只改它们。
        # 若每次都从 rgb 反推 h / s / v，``s = 0``（灰）或 ``v = 0``（黑）时色相会丢，
        # 表现是"拖着拖着色相条自己跳走"。所以只在值被外部换掉时才反推一次。
        self._rgba: tuple[int, int, int, int] = _FALLBACK
        self._h, self._s, self._v = rgb_to_hsv(*_FALLBACK[:3])
        self._a: int = 255
        self._synced: bool = False  # 是否已经用 value / default 起步过
        self._sync_value()
        # 构造时就要求展开的（内联面板形态），原色当场记下来 —— 否则对比块
        # 左半会一直是"空"，用户根本没法还原。
        if self.is_open:
            self._orig = None if self._unsupported else self._rgba

    @property
    def _hex_alpha(self) -> str:
        """8 位十六进制的顺序（非法值退回 ``"last"``）。"""
        return _opt(self.hex_alpha, _HEX_ORDERS, "last")

    @property
    def _format(self) -> str:
        """数值三件套的记法（非法值退回 ``"rgb"``）。"""
        return _opt(self.format, _FORMATS, "rgb")

    def _adopt(self, rgba: tuple[int, int, int, int], *, force: bool = False) -> None:
        """把 ``(r, g, b, a)`` 收进面板状态；``force`` 时连 h / s / v 一起反推。

        ``allow_alpha=False`` 时透明度一律压成不透明 —— 值恒等于用户看到的样子。
        """
        if not self.allow_alpha:
            rgba = (rgba[0], rgba[1], rgba[2], 255)
        reseed = force or rgba != self._rgba
        self._rgba = rgba
        self._a = rgba[3]
        if reseed:
            self._h, self._s, self._v = rgb_to_hsv(*rgba[:3])

    def _sync_value(self) -> None:
        """把外部对 ``value`` 的改动同步进面板状态。

        - ``value`` 能解析 → 采纳它；
        - ``value`` 为空 → **保留**面板当前位置（``default`` 只在第一次同步时
          用来起步 —— 否则用户清空后再拖动，每帧都会被拉回默认色）；
        - 解析不了（主题角色等）→ 记下原值走"原值透传"，面板保持不动。
        """
        parsed = parse_color(self.value, hex_alpha=self._hex_alpha)
        if parsed is not None:
            self._unsupported = None
            self._adopt(parsed, force=not self._synced)
            self._synced = True
            return

        if self.value is not None:
            # 解析不了：色块把原值原样交给 Flutter（主题角色它能认），面板保持不动。
            # 非字符串 / 非色枚举的值先用 str() 兜住，免得 bgcolor 收到奇怪类型。
            self._unsupported = (
                self.value
                if isinstance(self.value, (str, ft.Colors))
                else str(self.value)
            )
            self._synced = True
            return

        self._unsupported = None
        if not self._synced:
            fallback = parse_color(self.default, hex_alpha=self._hex_alpha)
            self._adopt(fallback or _FALLBACK, force=True)
        self._synced = True

    def _emit(self) -> None:
        """广播变化（按值去重）。"""
        if self.value != self._emitted:
            self._emitted = self.value
            if self.on_change:
                self.on_change(self.value)

    def _mark(self, *, resync_hsv: bool) -> None:
        """把 ``_rgba`` 写回 ``value`` 并重绘；``resync_hsv`` 时反推 h / s / v。"""
        r, g, b, a = self._rgba
        self._a = a
        if resync_hsv:
            self._h, self._s, self._v = rgb_to_hsv(r, g, b)
        self._unsupported = None
        new = native_color(r, g, b, a if self.allow_alpha else 255)
        if new != self.value:
            self.value = new
        self._emit()
        self.notify()  # type: ignore[attr-defined]

    def _set_hsv(self, h: float, s: float, v: float, alpha: int | None = None) -> None:
        """由 h / s / v（+ 透明度）算出 rgb 并落地 —— 拖动取色区都走这条。"""
        self._h, self._s, self._v = h, s, v
        self._rgba = (*hsv_to_rgb(h, s, v), self._a if alpha is None else alpha)
        self._mark(resync_hsv=False)

    def open(self) -> None:
        """展开面板，并把当前色记为"原色"（供对比块还原）。"""
        if self.disabled or self.is_open:
            return
        self._orig = None if self._unsupported else self._rgba
        self._editing.clear()
        self._invalid = False
        self.is_open = True
        self.notify()  # type: ignore[attr-defined]

    def close(self) -> None:
        """收起面板（颜色已经落地，不存在"未提交"的改动）。"""
        if not self.is_open:
            return
        self.is_open = False
        self._hover = None
        self._editing.clear()
        self._invalid = False
        self.notify()  # type: ignore[attr-defined]

    def toggle_open(self) -> None:
        """展开 / 收起。"""
        self.close() if self.is_open else self.open()

    def clear(self) -> None:
        """清空已选颜色（面板的取色位置保留，再打开时接着上次的位置）。"""
        if self.value is None:
            return
        self.value = None
        self._unsupported = None
        self._editing.clear()
        self._invalid = False
        self._emit()
        self.notify()  # type: ignore[attr-defined]

    def revert(self) -> None:
        """还原成展开面板那一刻的颜色（点对比块左半）。"""
        if self._orig is None:
            self.clear()
            return
        self._rgba = self._orig
        self._mark(resync_hsv=True)

    def set_color(self, color: str) -> None:
        """以程序方式改颜色（等同赋 ``value`` 后刷新）。解析不了就原样透传。"""
        parsed = parse_color(color, hex_alpha=self._hex_alpha)
        if parsed is None:
            self.value = color
            self._unsupported = color
            self._synced = True
            self._emit()
            self.notify()  # type: ignore[attr-defined]
            return
        self._adopt(parsed, force=True)
        self._mark(resync_hsv=False)

    @property
    def rgb(self) -> tuple[int, int, int]:
        """当前颜色的 ``(r, g, b)``，分量 0~255。"""
        return self._rgba[0], self._rgba[1], self._rgba[2]

    @property
    def rgba(self) -> tuple[int, int, int, float]:
        """当前颜色的 ``(r, g, b, a)``，``a`` 归一化到 0~1。"""
        return self._rgba[0], self._rgba[1], self._rgba[2], self._rgba[3] / 255

    @property
    def hsv(self) -> tuple[float, float, float]:
        """当前颜色的 ``(h 0~360, s 0~1, v 0~1)``。

        色相按 ``[0, 360)`` 归一输出 —— 内部为了色相条滑块的位置会保留 ``360``
        （拖到底就是"整条走完"，滑块不该弹回顶端），但对外 ``360`` 与 ``0`` 等价。
        """
        return self._h % 360, self._s, self._v

    @property
    def hsl(self) -> tuple[float, float, float]:
        """当前颜色的 ``(h 0~360, s 0~1, l 0~1)``。"""
        return rgb_to_hsl(*self.rgb)

    @property
    def hex(self) -> str:
        """``"#RRGGBB"``（丢掉透明度）。"""
        return hex6(*self.rgb)

    @property
    def hex8(self) -> str:
        """含透明度的 8 位十六进制，顺序按 ``hex_alpha``。"""
        return hex8(*self._rgba, order=self._hex_alpha)

    def _raw_text(self) -> str:
        """ "原值透传"时给输入框看的文本。

        原值本身要原样交给 Flutter 去解析（``bgcolor=ft.Colors.PRIMARY``），
        但 ``str(ft.Colors.PRIMARY)`` 是 ``"Colors.PRIMARY"`` —— 塞进输入框太丑，
        这里换成它真正带的值 ``"primary"``。
        """
        raw = self._unsupported
        return str(raw.value) if isinstance(raw, ft.Colors) else str(raw)

    def _display_rgba(self) -> tuple[int, int, int, int] | None:
        """折叠态色块该显示什么。没有值就是"空"（只画棋盘格）。

        面板自己在用的 ``_rgba`` 不能拿来当折叠态的显示 —— 用户清空之后它还停在
        上一次的位置，色块却应该回到"未选择"，否则跟空白的输入框自相矛盾。
        """
        return None if self.value is None else self._rgba

    def _hex_display(self) -> str:
        """折叠态该显示什么：原值透传 > 8 位（带透明度）> 6 位。"""
        if self._unsupported is not None:
            return self._raw_text()
        if self.value is None:
            return ""
        r, g, b, a = self._rgba
        if not self.allow_alpha or a >= 255:
            return hex6(r, g, b)
        return hex8(r, g, b, a, self._hex_alpha)

    def _on_hex_change(self, e: ft.ControlEvent) -> None:
        """键入过程中即时解析：合法就落地并广播，全程不打断输入。"""
        text = e.data or ""
        self._editing["hex"] = text
        self._invalid = False
        parsed = parse_color(text, hex_alpha=self._hex_alpha)
        if parsed is not None:
            self._rgba = parsed if self.allow_alpha else (*parsed[:3], 255)
            self._mark(resync_hsv=True)
            return
        self.notify()  # type: ignore[attr-defined]

    def _on_hex_submit(self, e: ft.ControlEvent) -> None:
        """回车提交：合法则落地，非法则标红（框体转红边，值不变）。"""
        text = e.data if e.data is not None else self._hex_display()
        self._editing.pop("hex", None)
        parsed = parse_color(text, hex_alpha=self._hex_alpha)
        if parsed is None:
            # 空串不算错 —— 只是"还没想好"，标红反而吓人。
            self._invalid = bool((text or "").strip())
            self.notify()  # type: ignore[attr-defined]
            return
        self._invalid = False
        self._rgba = parsed if self.allow_alpha else (*parsed[:3], 255)
        self._mark(resync_hsv=True)

    def _on_hex_blur(self, e: ft.ControlEvent) -> None:
        """失焦即放弃未提交的键入（回到格式化值）。"""
        if "hex" not in self._editing:
            return
        self._editing.pop("hex", None)
        self._invalid = False
        self.notify()  # type: ignore[attr-defined]

    def _hue_h(self) -> int:
        """色相条高：允许透明度时贯穿"SV 区 + 间距 + 透明度条"。"""
        return hue_track_height(self.allow_alpha)

    def _preset_rows(self) -> list[list[str]]:
        """归一后的预设色板（以行为单位）。"""
        return normalize_presets(self.presets, self.preset_cols)

    @staticmethod
    def _preset_h(cols: int) -> int:
        """预设色块的边长：按列数把内容宽摊平，保持正方形。"""
        return preset_height(cols)

    def _panel_h(self) -> float:
        """面板高度估算 —— ``place_panel`` 靠它决定"向下弹还是向上翻"。"""
        return panel_height(self.allow_alpha, self._preset_rows())

    def _on_sv(self, e: ft.ControlEvent) -> None:
        """SV 取色区：点与拖走同一条路径（``local_position`` 就是区内坐标）。"""
        lp = getattr(e, "local_position", None)
        if lp is None:
            return
        s, v = sv_from_point(lp.x, lp.y)
        self._set_hsv(self._h, s, v)

    def _on_hue(self, e: ft.ControlEvent) -> None:
        """色相条：纵向位置映射到 0~360°。"""
        lp = getattr(e, "local_position", None)
        if lp is None:
            return
        self._set_hsv(hue_from_point(lp.y, self._hue_h()), self._s, self._v)

    def _on_alpha(self, e: ft.ControlEvent) -> None:
        """透明度条：横向位置映射到 0~255。"""
        lp = getattr(e, "local_position", None)
        if lp is None:
            return
        self._a = alpha_from_point(lp.x)
        self._rgba = (*self.rgb, self._a)
        self._mark(resync_hsv=False)

    def _toggle_format(self) -> None:
        """RGB → HSL → RGB …"""
        idx = _FORMATS.index(self._format)
        self.format = _FORMATS[(idx + 1) % len(_FORMATS)]
        self._editing.clear()
        self.notify()  # type: ignore[attr-defined]

    def _num_specs(self) -> list[tuple[str, str, int, int]]:
        """``(key, 前缀, 当前值, 上界)`` —— 下界恒为 0，所以只带上界。"""
        return number_specs(self._rgba, self._format, self.allow_alpha)

    def _on_num(self, key: str, text: str | None, *, commit: bool) -> None:
        """数值框的键入 / 提交。

        ``commit=False``（键入中）只把原文记下来，能解析就顺手应用 —— 一边打字
        一边就能看到颜色变，同时原文不会被重新格式化打断光标；
        ``commit=True``（回车 / 失焦）清掉暂存，越界值夹回边界并回填。
        """
        raw = (text or "").strip()
        if not commit:
            self._editing[key] = raw
            if raw.isdigit():
                self._apply_num(key, int(raw))
                return
            self.notify()  # type: ignore[attr-defined]
            return

        self._editing.pop(key, None)
        if raw.isdigit():
            self._apply_num(key, int(raw))
            return
        self.notify()  # type: ignore[attr-defined]

    def _apply_num(self, key: str, value: int) -> None:
        """把一个数值框的新值并进当前颜色。"""
        self._rgba = with_channel(self._rgba, key, value)
        self._mark(resync_hsv=key != "a")

    def _pick_preset(self, color: str) -> None:
        """点预设色块：直接落地（透明度归 1，与 Element Plus / Ant Design 一致）。"""
        parsed = parse_color(color, hex_alpha=self._hex_alpha)
        if parsed is None:
            return
        self._editing.clear()
        self._invalid = False
        self._rgba = parsed if self.allow_alpha else (*parsed[:3], 255)
        self._mark(resync_hsv=True)

    # ------------------------------------------------------------------
    # 渲染入口（实现见 _color_picker_view.py：只读状态，不改状态）
    # ------------------------------------------------------------------
    @ft.component
    def ui(self) -> ft.Control:
        """构建颜色选择器 UI。"""
        return _view.render(self)

    # ---- 兼容委托：视图分块方法（单测与旧私有调用入口） ----
    def _trailing(self) -> ft.Control:
        """折叠态右端的下拉箭头；实现见视图层 ``trailing``。"""
        return _view.trailing(self)

    def _field_content(self) -> ft.Control:
        """折叠态左端：色块（+ 十六进制文本）；实现见视图层 ``field_content``。"""
        return _view.field_content(self)

    def _build_panel(self) -> ft.Control:
        """取色面板；实现见视图层 ``build_panel``。"""
        return _view.build_panel(self)

    def _sv_square(self) -> ft.Control:
        """SV 取色区；实现见视图层 ``sv_square``。"""
        return _view.sv_square(self)

    def _hue_strip(self) -> ft.Control:
        """色相条；实现见视图层 ``hue_strip``。"""
        return _view.hue_strip(self)

    def _alpha_strip(self) -> ft.Control:
        """透明度条；实现见视图层 ``alpha_strip``。"""
        return _view.alpha_strip(self)

    def _value_row(self) -> ft.Control:
        """原 / 新对比 + 十六进制 + 记法切换行；实现见视图层 ``value_row``。"""
        return _view.value_row(self)

    def _num_row(self) -> ft.Control:
        """RGB（或 HSL）+ A 数值行；实现见视图层 ``num_row``。"""
        return _view.num_row(self)

    def _preset_swatch(self, color: str, height: int) -> ft.Control:
        """单个预设色块；实现见视图层 ``preset_swatch``。"""
        return _view.preset_swatch(self, color, height)


def __getattr__(name: str) -> Any:
    """按需加载 ``SPEC``（PEP 562）：导入组件不会顺带构建示例。"""
    if name == "SPEC":
        from ui.input._color_picker_spec import SPEC

        globals()["SPEC"] = SPEC
        return SPEC
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted({*globals(), "SPEC"})


if __name__ == "__main__":
    from ui.core.spec import run
    from ui.input._color_picker_spec import SPEC

    run(SPEC)
