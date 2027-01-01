"""ui-mcp 服务端：FastMCP 工具集合。

工具分五组，用环境变量在启动时开关（值和 flet-mcp 一致，认 ``1/true/yes``）：

======================  =========================  ======
组                      变量                        默认
======================  =========================  ======
API                      UI_MCP_ENABLE_API          on
icons（图标）             UI_MCP_ENABLE_ICONS        on
examples（demo 示例）     UI_MCP_ENABLE_EXAMPLES     on
docs（Markdown 文档）     UI_MCP_ENABLE_DOCS         on
guide（经验条款）          UI_MCP_ENABLE_GUIDE        on
======================  =========================  ======

分组的理由是**上下文预算**：每个工具的 schema 都要进系统提示词。默认全开是因为
cs-ui 只有 10 个工具（flet-mcp 1.1 是 11 个），装得下；真要瘦身就关掉 icons/docs。

大小预算：单次响应控制在 ~2 万字符内。超长的示例/文档段会截断并给下钻提示 ——
工具输出会进对话历史，每次调用都要重付 token。

索引自举：``data/api.json`` / ``data/examples.json`` / ``data/docs.json`` 三份
索引全部由 :func:`ui_mcp.build.build` 生成并被 ``.gitignore`` 忽略（不进版本库）。
模块加载时检查 :attr:`api_store.meta` 与 :func:`staleness`：缺失 / 过期就自动
:func:`build` 一次并在 stderr 打一行；重建失败不阻止服务启动，而是回退为可读
错误提示。
"""

from __future__ import annotations

import os
import sys

from fastmcp import FastMCP

from ui_mcp import guidelines
from ui_mcp.__about__ import __version__
from ui_mcp.build import build, staleness
from ui_mcp.docs import DocsIndex
from ui_mcp.examples import ExamplesIndex, truncate_code_by_budget
from ui_mcp.store import api_store, render_listing, render_text

EXAMPLES_BUDGET = 24_000


def _ensure_index() -> tuple[str, str]:
    """检查索引状态，缺失或过期时自动重建一次。

    ``api.json`` / ``examples.json`` / ``docs.json`` 都不进版本库，所以
    「没跑过 ui-mcp build」是常态：首次启动服务应当自愈，而不是让每个工具都
    返回空结果。任意一份缺失（或源码 / 版本变化导致过期）都会触发整套 build()。

    Returns:
        ``(fatal_error, warning)``：前者表示索引不可用且重建失败（API 工具应回退为
        可读错误提示）；后者表示旧索引已过期但重建失败（继续用旧索引，仅在说明里
        提醒）。两者均为空串表示索引正常。
    """
    meta = api_store.meta
    status = staleness()
    missing = "error" in meta
    if not missing and status.get("ok") is not False:
        return "", ""
    reason = str(meta.get("error") or status.get("reason") or "索引缺失或过期")
    try:
        build()
    except Exception as exc:  # noqa: BLE001 - 索引重建失败不该阻止服务启动
        message = (
            f"ui-mcp 索引{'不可用' if missing else '已过期'}：{reason}；"
            f"自动重建失败：{exc}。请在仓库根目录运行 `ui-mcp build` 后重启服务。"
        )
        print(f"ui-mcp: {message}", file=sys.stderr, flush=True)
        return (message, "") if missing else ("", message)
    api_store.reset()
    print(f"ui-mcp: {reason}，已自动重建索引。", file=sys.stderr, flush=True)
    return "", ""


_INDEX_ERROR, _INDEX_WARNING = _ensure_index()
_INDEX_NOTE = _INDEX_ERROR or _INDEX_WARNING


def _enabled(name: str, default: str = "1") -> bool:
    return os.getenv(f"UI_MCP_ENABLE_{name}", default).lower() in ("1", "true", "yes")


_API_ON = _enabled("API")
_ICONS_ON = _enabled("ICONS")
_EXAMPLES_ON = _enabled("EXAMPLES")
_DOCS_ON = _enabled("DOCS")
_GUIDE_ON = _enabled("GUIDE")

_GROUPS = [
    label
    for label, on in (
        ("API", _API_ON),
        ("icons", _ICONS_ON),
        ("examples", _EXAMPLES_ON),
        ("docs", _DOCS_ON),
        ("guide", _GUIDE_ON),
    )
    if on
]

_META = api_store.meta
_COUNTS = _META.get("counts", {})

mcp = FastMCP(
    "ui-mcp",
    version=__version__,
    instructions=(
        "cs-ui（包名 `ui`，基于 flet 1.2.x）的组件库 API 服务："
        f"{_COUNTS.get('components', 0)} 个组件 / {_COUNTS.get('functions', 0)} 个函数 / "
        f"{_COUNTS.get('constants', 0)} 个令牌常量，索引 ui {_META.get('version', '?')} / "
        f"flet {_META.get('flet', '?')}；本次启用：{', '.join(_GROUPS)}。\n"
        "工作方式：\n"
        "1. 心里有名字就先 get_api(name)（支持 'A,B' 逗号批量）—— 最便宜的验证，"
        "not found 会附 did_you_mean 候选；返回里带 `docs:` 官网路由与 `real usage`；\n"
        "2. `pattern:` 决定写法：static 直接构造；observable 必须调 .ui()，"
        "且用 ft.use_ref（或 demo 里的 state() 辅助函数）固定实例；function 直接当控件用；\n"
        "3. 继承成员用 get_api(name, query='on_')；令牌取值用 get_api('SPACE')；\n"
        "4. 写代码前读 get_guidelines('overview') —— frozen 树、page.render、"
        "响应式、颜色串、TextField 高度陷阱这些坑查 API 查不出来；\n"
        "5. 真实写法：search_examples(query) → get_example(id)，含 examples/ 宿主与"
        "组件页同源的 SPEC 演示。\n"
        "所有公开符号都能 `from ui import X` 导入。"
        + (f"\n索引状态：{_INDEX_NOTE}" if _INDEX_NOTE else "")
    ),
)

_examples = ExamplesIndex()
_docs = DocsIndex()


# ---------------------------------------------------------------------------
# API 组
# ---------------------------------------------------------------------------


if _API_ON:

    #: 一次批量查多少个符号：再多输出就超过单次响应预算了。
    BATCH_LIMIT = 8

    def _get_api_one(
        name: str,
        member: str | None = None,
        query: str | None = None,
    ) -> dict:
        """单符号查询；没命中时附上检索与拼写相近的候选。"""
        if _INDEX_ERROR:
            return {"error": _INDEX_ERROR}
        result = api_store.get(name, member=member, query=query)
        if result is not None:
            return result
        payload: dict = {"error": f"'{name}' 不存在于 cs-ui 索引里"}
        suggestions = api_store.suggest(name)
        if suggestions:
            payload["did_you_mean"] = render_listing(
                suggestions, aliases=True
            ).splitlines()
        else:
            payload["hint"] = (
                "令牌常量（SPACE / RADIUS / FONT_SIZE / BREAKPOINT）也在这里查；"
                "flet 基类加包名查，如 'flet.Button'。"
            )
        return payload

    @mcp.tool()
    def get_api(
        name: str,
        member: str | None = None,
        query: str | None = None,
        format: str = "text",
    ) -> str | dict | list:
        """查 cs-ui 任一符号：组件、数据类、函数组件、hook、枚举、令牌常量、外部基类。

        默认返回紧凑文本，一行一个成员：

            Button (component · static) — 主按钮
            module: ui.input.button
            import: from ui import Button
            properties (8):
              is_primary: bool = False
            events (1):
              on_click(ControlEvent) — 点击时调用
            inherited from flet.Button: 10 properties, 5 events, 0 methods

        读法：`(kind · pattern)` 决定用法（见服务器说明）；`on_x(Event)` 是回调
        收到的类型；`inherited from …` 只给数量，要具体成员用 query= 下钻；
        `real usage —` 是 examples/ 里跑得起来的真实调用。

        下钻 / 过滤 / 批量：
        * `member="on_click"` —— 单个成员全文与精确类型；
        * `query="label"` —— 名字含该子串的成员（含继承链）；
        * `name="Button,TextField"` —— 逗号分隔一次验证多个符号
          （member/query 不可同时用），省掉多轮往返；
        * `get_api("flet.Button")` —— 已索引的外部基类（包名.类名）；
        * `get_api("SPACE")` —— 令牌常量的值直接给出；
        * `format="json"` —— 结构化 dict（批量时是 list）。
        名字查不到时返回 `did_you_mean` 候选，不用再盲试。

        Args:
            name: 符号名，如 "Button"、"SelectBox"、"Table"、"TableState"、
                "semantic"、"StyleType"、"flet.Button"、"SPACE"、"BREAKPOINT"。
            member: 可选，取单个成员全文。
            query: 可选，按成员名子串过滤（含继承）。
            format: "text"（默认）或 "json"。
        """
        names = [part.strip() for part in name.split(",") if part.strip()]
        if len(names) > 1:
            if member or query:
                return {
                    "error": "逗号批量只用于一次验证多个符号；"
                    "要看成员请逐个查。"
                }
            queried = names[:BATCH_LIMIT]
            omitted = names[BATCH_LIMIT:]
            batch_note = ""
            if omitted:
                batch_note = (
                    f"另有 {len(omitted)} 个名称未查询：{', '.join(omitted)}；"
                    f"请分批查询（每次最多 {BATCH_LIMIT} 个）。"
                )
            if format == "json":
                output = [_get_api_one(item) for item in queried]
                if omitted:
                    output.append({"note": batch_note, "omitted": omitted})
                return output
            blocks = []
            for item in queried:
                result = _get_api_one(item)
                if "error" in result:
                    line = f"✗ {result['error']}"
                    candidates = [
                        suggestion.split(" — ")[0]
                        for suggestion in result.get("did_you_mean") or []
                    ]
                    if candidates:
                        line += "；候选：" + " | ".join(candidates)
                    blocks.append(line)
                else:
                    blocks.append(render_text(result))
            if batch_note:
                blocks.append(f"note: {batch_note}")
            return "\n\n".join(blocks)

        result = _get_api_one(
            names[0] if names else name.strip(), member=member, query=query
        )
        if "error" in result or format == "json":
            return result
        return render_text(result)

    @mcp.tool()
    def list_components(
        category: str | None = None,
        pattern: str | None = None,
        kind: str | None = None,
        query: str | None = None,
        limit: int = 60,
        offset: int = 0,
        include_internal: bool = False,
    ) -> str:
        """浏览组件 / 数据类清单，一行一条：`Name (kind · pattern) [分类] — 摘要`。

        只用于浏览；查具体成员用 get_api，按需求找用 search_components。
        结果末尾总带 `total` 与 `已显示 M / 共 N`，还有下一页时附 `note` 提示
        继续用 offset 翻页，不再静默截断。

        Args:
            category: 分类："ai"、"app"、"input"、"layout"、"display"、
                "feedback"、"navigation"、"chart"、"core"。
            pattern: 范式，"static"（构造即用）、"observable"（必须调 .ui()）、
                "function"（函数组件）、"dataclass"、"mixin"。
            kind: "control" / "component" / "type" / "helper" / "mixin"。
            query: 名字或摘要里含该子串。
            limit: 本页最多返回条数。
            offset: 从第几条开始（用于翻页，默认 0）。
            include_internal: 是否包含 internal 实现细节（默认 False）。
        """
        if _INDEX_ERROR:
            return _INDEX_ERROR
        page = api_store.list_components_page(
            category=category,
            pattern=pattern,
            kind=kind,
            query=query,
            limit=limit,
            offset=offset,
            include_internal=include_internal,
        )
        items = page["items"]
        total = page["total"]
        if not items:
            if total:
                return (
                    f"没有更多条目：offset={page['offset']} 已越过 total={total}。"
                    "可用更小的 offset 重新浏览，或用 search_components(query) 按需求搜。"
                )
            return "没有匹配。放宽 category / kind，或用 search_components(query) 按需求搜。"
        body = render_listing(items)
        shown = page["offset"] + len(items)
        footer = (
            f"total={total} · 本次显示 {len(items)} · 已显示 {shown} / 共 {total}"
        )
        if page["has_more"]:
            footer += (
                f"；note: 还有 {total - shown} 条未显示，"
                f"用 offset={shown} 继续浏览"
            )
        return f"{body}\n\n{footer}"

    @mcp.tool()
    def search_components(
        query: str,
        limit: int = 8,
        include_internal: bool = False,
    ) -> str:
        """按自然语言 / 关键词搜组件、函数与令牌常量（名字、摘要、文档、属性名、真实用法一起评分）。

        适合"要一个能翻页的表格"、"颜色选择器"、"间距怎么定"这种模糊需求。
        结果一行一条，末尾附中文别名；命中后用 get_api 看细节。
        internal 实现细节默认排除（需要时传 include_internal=True）。

        Args:
            query: 关键词，中英文都行。
            limit: 最多返回条数。
            include_internal: 是否连 internal 实现细节一起搜（默认 False）。
        """
        if _INDEX_ERROR:
            return _INDEX_ERROR
        hits = api_store.search(query, limit=limit, include_internal=include_internal)
        if not hits:
            return "没有匹配。换个说法，或 list_components() 浏览全部。"
        return render_listing(hits, aliases=True)

    @mcp.tool()
    def get_enum(name: str, query: str | None = None, limit: int = 20) -> dict:
        """查枚举定义与成员取值（StyleType / ButtonShape / ButtonVariant / LayoutType …）。

        `query` 直接承担成员搜索（排序：完全匹配 → 前缀 → 子串），返回带取值的
        成员；确认某成员是否存在，看 matches 是否非空即可，不必再单独验证。

        Args:
            name: 枚举名，如 "StyleType"、"ButtonShape"、"LayoutType"。
            query: 可选，只列名字含该子串的成员。
            limit: query 时的最大条数。
        """
        if _INDEX_ERROR:
            return {"error": _INDEX_ERROR}
        enum = api_store.get_enum(name)
        if enum is None:
            return {"error": f"枚举 '{name}' 不存在"}
        if not query:
            return enum
        matches = api_store.search_enum_members(name, query, limit=limit)
        values = {m["name"]: m.get("value") for m in enum.get("members") or []}
        return {
            "name": enum["name"],
            "module": enum.get("module"),
            "matches": [{"name": m, "value": values.get(m)} for m in matches],
            "total": len(enum.get("members") or []),
        }


# ---------------------------------------------------------------------------
# 图标组
# ---------------------------------------------------------------------------

# 中文概念 → flet Icons 里的英文关键词。查 "删除" 命中 DELETE，省一次试错。
_ICON_SYNONYMS: dict[str, str] = {
    "添加": "add plus",
    "新增": "add",
    "删除": "delete remove",
    "编辑": "edit create",
    "修改": "edit",
    "保存": "save",
    "下载": "download",
    "上传": "upload cloud_upload",
    "搜索": "search",
    "查找": "search find",
    "设置": "settings",
    "配置": "settings tune",
    "用户": "person account user",
    "账号": "account person",
    "首页": "home",
    "返回": "arrow_back",
    "前进": "arrow_forward",
    "关闭": "close cancel",
    "取消": "cancel close",
    "确认": "check done",
    "成功": "check_circle done",
    "错误": "error",
    "警告": "warning",
    "提示": "info",
    "信息": "info",
    "刷新": "refresh",
    "菜单": "menu",
    "更多": "more_horiz",
    "列表": "list",
    "表格": "table grid",
    "图片": "image photo",
    "文件": "file folder",
    "文件夹": "folder",
    "播放": "play",
    "暂停": "pause",
    "停止": "stop",
    "时间": "schedule access_time",
    "日期": "calendar",
    "通知": "notifications",
    "邮件": "mail email",
    "电话": "phone call",
    "地图": "map location",
    "位置": "location_on place",
    "锁": "lock",
    "可见": "visibility",
    "隐藏": "visibility_off",
    "打印": "print",
    "复制": "content_copy",
    "粘贴": "content_paste",
    "撤销": "undo",
    "重做": "redo",
    "排序": "sort",
    "过滤": "filter",
    "全屏": "fullscreen",
    "退出": "logout exit_to_app",
}

_icon_cache: dict[str, list[tuple[str, str]]] = {}

#: 图标家族 → flet 枚举属性名。顺序即默认返回顺序（Material 在前）。
_ICON_FAMILIES: dict[str, str] = {"material": "Icons", "cupertino": "CupertinoIcons"}


def _icon_names(family: str) -> list[tuple[str, str]]:
    """``(短名, 大写)`` 对：几千个图标的上档只算一次，查询期只做子串判断。"""
    if family not in _icon_cache:
        try:
            import flet as ft

            _icon_cache[family] = [
                (m.name, m.name.upper())
                for m in getattr(ft, _ICON_FAMILIES[family], ())
            ]
        except Exception:
            _icon_cache[family] = []
    return _icon_cache[family]


def _search_icons(family: str, query: str, limit: int) -> list[str]:
    """在一个家族里按关键词找图标，返回 ``Icons.XXX`` 形式的短名。"""
    names = _icon_names(family)
    if not names:
        return []
    lowered = query.lower().strip()
    terms = [lowered] + [t for t in lowered.split() if t]
    for cjk, mapped in _ICON_SYNONYMS.items():
        if cjk in query:
            terms.extend(mapped.split())
    prefixes = {t.upper() for t in terms if t}
    matched = [
        (name, upper)
        for name, upper in names
        if any(upper == p or p in upper for p in prefixes)
    ]

    def tier(pair: tuple[str, str]) -> tuple[int, int, int, str]:
        name, upper = pair
        rank_ = 0 if upper in prefixes else 1 if any(
            upper.startswith(p + "_") for p in prefixes
        ) else 2
        # 同时命中更多关键词的更相关：查 "arrow back" 时 ARROW_BACK
        # 应该排在只命中 back 的 BACK_HAND 前面。
        hits = sum(1 for p in prefixes if p in upper)
        return (rank_, -hits, len(name), name)

    matched.sort(key=tier)
    # Material 的 _OUTLINED/_ROUNDED/_SHARP 只是样式变体：基础名已经命中时
    # 折叠掉，否则 10 个结果位会被同一个图标占满。
    present = {name for name, _ in matched}
    collapsed = []
    for name, _ in matched:
        base = next(
            (name[: -len(s)] for s in ("_OUTLINED", "_ROUNDED", "_SHARP") if name.endswith(s)),
            None,
        )
        if base and base in present:
            continue
        collapsed.append(name)
    enum = _ICON_FAMILIES[family]
    return [f"{enum}.{name}" for name in collapsed[:limit]]


if _ICONS_ON:

    @mcp.tool()
    def find_icon(
        query: str, family: str | None = None, limit: int = 10
    ) -> dict:
        """按概念搜图标名（返回可直接用的 ``ft.Icons.XXX`` 形式）。

        用法：``ft.Icon(icon=ft.Icons.XXX, size=18)``。
        支持中文关键词（内置常见概念的映射，如"删除"→ DELETE/delete）。
        Material 的 ``_OUTLINED/_ROUNDED/_SHARP`` 样式变体会折叠成基础名。

        Args:
            query: 概念词，如 "删除"、"user"、"arrow back"、"file"。
            family: 可选，``"material"`` 或 ``"cupertino"``；默认两家都搜。
            limit: 每个家族最多返回条数。
        """
        families = (
            [family.lower()] if family and family.lower() in _ICON_FAMILIES else list(_ICON_FAMILIES)
        )
        icons = [
            name
            for group in (_search_icons(fam, query, limit) for fam in families)
            for name in group
        ]
        if not icons:
            return {"error": "当前环境没装 flet，或该关键词没有匹配的图标"}
        return {"icons": icons}


# ---------------------------------------------------------------------------
# 示例组
# ---------------------------------------------------------------------------


if _EXAMPLES_ON:

    @mcp.tool()
    def search_examples(query: str, limit: int = 5) -> str:
        """搜 demo 里的示例页 / 辅助函数（按标题、docstring、涉及组件、源码评分）。

        一行一条：`id (kind) — 摘要 · 文件:行 · 涉及组件`；用 get_example(id) 读源码。

        Args:
            query: 关键词，如 "表单"、"分页表格"、"通知"、"上传"。
            limit: 最多返回条数。
        """
        if _INDEX_ERROR:
            return _INDEX_ERROR
        hits = _examples.search(query, limit=limit)
        if not hits:
            return "没有匹配。换个说法，或 list_components() 浏览组件清单。"
        lines = []
        for hit in hits:
            line = f"{hit['id']} ({hit.get('kind') or '?'})"
            summary = " ".join((hit.get("summary") or "").split())
            if summary:
                line += f" — {summary}"
            line += f" · {hit.get('file')}"
            components = "/".join(hit.get("components") or [])
            if components:
                line += f" · {components}"
            if hit.get("route"):
                line += f" · route {hit['route']}"
            lines.append(line)
        return "\n".join(lines)

    @mcp.tool()
    def get_example(
        example_id: str,
        start_line: int | None = None,
        max_lines: int | None = None,
    ) -> dict:
        """取示例源码。长示例（一页常有 200+ 行）可分段读。

        Args:
            example_id: search_examples() 返回的 id，如 "demo/FormPage"。
            start_line: 从第几行开始（1 起）。
            max_lines: 本次最多返回多少行。
        """
        if _INDEX_ERROR:
            return {"error": _INDEX_ERROR}
        result = _examples.get(example_id, start_line=start_line, max_lines=max_lines)
        # docstring 在 code 里原文重复；tags/count 是建索引的内部字段 —— 都不外发
        for key in ("docstring", "tags", "count"):
            result.pop(key, None)
        code = result.get("code")
        if isinstance(code, str):
            base_line = int(result.get("start_line") or start_line or 1)
            kept, next_line = truncate_code_by_budget(
                code, EXAMPLES_BUDGET, start_line=base_line
            )
            if next_line is not None:
                total_lines = int(
                    result.get("total_lines")
                    or (base_line - 1 + len(code.splitlines()))
                )
                result["code"] = kept
                result["start_line"] = base_line
                result["total_lines"] = total_lines
                result["truncated"] = True
                result["next_start_line"] = next_line
                result["note"] = (
                    f"示例源码已按 {EXAMPLES_BUDGET} 字符预算截断，本次返回第 "
                    f"{base_line}-{next_line - 1} 行 / 共 {total_lines} 行；"
                    f"续读请调 get_example({example_id!r}, "
                    f"start_line={next_line}, max_lines=...)"
                )
        return result


# ---------------------------------------------------------------------------
# 文档组
# ---------------------------------------------------------------------------


if _DOCS_ON:

    @mcp.tool()
    def search_docs(query: str, limit: int = 5) -> list[dict]:
        """搜项目文档段落（README / TODO / 项目记忆）。

        空 query 返回顶层目录（每份文档一行），不带 query 时忽略 limit。

        Args:
            query: 关键词，如 "令牌"、"主题"、"frozen"、"验收"。
            limit: 最多返回条数。
        """
        if _INDEX_ERROR:
            return [{"error": _INDEX_ERROR}]
        return _docs.search(query, limit=limit)

    @mcp.tool()
    def get_doc(location: str) -> dict:
        """按 location 读整段文档（形如 ``README_CN.md#CS-UI#设计令牌与主题#三、令牌``）。

        也接受只给标题（"三、令牌"）。

        Args:
            location: search_docs() 返回的 location。
        """
        if _INDEX_ERROR:
            return {"error": _INDEX_ERROR}
        return _docs.get(location)


# ---------------------------------------------------------------------------
# 经验条款组
# ---------------------------------------------------------------------------


if _GUIDE_ON:

    @mcp.tool()
    def get_guidelines(topic: str | None = None) -> dict:
        """读项目"经验条款"——查 API 查不到、但写错必炸的范式。

        无参数时返回 topic/title/tags 清单；建议一开始就读
        ``get_guidelines("overview")``。常用 topic：overview（结构 / 导入）、
        verify（改完跑哪些脚本）、frozen、tokens、colors、layout、responsive。

        Args:
            topic: 条款名；不给则列出全部。
        """
        return guidelines.get(topic)


__all__ = ["mcp"]
