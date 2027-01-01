"""文档站搜索纯逻辑断言（不启窗口）。

覆盖：

1. 构建期搜索索引 JSON 与源码同步（组件别名 / 摘要 / 指南二级标题）；
2. 分词（ASCII 词 + 中文二元组 / 单字）与典型查询命中目标组件路由
   （表格分页 / 下拉框 / 日期选择器 / 通知 / 上传文件）；
3. 命中片段合并高亮；
4. 键盘选中项移动与边界（↑↓ / Enter / Esc）以及 Ctrl/Cmd+K 快捷键识别。

用法::

    python scripts/_docs_search_logic.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import flet as ft  # noqa: E402

import build_docs_search_index as index_builder  # noqa: E402
from docs import search as search_api  # noqa: E402
from docs.site import SEARCH_INDEX_FILE, build_index, load_search_index  # noqa: E402
from ui.core import catalog  # noqa: E402

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    """断言并记录一项结果。"""
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def check_true(name: str, condition: bool, detail: str = "") -> None:
    """断言布尔条件，失败时附带可读细节。"""
    global _passed
    if condition:
        _passed += 1
        print(f"PASS  {name}")
    else:
        suffix = f": {detail}" if detail else ""
        _fails.append(f"{name}{suffix}")
        print(f"FAIL  {name}{suffix}")


def section(title: str) -> None:
    """打印分节标题。"""
    print(f"\n== {title} ==")


def _tr(key: str, /, **params: Any) -> str:
    """测试用翻译桩：只需让页面文案稳定可区分即可。"""
    return key


section("构建期索引 JSON：与源码同步且结构完整")

check_true("索引文件存在", SEARCH_INDEX_FILE.exists(), str(SEARCH_INDEX_FILE))
raw_index = json.loads(SEARCH_INDEX_FILE.read_text(encoding="utf-8"))
expected_text = index_builder.render_payload(index_builder.build_payload())
check_true(
    "索引与 build_docs_search_index.py 同步",
    SEARCH_INDEX_FILE.read_text(encoding="utf-8") == expected_text,
    "请运行 python scripts/build_docs_search_index.py",
)
components = raw_index.get("components")
check_true("components 为字典", isinstance(components, dict), type(components).__name__)
visible_keys = {
    item.key for category in catalog.GROUPS for item in category.visible
}
check_true(
    "索引覆盖全部目录可见组件",
    isinstance(components, dict) and set(components) == visible_keys,
    f"missing={sorted(visible_keys - set(components or {}))} "
    f"extra={sorted(set(components or {}) - visible_keys)}",
)
check_true(
    "索引运行期读取返回同一份数据",
    load_search_index() == raw_index,
)
for key, expected_alias in (
    ("table", "表格"),
    ("select_box", "下拉框"),
    ("date_input", "日期选择"),
    ("notification", "通知"),
    ("file_picker", "文件"),
):
    entry = components.get(key) if isinstance(components, dict) else None
    aliases = entry.get("aliases", []) if isinstance(entry, dict) else []
    check_true(
        f"{key} 含目录中文别名 {expected_alias}",
        expected_alias in aliases,
    )
    check_true(
        f"{key} 带一句话摘要",
        bool(isinstance(entry, dict) and str(entry.get("summary", "")).strip()),
    )
check_true(
    "table 带 SPEC.tags 别名（分页 / datatable）",
    {"分页", "datatable"} <= set(components.get("table", {}).get("aliases", [])),
)
headings = raw_index.get("headings")
check_true("headings 为列表且非空", isinstance(headings, list) and bool(headings))
check_true(
    "指南二级标题带 key / anchor / route",
    all(
        isinstance(item, dict)
        and item.get("key")
        and item.get("anchor")
        and item.get("route")
        for item in headings
    ),
)
check_true(
    "架构指南的二级标题进索引",
    any(
        item.get("page") == "architecture" and item.get("anchor") == "layers"
        for item in headings
    ),
)

section("分词：ASCII 词 + 中文二元组 / 单字")

tokens = search_api.tokenize("date input 表格分页")
for token in ("date", "input", "表格", "格分", "分页", "表", "格", "分", "页"):
    check_true(f"分词含 {token}", token in tokens)
check(
    "分词去重且保留顺序",
    search_api.tokenize("日期日期"),
    ("日期", "期日", "日", "期"),
)
check("空串分词为空", search_api.tokenize("   "), ())

section("典型查询命中间组件路由")

hits = build_index(_tr)
expected_routes: dict[str, str] = {
    "表格分页": "/components/layout/table",
    "下拉框": "/components/form/select_box",
    "日期选择器": "/components/form/date_input",
    "通知": "/components/feedback/notification",
    "上传文件": "/components/form/file_picker",
}
for query, route in expected_routes.items():
    ranked = search_api.search(hits, query)
    top = ranked[0] if ranked else None
    check(f"查询「{query}」命中目标路由", top.route if top else None, route)
    check_true(
        f"查询「{query}」按得分降序",
        all(
            search_api.score_hit(ranked[i], query)
            >= search_api.score_hit(ranked[i + 1], query)
            for i in range(len(ranked) - 1)
        ),
    )
check(
    "空查询保持原顺序",
    search_api.search(hits, ""),
    list(hits),
)
check(
    "limit 截断",
    len(search_api.search(hits, "表格", limit=2)),
    2,
)

section("高亮：命中片段合并")

spans = search_api.highlight_spans("Table 表格", "表格")
check("高亮拼回原文", "".join(piece for piece, _ in spans), "Table 表格")
check(
    "高亮命中片段含表格",
    [piece for piece, matched in spans if matched],
    ["表格"],
)
spans = search_api.highlight_spans("DateInput 日期选择", "date 日期")
check(
    "ASCII 大小写不敏感且相邻命中合并",
    [piece for piece, matched in spans if matched],
    ["Date", "日期"],
)
check(
    "无查询不高亮",
    search_api.highlight_spans("Table", ""),
    (("Table", False),),
)
check(
    "无命中不高亮",
    search_api.highlight_spans("Table", "zzz"),
    (("Table", False),),
)

section("键盘选中项移动与边界")

check("下移一格", search_api.handle_palette_key("ARROW_DOWN", 0, 3), ("move", 1))
check("上移一格", search_api.handle_palette_key("ARROW_UP", 2, 3), ("move", 1))
check("顶部再上移不越界", search_api.handle_palette_key("ARROW_UP", 0, 3), ("move", 0))
check("底部再下移不越界", search_api.handle_palette_key("ARROW_DOWN", 2, 3), ("move", 2))
check("空列表不移位", search_api.handle_palette_key("ARROW_DOWN", 0, 0), ("move", 0))
check(
    "枚举键同样识别",
    search_api.handle_palette_key(ft.KeyboardKey.ARROW_DOWN, 1, 3),
    ("move", 2),
)
check("Enter 打开当前项", search_api.handle_palette_key("ENTER", 5, 3), ("open", 2))
check("Esc 关闭", search_api.handle_palette_key("ESCAPE", 1, 3), ("close", 1))
check("其他按键不动", search_api.handle_palette_key("a", 1, 3), ("none", 1))
check("clamp 下界", search_api.clamp_selection(-3, 4), 0)
check("clamp 上界", search_api.clamp_selection(9, 4), 3)
check("step 空列表", search_api.step_selection(0, 1, 0), 0)


class _Event:
    """键盘事件桩：只带快捷键判断需要的字段。"""

    def __init__(self, key: object, *, ctrl: bool = False, meta: bool = False) -> None:
        self.key = key
        self.ctrl = ctrl
        self.meta = meta


section("快捷键与页面分发")

check_true(
    "Ctrl+K 识别",
    search_api.is_open_shortcut(_Event("k", ctrl=True)),
)
check_true(
    "Cmd+K 识别",
    search_api.is_open_shortcut(_Event(ft.KeyboardKey.K, meta=True)),
)
check_true(
    "单独按 K 不触发",
    not search_api.is_open_shortcut(_Event("k")),
)
check_true(
    "Ctrl+J 不触发",
    not search_api.is_open_shortcut(_Event("j", ctrl=True)),
)
opened: list[bool] = []


def _open() -> None:
    opened.append(True)


search_api.handle_page_key(_Event("k", ctrl=True), on_open=_open)
check("无面板时 Ctrl+K 打开搜索", len(opened), 1)
seen: list[object] = []


def _palette_key(event: object) -> None:
    seen.append(event)


cleanup = search_api.install_palette_keys(_palette_key)
event = _Event("ESCAPE")
search_api.handle_page_key(event, on_open=_open)
check("面板打开时按键交给面板", seen, [event])
check("面板打开时 Ctrl+K 不重复触发打开", len(opened), 1)
cleanup()
cleanup()

section("结构断言：面板可访问名称与焦点回归")

search_src = (ROOT / "docs" / "search.py").read_text(encoding="utf-8")
shell_src = (ROOT / "docs" / "shell.py").read_text(encoding="utf-8")
check_true("结果行用 semantic_button 带可访问名称", "semantic_button(" in search_src)
check_true("结果行传 selected 选中态", "selected=active" in search_src)
check_true("输入框 autofocus", "autofocus=True" in search_src)
check_true("外壳关闭时恢复触发按钮焦点", "restore_trigger_focus(page)" in shell_src)
check_true("外壳安装页面键盘处理器", "install_page_key_handler" in shell_src)
check_true("触发器是真实按钮（支持 focus）", "ft.TextButton(" in shell_src)

# ---------------------------------------------------------------------------
if _fails:
    print(f"\n{len(_fails)} 项失败 / {_passed} 项通过")
    for item in _fails:
        print("  -", item)
    sys.exit(1)
print(f"\n全部 {_passed} 项通过")
