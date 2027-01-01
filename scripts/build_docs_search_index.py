"""构建文档站搜索索引：组件别名 / 摘要 + 指南页二级标题。

产物是纯 JSON（默认写入 ``docs/data/search_index.json``）：

* ``components``：每个可见组件的别名（catalog 中文名 + ``SPEC.tags``）与
  ``SPEC.summary``；文档站运行期只读 JSON，不 import 组件模块；
* ``headings``：文章型页面里二级标题的 i18n 键、锚点与路由；运行期再用
  当前语言翻译，保证三语一致。

用法::

    python scripts/build_docs_search_index.py          # 写入索引
    python scripts/build_docs_search_index.py --check  # 只校验是否最新
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from docs.content import DOCS  # noqa: E402
from docs.render import outline  # noqa: E402
from docs.site import PAGES, SEARCH_INDEX_FILE  # noqa: E402
from ui.core import catalog  # noqa: E402


def _unique(items: list[str]) -> list[str]:
    """保序去重，顺手丢掉空白项。"""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        text = item.strip()
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _chinese_name(name: str) -> str:
    """``"Table 表格"`` → ``"表格"``；没有空格时退回整串。"""
    _, sep, tail = name.partition(" ")
    return tail.strip() if sep else name.strip()


def build_components() -> dict[str, dict[str, Any]]:
    """组件键 → ``{aliases, summary}``（只含目录可见组件）。"""
    out: dict[str, dict[str, Any]] = {}
    for category in catalog.GROUPS:
        for item in category.visible:
            spec = catalog.load(item.key)
            aliases = _unique([_chinese_name(item.name), *spec.tags])
            out[item.key] = {
                "aliases": aliases,
                "summary": spec.summary,
            }
    return out


def build_headings() -> list[dict[str, str]]:
    """指南 / 文章页的二级标题（带 i18n 键、锚点与路由）。"""
    out: list[dict[str, str]] = []
    for key, blocks in DOCS.items():
        meta = PAGES.get(key)
        if meta is None:
            continue
        for heading in outline(blocks):
            out.append(
                {
                    "page": key,
                    "key": heading.key,
                    "anchor": heading.anchor,
                    "route": meta.route,
                }
            )
    return out


def build_payload() -> dict[str, Any]:
    """构造完整的搜索索引 JSON 数据。"""
    return {
        "version": 1,
        "components": build_components(),
        "headings": build_headings(),
    }


def render_payload(payload: dict[str, Any]) -> str:
    """稳定序列化（排序键 + 末尾换行），便于 ``--check`` 比对。"""
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="构建文档站搜索索引")
    parser.add_argument("--check", action="store_true", help="只校验索引是否最新")
    args = parser.parse_args()

    text = render_payload(build_payload())
    target = SEARCH_INDEX_FILE
    if args.check:
        if not target.exists():
            print(
                f"{target.relative_to(ROOT)} 不存在，请运行 build_docs_search_index.py",
                file=sys.stderr,
            )
            return 1
        on_disk = target.read_text(encoding="utf-8")
        if on_disk != text:
            print(
                "search_index.json 与源码不一致，请运行："
                "python scripts/build_docs_search_index.py",
                file=sys.stderr,
            )
            return 1
        print(f"搜索索引已是最新（{target.relative_to(ROOT)}）")
        return 0

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    payload = json.loads(text)
    total_aliases = sum(
        len(entry["aliases"]) for entry in payload["components"].values()
    )
    print(
        f"已写入 {target.relative_to(ROOT)}："
        f"{len(payload['components'])} 个组件 / {total_aliases} 个别名 / "
        f"{len(payload['headings'])} 个二级标题"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
