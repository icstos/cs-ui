"""Flet 私有实现适配层：把对 flet 内部细节的依赖收口到一个可探测、可降级的地方。

为什么需要这一层
----------------

框架里只有这一处允许直接访问 flet 未公开的运行时细节：控件身份 ``_i``、
冻结标记 ``_frozen``、父子引用 ``_parent``、``_values`` /
``_structural_fields`` 结构字段、``session.patch_control``、``_Session__index``
控件索引、组件 ``Renderer`` 与渲染器上下文栈。

这些细节是浮层复用、事件解析与 ``themed(...)`` 订阅的命门：flet 升级时若改名或
改语义，直接访问会表现为「面板点不动」「输入框每敲一个字失焦」这类静默故障。
本层把每个私有能力变成带名字的语义操作，并遵守三条约定：

1. **先探测再使用**：:func:`flet_compat_capabilities` 用行为探测（而不是猜版本）
   确认每项能力；:func:`probe_flet_compat` 可直接复算，结果可 JSON 化。
2. **失败有日志**：能力缺失或写入失败会记录明确的 ``logger.warning`` /
   ``logger.error``（同一能力只警告一次，避免拖窗口时刷屏）。
3. **失败不半成**：写操作先校验/留快照，失败时回滚并返回 ``False``；调用方据此
   走安全降级路径（浮层整块重建、``themed`` 退回一次性静态渲染、上下文退回
   页面会话默认值），绝不带着半截修改继续跑。

已知例外（不访问私有字段，不归本层管）
--------------------------------------

* ``ui.core.fonts.install_weight_hook`` 给 ``ft.Text`` / ``ft.TextSpan`` 的公开
  生命周期钩子 ``before_update`` 与 ``TextStyle.__init__`` 追加一步，用于按字重
  自动选择随包字体族；
* ``ui.__init__`` 的惰性导出表把 ``ObservableList`` 指向
  ``flet.components.observable``（flet 未在顶层导出该公开类型）。

测试脚本 ``scripts/`` 可豁免直接构造桩对象验证上述契约。
"""

from __future__ import annotations

import contextlib
import dataclasses
import inspect
import logging
import weakref
from collections.abc import Callable, Mapping, MutableMapping
from dataclasses import dataclass
from typing import Any, TypeVar

import flet as ft


class _LazyLogger:
    """延迟取得 ``ui.core.config.logger`` 的轻量代理。

    ``ui.core.motion`` → ``ui.core.session`` → 本模块 是导入链的一环；如果在本
    模块顶层直接 import 日志器，只导入动效令牌也会顺带拉起 ``ui.core.logger``
    与文件日志配置（实测会拖慢冷启动，且被导入纯净度测试拦住）。只有真的
    要记 warning / error / 挂测试 handler 时才导入真实日志器。
    """

    def __init__(self) -> None:
        self._delegate: Any = None

    def _get(self) -> Any:
        if self._delegate is None:
            from ui.core.config import logger as ui_logger

            self._delegate = ui_logger
        return self._delegate

    @property
    def logger(self) -> logging.Logger:
        """底层标准库 :class:`logging.Logger`（供测试挂 handler）。"""
        delegate: Any = self._get()
        result: logging.Logger = delegate.logger
        return result

    def warning(self, msg: str, *args: object, **kwargs: object) -> None:
        """记录 warning（参数语义同标准库 ``logging.Logger.warning``）。"""
        self._get().warning(msg, *args, **kwargs)

    def error(self, msg: str, *args: object, **kwargs: object) -> None:
        """记录 error（参数语义同标准库 ``logging.Logger.error``）。"""
        self._get().error(msg, *args, **kwargs)


logger: _LazyLogger = _LazyLogger()

__all__ = [
    "ControlBuildPlan",
    "FletCompatCapabilities",
    "adopt_type_name",
    "build_from_plan",
    "can_patch_overlay_tree",
    "can_rebind_overlay_tree",
    "carry_control_identities",
    "carry_control_identity",
    "control_state",
    "fast_build_supported",
    "flet_compat_capabilities",
    "has_notifier",
    "mount_component",
    "overlay_session_index",
    "patch_overlay_session",
    "plan_fast_build",
    "probe_flet_compat",
    "rebind_overlay_parents",
    "reset_flet_compat_cache",
    "restore_class_hash",
    "run_with_renderer_context",
    "supports_overlay_patch",
    "unfreeze_overlay_tree",
]

_R = TypeVar("_R")
_MISSING = object()


# ---------------------------------------------------------------------------
# 能力探测
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class FletCompatCapabilities:
    """一次行为探测得到的 flet 私有能力清单（不可变、可 JSON 化）。"""

    control_identity: bool
    control_parent: bool
    control_frozen: bool
    control_values: bool
    structural_fields: bool
    component_renderer: bool
    renderer_context: bool

    @property
    def can_carry_identity(self) -> bool:
        """能否把旧控件树的身份迁移到新树。"""
        return self.control_identity

    @property
    def can_rebind_tree(self) -> bool:
        """能否为新子树重建父子链与控件索引。"""
        return self.control_identity and self.control_parent

    @property
    def can_unfreeze_tree(self) -> bool:
        """能否在不破坏一致性的前提下剥离整棵浮层树的冻结标记。"""
        return (
            self.control_frozen
            and self.control_values
            and self.structural_fields
        )

    def to_dict(self) -> dict[str, bool]:
        """机器可读视图（键与字段同名），便于日志与测试复算。"""
        return {
            "control_identity": self.control_identity,
            "control_parent": self.control_parent,
            "control_frozen": self.control_frozen,
            "control_values": self.control_values,
            "structural_fields": self.structural_fields,
            "component_renderer": self.component_renderer,
            "renderer_context": self.renderer_context,
        }


_CONTROL_CAPABILITY_EFFECT: dict[str, str] = {
    "control_identity": "浮层复用无法迁移控件身份，改为整块重建浮层节点",
    "control_parent": "浮层复用无法重建控件父子链，改为整块重建浮层节点",
    "control_frozen": "无法识别/剥离增量 diff 的冻结标记，浮层改走整页 diff 或重建",
    "control_values": "无法枚举已设置字段的子控件，浮层改走整页 diff 或重建",
    "structural_fields": "无法枚举结构字段的子控件，浮层改走整页 diff 或重建",
    "component_renderer": "themed(...) 无法登记可观察渲染节点，降级为一次性静态渲染",
    "renderer_context": "Provider 显式上下文压栈不可用，降级为按当前页面会话解析默认值",
}

_CAPABILITIES: FletCompatCapabilities | None = None
_WARNED: set[str] = set()


def _warn_once(key: str, message: str) -> None:
    """同一能力/问题只记录一次 warning，避免高频重渲染时刷屏。"""
    if key in _WARNED:
        return
    _WARNED.add(key)
    logger.warning(message)


def _probe_control_identity(first: ft.Control, second: ft.Control) -> bool:
    """行为探测：控件身份字段可读、可写。"""
    try:
        if not hasattr(first, "_i") or not hasattr(second, "_i"):
            return False
        first_id = first._i
        second_id = second._i
        second._i = first_id
        return (
            getattr(second, "_i", None) == first_id
            and first_id != second_id
        )
    except Exception:  # noqa: BLE001 - 探测失败按缺能力处理
        return False


def _probe_control_parent(child: ft.Control, parent: ft.Control) -> bool:
    """行为探测：父子引用可写，且公开 ``parent`` 属性确实从它解析。"""
    try:
        child._parent = weakref.ref(parent)
        resolved = child.parent is parent
    except Exception:  # noqa: BLE001 - 探测失败按缺能力处理
        resolved = False
    finally:
        with contextlib.suppress(Exception):
            if hasattr(child, "_parent"):
                delattr(child, "_parent")
    return resolved


def _probe_control_frozen(control: ft.Container) -> bool:
    """行为探测：冻结标记存在时属性写入被拒，删除标记后恢复可写。"""
    frozen_marker_set = False
    try:
        object.__setattr__(control, "_frozen", True)
        frozen_marker_set = True
        try:
            control.width = 1
        except Exception:  # noqa: BLE001 - 被拒绝才是我们要探测的契约
            enforced = True
        else:
            enforced = False
        if not enforced:
            return False
        delattr(control, "_frozen")
        frozen_marker_set = False
        control.width = 2
        return True
    except Exception:  # noqa: BLE001 - 探测失败按缺能力处理
        return False
    finally:
        if frozen_marker_set:
            with contextlib.suppress(Exception):
                delattr(control, "_frozen")


def _probe_control_values(container: ft.Container) -> bool:
    """行为探测：``_values`` 能枚举到已设置的子控件。"""
    try:
        values = getattr(container, "_values", None)
        child = container.content
        return isinstance(values, dict) and any(
            item is child for item in values.values()
        )
    except Exception:  # noqa: BLE001 - 探测失败按缺能力处理
        return False


def _probe_structural_fields(column: ft.Column) -> bool:
    """行为探测：类型上的结构字段表能枚举到容器子项。"""
    try:
        names = getattr(type(column), "_structural_fields", None)
        if not isinstance(names, (frozenset, set, tuple, list)):
            return False
        controls = column.controls
        return "controls" in names and isinstance(controls, list)
    except Exception:  # noqa: BLE001 - 探测失败按缺能力处理
        return False


def _probe_component_renderer() -> bool:
    """能力探测：flet 组件渲染器可用于登记 ``@ft.component`` 节点。"""
    try:
        from flet.components.component import Renderer
    except Exception:  # noqa: BLE001 - 导入失败按缺能力处理
        return False
    return all(
        callable(getattr(Renderer, name, None))
        for name in ("with_context", "render_component")
    )


def _probe_renderer_context() -> bool:
    """能力探测：当前渲染器及其上下文栈可读写。"""
    try:
        from flet.components.component import Renderer
        from flet.components.utils import current_renderer
    except Exception:  # noqa: BLE001 - 导入失败按缺能力处理
        return False
    return callable(current_renderer) and all(
        callable(getattr(Renderer, name, None))
        for name in ("push_context", "pop_context")
    )


def probe_flet_compat() -> FletCompatCapabilities:
    """执行一次完整行为探测（不读缓存）。

    探测会临时构造几个探测控件并做「写入再撤销」的试探；任何一项抛错都按
    缺该能力处理，不会向外抛出。
    """
    identity = False
    parent = False
    frozen = False
    values = False
    structural = False
    try:
        first = ft.Container(content=ft.Text("compat-probe"))
        second = ft.Container(content=ft.Text("compat-probe"))
        host = ft.Container()
        identity = _probe_control_identity(first, second)
        parent = _probe_control_parent(first, host)
    except Exception as exc:  # noqa: BLE001 - 探测失败不能拖垮导入
        logger.warning(f"flet 兼容层探测失败（控件身份/父子链）：{exc}")
    try:
        frozen = _probe_control_frozen(
            ft.Container(content=ft.Text("compat-probe"))
        )
    except Exception as exc:  # noqa: BLE001 - 探测失败不能拖垮导入
        logger.warning(f"flet 兼容层探测失败（冻结标记）：{exc}")
    try:
        values = _probe_control_values(
            ft.Container(content=ft.Text("compat-probe"))
        )
        structural = _probe_structural_fields(
            ft.Column(controls=[ft.Text("compat-probe")])
        )
    except Exception as exc:  # noqa: BLE001 - 探测失败不能拖垮导入
        logger.warning(f"flet 兼容层探测失败（控件树结构字段）：{exc}")
    return FletCompatCapabilities(
        control_identity=identity,
        control_parent=parent,
        control_frozen=frozen,
        control_values=values,
        structural_fields=structural,
        component_renderer=_probe_component_renderer(),
        renderer_context=_probe_renderer_context(),
    )


def _log_missing_capabilities(caps: FletCompatCapabilities) -> None:
    """对探测到的缺能力项逐条记录明确的降级日志（每项一次）。"""
    for name, consequence in _CONTROL_CAPABILITY_EFFECT.items():
        if not bool(getattr(caps, name)):
            _warn_once(
                f"probe:{name}",
                f"flet 兼容层能力缺失 [{name}]：{consequence}",
            )


def flet_compat_capabilities(*, refresh: bool = False) -> FletCompatCapabilities:
    """取得（并缓存）flet 私有能力清单。

    Args:
        refresh: ``True`` 时强制重新探测并清空缺能力告警去重记录。

    Returns:
        :class:`FletCompatCapabilities`；文档化后可直接用于日志与断言。
    """
    global _CAPABILITIES
    if refresh or _CAPABILITIES is None:
        if refresh:
            _WARNED.clear()
        _CAPABILITIES = probe_flet_compat()
        _log_missing_capabilities(_CAPABILITIES)
    return _CAPABILITIES


def reset_flet_compat_cache() -> None:
    """清空能力缓存与去重告警（测试、热重载用）。"""
    global _CAPABILITIES
    _CAPABILITIES = None
    _WARNED.clear()


# ---------------------------------------------------------------------------
# 控件身份迁移（浮层复用节点时保住 TextField 焦点）
# ---------------------------------------------------------------------------
def carry_control_identity(old: object, new: object) -> bool:
    """把单个同型新控件的控件身份从旧控件迁移过来。

    只有 ``old`` / ``new`` 都是 ``ft.Control`` 且类型完全一致才配对；
    类型不同或非控件属于正常不配对，返回 ``False`` 且不记日志。能力缺失或
    写入失败返回 ``False`` 并记录 warning，控件保持原样。

    Args:
        old: 旧控件。
        new: 同位置的新控件。

    Returns:
        是否成功完成身份迁移。
    """
    if not (
        isinstance(old, ft.Control)
        and isinstance(new, ft.Control)
        and type(old) is type(new)
    ):
        return False
    if not flet_compat_capabilities().control_identity:
        _warn_once(
            "carry_identity",
            "flet 兼容层能力缺失 [control_identity]：无法迁移单个控件身份，浮层将整块重建",
        )
        return False
    try:
        new._i = old._i
    except Exception as exc:  # noqa: BLE001 - 单控件失败按不配对处理并告警
        _warn_once(
            "carry_identity_write",
            f"flet 兼容层：迁移控件身份失败，保留新控件身份：{exc}",
        )
        return False
    return True


def _collect_identity_pairs(
    old: object,
    new: object,
    pairs: list[tuple[ft.Control, ft.Control]],
    seen: set[tuple[int, int]],
) -> None:
    """深度优先收集可配对的同型控件对（只读，不修改控件）。"""
    if not dataclasses.is_dataclass(new):
        return
    if (
        isinstance(old, ft.Control)
        and isinstance(new, ft.Control)
        and type(old) is type(new)
    ):
        key = (id(old), id(new))
        if key not in seen:
            seen.add(key)
            pairs.append((old, new))
    for field in dataclasses.fields(new):
        if field.metadata.get("skip", False):
            continue
        new_value = getattr(new, field.name, None)
        old_value = (
            getattr(old, field.name, None)
            if dataclasses.is_dataclass(old)
            else None
        )
        if isinstance(new_value, ft.Control):
            _collect_identity_pairs(old_value, new_value, pairs, seen)
        elif isinstance(new_value, (list, tuple)) and new_value:
            if not isinstance(old_value, (list, tuple)):
                continue
            for index, item in enumerate(new_value):
                if index < len(old_value) and (
                    isinstance(item, ft.Control)
                    or dataclasses.is_dataclass(item)
                ):
                    _collect_identity_pairs(
                        old_value[index], item, pairs, seen
                    )
        elif dataclasses.is_dataclass(new_value) and not isinstance(
            new_value, ft.Control
        ):
            _collect_identity_pairs(old_value, new_value, pairs, seen)


def carry_control_identities(old: object, new: object) -> bool:
    """把旧控件树里每个控件的身份按结构位置迁移到新树的同型控件上。

    这是保住浮层面板内 ``TextField`` 焦点的关键：浮层走 ``page.update()``
    的非冻结 diff，两棵独立构造的树对象不同，不迁移身份会被整块替换并
    remount 输入框。迁移按「先收集、再校验、最后写入」执行；中途失败会回滚
    已写入的身份并返回 ``False``，调用方应整块重建浮层节点。

    Args:
        old: 上一帧控件树（可为任意 dataclass）。
        new: 当前帧控件树。

    Returns:
        是否完整迁移；没有可配对控件也算成功。
    """
    if not flet_compat_capabilities().control_identity:
        _warn_once(
            "carry_tree_identity",
            "flet 兼容层能力缺失 [control_identity]：无法迁移浮层控件身份，改为整块重建",
        )
        return False
    pairs: list[tuple[ft.Control, ft.Control]] = []
    _collect_identity_pairs(old, new, pairs, set())
    if not pairs:
        return True
    for old_control, new_control in pairs:
        if not hasattr(old_control, "_i") or not hasattr(
            new_control, "_i"
        ):
            _warn_once(
                "carry_tree_missing_attr",
                "flet 兼容层：控件缺少控件身份字段，放弃迁移并改为整块重建浮层",
            )
            return False
    previous: list[tuple[ft.Control, object]] = []
    try:
        for old_control, new_control in pairs:
            previous.append((new_control, getattr(new_control, "_i", None)))
            new_control._i = old_control._i
    except Exception as exc:  # noqa: BLE001 - 失败必须回滚避免半迁移
        for node, old_value in reversed(previous):
            with contextlib.suppress(Exception):
                node._i = old_value
        logger.error(
            f"flet 兼容层：批量迁移控件身份失败，已回滚并将整块重建浮层：{exc}"
        )
        return False
    return True


# ---------------------------------------------------------------------------
# 解冻（增量 diff 会给新浮层内容打上冻结标记）
# ---------------------------------------------------------------------------
def _collect_controls(
    value: object,
    out: list[ft.Control],
    seen: set[int],
) -> bool:
    """只读收集控件树里的全部控件；遇到结构能力缺失返回 ``False``。"""
    if isinstance(value, ft.Control):
        if id(value) in seen:
            return True
        seen.add(id(value))
        values = getattr(value, "_values", None)
        structural = getattr(type(value), "_structural_fields", None)
        if not isinstance(values, dict) or structural is None:
            return False
        out.append(value)
        try:
            children = list(values.values())
            structural_names = [
                name for name in structural if isinstance(name, str)
            ]
        except TypeError:
            return False
        for item in children:
            if isinstance(item, (ft.Control, list, tuple, dict)):
                if not _collect_controls(item, out, seen):
                    return False
        for name in structural_names:
            if name.startswith("_"):
                continue
            child = getattr(value, name, None)
            if isinstance(child, (ft.Control, list, tuple, dict)):
                if not _collect_controls(child, out, seen):
                    return False
        return True
    if isinstance(value, dict):
        for item in value.values():
            if not _collect_controls(item, out, seen):
                return False
        return True
    if isinstance(value, (list, tuple)):
        for item in value:
            if not _collect_controls(item, out, seen):
                return False
        return True
    return True


def unfreeze_overlay_tree(root: object) -> bool:
    """剥掉新浮层内容树上的冻结标记，恢复可写状态。

    增量 diff 登记新增控件时会给整棵新树打冻结标记，之后面板里原地改属性
    （时间轮盘行文字 / 悬停底色）会被拒绝。先只读收集并校验整棵树的结构
    能力，再统一删除冻结标记；校验或删除失败都会回滚并返回 ``False``。

    Args:
        root: 浮层内容根（控件、控件列表/字典）。

    Returns:
        是否完成解冻（树里没有冻结控件也算成功）。
    """
    caps = flet_compat_capabilities()
    if not caps.can_unfreeze_tree:
        _warn_once(
            "unfreeze",
            "flet 兼容层能力缺失 [unfreeze]：无法可靠剥离冻结标记，改为整块重建浮层",
        )
        return False
    controls: list[ft.Control] = []
    if not _collect_controls(root, controls, set()):
        _warn_once(
            "unfreeze_structure",
            "flet 兼容层能力缺失 [control_values/structural_fields]："
            "控件树结构字段不可用，放弃解冻并改为整块重建浮层",
        )
        return False
    plan: list[tuple[ft.Control, object]] = []
    for control in controls:
        if hasattr(control, "_frozen"):
            plan.append((control, getattr(control, "_frozen")))
    if not plan:
        return True
    removed: list[tuple[ft.Control, object]] = []
    try:
        for control, previous in plan:
            delattr(control, "_frozen")
            removed.append((control, previous))
    except Exception as exc:  # noqa: BLE001 - 解冻失败要恢复原冻结态
        for control, previous in removed:
            with contextlib.suppress(Exception):
                object.__setattr__(control, "_frozen", previous)
        logger.error(
            f"flet 兼容层：解冻控件失败，已回滚并将整块重建浮层：{exc}"
        )
        return False
    return True


# ---------------------------------------------------------------------------
# 父子链与 session 索引重绑（事件 control.page 解析与事件护栏）
# ---------------------------------------------------------------------------
def _collect_bindings(
    value: object,
    parent: ft.Control | None,
    out: list[tuple[ft.Control, ft.Control | None]],
    seen: set[int],
) -> None:
    """深度优先收集 (控件, 目标父控件) 列表（只读）。"""
    if dataclasses.is_dataclass(value):
        if isinstance(value, ft.Control):
            if id(value) in seen:
                return
            seen.add(id(value))
            out.append((value, parent))
            parent = value
        for field in dataclasses.fields(value):
            if field.metadata.get("skip", False) or field.name == "_parent":
                continue
            child = getattr(value, field.name, None)
            if (
                isinstance(child, ft.Control)
                or dataclasses.is_dataclass(child)
                or isinstance(child, (list, tuple, dict))
            ):
                _collect_bindings(child, parent, out, seen)
    elif isinstance(value, dict):
        for item in value.values():
            _collect_bindings(item, parent, out, seen)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _collect_bindings(item, parent, out, seen)


def rebind_overlay_parents(
    root: object,
    parent: ft.Control | None,
    index: MutableMapping[int, Any] | None = None,
) -> bool:
    """把新子树里每个控件的父子引用重新绑定到宿主，并（可选）登记进会话索引。

    浮层复用节点时新子树是本次渲染新造的控件：身份迁移只搬身份，不会补
    父子链；``page.update()`` 的非冻结 diff 见到相同身份会当成同一个控件、
    不把新对象当「新增」来登记索引 —— 新控件既解析不到 ``page``，也不在会话
    索引里（点击会被事件护栏静默丢弃）。本函数按树逐层重绑父子引用，并把
    控件按当前身份写回索引；失败时回滚父子引用与索引条目并返回 ``False``。

    Args:
        root: 新子树根（控件、控件列表/字典）。
        parent: 宿主父控件（通常是浮层定位容器）。
        index: 会话控件索引；``None`` 表示只重绑父子链（无会话环境/测试桩）。

    Returns:
        是否完整重绑。
    """
    caps = flet_compat_capabilities()
    if not caps.can_rebind_tree:
        _warn_once(
            "rebind_capability",
            "flet 兼容层能力缺失 [rebind]：控件身份或父子引用不可写，"
            "改为整块重建浮层",
        )
        return False
    if index is not None and not isinstance(index, MutableMapping):
        _warn_once(
            "rebind_index",
            "flet 兼容层能力缺失 [session_index]：控件索引类型不可写，"
            "放弃重绑并改为整块重建浮层",
        )
        return False
    bindings: list[tuple[ft.Control, ft.Control | None]] = []
    _collect_bindings(root, parent, bindings, set())
    if index is not None:
        for control, _target_parent in bindings:
            if not hasattr(control, "_i"):
                _warn_once(
                    "rebind_identity",
                    "flet 兼容层：控件缺少控件身份字段，放弃登记索引并改为整块重建浮层",
                )
                return False
    old_parents: list[tuple[ft.Control, object]] = []
    old_index: list[tuple[int, object]] = []
    try:
        for control, target_parent in bindings:
            old_parents.append((control, getattr(control, "_parent", _MISSING)))
            if target_parent is not None and target_parent is not control:
                control._parent = weakref.ref(target_parent)
            if index is not None:
                key = control._i
                old_index.append((key, index.get(key, _MISSING)))
                index[key] = control
    except Exception as exc:  # noqa: BLE001 - 重绑失败必须回滚保持旧树可用
        for control, old_parent in reversed(old_parents):
            with contextlib.suppress(Exception):
                if old_parent is _MISSING:
                    if hasattr(control, "_parent"):
                        delattr(control, "_parent")
                else:
                    control._parent = old_parent
        if index is not None:
            for key, old_value in reversed(old_index):
                with contextlib.suppress(Exception):
                    if old_value is _MISSING:
                        index.pop(key, None)
                    else:
                        index[key] = old_value
        logger.error(
            f"flet 兼容层：重绑浮层父子链失败，已回滚并将整块重建浮层：{exc}"
        )
        return False
    return True


def overlay_session_index(
    session: object | None,
) -> MutableMapping[int, Any] | None:
    """取得会话的控件索引表；能力缺失记录 warning 并返回 ``None``。

    Args:
        session: ``ft.Page.session`` 级对象；``None`` 表示无会话环境。

    Returns:
        可写的控件索引映射；不可用时为 ``None``。
    """
    if session is None:
        return None
    index = getattr(session, "_Session__index", None)
    if not isinstance(index, MutableMapping):
        _warn_once(
            "session_index",
            "flet 兼容层能力缺失 [session_index]：会话未提供可写的控件索引，"
            "无法登记复用控件；改为整块重建浮层",
        )
        return None
    return index


# ---------------------------------------------------------------------------
# 增量 diff（浮层内容变化只发字段级 patch）
# ---------------------------------------------------------------------------
def _signature_accepts(
    signature: inspect.Signature,
    required: frozenset[str],
) -> bool:
    """方法签名是否接受全部关键字参数（含 ``**kwargs``）。"""
    parameters = signature.parameters
    if any(
        parameter.kind is inspect.Parameter.VAR_KEYWORD
        for parameter in parameters.values()
    ):
        return True
    return required <= set(parameters)


def supports_overlay_patch(session: object | None) -> bool:
    """会话是否提供可用的 ``patch_control`` 增量 diff 入口。"""
    if session is None:
        return False
    method = getattr(session, "patch_control", None)
    if not callable(method):
        _warn_once(
            "overlay_patch",
            "flet 兼容层能力缺失 [overlay_patch]：会话未提供 patch_control，"
            "浮层增量 diff 不可用；退回整页 diff 或整块重建",
        )
        return False
    try:
        signature = inspect.signature(method)
    except (TypeError, ValueError):
        return True
    required = frozenset({"prev_control", "control", "parent", "path", "frozen"})
    if not _signature_accepts(signature, required):
        _warn_once(
            "overlay_patch_signature",
            "flet 兼容层能力缺失 [overlay_patch]：patch_control 签名不再接受 "
            "prev_control/control/parent/path/frozen，浮层退回整页 diff 或整块重建",
        )
        return False
    return True


def patch_overlay_session(
    session: object,
    *,
    prev_control: dict[str, Any],
    control: dict[str, Any],
    parent: ft.Control,
    path: list[Any] | None = None,
    frozen: bool = True,
) -> bool:
    """对浮层定位容器做一次冻结增量 diff。

    Args:
        session: 提供 ``patch_control`` 的会话对象。
        prev_control: 旧字段快照字典。
        control: 新字段字典。
        parent: 被 patch 的定位容器。
        path: patch 路径，默认空列表。
        frozen: 是否走冻结比较（只发变化字段）。

    Returns:
        是否调用成功；失败记录 error 并返回 ``False``，调用方应整块重建浮层。
    """
    if not supports_overlay_patch(session):
        return False
    method = getattr(session, "patch_control")
    try:
        method(
            prev_control=prev_control,
            control=control,
            parent=parent,
            path=[] if path is None else path,
            frozen=frozen,
        )
    except Exception as exc:  # noqa: BLE001 - 增量失败不能留下半更新状态
        logger.error(
            f"flet 兼容层：浮层增量 diff 调用失败，将整块重建浮层：{exc}"
        )
        return False
    return True


def can_patch_overlay_tree(session: object | None) -> bool:
    """浮层能否走「patch_control + 解冻」增量路径。"""
    if not supports_overlay_patch(session):
        return False
    if not flet_compat_capabilities().can_unfreeze_tree:
        _warn_once(
            "overlay_patch_unfreeze",
            "flet 兼容层能力缺失 [unfreeze]：无法在增量 diff 后解冻新浮层内容，"
            "退回整页 diff 或整块重建",
        )
        return False
    return True


def can_rebind_overlay_tree(session: object | None) -> bool:
    """浮层能否走「身份迁移 + 重绑父子链/索引 + page.update()」复用路径。"""
    if not flet_compat_capabilities().can_rebind_tree:
        _warn_once(
            "rebind_capability",
            "flet 兼容层能力缺失 [rebind]：控件身份或父子引用不可写，"
            "改为整块重建浮层",
        )
        return False
    if session is not None and overlay_session_index(session) is None:
        return False
    return True


# ---------------------------------------------------------------------------
# 渲染器：themed(...) 组件节点登记 + SessionContext 上下文压栈
# ---------------------------------------------------------------------------
def mount_component(
    fn: Callable[..., ft.Control],
    *args: Any,
    **kwargs: Any,
) -> ft.Control | None:
    """在任意上下文登记一个 ``@ft.component`` 节点并返回它（不执行函数体）。

    供 :func:`ui.core.theme.themed` 把「按当前配色渲染」包成随主题重绘的节点；
    flet 组件渲染器能力缺失或登记失败时记录 warning/error 并返回 ``None``，
    调用方退回一次性静态渲染。

    Args:
        fn: ``@ft.component`` 装饰后的函数。
        *args: 传给组件的位置参数。
        **kwargs: 传给组件的关键字参数。

    Returns:
        组件节点；不可用时为 ``None``。
    """
    if not flet_compat_capabilities().component_renderer:
        _warn_once(
            "mount_component",
            "flet 兼容层能力缺失 [component_renderer]：无法登记组件节点，"
            "themed(...) 降级为一次性静态渲染（主题切换时不会自动重绘）",
        )
        return None
    impl = getattr(fn, "__component_impl__", None)
    if impl is None:
        _warn_once(
            "mount_component_impl",
            "flet 兼容层能力缺失 [component_impl]：组件函数缺少内部实现入口，"
            "themed(...) 降级为一次性静态渲染",
        )
        return None
    try:
        from flet.components.component import Renderer

        renderer = Renderer()
        with renderer.with_context():
            node = renderer.render_component(impl, args, kwargs)
        return node
    except Exception as exc:  # noqa: BLE001 - 登记失败退回静态渲染
        logger.error(
            f"flet 兼容层：登记组件节点失败，themed(...) 降级为一次性静态渲染：{exc}"
        )
        return None


def run_with_renderer_context(
    key: object,
    value: object,
    callback: Callable[[], _R],
) -> _R:
    """把显式上下文值压入当前 flet 渲染器栈执行 ``callback``。

    供 :class:`ui.core.session.SessionContext` 使用。能力缺失时记录 warning
    并直接执行 ``callback`` —— 此时 Provider 的显式上下文不生效，但
    ``SessionContext`` 的动态默认值仍按当前页面会话解析，界面照常工作。

    Args:
        key: context 的唯一键。
        value: 要压栈的上下文值。
        callback: 上下文生效期间执行的构建函数。

    Returns:
        ``callback`` 的返回值。
    """
    if not flet_compat_capabilities().renderer_context:
        _warn_once(
            "renderer_context",
            "flet 兼容层能力缺失 [renderer_context]：渲染器上下文栈不可用，"
            "Provider 显式上下文降级为按当前页面会话解析默认值",
        )
        return callback()
    renderer: Any = None
    try:
        from flet.components.utils import current_renderer

        renderer = current_renderer()
        renderer.push_context(key, value)
    except Exception as exc:  # noqa: BLE001 - 压栈失败退回动态默认值
        logger.warning(
            f"flet 兼容层：压入渲染上下文失败，降级为按当前页面会话解析：{exc}"
        )
        return callback()
    try:
        return callback()
    finally:
        if renderer is not None:
            with contextlib.suppress(Exception):
                renderer.pop_context(key)


# ---------------------------------------------------------------------------
# 控件构造快路径（ui.core.fastpath 的底层原语）
# ---------------------------------------------------------------------------
# flet 1.2 的控件是 @dataclass + Prop 描述符：__init__ 会把**全部字段**（Container
# 74 个）逐个赋值，每个都要过一次 Prop.__set__（读 _values、比默认值、判冻结）。
# 快路径用 object.__new__ 跳过 __init__，只把非默认值直接写进稀疏的 _values ——
# 与 Prop.__set__ 的存储完全同构，结果逐字段相等。
#
# 「哪些私有字段、怎么读写」只允许出现在本模块：准入名单、等价自检与计数在
# ui.core.fastpath；flet 升级改了内部结构时 fast_build_supported() 返回 False，
# fastpath 自动退回正常构造。


@dataclass(slots=True)
class ControlBuildPlan:
    """一个类的快路径构造计划（由 :func:`plan_fast_build` 生成，只读）。

    Attributes:
        cls: 要构造的类。
        defaults: Prop 字段 → 声明默认值（等于默认值的入参不写进 ``_values``）。
        factories: 结构字段 → ``default_factory``（未传参时补一份新容器）。
        plain: 跳过字段 / 普通字段 → 默认值（写进实例字典）。
        names: 该类全部 dataclass 字段名（用来拒绝未知字段）。
        required: 没有默认值的必填字段（缺了就该让 dataclass 抛它自己的 TypeError）。
        is_control: ``True`` = 控件（要分配 ``_i`` / ``_internals`` / ``_c``）。
        has_init: 是否需要调用 ``init()``（子类覆盖了 ``BaseControl.init``）。
        type_name: Dart 侧控件类型名（``_c``），首次自检时从正常构造的实例上抄来。
        verified: 是否已通过快 / 慢等价自检（由 :mod:`ui.core.fastpath` 置位）。
    """

    cls: type
    defaults: dict[str, Any]
    factories: dict[str, Callable[[], Any]]
    plain: dict[str, Any]
    names: frozenset[str]
    required: frozenset[str]
    is_control: bool
    has_init: bool
    type_name: str = ""
    verified: bool = False


def fast_build_supported() -> tuple[bool, str]:
    """探测 flet 的控件结构是否仍支持快路径。

    Returns:
        ``(可用, 原因)``；不可用时「原因」是一句人话（写进日志与 ``explain()``）。
    """
    try:
        from flet.controls.base_control import BaseControl
        from flet.controls.id_counter import ControlId
    except Exception as exc:  # noqa: BLE001 - 导入失败即不可用
        return False, f"无法导入 flet 控件内核：{exc}"
    reasons: list[str] = []
    for attr in ("_prop_defaults", "_structural_fields"):
        if not hasattr(ft.Container, attr):
            reasons.append(f"flet.Container 缺 {attr}")
    if not callable(getattr(ControlId, "next", None)):
        reasons.append("flet ControlId.next 不可调用")
    if not hasattr(BaseControl, "init"):
        reasons.append("flet BaseControl 缺 init()")
    if not hasattr(ft.Container, "__dataclass_fields__"):
        reasons.append("flet 控件不再是 dataclass")
    return (not reasons), "；".join(reasons)


def plan_fast_build(cls: type, *, control: bool) -> ControlBuildPlan | None:
    """为类生成快路径构造计划；结构不符合（缺 ``_prop_defaults`` 等）返回 ``None``。

    Args:
        cls: 要构造的类（控件或 ``@value`` 值对象）。
        control: ``True`` = 控件；``False`` = 值对象（不分配控件 id）。

    Returns:
        构造计划；``None`` 表示这个类不适合走快路径。
    """
    prop_defaults = getattr(cls, "_prop_defaults", None)
    structural = getattr(cls, "_structural_fields", None)
    if not isinstance(prop_defaults, dict) or structural is None:
        return None
    if not hasattr(cls, "__dataclass_fields__"):
        return None
    defaults: dict[str, Any] = {}
    factories: dict[str, Callable[[], Any]] = {}
    plain: dict[str, Any] = {}
    names: set[str] = set()
    required: set[str] = set()
    for item in dataclasses.fields(cls):
        names.add(item.name)
        if item.name in ("_values", "_dirty"):
            continue  # 这两个由 build_from_plan 直接建
        if (
            item.init
            and item.default is dataclasses.MISSING
            and item.default_factory is dataclasses.MISSING
        ):
            required.add(item.name)
        if item.metadata.get("skip", False):
            # 跳过字段（如 data）：dataclass 仍会给它赋默认值 → 写进实例字典
            if item.default is not dataclasses.MISSING:
                plain[item.name] = item.default
            elif item.default_factory is not dataclasses.MISSING:
                factories[item.name] = item.default_factory
            continue
        if item.name in prop_defaults:
            defaults[item.name] = prop_defaults[item.name]
        elif item.default_factory is not dataclasses.MISSING:
            factories[item.name] = item.default_factory
        elif item.default is not dataclasses.MISSING:
            plain[item.name] = item.default
    has_init = False
    if control:
        from flet.controls.base_control import BaseControl

        has_init = cls.init is not BaseControl.init
    return ControlBuildPlan(
        cls=cls,
        defaults=defaults,
        factories=factories,
        plain=plain,
        names=frozenset(names),
        required=frozenset(required),
        is_control=control,
        has_init=has_init,
    )


def build_from_plan(plan: ControlBuildPlan, fields: Mapping[str, Any]) -> Any:
    """按计划构造一个实例（跳过 dataclass ``__init__``，结果与正常构造逐字段相等）。

    Args:
        plan: :func:`plan_fast_build` 的返回值。
        fields: 与 ``cls(**fields)`` 相同的入参（调用方已确认字段名都在 ``plan.names`` 里）。

    Returns:
        新实例：``_values`` 只含非默认值，``_dirty`` 为空，控件另有 ``_i`` / ``_c`` /
        ``_internals`` 并已执行 ``init()``。
    """
    obj = object.__new__(plan.cls)
    state = obj.__dict__
    values: dict[str, Any] = {}
    state["_values"] = values
    state["_dirty"] = {}
    if plan.is_control:
        from flet.controls.id_counter import ControlId

        state["_internals"] = {}
        state["_i"] = ControlId.next()
        state["_c"] = plan.type_name
    defaults = plan.defaults
    for name, value in fields.items():
        default = defaults.get(name, _MISSING)
        if default is _MISSING:
            state[name] = value  # 结构字段（controls / data …）：普通实例属性
        elif value != default:
            values[name] = value
    for name, default in plan.plain.items():
        if name not in fields:
            state[name] = default
    for name, factory in plan.factories.items():
        if name not in fields:
            state[name] = factory()
    if plan.has_init:
        obj.init()
        obj._dirty.clear()
    return obj


def adopt_type_name(plan: ControlBuildPlan, sample: Any) -> None:
    """从一份**正常构造**的实例上抄下 Dart 侧类型名（``_c``，类属性上没有）。"""
    plan.type_name = str(getattr(sample, "_c", "") or "")


def control_state(obj: Any) -> dict[str, Any]:
    """实例字典快照（去掉自增的控件 id ``_i``），供快 / 慢等价自检逐字段比对。"""
    return {key: value for key, value in obj.__dict__.items() if key != "_i"}


def has_notifier(obj: Any) -> bool:
    """实例是否带变更通知器（``Page`` 会在 ``init`` 里挂 ``_notify``）——有就不走快路径。"""
    return hasattr(obj, "_notify")


def restore_class_hash(cls: type) -> None:
    """补回 dataclass(eq=True) 置空的 ``__hash__``（正常构造是在 ``__post_init__`` 里补的）。"""
    from flet.controls.base_control import BaseControl

    cls.__hash__ = BaseControl.__hash__
