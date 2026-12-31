"""文档数字锚点：用实时统计回填 README / 经验条款，或只校验不写。

锚点写法：``<!-- STAT:name -->当前值<!-- /STAT -->``。``name`` 由
:func:`collect_stats` 提供 —— 组件数取 ``ui.core.catalog.COMPONENT_TOTAL``，
索引与示例统计取 ``ui_mcp`` 生成的 ``api.json`` / ``examples.json``。

用法::

    python scripts/doc_stats.py           # 回填全部锚点
    python scripts/doc_stats.py --check   # 只校验，漂移或锚点非法则退出 1
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

ROOT: Final[Path] = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

#: 带数字锚点的文档：简中 / 英文 README 与 MCP 经验条款。
TARGETS: Final[tuple[Path, ...]] = (
    ROOT / "README_CN.md",
    ROOT / "README.md",
    ROOT / "src" / "ui_mcp" / "guidelines.py",
)

#: 锚点必须成对出现：``<!-- STAT:name -->值<!-- /STAT -->``。
ANCHOR_RE: Final[re.Pattern[str]] = re.compile(
    r"<!--\s*STAT:([A-Za-z0-9_]+)\s*-->(.*?)<!--\s*/STAT\s*-->",
    re.DOTALL,
)
#: 未闭合 / 畸形锚点的残留特征。
OPEN_MARK_RE: Final[re.Pattern[str]] = re.compile(r"<!--\s*STAT:")


def _read(path: Path) -> str:
    """按原始换行读取文件（不把 CRLF 改写成 LF）。"""
    with path.open(encoding="utf-8", newline="") as handle:
        return handle.read()


def _write(path: Path, text: str) -> None:
    """按原始换行写回文件。"""
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def _build_index() -> None:
    """索引文件缺失时按服务器同款规则补建一次。"""
    from ui_mcp.build import build

    build(root=ROOT)


def _load_json(path: Path) -> dict[str, Any]:
    """读取 ui-mcp 生成的索引 JSON；缺失或损坏时先重建一次。"""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        _build_index()
        return json.loads(path.read_text(encoding="utf-8"))


def _require(mapping: Mapping[str, Any], key: str, label: str) -> int:
    """从统计字典里取一个整数计数；缺键直接报错，避免静默回填 0。"""
    if key not in mapping:
        raise RuntimeError(f"{label} 缺少统计键 {key!r}")
    return int(mapping[key])


def collect_stats() -> dict[str, int]:
    """收集当前仓库的实时统计（组件目录 + ui-mcp 索引 / 示例元数据）。

    Returns:
        ``名称 -> 整数`` 映射，覆盖文档里出现的全部数量口径。
    """
    from ui.core import catalog
    from ui_mcp import paths

    api = _load_json(paths.api_json())
    examples = _load_json(paths.examples_json())
    counts = api.get("meta", {}).get("counts", {})
    example_meta = examples.get("meta", {})

    return {
        "components": catalog.COMPONENT_TOTAL,
        "api_components": _require(counts, "components", "api.json meta.counts"),
        "types": _require(counts, "types", "api.json meta.counts"),
        "functions": _require(counts, "functions", "api.json meta.counts"),
        "enums": _require(counts, "enums", "api.json meta.counts"),
        "constants": _require(counts, "constants", "api.json meta.counts"),
        "ancestors": _require(counts, "ancestors", "api.json meta.counts"),
        "examples": _require(example_meta, "examples", "examples.json meta"),
        "usage_components": _require(example_meta, "usage_components", "examples.json meta"),
    }


def check_text(label: str, text: str, stats: Mapping[str, int]) -> list[str]:
    """校验一份文本里的全部 STAT 锚点。

    Args:
        label: 报错时显示的来源标签（通常为仓库相对路径）。
        text: 待校验的完整文本。
        stats: :func:`collect_stats` 返回的实时统计。

    Returns:
        问题列表；空列表表示全部锚点合法且与实时统计一致。
    """
    problems: list[str] = []
    matches = list(ANCHOR_RE.finditer(text))

    for match in matches:
        name = match.group(1)
        line_no = text.count("\n", 0, match.start()) + 1
        if name not in stats:
            known = ", ".join(sorted(stats))
            problems.append(f"{label}:{line_no}: 未知锚点 STAT:{name}（可用：{known}）")
            continue
        current = match.group(2).strip()
        expected = str(stats[name])
        if current != expected:
            problems.append(
                f"{label}:{line_no}: STAT:{name} 当前为 {current!r}，应为 {expected!r}"
            )

    if OPEN_MARK_RE.search(ANCHOR_RE.sub("", text)):
        problems.append(f"{label}: 存在未闭合或畸形的 STAT 锚点")
    return problems


def apply_text(text: str, stats: Mapping[str, int]) -> tuple[str, int]:
    """把文本里所有已知锚点的值换成实时统计。

    Args:
        text: 原始文本。
        stats: :func:`collect_stats` 返回的实时统计。

    Returns:
        ``(新文本, 发生变化的锚点数)``；未知锚点原样保留，交给
        :func:`check_text` 报错。
    """
    changed = 0

    def _replace(match: re.Match[str]) -> str:
        nonlocal changed
        name = match.group(1)
        if name not in stats:
            return match.group(0)
        rendered = f"<!-- STAT:{name} -->{stats[name]}<!-- /STAT -->"
        if rendered != match.group(0):
            changed += 1
        return rendered

    return ANCHOR_RE.sub(_replace, text), changed


def main(argv: Sequence[str] | None = None) -> int:
    """入口：回填或校验全部文档锚点。

    Args:
        argv: 命令行参数，默认取 ``sys.argv[1:]``。

    Returns:
        进程退出码：0 表示通过，1 表示存在漂移或非法锚点。
    """
    parser = argparse.ArgumentParser(description="回填 / 校验文档数字锚点")
    parser.add_argument("--check", action="store_true", help="只校验不写")
    args = parser.parse_args(argv)

    stats = collect_stats()
    issues: list[str] = []
    total_anchors = 0
    total_changed = 0

    for path in TARGETS:
        label = path.relative_to(ROOT).as_posix()
        if not path.exists():
            issues.append(f"{label}: 文件不存在")
            continue
        text = _read(path)
        matches = list(ANCHOR_RE.finditer(text))
        total_anchors += len(matches)
        if not matches:
            issues.append(f"{label}: 未找到任何 STAT 锚点")

        if args.check:
            issues.extend(check_text(label, text, stats))
            continue

        new_text, changed = apply_text(text, stats)
        if changed:
            _write(path, new_text)
            total_changed += changed
        issues.extend(check_text(label, new_text, stats))

    if issues:
        for issue in issues:
            print(f"FAIL  {issue}")
        print(f"\nRESULT: {len(issues)} 项问题")
        return 1

    if args.check:
        print(f"OK  文档数字锚点一致：{len(TARGETS)} 个文件 / {total_anchors} 处锚点")
    else:
        print(
            f"OK  文档数字锚点已同步：{len(TARGETS)} 个文件 / "
            f"{total_anchors} 处锚点，本次更新 {total_changed} 处"
        )
    print("    " + "  ".join(f"{name}={value}" for name, value in stats.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
