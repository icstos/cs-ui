"""文档数字锚点契约（纯逻辑，不需要窗口）。

守住三件事：

1. **实时统计口径** —— 组件数取 ``ui.core.catalog.COMPONENT_TOTAL``，索引 /
   示例数量取 ``ui-mcp`` 生成的 ``api.json`` / ``examples.json`` 元数据；
2. **锚点解析与回填** —— ``check_text`` 能发现漂移、未知锚点与未闭合标记，
   ``apply_text`` 只改锚点内容且幂等；
3. **文档本身不漂** —— README 两语与 MCP 经验条款里的数字与实际统计一致。

用法::

    python scripts/_doc_stats_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import json  # noqa: E402

import doc_stats  # noqa: E402
from ui.core import catalog  # noqa: E402

_passed = 0
_fails: list[str] = []


def check(name: str, got: object, want: object) -> None:
    """断言相等并打印一行结果。"""
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: got={got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


# ---------------------------------------------------------------------------
print("=== 实时统计 ===")
stats = doc_stats.collect_stats()
check(
    "统计键集合完整",
    sorted(stats),
    [
        "ancestors",
        "api_components",
        "components",
        "constants",
        "enums",
        "examples",
        "functions",
        "types",
        "usage_components",
    ],
)
check("组件口径取 catalog.COMPONENT_TOTAL", stats["components"], catalog.COMPONENT_TOTAL)
check("所有统计值均为正数", all(isinstance(v, int) and v > 0 for v in stats.values()), True)

api = json.loads(
    (ROOT / "src" / "ui_mcp" / "data" / "api.json").read_text(encoding="utf-8")
)
check("api.json 组件数与 meta.counts 一致", stats["api_components"], api["meta"]["counts"]["components"])
check("api.json 数据类数与 meta.counts 一致", stats["types"], api["meta"]["counts"]["types"])
check("api.json 函数数与 meta.counts 一致", stats["functions"], api["meta"]["counts"]["functions"])

# ---------------------------------------------------------------------------
print("\n=== 锚点解析 ===")
sample_stats = {"components": 84, "functions": 409}

ok_text = "共 <!-- STAT:components -->84<!-- /STAT --> 个组件"
check("一致时无问题", doc_stats.check_text("ok", ok_text, sample_stats), [])

drift_text = "共 <!-- STAT:components -->95<!-- /STAT --> 个组件"
problems = doc_stats.check_text("drift", drift_text, sample_stats)
check("漂移被检出", len(problems), 1)
check("漂移提示含实际值与期望值", ("95" in problems[0] and "84" in problems[0]), True)

unknown_text = "共 <!-- STAT:nope -->1<!-- /STAT --> 个"
unknown_problems = doc_stats.check_text("unknown", unknown_text, sample_stats)
check("未知锚点名被检出", len(unknown_problems), 1)
check("未知锚点提示可用键", "components" in unknown_problems[0], True)

broken_text = "共 <!-- STAT:components -->84 个组件"
broken_problems = doc_stats.check_text("broken", broken_text, sample_stats)
check("未闭合锚点被检出", len(broken_problems), 1)

apply_text = "甲 <!-- STAT:components -->95<!-- /STAT --> 乙 <!-- STAT:functions -->409<!-- /STAT -->"
applied, changed = doc_stats.apply_text(apply_text, sample_stats)
check("只统计变化的锚点", changed, 1)
check(
    "锚点值被回填",
    applied,
    "甲 <!-- STAT:components -->84<!-- /STAT --> 乙 <!-- STAT:functions -->409<!-- /STAT -->",
)
again, changed_again = doc_stats.apply_text(applied, sample_stats)
check("回填幂等", (again, changed_again), (applied, 0))

keep, keep_changed = doc_stats.apply_text(unknown_text, sample_stats)
check("未知锚点原样保留", (keep, keep_changed), (unknown_text, 0))

# ---------------------------------------------------------------------------
print("\n=== 文档实际一致 ===")
for path in doc_stats.TARGETS:
    label = path.relative_to(ROOT).as_posix()
    text = doc_stats._read(path)
    check(f"{label} 含 STAT 锚点", bool(doc_stats.ANCHOR_RE.search(text)), True)
    check(f"{label} 锚点与实时统计一致", doc_stats.check_text(label, text, stats), [])

readme_cn = doc_stats._read(ROOT / "README_CN.md")
readme_en = doc_stats._read(ROOT / "README.md")
changelog = doc_stats._read(ROOT / "CHANGELOG.md")
check("简中 README 不再声称不再依赖编辑器内核", "不再依赖编辑器内核" in readme_cn, False)
check("英文 README 不再声称无编辑器依赖", "has no editor dependency" in readme_en, False)
check("CHANGELOG 不再写可证伪的行数统计", "最大 865 行" in changelog, False)

print(
    f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
    f"  (passed={_passed})"
)
if _fails:
    for line in _fails:
        print("  -", line)
    sys.exit(1)
