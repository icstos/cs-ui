"""键盘与语义契约审计：把「可键盘操作、可辅助技术理解」变成可执行的门禁。

为什么需要这个脚本
------------------
``scripts/audit_consistency.py`` 用 AST 守住视觉令牌；但交互层还有另一类漂移：

* 一个 ``Container(on_click=...)`` 能点，却进不了 Tab 顺序、也没有可访问名称；
* 同一组复合控件在 A 处按方向键移动、在 B 处只能 Tab 一格一格挪；
* 键位写成裸字符串 ``"ArrowDown"``，与 :class:`flet.KeyboardKey` 的 ``value``
  （``"Arrow Down"``）差一个空格，静默失效；
* 焦点环用 18% 主色，浅色底上对比度不到 1.4:1，过不了 WCAG 2.2 AA 的 1.4.11。

这些单点都不报错，也都不会被视觉截图抓到。本脚本以
:mod:`ui.core.a11y` 的 :data:`CONTRACT` 为唯一事实源，用 AST 检查实现是否与
承诺一致，并允许 Agent 直接查询/复算契约。

七条规则
--------
====================  ==========================================================
契约自检              ``validate_contract()`` 必须零违规（键冲突 / 未登记条款 / 修饰键序）
契约路径              契约里声明的 ``module`` 必须真实存在
覆盖缺口              含交互回调或键盘监听的组件模块必须登记进 CONTRACT（或写明豁免理由）
可访问名称            自绘可点控件须有 tooltip / semantics_label / label / data / 内嵌 Text
语义焦点              标为 ``adapted`` 的契约模块须落地 Semantics / KeyboardListener / 焦点环原语
键名规范              不用裸字符串与 ``e.key`` 比较，走 ``ft.KeyboardKey`` / ``normalize_key``
焦点环合规            ``tokens.focus_ring`` 满足 ≥2px、无模糊、实色主色（≥3:1 对比）
====================  ==========================================================

用法::

    python scripts/audit_a11y.py                     # 报告
    python scripts/audit_a11y.py --check             # 有违规退出码 1
    python scripts/audit_a11y.py --rule 可访问名称    # 只看一条规则
    python scripts/audit_a11y.py --doc menu          # 查单个组件契约
    python scripts/audit_a11y.py --list              # 列出全部契约（键 / 角色 / 状态）
    python scripts/audit_a11y.py --contract-json a11y.json  # 导出完整机器可读契约
    python scripts/audit_a11y.py --json violations.json     # 导出违规清单
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from ui.core.a11y import (  # noqa: E402
    CONTRACT,
    FOCUS_CONTRACT,
    bindings_for,
    contract_dict,
    get_contract,
    validate_contract,
)
from ui.core.tokens import focus_ring  # noqa: E402

# ---------------------------------------------------------------------------
# 豁免表：每条都写清理由，否则"白名单"会变成"别管它"
# 键是相对 src/ui 的路径；值是 {规则: 理由}
# ---------------------------------------------------------------------------
ALLOW: dict[str, dict[str, str]] = {
    # 透明遮罩只负责命中测试，不应对辅助技术暴露名称或焦点
    "core/float_layer.py": {"可访问名称": "全屏透明 barrier 仅用于点击外部关闭，不是可聚焦控件"},
    # 热力图是一整块 Canvas 手势区，单格名称由浮层 tooltip 动态绘制
    "display/heatmap.py": {"可访问名称": "单块 Canvas 手势区域，格子名称由悬浮 tooltip 动态提供"},
    # 文档站 / 应用外壳的交互按钮不是组件库对外的交互契约对象
    "core/doc.py": {"覆盖缺口": "独立窗口文档骨架，不是对外组件"},
    "core/i18n.py": {"覆盖缺口": "语言切换菜单，由 ft.PopupMenuButton 原生提供键盘导航"},
    "core/theme.py": {"覆盖缺口": "主题切换按钮，由 ft.IconButton 原生提供键盘导航"},
    "app.py": {"覆盖缺口": "示例应用入口，非组件库契约对象"},
    # 以下组件把控件树绘制拆到私有视图模块（纯逻辑 / 视图 / SPEC 三件套）；
    # 交互状态机与键盘/语义契约仍登记在公开组件模块的 CONTRACT 条目里。
    "layout/_advanced_tabs_view.py": {
        "覆盖缺口": "视图层：交互状态机与键盘/语义契约登记在 layout/advanced_tabs.py"
    },
    "feedback/_tour_view.py": {
        "覆盖缺口": "视图层：交互状态机与键盘/语义契约登记在 feedback/tour.py"
    },
    "input/_color_picker_view.py": {
        "覆盖缺口": "视图层：交互状态机与键盘/语义契约登记在 input/color_picker.py"
    },
    "input/_code_editor.py": {
        "覆盖缺口": "实现拆分：交互状态机与键盘/语义契约登记在 input/code.py（code 契约）"
    },
    "input/_code_view.py": {
        "覆盖缺口": "实现拆分：交互状态机与键盘/语义契约登记在 input/code.py（code 契约）"
    },
    # AI 应用容器属于应用层组合，设计原则与组件契约分开
    "ai/chat_container.py": {"覆盖缺口": "应用层对话容器，非交互组件契约"},
    "ai/tasks.py": {"覆盖缺口": "应用层任务列表，非交互组件契约"},
    "ai/tool.py": {"覆盖缺口": "应用层工具卡片，非交互组件契约"},
    "ai/questionnaire.py": {"覆盖缺口": "应用层问卷，非交互组件契约"},
    "ai/composer.py": {"覆盖缺口": "应用层输入编排，由 TextField 原生承接键盘"},
}

#: 自绘可点控件类名（它们不会自动进入 Tab 顺序，必须靠 Semantics/键盘原语补齐）
_CUSTOM_CLICKABLE = ("Container", "GestureDetector", "InkWell", "InkResponse")

#: 语义与键盘原语出现任意一个，即视为该模块已落地适配
_FOCUS_PRIMITIVES = (
    "Semantics", "KeyboardListener", "focusable", "semantic_button",
    "use_focus_visible", "on_key_down", "focus_ring", "focus_border",
)

#: 已知可访问名称的关键词（名称来源见 a11y.ComponentContract.name_source）
_NAME_KW = ("tooltip", "semantics_label", "label", "data", "text", "value")

_RULES = (
    "契约自检",
    "契约路径",
    "覆盖缺口",
    "可访问名称",
    "语义焦点",
    "键名规范",
    "焦点环合规",
)


@dataclass(frozen=True)
class Violation:
    rule: str
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}  [{self.rule}] {self.message}"


# ---------------------------------------------------------------------------
# AST 辅助
# ---------------------------------------------------------------------------
def _call_name(node: ast.Call) -> str:
    f = node.func
    if isinstance(f, ast.Attribute):
        return f.attr
    if isinstance(f, ast.Name):
        return f.id
    return ""


def _kwarg(node: ast.Call, name: str) -> ast.expr | None:
    for kw in node.keywords:
        if kw.arg == name:
            return kw.value
    return None


def _kw_names(node: ast.Call) -> set[str]:
    return {kw.arg for kw in node.keywords if kw.arg is not None}


def _calls(tree: ast.AST, names: Iterable[str]) -> list[ast.Call]:
    wanted = set(names)
    return [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _call_name(node) in wanted
    ]


def _has_text_child(node: ast.Call) -> bool:
    """``content`` 子树里有没有 ``Text(...)``（可见文字即名称来源，2.5.3）。"""
    content = _kwarg(node, "content")
    if content is None:
        return False
    return any(
        isinstance(sub, ast.Call) and _call_name(sub) == "Text"
        for sub in ast.walk(content)
    )


def _uses_dot_key(node: ast.expr) -> bool:
    """只认 ``e.key``（键盘事件），不误伤 ``item.key`` 这类业务字典键。"""
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "key"
        and isinstance(node.value, ast.Name)
        and node.value.id in ("e", "event", "ev")
    )


def _raw_key_strings(tree: ast.Module) -> list[tuple[int, str]]:
    """找 ``e.key == "ArrowDown"`` / ``e.key in {"Escape", ...}`` 这类裸字符串键比较。"""
    hits: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare):
            continue
        left = node.left
        ops = node.ops
        if not (_uses_dot_key(left) or any(_uses_dot_key(c) for c in node.comparators)):
            continue
        # 同一表达式里用了 normalize_key / KeyboardKey 就说明作者已归一
        segment = ast.unparse(node)
        if "normalize_key" in segment or "KeyboardKey" in segment:
            continue
        for op, comp in zip(ops, node.comparators):
            if not isinstance(op, (ast.Eq, ast.NotEq, ast.In, ast.NotIn)):
                continue
            candidates: list[ast.expr] = []
            if isinstance(comp, (ast.Set, ast.List, ast.Tuple)):
                candidates.extend(comp.elts)
            else:
                candidates.append(comp)
            for item in candidates:
                if (
                    isinstance(item, ast.Constant)
                    and isinstance(item.value, str)
                    and item.value.strip()
                ):
                    hits.append((getattr(item, "lineno", node.lineno), item.value))
    return hits


# ---------------------------------------------------------------------------
# 规则实现
# ---------------------------------------------------------------------------
def _statuses(rel: str) -> set[str]:
    """一个模块在契约表里声明的全部落地状态。"""
    return {spec.status for spec in CONTRACT.values() if spec.module == rel}


def _audit_module(
    path: Path, rel: str, allowed: dict[str, str], *, include_gaps: bool = False
) -> list[Violation]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return []

    out: list[Violation] = []
    statuses = _statuses(rel)
    # 契约标为 partial 的模块是**已登记、可复算的已知缺口**：不算门禁失败，
    # 但用 --gaps 可以单独列出，便于逐步收敛。
    strict_name = include_gaps or bool(statuses & {"adapted", "native"})

    def add(rule: str, node: ast.AST | int, message: str) -> None:
        if rule in allowed:
            return
        line = node if isinstance(node, int) else getattr(node, "lineno", 0)
        out.append(Violation(rule, rel, line, message))

    clickables = [
        c for c in _calls(tree, _CUSTOM_CLICKABLE)
        if {"on_click", "on_tap"} & _kw_names(c)
    ]
    primitives = {c for c in _calls(tree, _FOCUS_PRIMITIVES)}
    has_semantics_api = any(
        isinstance(n, ast.Attribute) and n.attr in _FOCUS_PRIMITIVES
        or isinstance(n, ast.Name) and n.id in _FOCUS_PRIMITIVES
        for n in ast.walk(tree)
    )
    has_key_handler = bool(_calls(tree, ("KeyboardListener",))) or any(
        kw.arg == "on_key_down" for c in ast.walk(tree)
        if isinstance(c, ast.Call) for kw in c.keywords
    )

    # -- 覆盖缺口：有交互回调或键盘监听，却不在契约表里 ----------------------
    covered = {spec.module for spec in CONTRACT.values()}
    if rel not in covered and (clickables or has_key_handler):
        add(
            "覆盖缺口",
            1,
            "含自绘交互/键盘处理但未见 CONTRACT 登记；"
            "请在 ui.core.a11y.CONTRACT 补一行，或在 ALLOW 写明豁免理由",
        )

    # -- 可访问名称（4.1.2 / 2.5.3） --------------------------------------
    if strict_name:
        for call in clickables:
            if not (_kw_names(call) & set(_NAME_KW)) and not _has_text_child(call):
                add(
                    "可访问名称",
                    call,
                    f"{_call_name(call)}(on_click=...) 无 tooltip / semantics_label / "
                    "label / data / 内嵌 Text，读屏软件无法报出名称",
                )

    # -- 语义焦点（2.1.1 / 2.4.7）：adapted 模块必须真落地适配 --------------
    adapted = any(
        spec.module == rel and spec.status == "adapted"
        for spec in CONTRACT.values()
    )
    if adapted and clickables and not (primitives or has_semantics_api):
        add(
            "语义焦点",
            1,
            "契约标为 adapted 但模块内不见 Semantics / KeyboardListener / "
            "focus_ring / focusable 等焦点或语义原语",
        )

    # -- 键名规范：不拿裸字符串与 e.key 比较 ------------------------------
    for line, raw in _raw_key_strings(tree):
        add(
            "键名规范",
            line,
            f'直接比较 e.key 与裸字符串 "{raw}"；'
            "请用 ft.KeyboardKey 枚举或 ui.core.a11y.normalize_key",
        )
    return out


def _focus_ring_violations() -> list[Violation]:
    """焦点环令牌的量化检查（1.4.11 / 2.4.7）。"""
    ring = focus_ring()
    min_w = float(FOCUS_CONTRACT["min_indicator_width"])
    out: list[Violation] = []
    if float(ring.spread_radius) < min_w:
        out.append(
            Violation(
                "焦点环合规", "src/ui/core/tokens.py", 639,
                f"focus_ring().spread_radius={ring.spread_radius} < {min_w}",
            )
        )
    if float(ring.blur_radius or 0) > 0:
        out.append(
            Violation(
                "焦点环合规", "src/ui/core/tokens.py", 639,
                f"focus_ring().blur_radius={ring.blur_radius}，"
                "焦点环应为实心外扩而非模糊光晕",
            )
        )
    color = str(ring.color)
    # M3 角色色在明暗两套色板下与 surface 的对比度约 5.0:1（见 _a11y_logic.py），
    # 一旦透明度 < 1.0 就会跌破 1.4.11 的 3:1 底线。
    if not color.endswith(",1.0"):
        out.append(
            Violation(
                "焦点环合规", "src/ui/core/tokens.py", 639,
                f"focus_ring().color={color!r} 带透明度，"
                "实色 PRIMARY 才能保证跨明暗与全部主色 ≥3:1（1.4.11）",
            )
        )
    return out


def audit(
    *, rules: Iterable[str] | None = None, include_gaps: bool = False
) -> list[Violation]:
    """扫描 ``src/ui`` 与契约自身，返回违规清单。

    ``include_gaps=True`` 时把 ``status="partial"`` 模块的已知缺口也纳入报告，
    供 Agent 复算当前还有哪些组件等待补齐（默认门禁不因已知缺口失败）。
    """
    wanted = set(rules) if rules else set(_RULES)
    found: list[Violation] = []

    if "契约自检" in wanted:
        for msg in validate_contract():
            found.append(Violation("契约自检", "src/ui/core/a11y.py", 0, msg))
    if "契约路径" in wanted:
        for key, spec in CONTRACT.items():
            if not (SRC / "ui" / spec.module).exists():
                found.append(
                    Violation("契约路径", f"src/ui/{spec.module}", 0,
                              f"契约[{key}] 指向的模块不存在")
                )
    if "焦点环合规" in wanted:
        found.extend(_focus_ring_violations())

    for path in sorted(SRC.joinpath("ui").rglob("*.py")):
        rel = path.relative_to(SRC / "ui").as_posix()
        allowed = ALLOW.get(rel, {})
        found.extend(
            v for v in _audit_module(path, rel, allowed, include_gaps=include_gaps)
            if v.rule in wanted
        )

    return sorted(found, key=lambda v: (v.path, v.line, v.rule))


def report(violations: list[Violation]) -> str:
    lines: list[str] = []
    by_rule: dict[str, list[Violation]] = {r: [] for r in _RULES}
    for v in violations:
        by_rule.setdefault(v.rule, []).append(v)
    for rule in _RULES:
        items = by_rule.get(rule) or []
        if not items:
            continue
        lines.append(f"\n── {rule}（{len(items)}）")
        for v in items[:14]:
            lines.append(f"   {v}")
        if len(items) > 14:
            lines.append(f"   … 另有 {len(items) - 14} 处")
    total = len(violations)
    head = f"键盘与语义契约审计：{total} 处违规" if total else "键盘与语义契约审计：全部通过 ✓"
    return "\n".join([head, *lines])


def _doc_text(key: str) -> str:
    spec = get_contract(key)
    if spec is None:
        return f"未找到契约：{key}（用 --list 查看全部）"
    lines = [
        f"{spec.key}  [{spec.status}]  role={spec.role}  pattern={spec.pattern}",
        f"模块：src/ui/{spec.module}",
        f"焦点：mode={spec.focus.mode} orientation={spec.focus.orientation} "
        f"initial={spec.focus.initial} loop={spec.focus.loop} restore={spec.focus.restore}",
        f"名称来源：{spec.name_source}    状态：{', '.join(spec.states) or '—'}",
        f"WCAG AA：{', '.join(spec.wcag)}",
        "键位：",
    ]
    for b in spec.keys:
        lines.append(f"  {b.chord:<28} {b.action:<20} [{b.source}]")
    partial = [b.chord for b in bindings_for(key, source="custom")]
    if partial:
        lines.append(f"自定义键位：{', '.join(partial)}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="审计键盘与语义契约")
    parser.add_argument("--check", action="store_true", help="有违规时以退出码 1 结束")
    parser.add_argument("--rule", action="append", choices=_RULES, help="只检查指定规则")
    parser.add_argument("--json", type=Path, help="把违规清单写成 JSON")
    parser.add_argument("--contract-json", type=Path, help="导出完整机器可读契约")
    parser.add_argument("--doc", metavar="KEY", help="打印单个组件的契约")
    parser.add_argument("--list", action="store_true", help="列出全部契约键")
    parser.add_argument("--gaps", action="store_true", help="同时列出 partial 组件的已知语义缺口")
    args = parser.parse_args(argv)

    if args.doc:
        print(_doc_text(args.doc))
        return 0
    if args.list:
        for key, spec in CONTRACT.items():
            print(f"{key:<20} {spec.status:<9} {spec.role:<14} {spec.focus.mode:<7} src/ui/{spec.module}")
        return 0
    if args.contract_json:
        args.contract_json.write_text(
            json.dumps(contract_dict(), ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        print(f"已写入 {args.contract_json}（{len(CONTRACT)} 个契约）")
        return 0

    violations = audit(rules=args.rule, include_gaps=args.gaps)
    print(report(violations))
    if not args.gaps:
        gaps = [v for v in audit(rules=["可访问名称"], include_gaps=True) if v not in violations]
        if gaps:
            print(f"\n（另有 {len(gaps)} 处 partial 组件的已知缺口，用 --gaps 查看）")
    if args.json:
        args.json.write_text(
            json.dumps([asdict(v) for v in violations], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"\n已写入 {args.json}")
    return 1 if (args.check and violations) else 0


if __name__ == "__main__":
    raise SystemExit(main())
