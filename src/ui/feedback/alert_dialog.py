"""AlertDialog 确认对话框。

用在**必须被回答**的地方：删除前确认、离开未保存的表单、权限申请。它盖住页面、
挡住背后的操作，用户只能选「取消」或「确定」—— 这正是它与轻提示的分界。

用法::

    AlertDialog(
        title="删除这 3 个组件？",
        msg="删除后无法恢复。",
        style_type=StyleType.ERROR,   # 标题与确定按钮同时转红
        on_yes_click=lambda e: remove(),
        on_no_click=lambda e: log("取消"),
    ).show(page)

设计取舍
--------
- **图标与标题成组，正文独立成段**：语义图标用 40px 淡底圆章承托，标题保持
  正文色；不把整条标题染成警告带，长文案更容易读。
- **图标是可选的**：``style_type=DEFAULT`` 不画图标 —— 只是问一句「确定吗」时，
  一个感叹号会把语气升级成事故。
- **确定按钮跟随语义**：成功、警告、信息与错误分别使用对应强调色，避免红色警告
  旁边出现一个无关的蓝色按钮。
- **区块只用留白分层**：标题、正文、操作区不画分隔线，让信息与决策自然衔接。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import field
from typing import Any

import flet as ft

from ui.core.constants import StyleType
from ui.core.i18n import t
from ui.core.spec import Api, Example, Spec, caption, info, run, tip, warn
from ui.core.theme import themed
from ui.core.tokens import (
    CONTROL_HEIGHT,
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    ThemeModeColors,
    hairline,
    scrim,
)
from ui.input.button import Button
from ui.input.input import Input

from ._look import icon_chip, soft

__all__ = ["AlertDialog", "show_alert_dialog"]

#: 对话框圆角与操作按钮高度
BORDER_RADIUS = RADIUS["xl"]
ACTION_HEIGHT = CONTROL_HEIGHT["md"]
#: 语义图标的底座与图标尺寸
ICON_BOX = SPACE["10"]
ICON_SIZE_DIALOG = ICON_SIZE["2xl"]


def _action_style() -> ft.ButtonStyle:
    """操作按钮的内边距。

    每次现造一份：两个按钮各自往样式副本里补默认值，互不共享可变对象
    （取消按钮长出确定的底色就是共用一份样式所致）。
    """
    return ft.ButtonStyle(
        padding=ft.Padding.symmetric(horizontal=SPACE["4"], vertical=0)
    )


def _title_chip(style_type: StyleType, colors: ThemeModeColors) -> ft.Container:
    """标题区的语义图标底座：当前档 ``theme_mode`` 的淡底 + 实色图标。"""
    return ft.Container(
        width=ICON_BOX,
        height=ICON_BOX,
        bgcolor=soft(style_type, colors),
        border_radius=RADIUS["full"],
        alignment=ft.Alignment.CENTER,
        content=icon_chip(style_type, size=ICON_SIZE_DIALOG, colors=colors),
    )


@ft.control
class AlertDialog(ft.AlertDialog):
    title: ft.Control | str | None = None
    msg: ft.StrOrControl = ""
    on_yes_click: Callable[[ft.ControlEvent], None] | None = None
    on_no_click: Callable[[ft.ControlEvent], None] | None = None
    style_type: StyleType = field(default_factory=lambda: StyleType.DEFAULT)

    def init(self) -> None:
        self._content_left = SPACE["6"]
        if self.actions_padding is None:
            self.actions_padding = ft.Padding.only(
                left=SPACE["6"],
                right=SPACE["6"],
                top=0,
                bottom=SPACE["5"],
            )
        if self.action_button_padding is None:
            self.action_button_padding = ft.Padding.symmetric(
                horizontal=SPACE["1"], vertical=0
            )
        if self.actions_overflow_button_spacing is None:
            self.actions_overflow_button_spacing = SPACE["2"]
        # 遮罩沿用框架的 scrim 角色，跟随主题而不是固定叠一层黑纱。
        if self.barrier_color is None:
            self.barrier_color = scrim(0.45)
        #: 对话框与窗口边缘的最小距离。写 0 时窄窗口下对话框会直接贴住窗口边。
        if self.inset_padding is None:
            self.inset_padding = ft.Padding.symmetric(
                horizontal=SPACE["8"], vertical=SPACE["6"]
            )
        if self.actions_alignment is None:
            self.actions_alignment = ft.MainAxisAlignment.END
        if self.bgcolor is None:
            self.bgcolor = ft.Colors.SURFACE_CONTAINER_LOWEST
        if self.elevation is None:
            self.elevation = 2
        if self.shape is None:
            self.shape = ft.RoundedRectangleBorder(
                radius=BORDER_RADIUS,
                side=hairline(),
            )

        # 自带标题才换成图标标题区；调用方传控件时保留原生标题的内边距
        if isinstance(self.title, str):
            if self.title_padding is None:
                self.title_padding = 0
            self.build_title(self.title)
        if self.content is None:
            # 只有自带的正文才去掉原生内边距：调用方传 content 时保留 24px 的默认留白
            if self.content_padding is None:
                self.content_padding = 0
            self.build_content()
        if len(self.actions) == 0:
            self.build_actions()

    # ------------------------------------------------------------------
    # 拼装
    # ------------------------------------------------------------------

    def build_title(self, title: str) -> None:
        """标题区：语义图标 + 20px 半粗标题，不铺整条彩色背景。"""
        controls: list[ft.Control] = []
        if self.style_type != StyleType.DEFAULT:
            controls.append(
                # 语义图标的淡底与图标色按当前 theme_mode 取：对话框实例通常早于
                # 显示而构造，包一层随主题重绘的节点，显示时就是当下这档的颜色。
                themed(lambda colors: _title_chip(self.style_type, colors))
            )
            self._content_left += ICON_BOX + SPACE["3"]
        controls.append(
            ft.Text(
                title,
                size=FONT_SIZE["headline"],
                weight=FONT_WEIGHT["semibold"],
                color=ft.Colors.ON_SURFACE,
                expand=True,
            )
        )

        self.title = ft.Container(
            content=ft.Row(
                controls=controls,
                spacing=SPACE["3"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.only(
                left=SPACE["6"],
                right=SPACE["6"],
                top=SPACE["6"],
                bottom=SPACE["3"],
            ),
        )

    def build_content(self) -> None:
        """正文：独立成段，有语义图标时与标题文字左对齐。"""
        if isinstance(self.msg, str):
            body: ft.Control = ft.Text(
                self.msg,
                size=FONT_SIZE["body"],
                color=ft.Colors.ON_SURFACE_VARIANT,
            )
        else:
            body = self.msg

        self.content = ft.Container(
            content=body,
            padding=ft.Padding.only(
                left=self._content_left,
                right=SPACE["6"],
                top=0,
                bottom=SPACE["6"],
            ),
        )

    def build_actions(self) -> None:
        """取消在左、确定在右。确定按钮的配色跟随 style_type。"""
        self.actions = []

        if self.on_no_click is not None:
            self.actions.append(
                Button(
                    content=ft.Text(t("ui.common.cancel")),
                    height=ACTION_HEIGHT,
                    style=_action_style(),
                    on_click=self._on_no_click,
                )
            )
        if self.on_yes_click is not None:
            self.actions.append(
                Button(
                    content=ft.Text(t("ui.common.ok")),
                    height=ACTION_HEIGHT,
                    style=_action_style(),
                    on_click=self._on_yes_click,
                    style_type=(
                        StyleType.PRIMARY
                        if self.style_type == StyleType.DEFAULT
                        else self.style_type
                    ),
                )
            )

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------

    def _on_yes_click(self, e: ft.ControlEvent) -> None:
        if self.on_yes_click is not None:
            self.on_yes_click(e)
        self.close(e.page)

    def _on_no_click(self, e: ft.ControlEvent) -> None:
        if self.on_no_click is not None:
            self.on_no_click(e)
        self.close(e.page)

    def show(self, page: ft.Page) -> None:
        """打开对话框。同一个实例要先关掉才能再次 show。"""
        page.show_dialog(self)

    def close(self, page: ft.Page) -> None:
        """关闭本对话框（只动这一层，不影响回调里新开的对话框）。"""
        self.open = False
        page.update()


def show_alert_dialog(page: ft.Page, alert_dialog: ft.AlertDialog) -> None:
    """把任意 ``ft.AlertDialog`` 以模态方式打开（点遮罩不关闭）。"""
    alert_dialog.modal = True
    page.show_dialog(alert_dialog)


# ---------------------------------------------------------------------------
# 示例
# ---------------------------------------------------------------------------


@ft.component
def _confirm() -> ft.Control:
    """最普通的确认：一句话 + 取消 / 确定，返回值写回按钮下方。"""
    page = ft.context.page
    result, set_result = ft.use_state("")

    def open_dialog(_e: Any) -> None:
        AlertDialog(
            title="保存并退出？",
            msg="「组件文档」还有 2 处修改没有发布，退出后会保留为草稿。",
            on_yes_click=lambda _ev: set_result("已保存并退出"),
            on_no_click=lambda _ev: set_result("留在当前页"),
        ).show(page)

    return ft.Column(
        spacing=12,
        controls=[
            Button(
                "打开确认框",
                style_type=StyleType.PRIMARY,
                plain=True,
                on_click=open_dialog,
            ),
            caption(
                result or "点按钮：图标与标题成组，正文独立成段，底部「取消 / 确定」。"
            ),
        ],
    )


@ft.component
def _danger() -> ft.Control:
    """危险操作：style_type=ERROR 时图标与确定按钮一起转红。"""
    page = ft.context.page
    result, set_result = ft.use_state("")

    def open_dialog(_e: Any) -> None:
        AlertDialog(
            title="删除这 3 个组件？",
            msg="删除后无法恢复，引用它们的页面会显示为空白。",
            style_type=StyleType.ERROR,
            on_yes_click=lambda _ev: set_result("已删除 3 个组件"),
            on_no_click=lambda _ev: set_result("已取消"),
        ).show(page)

    return ft.Column(
        spacing=12,
        controls=[
            Button(
                "打开危险确认",
                style_type=StyleType.ERROR,
                plain=True,
                on_click=open_dialog,
            ),
            caption(
                result
                or "红色只出现在图标底座、图标和确定按钮上：整框染红会让人先看见颜色，"
                "后看见字。"
            ),
        ],
    )


def _export_body() -> ft.Control:
    """「导出为 CSV」的正文：四行摘要。

    ``tight=True`` 是必须的：对话框的正文槽位会把剩余高度全部给出来，
    不收紧的 Column 会一路把对话框撑到窗口边。
    """
    return ft.Column(
        spacing=SPACE["2"] + 2,
        tight=True,
        controls=[
            ft.Text(
                "导出范围",
                size=FONT_SIZE["small"],
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
            _fact(ft.Icons.TABLE_ROWS_OUTLINED, "当前页 · 第 3 页"),
            _fact(ft.Icons.TAG_OUTLINED, "共 128 行，含表头"),
            _fact(ft.Icons.DESCRIPTION_OUTLINED, "组件清单-2026-11-06.csv"),
        ],
    )


@ft.component
def _custom_content() -> ft.Control:
    """自定义正文：传 content 就完全接管中间那块，msg 不再生效。"""
    page = ft.context.page
    result, set_result = ft.use_state("")

    def open_dialog(_e: Any) -> None:
        AlertDialog(
            title="导出为 CSV",
            content=_export_body(),
            on_yes_click=lambda _ev: set_result("文件已开始下载"),
            on_no_click=lambda _ev: set_result("已取消导出"),
        ).show(page)

    return ft.Column(
        spacing=12,
        controls=[
            Button("打开自定义正文", plain=True, on_click=open_dialog),
            caption(
                result or "content 接管中间那块：组件保留 24px 原生留白，正文按自己的排布组织。"
            ),
        ],
    )


@ft.component
def _form() -> ft.Control:
    """表单式正文：自定义操作文案，并在回调里显式关闭。"""
    page = ft.context.page
    result, set_result = ft.use_state("")
    # 框架 Input 是 @ft.component：必须在组件渲染期调用 .ui()，不能在 on_click
    # 事件回调里现调（那里没有 renderer 上下文，会抛 RuntimeError）。这里在
    # _form 渲染时先把两个输入框构建好，点按钮时只负责塞进新的 AlertDialog。
    email = Input(label="工作邮箱", hint_text="name@company.com", width=250)
    name = Input(label="显示名称", hint_text="例如：林默", width=250)
    email_ui = email.ui(
        prefix=ft.Icon(
            ft.Icons.MAIL_OUTLINE,
            size=ICON_SIZE["md"],
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
    )
    name_ui = name.ui(
        prefix=ft.Icon(
            ft.Icons.PERSON_OUTLINE,
            size=ICON_SIZE["md"],
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
    )

    def open_dialog(_e: Any) -> None:
        def send_invite(e: Any) -> None:
            set_result("邀请已发送")
            dialog.close(e.page)

        def cancel(e: Any) -> None:
            set_result("已取消邀请")
            dialog.close(e.page)

        dialog = AlertDialog(
            title="邀请成员",
            content=ft.Container(
                max_width=420,
                height=200,
                content=ft.Column(
                    spacing=SPACE["3"],
                    controls=[
                        ft.Text(
                            "填写工作邮箱，对方会收到加入「组件文档」的邀请。",
                            size=FONT_SIZE["body"],
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                        email_ui,
                        name_ui,
                    ],
                ),
            ),
            actions=[
                Button("取消", on_click=cancel),
                Button(
                    "发送邀请",
                    style_type=StyleType.PRIMARY,
                    on_click=send_invite,
                ),
            ],
        )
        dialog.show(page)

    return ft.Column(
        spacing=12,
        controls=[
            Button("打开邀请表单", plain=True, on_click=open_dialog),
            caption(
                result or "正文可以放表单；自定义 actions 后由按钮回调决定何时关闭。"
            ),
        ],
    )


@ft.component
def _scrollable() -> ft.Control:
    """长正文：正文内部滚动，操作区始终留在可见区域。"""
    page = ft.context.page
    result, set_result = ft.use_state("")

    def open_dialog(_e: Any) -> None:
        AlertDialog(
            title="服务条款更新",
            content=ft.Container(
                max_width=420,
                height=260,
                content=ft.Column(
                    spacing=SPACE["3"],
                    scroll=ft.ScrollMode.AUTO,
                    controls=[
                        ft.Text(
                            "本次更新将于 2026 年 12 月 1 日生效。继续使用即表示你同意以下变化。",
                            size=FONT_SIZE["body"],
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                        _section(
                            "1. 数据存储",
                            "文档草稿会保留 30 天。期间可随时恢复，超过期限后自动清理。",
                        ),
                        _section(
                            "2. 团队协作",
                            "管理员可查看成员的操作记录，并统一管理外部访客的访问权限。",
                        ),
                        _section(
                            "3. 服务可用性",
                            "计划维护会提前 24 小时通知，维护期间仍可查看和导出已有文档。",
                        ),
                        _section(
                            "4. 联系与支持",
                            "如对更新内容有疑问，可通过帮助中心联系团队，我们会在一个工作日内回复。",
                        ),
                    ],
                ),
            ),
            on_yes_click=lambda _ev: set_result("已同意更新"),
            on_no_click=lambda _ev: set_result("稍后处理"),
        ).show(page)

    return ft.Column(
        spacing=12,
        controls=[
            Button("打开长正文", plain=True, on_click=open_dialog),
            caption(result or "正文内部滚动，底部操作区不会被一起滚走。"),
        ],
    )


def _section(title: str, body: str) -> ft.Control:
    return ft.Column(
        spacing=SPACE["1"],
        controls=[
            ft.Text(title, size=FONT_SIZE["body"], weight=FONT_WEIGHT["semibold"]),
            ft.Text(body, size=FONT_SIZE["body"], color=ft.Colors.ON_SURFACE_VARIANT),
        ],
    )


def _fact(icon: ft.IconData, text: str) -> ft.Control:
    return ft.Row(
        spacing=SPACE["2"],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.Icon(icon, size=16, color=ft.Colors.PRIMARY),
            ft.Text(text, size=FONT_SIZE["body"], color=ft.Colors.ON_SURFACE),
        ],
    )


_CONFIRM_CODE = """from ui.core.constants import StyleType
from ui.feedback import AlertDialog

AlertDialog(
    title="保存并退出？",
    msg="还有 2 处修改没有发布，退出后会保留为草稿。",
    on_yes_click=lambda e: save_and_exit(),
    on_no_click=lambda e: None,       # 不传则不显示「取消」
).show(page)

# 危险操作：图标与确定按钮同时转红
AlertDialog(
    title="删除这 3 个组件？",
    msg="删除后无法恢复。",
    style_type=StyleType.ERROR,
    on_yes_click=lambda e: remove(),
    on_no_click=lambda e: None,
).show(page)"""


SPEC = Spec(
    name="AlertDialog",
    summary="必须被回答的确认框：挡住页面，只在「取消 / 确定」之间二选一。",
    definition=(
        "AlertDialog 处理的是「停下来做决定」：删除前确认、离开未保存的表单、"
        "权限申请。它盖住整页、拦住背后的点击，所以一屏里同时只该有一个。"
        "凡是可以用一句话说清、且不需要用户回应的反馈，都不该升级成对话框 —— "
        "用 Message 或 Notification，别用模态换一次点击。"
    ),
    anatomy=[
        (
            "容器",
            (
                "12px 圆角 + 1px 细描边 + 浅投影，表面与页面保持同一族。标题、"
                "正文、操作区各自留白，不靠整块染色制造层级。"
            ),
        ),
        (
            "标题区",
            (
                "语义类型使用 40px 淡底圆章 + 24px 图标，标题为 20px 半粗正文色。"
                "DEFAULT 不画图标，只保留标题，语气更轻。"
            ),
        ),
        (
            "正文",
            (
                "14px 的次要色文字，一行说明「会发生什么」。有图标时与标题文字"
                "左对齐，长文案有完整阅读宽度。传 content 时这一整块由调用方接管，"
                "msg 不再生效；正文用 Column 时要设 tight=True，高度才跟着内容走。"
            ),
        ),
        (
            "操作区",
            (
                "操作区只用留白与正文分层，不画分隔线；右下角「取消 / 确定」，"
                "32px 高（与表单控件同一基线）。确定在右、取消在左，确认按钮完整跟随语义类型。"
            ),
        ),
        (
            "遮罩",
            (
                "半透明遮罩盖住背后的页面，挡住所有点击。默认点遮罩等于放弃"
                "（modal=False）；必须二选一时把它置 True。"
            ),
        ),
    ],
    when=[
        "删除、覆盖、退出这类不可逆或会丢数据的动作之前",
        "需要用户明确同意（权限、协议、付费）",
        "一个决定会改变后续流程，且必须留下「用户选了什么」",
    ],
    avoid=[
        "只是通知结果：用 Message，模态框会打断用户手上的事",
        "后台任务完成这类不需要立回应的消息：用 Notification",
        "一屏里连着弹第二个对话框：把两次确认合并成一次，或改成表单里的勾选",
    ],
    examples=[
        Example(
            "确认型",
            _confirm,
            hint="标题、正文、取消 / 确定；点完把结果写回按钮下方。",
            code=_CONFIRM_CODE,
        ),
        Example(
            "危险操作",
            _danger,
            hint="style_type=ERROR：图标与确定按钮一起转红。",
        ),
        Example(
            "自定义正文",
            _custom_content,
            hint="传 content 接管中间那块，用图标行列出影响范围。",
        ),
        Example(
            "表单正文",
            _form,
            hint="正文放输入框，actions 使用「取消 / 发送邀请」，回调里决定关闭时机。",
        ),
        Example(
            "长正文",
            _scrollable,
            hint="给正文固定高度并启用内部滚动，底部操作区保持可见。",
        ),
    ],
    api=[
        Api(
            "title",
            "str | Control | None",
            "None",
            "标题；传字符串时自动套上图标标题区",
        ),
        Api("msg", "str | Control", '""', "正文；只在没传 content 时生效"),
        Api(
            "style_type",
            "StyleType",
            "StyleType.DEFAULT",
            "语义类型，决定图标与确定按钮色",
        ),
        Api(
            "content",
            "Control | None",
            "None",
            "自定义正文；传了就忽略 msg，正文是 Column 时需设 tight=True",
        ),
        Api(
            "on_yes_click",
            "Callable[[ControlEvent], None] | None",
            "None",
            "点「确定」的回调；不传则不显示该按钮",
        ),
        Api(
            "on_no_click",
            "Callable[[ControlEvent], None] | None",
            "None",
            "点「取消」的回调；不传则不显示该按钮",
        ),
        Api("show(page)", "None", "—", "打开对话框（page.show_dialog）"),
        Api("close(page)", "None", "—", "关闭本对话框，只动这一层"),
        Api(
            "modal",
            "bool",
            "False",
            "为 True 时点遮罩不关闭；show_alert_dialog 会打开它",
        ),
        Api(
            "actions",
            "list[Control]",
            "[]",
            "直接给按钮行；非空时跳过内置的取消 / 确定",
        ),
        Api(
            "scrollable",
            "bool",
            "False",
            "为 True 时标题与正文一起滚动，操作区保持可见",
        ),
    ],
    notes=[
        tip(
            "按钮文案固定走语言包的「取消 / 确定」。要「删除」「稍后再说」这类"
            "动词，请自己传 actions —— 一旦 actions 非空，内置按钮就不再生成；"
            "自定义按钮需要在回调里调用 dialog.close(page)。"
        ),
        tip(
            "传 content 时高度也归调用方：对话框会把正文的剩余高度全部给出来，"
            "正文用 Column 时要设 tight=True，否则会一路撑到窗口边、把操作区推远。"
        ),
        info(
            "图标、图标底座与确定按钮共用 style_type：危险操作用 ERROR，三处会一起"
            "转红；成功、警告、信息也分别使用各自语义色。标题保持正文色，区块之间"
            "只用留白分层，对话框与窗口之间固定留 24/32 的内缩。"
        ),
        warn(
            "同一个 AlertDialog 实例不能连续 show 两次：page.show_dialog 对已打开的"
            "对话框会抛「Dialog is already opened」。每次打开请新建实例，或在 "
            "on_yes_click / on_no_click 里关掉它。"
        ),
    ],
    tags=("对话框", "弹窗", "确认", "dialog", "modal", "反馈"),
)


if __name__ == "__main__":
    run(SPEC)
