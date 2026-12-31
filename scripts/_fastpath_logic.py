"""控件构造快路径（ui.core.fastpath）契约测试 —— 快，但必须**先等价**。

守住四件事：

1. **等价**：``fast_control(ft.X, ...)`` 与 ``ft.X(...)`` 逐字段相等 —— ``_values``
   稀疏表、结构字段、``_internals``、序列化载荷（去掉自增 ``_i``）全部一致。
2. **边界**：未知字段抛与原构造相同的 ``TypeError``；子类 / 非准入类 / 带副作用
   的类退回正常构造；结构字段（``controls``）每次都是新列表，不共享。
3. **可查可复算**：``explain()`` 的快照字段齐全，快 / 慢计数随调用变化，
   ``reset()`` 后重新自检。
4. **真的在用**：Tree / Menu / Heatmap / Calendar 的渲染确实走快路径（``slow`` 不涨）
   —— 谁把热组件改回 ``ft.Container(...)``，这里会红。

另外守一条导入纯净度：``import ui.core.session`` 不得拉起 ``flet.controls.base_page``
（flet 的 ``ft.Page`` 是懒属性，求值一次就要 ~45ms）；``import ui.core.tokens`` 不得
提前解算语义色表；``import ui.core.spec`` 不得拉起文档渲染器 ``ui.core.doc``。

用法::

    python scripts/_fastpath_logic.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import flet as ft  # noqa: E402
from flet.controls.base_control import BaseControl  # noqa: E402
from flet.messaging import protocol  # noqa: E402

from ui.core import fastpath  # noqa: E402
from ui.core import _flet_compat  # noqa: E402
from ui.core.fastpath import explain, fast_control, fast_value  # noqa: E402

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


def check_true(name: str, condition: bool, detail: str = "") -> None:
    check(name + (f" ({detail})" if detail else ""), bool(condition), True)


def section(title: str) -> None:
    print(f"\n== {title} ==")


def payload(control: ft.Control) -> dict[str, object]:
    """flet 真正发给 Flutter 的那份载荷（去掉自增的 ``_i``）。"""
    encode = protocol.configure_encode_object_for_msgpack(BaseControl)
    data: dict[str, object] = encode(control)
    data.pop("_i", None)
    return data


# ---------------------------------------------------------------------------
section("探测与自检")
# ---------------------------------------------------------------------------
fastpath.reset()
ok, reason = _flet_compat.fast_build_supported()
check("flet 结构探测可用", ok, True)
check("探测无失败原因", reason, "")
check("probe() 与探测一致", fastpath.probe(), True)

box = fast_control(ft.Container, width=8, height=8, border_radius=3)
plain = ft.Container(width=8, height=8, border_radius=3)
check("Container 稀疏表相等", box._values, plain._values)
check("Container 读回字段", (box.width, box.height, box.border_radius), (8, 8, 3))
check("Container 序列化载荷相等", payload(box), payload(plain))
check("Container 控件 id 唯一", box._i != plain._i, True)
check("Container init() 照常执行（skip_properties）", box._internals, plain._internals)
check("控件可哈希（__hash__ 已补回）", isinstance(hash(box), int), True)

text = fast_control(ft.Text, value="hi", size=14, expand=True, no_wrap=True)
check("Text 稀疏表相等", text._values, ft.Text("hi", size=14, expand=True, no_wrap=True)._values)
check("Text 序列化载荷相等", payload(text), payload(ft.Text("hi", size=14, expand=True, no_wrap=True)))

row_a = fast_control(ft.Row, spacing=4, controls=[], tight=True)
row_b = fast_control(ft.Row, spacing=4, controls=[], tight=True)
check("Row 稀疏表相等", row_a._values, ft.Row(spacing=4, controls=[], tight=True)._values)
check("Row init() 照常执行（host_expanded）", row_a._internals, {"host_expanded": True})
check_true("Row 未传 controls 时每次新建列表", row_a.controls is not row_b.controls)
check("Row 传了 controls 就用传入的那份", (lambda c: fast_control(ft.Row, controls=c).controls is c)([]), True)

icon = fast_control(ft.Icon, icon=ft.Icons.ADD, size=16)
check("必填字段的控件（Icon）也能走快路径", icon._values, ft.Icon(ft.Icons.ADD, size=16)._values)

pad = fast_value(ft.Padding, left=4, right=8)
check("值对象 Padding 相等", pad._values, ft.Padding(left=4, right=8)._values)
check("值对象读回字段", (pad.left, pad.right), (4, 8))
style = fast_value(ft.TextStyle, size=12, weight=ft.FontWeight.W_600)
check("值对象 TextStyle 相等", style._values, ft.TextStyle(size=12, weight=ft.FontWeight.W_600)._values)

snap = explain()
check("explain 已自检 Container/Text/Row/Icon", {"Container", "Text", "Row", "Icon"} <= set(snap["verified"]), True)
check("explain 记录快路径调用", snap["calls"]["fast"] > 0, True)
check("explain 无拒绝项", snap["rejected"], {})
check("explain 可 JSON 化", sorted(snap), ["calls", "eligible", "enabled", "reason", "rejected", "verified"])


# ---------------------------------------------------------------------------
section("边界与回退")
# ---------------------------------------------------------------------------
try:
    fast_control(ft.Container, not_a_field=1)
    bad_field = "no error"
except TypeError as exc:
    bad_field = "TypeError" if "not_a_field" in str(exc) else str(exc)
check("未知字段抛 TypeError（信息点名该字段）", bad_field, "TypeError")

import ui  # noqa: E402

before = explain()["calls"]["slow"]
sub = fast_control(ui.Container, padding=8)
after = explain()["calls"]
check("子类不走快路径（退回正常构造）", type(sub) is ui.Container, True)
check("子类调用计入 slow", after["slow"] == before + 1, True)

before_slow = explain()["calls"]["slow"]
page_like = fast_control(ft.Divider, height=1)
check("普通控件仍走快路径", explain()["calls"]["slow"], before_slow)

# 构造失败（缺必填字段）与正常构造同错
try:
    fast_control(ft.Icon)
    missing = "no error"
except TypeError:
    missing = "TypeError"
check("缺必填字段抛 TypeError（与正常构造一致）", missing, "TypeError")

fastpath.reset()
check("reset() 清空计数", explain()["calls"], {"fast": 0, "slow": 0})
check("reset() 清空自检记录", explain()["verified"], [])
again = fast_control(ft.Container, width=1)
check("reset() 后重新自检并通过", "Container" in explain()["verified"], True)
check("reset() 后仍等价", again._values, ft.Container(width=1)._values)

# 兼容层缺少探测能力（例如应用运行期间更新了 cs-ui，内存里还是旧版 _flet_compat）：
# 必须判为不可用并回退正常构造，而不是抛 AttributeError 拖垮热组件。
_saved_probe = _flet_compat.fast_build_supported
try:
    delattr(_flet_compat, "fast_build_supported")
    fastpath.reset()
    degraded = fastpath.probe()
    degraded_reason = explain()["reason"]
    degraded_box = fast_control(ft.Container, width=1)
    degraded_calls = explain()["calls"]
finally:
    setattr(_flet_compat, "fast_build_supported", _saved_probe)
    fastpath.reset()
check("探测能力缺失时回退正常构造而不抛 AttributeError", degraded, False)
check_true("回退原因说明缺少 fast_build_supported", "fast_build_supported" in degraded_reason, degraded_reason)
check("回退后构造结果仍然正确", degraded_box.width, 1)
check("回退后计入 slow", degraded_calls["slow"], 1)


# ---------------------------------------------------------------------------
section("热组件确实走快路径")
# ---------------------------------------------------------------------------
from _harness import build  # noqa: E402

fastpath.reset()
build(lambda: fast_control(ft.Container, width=1))  # 预热自检，不计入下面

from ui.display.calendar import Calendar  # noqa: E402
from ui.display.heatmap import Heatmap, HeatmapItem  # noqa: E402
from ui.display.tree import Tree, TreeNode  # noqa: E402
from ui.navigation.menu import Menu, MenuGroup, MenuItem  # noqa: E402

fastpath.reset()
build(lambda: Tree(data=[TreeNode(f"n{i}", children=[TreeNode(f"c{i}")]) for i in range(20)], default_expand_all=True))
tree_calls = explain()["calls"]
check_true("Tree 行控件走快路径（fast 大量增长）", tree_calls["fast"] >= 40, f"fast={tree_calls['fast']}")
check_true("Tree 渲染无慢路径回退（仅自检那一次）", tree_calls["slow"] <= 2, f"slow={tree_calls['slow']}")

fastpath.reset()
build(
    lambda: Menu(
        items=[MenuGroup("g", [MenuItem(f"k{i}", f"项 {i}", children=[MenuItem(f"k{i}-c", "子")]) for i in range(10)])],
        selected_key="k0-c",
    )
)
menu_calls = explain()["calls"]
check_true("Menu 行走快路径", menu_calls["fast"] >= 30, f"fast={menu_calls['fast']}")
check_true("Menu 渲染无慢路径回退", menu_calls["slow"] <= 2, f"slow={menu_calls['slow']}")

import datetime as dt  # noqa: E402

fastpath.reset()
build(lambda: Heatmap(data=[HeatmapItem(dt.date(2026, 1, 1) + dt.timedelta(days=i), i % 7) for i in range(60)]))
heat_calls = explain()["calls"]
check_true("Heatmap 格子走快路径", heat_calls["fast"] >= 60, f"fast={heat_calls['fast']}")

fastpath.reset()
build(lambda: Calendar(value=dt.date(2026, 11, 7)))
cal_calls = explain()["calls"]
check_true("Calendar 日期格走快路径", cal_calls["fast"] >= 42, f"fast={cal_calls['fast']}")


# ---------------------------------------------------------------------------
section("导入纯净度（子进程，冷启动）")
# ---------------------------------------------------------------------------
probe_code = r"""
import sys, time
sys.path.insert(0, r"{src}")
t = time.perf_counter()
import ui.core.session
session_ms = (time.perf_counter() - t) * 1000
out = []
out.append("base_page=" + str("flet.controls.base_page" in sys.modules))
import ui.core.tokens as tk
out.append("semantic_ready=" + str("SEMANTIC" in vars(tk)))
out.append("theme_colors_ready=" + str("THEME_COLORS" in vars(tk)))
import ui.core.spec
out.append("doc_loaded=" + str("ui.core.doc" in sys.modules))
import ui.core.tokens as tk2
out.append("semantic_after=" + str(tk2.SEMANTIC["success"]["light"]))
print(";".join(out))
""".format(src=str(ROOT / "src"))

proc = subprocess.run(
    [sys.executable, "-c", probe_code],
    capture_output=True,
    text=True,
    cwd=str(ROOT),
    check=False,
)
result = dict(item.split("=", 1) for item in proc.stdout.strip().split(";")) if proc.returncode == 0 else {}
check("子进程导入 ui.core.session 成功", proc.returncode, 0)
check("session 不拉起 flet.controls.base_page", result.get("base_page"), "False")
check("tokens 导入期不解算 SEMANTIC", result.get("semantic_ready"), "False")
check("tokens 导入期不解算 THEME_COLORS", result.get("theme_colors_ready"), "False")
check("spec 不拉起文档渲染器 ui.core.doc", result.get("doc_loaded"), "False")
check("首次访问 SEMANTIC 仍算得对", result.get("semantic_after"), "#007F5B")


# ---------------------------------------------------------------------------
print()
print(f"RESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}  (passed={_passed})")
if _fails:
    for line in _fails:
        print("  -", line)
    sys.exit(1)
