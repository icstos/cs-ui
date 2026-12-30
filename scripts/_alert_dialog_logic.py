"""AlertDialog 的布局、语义与调用方覆盖契约（不启窗口）。

用法::

    python scripts/_alert_dialog_logic.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import flet as ft

from _harness import build
from ui.core.constants import StyleType
from ui.core.tokens import (
    CONTROL_HEIGHT,
    FONT_SIZE,
    FONT_WEIGHT,
    RADIUS,
    SPACE,
    hairline,
    scrim,
)
from ui.feedback import AlertDialog
from ui.feedback._look import accent, feedback_style, soft
from ui.feedback.alert_dialog import (
    ACTION_HEIGHT,
    ICON_BOX,
    ICON_SIZE_DIALOG,
    _export_body,
    show_alert_dialog,
)
from ui.input.button import Button

_fails = 0
_passes = 0


def check(name: str, got: object, want: object) -> None:
    global _fails, _passes
    if got == want:
        _passes += 1
        print(f"PASS  {name}")
    else:
        _fails += 1
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def check_true(name: str, value: object) -> None:
    check(name, bool(value), True)


def make_dialog(style: StyleType = StyleType.DEFAULT, **kwargs: object) -> AlertDialog:
    return AlertDialog(
        title="保存并退出？",
        msg="还有 2 处修改没有发布，退出后会保留为草稿。",
        style_type=style,
        on_yes_click=lambda _e: None,
        on_no_click=lambda _e: None,
        **kwargs,
    )


print("=== 容器：表面、描边、阴影与内缩 ===")
basic = make_dialog()
check("使用最低层表面色", basic.bgcolor, ft.Colors.SURFACE_CONTAINER_LOWEST)
check("默认浅投影", basic.elevation, 2)
check("对话框圆角为 12px", basic.shape.radius, RADIUS["xl"])
check("对话框使用主题细描边", basic.shape.side, hairline())
check("遮罩使用主题 scrim", basic.barrier_color, scrim(0.45))
check(
    "窗口内缩为 32/24",
    basic.inset_padding,
    ft.Padding.symmetric(horizontal=SPACE["8"], vertical=SPACE["6"]),
)
check("操作区右对齐", basic.actions_alignment, ft.MainAxisAlignment.END)
check(
    "操作区内边距",
    basic.actions_padding,
    ft.Padding.only(
        left=SPACE["6"],
        right=SPACE["6"],
        top=0,
        bottom=SPACE["5"],
    ),
)
check(
    "操作按钮间距",
    basic.actions_overflow_button_spacing,
    SPACE["2"],
)

print()
print("=== 标题与正文：默认无图标，语义类型有图标 ===")
check("字符串标题被包装为容器", isinstance(basic.title, ft.Container), True)
check("标题槽位去掉原生内边距", basic.title_padding, 0)
header = basic.title.content
check("默认标题只有文字", len(header.controls), 1)
title = header.controls[0]
check("标题使用 20px", title.size, FONT_SIZE["headline"])
check("标题使用 semibold", title.weight, FONT_WEIGHT["semibold"])
check("标题保持正文色", title.color, ft.Colors.ON_SURFACE)
check("默认标题不铺语义底色", basic.title.bgcolor, None)
check(
    "标题区留白",
    basic.title.padding,
    ft.Padding.only(
        left=SPACE["6"],
        right=SPACE["6"],
        top=SPACE["6"],
        bottom=SPACE["3"],
    ),
)
check("默认正文左对齐标题", basic.content.padding.left, SPACE["6"])
check("正文右侧留白", basic.content.padding.right, SPACE["6"])
check("正文底部留白", basic.content.padding.bottom, SPACE["6"])
check("正文使用 14px", basic.content.content.size, FONT_SIZE["body"])
check(
    "正文使用次要前景色",
    basic.content.content.color,
    ft.Colors.ON_SURFACE_VARIANT,
)
check("正文不画分隔线", basic.content.border, None)

danger = make_dialog(StyleType.ERROR)
header = danger.title.content
check("语义标题有图标与文字两项", len(header.controls), 2)
chip = build(lambda: header.controls[0])  # 语义图标底座是随主题重绘的节点，渲染出本体
check("图标底座为 40px 方章", (chip.width, chip.height), (ICON_BOX, ICON_BOX))
check("图标底座为胶囊圆角", chip.border_radius, RADIUS["full"])
check("图标底座使用语义淡底", chip.bgcolor, soft(StyleType.ERROR))
check("图标底座内容居中", chip.alignment, ft.Alignment.CENTER)
check("语义图标为 24px", chip.content.size, ICON_SIZE_DIALOG)
check("语义图标使用强调文字色", chip.content.color, accent(StyleType.ERROR))
check(
    "有图标时正文与标题文字对齐",
    danger.content.padding.left,
    SPACE["6"] + ICON_BOX + SPACE["3"],
)

no_title = AlertDialog(
    msg="没有标题的正文",
    style_type=StyleType.ERROR,
    on_yes_click=lambda _e: None,
)
check("没有字符串标题时不生成图标", isinstance(no_title.title, ft.Container), False)
check("没有标题时正文不错误缩进", no_title.content.padding.left, SPACE["6"])

print()
print("=== 操作区：尺寸、顺序与语义映射 ===")
check("操作按钮使用 36px 高", ACTION_HEIGHT, CONTROL_HEIGHT["md"])
check("默认生成取消与确定两个按钮", len(basic.actions), 2)
cancel_action = build(lambda: basic.actions[0])
confirm_action = build(lambda: basic.actions[1])
check("左侧是取消按钮", cancel_action.content.value, "取消")
check("右侧是确定按钮", confirm_action.content.value, "确定")
for button in (cancel_action, confirm_action):
    check("操作按钮高度为 36", button.height, CONTROL_HEIGHT["md"])
    check(
        "操作按钮横向留白",
        button.style.padding,
        ft.Padding.symmetric(horizontal=SPACE["4"], vertical=0),
    )
check(
    "默认确定按钮使用主色",
    confirm_action.style.bgcolor[ft.ControlState.DEFAULT],
    ft.Colors.PRIMARY,
)

for style in (
    StyleType.PRIMARY,
    StyleType.INFO,
    StyleType.SUCCESS,
    StyleType.WARNING,
    StyleType.ERROR,
):
    dialog = make_dialog(style)
    action = build(lambda: dialog.actions[1])
    check(
        f"{style.value} 确定按钮跟随语义",
        action.style.bgcolor[ft.ControlState.DEFAULT],
        feedback_style(style).fill,
    )

only_yes = AlertDialog(title="继续？", on_yes_click=lambda _e: None)
check("不传取消回调时只显示确定", len(only_yes.actions), 1)
only_no = AlertDialog(title="继续？", on_no_click=lambda _e: None)
check("不传确定回调时只显示取消", len(only_no.actions), 1)
no_actions = AlertDialog(title="提示")
check("没有回调时不生成操作按钮", no_actions.actions, [])

print()
print("=== 自定义标题、正文与操作 ===")
custom_title = ft.Text("自定义标题")
custom_body = ft.Text("自定义正文")
custom_action = Button("自定义操作")
custom = AlertDialog(
    title=custom_title,
    content=custom_body,
    actions=[custom_action],
    on_yes_click=lambda _e: None,
)
check("自定义标题原样保留", custom.title is custom_title, True)
check("自定义标题保留原生内边距", custom.title_padding, None)
check("自定义正文原样保留", custom.content is custom_body, True)
check("自定义正文保留原生内边距", custom.content_padding, None)
check("自定义操作跳过内置按钮", custom.actions[0] is custom_action, True)
check("自定义操作时只保留一个动作", len(custom.actions), 1)

msg_control = ft.Text("控件正文")
with_msg_control = AlertDialog(title="标题", msg=msg_control)
check("msg 控件原样成为正文", with_msg_control.content.content is msg_control, True)

export_body = _export_body()
check("导出示例正文是 Column", isinstance(export_body, ft.Column), True)
check("导出示例正文收紧高度", export_body.tight, True)

print()
print("=== 调用方外壳覆盖 ===")
custom_shape = ft.RoundedRectangleBorder(radius=RADIUS["sm"])
custom_inset = ft.Padding.all(7)
custom_actions_padding = ft.Padding.all(9)
custom_button_padding = ft.Padding.all(3)
overridden = make_dialog(
    bgcolor=ft.Colors.SURFACE,
    elevation=0,
    shape=custom_shape,
    barrier_color=ft.Colors.BLACK,
    inset_padding=custom_inset,
    actions_padding=custom_actions_padding,
    action_button_padding=custom_button_padding,
    actions_alignment=ft.MainAxisAlignment.START,
    actions_overflow_button_spacing=3,
)
check("自定义表面色不被覆盖", overridden.bgcolor, ft.Colors.SURFACE)
check("自定义 elevation 不被覆盖", overridden.elevation, 0)
check("自定义形状不被覆盖", overridden.shape is custom_shape, True)
check("自定义遮罩不被覆盖", overridden.barrier_color, ft.Colors.BLACK)
check("自定义窗口内缩不被覆盖", overridden.inset_padding, custom_inset)
check("自定义操作区内边距不被覆盖", overridden.actions_padding, custom_actions_padding)
check(
    "自定义按钮内边距不被覆盖",
    overridden.action_button_padding,
    custom_button_padding,
)
check(
    "自定义操作对齐不被覆盖", overridden.actions_alignment, ft.MainAxisAlignment.START
)
check("自定义操作间距不被覆盖", overridden.actions_overflow_button_spacing, 3)

print()
print("=== 生命周期：回调、关闭与显示 ===")


class FakePage:
    def __init__(self) -> None:
        self.updates = 0
        self.shown: list[ft.AlertDialog] = []

    def update(self) -> None:
        self.updates += 1

    def show_dialog(self, dialog: ft.AlertDialog) -> None:
        self.shown.append(dialog)


page = FakePage()
seen: list[str] = []
interactive = AlertDialog(
    title="确认？",
    on_yes_click=lambda _e: seen.append("yes"),
    on_no_click=lambda _e: seen.append("no"),
)
event = SimpleNamespace(page=page)
interactive._on_yes_click(event)
check("确定回调先执行", seen, ["yes"])
check("确定后关闭对话框", interactive.open, False)
check("关闭触发页面更新", page.updates, 1)
interactive._on_no_click(event)
check("取消回调正常执行", seen, ["yes", "no"])

shown = AlertDialog(title="显示")
shown.show(page)
check("show 调用 page.show_dialog", page.shown[-1] is shown, True)
wrapped = AlertDialog(title="强制模态")
show_alert_dialog(page, wrapped)
check("show_alert_dialog 强制 modal", wrapped.modal, True)
check("show_alert_dialog 调用 page.show_dialog", page.shown[-1] is wrapped, True)

print()
print("==============================================")
print(f"{_passes} passed, {_fails} failed")
raise SystemExit(1 if _fails else 0)
