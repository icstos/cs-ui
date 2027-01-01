"""``data/api.json`` 的查询层 + 文本渲染。

设计取舍：
- **默认返回签名式文本**（每个成员一行），不是 JSON —— 同样的信息量，
  少 40% 以上字符，而工具输出会进对话历史、每次调用都要重付一遍 token；
  需要结构化时用 ``format="json"``。
- 成员 docstring 在列表里只留第一句，下钻用 ``member=`` 取全文。
- **继承成员不在组件条目里重复存**，而是通过 ``bases`` 链在查询时合并 ——
  数据结构小，且 `flet.Button` 的成员只有一份。
"""

from __future__ import annotations

import difflib
import json
import re
from typing import Any

from ui_mcp import paths
from ui_mcp.search import score, tokens as search_tokens

_MEMBER_SECTIONS = ("properties", "events", "methods")
_MEMBER_KIND = {"properties": "property", "events": "event", "methods": "method"}

#: api.json 里的条目分桶。constants 是模块 ``__all__`` 里登记的公共常量
#: （``SPACE`` / ``BREAKPOINT`` / ``PRIMARY_SEEDS``），它们和函数一样能 ``get_api``。
_BUCKETS = ("components", "types", "functions", "enums", "constants")

_SUMMARY_CHARS = 130

_SEARCH_WEIGHTS = {
    "name": 10.0,
    "aliases": 7.0,
    "demo_sections": 3.0,
    "summary": 6.0,
    "docstring": 3.0,
    "categories": 3.0,
    "property_names": 2.5,
    "snippets": 1.5,
}

#: 按 kind 的相关性权重：能直接放进控件树的组件优先于内部 helper / 数据类。
_KIND_WEIGHTS = {
    "component": 1.35,
    "control": 1.25,
    "hook": 1.1,
    "function": 1.0,
    "constant": 0.95,
    "type": 0.9,
    "enum": 0.9,
    "helper": 0.9,
    "mixin": 0.75,
}

#: 判断「有实质交集」时只看这些高信号字段；属性名 / 片段单独命中不算。
_HIGH_SIGNAL_FIELDS = (
    "name",
    "aliases",
    "summary",
    "docstring",
    "categories",
    "demo_sections",
)


def _has_substantive_match(entry: dict[str, Any], query: str) -> bool:
    """条目是否与查询有实质交集（排除仅属性 / 片段偶然撞词的噪声）。"""
    wanted = query.strip().lower()
    if not wanted:
        return False
    for field in ("name", "aliases", "summary"):
        value = entry.get(field)
        if value and wanted in str(value).lower():
            return True
    q_tokens = search_tokens(query)
    meaningful = {token for token in q_tokens if len(token) >= 2} or set(q_tokens)
    if not meaningful:
        return False
    for field in _HIGH_SIGNAL_FIELDS:
        value = entry.get(field)
        if not value:
            continue
        if isinstance(value, (list, tuple)):
            haystack = " ".join(str(item) for item in value)
        else:
            haystack = str(value)
        field_tokens = set(search_tokens(haystack))
        if any(token in field_tokens for token in meaningful):
            return True
    return False


def _match_tier(entry: dict[str, Any], wanted: str) -> int:
    """精确匹配优先级：0 名字/主别名精确 > 1 别名精确 > 2 前缀 > 3 > 4。"""
    name = entry["name"].lower()
    primary = [name] + [
        str(alias).lower() for alias in entry.get("raw_primary_aliases") or []
    ]
    all_names = [name] + [
        str(alias).lower() for alias in entry.get("raw_aliases") or []
    ]
    if wanted in primary:
        return 0
    if wanted in all_names:
        return 1
    if any(item.startswith(wanted) for item in primary):
        return 2
    if any(item.startswith(wanted) for item in all_names):
        return 3
    return 4

# 事件类型：flet 1.x 写成 Callable[[Event[X]] | Any] | None，也有 EventHandler[X]
_EVENT_INNER_RE = re.compile(r"Event\[([^\[\]]+)\]")


def _first_sentence(text: str | None, limit: int = _SUMMARY_CHARS) -> str:
    if not text:
        return ""
    head = text.strip().split("\n\n", 1)[0].strip()
    for sep in ("。", ". "):
        idx = head.find(sep)
        if 0 < idx < limit:
            head = head[: idx + 1]
            break
    head = " ".join(head.split())
    return head if len(head) <= limit else head[: limit - 1] + "…"


def _member_line(section: str, entry: dict[str, Any]) -> str:
    name = entry.get("name", "")
    if section == "methods":
        line = entry.get("signature") or f"{name}()"
        if entry.get("async"):
            line = "async " + line
    elif section == "events":
        payload = _event_payload(entry.get("type") or "")
        line = f"{name}({payload})" if payload else name
    else:
        line = f"{name}: {entry.get('type') or '?'}"
        if entry.get("default") is not None:
            line += f" = {entry['default']}"
    doc = entry.get("doc") or ""
    if doc:
        line += f" — {_first_sentence(doc)}"
    else:
        docstring = entry.get("docstring") or ""
        if docstring:
            line += f" — {_first_sentence(docstring)}"
    return line


def _event_payload(type_str: str, limit: int = 46) -> str:
    """事件回调收到的参数类型。

    `Callable[[Event[Button]] | Any] | None` 这种声明对调用者是噪音 ——
    有用的只有"回调会被传进来一个 Event[Button]"。取不出来就退回短类型串。
    """
    match = _EVENT_INNER_RE.search(type_str)
    if match:
        return f"Event[{match.group(1)}]"
    for simple in ("ControlEvent", "TapEvent", "ScrollEvent", "RouteChangeEvent"):
        if simple in type_str:
            return simple
    if len(type_str) <= limit:
        return type_str
    return type_str[: limit - 1] + "…"


def render_listing(items: list[dict[str, Any]], *, aliases: bool = False) -> str:
    """把浏览 / 检索结果渲染成一行一条的紧凑文本。

    列表类结果的字段（kind / pattern / module / internal …）在 JSON 里每个条目
    都要重复一遍键名，60 条能多出五六个千字符；工具输出会进对话历史，这里只留
    决策要用的那几项：名字、用法、分类、一句摘要。
    """
    lines = []
    for entry in items:
        kind = entry.get("kind") or ""
        pattern = entry.get("pattern") or ""
        tag = kind if pattern in ("", kind) else f"{kind} · {pattern}"
        categories = entry.get("categories") or []
        line = f"{entry.get('name')} ({tag})"
        if categories:
            line += f" [{categories[0]}]"
        summary = _first_sentence(entry.get("summary") or entry.get("docstring"), 80)
        if summary:
            line += f" — {summary}"
        if entry.get("internal"):
            line += " · 内部"
        if aliases and entry.get("aliases"):
            line += " · " + "/".join(entry["aliases"][:4])
        lines.append(line)
    return "\n".join(lines)


def _collect_notes(hit: dict[str, Any]) -> list[str]:
    """合并 ``notes``（列表）与 ``note``（字符串或列表），去重保序。"""
    raw: list[str] = []
    for key in ("notes", "note"):
        value = hit.get(key)
        if isinstance(value, str):
            raw.append(value)
        elif isinstance(value, list):
            raw.extend(str(item) for item in value)
        elif value:
            raw.append(str(value))
    seen: set[str] = set()
    notes: list[str] = []
    for item in raw:
        text = item.strip()
        if text and text not in seen:
            seen.add(text)
            notes.append(text)
    return notes


def render_text(hit: dict[str, Any]) -> str:
    """把 ``get()`` 的结果渲染成紧凑文本。"""
    name = hit.get("name", "")
    lines: list[str] = []

    # 单成员下钻
    if "member" in hit and "member_kind" in hit:
        entry = hit["member"]
        section = next(
            (s for s, k in _MEMBER_KIND.items() if k == hit["member_kind"]),
            "properties",
        )
        lines.append(f"{name}.{entry.get('name')} ({hit['member_kind']})")
        lines.append(_member_line(section, {**entry, "doc": None, "docstring": None}))
        if entry.get("doc"):
            lines.append(entry["doc"])
        elif entry.get("docstring"):
            lines.append(entry["docstring"])
        return "\n".join(lines)

    kind = hit.get("kind", "")
    pattern = hit.get("pattern")
    suffix = f" · {pattern}" if pattern and pattern != kind else ""
    header = f"{name} ({kind}{suffix})"
    summary = hit.get("summary") or _first_sentence(hit.get("docstring"))
    if summary:
        header += f" — {summary}"
    lines.append(header)

    module = hit.get("module")
    if module:
        lines.append(f"module: {module}")
        if hit.get("kind") == "ancestor":
            package = hit.get("package") or module.split(".")[0]
            lines.append(f"import: from {package} import {name}")
        elif hit.get("exported"):
            lines.append(f"import: from ui import {name}")
        else:
            lines.append(f"import: from {module} import {name}")
    if hit.get("doc_route"):
        lines.append(f"docs: {hit['doc_route']}")
    if hit.get("internal"):
        lines.append("note: 内部符号（私有模块里的实现细节），一般不该直接用。")

    bases = hit.get("bases")
    if bases:
        lines.append("bases: " + ", ".join(bases))

    # 函数 / 函数组件：签名里的默认值已经足够，不再重复列一遍 args
    if hit.get("kind") in ("function", "component", "hook") and hit.get("signature"):
        prefix = "async " if hit.get("async") else ""
        lines.append(f"signature: {prefix}{hit['signature']}")

    # 常量：值就是全部信息（SPACE / BREAKPOINT / PRIMARY_SEEDS …）
    if hit.get("kind") == "constant":
        lines.append(f"value: {hit.get('value')}")
        if hit.get("type") and hit["type"] not in ("dict", "tuple", "list"):
            lines.append(f"type: {hit['type']}")

    # 枚举
    members = hit.get("members")
    if members:
        lines.append(f"members ({len(members)}):")
        for member in members:
            if isinstance(member, dict):
                lines.append(f"  {member.get('name')} = {member.get('value')}")
            else:
                lines.append(f"  {member}")

    usage = hit.get("usage")
    if usage:
        lines.append("usage:")
        lines.extend("  " + line for line in usage.splitlines())

    sites = hit.get("usage_sites") or []
    if sites:
        site = sites[0]
        snippet = (site.get("snippet") or "").strip()
        where = site["file"]
        if not str(site["example"]).startswith("spec/"):
            where += f":{site['line']}"
        lines.append(f"real usage — {site['example']} ({where}):")
        lines.extend("  " + line for line in snippet.splitlines())
        if len(sites) > 1:
            others = ", ".join(s["example"] for s in sites[1:])
            lines.append(f"  (另有 {others} 的用法，见 search_examples)")

    for section in _MEMBER_SECTIONS:
        entries = hit.get(section)
        if not entries:
            continue
        lines.append(f"{section} ({len(entries)}):")
        for entry in entries:
            lines.append("  " + _member_line(section, entry))

    for block in hit.get("inherited") or []:
        if block.get("summary") is not None:
            lines.append(f"from {block['from']}:")
            for section in _MEMBER_SECTIONS:
                for entry in block.get(section) or []:
                    lines.append("  " + _member_line(section, entry))
            continue
        lines.append(
            f"inherited from {block['from']}: "
            f"{block.get('properties', 0)} properties, "
            f"{block.get('events', 0)} events, "
            f"{block.get('methods', 0)} methods"
        )

    for note in _collect_notes(hit):
        lines.append(f"note: {note}")
    return "\n".join(lines)


class ApiStore:
    """懒加载 + 名称索引的 API 查询器。"""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        self._data = data
        self._by_name: dict[str, list[tuple[str, dict[str, Any]]]] | None = None
        self._ancestors: dict[str, dict[str, Any]] | None = None
        self._items: list[dict[str, Any]] | None = None

    # -- 加载 ---------------------------------------------------------

    def _load(self) -> dict[str, Any]:
        if self._data is None:
            path = paths.api_json()
            if not path.exists():
                self._data = {
                    "meta": {"error": "data/api.json 不存在，先跑 ui-mcp build"},
                    "components": [],
                    "types": [],
                    "functions": [],
                    "enums": [],
                    "constants": [],
                    "ancestors": [],
                    "categories": {},
                }
            else:
                self._data = json.loads(path.read_text(encoding="utf-8"))
        if self._by_name is None:
            by_name: dict[str, list[tuple[str, dict[str, Any]]]] = {}
            for bucket in _BUCKETS:
                for entry in self._data.get(bucket, []):
                    by_name.setdefault(entry["name"].lower(), []).append((bucket, entry))
            # 中文别名追加在真名之后，方便用户用口语查询。
            # 真名永远优先命中，别名只在没撞车时生效。
            for bucket in _BUCKETS:
                for entry in self._data.get(bucket, []):
                    for alias in entry.get("aliases") or []:
                        bucket_list = by_name.setdefault(alias.lower(), [])
                        if not any(e is entry for _, e in bucket_list):
                            bucket_list.append((bucket, entry))
            self._by_name = by_name
            self._ancestors = {
                entry["key"].lower(): entry for entry in self._data.get("ancestors", [])
            }
        return self._data

    def reset(self) -> None:
        """丢弃已读入的数据与派生索引，下次访问重新从磁盘读取。

        索引为空或有 error 时 :class:`ui_mcp.server` 会在模块加载时自动
        :func:`ui_mcp.build.build` 重建索引 —— 重建后必须调用本方法清掉
        启动阶段读到的旧数据 / 错误占位，后续查询才会看到新索引。
        """
        self._data = None
        self._by_name = None
        self._ancestors = None
        self._items = None

    @property
    def meta(self) -> dict[str, Any]:
        return self._load().get("meta", {})

    def entries(self, bucket: str) -> list[dict[str, Any]]:
        self._load()
        return self._data.get(bucket, [])  # type: ignore[union-attr]

    # -- 浏览 / 检索 --------------------------------------------------

    def _match_components(
        self,
        category: str | None = None,
        pattern: str | None = None,
        kind: str | None = None,
        query: str | None = None,
        include_internal: bool = False,
    ) -> list[dict[str, Any]]:
        """按过滤条件返回全部匹配条目（未截断），供列表与分页共用。"""
        items = self.entries("components") + self.entries("types")
        # 函数组件（Table / Pagination / ThemeProvider …）跟类组件一样是"能直接放进
        # controls 的组件"，浏览时不该漏掉；组件页里的普通函数（Button / Tag /
        # MetricCard / StatusBar … 有 doc_route）同样算组件，不能因为没标
        # @ft.component 就从清单里消失。
        items += [
            f
            for f in self.entries("functions")
            if f.get("kind") == "component" or f.get("doc_route")
        ]
        out: list[dict[str, Any]] = []
        for entry in items:
            if not include_internal and entry.get("internal"):
                continue
            if kind and entry.get("kind") != kind:
                continue
            if pattern and entry.get("pattern") != pattern:
                continue
            if category and category.lower() not in [
                c.lower() for c in entry.get("categories", [])
            ]:
                continue
            if query:
                haystack = " ".join(
                    [
                        entry["name"],
                        entry.get("summary") or "",
                        " ".join(entry.get("categories") or []),
                    ]
                ).lower()
                if query.lower() not in haystack:
                    continue
            out.append(
                {
                    "name": entry["name"],
                    "kind": entry.get("kind"),
                    "pattern": entry.get("pattern"),
                    "categories": entry.get("categories", []),
                    "summary": entry.get("summary") or "",
                    "module": entry.get("module"),
                }
            )
        return out

    def list_components(
        self,
        category: str | None = None,
        pattern: str | None = None,
        kind: str | None = None,
        query: str | None = None,
        limit: int = 60,
        offset: int = 0,
        include_internal: bool = False,
    ) -> list[dict[str, Any]]:
        """浏览组件清单（向后兼容：只返回本页条目，不附带总数）。

        需要总数与是否还有下一页时用 :meth:`list_components_page`。
        """
        matched = self._match_components(
            category=category,
            pattern=pattern,
            kind=kind,
            query=query,
            include_internal=include_internal,
        )
        start = max(int(offset), 0)
        if limit < 0:
            return matched[start:]
        return matched[start : start + max(int(limit), 0)]

    def list_components_page(
        self,
        category: str | None = None,
        pattern: str | None = None,
        kind: str | None = None,
        query: str | None = None,
        limit: int = 60,
        offset: int = 0,
        include_internal: bool = False,
    ) -> dict[str, Any]:
        """分页浏览组件清单：返回本页条目、总数、offset 与是否还有下一页。"""
        matched = self._match_components(
            category=category,
            pattern=pattern,
            kind=kind,
            query=query,
            include_internal=include_internal,
        )
        total = len(matched)
        start = max(int(offset), 0)
        if limit < 0:
            page_items = matched[start:]
        else:
            page_items = matched[start : start + max(int(limit), 0)]
        return {
            "items": page_items,
            "total": total,
            "offset": start,
            "limit": int(limit),
            "shown": len(page_items),
            "has_more": start + len(page_items) < total,
        }

    def _search_items(self) -> list[dict[str, Any]]:
        """检索用的增强条目：拼好参与打分的字段，整个进程只做一次。

        每次查询都复制 400 多个条目、重新拼 property/snippet 串，是纯浪费 ——
        这些字段在只读索引上不会变。
        """
        if self._items is None:
            items = []
            for bucket in _BUCKETS:
                for entry in self.entries(bucket):
                    props = entry.get("properties") or []
                    aliases = entry.get("aliases") or []
                    items.append(
                        entry
                        | {
                            "property_names": " ".join(
                                p.get("name", "") for p in props
                            ),
                            "demo_sections": " ".join(entry.get("demo_sections") or []),
                            # 别名既参与打分（拼成串），又留原件供精确命中加分
                            "raw_aliases": aliases,
                            "raw_primary_aliases": entry.get("primary_aliases") or [],
                            "aliases": " ".join(aliases),
                            "snippets": " ".join(
                                site.get("snippet", "")
                                for site in entry.get("usage_sites") or []
                            ),
                        }
                    )
            self._items = items
        return self._items

    def search(
        self,
        query: str,
        limit: int = 8,
        include_internal: bool = False,
    ) -> list[dict[str, Any]]:
        """按自然语言 / 关键词检索条目；默认排除 internal 实现细节。"""
        wanted = query.strip().lower()
        hits: list[tuple[int, float, dict[str, Any]]] = []
        for entry in self._search_items():
            if not include_internal and entry.get("internal"):
                continue
            if not _has_substantive_match(entry, query):
                continue
            base = score(query, entry, _SEARCH_WEIGHTS)
            if base <= 0:
                continue
            weighted = base * _KIND_WEIGHTS.get(entry.get("kind") or "", 1.0)
            hits.append((_match_tier(entry, wanted), weighted, entry))
        hits.sort(key=lambda row: (row[0], -row[1], row[2]["name"].lower()))
        return [
            {
                "name": e["name"],
                "kind": e.get("kind"),
                "pattern": e.get("pattern"),
                "module": e.get("module"),
                "summary": e.get("summary") or "",
                "aliases": e["raw_aliases"][:4],
                "internal": bool(e.get("internal")),
            }
            for _, _, e in hits[:limit]
        ]

    def suggest(self, name: str, limit: int = 3) -> list[dict[str, Any]]:
        """名字没命中时的候选：先按检索打分，再补拼写相近的名字。"""
        out = self.search(name, limit=limit)
        if len(out) >= limit:
            return out
        known = {item["name"] for item in out}
        pool = [e for bucket in _BUCKETS for e in self.entries(bucket)]
        for close in difflib.get_close_matches(
            name, [e["name"] for e in pool], n=limit, cutoff=0.6
        ):
            if len(out) >= limit:
                break
            if close in known:
                continue
            entry = next(e for e in pool if e["name"] == close)
            out.append(
                {
                    "name": entry["name"],
                    "kind": entry.get("kind"),
                    "pattern": entry.get("pattern"),
                    "module": entry.get("module"),
                    "summary": entry.get("summary") or "",
                    "aliases": (entry.get("aliases") or [])[:4],
                    "internal": bool(entry.get("internal")),
                }
            )
        return out

    # -- 单点查询 -----------------------------------------------------

    def _candidates(self, name: str) -> list[tuple[str, dict[str, Any]]]:
        self._load()
        assert self._by_name is not None and self._ancestors is not None
        wanted = name.strip()
        lowered = wanted.lower()
        if lowered in self._by_name:
            # 命中列表按桶序排（types 在 functions 前），而库里存在**只差大小写**
            # 的一对名字：`Viewport`（数据类）与 `viewport()`（取快照的函数）。
            # 调用者写 `viewport` 想要的是函数，写 `Viewport` 才是类 —— 逐字符
            # 相同的那个排到最前，剩下的仍可通过模块限定名取到。
            candidates = self._by_name[lowered]
            exact = [c for c in candidates if c[1].get("name") == wanted]
            return exact + [c for c in candidates if c not in exact]
        if lowered in self._ancestors:
            return [("ancestors", self._ancestors[lowered])]
        # 模块限定名：ui.input.button.Button / flet.Button
        if "." in name:
            prefix, _, cls = name.rpartition(".")
            for bucket, entry in self._by_name.get(cls.lower(), []):
                if (entry.get("module") or "").lower().endswith(prefix.lower()):
                    return [(bucket, entry)]
            for key, entry in self._ancestors.items():
                if key.endswith(lowered):
                    return [("ancestors", entry)]
        return []

    def get(
        self,
        name: str,
        member: str | None = None,
        query: str | None = None,
        include_inherited: bool = True,
    ) -> dict[str, Any] | None:
        cands = self._candidates(name)
        if not cands:
            return None
        bucket, entry = cands[0]
        hit = dict(entry)

        if bucket == "enums":
            if member or query:
                term = member or query or ""
                matches = self.search_enum_members(hit["name"], term, limit=20)
                values = {m["name"]: m.get("value") for m in hit.get("members") or []}
                return {
                    "name": hit["name"],
                    "kind": "enum",
                    "note": (
                        f"{hit['name']} 里匹配 '{term}' 的成员"
                        if matches
                        else f"{hit['name']} 没有匹配 '{term}' 的成员"
                    ),
                    # 带上取值：否则还要再调一次 get_enum 才能写代码
                    "members": [{"name": m, "value": values.get(m)} for m in matches],
                }
            return hit

        if member is not None:
            found = self._find_member(hit, member)
            if found is not None:
                return found
            available = [
                e.get("name")
                for section in _MEMBER_SECTIONS
                for e in hit.get(section) or []
            ]
            return {
                "error": f"'{hit['name']}' 没有成员 '{member}'",
                "available_members": available,
            }

        if query is not None:
            hit = self._filter_members(hit, name, query, include_inherited)

        if len(cands) > 1:
            others = "; ".join(
                f"{e.get('module')}.{e.get('name')}" for _, e in cands[1:]
            )
            same_note = f"同名符号还有: {others}（用模块限定名查询）"
            existing = hit.get("note")
            if isinstance(existing, str) and existing:
                hit["note"] = f"{existing}；{same_note}"
            elif isinstance(existing, list):
                hit["note"] = [*existing, same_note]
            else:
                hit["note"] = same_note
        return hit

    def _find_member(self, hit: dict[str, Any], member: str) -> dict[str, Any] | None:
        for section in _MEMBER_SECTIONS:
            for entry in hit.get(section) or []:
                if entry.get("name") == member:
                    return {
                        "name": hit["name"],
                        "kind": hit.get("kind"),
                        "member_kind": _MEMBER_KIND[section],
                        "member": entry,
                    }
        for base_key in hit.get("bases") or []:
            base = self._lookup_base(base_key)
            if base is None:
                continue
            for section in _MEMBER_SECTIONS:
                for entry in base.get(section) or []:
                    if entry.get("name") == member:
                        return {
                            "name": hit["name"],
                            "kind": hit.get("kind"),
                            "member_kind": _MEMBER_KIND[section],
                            "member": {
                                **entry,
                                "docstring": f"（继承自 {base_key}）{entry.get('docstring') or ''}",
                            },
                        }
        return None

    def _lookup_base(self, key: str) -> dict[str, Any] | None:
        self._load()
        assert self._by_name is not None and self._ancestors is not None
        if key.lower() in self._ancestors:
            return self._ancestors[key.lower()]
        for bucket, entry in self._by_name.get(key.lower(), []):
            if bucket in ("components", "types"):
                return entry
        return None

    def _filter_members(
        self,
        hit: dict[str, Any],
        name: str,
        query: str,
        include_inherited: bool,
    ) -> dict[str, Any]:
        q = query.lower()

        def matches(entry: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
            found: dict[str, list[dict[str, Any]]] = {}
            for section in _MEMBER_SECTIONS:
                found[section] = [
                    e for e in entry.get(section) or [] if q in (e.get("name") or "").lower()
                ]
            return found

        out = dict(hit)
        own = matches(hit)
        total = sum(len(v) for v in own.values())
        out.update(own)

        if include_inherited:
            inherited_blocks: list[dict[str, Any]] = []
            visited: set[str] = set()
            queue = list(hit.get("bases") or [])
            while queue:
                key = queue.pop(0)
                if key.lower() in visited:
                    continue
                visited.add(key.lower())
                base = self._lookup_base(key)
                if base is None:
                    continue
                found = matches(base)
                if any(found.values()):
                    inherited_blocks.append({"from": key, "summary": "", **found})
                    total += sum(len(v) for v in found.values())
                queue.extend(base.get("bases") or [])
            if inherited_blocks:
                out["inherited"] = inherited_blocks

        if not total:
            return {
                "error": f"'{name}' 没有名字含 '{query}' 的成员",
                "available_members": [
                    e.get("name") for section in _MEMBER_SECTIONS for e in hit.get(section) or []
                ],
                "hint": "继承来的成员也可以查；实在没有就去 get_guidelines('overview') 看范式。",
            }
        out["note"] = (
            f"只显示名字含 '{query}' 的成员（含继承）。要看全部：get_api('{name}')"
        )
        return out

    # -- 枚举 ---------------------------------------------------------

    def get_enum(self, name: str) -> dict[str, Any] | None:
        for entry in self.entries("enums"):
            if entry["name"].lower() == name.lower():
                return entry
        return None

    def search_enum_members(self, name: str, query: str, limit: int = 10) -> list[str]:
        enum = self.get_enum(name)
        if enum is None:
            return []
        q = query.lower()
        names = [m["name"] for m in enum.get("members") or []]
        matched = [n for n in names if q in n.lower()]

        def tier(n: str) -> tuple[int, int, str]:
            lowered = n.lower()
            rank_ = 0 if lowered == q else 1 if lowered.startswith(q) else 2
            return (rank_, len(n), n)

        return sorted(matched, key=tier)[:limit]

    def enum_has_member(self, name: str, member: str) -> bool:
        enum = self.get_enum(name)
        if enum is None:
            return False
        target = member.lower()
        return any(m["name"].lower() == target for m in enum.get("members") or [])


# 模块级单例：服务进程里只读一次 api.json
api_store = ApiStore()
