"""组件目录 SPEC 的索引补充（构建期专用）。

``ui.core.catalog`` 是官网 84 个组件页的唯一内容源：中文名、检索标签、官方
示例代码与文档路由都写在实现文件的 ``SPEC`` 里。ui-mcp 建索引时读它一次，
把这份项目内容固化进 ``data/*.json``：

- **中文别名**：中文展示名 + ``SPEC.tags``，中文检索不再只靠手写别名表；
- **官方示例**：有代码的 ``SPEC.examples`` 进 ``examples.json``，
  ``search_examples`` / ``get_example`` 可直接拿到组件页的同源演示；
- **真实用法**：从示例代码回填 ``usage_sites``，让 ``get_api`` 对每个文档组件
  都能给出一段能跑的调用，不必再翻源码；
- **文档路由**：``doc_route`` 让 ``get_api`` 顺手给出官网页面地址。

服务期不 import ``ui``，上述信息全部落在 JSON 里。
"""

from __future__ import annotations

import ast
import textwrap
from typing import Any

from ui.core import catalog

#: 每个符号最多补几条目录别名 / 用法，避免把索引撑大、把文本响应拉长。
MAX_ALIASES = 8
MAX_USAGE_SITES = 2
SNIPPET_LINES = 8


def primary_aliases() -> dict[str, list[str]]:
    """按组件导入名取目录条目里的中文名（如 ``"Input 输入框"`` → ``"输入框"``）。"""
    result: dict[str, list[str]] = {}
    for item in catalog.ENTRIES.values():
        _, _, zh_name = item.name.partition(" ")
        if zh_name.strip():
            result[item.attr] = [zh_name.strip()]
    return result


def summaries() -> dict[str, str]:
    """按组件导入名收集官网 SPEC 的一句话摘要（组件描述的权威来源）。"""
    result: dict[str, str] = {}
    for key, item in catalog.ENTRIES.items():
        summary = (catalog.load(key).summary or "").strip()
        if summary:
            result[item.attr] = summary
    return result


def aliases() -> dict[str, list[str]]:
    """按组件导入名收集目录里的中文名与 ``SPEC.tags``。"""
    primary = primary_aliases()
    result: dict[str, list[str]] = {}
    for key, item in catalog.ENTRIES.items():
        spec = catalog.load(key)
        words = [*primary.get(item.attr, []), *spec.tags]
        result[item.attr] = list(dict.fromkeys(w.strip() for w in words if w.strip()))[
            :MAX_ALIASES
        ]
    return result


def doc_routes() -> dict[str, str]:
    """按组件导入名给出官网路由（``/components/<group>/<key>``）。"""
    return {item.attr: catalog.route(key) for key, item in catalog.ENTRIES.items()}


def _called_names(code: str, known_names: set[str]) -> list[str]:
    """示例源码里真实调用到的 cs-ui 符号（按出现顺序去重）。"""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    found: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = (
            func.id
            if isinstance(func, ast.Name)
            else func.attr if isinstance(func, ast.Attribute) else ""
        )
        if name in known_names and name not in found:
            found.append(name)
    return found


def _snippet(code: str, name: str) -> str:
    """截出示例里第一次调用 ``name`` 附近的几行，作为 ``get_api`` 的用法提示。"""
    lines = code.splitlines()
    anchor = next(
        (i for i, line in enumerate(lines) if f"{name}(" in line),
        0,
    )
    start = max(0, anchor - 1)
    chunk = lines[start : start + SNIPPET_LINES]
    if len(lines) > start + SNIPPET_LINES:
        chunk = [*chunk, "    …"]
    return textwrap.dedent("\n".join(chunk)).strip()


def build_examples(known_names: set[str]) -> dict[str, Any]:
    """把 ``SPEC.examples`` 转成示例索引条目及组件用法回填表。"""
    examples: list[dict[str, Any]] = []
    usage: dict[str, list[dict[str, Any]]] = {}

    for key, item in catalog.ENTRIES.items():
        spec = catalog.load(key)
        route = catalog.route(key)
        for index, ex in enumerate(spec.examples, 1):
            code = (ex.code or "").strip()
            if not code:
                continue
            example_id = f"spec/{key}/{index}"
            components = _called_names(code, known_names)
            examples.append(
                {
                    "id": example_id,
                    "title": f"{spec.name} · {ex.title}",
                    "kind": "spec",
                    "file": item.file,
                    "line": 1,
                    "route": route,
                    "summary": ex.hint or spec.summary,
                    "docstring": "",
                    "components": components,
                    "code": code + "\n",
                }
            )
            for name in components:
                sites = usage.setdefault(name, [])
                if len(sites) >= MAX_USAGE_SITES:
                    continue
                if any(site["example"] == example_id for site in sites):
                    continue
                sites.append(
                    {
                        "example": example_id,
                        "file": item.file,
                        "line": 1,
                        "label": ex.title,
                        "snippet": _snippet(code, name),
                    }
                )
    return {"examples": examples, "usage": usage}
