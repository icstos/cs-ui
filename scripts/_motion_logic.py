"""动效令牌与编排契约测试（不需要窗口）。

把 :mod:`ui.core.motion` 的隐含契约钉成断言：

1. **三层同源** —— 编排表 ``MOTION`` 的每一行都取自 ``DURATION[...]`` 与
   ``EASING[...]``，``duration_ms`` / ``curve`` / ``animation`` / ``style``
   四处取值一致，改刻度一处即可全局生效；
2. **编排关系符合直觉** —— state 固定 150ms ease-out（对标 Geist）；
   exit 严格快于 enter 且用加速曲线；slide 最慢且用标准曲线；全部 <= 500ms；
3. **零分配与兜底** —— 同一角色返回同一个缓存实例；自定义时长按组合缓存；
   未知角色静默退回 state；``motion_table()`` 纯 JSON 可序列化；
4. **减弱动效** —— 开启后 animate / animate_style / duration_of 一律归零，
   关闭后恢复原实例；
5. **门面一致** —— ``motion.__all__`` ↔ ``ui.core`` 门面 ↔ ``_registry``；
   导入 motion 不拖进 i18n / logger / theme；
6. **采纳率与无裸值** —— 组件里不再出现 ``ft.Animation(...)`` /
   ``ft.AnimationStyle(...)`` / ``ft.AnimationCurve``，``animate*`` 字段不接
   数值字面量，六个编排角色全部有真实组件在用。

用法::

    python scripts/_motion_logic.py
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

import flet as ft  # noqa: E402

import ui.core as core  # noqa: E402
from ui import _registry as registry  # noqa: E402
from ui.core import motion  # noqa: E402
from ui.core import tokens  # noqa: E402

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: got={got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def check_true(name: str, ok: bool, detail: str = "") -> None:
    global _passed
    if ok:
        _passed += 1
        print(f"PASS  {name}{('  ' + detail) if detail else ''}")
    else:
        _fails.append(f"{name}{('  ' + detail) if detail else ''}")
        print(f"FAIL  {name}{('  ' + detail) if detail else ''}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


# ---------------------------------------------------------------------------
section("时长刻度：DURATION 唯一事实源")
check("DURATION 键与顺序", tuple(tokens.DURATION), ("instant", "fast", "normal", "slow"))
check("DURATION 取值", list(tokens.DURATION.values()), [0, 150, 200, 320])
check("fast 对齐 Geist hover 150ms / M3 short3", tokens.DURATION["fast"], 150)
check("normal 对齐 M3 short4 200ms", tokens.DURATION["normal"], 200)
check_true("slow 位于 M3 medium 档 (300..350)", 300 <= tokens.DURATION["slow"] <= 350,
           str(tokens.DURATION["slow"]))
check_true("全部时长 <= 500ms（超过就不跟手）", max(tokens.DURATION.values()) <= 500)

# ---------------------------------------------------------------------------
section("缓动刻度：EASING")
check("EASING 键", tuple(motion.EASING),
      ("emphasized", "ease_out", "ease_in", "standard", "linear"))
check_true("EASING 全部是 ft.AnimationCurve",
           all(isinstance(v, ft.AnimationCurve) for v in motion.EASING.values()))
check("ease_out 就是 Flet 的 EASE_OUT（Geist ease-out）",
      motion.EASING["ease_out"], ft.AnimationCurve.EASE_OUT)
check("ease_in 就是 Flet 的 EASE_IN（退场加速）",
      motion.EASING["ease_in"], ft.AnimationCurve.EASE_IN)
check("emphasized 就是 Flet 的强调曲线",
      motion.EASING["emphasized"], ft.AnimationCurve.EASE_IN_OUT_CUBIC_EMPHASIZED)
check("standard 就是 Flet 的 fastOutSlowIn",
      motion.EASING["standard"], ft.AnimationCurve.FAST_OUT_SLOWIN)
check("linear 就是 LINEAR", motion.EASING["linear"], ft.AnimationCurve.LINEAR)
check_true("五条缓动互不重复（每个名字都指向不同曲线）",
           len(set(motion.EASING.values())) == len(motion.EASING))

# ---------------------------------------------------------------------------
section("编排表：MOTION")
check("角色顺序", motion.MOTION_ROLES, ("state", "enter", "exit", "expand", "move", "slide"))
check("MOTION 键与 MOTION_ROLES 一致", tuple(motion.MOTION), motion.MOTION_ROLES)
check("默认角色", motion.DEFAULT_ROLE, "state")

for role, spec in motion.MOTION.items():
    check(f"{role}: MotionSpec.role == 键", spec.role, role)
    check_true(f"{role}: duration_token 在 DURATION 中", spec.duration_token in tokens.DURATION)
    check_true(f"{role}: easing_token 在 EASING 中", spec.easing_token in motion.EASING)
    check(f"{role}: duration_ms 取自 DURATION[{spec.duration_token!r}]",
          spec.duration_ms, tokens.DURATION[spec.duration_token])
    check(f"{role}: curve 取自 EASING[{spec.easing_token!r}]",
          spec.curve, motion.EASING[spec.easing_token])
    check(f"{role}: animation.duration == duration_ms", spec.animation.duration, spec.duration_ms)
    check(f"{role}: animation.curve == curve", spec.animation.curve, spec.curve)
    check(f"{role}: style.duration == duration_ms", spec.style.duration, spec.duration_ms)
    check(f"{role}: style.curve == curve", spec.style.curve, spec.curve)
    check_true(f"{role}: 时长落在 DURATION 值域内",
               spec.duration_ms in tokens.DURATION.values())
    check_true(f"{role}: 0 < 时长 <= 500", 0 < spec.duration_ms <= 500, str(spec.duration_ms))
    check_true(f"{role}: 有中文模式与用途说明", bool(spec.pattern) and len(spec.usage) >= 12)

check("state：150ms ease-out（Geist hover）",
      (motion.MOTION["state"].duration_ms, motion.MOTION["state"].curve),
      (150, ft.AnimationCurve.EASE_OUT))
check("enter：200ms ease-out",
      (motion.MOTION["enter"].duration_ms, motion.MOTION["enter"].curve),
      (200, ft.AnimationCurve.EASE_OUT))
check("exit：150ms ease-in",
      (motion.MOTION["exit"].duration_ms, motion.MOTION["exit"].curve),
      (150, ft.AnimationCurve.EASE_IN))
check_true("exit 严格快于 enter（退场不拖泥带水）",
           motion.MOTION["exit"].duration_ms < motion.MOTION["enter"].duration_ms,
           f"{motion.MOTION['exit'].duration_ms} < {motion.MOTION['enter'].duration_ms}")
check("expand：200ms ease-out",
      (motion.MOTION["expand"].duration_ms, motion.MOTION["expand"].curve),
      (200, ft.AnimationCurve.EASE_OUT))
check("move：200ms emphasized",
      (motion.MOTION["move"].duration_ms, motion.MOTION["move"].curve),
      (200, ft.AnimationCurve.EASE_IN_OUT_CUBIC_EMPHASIZED))
check("slide：320ms standard",
      (motion.MOTION["slide"].duration_ms, motion.MOTION["slide"].curve),
      (320, ft.AnimationCurve.FAST_OUT_SLOWIN))
check_true("slide 是最慢的一档（大面积移动才用）",
           motion.MOTION["slide"].duration_ms == max(s.duration_ms for s in motion.MOTION.values()))

# ---------------------------------------------------------------------------
section("函数契约：缓存、兜底、JSON 视图")
check("motion_spec() 默认 state", motion.motion_spec(), motion.MOTION["state"])
check("motion_spec 未知角色退回 state", motion.motion_spec("nope"), motion.MOTION["state"])
check("animate() 默认 state", motion.animate(), motion.MOTION["state"].animation)
check_true("animate 返回共享实例（零分配）",
           motion.animate("state") is motion.animate("state"))
check_true("animate_style 返回共享实例",
           motion.animate_style("expand") is motion.animate_style("expand"))
check("animate 未知角色退回 state", motion.animate("nope"), motion.animate("state"))
check("animate_style 未知角色退回 state", motion.animate_style("nope"), motion.animate_style("state"))
check("duration_of 默认 state", motion.duration_of(), 150)
check("duration_of 未知角色退回 state", motion.duration_of("nope"), 150)
check("curve_of 未知角色退回 state", motion.curve_of("nope"), motion.EASING["ease_out"])
check("duration_of('exit')", motion.duration_of("exit"), 150)
check("curve_of('move')", motion.curve_of("move"), motion.EASING["emphasized"])

check("animate 自定义时长 equals spec 时复用规格实例",
      motion.animate("state", duration=150), motion.MOTION["state"].animation)
check_true("animate 自定义时长 equals spec 时是同一对象",
           motion.animate("state", duration=150) is motion.MOTION["state"].animation)
custom = motion.animate("slide", duration=420)
check("自定义时长的 duration", custom.duration, 420)
check("自定义时长沿用角色曲线", custom.curve, motion.MOTION["slide"].curve)
check_true("自定义时长按 (角色, 时长) 缓存",
           motion.animate("slide", duration=420) is custom)
check_true("不同时长不串用同一实例", motion.animate("slide", duration=421) is not custom)
check("自定义时长负数夹到 0", motion.animate("state", duration=-50).duration, 0)
check("animate_style 自定义时长", motion.animate_style("slide", duration=420).duration, 420)
check_true("animate_style 自定义时长按组合缓存",
           motion.animate_style("slide", duration=420) is motion.animate_style("slide", duration=420))
check("animate_style 自定义时长沿用曲线",
      motion.animate_style("expand", duration=250).curve, motion.MOTION["expand"].curve)

rows = motion.motion_table()
check("motion_table 行数", len(rows), len(motion.MOTION))
check("motion_table 顺序", tuple(row["role"] for row in rows), motion.MOTION_ROLES)
check_true("motion_table 可 json.dumps（AI 可复算）",
           isinstance(json.dumps(rows, ensure_ascii=False), str))
for row, spec in zip(rows, motion.MOTION.values()):
    check(f"motion_table[{row['role']}] == spec.to_dict()", row, spec.to_dict())
    check_true(f"{row['role']}: 行内字段类型都是 str / int",
               all(isinstance(v, (str, int)) for v in row.values()))
check("to_dict 的 curve 枚举值", rows[0]["curve"], ft.AnimationCurve.EASE_OUT.value)
check_true("MotionSpec.__repr__ 紧凑可读",
           repr(motion.MOTION["state"]) == "MotionSpec('state', 150ms, EASE_OUT)",
           repr(motion.MOTION["state"]))

# ---------------------------------------------------------------------------
section("减弱动效：set_reduced_motion / reduced_motion")
check("默认不开启", motion.reduced_motion(), False)
try:
    motion.set_reduced_motion(True)
    check("开启后 reduced_motion() 为 True", motion.reduced_motion(), True)
    check("animate().duration 归零", motion.animate("enter").duration, 0)
    check("animate(自定义时长) 也归零", motion.animate("slide", duration=420).duration, 0)
    check("animate_style().duration 归零", motion.animate_style("expand").duration, 0)
    check("duration_of() 归零", motion.duration_of("move"), 0)
    check("curve_of 仍返回角色曲线（时长 0 时无视觉差异）",
          motion.curve_of("state"), ft.AnimationCurve.EASE_OUT)
finally:
    motion.set_reduced_motion(False)
check("关闭后恢复编排表实例", motion.animate("enter"), motion.MOTION["enter"].animation)
check_true("关闭后恢复共享实例", motion.animate("enter") is motion.MOTION["enter"].animation)
check("关闭后 duration_of 恢复", motion.duration_of("enter"), 200)

# ---------------------------------------------------------------------------
section("单一事实源：motion.__all__ ↔ ui.core 门面 ↔ _registry")
for name in motion.__all__:
    check_true(f"motion.{name} 存在于模块", hasattr(motion, name))
    check_true(f"ui.core.{name} 可取到", hasattr(core, name))
    check_true(f"ui.core._ORIGIN[{name!r}] 指向 .motion",
               core._ORIGIN.get(name) == ".motion", f"got={core._ORIGIN.get(name)!r}")
    check_true(f"ui.{name} 已登记到 _registry → ui.core",
               registry.COMPONENT_MODULES.get(name) == "ui.core")
asserted = {n for n, origin in core._ORIGIN.items() if origin == ".motion"}
check("ui.core 的 motion 登记数 == motion.__all__ 数", len(asserted), len(motion.__all__))
check("无遗漏登记", sorted(asserted - set(motion.__all__)), [])
check("无多余登记", sorted(set(motion.__all__) - asserted), [])

probe = subprocess.run(
    [
        sys.executable,
        "-c",
        f"import sys; sys.path.insert(0, r'{SRC}');"
        "import ui.core.motion;"
        "heavy = [m for m in ('ui.core.i18n', 'ui.core.logger', 'ui.core.theme')"
        " if m in sys.modules];"
        "print(','.join(heavy) or '-')",
    ],
    capture_output=True,
    text=True,
    timeout=120,
)
check("导入 ui.core.motion 的附带模块", (probe.stdout or "").strip(), "-")
check_true("探针子进程正常退出", probe.returncode == 0, probe.stderr.strip()[:200])

# ---------------------------------------------------------------------------
section("采纳率审计（AST）：组件不写裸动画，六个角色都有真实调用")

MOTION_FILE = (SRC / "ui" / "core" / "motion.py").resolve()
COMPONENT_PACKAGES = {"ai", "chart", "display", "feedback", "input", "layout", "navigation"}
MOTION_FUNCS = {"animate", "animate_style", "duration_of", "curve_of", "motion_spec"}

raw_anim_calls: list[str] = []
raw_curve_refs: list[str] = []
raw_animate_kwargs: list[str] = []
raw_animation_durations: list[str] = []
raw_duration_imports: list[str] = []
roles_used: dict[str, set[str]] = {name: set() for name in MOTION_FUNCS}
call_count = 0

for path in sorted((SRC / "ui").rglob("*.py")):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    rel = path.relative_to(SRC).as_posix()
    if path.resolve() == MOTION_FILE:
        continue
    is_component = rel.split("/")[1] in COMPONENT_PACKAGES
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "ui.core.tokens":
            if any(alias.name == "DURATION" for alias in node.names):
                # Carousel 的 duration 参数默认值取自 DURATION["slow"]，是公开契约
                if rel != "ui/display/carousel.py":
                    raw_duration_imports.append(f"{rel}:{node.lineno} 仍从 tokens 导入 DURATION")
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "ft" and node.attr == "AnimationCurve":
                raw_curve_refs.append(f"{rel}:{node.lineno}")
            if node.value.id == "ft" and node.attr in ("Animation", "AnimationStyle"):
                raw_curve_refs.append(f"{rel}:{node.lineno} 直接引用 ft.{node.attr}")
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                if func.value.id == "ft" and func.attr in ("Animation", "AnimationStyle"):
                    raw_anim_calls.append(f"{rel}:{node.lineno} ft.{func.attr}(...)")
            if isinstance(func, ast.Name) and func.id in MOTION_FUNCS and is_component:
                call_count += 1
                first = node.args[0] if node.args else None
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    roles_used[func.id].add(first.value)
                else:
                    roles_used[func.id].add("<dynamic>")
            for kw in node.keywords:
                if kw.arg is None:
                    continue
                if kw.arg == "animate" or kw.arg.startswith("animate_"):
                    # 允许：animate(...) 调用、已命名的 Animation 变量（如 enter_anim）、
                    # 传布尔参数的方法（如 Carousel 的 animate=animate）。
                    if isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, (int, float)):
                        raw_animate_kwargs.append(f"{rel}:{node.lineno} {kw.arg}=数值字面量")
                if kw.arg == "animation_duration":
                    if isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, (int, float)):
                        raw_animation_durations.append(f"{rel}:{node.lineno} animation_duration=数值")
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (isinstance(target, ast.Attribute) and target.attr == "animation_duration"
                        and isinstance(node.value, ast.Constant)
                        and isinstance(node.value.value, (int, float))):
                    raw_animation_durations.append(f"{rel}:{node.lineno} animation_duration=数值")

check("组件里没有裸 ft.Animation / ft.AnimationStyle 构造", raw_anim_calls, [])
check("组件里没有裸 ft.AnimationCurve 引用", raw_curve_refs, [])
check("animate* 字段不接数值字面量", raw_animate_kwargs, [])
check("animation_duration 不写数值字面量", raw_animation_durations, [])
check("除 Carousel 默认值外无组件直接导入 DURATION", raw_duration_imports, [])
check_true("组件调用 motion 函数次数 >= 20", call_count >= 20, str(call_count))

used_roles = set().union(*roles_used.values())
check("六个编排角色全部有组件在用", sorted(used_roles - {"<dynamic>"}),
      sorted(motion.MOTION_ROLES))
check_true("state 覆盖最广（悬停/开关/菜单/按钮/代码块/评分/漫游点）",
           "state" in roles_used["animate"] or "state" in roles_used["duration_of"])
check_true("animate 至少覆盖 state / enter / exit / move / slide",
           {"state", "enter", "exit", "move", "slide"} <= roles_used["animate"],
           str(sorted(roles_used["animate"])))
check_true("animate_style 覆盖 expand", "expand" in roles_used["animate_style"],
           str(sorted(roles_used["animate_style"])))
check_true("duration_of / curve_of 覆盖 move（程序化滚动）",
           "move" in roles_used["duration_of"] and "move" in roles_used["curve_of"])

# ---------------------------------------------------------------------------
section("规范文档与 AI 指引可查")
doc_path = ROOT / "docs" / "motion-guidelines.md"
check_true("docs/motion-guidelines.md 存在", doc_path.exists())
if doc_path.exists():
    doc_text = doc_path.read_text(encoding="utf-8")
    for keyword in ("Material Design 3", "Geist", "150ms", "state", "enter", "exit",
                    "expand", "move", "slide", "set_reduced_motion", "motion_table"):
        check_true(f"规范文档包含 {keyword}", keyword in doc_text)

from ui_mcp import aliases as mcp_aliases  # noqa: E402
from ui_mcp import guidelines as mcp_guidelines  # noqa: E402

motion_guide = mcp_guidelines.get("motion")
check("ui-mcp 经验条款有 motion 主题", motion_guide.get("topic"), "motion")
motion_body = str(motion_guide.get("body", ""))
for keyword in ("animate(", "animate_style(", "state", "enter", "exit", "expand",
                "move", "slide", "set_reduced_motion", "_motion_logic.py"):
    check_true(f"motion 条款包含 {keyword}", keyword in motion_body)
check("中文别名：animate → 动效", "动效" in mcp_aliases.ALIASES.get("animate", []), True)
check("中文别名：animate_style 可查", "animate_style" in mcp_aliases.ALIASES, True)
check("中文别名：motion_table 可查", "动效表" in mcp_aliases.ALIASES.get("motion_table", []), True)
check_true("令牌条款指向 motion 条款", "get_guidelines(\"motion\")" in mcp_guidelines.get("tokens")["body"])

# ---------------------------------------------------------------------------
print(f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
      f"  (passed={_passed})")
for failure in _fails:
    print("  FAIL", failure)
sys.exit(1 if _fails else 0)