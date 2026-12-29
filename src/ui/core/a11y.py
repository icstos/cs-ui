"""键盘与语义契约（Keyboard & Semantics Contract）—— 可机检、可复算的唯一事实源。

为什么需要这一层
----------------
框架的视觉一致性由 :mod:`ui.core.tokens` + ``scripts/audit_consistency.py`` 守住，
但**键盘和语义**此前没有对应的契约：同一件事在菜单里叫「点」，在分页里叫「翻页」，
在对话框里按 Escape 能不能退出全凭实现者记得；一个 ``Container(on_click=...)``
看起来能点，键盘用户却永远走不到它。这类缺陷单看一个组件都「没什么」，只有把
全部交互控件摊开按同一张表核对才看得见。

本模块参照 **Radix Primitives**（FocusScope / RovingFocusGroup / FocusTrap /
DismissableLayer）与 **WCAG 2.2 AA**，把每个交互族的：

* ARIA 等价角色与状态（``4.1.2`` Name / Role / Value）；
* 可访问名称来源（``2.5.3`` Label in Name）；
* 焦点策略（Tab / Roving / Trap、初始落点、关闭后归还）；
* 键位表（规范化到 :class:`flet.KeyboardKey` 成员名，不认裸字符串）；
* 对应的 WCAG 条款；

写成一份**纯 Python 数据**，由 ``scripts/audit_a11y.py`` 机器校验，由
``scripts/_a11y_logic.py`` 复算导航算法，由 Agent 直接查询。

三条使用契约
------------

1. **本模块零第三方依赖**（连 ``flet`` 都不 import）。``normalize_key`` 接受
   ``ft.KeyboardKey`` 枚举或字符串，通过 ``.name`` / 别名表归一，所以 Agent 不装
   Flet 也能跑 ``python -c "from ui.core.a11y import contract_json; print(...)"``
   完整复算键位与导航结果。
2. **键名一律用枚举成员名**（``ARROW_DOWN`` / ``ENTER`` / ``SPACE`` / ``ESCAPE``）。
   ``ft.KeyboardKey.ARROW_DOWN.value`` 是 ``"Arrow Down"``（含空格），``SPACE.value``
   是 ``" "``；直接拿 ``value`` 当键位 ID 会让契约被客户端的排版细节绑死，也会把
   ``"ArrowDown"``（DOM 写法）和 ``"Arrow Down"``（Flet 写法）拆成两套键。
3. **一行契约 = 一个可验证的承诺**。``status`` 标明落地程度：

   * ``native`` —— 由 Flutter / Flet 原生控件保证（如 ``ft.Tabs``、``ft.TextField``），
     审计不要求自定义键位处理器；
   * ``adapted`` —— 框架已提供键盘或语义适配；
   * ``partial`` —— 只有语义/焦点环，箭头导航尚未覆盖，作为已知缺口显式登记，
     而不是悄悄漏掉。

Agent 复算入口::

    python scripts/audit_a11y.py --doc menu         # 查单个组件契约
    python scripts/audit_a11y.py --json out.json    # 导出完整机器可读契约
    python scripts/audit_a11y.py --check            # 静态校验实现与契约是否一致
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field

__all__ = [
    "CONTRACT",
    "FOCUS_CONTRACT",
    "WCAG_AA",
    "ComponentContract",
    "FocusPolicy",
    "KeyBinding",
    "bindings_for",
    "chord",
    "contract_dict",
    "contract_json",
    "focus_after_close",
    "get_contract",
    "grid_next",
    "match_binding",
    "normalize_key",
    "roving_next",
    "trap_focus",
    "typeahead_match",
    "validate_contract",
]

# ---------------------------------------------------------------------------
# WCAG 2.2 A / AA 条款：只收与键盘、焦点、语义直接相关的部分
#
# 注意 2.4.13「焦点外观」是 AAA，不列进 AA 表；它的量化指标（≥2px 周长、
# ≥3:1 对比）在 AA 里由 1.4.11「非文本对比」+ 2.4.7「焦点可见」共同要求，
# 因此放在 FOCUS_CONTRACT 里按 AA 执行，不虚报等级。
# ---------------------------------------------------------------------------
WCAG_AA: dict[str, str] = {
    "1.4.11": "非文本对比：焦点指示与相邻颜色至少 3:1",
    "2.1.1": "键盘：所有功能都能通过键盘操作",
    "2.1.2": "无键盘陷阱：焦点总能移出；模态需有明确退出方式",
    "2.4.3": "焦点顺序：Tab 顺序与视觉/阅读顺序一致",
    "2.4.7": "焦点可见：键盘焦点有清晰可见的指示",
    "2.4.11": "焦点不被遮挡：焦点元素不被浮层完全盖住（AA 最低要求）",
    "2.5.3": "标签中包含名称：可访问名称包含可见文字",
    "2.5.8": "目标尺寸（最小）：指针目标至少 24×24 CSS px 或有等效间距",
    "3.3.2": "标签或说明：输入控件提供可访问的名称与提示",
    "4.1.2": "名称、角色、值：语义角色与状态可被辅助技术读取",
}

#: 全框架统一的焦点与键盘硬指标，由审计器与组件共同引用（改一处全局生效）。
FOCUS_CONTRACT: dict[str, float | bool | str] = {
    "min_indicator_width": 2.0,  # px 焦点环最小宽度（1.4.11 / 2.4.7）
    "min_indicator_contrast": 3.0,  # 与相邻表面至少 3:1（1.4.11）
    "min_target_size": 24.0,  # px 最小可点击尺寸（2.5.8，间距豁免另计）
    "max_tabindex": 0,  # 不使用正数 tabindex（2.4.3）
    "escape_dismisses_overlay": True,  # Escape 关闭浮层（2.1.2）
    "restore_focus_on_dismiss": True,  # 关闭后焦点归还触发者（2.4.3）
    "focus_ring_token": "focus_ring",  # 唯一允许的焦点环来源（ui.core.tokens）
}

# ---------------------------------------------------------------------------
# 契约数据
# ---------------------------------------------------------------------------
_MOD_ORDER = ("ctrl", "alt", "shift", "meta")


@dataclass(frozen=True, slots=True)
class KeyBinding:
    """一条键位绑定。

    Args:
        key: 规范键名（``ARROW_DOWN`` / ``ENTER`` / ``SPACE`` / ``ESCAPE`` /
            单字符打印键如 ``"a"``）。
        action: 稳定的动作 ID，形如 ``"focus.next"`` / ``"activate"`` /
            ``"dismiss"``。同一组件内 ``(mods, key)`` 不得重复。
        mods: 修饰键，按 ``ctrl, alt, shift, meta`` 固定顺序。
        source: ``native``（Flutter/Flet 内核已处理）或 ``custom``（框架实现）。
        wcag: 本条绑定服务到的 WCAG 条款。
    """

    key: str
    action: str
    mods: tuple[str, ...] = ()
    source: str = "custom"
    wcag: tuple[str, ...] = ()

    @property
    def chord(self) -> str:
        """规范弦名，如 ``"ctrl+shift+ARROW_DOWN"``。"""
        return chord(self.key, ctrl="ctrl" in self.mods, shift="shift" in self.mods,
                     alt="alt" in self.mods, meta="meta" in self.mods)


@dataclass(frozen=True, slots=True)
class FocusPolicy:
    """一组交互控件的焦点策略（Radix FocusScope / RovingFocusGroup 对应物）。

    Args:
        mode: ``tab``（每个控件都是 Tab 停靠点）/ ``roving``（组内单一 Tab 停靠点，
            方向键移动）/ ``trap``（模态内循环）/ ``none``（不可聚焦）。
        orientation: 方向键主轴 ``vertical`` / ``horizontal`` / ``both`` / ``grid``。
        initial: 进入时的初始落点 ``first`` / ``active`` / ``trigger`` / ``none``。
        restore: 关闭或卸载后是否把焦点还给触发者。
        loop: 方向键 / Tab 走到边界时是否回绕。
    """

    mode: str = "tab"
    orientation: str = "none"
    initial: str = "first"
    restore: bool = False
    loop: bool = False


@dataclass(frozen=True, slots=True)
class ComponentContract:
    """一个交互族的完整契约。

    Args:
        key: 契约键，与组件路由键一致（如 ``menu`` / ``pagination``）。
        role: ARIA 等价角色（``button`` / ``menu`` / ``grid`` / ``dialog`` …）。
        pattern: Radix / APG 交互范式名。
        module: 实现文件相对 ``src/ui`` 的路径；审计器据此定位源码。
        focus: 焦点策略。
        keys: 键位表；``source="native"`` 表示由内核保证，不由本库手写监听。
        states: 需要向辅助技术暴露的状态（``selected`` / ``expanded`` / ``checked`` …）。
        name_source: 可访问名称来源（``label`` / ``tooltip`` / ``text`` / ``semantics_label``）。
        wcag: 该族覆盖的 WCAG 条款。
        status: ``native`` / ``adapted`` / ``partial``。
    """

    key: str
    role: str
    pattern: str
    module: str
    focus: FocusPolicy = field(default_factory=FocusPolicy)
    keys: tuple[KeyBinding, ...] = ()
    states: tuple[str, ...] = ()
    name_source: str = "label"
    wcag: tuple[str, ...] = ()
    status: str = "adapted"


def _b(
    key: str,
    action: str,
    *,
    mods: tuple[str, ...] = (),
    source: str = "custom",
    wcag: str | tuple[str, ...] = "2.1.1",
) -> KeyBinding:
    """契约表的行糖：少写几个关键字，字段顺序仍可读。"""
    return KeyBinding(key, action, mods, source, (wcag,) if isinstance(wcag, str) else wcag)


_KB = "2.1.1"  # 键盘可达
_NA = ("4.1.2",)  # 名称/角色/值
_FV = ("2.4.7", "1.4.11")  # 焦点可见 + 对比
_FO = "2.4.3"  # 焦点顺序
_ESC = "2.1.2"  # 无键盘陷阱 / 可退出

#: 全框架交互契约表。键是组件路由键；``validate_contract()`` 校验其完整性。
CONTRACT: dict[str, ComponentContract] = {
    # -- 按钮族 ------------------------------------------------------------
    "button": ComponentContract(
        key="button",
        role="button",
        pattern="button",
        module="input/button.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ENTER", "activate", source="native"),
            _b("SPACE", "activate", source="native"),
        ),
        states=("disabled",),
        name_source="text",
        wcag=(_KB, *_FV, *_NA, "2.5.3", "2.5.8"),
        status="adapted",
    ),
    "chip": ComponentContract(
        key="chip",
        role="button",
        pattern="button",
        module="input/chip.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ENTER", "activate", source="native"),
            _b("SPACE", "activate", source="native"),
        ),
        states=("disabled", "selected"),
        name_source="text",
        wcag=(_KB, *_FV, *_NA),
        status="native",
    ),
    "icon_button": ComponentContract(
        key="icon_button",
        role="button",
        pattern="icon-button",
        module="navigation/app_bar.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ENTER", "activate", source="native"),
            _b("SPACE", "activate", source="native"),
        ),
        states=("disabled",),
        name_source="tooltip",
        wcag=(_KB, *_FV, *_NA, "3.3.2"),
        status="native",
    ),
    # -- 输入族 ------------------------------------------------------------
    "input": ComponentContract(
        key="input",
        role="textbox",
        pattern="textbox",
        module="input/input.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ENTER", "submit", source="native"),
            _b("TAB", "focus.next", source="native", wcag=(_FO,)),
        ),
        states=("disabled", "invalid", "readonly"),
        name_source="label",
        wcag=(_KB, *_FV, "3.3.2", *_NA),
        status="native",
    ),
    "search_field": ComponentContract(
        key="search_field",
        role="searchbox",
        pattern="searchbox",
        module="input/search_field.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ENTER", "submit", source="native"),
            _b("ESCAPE", "clear", source="native", wcag=_ESC),
        ),
        states=("disabled", "invalid"),
        name_source="label",
        wcag=(_KB, *_FV, "3.3.2"),
        status="adapted",
    ),
    "number_input": ComponentContract(
        key="number_input",
        role="spinbutton",
        pattern="spinbutton",
        module="input/number_input.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ARROW_UP", "value.increase", source="native"),
            _b("ARROW_DOWN", "value.decrease", source="native"),
            _b("HOME", "value.min", source="native"),
            _b("END", "value.max", source="native"),
        ),
        states=("disabled", "invalid"),
        name_source="label",
        wcag=(_KB, *_FV, "3.3.2"),
        status="native",
    ),
    "auto_complete": ComponentContract(
        key="auto_complete",
        role="combobox",
        pattern="combobox",
        module="input/auto_complete.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ARROW_DOWN", "listbox.next", source="native"),
            _b("ARROW_UP", "listbox.previous", source="native"),
            _b("ENTER", "activate", source="native"),
            _b("ESCAPE", "dismiss", source="native", wcag=_ESC),
        ),
        states=("expanded", "disabled", "invalid"),
        name_source="label",
        wcag=(_KB, *_FV, *_NA, "3.3.2"),
        status="native",
    ),
    "search_bar": ComponentContract(
        key="search_bar",
        role="searchbox",
        pattern="combobox",
        module="input/search_bar.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ENTER", "submit", source="native"),
            _b("ESCAPE", "dismiss", source="native", wcag=_ESC),
        ),
        states=("expanded",),
        name_source="label",
        wcag=(_KB, *_FV, *_NA),
        status="native",
    ),
    "select_box": ComponentContract(
        key="select_box",
        role="combobox",
        pattern="select",
        module="input/select_box.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ARROW_DOWN", "listbox.next", source="native"),
            _b("ARROW_UP", "listbox.previous", source="native"),
            _b("ENTER", "activate", source="native"),
            _b("ESCAPE", "dismiss", source="native", wcag=_ESC),
        ),
        states=("expanded", "disabled"),
        name_source="label",
        wcag=(_KB, *_FV, *_NA),
        status="native",
    ),
    "date_input": ComponentContract(
        key="date_input",
        role="group",
        pattern="date-picker",
        module="input/date_input.py",
        focus=FocusPolicy(mode="tab", initial="trigger", restore=True),
        keys=(
            _b("ENTER", "calendar.open", source="native"),
            _b("ESCAPE", "dismiss", wcag=_ESC),
        ),
        states=("expanded", "invalid", "disabled"),
        name_source="label",
        wcag=(_KB, *_FV, *_NA),
        status="partial",
    ),
    "datetime_input": ComponentContract(
        key="datetime_input",
        role="group",
        pattern="date-picker",
        module="input/datetime_input.py",
        focus=FocusPolicy(mode="tab", initial="trigger", restore=True),
        keys=(
            _b("ENTER", "calendar.open", source="native"),
            _b("ESCAPE", "dismiss", wcag=_ESC),
        ),
        states=("expanded", "invalid", "disabled"),
        name_source="label",
        wcag=(_KB, *_FV, *_NA),
        status="partial",
    ),
    "code": ComponentContract(
        key="code",
        role="textbox",
        pattern="code-editor",
        module="input/code.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("TAB", "indent", wcag=(_FO,)),
            _b("TAB", "outdent", mods=("shift",), wcag=(_FO,)),
            _b("ESCAPE", "edit.exit", wcag=_ESC),
        ),
        states=("disabled",),
        name_source="label",
        wcag=(_KB, *_FV, _FO, _ESC),
        status="adapted",
    ),
    # -- 选择 / 开关族 -----------------------------------------------------
    "checkbox": ComponentContract(
        key="checkbox",
        role="checkbox",
        pattern="checkbox",
        module="input/checkbox.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(_b("SPACE", "toggle", source="native"),),
        states=("checked", "mixed", "disabled"),
        name_source="text",
        wcag=(_KB, *_FV, *_NA),
        status="native",
    ),
    "radio": ComponentContract(
        key="radio",
        role="radiogroup",
        pattern="radio-group",
        module="input/radio.py",
        focus=FocusPolicy(mode="roving", orientation="vertical", initial="active"),
        keys=(
            _b("ARROW_DOWN", "focus.next", source="native"),
            _b("ARROW_UP", "focus.previous", source="native"),
            _b("ARROW_RIGHT", "focus.next", source="native"),
            _b("ARROW_LEFT", "focus.previous", source="native"),
            _b("SPACE", "activate", source="native"),
        ),
        states=("checked", "disabled"),
        name_source="text",
        wcag=(_KB, *_FV, _FO, *_NA),
        status="native",
    ),
    "switch": ComponentContract(
        key="switch",
        role="switch",
        pattern="switch",
        module="input/switch.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("SPACE", "toggle", source="native"),
            _b("ENTER", "toggle", source="native"),
        ),
        states=("checked", "disabled"),
        name_source="tooltip",
        wcag=(_KB, *_FV, *_NA),
        status="native",
    ),
    "slider": ComponentContract(
        key="slider",
        role="slider",
        pattern="slider",
        module="input/slider.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ARROW_LEFT", "value.decrease", source="native"),
            _b("ARROW_RIGHT", "value.increase", source="native"),
            _b("ARROW_UP", "value.increase", source="native"),
            _b("ARROW_DOWN", "value.decrease", source="native"),
            _b("HOME", "value.min", source="native"),
            _b("END", "value.max", source="native"),
            _b("PAGE_UP", "value.increase.large", source="native"),
            _b("PAGE_DOWN", "value.decrease.large", source="native"),
        ),
        states=("disabled",),
        name_source="label",
        wcag=(_KB, *_FV, *_NA),
        status="native",
    ),
    "rating": ComponentContract(
        key="rating",
        role="radiogroup",
        pattern="radio-group",
        module="input/rating.py",
        focus=FocusPolicy(mode="roving", orientation="horizontal", initial="active"),
        keys=(
            _b("ARROW_RIGHT", "focus.next"),
            _b("ARROW_LEFT", "focus.previous"),
            _b("ENTER", "activate"),
            _b("SPACE", "activate"),
        ),
        states=("checked", "disabled"),
        name_source="tooltip",
        wcag=(_KB, *_FV, _FO, *_NA),
        status="partial",
    ),
    "segmented_button": ComponentContract(
        key="segmented_button",
        role="radiogroup",
        pattern="radio-group",
        module="input/segmented_button.py",
        focus=FocusPolicy(mode="roving", orientation="horizontal", initial="active"),
        keys=(
            _b("ARROW_RIGHT", "focus.next", source="native"),
            _b("ARROW_LEFT", "focus.previous", source="native"),
            _b("SPACE", "activate", source="native"),
        ),
        states=("checked", "disabled"),
        name_source="text",
        wcag=(_KB, *_FV, _FO, *_NA),
        status="native",
    ),
    "transfer": ComponentContract(
        key="transfer",
        role="listbox",
        pattern="listbox",
        module="input/transfer.py",
        focus=FocusPolicy(mode="roving", orientation="vertical", initial="first"),
        keys=(
            _b("ARROW_DOWN", "focus.next"),
            _b("ARROW_UP", "focus.previous"),
            _b("SPACE", "select"),
        ),
        states=("selected", "disabled"),
        name_source="text",
        wcag=(_KB, *_FV, _FO, *_NA),
        status="partial",
    ),
    "multi_select": ComponentContract(
        key="multi_select",
        role="combobox",
        pattern="multi-select",
        module="input/multi_select.py",
        focus=FocusPolicy(mode="tab", initial="trigger", restore=True),
        keys=(
            _b("ARROW_DOWN", "listbox.next"),
            _b("ARROW_UP", "listbox.previous"),
            _b("ENTER", "activate"),
            _b("ESCAPE", "dismiss", wcag=_ESC),
        ),
        states=("expanded", "selected", "disabled"),
        name_source="label",
        wcag=(_KB, *_FV, *_NA, _ESC),
        status="partial",
    ),
    "cascader": ComponentContract(
        key="cascader",
        role="menu",
        pattern="cascader",
        module="input/cascader.py",
        focus=FocusPolicy(mode="roving", orientation="horizontal", initial="trigger", restore=True),
        keys=(
            _b("ARROW_RIGHT", "menu.open"),
            _b("ARROW_LEFT", "menu.close"),
            _b("ARROW_DOWN", "focus.next"),
            _b("ARROW_UP", "focus.previous"),
            _b("ENTER", "activate"),
            _b("ESCAPE", "dismiss", wcag=_ESC),
        ),
        states=("expanded", "selected", "disabled"),
        name_source="label",
        wcag=(_KB, *_FV, _FO, *_NA, _ESC),
        status="partial",
    ),
    "color_picker": ComponentContract(
        key="color_picker",
        role="dialog",
        pattern="color-picker",
        module="input/color_picker.py",
        focus=FocusPolicy(mode="trap", initial="trigger", restore=True),
        keys=(_b("ESCAPE", "dismiss", wcag=_ESC),),
        states=("expanded", "disabled"),
        name_source="label",
        wcag=(_KB, *_FV, *_NA, _ESC),
        status="partial",
    ),
    # -- 导航族 ------------------------------------------------------------
    "menu": ComponentContract(
        key="menu",
        role="menu",
        pattern="menu",
        module="navigation/menu.py",
        focus=FocusPolicy(mode="roving", orientation="vertical", initial="active", loop=True),
        keys=(
            _b("ARROW_DOWN", "focus.next"),
            _b("ARROW_UP", "focus.previous"),
            _b("HOME", "focus.first"),
            _b("END", "focus.last"),
            _b("ENTER", "activate"),
            _b("SPACE", "activate"),
            _b("ARROW_RIGHT", "submenu.open"),
            _b("ARROW_LEFT", "submenu.close"),
            _b("ESCAPE", "dismiss", wcag=_ESC),
        ),
        states=("selected", "expanded", "disabled"),
        name_source="text",
        wcag=(_KB, *_FV, _FO, *_NA, _ESC),
        status="adapted",
    ),
    "menu_bar": ComponentContract(
        key="menu_bar",
        role="menubar",
        pattern="menubar",
        module="navigation/menu_bar.py",
        focus=FocusPolicy(mode="roving", orientation="horizontal", initial="first", loop=True),
        keys=(
            _b("ARROW_RIGHT", "focus.next", source="native"),
            _b("ARROW_LEFT", "focus.previous", source="native"),
            _b("ENTER", "activate", source="native"),
            _b("SPACE", "activate", source="native"),
            _b("ESCAPE", "dismiss", source="native", wcag=_ESC),
        ),
        states=("expanded", "disabled"),
        name_source="text",
        wcag=(_KB, *_FV, _FO, *_NA, _ESC),
        status="native",
    ),
    "pagination": ComponentContract(
        key="pagination",
        role="navigation",
        pattern="pagination",
        module="navigation/pagination.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ENTER", "activate", source="native"),
            _b("SPACE", "activate", source="native"),
        ),
        states=("disabled", "current"),
        name_source="tooltip",
        wcag=(_KB, *_FV, *_NA, "2.5.8"),
        status="adapted",
    ),
    "tabs": ComponentContract(
        key="tabs",
        role="tablist",
        pattern="tabs",
        module="layout/tabs.py",
        focus=FocusPolicy(mode="roving", orientation="horizontal", initial="active", loop=True),
        keys=(
            _b("ARROW_RIGHT", "focus.next", source="native"),
            _b("ARROW_LEFT", "focus.previous", source="native"),
            _b("HOME", "focus.first", source="native"),
            _b("END", "focus.last", source="native"),
            _b("ENTER", "activate", source="native"),
        ),
        states=("selected", "disabled"),
        name_source="text",
        wcag=(_KB, *_FV, _FO, *_NA),
        status="native",
    ),
    "advanced_tabs": ComponentContract(
        key="advanced_tabs",
        role="tablist",
        pattern="tabs",
        module="layout/advanced_tabs.py",
        focus=FocusPolicy(mode="roving", orientation="horizontal", initial="active", loop=True),
        keys=(
            _b("ARROW_RIGHT", "focus.next"),
            _b("ARROW_LEFT", "focus.previous"),
            _b("HOME", "focus.first"),
            _b("END", "focus.last"),
            _b("ENTER", "activate"),
            _b("DELETE", "tab.close"),
            _b("ESCAPE", "dismiss", wcag=_ESC),
        ),
        states=("selected", "disabled"),
        name_source="text",
        wcag=(_KB, *_FV, _FO, *_NA, _ESC),
        status="partial",
    ),
    "expander": ComponentContract(
        key="expander",
        role="button",
        pattern="disclosure",
        module="layout/expander.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ENTER", "toggle", source="native"),
            _b("SPACE", "toggle", source="native"),
        ),
        states=("expanded", "disabled"),
        name_source="text",
        wcag=(_KB, *_FV, *_NA),
        status="native",
    ),
    "table": ComponentContract(
        key="table",
        role="table",
        pattern="data-grid",
        module="layout/table.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ARROW_DOWN", "row.next", source="native"),
            _b("ARROW_UP", "row.previous", source="native"),
        ),
        states=("selected",),
        name_source="text",
        wcag=(_KB, *_FV, *_NA),
        status="native",
    ),
    "step": ComponentContract(
        key="step",
        role="list",
        pattern="stepper",
        module="layout/step.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(),
        states=("selected", "disabled"),
        name_source="text",
        wcag=(*_NA, *_FV),
        status="partial",
    ),
    # -- 展示 / 浮层族 -----------------------------------------------------
    "calendar_panel": ComponentContract(
        key="calendar_panel",
        role="grid",
        pattern="date-grid",
        module="input/calendar_panel.py",
        focus=FocusPolicy(mode="roving", orientation="grid", initial="active", loop=True),
        keys=(
            _b("ARROW_DOWN", "focus.next.row"),
            _b("ARROW_UP", "focus.previous.row"),
            _b("ARROW_LEFT", "focus.previous.col"),
            _b("ARROW_RIGHT", "focus.next.col"),
            _b("HOME", "focus.first"),
            _b("END", "focus.last"),
            _b("PAGE_UP", "month.previous"),
            _b("PAGE_DOWN", "month.next"),
            _b("ENTER", "activate"),
            _b("SPACE", "activate"),
        ),
        states=("selected", "disabled", "current"),
        name_source="tooltip",
        wcag=(_KB, *_FV, _FO, *_NA),
        status="adapted",
    ),
    "calendar": ComponentContract(
        key="calendar",
        role="grid",
        pattern="date-grid",
        module="display/calendar.py",
        focus=FocusPolicy(mode="roving", orientation="grid", initial="active", loop=True),
        keys=(
            _b("ARROW_DOWN", "focus.next.row", source="native"),
            _b("ARROW_UP", "focus.previous.row", source="native"),
            _b("ARROW_LEFT", "focus.previous.col", source="native"),
            _b("ARROW_RIGHT", "focus.next.col", source="native"),
        ),
        states=("selected", "current"),
        name_source="tooltip",
        wcag=(_KB, *_FV, *_NA),
        status="native",
    ),
    "tree": ComponentContract(
        key="tree",
        role="tree",
        pattern="treeview",
        module="display/tree.py",
        focus=FocusPolicy(mode="roving", orientation="vertical", initial="active"),
        keys=(
            _b("ARROW_DOWN", "focus.next"),
            _b("ARROW_UP", "focus.previous"),
            _b("ARROW_RIGHT", "node.expand"),
            _b("ARROW_LEFT", "node.collapse"),
            _b("ENTER", "activate"),
        ),
        states=("expanded", "selected"),
        name_source="text",
        wcag=(_KB, *_FV, _FO, *_NA),
        status="partial",
    ),
    "carousel": ComponentContract(
        key="carousel",
        role="region",
        pattern="carousel",
        module="display/carousel.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ARROW_LEFT", "slide.previous"),
            _b("ARROW_RIGHT", "slide.next"),
        ),
        states=("selected",),
        name_source="tooltip",
        wcag=(_KB, *_FV, *_NA),
        status="partial",
    ),
    "alert_dialog": ComponentContract(
        key="alert_dialog",
        role="alertdialog",
        pattern="alert-dialog",
        module="feedback/alert_dialog.py",
        focus=FocusPolicy(mode="trap", initial="active", restore=True),
        keys=(
            _b("TAB", "focus.next", source="native", wcag=(_FO,)),
            _b("ESCAPE", "dismiss", source="native", wcag=_ESC),
        ),
        states=("disabled",),
        name_source="text",
        wcag=(_KB, _FO, _ESC, *_NA),
        status="native",
    ),
    "tour": ComponentContract(
        key="tour",
        role="dialog",
        pattern="tour",
        module="feedback/tour.py",
        focus=FocusPolicy(mode="trap", initial="active", restore=True),
        keys=(
            _b("ARROW_RIGHT", "step.next"),
            _b("ARROW_LEFT", "step.previous"),
            _b("ESCAPE", "dismiss", wcag=_ESC),
        ),
        states=("expanded",),
        name_source="text",
        wcag=(_KB, _FO, _ESC, *_NA),
        status="partial",
    ),
    "float_layer": ComponentContract(
        key="float_layer",
        role="presentation",
        pattern="dismissable-layer",
        module="core/float_layer.py",
        focus=FocusPolicy(mode="none", initial="trigger", restore=True),
        keys=(_b("ESCAPE", "dismiss", wcag=_ESC),),
        states=(),
        name_source="semantics_label",
        wcag=(_KB, _ESC, _FO, "2.4.11"),
        status="adapted",
    ),
    "message": ComponentContract(
        key="message",
        role="status",
        pattern="live-region",
        module="feedback/message.py",
        focus=FocusPolicy(mode="none", initial="none"),
        keys=(),
        states=(),
        name_source="semantics_label",
        wcag=(*_NA, "3.3.2"),
        status="adapted",
    ),
    "notification": ComponentContract(
        key="notification",
        role="status",
        pattern="live-region",
        module="feedback/notification.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(_b("ENTER", "activate", source="native"),),
        states=(),
        name_source="tooltip",
        wcag=(_KB, *_FV, *_NA),
        status="adapted",
    ),
    "progress_bar": ComponentContract(
        key="progress_bar",
        role="progressbar",
        pattern="progress",
        module="feedback/progress_bar.py",
        focus=FocusPolicy(mode="none", initial="none"),
        keys=(),
        states=("disabled",),
        name_source="semantics_label",
        wcag=(*_NA,),
        status="adapted",
    ),
    "loading": ComponentContract(
        key="loading",
        role="status",
        pattern="live-region",
        module="feedback/loading.py",
        focus=FocusPolicy(mode="none", initial="none"),
        keys=(),
        states=(),
        name_source="semantics_label",
        wcag=(*_NA,),
        status="adapted",
    ),
    # -- 容器与组合族 -----------------------------------------------------
    "card": ComponentContract(
        key="card",
        role="group",
        pattern="card",
        module="layout/card.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(_b("ENTER", "activate", source="native"),),
        states=("selected",),
        name_source="text",
        wcag=(_KB, *_FV, *_NA),
        status="partial",
    ),
    "stack": ComponentContract(
        key="stack",
        role="group",
        pattern="layered-stack",
        module="layout/stack.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(_b("ESCAPE", "dismiss", wcag=_ESC),),
        states=(),
        name_source="tooltip",
        wcag=(_KB, *_FV, _ESC),
        status="partial",
    ),
    "panel_field": ComponentContract(
        key="panel_field",
        role="group",
        pattern="popup-trigger",
        module="input/panel_field.py",
        focus=FocusPolicy(mode="tab", initial="trigger", restore=True),
        keys=(
            _b("ENTER", "open", source="native"),
            _b("ESCAPE", "dismiss", wcag=_ESC),
        ),
        states=("expanded", "disabled"),
        name_source="label",
        wcag=(_KB, *_FV, *_NA, _ESC),
        status="partial",
    ),
    "image_picker": ComponentContract(
        key="image_picker",
        role="button",
        pattern="file-picker",
        module="input/image_picker.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(
            _b("ENTER", "activate", source="native"),
            _b("SPACE", "activate", source="native"),
        ),
        states=("disabled",),
        name_source="tooltip",
        wcag=(_KB, *_FV, *_NA),
        status="partial",
    ),
    "bread_crumb": ComponentContract(
        key="bread_crumb",
        role="navigation",
        pattern="breadcrumb",
        module="navigation/bread_crumb.py",
        focus=FocusPolicy(mode="tab", initial="none"),
        keys=(_b("ENTER", "activate", source="native"),),
        states=("disabled",),
        name_source="text",
        wcag=(_KB, *_FV, *_NA),
        status="partial",
    ),
    "heatmap": ComponentContract(
        key="heatmap",
        role="grid",
        pattern="data-grid",
        module="display/heatmap.py",
        focus=FocusPolicy(mode="roving", orientation="grid", initial="active"),
        keys=(
            _b("ARROW_DOWN", "focus.next.row"),
            _b("ARROW_UP", "focus.previous.row"),
            _b("ARROW_LEFT", "focus.previous.col"),
            _b("ARROW_RIGHT", "focus.next.col"),
            _b("ENTER", "activate"),
        ),
        states=("selected",),
        name_source="tooltip",
        wcag=(_KB, *_FV, _FO, *_NA),
        status="partial",
    ),
}

# ---------------------------------------------------------------------------
# 键名归一与弦匹配
# ---------------------------------------------------------------------------
#: 常见别名 → ``ft.KeyboardKey`` 成员名。Flet 的 ``value`` 与 Web/DOM 写法不同，
#: 统一在这里收口，组件里只写规范名或 ``ft.KeyboardKey`` 枚举。
_KEY_ALIASES: dict[str, str] = {
    " ": "SPACE",
    "SPACEBAR": "SPACE",
    "ESC": "ESCAPE",
    "RETURN": "ENTER",
    "NUMPADENTER": "NUMPAD_ENTER",
    "DOWN": "ARROW_DOWN",
    "UP": "ARROW_UP",
    "LEFT": "ARROW_LEFT",
    "RIGHT": "ARROW_RIGHT",
    "ARROWDOWN": "ARROW_DOWN",
    "ARROWUP": "ARROW_UP",
    "ARROWLEFT": "ARROW_LEFT",
    "ARROWRIGHT": "ARROW_RIGHT",
    "PAGEUP": "PAGE_UP",
    "PAGEDOWN": "PAGE_DOWN",
    "PGUP": "PAGE_UP",
    "PGDN": "PAGE_DOWN",
    "DEL": "DELETE",
    "BACKSPACE": "BACKSPACE",
    "TAB": "TAB",
    "HOME": "HOME",
    "END": "END",
}

#: ``ft.KeyboardKey`` 导航键的枚举名集合；不 import flet，用名字校验契约。
_CANONICAL_KEYS: frozenset[str] = frozenset(
    {
        "SPACE", "ENTER", "ESCAPE", "TAB", "BACKSPACE", "DELETE",
        "HOME", "END", "PAGE_UP", "PAGE_DOWN",
        "ARROW_UP", "ARROW_DOWN", "ARROW_LEFT", "ARROW_RIGHT",
        "SHIFT", "CONTROL", "ALT", "META",
    }
)


def normalize_key(key: object) -> str:
    """把 ``ft.KeyboardKey`` / 字符串归一到规范键名。

    * 枚举：取 ``.name``（``ft.KeyboardKey.ARROW_DOWN`` → ``"ARROW_DOWN"``）；
    * 已知别名（``"ArrowDown"`` / ``"Arrow Down"`` / ``" "`` / ``"ESC"``）→ 规范名；
    * 未知打印键（如 ``"Ü"`` / ``"a"``）原样返回，供 typeahead 使用。

    这样组件可以直接拿 ``e.key``（1.2 里是枚举）调用，不必自己拆 ``value``。
    """
    if key is None:
        return ""
    name = getattr(key, "name", None)
    if isinstance(name, str):
        return name
    text = str(key)
    if text == " ":
        return "SPACE"
    if len(text) > 1:
        text = text.strip()
    compact = "".join(text.split()).upper()
    if compact in _KEY_ALIASES:
        return _KEY_ALIASES[compact]
    if compact in _CANONICAL_KEYS or (compact.isascii() and len(compact) > 1 and compact.isupper()):
        return compact
    # 单字符打印键保留原样（大小写不动，匹配时由调用方 casefold）
    return text


def chord(
    key: object,
    *,
    ctrl: bool = False,
    shift: bool = False,
    alt: bool = False,
    meta: bool = False,
) -> str:
    """生成确定性的键弦 ID，修饰键顺序固定为 ``ctrl+alt+shift+meta``。"""
    parts = [name for name, on in zip(_MOD_ORDER, (ctrl, alt, shift, meta)) if on]
    parts.append(normalize_key(key))
    return "+".join(parts)


def match_binding(
    bindings: Iterable[KeyBinding],
    key: object,
    *,
    ctrl: bool = False,
    shift: bool = False,
    alt: bool = False,
    meta: bool = False,
) -> KeyBinding | None:
    """在一组绑定中命中当前按键；未命中返回 ``None``。"""
    want = chord(key, ctrl=ctrl, shift=shift, alt=alt, meta=meta)
    for item in bindings:
        if item.chord == want:
            return item
    return None


def get_contract(key: str) -> ComponentContract | None:
    """按组件键取契约；不存在返回 ``None``。"""
    return CONTRACT.get(key)


def bindings_for(key: str, *, source: str | None = None) -> tuple[KeyBinding, ...]:
    """取某组件的键位表；``source`` 可筛 ``native`` / ``custom``。"""
    spec = CONTRACT.get(key)
    if spec is None:
        return ()
    if source is None:
        return spec.keys
    return tuple(b for b in spec.keys if b.source == source)


# ---------------------------------------------------------------------------
# 纯键盘导航算法：与 Flet 无关，Agent 可直接 import 复算
# ---------------------------------------------------------------------------
def _enabled(
    keys: Sequence[str], disabled: Iterable[str] = ()
) -> list[str]:
    blocked = set(disabled)
    return [k for k in keys if k not in blocked]


def roving_next(
    keys: Sequence[str],
    active: str | None,
    key: object,
    *,
    orientation: str = "vertical",
    loop: bool = False,
    disabled: Iterable[str] = (),
) -> str | None:
    """Roving tabindex：方向键 / Home / End 在同级项间移动焦点。

    Radix ``RovingFocusGroup`` 与 APG 的共同规则：

    * 只考虑未禁用项；``active`` 不在列表或已禁用时，从第一项起算；
    * ``orientation="vertical"`` 只响应 Up/Down，``horizontal`` 只响应 Left/Right，
      ``both`` 响应四个方向；``HOME`` / ``END`` 在任何朝向下都有效；
    * 到边界时按 ``loop`` 决定是否回绕，否则停在端点（不越界、不返回 ``None``）；
    * 空列表或全禁用返回 ``None``。

    Args:
        keys: 可聚焦项的有序键集（视觉顺序即 Tab 顺序，见 ``2.4.3``）。
        active: 当前焦点项。
        key: ``ft.KeyboardKey`` 或规范键名。
        orientation: 主轴方向。
        loop: 是否首尾相接。
        disabled: 不可聚焦项键集。
    """
    items = _enabled(keys, disabled)
    if not items:
        return None
    name = normalize_key(key)
    try:
        index = items.index(active) if active is not None else -1
    except ValueError:
        index = -1
    if index < 0:
        return items[0]

    horizontal = name in ("ARROW_LEFT", "ARROW_RIGHT")
    vertical = name in ("ARROW_UP", "ARROW_DOWN")
    axis_ok = (
        (orientation == "vertical" and vertical)
        or (orientation == "horizontal" and horizontal)
        or (orientation == "both" and (horizontal or vertical))
    )
    if name == "HOME":
        return items[0]
    if name == "END":
        return items[-1]
    if not axis_ok:
        return active

    step = 1 if name in ("ARROW_DOWN", "ARROW_RIGHT") else -1
    target = index + step
    if target < 0 or target >= len(items):
        if not loop:
            return active
        target %= len(items)
    return items[target]


def grid_next(
    rows: int,
    cols: int,
    row: int,
    col: int,
    key: object,
    *,
    loop: bool = True,
    disabled: Iterable[tuple[int, int]] = (),
) -> tuple[int, int] | None:
    """二维网格（日历 / 热力图 / 表格）的方向键移动，跳过禁用格。

    边界规则与 APG ``date grid`` 一致：Day 网格跨行连续（Row+1 / Col±7 的效果
    由调用方把 7 天展平成一维后交给 :func:`roving_next` 更自然）；本函数处理
    真正的 ``rows × cols`` 网格，越界按行/列回绕或夹住，全禁用返回 ``None``。
    """
    if rows <= 0 or cols <= 0:
        return None
    blocked = set(disabled)
    name = normalize_key(key)
    cur_r = min(max(row, 0), rows - 1)
    cur_c = min(max(col, 0), cols - 1)
    if (cur_r, cur_c) in blocked:
        for r in range(rows):
            for c in range(cols):
                if (r, c) not in blocked:
                    return (r, c)
        return None

    if name == "HOME":
        d_r, d_c = 0, -1
    elif name == "END":
        d_r, d_c = 0, 1
    elif name == "ARROW_UP":
        d_r, d_c = -1, 0
    elif name == "ARROW_DOWN":
        d_r, d_c = 1, 0
    elif name == "ARROW_LEFT":
        d_r, d_c = 0, -1
    elif name == "ARROW_RIGHT":
        d_r, d_c = 0, 1
    else:
        return (cur_r, cur_c)

    if name in ("HOME", "END"):
        # 行首 / 行尾：只在本行内找，跳过禁用格；本行全禁用则原地不动。
        order = range(cols) if name == "HOME" else range(cols - 1, -1, -1)
        for c in order:
            if (cur_r, c) not in blocked:
                return (cur_r, c)
        return (cur_r, cur_c)

    r, c = cur_r, cur_c
    for _ in range(rows * cols):
        r += d_r
        c += d_c
        if r < 0 or r >= rows or c < 0 or c >= cols:
            if not loop:
                return (cur_r, cur_c)
            # 横向越界跨到相邻行的起/末列；纵向越界回绕到首/末行同列。
            # 与 APG date grid 的日历直觉一致，不会在单行里打转。
            if d_r == 0:
                r = (cur_r + (1 if d_c > 0 else -1)) % rows
                c = 0 if d_c > 0 else cols - 1
            else:
                r = 0 if d_r > 0 else rows - 1
                c = cur_c
        if (r, c) not in blocked:
            return (r, c)
    return (cur_r, cur_c)


def typeahead_match(
    labels: Sequence[str],
    buffer: str,
    *,
    start: int = 0,
    loop: bool = True,
    disabled: Iterable[int] = (),
) -> int | None:
    """APG  typeahead：用累计字符前缀匹配可选项，跳过禁用项。

    ``buffer`` 是用户短时间内连打的字符（大小写不敏感）；从 ``start`` 的下一位
    开始找第一个前缀命中的项，找不到且 ``loop=True`` 时回到开头再找一轮。
    """
    if not labels or not buffer:
        return None
    blocked = set(disabled)
    n = len(labels)
    needle = buffer.casefold()
    begin = (start + 1) % n if loop else max(0, start + 1)
    end = n if loop else n
    for i in range(begin, end):
        idx = i % n
        if idx in blocked:
            continue
        if labels[idx].casefold().startswith(needle):
            return idx
    return None


def focus_after_close(
    keys: Sequence[str],
    removed: Iterable[str],
    active: str | None,
    *,
    fallback_index: int = 0,
) -> str | None:
    """关闭若干项后焦点应落到哪里（Radix FocusScope / APG tab close 规则）。

    * 当前焦点仍在 → 保持；
    * 当前焦点被关掉 → 取被关项原位置的**右邻**，没有右邻则取左邻；
    * 全关光 → ``None``；``active`` 给了却不在原列表里 → 取 ``fallback_index`` 夹逼。
    """
    gone = set(removed)
    remaining = [k for k in keys if k not in gone]
    if not remaining:
        return None
    if active is not None and active in remaining:
        return active
    if active is None or active not in keys:
        return remaining[max(0, min(fallback_index, len(remaining) - 1))]
    # 在原始顺序里找 active 的右邻，逐个跳过被删除项
    origin = list(keys)
    idx = origin.index(active)
    for pos in range(idx + 1, len(origin)):
        if origin[pos] not in gone:
            return origin[pos]
    for pos in range(idx - 1, -1, -1):
        if origin[pos] not in gone:
            return origin[pos]
    return remaining[0]


def trap_focus(
    focusables: Sequence[str],
    active: str | None,
    key: object,
    *,
    shift: bool = False,
    loop: bool = True,
) -> str | None:
    """模态焦点环内的 Tab / Shift+Tab；``ESCAPE`` 返回 ``None`` 交给调用方关闭。

    ``focusables`` 按视觉 Tab 顺序排好；空列表返回 ``None``。``key`` 可以是
    ``ft.KeyboardEvent``（读 ``.key`` / ``.shift``）、``ft.KeyboardKey``、
    规范键名或 :func:`chord` 产生的弦名（``"shift+TAB"``）。非循环模式下
    Tab 走到最后一个仍停住（调用方需提供明确的退出按钮满足 ``2.1.2``）。
    """
    if not focusables:
        return None
    raw_key = getattr(key, "key", key)
    shift = bool(getattr(key, "shift", False)) or shift
    if isinstance(raw_key, str) and "+" in raw_key:
        prefix, _, tail = raw_key.rpartition("+")
        shift = shift or "shift" in prefix.lower()
        raw_key = tail
    name = normalize_key(raw_key)
    if name == "ESCAPE":
        return None
    if name != "TAB":
        return active
    try:
        index = focusables.index(active) if active is not None else -1
    except ValueError:
        index = -1
    if index < 0:
        return focusables[len(focusables) - 1] if shift else focusables[0]
    step = -1 if shift else 1
    target = index + step
    if target < 0 or target >= len(focusables):
        if not loop:
            return active
        target %= len(focusables)
    return focusables[target]


# ---------------------------------------------------------------------------
# 契约自检与导出：给审计器、测试与 Agent 共用
# ---------------------------------------------------------------------------
def validate_contract() -> list[str]:
    """校验契约自身的一致性，返回违规说明列表（空 = 通过）。

    检查项：键唯一、角色/范式/模块非空、焦点模式与朝向合法、修饰键顺序合法、
    同一组件内键弦不冲突、WCAG 条款都在 :data:`WCAG_AA` 表内、状态/名称来源
    非空、``status`` 合法、焦点指标满足 WCAG 2.2 AA 基线。
    """
    errors: list[str] = []
    modes = {"tab", "roving", "trap", "none"}
    orientations = {"vertical", "horizontal", "both", "grid", "none"}
    initials = {"first", "active", "trigger", "none"}
    statuses = {"native", "adapted", "partial"}
    name_sources = {"label", "tooltip", "text", "semantics_label"}

    if float(FOCUS_CONTRACT["min_indicator_width"]) < 2.0:
        errors.append("FOCUS_CONTRACT.min_indicator_width 必须 >= 2.0")
    if float(FOCUS_CONTRACT["min_indicator_contrast"]) < 3.0:
        errors.append("FOCUS_CONTRACT.min_indicator_contrast 必须 >= 3.0")
    if float(FOCUS_CONTRACT["min_target_size"]) < 24.0:
        errors.append("FOCUS_CONTRACT.min_target_size 必须 >= 24.0")

    for key, spec in CONTRACT.items():
        tag = f"contract[{key}]"
        if spec.key != key:
            errors.append(f"{tag}: 表键与 spec.key 不一致")
        for attr in ("role", "pattern", "module"):
            if not getattr(spec, attr):
                errors.append(f"{tag}: {attr} 不能为空")
        if spec.focus.mode not in modes:
            errors.append(f"{tag}: 未知焦点模式 {spec.focus.mode}")
        if spec.focus.orientation not in orientations:
            errors.append(f"{tag}: 未知方向 {spec.focus.orientation}")
        if spec.focus.initial not in initials:
            errors.append(f"{tag}: 未知初始落点 {spec.focus.initial}")
        if spec.status not in statuses:
            errors.append(f"{tag}: 未知状态 {spec.status}")
        if spec.name_source not in name_sources:
            errors.append(f"{tag}: 未知名称来源 {spec.name_source}")
        if not spec.wcag:
            errors.append(f"{tag}: 至少声明一条 WCAG 条款")
        for criterion in (*spec.wcag, *(c for b in spec.keys for c in b.wcag)):
            if criterion not in WCAG_AA:
                errors.append(f"{tag}: 未登记的 WCAG 条款 {criterion}")
        seen: set[str] = set()
        for b in spec.keys:
            if b.source not in ("native", "custom"):
                errors.append(f"{tag}: 未知键位来源 {b.source}")
            if tuple(b.mods) != tuple(m for m in _MOD_ORDER if m in b.mods):
                errors.append(f"{tag}: 修饰键顺序不规范 {b.mods}")
            if b.chord in seen:
                errors.append(f"{tag}: 键位冲突 {b.chord}")
            seen.add(b.chord)
            if not b.action:
                errors.append(f"{tag}: 键位 {b.chord} 缺少动作 ID")
    return errors


def _plain(value: object) -> object:
    """dataclass / tuple → 纯 JSON 值，保证 ``json.loads(contract_json()) == contract_dict()``。"""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _plain(asdict(value))
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    return value


def contract_dict() -> dict[str, object]:
    """整份契约的 JSON 可序列化视图（Agent 查询入口）。"""
    return {
        "wcag_aa": dict(WCAG_AA),
        "focus_contract": dict(FOCUS_CONTRACT),
        "components": {
            key: {
                **_plain(asdict(spec)),
                "keys": [{**_plain(asdict(b)), "chord": b.chord} for b in spec.keys],
            }
            for key, spec in CONTRACT.items()
        },
        "violations": list(validate_contract()),
    }


def contract_json(*, indent: int = 2) -> str:
    """规范 JSON：键序固定、UTF-8 原文不转义，便于落盘与 diff。"""
    return json.dumps(contract_dict(), ensure_ascii=False, indent=indent, sort_keys=True)
