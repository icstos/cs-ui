"""状态标签 (Tag) —— 一枚静态的语义标签：分支名、状态、计数、可见性。

Tag 与 Chip 的分界
------------------
``Chip`` 是**可选的**：它背后有一个值、点一下会变，属于表单控件。
``Tag`` 是**只读的**：它只是把一段短文字染上语义色，点了什么也不会发生。
两者的 DOM 长得像，职责完全不同 —— 用 Chip 表示只读状态，用户会以为能点。

为什么不用 ``Text`` + ``Container`` 拼
--------------------------------------
拼一次很容易，拼十次就开始漂：底色一处 0.10 一处 0.12、文字一处用 ``OUTLINE``
一处用实色、圆角一处 6 一处 999。Tag 把"标签"这件事固定成四个决定：

1. **底色走 ``accent_soft``（12% 淡底）**，文字走 ``accent_text`` —— 同一个语义色
   的两档表达，不是"随便挑一个浅色 + 随便挑一个深色"。
2. **``OUTLINE`` 永远不参与**：它是边框角色，压在 12% 的淡底上只有 3:1 左右的
   对比度，读起来发灰。标签文字是**内容**，该用语义色的 text 档。
3. **高度跟着档位走，不写死**：内容行钉成图标档高（12/14），加上下内边距就是
   16/18；``dense`` 只换字号（11/12）与图标档，两档标签并排时高度差正好是
   "一档"，带不带图标也一样高。
4. **描边用同色 16%**，不是 ``OUTLINE_VARIANT``：灰描边套彩色底会把颜色"熄掉"，
   深色主题下尤其明显。

用法::

    Tag("main", role="info", icon=ft.Icons.ALT_ROUTE)
    Tag("3 个待推送", role="warning", dense=True)
    Tag("已推送", role="success", solid=True)   # 实底：用于必须一眼看到的极少数场合
"""

from __future__ import annotations

import flet as ft

from ui.core.spec import Api, Example, Spec, info, run, tip, warn
from ui.core.theme import themed
from ui.core.tokens import (
    ACCENT_ROLES,
    FONT_SIZE,
    FONT_WEIGHT,
    ICON_SIZE,
    RADIUS,
    SPACE,
    ThemeModeColors,
)

__all__ = ["Tag"]

#: 描边相对语义色的透明度。取 16% 而不是直接用淡底同色：比底色重一档才看得出
#: "有个边界"，但仍远低于实线 —— 标签不该比它标注的内容更抢眼。
EDGE = 0.16


def _role_of(role: str) -> str:
    """归一语气：未登记的角色退回 ``neutral``（拼错一个角色名不该报错）。"""
    return role if role in ACCENT_ROLES else "neutral"


def _build_tag(
    colors: ThemeModeColors,
    text: str,
    role: str,
    icon: ft.IconData | None,
    dense: bool,
    solid: bool,
    tooltip: str | None = None,
) -> ft.Container:
    """纯构造函数：给定一档 ``theme_mode`` 的配色配置，产出标签控件。

    底色 / 文字 / 描边三处颜色都从同一个 :class:`AccentTone` 取，所以浅色与
    深色各是一套自洽的组合，不会出现"深色底配浅色字"的串档。
    """
    tone = colors.tone(_role_of(role))
    size = FONT_SIZE["caption"] if dense else FONT_SIZE["small"]
    icon_size = ICON_SIZE["xs"] if dense else ICON_SIZE["sm"]
    fg = tone.on if solid else tone.text
    bg = tone.fill if solid else tone.soft

    # 不设 alignment：Container 一旦有 alignment，Flutter 会把它包进
    # 一层 Align，而 Align 在**有界**约束下会撑满可用宽度 —— 于是标签在
    # Wrap 里每枚都占满整行、在 Column 里变成一条横贯的色带。
    # 标签的天性就是"包住自己的文字"，垂直居中交给 Row 的 crossAxisAlignment。
    return ft.Container(
        bgcolor=bg,
        border_radius=RADIUS["full"],
        # 上下不对称：字体的上伸空间远大于下伸空间（x 字高的文字在行盒里天然
        # 偏下约 1px），上 1 下 3 把可见字形挪回胶囊中心。总量仍是 4。
        padding=ft.Padding(
            SPACE["2"] + 2 if not dense else SPACE["2"],
            1,
            SPACE["2"] + 2 if not dense else SPACE["2"],
            3,
        ),
        border=None if solid else ft.Border.all(1, ft.Colors.with_opacity(EDGE, tone.text)),
        tooltip=tooltip,
        content=ft.Row(
            spacing=SPACE["1"],
            tight=True,
            # 行盒钉成图标档高：文字行高压到 1.0 后（11/12）比图标（12/14）矮，
            # 不钉的话带图标的标签会比同排纯文字标签高一截。
            height=icon_size,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                *(
                    [ft.Icon(icon, size=icon_size, color=fg)]
                    if icon is not None
                    else []
                ),
                ft.Text(
                    text,
                    size=size,
                    weight=FONT_WEIGHT["medium"],
                    color=fg,
                    no_wrap=True,
                    # 行盒压到 1 个字号（浏览器与 Material 标签的通行值）。跟着
                    # 字体自然行高走时上伸空间全堆在字形上方，文字看着往圆底坠。
                    style=ft.TextStyle(height=1.0),
                ),
            ],
        ),
    )


def Tag(
    text: str = "",
    role: str = "neutral",
    icon: ft.IconData | None = None,
    dense: bool = False,
    solid: bool = False,
    tooltip: str | None = None,
) -> ft.Control:
    """一枚只读的语义标签。

    Args:
        text: 标签文字。首位置参数传字符串也可以（``Tag("main")``）。
        role: 语气，取 :data:`ui.core.tokens.ACCENT_ROLES`；未知值退回 ``neutral``。
        icon: 文字左侧的小图标。图标与文字同色，尺寸跟 ``dense`` 走。
        dense: 紧凑档：字号 11、图标 12、左右 8px。用于卡片内的标签行。
        solid: 实底档：实底打底 + 实底前景文字。只在必须一眼
            看到时才用 —— 一屏超过两枚实底标签就变成"到处在喊"。
        tooltip: 悬停提示文案；标签本身放不下完整说明时补一句。

    Returns:
        随 ``theme_mode`` 自动重绘的控件节点：浅色 / 深色各自取该档配色。
    """
    return themed(
        lambda colors: _build_tag(colors, text, role, icon, dense, solid, tooltip)
    )


# ---------------------------------------------------------------------------
# 示例
# ---------------------------------------------------------------------------
@ft.component
def _roles() -> ft.Control:
    """八种语气并排：同一份视觉重量，只有色相不同。"""
    return ft.Column(
        spacing=SPACE["3"],
        controls=[
            ft.Row(
                spacing=SPACE["2"],
                wrap=True,
                controls=[Tag(role, role=role) for role in ACCENT_ROLES],
            ),
            ft.Row(
                spacing=SPACE["2"],
                wrap=True,
                controls=[
                    Tag(role, role=role, solid=True, dense=True)
                    for role in ("success", "warning", "danger", "primary")
                ],
            ),
        ],
    )


@ft.component
def _in_row() -> ft.Control:
    """真实用法：一枚分支标签 + 两枚状态标签，跟在仓库名后面。"""
    return ft.Container(
        padding=SPACE["4"],
        border_radius=RADIUS["lg"],
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        content=ft.Row(
            spacing=SPACE["2"],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text("cs-ui", size=FONT_SIZE["title"]),
                Tag("main", role="info", icon=ft.Icons.ALT_ROUTE, dense=True),
                Tag("已配置远程", role="success", icon=ft.Icons.CHECK_CIRCLE, dense=True),
                Tag("未提交 2 个文件", role="warning", icon=ft.Icons.WARNING_AMBER_ROUNDED, dense=True),
            ],
        ),
    )


SPEC = Spec(
    name="Tag",
    summary="一枚只读的语义标签：分支名、状态、计数、可见性。",
    definition=(
        "Tag 把一段短文字染上语义色，用来标注它旁边那块内容的状态。它不可点、"
        "没有值，也不进入表单；点一下会变的那种标签是 Chip。标签最容易被写成"
        "「Text + Container」的随手拼装，于是同一个页面上出现五六种淡底色和圆角 —— "
        "Tag 把底色、文字色、描边、内边距四件事固定下来，只留语气这一个变量。"
    ),
    anatomy=[
        ("底色", "accent_soft：语义色的 12% 淡底。大面积铺满用 accent_wash，这里是小块。"),
        ("文字", "accent_text + medium 字重，11（dense）/ 12。不用 OUTLINE 当文字色。"),
        ("图标", "可选，与文字同色；dense 时 12px，常规 14px，永远比文字略小一档。"),
        ("描边", "同色 16% 的 1px 细边：给出边界又不把颜色压暗。solid 档无描边。"),
        ("圆角", "RADIUS.full：胶囊形。方角小色块会被读成按钮。"),
    ],
    when=[
        "标注分支名、可见性、状态（已推送 / 未配置远程）",
        "显示计数（3 个待提交文件）—— 数字用 dense 档，不抢标题",
        "表格或卡片里给某一列加一层语义色，又不希望它像可点的控件",
    ],
    avoid=[
        "需要点一下切换状态时用 Chip；只读的标签会让用户白点一次",
        "一屏出现十枚以上实底（solid=True）标签：颜色会从「强调」变成「噪音」",
        "超过六个字的句子：标签是标注不是正文，长句请用一行说明文字",
    ],
    examples=[
        Example("八种语气", _roles, hint="淡底档是默认；实底档留给必须一眼看到的状态。"),
        Example("跟在标题后面", _in_row, hint="dense 档与 16px 标题并排时不撑高行。"),
    ],
    target=Tag,
    api=[
        Api("text", "str", "''", "标签文字；也可用首位置参数传字符串"),
        Api("role", "str", "'neutral'", "语气：primary/secondary/tertiary/success/warning/danger/info/neutral"),
        Api("icon", "ft.IconData | None", "None", "文字左侧的小图标，与文字同色"),
        Api("dense", "bool", "False", "紧凑档：字号 11、图标 12、左右 8px"),
        Api("solid", "bool", "False", "实底档：accent_fill 打底 + accent_on 文字"),
        Api("tooltip", "str | None", "None", "悬停提示文案"),
    ],
    notes=[
        info(
            "文字色取 accent_text 而不是 OUTLINE：OUTLINE 在 12% 淡底上只有约 3:1 的"
            "对比度，标签会读成「灰掉的禁用项」。"
        ),
        tip("同一行里三种以上的语气就开始变花：状态标签优先用 success / warning / neutral。"),
        warn("role 传了未登记的值会静默退回 neutral —— 拼错一个角色名不会报错，只是颜色不对。"),
    ],
    tags=("标签", "状态", "徽标", "tag", "badge", "pill", "语义色"),
)


if __name__ == "__main__":
    run(SPEC)
