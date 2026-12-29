"""FormRow 必填标记的纯逻辑单测（不需要窗口）。

覆盖：必填星号拆成独立控件后与标签文字竖直居中、星号下移量、标签列宽度 / 对齐
不变、补冒号规则、FormRow 横排与纵排都走同一份 field_label。

用法::

    python scripts/_form_row_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import flet as ft

from ui.input.date_input import DateInput
from ui.input.input import REQUIRED_MARK_OFFSET, Label, field_label
from ui.input.multi_select import MultiSelect
from ui.layout.form_row import FormRow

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


def section(title: str) -> None:
    print(f"\n== {title} ==")


section("必填星号：独立控件 + 竖直居中")
row = field_label("项目名称", required=True, width=96)
check("必填标签返回行容器", isinstance(row, ft.Row), True)
check("标签列宽度不变", row.width, 96)
check("整行竖直居中", row.vertical_alignment, ft.CrossAxisAlignment.CENTER)
check("整行右对齐", row.alignment, ft.MainAxisAlignment.END)
mark, text = row.controls
check("星号是独立容器", isinstance(mark, ft.Container), True)
check("星号字色走 ERROR", mark.content.color, ft.Colors.ERROR)
check("星号与文案之间无额外间距", row.spacing, 0)
offset = mark.offset
check(
    "星号按自身高度向下微调",
    isinstance(offset, ft.Offset)
    and offset.x == 0.0
    and offset.y == REQUIRED_MARK_OFFSET,
    True,
)
check("下移量落在合理范围", 0 < REQUIRED_MARK_OFFSET <= 0.2, True)
check("文案补齐全角冒号", text.value, "项目名称：")
check("文案允许宽松伸缩", (text.expand, text.expand_loose), (1, True))
check("文案与星号同字号", (text.size, mark.content.size), (14, 14))

section("冒号与对齐规则")
check(
    "自带冒号不重复",
    field_label("名称：", required=True, width=96).controls[1].value,
    "名称：",
)
check(
    "自带半角冒号不重复",
    field_label("名称:", required=True, width=96).controls[1].value,
    "名称:",
)
check(
    "结尾空白先裁掉",
    field_label("名称  ", required=True, width=96).controls[1].value,
    "名称：",
)
check(
    "左对齐标签仍贴左",
    field_label("名称", required=True, width=96, align=ft.TextAlign.START).alignment,
    ft.MainAxisAlignment.START,
)
check(
    "居中标签整组居中",
    field_label("名称", required=True, width=96, align=ft.TextAlign.CENTER).alignment,
    ft.MainAxisAlignment.CENTER,
)

section("纵排标签：不锁宽度、不补冒号")
stacked = field_label(
    "提交说明", required=True, width=None, align=ft.TextAlign.START, colon=False
)
check("纵排返回紧凑行", isinstance(stacked, ft.Row) and stacked.tight is True, True)
check("纵排不锁宽度", stacked.width, None)
check("纵排文案不补冒号", stacked.controls[1].value, "提交说明")
check("纵排文案不伸缩", stacked.controls[1].expand, None)
check("纵排仍然竖直居中", stacked.vertical_alignment, ft.CrossAxisAlignment.CENTER)

section("非必填标签保持原有单 Text")
plain = field_label("仓库地址", width=96)
check("非必填仍是 ft.Text", isinstance(plain, ft.Text), True)
check("非必填不产生星号", [s.text for s in plain.spans], ["仓库地址", "："])
check("非必填宽度保持", plain.width, 96)
check("非必填右对齐保持", plain.text_align, ft.TextAlign.END)

section("FormRow 两种排布都走同一份必填标签")
horizontal = FormRow(label="项目名称", required=True, control=ft.TextField())
h_label = horizontal._label()
check("横排标签是必填行", isinstance(h_label, ft.Row), True)
check("横排标签宽度取 FORM_LABEL_WIDTH", h_label.width, 96)
check("横排标签竖直居中", h_label.vertical_alignment, ft.CrossAxisAlignment.CENTER)

vertical = FormRow(
    label="提交说明", required=True, vertical=True, control=ft.TextField(multiline=True)
)
v_label = vertical._label()
check("纵排标签是必填行", isinstance(v_label, ft.Row), True)
check("纵排标签不锁宽度", v_label.width, None)
check("纵排标签仍然竖直居中", v_label.vertical_alignment, ft.CrossAxisAlignment.CENTER)

section("横排标签槽：单行与字段同中线，多行不被裁切")
base = Label(label="开始日期", label_width=96)
slot = base.label_slot(vertical=False, height=32)
check("横向标签包进居中槽", isinstance(slot, ft.Container), True)
check("用 min_height 而非固定高度（长标签可撑开）", (slot.min_height, slot.height), (32, None))
check("槽内 Row 紧凑并竖直居中", (slot.content.tight, slot.content.vertical_alignment), (True, ft.CrossAxisAlignment.CENTER))
check("槽内保留原标签控件", isinstance(slot.content.controls[0], ft.Text), True)
check("纵向排版原样返回标签", isinstance(base.label_slot(vertical=True, height=32), ft.Text), True)

for name, widget, field_height in (
    ("DateInput", DateInput(label="开始日期"), 32.0),
    ("MultiSelect", MultiSelect(label="常驻城市"), 32.0),
):
    wrapped = widget._with_label(ft.Container(height=32), vertical=False, fill=False)
    label_slot = wrapped.controls[0]
    check(f"{name} 横排标签走居中槽", isinstance(label_slot, ft.Container), True)
    check(f"{name} 槽高对齐字段高度", label_slot.min_height, field_height)
    check(f"{name} 槽内标签竖直居中", label_slot.content.vertical_alignment, ft.CrossAxisAlignment.CENTER)
    check(f"{name} 外层保持顶对齐（流内展开不把标签拉到整列中线）", wrapped.vertical_alignment, ft.CrossAxisAlignment.START)

if _fails:
    print(f"\n{len(_fails)} 项失败：")
    for fail in _fails:
        print(f"  - {fail}")
    sys.exit(1)
print(f"\n全部 {_passed} 项通过")
