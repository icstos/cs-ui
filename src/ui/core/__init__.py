"""框架底座：设计令牌、主题、多语言、格式化、日志、文档套件。

**这个包的门面是惰性的**（PEP 562），理由和 :mod:`ui` 顶层一样，但代价更隐蔽：

``ui.core`` 是每个组件模块的父包 —— ``from ui.core.spec import Spec`` 这行看起来
只想要一个文档数据类，实际会先执行本文件的 ``__init__``。所以这里**不能有
star-import**：一旦有，只要 import 任何一个组件，就要连带加载 i18n（651 键 × 3 语
的文案表）、theme、logger（拖进 ``logging.handlers`` + ``pickle``）、format……
实测单项组件导入因此多付约 90~170ms，其中通常八成是当次根本用不到的。

现在改成 ``_ORIGIN`` 名字表 + 模块级 ``__getattr__``：

* ``from ui.core import t`` → 首次访问才导入 ``ui.core.i18n``，之后是普通属性；
* ``from ui.core.tokens import SPACE``（框架内部的常规写法）→ 只导入 tokens，
  不再因为父包 ``__init__`` 把整套底座拖进来；
* ``dir(ui.core)`` 仍返回完整名字表，IDE 补全与 ``from ui.core import *`` 不变。

新增导出时必须同时登记到 ``_ORIGIN``，否则 ``from ui.core import x`` 会报
``AttributeError``。
"""

from __future__ import annotations

import importlib
from typing import Any

# ---------------------------------------------------------------------------
# 名字 → 所属子模块。一张表就是全部事实：既驱动 __getattr__，也生成 __all__。
# 键按子模块聚类，于是同一族的名字在补全列表里是挨着的。
# ---------------------------------------------------------------------------
_ORIGIN: dict[str, str] = {
    # config —— 全局 logger 实例
    "logger": ".config",
    # constants —— 枚举与轻量标记类型
    "ButtonShape": ".constants",
    "ButtonSize": ".constants",
    "ButtonVariant": ".constants",
    "FeedbackStyle": ".constants",
    "LayoutType": ".constants",
    "StyleType": ".constants",
    # a11y —— 键盘与语义契约（纯标准库，可机检、可复算）
    "CONTRACT": ".a11y",
    "FOCUS_CONTRACT": ".a11y",
    "WCAG_AA": ".a11y",
    "ComponentContract": ".a11y",
    "FocusPolicy": ".a11y",
    "KeyBinding": ".a11y",
    "bindings_for": ".a11y",
    "chord": ".a11y",
    "contract_dict": ".a11y",
    "contract_json": ".a11y",
    "focus_after_close": ".a11y",
    "get_contract": ".a11y",
    "grid_next": ".a11y",
    "match_binding": ".a11y",
    "normalize_key": ".a11y",
    "roving_next": ".a11y",
    "trap_focus": ".a11y",
    "typeahead_match": ".a11y",
    "validate_contract": ".a11y",
    # float_layer —— 浮层可用性探测与 hook
    "overlay_usable": ".float_layer",
    "use_float_layer": ".float_layer",
    # format —— 日期 / 数字 / 列表的本地化格式化
    "calendar_title": ".format",
    "first_weekday": ".format",
    "format_date": ".format",
    "format_datetime": ".format",
    "format_list": ".format",
    "format_number": ".format",
    "format_time": ".format",
    "month_cell": ".format",
    "month_name": ".format",
    "weekday_names": ".format",
    # i18n —— 语言注册、翻译查表、声明式切换
    "FileStore": ".i18n",
    "I18nProvider": ".i18n",
    "I18nState": ".i18n",
    "Language": ".i18n",
    "LanguageRegistry": ".i18n",
    "LanguageSwitcher": ".i18n",
    "LocaleStore": ".i18n",
    "MemoryStore": ".i18n",
    "Translator": ".i18n",
    "available_languages": ".i18n",
    "canonical": ".i18n",
    "configure": ".i18n",
    "current_language": ".i18n",
    "current_locale": ".i18n",
    "i18n_context": ".i18n",
    "i18n_registry": ".i18n",
    "i18n_state": ".i18n",
    "load_catalogs": ".i18n",
    "missing_keys": ".i18n",
    "plural_category": ".i18n",
    "register_language": ".i18n",
    "register_messages": ".i18n",
    "register_plural_rule": ".i18n",
    "reset_registry": ".i18n",
    "set_locale": ".i18n",
    "system_locale": ".i18n",
    "t": ".i18n",
    "tl": ".i18n",
    "tn": ".i18n",
    "use_i18n": ".i18n",
    "use_t": ".i18n",
    "validate": ".i18n",
    # empty —— 空状态（单行 / 整块两种形态，所有组件共用）
    # 组件内部一直用它们；应用层同样需要（列表为空、搜索无结果、面板未选），
    # 所以提到门面上，免得每个应用再手绘一遍"图标 + 一行灰字"。
    "EMPTY_HEIGHT": ".empty",
    "EMPTY_ICON_BOX": ".empty",
    "EMPTY_LINE_HEIGHT": ".empty",
    "empty_block": ".empty",
    "empty_line": ".empty",
    # icons —— 语义图标（一个动作一个图标，见 ui.core.icons）
    # 只导出"表达约定"的那几个；CLOSE / SEARCH 这类通用名留在 ui.core.icons 里，
    # 免得 ui.core 顶层出现一堆看不出用途的单词。
    "DISCLOSURE": ".icons",
    "PANEL_CLOSE": ".icons",
    "PANEL_OPEN": ".icons",
    "STEP_DOWN": ".icons",
    "STEP_UP": ".icons",
    # styles —— 输入类控件的统一外观
    "INPUT_HEIGHT": ".styles",
    "INPUT_RADIUS": ".styles",
    "outline_input": ".styles",
    "underline_input": ".styles",
    # fastpath —— 控件构造快路径（热路径逐行逐格造控件时用，见 ui.core.fastpath）
    "fast_control": ".fastpath",
    "fast_value": ".fastpath",
    # fonts —— 随包字体（阿里巴巴普惠体 Regular/Bold / JetBrains Mono）+ 平台回退链
    "BOLD_FAMILY": ".fonts",
    "BOLD_FONT_FILE": ".fonts",
    "BOLD_WEIGHT_MIN": ".fonts",
    "BODY_FAMILY": ".fonts",
    "FONT_ASSETS_DIR": ".fonts",
    "MONO_FAMILY": ".fonts",
    "active_family": ".fonts",
    "apply_fonts": ".fonts",
    "body_font_fallback": ".fonts",
    "cjk_advance_em": ".fonts",
    "family_for_weight": ".fonts",
    "font_sources": ".fonts",
    "get_body_font_config": ".fonts",
    "get_monospace_font_config": ".fonts",
    "install_weight_hook": ".fonts",
    "is_bold_weight": ".fonts",
    "mono_advance_em": ".fonts",
    "monospace_family": ".fonts",
    "monospace_font_fallback": ".fonts",
    "register_fonts": ".fonts",
    "stage_fonts": ".fonts",
    # theme —— 明暗模式、表面策略、主色种子
    "MODES": ".theme",
    "ThemeProvider": ".theme",
    "ThemeState": ".theme",
    "ThemeSwitcher": ".theme",
    "apply_theme": ".theme",
    "build_theme": ".theme",
    "current_mode": ".theme",
    "themed": ".theme",
    "theme_context": ".theme",
    "theme_state": ".theme",
    "use_theme": ".theme",
    "use_theme_colors": ".theme",
    # session —— 页面级 UI 会话（主题 / 语言 / 响应式 / 减弱动效按页隔离）
    "SessionContext": ".session",
    "UiSession": ".session",
    "all_sessions": ".session",
    "bind_session": ".session",
    "current_session": ".session",
    "default_session": ".session",
    "provide_session": ".session",
    "session_for": ".session",
    "unbind_session": ".session",
    # responsive —— 断点 → 三档窗口类；只在跨档时通知
    "COLUMNS": ".responsive",
    "ResponsiveState": ".responsive",
    "SIZE_CLASSES": ".responsive",
    "Viewport": ".responsive",
    "apply_responsive": ".responsive",
    "at_least": ".responsive",
    "pick": ".responsive",
    "resolve": ".responsive",
    "responsive_context": ".responsive",
    "responsive_state": ".responsive",
    "size_class": ".responsive",
    "update": ".responsive",
    "use_responsive": ".responsive",
    "viewport": ".responsive",
    # tokens —— 设计令牌（间距 / 圆角 / 字号 / 图标 / 控件高 / 状态层 / 语义色 / 断点）
    "BREAKPOINT": ".tokens",
    "CONTENT_MAX": ".tokens",
    "CONTROL_HEIGHT": ".tokens",
    "DISABLED_OPACITY": ".tokens",
    "DURATION": ".tokens",
    "ELEVATION": ".tokens",
    "FONT_SIZE": ".tokens",
    "FONT_WEIGHT": ".tokens",
    "GAP": ".tokens",
    "GAP_LOOSE": ".tokens",
    "GAP_TIGHT": ".tokens",
    "ICON_SIZE": ".tokens",
    "PAD": ".tokens",
    "PAD_LOOSE": ".tokens",
    "PAGE_PAD": ".tokens",
    "PRIMARY_SEEDS": ".tokens",
    "RADIUS": ".tokens",
    "SELECTED_OPACITY": ".tokens",
    "SEMANTIC": ".tokens",
    "SEMANTIC_ON": ".tokens",
    "SEMANTIC_ROLES": ".tokens",
    "SEMANTIC_TEXT": ".tokens",
    "SEMANTIC_TINT": ".tokens",
    "SEMANTIC_WASH": ".tokens",
    "SPACE": ".tokens",
    "SPACE_STEPS": ".tokens",
    "STATE": ".tokens",
    "THEME_COLORS": ".tokens",
    "THEME_MODES": ".tokens",
    "AccentTone": ".tokens",
    "ThemeModeColors": ".tokens",
    "ACCENT_ROLES": ".tokens",
    "M3_ACCENT": ".tokens",
    "accent_fill": ".tokens",
    "accent_on": ".tokens",
    "accent_soft": ".tokens",
    "accent_text": ".tokens",
    "accent_wash": ".tokens",
    "disabled_layer": ".tokens",
    "elevation": ".tokens",
    "focus_border": ".tokens",
    "focus_ring": ".tokens",
    "hairline": ".tokens",
    "on_semantic": ".tokens",
    "overlay": ".tokens",
    "scrim": ".tokens",
    "selected_layer": ".tokens",
    "semantic": ".tokens",
    "semantic_text": ".tokens",
    "state_layer": ".tokens",
    "theme_colors": ".tokens",
    # motion —— 动效令牌与编排规范（角色 → 时长档 + 缓动档）
    "DEFAULT_ROLE": ".motion",
    "EASING": ".motion",
    "FRAME_MS": ".motion",
    "MOTION": ".motion",
    "MOTION_ROLES": ".motion",
    "MotionSpec": ".motion",
    "animate": ".motion",
    "animate_style": ".motion",
    "curve_of": ".motion",
    "duration_of": ".motion",
    "motion_spec": ".motion",
    "motion_table": ".motion",
    "reduced_motion": ".motion",
    "set_reduced_motion": ".motion",
    # typography —— 排印系统（行高 / 字距 / 字重 / 节奏 / 分栏比例）
    "BODY": ".typography",
    "GRID": ".typography",
    "HEADING": ".typography",
    "HEADING_WEIGHT": ".typography",
    "LEADING_CODE": ".typography",
    "LEADING_PROSE": ".typography",
    "MAX_TRACKING": ".typography",
    "PHI": ".typography",
    "RHYTHM": ".typography",
    "ROLES": ".typography",
    "SPLIT": ".typography",
    "Role": ".typography",
    "cols": ".typography",
    "leading": ".typography",
    "line_box": ".typography",
    "role": ".typography",
    "split": ".typography",
    "text_style": ".typography",
    "tracking": ".typography",
}

# __all__ 由 _ORIGIN 表推导（数量不写死在这里，手写两遍必然漂移）；
# ruff 只能看到字面量，认不出 sorted() 返回的就是 list。
__all__ = sorted(_ORIGIN)


def __getattr__(name: str) -> Any:
    """按需导入并缓存（PEP 562）。未登记的名字按子模块兜底。"""
    origin = _ORIGIN.get(name)
    if origin is not None:
        value = getattr(importlib.import_module(origin, __name__), name)
    else:
        try:
            value = importlib.import_module(f".{name}", __name__)
        except ModuleNotFoundError:
            raise AttributeError(
                f"module {__name__!r} has no attribute {name!r}"
            ) from None
    globals()[name] = value  # 缓存：后续访问不再走 __getattr__
    return value


def __dir__() -> list[str]:
    """完整名字表（含尚未加载的），供 IDE 补全与 ``from ui.core import *``。"""
    return sorted({*globals(), *_ORIGIN})
