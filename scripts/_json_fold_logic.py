"""JSON 折叠内核纯逻辑单测（不需要窗口）。

覆盖：多行容器的识别与计数、字符串里的括号不算结构、单行容器不给柄、
边界不纯净（括号后面还有内容）时不折、括号不配对时不产出、可见行收敛、
残留的旧行号被忽略、折叠行 span 能还原出「前缀 + … + 后缀 + 摘要」，
以及超长文本的扫描上限。

渲染与真实点击交给 scripts/_json_fold_shot.py（真机探针）。

用法::

    python scripts/_json_fold_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ui.input._code_text import COMMENT, highlight_lines  # noqa: E402
from ui.input._json_fold import (  # noqa: E402
    ARRAY,
    ELLIPSIS,
    MAX_SCAN_CHARS,
    OBJECT,
    DisplayRow,
    FoldNode,
    fold_index,
    fold_row_spans,
    scan_folds,
    visible_lines,
)

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


def text_of(spans: tuple[tuple[str, str], ...]) -> str:
    return "".join(t for t, _ in spans)


_ORDER = (
    '{\n  "id": "evt_8f2c01",\n  "items": [\n'
    '    { "sku": "A-102", "qty": 2 },\n'
    '    { "sku": "B-311", "qty": 1 }\n'
    '  ],\n  "paid": true\n}'
)
_LINES = _ORDER.split("\n")

# ---------------------------------------------------------------------------
section("扫描：多行容器与直接成员数")
nodes = scan_folds(_ORDER)
check("只认多行容器（3 个）", [n.open_line for n in nodes], [0, 2])
check("结果按开启行升序", nodes, tuple(sorted(nodes, key=lambda n: n.open_line)))
root, items = nodes
check("根节点是对象", root.kind, OBJECT)
check("根节点收在第 7 行", root.close_line, 7)
check("根节点直接成员 = 3", root.count, 3)
check("根节点深度为 0", root.depth, 0)
check("数组节点是数组", items.kind, ARRAY)
check("数组收在第 5 行", items.close_line, 5)
check("数组两项（内含单行对象）", items.count, 2)
check("数组深度为 1", items.depth, 1)
check("开启括号在行内下标 11", items.open_col, _LINES[2].index("["))
check(
    "单行对象不给柄", [n.open_line for n in scan_folds('{\n  "a": { "b": 1 }\n}')], [0]
)

# ---------------------------------------------------------------------------
section("扫描：结构与字符串无关")
check(
    "字符串里的括号 / 逗号不算结构",
    [n.open_line for n in scan_folds('{\n  "a": "x[{,]y",\n  "b": 1\n}')],
    [0],
)
check("转义引号不提前结束字符串", scan_folds('{\n  "a": "x\\"{\\",\n  "b": 1\n}'), ())
check(
    "字符串里的括号不影响成员数",
    scan_folds('{\n  "a": "x{y",\n  "b": 1\n}')[0].count,
    2,
)

# ---------------------------------------------------------------------------
section("扫描：边界纯净才给柄")
check(
    "开启行括号后还有内容 → 该层不折（父容器仍可折）",
    [n.open_line for n in scan_folds('{\n  "a": [1,\n    2\n  ]\n}')],
    [0],
)
check(
    "收尾行后面跟着兄弟键 → 照样能折",
    [n.open_line for n in scan_folds('{\n  "a": [\n    1\n  ], "b": 2\n}')],
    [0, 1],
)
check(
    "括号不配对 → 不产出（根也没闭上）",
    scan_folds('{\n  "a": [\n    1\n}'),
    (),
)
check("未闭合到底 → 不产出", scan_folds('{\n  "a": [\n    1'), ())
check("空文本 → 空结果", scan_folds(""), ())
check("单行文本 → 空结果", scan_folds('{ "a": 1 }'), ())
check("超长文本不扫描", scan_folds("{" * (MAX_SCAN_CHARS + 1)), ())

# ---------------------------------------------------------------------------
section("扫描：缓存与索引")
check("同一文本命中缓存", scan_folds(_ORDER) is scan_folds(_ORDER), True)
index = fold_index(_ORDER)
check("索引按开启行", sorted(index), [0, 2])
check("索引值就是扫描结果", index[2], items)

# ---------------------------------------------------------------------------
section("可见行：收起一段，嵌套状态不丢")
check("不折时行数不变", len(visible_lines(_ORDER, index, ())), len(_LINES))
rows = visible_lines(_ORDER, index, {2})
check("收起数组后隐藏其内部 3 行", [r.line for r in rows], [0, 1, 2, 6, 7])
check("收起行保留折叠柄", [(r.line, r.folded) for r in rows if r.folded], [(2, True)])
check("非开启行没有柄", [r.line for r in rows if r.node is not None], [0, 2])
check(
    "父节点收起时子节点一并隐藏",
    [r.line for r in visible_lines(_ORDER, index, {0})],
    [0],
)
check(
    "旧行号（已无节点）被忽略",
    [r.line for r in visible_lines(_ORDER, index, {9})],
    [r.line for r in visible_lines(_ORDER, index, ())],
)
check("无折叠时 DisplayRow 默认可折", DisplayRow(3).node, None)
check("无折叠时默认未收起", DisplayRow(3).folded, False)

# ---------------------------------------------------------------------------
section("折叠行：前缀 + … + 后缀 + 摘要")
spans = highlight_lines(_ORDER, "json")
collapsed = fold_row_spans(spans[2], spans[5], items, summary="2 项")
check(
    "收起行文本",
    text_of(collapsed),
    '  "items": [ … ], 2 项',
)
check("尾逗号留在后缀里", "], " in text_of(collapsed), True)
check(
    "省略号与摘要用注释色",
    {kind for text, kind in collapsed if "…" in text or "项" in text},
    {COMMENT},
)
check(
    "键名保留原有类别（JSON 键走正文色）",
    [kind for text, kind in collapsed if text.strip() == '"items"'],
    [""],
)
check(
    "括号与逗号仍是运算符色",
    [kind for text, kind in collapsed if text in ("[", "],")],
    ["op", "op"],
)
check(
    "空容器不写 0 项",
    text_of(
        fold_row_spans(
            highlight_lines('{\n  "a": [\n  ]\n}', "json")[1],
            (("  ]", "op"),),
            scan_folds('{\n  "a": [\n  ]\n}')[1],
        )
    ),
    '  "a": [ … ]',
)
check("省略号默认带两侧空格", ELLIPSIS, " … ")

one_line = scan_folds('{\n  "deep": {\n    "a": {\n      "b": 1\n    }\n  }\n}')
check("嵌套三层都能折", [n.depth for n in one_line], [0, 1, 2])
deep_row = fold_row_spans(
    highlight_lines('{\n  "deep": {\n    "a": {\n      "b": 1\n    }\n  }\n}', "json")[
        2
    ],
    highlight_lines('{\n  "deep": {\n    "a": {\n      "b": 1\n    }\n  }\n}', "json")[
        4
    ],
    one_line[2],
)
check("内层收起只吃自己那行", text_of(deep_row), '    "a": { … }')

# ---------------------------------------------------------------------------
section("折叠行：span 合并")
merged = fold_row_spans(
    (("{", "op"),), (("}", "op"),), FoldNode(0, 1, 0, 0, 0, OBJECT, 0)
)
check("相邻同色合并", [kind for _, kind in merged], ["op", COMMENT, "op"])
check("空片段被剔除", all(t for t, _ in merged), True)

# ---------------------------------------------------------------------------
print()
if _fails:
    print(f"FAILED {len(_fails)} / {_passed + len(_fails)}")
    for item in _fails:
        print(f"  - {item}")
    raise SystemExit(1)
print(f"全部 {_passed} 项通过")
