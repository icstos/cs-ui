"""Code / Json / CodeEditor / CodeView 的 SPEC 与可复算示例（惰性加载）。"""

from __future__ import annotations

import flet as ft

from ui.core.spec import Api, Example, Spec, info, run, tip, warn
from ui.core.tokens import FONT_SIZE, SPACE

from ._code_block import Code
from ._code_editor import CodeEditor
from ._code_json import Json
from ._code_text import CodeHeader
from ._code_view import CodeView

# ---------------------------------------------------------------------------
# 文档：四份 Spec 与可复算示例
# ---------------------------------------------------------------------------
_PY = "def offset(page: int, size: int = 20) -> int:\n    return (page - 1) * size\n"
# 文档示例的 JSON：一行一个成员，库里那个数组（第 5 行）默认收起。
_JSON_TEXT = (
    '{\n  "id": "evt_8f2c01",\n  "type": "order.created",\n  "amount": 1280.5,'
    '\n  "currency": "CNY",\n  "items": [\n    { "sku": "A-102", "qty": 2 },'
    '\n    { "sku": "B-311", "qty": 1 },\n    { "sku": "C-077", "qty": 4 }\n  ],'
    '\n  "paid": true\n}'
)
_JSON_NESTED = (
    '{\n  "env": "production",\n  "region": "cn-east-1",\n  "services": ['
    '\n    { "name": "gateway", "replicas": 3 },'
    '\n    { "name": "worker", "replicas": 8 }\n  ],'
    '\n  "limits": { "cpu": "500m", "memory": "1Gi" }\n}'
)


@ft.component
def _code_demo() -> ft.Control:
    return Code(value=_PY, height=120, header=CodeHeader(language="python"))


@ft.component
def _json_demo() -> ft.Control:
    # 默认收起 items：一眼看得到折叠柄、收起行与计数摘要三件事。
    return Json(
        value=_JSON_TEXT,
        height=240,
        default_folded=(5,),
        header=CodeHeader(language="json"),
    )


@ft.component
def _json_controlled_demo() -> ft.Control:
    # 受控演示：收起状态由应用持有——点折叠柄只是发出「收起 / 展开」请求，状态在下一帧回来。
    folded, set_folded = ft.use_state(frozenset({3}))
    return Json(
        value=_JSON_NESTED,
        height=200,
        folded=folded,
        on_fold_change=set_folded,
        header=CodeHeader(language="json"),
    )


#: CodeEditor 文档示例：3 个逻辑行，第二行故意放长注释 —— 打开折行时自动换行，
#: 关闭折行时切为横向滚动，让「折行」按钮的效果一眼可见且不改变逻辑行数。
_EDITOR_SAMPLE = (
    "def offset(page: int, size: int = 20) -> int:\n"
    "    # 长行用于验证折行：关闭折行后横向滚动，行号与复制内容保持完整。"
    "https://api.example.com/v2/orders?tenant=acme&include=items,shipping,billing\n"
    "    return (page - 1) * size"
)


@ft.component
def _editor_demo() -> ft.Control:
    """基础编辑：顶部行全部接线到本地状态，编辑 / 语言 / 折行 / 复制 / 折叠均可验证。

    - ``code`` 由编辑回调持续回写，行数随内容实时更新（不是写死的 3 行）；
    - 语言菜单写回 ``language``，高亮与顶部行同步；
    - 折行开关由 CodeEditor 内置状态控制，长行样本让切换有可见效果；
    - 复制交给 CodeEditor 内置剪贴板兜底（成功显示对勾），不覆盖成空回调；
    - 折叠按钮维护 ``collapsed``，收起重开都生效。
    """
    code, set_code = ft.use_state(_EDITOR_SAMPLE)
    language, set_language = ft.use_state("python")
    collapsed, set_collapsed = ft.use_state(False)

    def _toggle_collapse() -> None:
        set_collapsed(not collapsed)

    line_count = code.count("\n") + 1
    return CodeEditor(
        value=code,
        language=language,
        height=170,
        key="spec-code-editor",
        collapsed=collapsed,
        collapsed_content=ft.Container(
            padding=ft.Padding.symmetric(
                horizontal=SPACE["3"], vertical=SPACE["2"]
            ),
            content=ft.Text(
                f"已折叠 · {line_count} 行代码",
                size=FONT_SIZE["small"],
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
        ),
        header=CodeHeader(
            language=language,
            line_count=line_count,
            collapsed=collapsed,
            on_change_language=set_language,
            on_toggle_collapse=_toggle_collapse,
        ),
        on_change=set_code,
    )


@ft.component
def _view_demo() -> ft.Control:
    # 一行长 URL：顺手展示标题栏里的折行开关（默认折行，点一下换成横向滚动）。
    return CodeView(
        code=(
            "import requests\n\n"
            'resp = requests.get("https://api.example.com/v2/orders", '
            'params={"tenant": "acme"}, timeout=30)\n'
            'print(resp.json()["items"][0]["sku"])\n'
        ),
        expanded=True,
        height=160,
    )


CODE_SPEC = Spec(
    name="Code",
    summary="只读代码块：语法高亮、行号、折行开关，按语言着色。",
    definition=(
        "Code 是 CodeEditor 的只读封装：等宽字体、行号、语法高亮三者共用一套度量，"
        "选中复制与滚动行为和编辑器一致，但键盘改不动内容。完全基于 Flet 原生控件，"
        "不依赖 flet-code-editor。"
    ),
    anatomy=[
        ("语言", "language 决定高亮规则；选错只是不着色，不报错。"),
        ("行号槽", "gutter_style.show_line_numbers 控制行号，默认开。"),
        ("折行", "顶部行的折行图标：选中则按容器宽度折行，取消则横向滚动。"),
        ("配色", "palette 提供语义色，默认走 M3 角色色，明暗自适应。"),
        ("尺寸", "height 给定时正文在框内滚动；折行与否只影响行盒，不改文本。"),
    ],
    when=[
        "展示示例代码、配置片段、命令行",
        "需要行号对照报错",
        "内容较长，需要滚动与选中复制",
    ],
    avoid=["一行命令用 Text", "需要编辑用 CodeEditor", "大段日志用 LogContainer"],
    examples=[Example("Python", _code_demo, hint="只读、可选中复制。", height=180)],
    api=[
        Api("value", "str", "''", "源码文本"),
        Api("language", "str | CodeLanguage", "PYTHON", "高亮语言"),
        Api("height", "int | None", "None", "可视高度；超出滚动"),
        Api("palette", "CodePalette | None", "None", "语义色与结构色"),
        Api("gutter_style", "GutterStyle | None", "None", "行号开关"),
        Api("word_wrap", "bool", "True", "折行初值；顶部行可即时切换"),
    ],
    notes=[
        tip("Code 只读但仍可选中复制；要编辑直接用 CodeEditor。"),
        info("语义色由 palette 决定，切明暗主题不需要重新分词。"),
        info("折行只是视图：切到横向滚动不会丢掉任何字符，也不影响复制。"),
    ],
    tags=("代码", "代码块", "code", "语法高亮"),
)

JSON_SPEC = Spec(
    name="Json",
    summary="JSON 查看器：语法高亮 + 逐节点折叠，长响应先看结构再看细节。",
    definition=(
        "Json 把 Code 的语言固定为 JSON、行号默认关掉，再给每个多行容器一行折叠柄："
        "对象与数组可以各自收起，收起行显示「[ … ] 5 项」，括号、逗号、缩进都还是"
        "原文那一对。展开后语法色、拖选与复制与普通代码块一致——折叠只改变你看到的"
        "行，不改变文档本身。"
    ),
    anatomy=[
        ("折叠柄", "只长在多行容器的开启行；单行容器折不出信息，因此不给柄。"),
        ("收起行", "前缀 + … + 收尾括号（带逗号）+ 计数摘要，用注释色区别于数据。"),
        ("高亮", "固定 JSON：键名、字符串、数字、布尔各一色，缩进即结构提示。"),
        ("只读", "不能改坏原文；拖选与标题栏复制拿到的都是完整 JSON。"),
    ],
    when=[
        "展示接口响应、事件负载、配置快照",
        "长数组 / 深层对象需要先看结构再看细节",
        "需要复制其中一段原文",
    ],
    avoid=["需要编辑用 CodeEditor(language=JSON)", "几个键值对用 Descriptions"],
    examples=[
        Example(
            "嵌套响应",
            _json_demo,
            hint="items 默认收起：点折叠柄展开，摘要写着 3 项。",
            height=300,
        ),
        Example(
            "受控收起",
            _json_controlled_demo,
            hint="folded + on_fold_change：收起状态由应用持有。",
            height=260,
        ),
    ],
    api=[
        Api("value", "str", "''", "JSON 文本，不是 dict"),
        Api("height", "int | None", "None", "可视高度；超出滚动"),
        Api("foldable", "bool", "True", "多行容器是否给折叠柄"),
        Api("folded", "Collection[int] | None", "None", "受控收起集合（开启行号）"),
        Api("default_folded", "Collection[int]", "()", "非受控初值"),
        Api(
            "on_fold_change",
            "Callable[[frozenset[int]], None] | None",
            "None",
            "收起变化；传了即受控",
        ),
        Api("word_wrap", "bool", "True", "折行初值；顶部行可即时切换"),
        Api("gutter_style", "GutterStyle | None", "None", "默认不显示行号"),
        Api("palette", "CodePalette | None", "None", "语义色与结构色"),
    ],
    notes=[
        warn("value 必须是字符串，dict 请先 json.dumps。"),
        info("折叠只影响显示：标题栏复制与拖选拿到的都是完整原文。"),
        tip(
            "折叠可复算：ui.input._json_fold.fold_index(value) 给出开启行 → 节点，"
            "visible_lines(value, index, folded) 就是屏幕上的行。扫描只认括号配对，"
            "不依赖 json.loads，JSONC / 截断内容也能折。"
        ),
        tip("内容频繁刷新、行号会漂移时用受控 folded：由应用决定哪一行收起。"),
    ],
    tags=("json", "数据", "配置", "查看器", "折叠"),
)

EDITOR_SPEC = Spec(
    name="CodeEditor",
    summary="可编辑代码框：行号、语法高亮、Tab 缩进，取值仍走 value。",
    definition=(
        "代码输入不是「多行文本加等宽字体」。CodeEditor 用原生 TextField 提供"
        "光标 / 选区 / IME / 撤销，再叠一层 TextSpan 高亮；字体度量四项同值，"
        "因此编辑时高亮持续可见且折行点与光标逐字对齐。顶部行也是完备控件的一部分："
        "语言、行数、折行、复制与折叠由 CodeHeader 一次配置，宿主只决定回调落到哪里。"
    ),
    anatomy=[
        ("顶部行", "CodeHeader：语言 / 行数 / 折行 / 复制 / 折叠，行高 22 硬锁。"),
        ("编辑区", "原生多行 TextField；Tab 缩进与 Esc 退出由组件处理。"),
        ("高亮层", "TextSpan 逐行渲染，语义色来自 palette。"),
        ("行号槽", "当前行行号高亮，行号不进外层选区。"),
        ("回调", "on_change 收到纯字符串；光标 / 焦点回调沿用 Flet 事件。"),
    ],
    when=["用户要改脚本、配置、SQL", "需要行号与高亮定位错误"],
    avoid=["一两行普通文本用 Input", "只展示用 Code", "运行日志用 LogContainer"],
    examples=[
        Example(
            "基础编辑", _editor_demo, hint="可输入，Tab 缩进，Esc 退出。", height=260
        )
    ],
    api=[
        Api("value", "str", "''", "源码文本"),
        Api("language", "str | CodeLanguage", "''", "高亮语言"),
        Api("segments", "Sequence | None", "None", "预分词结果，优先于 language"),
        Api("palette", "CodePalette | None", "None", "配色"),
        Api(
            "header", "CodeHeader | ft.Control | None", "None", "顶部行配置或自定义控件"
        ),
        Api("word_wrap", "bool", "True", "折行初值；顶部行可即时切换"),
        Api("read_only", "bool", "False", "只读，仍可选中复制"),
        Api("collapsed", "bool", "False", "折叠态：只留头部与宿主给的预览"),
        Api("collapsed_content", "ft.Control | None", "None", "折叠摘要控件"),
        Api(
            "on_change",
            "Callable[[str], None] | None",
            "None",
            "文本变化，收到纯字符串",
        ),
        Api(
            "on_selection_change",
            "Callable[[Event], None] | None",
            "None",
            "光标 / 选区变化",
        ),
    ],
    notes=[
        tip(
            "语法高亮内置：传 language 即由 cs-ui 的 Pygments 分词器生成语义段，"
            "palette 未带 syntax 时自动补齐内置亮 / 暗语义色；segments 是高级覆盖口。"
        ),
        tip("大文件传 simple_edit=True：编辑时不再重建高亮层，击键成本与行数无关。"),
        tip(
            "CodeHeader 缺 on_copy 时组件用内置剪贴板兜底；接了 on_copy 就以宿主的"
            "复制服务为准，copied 由宿主受控回显。"
        ),
        tip(
            "折行开关不用配就能用；想存偏好再接 on_wrap_change——它收到的是切换后的"
            "新状态，视图已经自己变了。"
        ),
        tip(
            "CodeEditor 是无装饰函数：须在 @ft.component 内调用；Code 已替你做好只读封装。"
        ),
        warn("长行不自动折行；放进 Row 时记得给 expand 或固定宽度。"),
    ],
    tags=("代码编辑", "编辑器", "code editor", "语法高亮"),
)

VIEW_SPEC = Spec(
    name="CodeView",
    summary="演示控件 + 可折叠源码：行号、高亮、语言标签、折行与一键复制。",
    definition=(
        "CodeView 把「效果」与「源码」收进同一块：component 置顶展示，下面一条"
        "折叠标题收住只读代码；标题栏带语言标签、折行开关与复制按钮，复制失败不会"
        "回显假的「已复制」，折行也只改这块源码的排版。"
    ),
    anatomy=[
        ("演示区", "component 非空时置顶，原样显示。"),
        ("折叠标题", "整条可点，compact 密度 32 高。"),
        ("折行开关", "标题栏里、复制左侧：源码块按宽度折行或横向滚动。"),
        ("复制按钮", "点击把源码写进剪贴板，成功后再回显。"),
    ],
    when=["组件文档要同时给效果和源码", "源码默认收起，需要时展开"],
    avoid=["只要代码用 Code", "需要用户修改用 CodeEditor"],
    examples=[
        Example(
            "基础用法",
            _view_demo,
            hint="展开后是只读高亮代码；标题栏右侧可切折行。",
            height=320,
        )
    ],
    api=[
        Api("code", "str", "''", "源码文本"),
        Api("component", "ft.Control | None", "None", "演示控件"),
        Api("language", "str | CodeLanguage", "PYTHON", "高亮语言与标签"),
        Api("expanded", "bool", "False", "初始是否展开"),
        Api("word_wrap", "bool", "True", "折行初值；标题栏可即时切换"),
        Api("copyable", "bool", "True", "是否显示复制按钮"),
        Api("on_copy", "Callable[[], None] | None", "None", "复制成功后的回调"),
    ],
    notes=[
        info("剪贴板在点击时才创建，组件在页面外先构造也不会抛异常。"),
        info("折行状态在本组件：切到横向滚动只看源码块，不影响上面的演示区。"),
    ],
    tags=("代码查看", "源码", "查看代码", "复制代码"),
)

SPECS: dict[str, Spec] = {
    "code": CODE_SPEC,
    "json": JSON_SPEC,
    "code_editor": EDITOR_SPEC,
    "code_view": VIEW_SPEC,
}


if __name__ == "__main__":
    run(*SPECS.values())

# 单模块多组件场景由 catalog 读 ``SPECS``；``SPEC`` 作为 Code 的别名兼容按名访问。
SPEC = CODE_SPEC

__all__ = [
    "CODE_SPEC",
    "EDITOR_SPEC",
    "JSON_SPEC",
    "SPEC",
    "SPECS",
    "VIEW_SPEC",
]

if __name__ == "__main__":
    run(SPEC)
