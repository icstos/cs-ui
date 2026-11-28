"""AutoComplete 的纯逻辑契约（无需窗口）。

守四条不变量：

1. **继承关系**：内核真是 ``ft.AutoComplete`` 子类，默认浮层高度来自令牌；
2. **检索口径**：前缀优先于包含、包含优先于别名，大小写不敏感，同分保序，限量；
3. **原生过滤配合**：每条下发的 suggestion 的 key 都含用户输入，否则 Flutter
   侧第二遍 ``contains`` 会把本地选出来的候选又滤掉；
4. **事件去事件化**：原生 ``on_change`` / ``on_select`` 仍生效，且能额外拿到纯文本 / 业务选项。

用法::

    python scripts/_auto_complete_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import flet as ft

from ui.core import catalog
from ui.core.tokens import CONTROL_HEIGHT, SPACE
from ui.input.auto_complete import (
    DEFAULT_LIST_HEIGHT,
    DEFAULT_MAX_SUGGESTIONS,
    SUGGESTION_ROWS,
    AutoComplete,
    AutoCompleteCore,
    AutoCompleteOption,
    filter_index,
    index_options,
    input_padding_y,
    make_suggestions,
)

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: got={got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


# ---------------------------------------------------------------------------
print("\n== 继承与令牌 ==")
check("内核继承 ft.AutoComplete", issubclass(AutoCompleteCore, ft.AutoComplete), True)
check(
    "浮层默认高度 = 五行 × sm 行高 + 一档间距",
    DEFAULT_LIST_HEIGHT,
    CONTROL_HEIGHT["sm"] * SUGGESTION_ROWS + SPACE["1"],
)
check("内核默认高度自己也是令牌值", AutoCompleteCore().suggestions_max_height, DEFAULT_LIST_HEIGHT)
check("默认候选上限是正整数", DEFAULT_MAX_SUGGESTIONS > 0, True)
check(
    "私有映射不是 dataclass 字段（冻结树陷阱）",
    "_option_map" in AutoCompleteCore.__dataclass_fields__,
    False,
)
check(
    "组件已在目录登记",
    catalog.route("auto_complete"),
    "/components/form/auto_complete",
)
check("文件选择仍在表单末尾（归组没被新组件打断）", catalog.GROUP_OF["file_picker"], "form")

# 原生 TextField 没有 height：body 行盒比外壳矮，必须上下补高否则文字贴顶。
_body_line = 14 * 1.618  # text_style("body"): size × leading
check(
    "垂直补高 = (外壳高 - 行盒高)/2",
    round(input_padding_y(14, 1.618), 3),
    round((CONTROL_HEIGHT["md"] - _body_line) / 2, 3),
)
check("补高为正（行盒确实比外壳矮）", input_padding_y(14, 1.618) > 0, True)
check("行盒比外壳高时不补高", input_padding_y(20, 2.0, shell_height=36), 0)

# ---------------------------------------------------------------------------
print("\n== 索引与检索 ==")
raw = (
    "北京",
    AutoCompleteOption("sh", "上海", ("shanghai", "SH")),
    AutoCompleteOption("bj2", "北京", ("北京二号",)),  # 同名不同值
    AutoCompleteOption("gz", "广州", ("guangzhou",)),
)
idx = index_options(raw)
check("索引长度与输入一致", len(idx), len(raw))
check("key 唯一（同名候选不串台）", len({item.key for item in idx}), len(idx))
check("显示文案取自 label，回落 value", [item.display for item in idx][:2], ["北京", "上海"])

check("中文命中", [i.display for i in filter_index(idx, "北京")], ["北京", "北京"])
check("大小写不敏感（原生同口径）", [i.display for i in filter_index(idx, "sh")], ["上海"])
check("别名命中", [i.display for i in filter_index(idx, "guangzhou")], ["广州"])
check("无命中返回空", filter_index(idx, "火星"), ())

ranked = filter_index(idx, "北")
check("同分保持原始顺序", [i.option.value for i in ranked], ["北京", "bj2"])
prefix_idx = index_options(
    [AutoCompleteOption("a", "上海"), AutoCompleteOption("b", "海边")]
)
check(
    "前缀优先于包含",
    [i.option.value for i in filter_index(prefix_idx, "海")],
    ["b", "a"],
)
check("同分保持原始顺序（空输入）", [i.option.value for i in filter_index(idx, "")], ["北京", "sh", "bj2", "gz"])
check("限量生效", len(filter_index(idx, "北", limit=1)), 1)
check("limit 非正时至少给一条", len(filter_index(idx, "北", limit=0)), 1)

print("\n== 下发给 Flutter 的 suggestion ==")
shown = filter_index(idx, "sh")
suggestions = make_suggestions(shown)
check("suggestion 条数与本地筛选一致", len(suggestions), len(shown))
check(
    "每条 key 都含输入（否则原生那一遍会滤掉）",
    all("sh" in s.key.lower() for s in suggestions),
    True,
)
check("value 是显示文案而不是业务值", suggestions[0].value, "上海")

# ---------------------------------------------------------------------------
print("\n== 事件语义 ==")
received: list[tuple[str, object]] = []
core = AutoCompleteCore(
    on_change_text=lambda text: received.append(("text", text)),
    on_select_option=lambda option: received.append(("option", option.value)),
)
option = AutoCompleteOption("bj", "北京")
core._option_map = {"bj#0": option}
# 原生 change 事件：用最小事件对象，避免依赖 flet 的泛型事件构造细节。
core.on_change(SimpleNamespace(data="北", control=core))
check("纯文本回调拿到 data", received[-1], ("text", "北"))
native_seen: list[str] = []
core._user_change = lambda e: native_seen.append(e.data)
core.on_change(SimpleNamespace(data="北京", control=core))
check("原生 on_change 仍被转发", native_seen, ["北京"])

core.on_select(
    ft.AutoCompleteSelectEvent(
        name="select",
        control=core,
        index=0,
        selection=ft.AutoCompleteSuggestion(key="bj#0", value="北京"),
    )
)
check("业务选项回调拿到 AutoCompleteOption", received[-1], ("option", "bj"))
check("未知 key 不误回调", len(received), 3)
core.on_select(
    ft.AutoCompleteSelectEvent(
        name="select",
        control=core,
        index=1,
        selection=ft.AutoCompleteSuggestion(key="unknown", value="?"),
    )
)
check("未知 key 不增加回调", len(received), 3)

print("\n== 公共导出 ==")
check("模块导出 AutoComplete", callable(AutoComplete), True)
import ui

check("ui.AutoComplete 可取到", ui.AutoComplete is AutoComplete, True)
check("ui.AutoCompleteCore 可取到", issubclass(ui.AutoCompleteCore, ft.AutoComplete), True)

print(
    f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
    f"  (passed={_passed})"
)
if _fails:
    for line in _fails:
        print("  -", line)
    sys.exit(1)
