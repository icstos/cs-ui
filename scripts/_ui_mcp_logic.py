"""ui-mcp 索引与查询逻辑单测（本项目范式：scripts/_<模块>_logic.py）。

断言五件事：

1. **索引完整性** —— 每个组件都有 kind/pattern/module，且范式与代码一致
   （`observable` 的类真的有 `ui()`，`static` 的真的是 flet 控件）；
2. **建索引用到的内省技巧** —— 字段只取本类声明的（`@ft.observable` 代理链、
   `@ft.control` 拍平都不该让字段丢失或串味）；令牌常量只收底座模块的 `__all__`；
3. **查询层** —— 名称/别名/继承链/枚举/常量/不存在符号的行为，含**只差大小写**
   的同名符号（`Viewport` 类 vs `viewport()` 函数）；
4. **中文检索** —— "按钮"必须命中 Button、"间距"必须命中 SPACE（依赖手写别名表）；
5. **项目目录回流** —— `ui.core.catalog` 的中文名、SPEC 示例与官网路由都进索引，
   中文检索与 `get_api` 的真实用法覆盖全部文档组件；
6. **条款与新鲜度** —— 经验条款要跟着框架更新（1.2.3 基线 / 响应式 / 色板 /
   TextField 高度陷阱），`staleness()` 同时盯源码 mtime 与 ui/flet 版本漂移。

跑法：``python scripts/_ui_mcp_logic.py``
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import inspect

import flet as ft

from ui.core import catalog
from ui_mcp import aliases, guidelines, paths
from ui_mcp.build import WATCHED_GLOBS, build, staleness
from ui_mcp.docs import DocsIndex
from ui_mcp.examples import ExamplesIndex, truncate_code_by_budget
from ui_mcp.store import (
    _KIND_WEIGHTS,
    _has_substantive_match,
    api_store,
    render_listing,
    render_text,
)

PASSED = 0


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


# ---------------------------------------------------------------- 索引产物
print("=== 索引产物存在 ===")
# api.json / docs.json 被 .gitignore 忽略（生成物不进版本库）：新克隆的工作区
# 直接跑测试时先按服务器同款规则补建一次，不让「没手动 build」变成红灯。
if "error" in api_store.meta or staleness()["ok"] is False:
    build()
    api_store.reset()
for path in (paths.api_json(), paths.examples_json(), paths.docs_json()):
    check_true(f"{path.name} 已生成", path.exists())

import ui_mcp.server as server  # noqa: E402

meta = api_store.meta
check_true("meta 里有 ui 版本", bool(meta.get("version")))
check_true("meta 里有 flet 版本", bool(meta.get("flet")))
check_true("组件数 > 60", meta["counts"]["components"] > 60)
check_true("外部祖先数 > 20", meta["counts"]["ancestors"] > 20)

print()
print("=== 每个组件条目字段完整 ===")
required = ("name", "module", "kind", "pattern", "exported", "bases")
broken = [
    e["name"]
    for bucket in ("components", "types", "functions", "enums")
    for e in api_store.entries(bucket)
    if any(key not in e for key in required if bucket != "functions")
]
check("缺字段的条目", broken, [])

names = {e["name"] for e in api_store.entries("components")}
check("别名导致的重复 Header_1 已合并", len([n for n in names if n == "Header_1"]), 1)

# ---------------------------------------------------------------- 内省正确性
print()
print("=== 内省：字段归属 ===")
import ui

button = api_store.get("Button")
check(
    "Button 是主题感知函数组件（渲染为 ft.Button）",
    (button["kind"], button["pattern"]),
    ("function", "function"),
)
button_args = {a["name"]: a for a in button["args"]}
check("Button 第一个参数是 content", button["args"][0]["name"], "content")
check_true(
    "Button 签名含自家参数（style_type / variant / size / shape / plain / is_primary / height / elevation）",
    {
        "style_type",
        "variant",
        "size",
        "shape",
        "plain",
        "is_primary",
        "height",
        "elevation",
    }
    <= set(button_args),
)
check("Button 的 elevation 默认 0", button_args["elevation"]["default"], "0")

input_entry = api_store.get("Input")
input_names = [p["name"] for p in input_entry["properties"]]
check_true("Input 不含继承来的 label 字段", "label" not in input_names)
check_true("Input 含自家 value 字段", "value" in input_names)
check("Input 继承块", [b["from"] for b in input_entry["inherited"]], ["Label"])

# 范式与真实代码一致
for entry in api_store.entries("components"):
    if entry["pattern"] == "observable" and entry["kind"] == "component":
        cls = getattr(ui, entry["name"], None)
        check_true(f"{entry['name']} 是 observable 且真有 ui()", callable(getattr(cls, "ui", None)))
        break

for entry in api_store.entries("components"):
    if entry["pattern"] == "static":
        cls = getattr(ui, entry["name"], None)
        if inspect.isclass(cls):
            check_true(
                f"{entry['name']} 是 static 且真是 flet 控件",
                issubclass(cls, ft.BaseControl),
            )
        break

print()
print("=== 内省：枚举与函数 ===")
style = api_store.get_enum("StyleType")
check("StyleType 成员数", len(style["members"]), 6)
check_true("StyleType 首个成员名", style["members"][0]["name"] == "DEFAULT")
check("枚举成员值不是『4 项』这种空话", "tuple(4 项)" in str(style["members"][0]["value"]), False)

table = api_store.get("Table")
check("Table 是函数组件", (table["kind"], table["pattern"]), ("component", "function"))
check_true("Table 签名含 rows_per_page", "rows_per_page" in table["signature"])
check("库内 demo 入口 App/main 未进索引", [e["name"] for e in api_store.entries("functions") if e["name"] in ("App", "main")], [])

print()
print("=== 令牌常量（只收框架底座的 __all__）===")
constants = {c["name"]: c for c in api_store.entries("constants")}
check_true("常量已入索引", len(constants) > 25)
check_true("SPACE / BREAKPOINT / FONT_SIZE 都在", {"SPACE", "BREAKPOINT", "FONT_SIZE"} <= set(constants))
check("正文字号仍是 14", "body: 14" in constants["FONT_SIZE"]["value"], True)
check("断点表与 flet 同源（md=768 / xl=1200）", "md: 768" in constants["BREAKPOINT"]["value"] and "xl: 1200" in constants["BREAKPOINT"]["value"], True)
check("组件内部外观常量不入索引（噪音）", [n for n in constants if n in ("DOT_SIZE", "SPECS", "CATALOGS", "PANEL_OPEN")], [])
check("SPACE 可直接 get_api", api_store.get("SPACE")["kind"], "constant")
check_true("常量渲染带 value 行", "value: {" in render_text(api_store.get("SPACE")))

# ---------------------------------------------------------------- 查询层
print()
print("=== 查询层 ===")
check("不存在符号返回 None", api_store.get("NopeWidget"), None)
check("中文别名解析到 Radio", api_store.get("单选")["name"], "Radio")
check("模块限定名可查", api_store.get("ui.input.button.Button")["name"], "Button")
check("外部基类可查", api_store.get("flet.Container")["kind"], "control")

# 只差大小写的一对：类型成员按桶序排在函数前，必须靠"逐字符相同"纠正
check("viewport 解析到函数而不是 Viewport 类", api_store.get("viewport")["kind"], "function")
check("Viewport 解析到数据类", api_store.get("Viewport")["kind"], "type")
check("同名时给出下钻提示", "同名符号还有" in render_text(api_store.get("viewport")), True)

inherited_hit = api_store.get("Kbd", query="on_click")
check_true("继承链能搜到 on_click", "on_click" in render_text(inherited_hit))

member = api_store.get("SelectBox", member="ui")
check("成员下钻 member_kind", member["member_kind"], "method")
check_true("成员下钻渲染含签名", "ui()" in render_text(member))

missing_member = api_store.get("SelectBox", member="nonexistent")
check_true("成员不存在时给可用列表", "error" in missing_member and missing_member["available_members"])

check("枚举成员搜索排序（前缀优先）", api_store.search_enum_members("StyleType", "P")[0], "PRIMARY")
check("枚举成员存在性", api_store.enum_has_member("StyleType", "primary"), True)
check("枚举成员不存在性", api_store.enum_has_member("StyleType", "NOPE"), False)

# 拼错的符号一次给出候选，省掉「先 search 再 get」的第二次调用
check_true("拼错给 did_you_mean 候选", "Button" in [h["name"] for h in api_store.suggest("Buton")])
enum_query = api_store.get("StyleType", query="P")
check_true("枚举查询带真实成员值（不必再查一次）", all(m["value"] for m in enum_query["members"]))

print()
print("=== get_api 批量截断与 note 合并 ===")
names = [f"Missing{i}" for i in range(server.BATCH_LIMIT + 3)]
batch_text = server.get_api(",".join(names))
batch_tail = batch_text.splitlines()[-1]
check_true(
    "批量超出 BATCH_LIMIT 时注明未查询数量与名单",
    f"另有 3 个名称未查询" in batch_tail and "Missing10" in batch_tail and "请分批" in batch_tail,
)
batch_json = server.get_api(",".join(names), format="json")
check_true(
    "JSON 批量截断同样附 note",
    isinstance(batch_json, list) and "另有 3 个名称未查询" in str(batch_json[-1]),
)

merged_hit = api_store.get("Viewport", query="width")
merged_text = render_text(merged_hit)
check_true(
    "render_text 同时呈现 query 过滤提示与同名符号提示",
    "只显示名字含 'width'" in merged_text and "同名符号还有" in merged_text,
)
synthetic = {
    "name": "X",
    "kind": "function",
    "notes": ["列表里的第一条 note"],
    "note": "单条 note 字段",
}
synthetic_text = render_text(synthetic)
check_true(
    "render_text 合并 notes 列表与 note 字段",
    "note: 列表里的第一条 note" in synthetic_text
    and "note: 单条 note 字段" in synthetic_text,
)

print()
print("=== 文本渲染 ===")
text = render_text(api_store.get("Button"))
check_true("渲染含 import 行", "import: from ui import Button" in text)
check_true(
    "渲染含继承摘要",
    "inherited from flet.SegmentedButton" in render_text(api_store.get("SegmentedButton")),
)
check_true("渲染含真实用法", "real usage —" in text)
check_true("渲染不含 JSON 花括号", "{" not in text)
check_true("函数组件渲染含 signature", "signature: Table(" in render_text(api_store.get("Table")))

# 浏览/检索走一行一条的紧凑文本：条目多时比 JSON 省一半以上字符
listing = render_listing(api_store.list_components(limit=10))
check("列表渲染一行一条", len(listing.splitlines()), 10)
check_true("列表行带范式", "(control · static)" in listing)
check_true("列表渲染不含 JSON 键名", '"module"' not in listing and "{" not in listing)
hits_text = render_listing(api_store.search("表单", limit=5), aliases=True)
check_true("检索渲染带中文别名", " · " in hits_text and "{" not in hits_text)

print()
print("=== 列表分页与截断可见性 ===")
page1 = api_store.list_components_page(limit=5, offset=2)
page_list = api_store.list_components(limit=5, offset=2)
check("分页条目与 list_components 一致", [i["name"] for i in page1["items"]], [i["name"] for i in page_list])
check_true("分页返回 total", page1["total"] > page1["shown"])
check_true("分页 has_more 在截断时为 True", page1["has_more"] is True)
all_total = api_store.list_components_page(limit=10000)["total"]
check("全量分页 has_more 为 False", api_store.list_components_page(limit=10000)["has_more"], False)

listed_text = server.list_components(limit=3)
last_line = listed_text.splitlines()[-1]
check_true(
    "list_components 附 total 与 已显示 M / 共 N",
    "total=" in last_line and f"已显示 3 / 共 {all_total}" in last_line,
)
check_true("list_components 达到 limit 时附 note 与 offset", "note:" in last_line and "offset=3" in last_line)
offset_text = server.list_components(limit=3, offset=3)
check_true("list_components 支持 offset", f"已显示 6 / 共 {all_total}" in offset_text.splitlines()[-1])
beyond = server.list_components(limit=3, offset=all_total + 10)
check_true("offset 越界有明确提示", "没有更多" in beyond and f"total={all_total}" in beyond)

# ---------------------------------------------------------------- 中文检索
print()
print("=== 中文检索（依赖手写别名表）===")
cases = {
    "按钮": "Button",
    "下拉选择": "SelectBox",
    "表格": "Table",
    "取色器": "ColorPicker",
    "评分": "Rating",
    "面包屑": "BreadCrumb",
    "开关": "Switch",
    "输入框": "Input",
    "间距": "SPACE",
    "断点": "BREAKPOINT",
    "自适应网格": "Grid",
    "级联选择": "Cascader",
    "数字输入": "NumberInput",
    "语义色": "semantic",
}
for query, expected in cases.items():
    hits = api_store.search(query, limit=3)
    check(f"搜『{query}』首位", hits[0]["name"] if hits else None, expected)

check("搜英文名也首位命中", api_store.search("ColorPicker", limit=1)[0]["name"], "ColorPicker")

# 别名表是手写的：指向已删符号的条目要当场发现，别等用户搜不到
indexed = {
    e["name"] for bucket in ("components", "types", "functions", "enums", "constants")
    for e in api_store.entries(bucket)
}
check("别名表没有指向不存在的符号", sorted(k for k in aliases.ALIASES if k not in indexed), [])
check("中文别名可解析到新组件", api_store.get("状态栏")["name"], "StatusBar")
check("中文别名可解析到版本常量", api_store.get("flet 最低版本")["name"], "FLET_MIN")

print()
print("=== 检索相关性回归：internal / 权重 / 精确匹配 / 噪声 ===")
for query, expected in {
    "可折叠面板": "Expander",
    "日期选择": "DateInput",
    "颜色": "ColorPicker",
    "树形": "Tree",
    "提示": "Message",
}.items():
    hits = api_store.search(query, limit=8)
    top3 = [hit["name"] for hit in hits[:3]]
    check_true(f"搜『{query}』top3 含 {expected}（实际 {top3}）", expected in top3)

check("精确名字匹配优先于高分模糊命中", api_store.search("ColorPicker", limit=3)[0]["name"], "ColorPicker")
check_true("按 kind 配置权重（组件 > helper / mixin）", _KIND_WEIGHTS["component"] > _KIND_WEIGHTS["helper"] and _KIND_WEIGHTS["component"] > _KIND_WEIGHTS["mixin"])
check_true("仅属性名/片段的偶然命中不算实质交集", not _has_substantive_match({"name": "X", "property_names": "foo", "snippets": "bar"}, "foo"))
check_true("high-signal 字段命中算实质交集", _has_substantive_match({"name": "X", "summary": "foo widget"}, "foo"))

internal_default = api_store.search("render", limit=50)
check_true("search 默认排除 internal 条目", all(not hit.get("internal") for hit in internal_default))
internal_inc = api_store.search("render", limit=50, include_internal=True)
check_true("include_internal=True 能搜到 internal 条目", any(hit.get("internal") for hit in internal_inc))
check_true("默认搜索不含 internal 的 render", "render" not in [hit["name"] for hit in internal_default])
check_true("search_components 默认不返回内部条目", "· 内部" not in server.search_components("颜色", limit=50))
check_true("search_components 支持 include_internal", "· 内部" in server.search_components("render", limit=50, include_internal=True))

# ---------------------------------------------------------------- 目录回流
print()
print("=== ui.core.catalog 回流（中文名 / SPEC 示例 / 文档路由）===")
check_true("目录条目已入索引", len(catalog.ENTRIES) > 70)
missing_zh = [
    item.attr
    for item in catalog.ENTRIES.values()
    if item.attr in indexed
    and item.name.partition(" ")[2].strip()
    and item.name.partition(" ")[2].strip() not in (api_store.get(item.attr) or {}).get("aliases", [])
]
check("已索引组件的目录中文名全部回填为别名", missing_zh, [])
check(
    "目录组件全部入索引（含显式导出的 flet 控件别名 Text）",
    [item.attr for item in catalog.ENTRIES.values() if item.attr not in indexed],
    [],
)
check("Text 带官网路由与目录摘要", api_store.get("Text")["doc_route"], "/components/general/text")
check_true("组件描述取目录 SPEC 摘要", "只读的语义标签" in api_store.get("Tag")["summary"])
listed = {e["name"] for e in api_store.list_components(limit=1000)}
check_true(
    "list_components 不漏普通函数组件",
    {"Button", "Tag", "MetricCard", "MenuBar", "StatusBar", "ProgressBar", "CodeEditor"}
    <= listed,
)
check_true(
    "类型串不含闭包内存地址",
    "0x" not in render_text(api_store.get("flet.Divider")),
)
check("Input 带官网路由", api_store.get("Input")["doc_route"], "/components/form/input")
check("Table 带官网路由", api_store.get("Table")["doc_route"], "/components/layout/table")
check("主别名精确命中 Input（不被 SPEC.tags 抢排）", api_store.search("输入框", limit=1)[0]["name"], "Input")
check("目录中文名能搜到新组件", api_store.search("漫游指引", limit=1)[0]["name"], "Tour")
spec_index = ExamplesIndex()
check_true("SPEC 官方示例进了 examples.json", any(e["id"].startswith("spec/") for e in spec_index.all()))
check_true("SPEC 示例可按 id 读取", "Input(" in spec_index.get("spec/input/1")["code"])
check_true("真实用法覆盖 80+ 个组件", len(spec_index.usage) > 80)
check_true("AdvancedTabs 的 get_api 带官方用法", "real usage — spec/advanced_tabs/" in render_text(api_store.get("AdvancedTabs")))

# ---------------------------------------------------------------- 示例 / 文档
print()
print("=== 示例与文档 ===")
examples = ExamplesIndex()
pages = {e["id"] for e in examples.all()}
check_true("test_form/App 已索引", "test_form/App" in pages)
form = examples.get("test_form/App")
check_true("示例带源码", "def App" in form["code"])
check_true("示例带路由字段", "route" in form)
page_slice = examples.get("test_form/App", start_line=1, max_lines=20)
check_true("示例支持分页读", page_slice["total_lines"] > 20 and len(page_slice["code"].splitlines()) <= 20)
check_true("用法回填存在", bool(examples.usage.get("SelectBox")))
check("未知示例给候选列表", "error" in examples.get("nope/nothing"), True)
check_true("示例不再携带内部 tags/count 字段", all("tags" not in e and "count" not in e for e in examples.all()))

print()
print("=== get_example 字符预算截断 ===")
sample_code = "\n".join(f"line {i}: {'x' * 10}" for i in range(1, 11))
kept_code, next_line = truncate_code_by_budget(sample_code, 80, start_line=1)
check_true("按字符预算截断不超过预算", len(kept_code) <= 80)
check("截断后的续读 start_line 精确等于已保留行数 + 1", next_line, len(kept_code.splitlines()) + 1)
whole_code, whole_next = truncate_code_by_budget("a\nb\n", 100, start_line=1)
check("预算足够时不截断", (whole_code, whole_next), ("a\nb", None))

old_budget = server.EXAMPLES_BUDGET
server.EXAMPLES_BUDGET = 200
try:
    truncated_example = server.get_example("test_form/App")
    exact_next = len(truncated_example["code"].splitlines()) + 1
    check_true("get_example 预算截断带 truncated/next_start_line", truncated_example.get("truncated") is True and truncated_example.get("next_start_line") == exact_next)
    check_true(
        "get_example note 给出精确续读 start_line",
        f"start_line={exact_next}" in truncated_example.get("note", ""),
    )
    continued = server.get_example("test_form/App", start_line=exact_next)
    check("get_example 精确续读 start_line 可继续", continued.get("start_line"), exact_next)
finally:
    server.EXAMPLES_BUDGET = old_budget

docs = DocsIndex()
sections = {s["location"] for s in docs.all()}
check_true("README 段落已索引", any(s.startswith("README_CN.md#") for s in sections))
check_true("文档搜索命中", bool(docs.search("令牌")))
check("不存在段落给相似候选", "error" in docs.get("不存在#的段落"), True)
outline = docs.search("")
check_true("空 query 返回大纲", bool(outline) and all("location" in item for item in outline))
check("大纲只列顶层（每份文档一行）", {item["level"] for item in outline}, {1})

print()
print("=== 经验条款跟着框架走 ===")
topics = {t["topic"] for t in guidelines.get()["topics"]}
check_true("响应式条款存在", "responsive" in topics)
check_true("多语言条款存在", "i18n" in topics)
theme_body = guidelines.get("theme")["body"]
check_true("主题条款讲 build_scheme，而不是 color_scheme_seed", "build_scheme" in theme_body)
check_true("主题条款提醒 dark_theme 也要写", "dark_theme" in theme_body)
check_true("布局条款记住 STRETCH 的代价", "intrinsic_height" in guidelines.get("layout")["body"])
check_true("frozen 条款含结构补丁不上屏", "结构补丁" in guidelines.get("frozen")["body"])
check_true("性能条款存在", "performance" in topics)
perf_body = guidelines.get("performance")["body"]
check_true(
    "性能条款讲 fast_control、bench 与等价自检",
    all(word in perf_body for word in ("fast_control", "bench.py", "explain()")),
)
check_true("历史版本条款已并入 1.2.3（不单列 1.1.x / 1.2.0 / 1.2.1 / 1.2.2）", not ({"flet-1.1.3", "flet-1.1.4", "flet-1.2.0", "flet-1.2.1", "flet-1.2.2"} & topics))
check_true("1.2.3 条款存在", "flet-1.2.3" in topics)
guide_123 = guidelines.get("flet-1.2.3")["body"]
check_true("1.2.3 条款对齐正式版基线", "1.2.3 正式版" in guide_123 and "flet[all]>=1.2.3" in guide_123 and "flet-charts>=1.2.3" in guide_123)
check_true("1.2.3 条款讲 Web FileStorage 并发替换修复", "FileStorage" in guide_123 and "NotReadableError" in guide_123 and "NotFoundError" in guide_123)
check_true("1.2.3 条款讲 Safari 保存修复", "Safari" in guide_123 and "TypeError" in guide_123)
check_true("1.2.3 条款讲嵌入键盘焦点规则", "FletApp" in guide_123 and "on_keyboard_event" in guide_123 and "焦点" in guide_123)
check_true("1.2.3 条款讲 Android 构建修复", "AndroidManifest.xml" in guide_123 and "apk" in guide_123)
check_true("1.2.3 条款说明 Python API 无变化", "Python API 无变化" in guide_123)
check_true("1.2.3 条款讲客户端回写策略", "ClientPolicy.WRITABLE" in guide_123)
check_true("1.2.3 条款讲 set 选中值", "selected" in guide_123 and "set[str]" in guide_123)
check_true("1.2.3 条款讲 View 尺寸", "on_size_change" in guide_123)
check_true("1.2.3 条款仍守 frozen 边界", "没有解冻" in guide_123)
check_true("1.2.3 条款保留 1.2.2 的 OAuth 回调绑定", "发起登录" in guide_123 and "oauth_callback" in guide_123)
check_true("1.2.3 条款保留同 host 要求", "redirect_url" in guide_123 and "同 host" in guide_123)
check_true("1.2.3 条款保留远程 Python 桌面端确认页", "确认页" in guide_123)
check_true("1.2.3 条款保留 1.2.1 重渲染异常隔离", "其余组件继续更新" in guide_123)
check_true("1.2.3 条款保留父先于子调度", "父先于子" in guide_123)
check_true("1.2.3 条款讲页面尺寸钩子", "use_page_size" in guide_123)
check_true("1.2.3 条款讲 DataTable 滚动模式", "DataTable 滚动模式" in guide_123)
check_true("1.2.3 条款讲柱顶数值", "BarChartRod.label" in guide_123)
check_true("1.2.3 条款讲键盘枚举", "KeyboardKey" in guide_123)
check_true("1.2.3 条款并入按需行构建", "build_rows_on_demand" in guide_123)
check_true("1.2.3 条款并入存储前缀", "storage_prefix" in guide_123)
check_true("1.2.3 条款并入 Web 链接安全", "javascript:" in guide_123)
check_true("1.2.3 条款并入 frozen 边界", "frozen" in guide_123 and "只在构建期定" in guide_123)
check_true("令牌条款给出正文 14", "body 14" in guidelines.get("tokens")["body"])
check("未知条款给出现有 topic", "responsive" in guidelines.get("nope")["topics"], True)
check_true("概览不写死会漂移的组件数量", "95 个组件" not in guidelines.get("overview")["body"])
check_true("概览说明 docs 路由与官方示例", "docs:" in guidelines.get("overview")["body"])
check_true("1.2.3 条款讲 TextField 高度陷阱", "TextField.height" in guide_123)
check_true("1.2.3 条款讲 helper/error 不能下发紧约束", "紧高度约束" in guide_123)
check_true("选择器条款讲浮层节点复用", "carry_identities" in guidelines.get("selectors")["body"])
verify_body = guidelines.get("verify")["body"]
for script in ("_input_logic.py", "_float_layer_logic.py", "_flet_compat_logic.py", "_ui_mcp_logic.py", "_a11y_logic.py", "_motion_logic.py"):
    check_true(f"验证清单含 {script}", script in verify_body)
check_true("验证清单含契约门禁", "audit_a11y.py --check" in verify_body)
motion_body = guidelines.get("motion")["body"]
check_true("动效条款存在", "motion" in topics)
for token in ("ui.core.motion", "animate(", "set_reduced_motion", "_motion_logic.py", "150ms"):
    check_true(f"动效条款含 {token}", token in motion_body)
a11y_body = guidelines.get("a11y")["body"]
check_true("a11y 条款存在", "a11y" in topics)
for token in ("ui.core.a11y", "audit_a11y.py", "normalize_key", "ft.Semantics", "focus_ring", "--gaps"):
    check_true(f"a11y 条款含 {token}", token in a11y_body)

print()
print("=== 索引新鲜度 ===")
check("索引版本与 1.2.3 正式版基线一致", (meta["version"], meta["flet"]), ("1.2.3", "1.2.3"))
check_true("staleness 盯 examples 整目录", "examples/**/*.py" in WATCHED_GLOBS)
status = staleness()
check_true("staleness 同时报索引/运行版本", {"index", "runtime"} <= set(status["versions"]))
check_true("staleness 报版本漂移", "version_drift" in status)
check("索引里的 flet 版本 = 运行时", status["versions"]["index"]["flet"], status["versions"]["runtime"]["flet"])

print()
print(f"RESULT: ALL PASS  (passed={PASSED})")
