"""键盘与语义契约的纯逻辑测试（本项目范式：scripts/_<模块>_logic.py）。

断言五件事：

1. **契约完整性** —— ``validate_contract()`` 零违规、模块路径存在、键位无冲突、
   所有条款都在 :data:`WCAG_AA` 表内；
2. **焦点环可复算** —— ``focus_ring`` 满足 ≥2px 实心外扩，且八套主色 × 明暗主题
   下 ``PRIMARY`` 与 ``SURFACE`` 的对比度均 ≥3:1（WCAG 2.2 AA 1.4.11）；
3. **键名归一与弦匹配** —— ``ft.KeyboardKey`` / DOM 写法 / Flet value / 打印键
   全部收敛到枚举成员名，修饰键顺序确定；
4. **导航算法** —— ``roving_next`` / ``grid_next`` / ``typeahead_match`` /
   ``focus_after_close`` / ``trap_focus`` 的边界与禁用跳过规则；
5. **运行时原语与导出** —— ``focus_indicator`` / ``roving_key_handler`` /
   ``method handler`` 与 ``contract_json()`` 的确定性。

跑法：``python scripts/_a11y_logic.py``
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft

from ui.core import palette
from ui.core.a11y import (
    CONTRACT,
    FOCUS_CONTRACT,
    WCAG_AA,
    bindings_for,
    chord,
    contract_dict,
    contract_json,
    focus_after_close,
    get_contract,
    grid_next,
    match_binding,
    normalize_key,
    roving_next,
    trap_focus,
    typeahead_match,
    validate_contract,
)
from ui.core.focus import focus_indicator, roving_key_handler
from ui.core.tokens import PRIMARY_SEEDS, focus_ring

PASSED = 0


def section(name: str) -> None:
    print(f"\n== {name} ==")


def check(label: str, got: object, want: object) -> None:
    global PASSED
    if got == want:
        PASSED += 1
        print(f"PASS  {label}: got={got!r}")
    else:
        print(f"FAIL  {label}: got={got!r} want={want!r}")
        raise SystemExit(1)


def check_true(label: str, cond: bool) -> None:
    global PASSED
    if cond:
        PASSED += 1
        print(f"PASS  {label}")
    else:
        print(f"FAIL  {label}")
        raise SystemExit(1)


def _relative_luminance(hex_color: str) -> float:
    def linear(channel: int) -> float:
        c = channel / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_relative_luminance(a), _relative_luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------------------
# 1. 契约完整性
# ---------------------------------------------------------------------------
section("契约完整性")
check("validate_contract 零违规", validate_contract(), [])
check_true("契约覆盖 >= 45 个交互族", len(CONTRACT) >= 45)
check_true("每个契约模块都存在", all(
    (ROOT / "src" / "ui" / spec.module).exists() for spec in CONTRACT.values()
))
check_true("全部键位引用 ft.KeyboardKey 成员或单字符", all(
    b.key in {"SPACE", "ENTER", "ESCAPE", "TAB", "BACKSPACE", "DELETE",
              "HOME", "END", "PAGE_UP", "PAGE_DOWN", "ARROW_UP", "ARROW_DOWN",
              "ARROW_LEFT", "ARROW_RIGHT", "NUMPAD_ENTER"}
    or len(b.key) == 1
    for spec in CONTRACT.values() for b in spec.keys
))
check("native 契约的键位均由内核承接", all(
    b.source == "native"
    for spec in CONTRACT.values() if spec.status == "native"
    for b in spec.keys
), True)
check("get_contract 命中菜单", get_contract("menu").role, "menu")
check("get_contract 未命中返回 None", get_contract("nonexistent"), None)
check("bindings_for 筛出自定义键位", len(bindings_for("menu", source="custom")), 9)
check_true("WCAG_AA 覆盖 2.2 A/AA 关键条款", all(
    k in WCAG_AA for k in ("1.4.11", "2.1.1", "2.1.2", "2.4.3", "2.4.7", "2.4.11",
                          "2.5.3", "2.5.8", "3.3.2", "4.1.2")
))

# ---------------------------------------------------------------------------
# 2. 焦点环可复算（1.4.11 / 2.4.7）
# ---------------------------------------------------------------------------
section("焦点环与 WCAG 2.2 AA 对比度")
ring = focus_ring()
check("焦点环外扩 >= 2px", ring.spread_radius >= FOCUS_CONTRACT["min_indicator_width"], True)
check("焦点环无模糊", ring.blur_radius, 0)
check("焦点环实色主色（无透明度衰减）", ring.color, "primary,1.0")
check("焦点环颜色引用主题角色", str(ring.color).startswith("primary"), True)
ratios = [
    _contrast(palette.build_scheme(seed, mode)["primary"],
              palette.build_scheme(seed, mode)["surface"])
    for seed in PRIMARY_SEEDS.values() for mode in ("light", "dark")
]
check_true(
    f"8 主色 × 2 模式对比度均 >= 3:1（最小 {min(ratios):.2f}:1）",
    min(ratios) >= FOCUS_CONTRACT["min_indicator_contrast"],
)

# ---------------------------------------------------------------------------
# 3. 键名归一
# ---------------------------------------------------------------------------
section("键名归一与键弦")
check("KeyboardKey 枚举 → 成员名", normalize_key(ft.KeyboardKey.ARROW_DOWN), "ARROW_DOWN")
check("Flet value 'Arrow Down' → 成员名", normalize_key("Arrow Down"), "ARROW_DOWN")
check("DOM 写法 ArrowDown → 成员名", normalize_key("ArrowDown"), "ARROW_DOWN")
check("空格 value → SPACE", normalize_key(" "), "SPACE")
check("KeyboardKey.SPACE → SPACE", normalize_key(ft.KeyboardKey.SPACE), "SPACE")
check("ESC → ESCAPE", normalize_key("ESC"), "ESCAPE")
check("未知打印键原样保留", normalize_key("ü"), "ü")
check("修饰键顺序固定", chord("ARROW_DOWN", shift=True, ctrl=True), "ctrl+shift+ARROW_DOWN")
check("无修饰键弦", chord(ft.KeyboardKey.ENTER), "ENTER")
menu_keys = bindings_for("menu")
check("match_binding 命中", match_binding(menu_keys, ft.KeyboardKey.ESCAPE).action, "dismiss")
check("match_binding 未命中", match_binding(menu_keys, "ü"), None)

# ---------------------------------------------------------------------------
# 4. 纯导航算法
# ---------------------------------------------------------------------------
section("Roving tabindex")
keys = ["home", "hosts", "host-list", "host-group", "settings"]
check("向下移动", roving_next(keys, "home", ft.KeyboardKey.ARROW_DOWN), "hosts")
check("向上移动", roving_next(keys, "hosts", "ARROW_UP"), "home")
check("不回绕时停在末尾", roving_next(keys, "settings", "ARROW_DOWN", loop=False), "settings")
check("回绕时首尾相接", roving_next(keys, "settings", "ARROW_DOWN", loop=True), "home")
check("Home 跳首项", roving_next(keys, "settings", "HOME"), "home")
check("End 跳末项", roving_next(keys, "home", "END"), "settings")
check("跳过禁用项", roving_next(keys, "hosts", "ARROW_DOWN", disabled={"host-list"}), "host-group")
check("垂直模式忽略左右键", roving_next(keys, "home", "ARROW_RIGHT", orientation="vertical"), "home")
check("水平模式响应左右键", roving_next(keys, "home", "ARROW_RIGHT", orientation="horizontal"), "hosts")
check("active 不在列表时落到首项", roving_next(keys, "gone", "ARROW_DOWN"), "home")
check("空列表返回 None", roving_next([], None, "ARROW_DOWN"), None)
check("全禁用返回 None", roving_next(keys, None, "ARROW_DOWN", disabled=set(keys)), None)

section("网格导航")
check("右移一格", grid_next(6, 7, 0, 0, "ARROW_RIGHT"), (0, 1))
check("越过右边回绕到下一行", grid_next(6, 7, 0, 6, "ARROW_RIGHT"), (1, 0))
check("不回绕时停在边界", grid_next(6, 7, 0, 6, "ARROW_RIGHT", loop=False), (0, 6))
check("向上回绕到末行", grid_next(6, 7, 0, 3, "ARROW_UP"), (5, 3))
check("Home 到本行首列", grid_next(6, 7, 2, 4, "HOME"), (2, 0))
check("End 到本行末列", grid_next(6, 7, 2, 4, "END"), (2, 6))
check("跳过禁用格", grid_next(2, 3, 0, 0, "ARROW_RIGHT", disabled={(0, 1)}), (0, 2))
check("无关键原地不动", grid_next(6, 7, 2, 3, "ENTER"), (2, 3))
check("空网格返回 None", grid_next(0, 0, 0, 0, "ARROW_DOWN"), None)

section("Typeahead")
labels = ["概览", "主机", "主机列表", "告警", "设置"]
check("前缀匹配", typeahead_match(labels, "主", start=0), 1)
check("连续字符跳到下一匹配", typeahead_match(labels, "主", start=1), 2)
check("大小写不敏感（回绕命中 Alpha）", typeahead_match(["Alpha", "Beta"], "a", start=1), 0)
check("跳过禁用项", typeahead_match(labels, "主", start=0, disabled={1}), 2)
check("回绕查找", typeahead_match(labels, "设", start=4), 4)
check("无匹配返回 None", typeahead_match(labels, "不存在"), None)
check("空缓冲区返回 None", typeahead_match(labels, ""), None)

section("关闭后焦点归还")
check("当前焦点仍在则保持", focus_after_close(["a", "b", "c"], ["a"], "b"), "b")
check("被关后取右邻", focus_after_close(["a", "b", "c"], ["b"], "b"), "c")
check("末尾被关取左邻", focus_after_close(["a", "b", "c"], ["c"], "c"), "b")
check("连续关闭取最近右邻", focus_after_close(["a", "b", "c", "d"], ["b", "c"], "b"), "d")
check("全部关闭返回 None", focus_after_close(["a", "b"], ["a", "b"], "a"), None)
check("active 未知用 fallback", focus_after_close(["a", "b"], [], "x", fallback_index=1), "b")

section("模态焦点环")
focusables = ["cancel", "ok", "help"]
check("Tab 前进一步", trap_focus(focusables, "cancel", "TAB"), "ok")
check("Shift+Tab 后退", trap_focus(focusables, "cancel", chord("TAB", shift=True)), "help")
check("Tab 首尾回绕", trap_focus(focusables, "help", "TAB"), "cancel")
check("不回绕时停在末尾", trap_focus(focusables, "help", "TAB", loop=False), "help")
check("Escape 返回 None 交给调用方关闭", trap_focus(focusables, "ok", "ESCAPE"), None)
check("非 Tab 键保持原焦点", trap_focus(focusables, "ok", "ARROW_DOWN"), "ok")
check("空焦点表返回 None", trap_focus([], "ok", "TAB"), None)


@dataclass
class _Key:
    key: object
    shift: bool = False


section("运行时原语与导出")
ind = focus_indicator(True)
check("聚焦时给出 1 个阴影", len(ind), 1)
check("阴影宽度 2px", ind[0].spread_radius, 2.0)
check("阴影无模糊", ind[0].blur_radius, 0)
check("未聚焦返回 None", focus_indicator(False), None)

moves: list[str] = []
handler = roving_key_handler(["a", "b", "c"], "a", orientation="vertical", on_move=moves.append)
handler(_Key(ft.KeyboardKey.ARROW_DOWN))
check("方向键处理器分发到下一项", moves, ["b"])
# 处理器无状态：每次用当前 active 重建（与 @ft.component 的渲染模型一致）
handler = roving_key_handler(["a", "b", "c"], "b", orientation="vertical", on_move=moves.append)
handler(_Key(ft.KeyboardKey.ARROW_DOWN))
check("下一帧继续向后移动", moves, ["b", "c"])
handler(_Key("ü"))
check("未知打印键不分发", moves, ["b", "c"])

data = contract_dict()
check_true("契约 JSON 可复算且确定", json.loads(contract_json()) == data)
check_true("契约自检随 JSON 一起导出", data["violations"] == [])
check("契约键数一致", len(data["components"]), len(CONTRACT))

print(f"\nRESULT: ALL PASS  (passed={PASSED})")
