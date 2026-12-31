"""控件构造快路径（Fast Path）—— 把「建一个控件」从 ~9µs 压到 ~1.2µs。

为什么慢
--------
flet 1.2 的控件是 ``@dataclass`` + ``Prop`` 描述符（``flet/controls/value_types.py``）。
一次 ``ft.Container(width=8, height=8)``，dataclass 生成的 ``__init__`` 会把**全部 74 个
字段**逐个赋值 —— 哪怕 72 个都是默认值。每次赋值都要过一次 ``Prop.__set__``（读
``_values`` 字典、与默认值比较、判断冻结），再加 ``__post_init__`` 里的
``ControlId.next()``（带锁）、``init()`` 与 ``_dirty.clear()``。实测（CPython 3.12 /
flet 1.2.2，关闭 GC 取中位数）：

===============  ========
``ft.Container()``   9.8µs
``ft.Row()``         8.4µs
``ft.Text()``        9.0µs
===============  ========

而框架的重组件（Tree 300 行、Heatmap 371 格、Menu 84 行）每次重绘要造几百上千个控件，
其中 40%~60% 的时间就花在这些「给默认值赋值」上 —— 性能剖析里排第一的永远是
``Prop.__set__``，而不是任何一行框架代码。

快路径做什么
------------
``object.__new__`` 跳过 ``__init__``，只把**非默认值**的字段直接写进 ``_values``（与
``Prop.__set__`` 的稀疏存储完全同构），补上 ``_i`` / ``_internals``，再调用 ``init()``。
结果与正常构造**逐字段相等**，只是不再为默认值付费：

=================  ========  ========  ==========
                  正常构造  快路径    提速
=================  ========  ========  ==========
``ft.Container()``   9.8µs     1.2µs     ~8×
``ft.Row()``         8.4µs     1.2µs     ~7×
``ft.Text()``        9.0µs     1.1µs     ~8×
=================  ========  ========  ==========

分层
----
``ui.core._flet_compat`` 持有所有 flet 私有字段的读写原语（``ControlBuildPlan`` /
``build_from_plan`` …），本模块只做**策略**：准入名单、首次等价自检、计数与自省。
私有访问只允许出现在兼容层（``scripts/_flet_compat_logic.py`` 的 AST 门禁）。

三条安全边界
------------
1. **准入名单**（:data:`ELIGIBLE`）：只对「无页面级副作用的叶子 / 布局控件」生效。
   ``Page`` / ``View`` 这类带副作用的、以及自定义了 ``__post_init__`` 的类永远走正常构造。
2. **探测 + 自检**：导入时探测 flet 私有结构是否还在；每个类**首次**使用时把快 / 慢
   两种构造各做一次、逐字段比对，不一致就永久回退正常构造。flet 升级改了内部结构 →
   自动退回慢路径，结果仍然正确。
3. **未知字段**：任何不在计划里的字段名直接退回 ``cls(**fields)``，让 dataclass 自己抛
   ``TypeError`` —— 报错信息与正常构造一字不差。

可查可复算
----------
:func:`explain` 返回一份纯 JSON 快照（是否启用、哪些类已自检、各走快 / 慢路径多少次、
回退原因），逻辑测试 ``scripts/_fastpath_logic.py`` 直接断言这份快照；``bench.py`` 的
``render`` 曲线是它在真实组件上的回归指标。
"""

from __future__ import annotations

from typing import Any, TypeVar

import flet as ft

from ui.core import _flet_compat as _compat

__all__ = ["ELIGIBLE", "explain", "fast_control", "fast_value", "probe", "reset"]

T = TypeVar("T")

#: 准入名单：``ft`` 上的类名 → ``"control"``（``@ft.control`` 控件）/ ``"value"``（``@value`` 值对象）。
#: 新增条目先看三条：① 无自定义 ``__post_init__``（或已被 ``@control`` 包装）；② 无页面级
#: 副作用（``Page`` / ``View`` / ``Window`` 不进）；③ 自检会实测等价性，不一致自动回退。
ELIGIBLE: dict[str, str] = {
    # 控件：热路径（Tree / Menu / Heatmap / Calendar / Table / Descriptions）逐行逐格在造的那几个
    "Container": "control",
    "Row": "control",
    "Column": "control",
    "Text": "control",
    "Icon": "control",
    "Semantics": "control",
    "GestureDetector": "control",
    "Stack": "control",
    "ListView": "control",
    "Divider": "control",
    "VerticalDivider": "control",
    # 值对象：内边距 / 圆角 / 文本样式（逐行构造时同样要过 70+ 个默认值）
    "Padding": "value",
    "BorderRadius": "value",
    "TextStyle": "value",
    "Animation": "value",
    "AnimationStyle": "value",
    "BoxShadow": "value",
}

#: 已解析的 ``类 → 计划``；值为 ``False`` 表示该类的结论是「永远走慢路径」。
_PLANS: dict[type, "_compat.ControlBuildPlan | bool"] = {}

#: 运行计数：``fast`` = 走快路径的次数，``slow`` = 走正常构造的次数（含回退）。
_STATS: dict[str, int] = {"fast": 0, "slow": 0}

#: 每个类被拒绝的原因（类名 → 原因），供 :func:`explain` 输出。
_REJECTED: dict[str, str] = {}

#: 全局探测结论缓存：``None`` = 还没探测。
_PROBE: bool | None = None

#: 全局探测失败的原因（空串 = 可用）。
_PROBE_REASON: str = ""


# ---------------------------------------------------------------------------
# 探测与自检
# ---------------------------------------------------------------------------
def _probe_once() -> bool:
    """探测 flet 的内部结构是否还长成快路径依赖的样子（结果缓存）。

    防御性取值：若应用运行期间更新了 cs-ui，内存里的 ``ui.core._flet_compat``
    可能仍是旧版本（没有 ``fast_build_supported``）。此时不能让探测抛
    ``AttributeError`` 拖垮菜单等热组件，而是明确判为不可用并回退正常构造。
    """
    global _PROBE, _PROBE_REASON
    if _PROBE is None:
        probe_fn = getattr(_compat, "fast_build_supported", None)
        if callable(probe_fn):
            supported, reason = probe_fn()
            _PROBE, _PROBE_REASON = bool(supported), str(reason)
        else:
            _PROBE = False
            _PROBE_REASON = (
                "当前加载的 ui.core._flet_compat 不含 fast_build_supported"
                "（若刚更新 cs-ui，请重启应用）；快路径已回退正常构造"
            )
    return _PROBE


def _same(left: dict[str, Any], right: dict[str, Any]) -> bool:
    """两份实例字典是否等价（逐键比较；不可比较的值一律视为不等，宁可回退）。"""
    if left.keys() != right.keys():
        return False
    for key, value in left.items():
        other = right[key]
        if value is other:
            continue
        try:
            if value != other:
                return False
        except Exception:  # noqa: BLE001 - 比较本身炸了就当不等，回退慢路径
            return False
    return True


def _verify(plan: _compat.ControlBuildPlan, fields: dict[str, Any]) -> bool:
    """用**本次真实入参**把快 / 慢两种构造各做一遍，逐字段比对。

    为什么用真实入参而不是空参：``ft.Icon(icon=...)`` 这类控件有必填字段，空参构造
    不出来；而且拿真实字段比才能证明「这次这么写」是等价的。比较按身份短路（同一份
    子控件列表不会递归比较），一个类一辈子只验一次。
    """
    cls = plan.cls
    try:
        normal = cls(**fields)
    except Exception:  # noqa: BLE001 - 入参本身不合法：让调用方走慢路径抛原错
        return False
    if _compat.has_notifier(normal):
        return False  # Page 之类带通知器的控件不走快路径
    if plan.is_control:
        _compat.adopt_type_name(plan, normal)
    try:
        fast = _compat.build_from_plan(plan, fields)
    except Exception:  # noqa: BLE001 - 构造失败一律判不可用
        return False
    if getattr(normal, "_c", None) != getattr(fast, "_c", None):
        return False
    return _same(_compat.control_state(normal), _compat.control_state(fast))


def _plan_for(cls: type, kind: str) -> _compat.ControlBuildPlan | bool:
    """取（并缓存）一个类的构造计划；返回 ``False`` 表示该类只能走慢路径。"""
    cached = _PLANS.get(cls)
    if cached is not None:
        return cached
    result: _compat.ControlBuildPlan | bool = False
    reason = ""
    if not _probe_once():
        reason = _PROBE_REASON
    elif ELIGIBLE.get(cls.__name__) != kind:
        reason = "不在准入名单"
    elif getattr(ft, cls.__name__, None) is not cls:
        reason = "不是 flet 公开类本身（子类不加速）"
    elif kind == "control" and getattr(cls.__post_init__, "__name__", "") != "new_post_init":
        reason = "自定义了 __post_init__"
    else:
        plan = _compat.plan_fast_build(cls, control=kind == "control")
        if plan is None:
            reason = "flet 结构不符合快路径前提"
        else:
            result = plan
            if kind == "control":
                # 控件：dataclass(eq=True) 把 __hash__ 置 None，正常构造在 __post_init__
                # 里补回。值对象（@value）正常构造不补，这里也不能改它的语义。
                _compat.restore_class_hash(cls)
    if result is False:
        _REJECTED[cls.__name__] = reason or "不可用"
    _PLANS[cls] = result
    return result


# ---------------------------------------------------------------------------
# 构造
# ---------------------------------------------------------------------------
def _make(cls: type[T], fields: dict[str, Any], kind: str) -> T:
    plan = _plan_for(cls, kind)
    if plan is False:
        _STATS["slow"] += 1
        return cls(**fields)
    if not plan.verified:
        if not _verify(plan, fields):
            _PLANS[cls] = False
            _REJECTED[cls.__name__] = "快/慢构造结果不一致"
            _STATS["slow"] += 1
            return cls(**fields)
        plan.verified = True
    if not fields.keys() <= plan.names or not plan.required <= fields.keys():
        # 未知字段 / 缺必填字段：交给 dataclass 抛它自己的 TypeError（信息与正常构造一致）
        _STATS["slow"] += 1
        return cls(**fields)
    _STATS["fast"] += 1
    return _compat.build_from_plan(plan, fields)  # type: ignore[return-value]


def fast_control(cls: type[T], /, **fields: Any) -> T:
    """快路径构造一个 flet 控件：等价于 ``cls(**fields)``，但不为默认值付费。

    Args:
        cls: ``ft`` 上的控件类（需在 :data:`ELIGIBLE` 准入名单里，否则自动退回正常构造）。
        **fields: 与 ``cls(...)`` 完全相同的关键字参数。

    Returns:
        与 ``cls(**fields)`` 逐字段相等的新控件（``_i`` 是新的控件 id）。
    """
    return _make(cls, fields, "control")


def fast_value(cls: type[T], /, **fields: Any) -> T:
    """快路径构造一个 flet 值对象（``Padding`` / ``BorderRadius`` / ``TextStyle`` …）。

    语义同 :func:`fast_control`，只是不分配控件 id / ``_internals``。
    """
    return _make(cls, fields, "value")


# ---------------------------------------------------------------------------
# 自省（供测试、基准与 AI 智能体复算）
# ---------------------------------------------------------------------------
def probe() -> bool:
    """当前 flet 版本是否支持快路径（纯探测，不构造控件；结果缓存）。"""
    return _probe_once()


def reset() -> None:
    """清空探测 / 计划 / 计数缓存（测试用）。"""
    global _PROBE, _PROBE_REASON
    _PLANS.clear()
    _REJECTED.clear()
    _STATS["fast"] = 0
    _STATS["slow"] = 0
    _PROBE = None
    _PROBE_REASON = ""


def explain() -> dict[str, Any]:
    """一份可 JSON 化的快照：启用状态、已自检的类、回退原因、快 / 慢调用次数。"""
    verified = sorted(
        plan.cls.__name__
        for plan in _PLANS.values()
        if isinstance(plan, _compat.ControlBuildPlan) and plan.verified
    )
    return {
        "enabled": probe(),
        "reason": _PROBE_REASON,
        "eligible": sorted(ELIGIBLE),
        "verified": verified,
        "rejected": dict(_REJECTED),
        "calls": dict(_STATS),
    }
