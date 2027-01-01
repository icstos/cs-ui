"""输入类组件事件回调契约校验（从 api.json 读真实签名，不启窗口）。

守住三件事：

1. **白名单**：所有 observable / static 输入组件的事件名与类型必须逐项命中
   白名单；新增事件必须同步改契约表，不能悄悄塞进裸 ``Callable``。
2. **统一回调**：``on_change: Callable[[T], None] | None`` 的 T 与 value 类型
   一致；``Checkbox`` / ``CheckboxGroup`` / ``Input`` 必须提供 ``on_change``；
   旧回调名（``on_toggle`` / ``on_value_change`` / ``on_select`` 等）作为别名保留。
3. **派发行为**：主回调与兼容别名都收到同一个新值；值只写一次；旧行为别名
   （SelectBox / SegmentedButton 的原始事件、Transfer 的三参签名）仍可用。

用法::

    python -m ui_mcp.cli build && python scripts/_event_api_logic.py
"""

from __future__ import annotations

import datetime
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from ui.display.calendar import Calendar  # noqa: E402
from ui.input.cascader import Cascader  # noqa: E402
from ui.input.checkbox import Checkbox, CheckboxGroup  # noqa: E402
from ui.input.color_picker import ColorPicker  # noqa: E402
from ui.input.date_input import DateInput  # noqa: E402
from ui.input.datetime_input import DateTimeInput  # noqa: E402
from ui.input.file_picker import FilePicker  # noqa: E402
from ui.input.input import Input  # noqa: E402
from ui.input.multi_select import MultiSelect  # noqa: E402
from ui.input.number_input import NumberInput  # noqa: E402
from ui.input.radio import Radio  # noqa: E402
from ui.input.rating import Rating  # noqa: E402
from ui.input.segmented_button import SegmentedButton  # noqa: E402
from ui.input.select_box import SelectBox  # noqa: E402
from ui.input.slider import RangeSlider, Slider  # noqa: E402
from ui.input.switch import Switch  # noqa: E402
from ui.input.transfer import Transfer, TransferItem  # noqa: E402
from ui.navigation.menu import Menu, MenuItem  # noqa: E402

#: 可观察 / 静态输入组件的事件白名单：``组件名 -> {事件名: 期望类型}``。
#: 只允许值回调 ``Callable[[T], None]``（T 与 value 同形）与旧别名；不得出现
#: 裸 ``Callable`` / ``Callable[[object], None]``。
WHITELIST: dict[str, dict[str, str]] = {
    "AutoCompleteCore": {
        "on_change_text": "Callable[[str], None] | None",
        "on_select_option": "Callable[[AutoCompleteOption], None] | None",
    },
    "Cascader": {
        "on_change": "Callable[[Any], None] | None",
        "on_expand_change": "Callable[[list[Any]], None] | None",
        "on_visible_change": "Callable[[bool], None] | None",
    },
    "Checkbox": {"on_change": "Callable[[bool], None] | None"},
    "CheckboxGroup": {"on_change": "Callable[[list[str]], None] | None"},
    "Chip": {"on_change": "Callable[[ControlEvent], None] | None"},
    "ColorPicker": {"on_change": "Callable[[str | None], None] | None"},
    "DateInput": {
        "on_change": "Callable[[date | Sequence[date] | None], None] | None"
    },
    "DateTimeInput": {"on_change": "Callable[[datetime | None], None] | None"},
    "DirPicker": {"on_change": "Callable[[Path | None], None] | None"},
    "FilePicker": {
        "on_change": "Callable[[list[FilePickerFile]], None] | None"
    },
    "FileSaver": {"on_change": "Callable[[Path | None], None] | None"},
    "ImagePicker": {},
    "Input": {
        "on_change": "Callable[[str], None] | None",
        "on_submit": "Callable[[str], None] | None",
        "on_blur": "Callable[[str], None] | None",
    },
    "MultiSelect": {"on_change": "Callable[[list[str]], None] | None"},
    "NumberInput": {
        "on_change": "Callable[[int | float | None], None] | None"
    },
    "Radio": {
        "on_change": "Callable[[str], None] | None",
        "on_select": "Callable[[str], None] | None",
    },
    "RangeSlider": {
        "on_change": "Callable[[tuple[float, float]], None] | None",
        "on_value_change": "Callable[[float, float], None] | None",
    },
    "Rating": {
        "on_change": "Callable[[float], None] | None",
        "on_preview": "Callable[[float | None], None] | None",
        "on_hover_change": "Callable[[int | None], None] | None",
    },
    "SearchBar": {
        "on_click": "Callable[[ControlEvent], None] | None",
        "on_select": "Callable[[str], None] | None",
    },
    "Segment": {},
    "SegmentedButton": {
        "on_change": "Callable[[set[str]], None] | None",
        "on_change_event": "Callable[[ControlEvent], None] | None",
    },
    "SelectBox": {
        "on_change": "Callable[[str | None], None] | None",
        "on_change_event": "Callable[[ControlEvent], None] | None",
    },
    "SelectOption": {},
    "Slider": {
        "on_change": "Callable[[float], None] | None",
        "on_value_change": "Callable[[float], None] | None",
    },
    "Switch": {
        "on_change": "Callable[[bool], None] | None",
        "on_toggle": "Callable[[bool], None] | None",
    },
    "Transfer": {
        "on_change": "Callable[[list[str]], None] | None",
        "on_select_change": "Callable[[list[str], list[str]], None] | None",
    },
    # 与输入同属「选中值变化」语义、本次一并统一的非 input 分类组件。
    "Calendar": {
        "on_change": "Callable[[date], None] | None",
        "on_select": "Callable[[date], None] | None",
        "on_panel_change": "Callable[[date, str], None] | None",
    },
    "Menu": {
        "on_change": "Callable[[str], None] | None",
        "on_select": "Callable[[MenuItem], None] | None",
        "on_expand": "Callable[[tuple[str, ...]], None] | None",
        "on_collapse_change": "Callable[[bool], None] | None",
    },
}

#: 必须提供统一 ``on_change`` 的三个新增回调组件。
REQUIRED_ON_CHANGE = ("Checkbox", "CheckboxGroup", "Input")

#: 裸 Callable：Callable 后面不是 ``[``，或参数类型退化成 object。
_BARE_CALLABLE_RE = re.compile(r"\bCallable\b(?!\[)")
_OBJECT_CALLABLE_RE = re.compile(r"Callable\[\[object\]")

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    """断言相等并打印一行结果。"""
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: got={got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def _load_api() -> dict[str, object]:
    """读取 api.json；缺失时按服务器同款规则补建一次。"""
    path = ROOT / "src" / "ui_mcp" / "data" / "api.json"
    if not path.exists():
        from ui_mcp.build import build

        build(root=ROOT)
    return json.loads(path.read_text(encoding="utf-8"))


def _is_event_text_bad(type_text: str) -> bool:
    """事件类型是否退化成裸 Callable / ``Callable[[object], None]``。"""
    return bool(
        _BARE_CALLABLE_RE.search(type_text)
        or _OBJECT_CALLABLE_RE.search(type_text)
    )


# ---------------------------------------------------------------------------
print("=== 索引：输入组件事件白名单 ===")
api = _load_api()
components: list[dict[str, object]] = list(api["components"])  # type: ignore[arg-type]
input_entries = [
    entry
    for entry in components
    if entry.get("pattern") in ("observable", "static")
    and "input" in (entry.get("categories") or [])
]
checked_names = {str(entry["name"]) for entry in input_entries}
for extra in ("Calendar", "Menu"):
    entry = next(
        (item for item in components if item.get("name") == extra), None
    )
    if entry is not None:
        input_entries.append(entry)
        checked_names.add(extra)

unknown_component = sorted(checked_names - set(WHITELIST))
check("所有被检组件都在白名单里", unknown_component, [])
missing_component = sorted((set(WHITELIST) - {"Segment", "SelectOption", "ImagePicker"}) - checked_names)
check("白名单里的组件都存在", missing_component, [])

name_mismatches: list[str] = []
type_mismatches: list[str] = []
missing_events: list[str] = []
bare_types: list[str] = []
for entry in input_entries:
    comp_name = str(entry["name"])
    expected = WHITELIST.get(comp_name, {})
    actual_events = {
        str(event["name"]): str(event["type"])
        for event in (entry.get("events") or [])
    }
    for event_name, event_type in actual_events.items():
        if _is_event_text_bad(event_type):
            bare_types.append(f"{comp_name}.{event_name}: {event_type}")
        if event_name not in expected:
            name_mismatches.append(f"{comp_name}.{event_name}")
        elif expected[event_name] != event_type:
            type_mismatches.append(
                f"{comp_name}.{event_name}: {event_type} != {expected[event_name]}"
            )
    for event_name in expected:
        if event_name not in actual_events:
            missing_events.append(f"{comp_name}.{event_name}")

check("无白名单外的新增事件名", name_mismatches, [])
check("事件签名与白名单一致", type_mismatches, [])
check("白名单事件均存在", missing_events, [])
check("输入组件无裸 Callable / Callable[[object]]", bare_types, [])

# 全局再扫一遍事件与函数参数，防止新裸 Callable 从非 input 组件混进来。
global_bare: list[str] = []
for bucket in ("components", "functions", "types"):
    for entry in api[bucket]:  # type: ignore[arg-type]
        for event in (entry.get("events") or []):
            if _is_event_text_bad(str(event["type"])):
                global_bare.append(
                    f"{entry['name']}.{event['name']}: {event['type']}"
                )
        for arg in (entry.get("args") or entry.get("properties") or []):
            if isinstance(arg, dict) and _is_event_text_bad(str(arg.get("type", ""))):
                global_bare.append(
                    f"{entry['name']}.{arg.get('name')}: {arg.get('type')}"
                )
check("整个索引无裸 Callable 注解", global_bare, [])

# ---------------------------------------------------------------------------
print("\n=== 必备 on_change 契约 ===")
by_name = {str(entry["name"]): entry for entry in components}
for required in REQUIRED_ON_CHANGE:
    entry = by_name.get(required, {})
    events = {
        str(event["name"]): str(event["type"])
        for event in (entry.get("events") or [])
    }
    check(
        f"{required} 具备 on_change",
        events.get("on_change"),
        WHITELIST[required]["on_change"],
    )

# ---------------------------------------------------------------------------
print("\n=== 派发行为：主回调 + 旧别名都收到同一个新值 ===")
seen: list[object] = []
inp = Input(on_change=seen.append)
inp._apply_change(SimpleNamespace(data="hello", control=inp))
inp._emit_change()
check("Input on_change 收到 str", (inp.value, seen), ("hello", ["hello"]))

seen.clear()
box = Checkbox(on_change=seen.append)
box._apply_change(SimpleNamespace(control=SimpleNamespace(value=True)))
check("Checkbox on_change 收到 bool 且值只写一次", (box.value, seen), (True, [True]))

seen.clear()
group = CheckboxGroup(options=["a", "b"])
group.on_change = lambda picked: seen.append(list(picked))
group._apply_change("a", True)
group._emit_change()
check("CheckboxGroup on_change 收到 list[str]", (group.value, seen), (["a"], [["a"]]))
group.select_all(True)
check("CheckboxGroup select_all 也广播全选列表", seen[-1], ["a", "b"])

seen.clear()
switch_changes: list[object] = []
sw = Switch(on_change=seen.append, on_toggle=switch_changes.append)
sw._write_value(True)
check(
    "Switch on_change / on_toggle 同时触发且值一致",
    (sw.value, seen, switch_changes),
    (True, [True], [True]),
)

seen.clear()
slider_old: list[object] = []
sl = Slider(min=0, max=10, on_change=seen.append, on_value_change=slider_old.append)
sl._apply_change(SimpleNamespace(data="4.5", control=SimpleNamespace(value=None)))
check(
    "Slider on_change / on_value_change 同时触发",
    (sl.value, seen, slider_old),
    (4.5, [4.5], [4.5]),
)

seen.clear()
range_old: list[object] = []
rs = RangeSlider(
    min=0,
    max=10,
    start_value=2,
    end_value=8,
    on_change=seen.append,
    on_value_change=lambda low, high: range_old.append((low, high)),
)
rs._on_change(
    SimpleNamespace(control=SimpleNamespace(start_value="3", end_value="7"))
)
check(
    "RangeSlider on_change 收到二元组，旧别名收两参数",
    (seen, range_old),
    ([(3.0, 7.0)], [(3.0, 7.0)]),
)

seen.clear()
radio_old: list[object] = []
rd = Radio(options=["a", "b"], on_change=seen.append, on_select=radio_old.append)
rd._apply_change(SimpleNamespace(control=SimpleNamespace(value="a")))
rd._emit()
check(
    "Radio on_change / on_select 同时触发",
    (rd.value, seen, radio_old),
    ("a", ["a"], ["a"]),
)

seen.clear()
event_seen: list[object] = []
sb = SelectBox(
    options=["北京", "上海"],
    on_change=seen.append,
    on_change_event=event_seen.append,
)
select_event = SimpleNamespace(control=SimpleNamespace(value="北京"))
sb._apply_change(select_event)
check("SelectBox on_change 收到值而非事件", (sb.value, seen), ("北京", ["北京"]))
check("SelectBox on_change_event 保留原始事件", event_seen, [select_event])

seen.clear()
seg_events: list[object] = []
seg = SegmentedButton(
    options=["日", "周"],
    selected={"日"},
    on_change=seen.append,
    on_change_event=seg_events.append,
)
seg_event = SimpleNamespace(data=["周"], control=seg)
seg._apply_change(seg_event)
check("SegmentedButton on_change 收到 set[str]", (seg.selected, seen), ({"周"}, [{"周"}]))
check(
    "SegmentedButton on_change_event 保留原始事件",
    len(seg_events) == 1 and seg_events[0] is seg_event,
    True,
)

new_seen: list[object] = []
old_seen: list[object] = []
data = [TransferItem("a", "A")]
tr_new = Transfer(data_source=data, target_keys=[], on_change=new_seen.append)
tr_new.move_keys(["a"], "right")
tr_old = Transfer(
    data_source=[TransferItem("a", "A")],
    target_keys=[],
    on_change=lambda keys, direction, moved: old_seen.append(
        (keys, direction, moved)
    ),
)
tr_old.move_keys(["a"], "right")
check("Transfer 新单参 on_change 收到 target_keys", new_seen, [["a"]])
check("Transfer 旧三参签名仍兼容", old_seen, [(["a"], "right", ["a"])])

seen.clear()
cal_old: list[object] = []
cal = Calendar(on_change=seen.append, on_select=cal_old.append)
day = datetime.date(2026, 1, 2)
cal.select(day)
check(
    "Calendar on_change / on_select 同时触发",
    (seen, cal_old),
    ([day], [day]),
)

seen.clear()
menu_old: list[object] = []
menu = Menu(
    items=[MenuItem("home", "Home")],
    selected_key="other",
    on_change=seen.append,
    on_select=menu_old.append,
)
menu._activate("home")
check(
    "Menu on_change 收到 selected_key，on_select 保留 MenuItem",
    (menu.selected_key, seen, [item.key for item in menu_old]),
    ("home", ["home"], ["home"]),
)

# 其余组件只断言具备契约字段，不重复造事件。
for cls in (NumberInput, DateInput, DateTimeInput, ColorPicker, Rating, Cascader, MultiSelect, FilePicker):
    check(f"{cls.__name__} 声明 on_change 字段", "on_change" in cls.__annotations__, True)

print(
    f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
    f"  (passed={_passed})"
)
if _fails:
    for line in _fails:
        print("  -", line)
    sys.exit(1)
