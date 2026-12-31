"""项目级"经验条款"：那些查 API 查不到、但写错必炸的规矩。

flet-mcp 那类工具只解决"符号存不存在"；cs-ui 真正踩人的地方在
**范式**：frozen 控件树不能 ``update()``、有状态组件必须 ``.ui()``、
``CrossAxisAlignment.STRETCH`` 少一行 ``intrinsic_height`` 就让整页叠在左上角、
颜色串是 ``#AARRGGBB`` 而不是 CSS 的 ``#RRGGBBAA`` …
这些条款沉淀在项目记忆、README 与组件源码的注释里，这里做结构化整理，
让 agent 一次读全，而不是靠试错。

每条都是"结论 + 为什么 + 正确写法"，别只抄结论 —— 坑往往在适用条件里。
"""

from __future__ import annotations

from typing import Any

GUIDELINES: list[dict[str, Any]] = [
    {
        "topic": "overview",
        "title": "cs-ui 是什么 / 怎么导入",
        "tags": ["入门", "导入", "结构", "范式"],
        "body": """\
cs-ui 是 flet 1.2.x 的组件库（产品名 cs-ui，Python 包名 `ui`），
<!-- STAT:components -->84<!-- /STAT --> 个组件，
按 `ai / input / layout / display / feedback / navigation / chart / core` 分目录，
另有三层框架能力：**设计令牌**（tokens）、**主题与色板**（theme / palette）、
**响应式**（responsive）。

导入（二选一）：
    from ui import *                      # flet 全部 + 所有 cs-ui 组件
    from ui import Button, Table, Input   # 显式具名导入（推荐，便于 diff）

`ui` 会把 flet 的内容一并导出，所以 `ft.Text` 可以写成 `Text`。

**三套组件形态**（决定你怎么用，先判断再写代码）：
1. 静态控件 —— `@ft.control` 继承 flet 控件，构造即用：
       Heading("分区标题")
2. 有状态组件 —— `@ft.observable` 数据对象 + `ui()` 渲染方法：
       input_ = ft.use_ref(lambda: Input(label="名称")).current
       Column(controls=[input_.ui()])
   漏掉 `.ui()` 会渲染成空白/灰块，且**不报错**。
3. 函数组件 —— `@ft.component` 函数或直接返回控件的普通函数，
   直接当控件用，不需要 `.ui()`：`Table(...)`、`Pagination(...)`、`Button(...)`。

浏览清单：`list_components(category="input")`；查具体符号：`get_api("SelectBox")`
（返回里带 `docs:` 官网路由与 `real usage` 真实调用）；
查令牌取值：`get_api("SPACE")` / `get_api("BREAKPOINT")`（常量也在索引里）。
改代码前先读 `get_guidelines("frozen")` 与 `get_guidelines("layout")` 两条。
示例：`search_examples("表单")` 既搜 `examples/` 宿主，也搜组件页同源的 `SPEC` 演示。""",
    },
    {
        "topic": "rendering",
        "title": "渲染路径：page.render + Router(manage_views=False)",
        "tags": ["路由", "overlay", "对话框", "View"],
        "body": """\
入口必须走**根视图**：

    def main(page: ft.Page) -> None:
        apply_theme(page)                     # 主题（可选，推荐）
        apply_responsive(page)                # 响应式（用到 use_responsive 就必调）
        page.render(App)                      # 不是 page.render_views

    @ft.component
    def App():
        return ThemeProvider(build=lambda: ft.Router(ROUTES, not_found=NotFoundPage,
                                                     manage_views=False))

理由：`manage_views=True` 的视图栈会**整层盖住 page.overlay 与
page.show_dialog**（零像素、且不报错），MultiSelect / DateInput / ColorPicker
这类需要悬挂面板的组件会全部失效。

代价（必须记住）：
- 页面组件**不能返回 `ft.View`** —— 在 manage_views=False 下把 View 塞进控件树，
  Flutter 会连抛 `Bad state: No element`，整页变灰块。要顶栏就 `Container + Row` 自绘。
- `ft.AppBar` 是 AdaptiveControl，只能挂 `View.appbar`，进不了 `Column.controls`。

真机现象：整页灰色 + 控制台 `Bad state: No element` ⇒ 先查这条。""",
    },
    {
        "topic": "frozen",
        "title": "frozen 控件树：禁止 update()，结构改动只在构建期",
        "tags": ["Frozen control cannot be updated", "use_state", "hooks", "结构补丁"],
        "body": """\
`@ft.component` / `page.render` 构建出来的树是 **frozen** 的：
任何 `control.update()` 都会抛 `RuntimeError: Frozen control cannot be updated.`

推论一（状态）：
- 回调里只改状态（`use_state` 的 setter、observable 字段），别碰控件对象；
- 需要"点一下变颜色"之类的效果，用 `ft.Container.ink` + `ink_color` 交给
  Material 画，别自己写 hover 回调改 `bgcolor`；
- `@ft.control` 子类挂在 render 树上**同样 frozen**，老组件里的 `self.update()`
  必须重写成 `use_state`（`Table` 就是这么改的，见 `get_api("Table")`）。

推论二（结构）—— flet 1.x（含 1.2）的实测结论：
**已挂载子树的结构补丁不保证上屏**。换 `content`、整列换一份新列表、甚至切
`visible`，都可能"Python 状态全对、屏幕纹丝不动"；**属性补丁**（padding /
width / 文本 / 颜色）一定生效。所以：

- 结构在**构建期**定死，或交给"组件重渲染"整棵重建；
- 运行期只改属性。要跟着窗口档位换布局，就把页面写成组件、在组件里
  `use_responsive()` —— 跨档时整页重渲染，而不是去改子控件的 `controls`。

`use_state` 的初值参数**每次渲染都会求值**：外部 observable 一变就会形成
"没人点、页码自己跳"的循环。用 `use_ref` 锁首次值，回写外部状态放
`use_effect` 且只在值不同时写。""",
    },
    {
        "topic": "state-components",
        "title": "有状态组件：.ui() 与 use_ref 固定实例",
        "tags": ["Input", "Checkbox", "SelectBox", ".ui()", "state", "use_ref"],
        "body": """\
走「数据对象 + `ui()`」范式的组件（`list_components(pattern="observable")` 可查全，
含 Input / Checkbox / CheckboxGroup / Switch / Radio / SelectBox / MultiSelect /
Chip / Slider / RangeSlider / ColorPicker / DateInput / DateTimeInput / NumberInput /
Cascader / Transfer / Tree / FilePicker / DirPicker / FileSaver / ImagePicker /
ImageGridView / Calendar / Carousel / Heatmap / LogContainer / NumberAnimation /
AdvancedTabs / Tour / Menu …）

正确写法（必须在 `@ft.component` 里）：

    def state(factory):                     # 库外的辅助函数，demo 就是这么写的
        return ft.use_ref(factory).current  # 跨渲染保住同一个实例

    @ft.component
    def Form():
        name = state(lambda: Input(label="名称", value=""))
        return Column(controls=[name.ui()])

三条硬规矩：
1. **`.ui()` 只能在渲染上下文里调用**（`@ft.component` 函数体或 `page.render` 内）。
   在 `main()` 里直接调会抛 `No current renderer is set`；
2. 实例必须用 `ft.use_ref` 固定 —— 父组件每次重渲染都会重新执行函数体，
   裸 `Input(...)` 会被重建，表单内容随之丢失。
   （注意：`state()` 只是 demo 里的封装，**没有**从 `ui` 导出，要自己写。）
3. 读值用数据对象字段（`name.value`），不是控件属性。
4. **别把自己的内部方法叫 `_notify`**（也不要用 `notify`）。`@ft.observable` 已经
   注入了 `_notify(name)` 做属性变更通知，签名不同 —— 覆盖它之后第一次给字段赋值
   就 `TypeError: _notify() takes 1 positional argument but 2 were given`。

另有**函数组件**（`list_components(pattern="function")` 可查全）：
PageLayout、Step、Table、Pagination、AutoComplete、Code、Json、CodeView、
SearchField、Button、Tag、MetricCard、MenuBar、StatusBar、ProgressBar、CodeEditor、
ChatContainer、Composer、Questionnaire、Tasks、Tool、ThemeProvider、
ThemeSwitcher、I18nProvider、LanguageSwitcher … —— 它们是 `@ft.component`
函数或直接返回 Control 的普通函数，直接当控件用，不需要 `.ui()`。

想确认某个组件属于哪一类：`get_api("组件名")` 的 `pattern:` 行，
`observable` = 必须 `.ui()`，`static` = 直接构造，`function` = 直接调用。""",
    },
    {
        "topic": "selectors",
        "title": "选择器家族：PanelField 外壳",
        "tags": ["PanelField", "DateInput", "ColorPicker", "下拉面板"],
        "body": """\
`PanelField`（`ui/input/panel_field.py`）是「折叠态输入框 + 页面浮层面板」的
通用外壳：圆角、描边、阴影、定位、外点收起、清空按钮、Label 排版都在里面。

家族成员：`DateInput`、`DateTimeInput`、`ColorPicker`（都是
`class X(PanelField, Label)`），`CalendarPanel` 只管月历并重导出旧名。

新增"框 + 浮层面板"类组件**一律继承 PanelField**，别再复制外壳代码；
面板摆放用模块级 `place_panel()` / `panel_shell()`。

它们依赖 `page.overlay`，所以又回到 `rendering` 那条：必须
`page.render` + `Router(manage_views=False)`，否则面板一片空白。

浮层节点由 `use_float_layer` / `_FloatLayer` 统一托管：**同一页同位置复用一个
overlay 节点**，宿主每次重渲染只换内容，并用 `carry_identities` 迁移控件 ID
（否则面板里的 `TextField` 会 remount、光标与焦点立刻丢）。只在锚定方向 /
遮罩孔洞这类结构变化时才重建节点。别自己往 `page.overlay.append` 堆节点。

浮层复用依赖的 flet 运行时细节（控件身份、冻结标记、父子链、会话增量补丁、
控件索引）**只能通过 `ui.core._flet_compat` 的语义函数访问**：
`carry_control_identity` / `unfreeze_overlay_tree` / `rebind_overlay_parents` /
`patch_overlay_session` 等。适配层会先做行为探测（`flet_compat_capabilities()`），
能力缺失或调用失败时记录明确 warning/error 并返回失败，浮层直接**整块重建**
而不是留下半更新节点；`scripts/_flet_compat_logic.py` 的 AST 门禁禁止其他
生产文件直接出现这些私有标识。已知限制（flet 1.x，非本项目 bug）：`Pagination` 的"前往 __ 页"输入框、
`ImageGridView` 的下拉在 frozen 树里点不开。""",
    },
    {
        "topic": "table",
        "title": "Table 范式：use_state + 纯函数派生",
        "tags": ["Table", "TableState", "分页", "DataTable"],
        "body": """\
`Table` 是本项目里"声明式重写"的样板，新写这类组件照抄：

    @ft.observable
    @dataclass
    class TableState:          # 只存页码 + 数据源
        data_table: ft.DataTable
        rows_per_page: int = 10
        page: int = 1

    @ft.component
    def Table(state: TableState | None = None, ...): ...
    # 页码 → use_state；行 = page_slice(state) 纯函数派生

要点：
- **别再写 `@ft.control` 子类 + `self.update()` 换页**，frozen 树下必崩；
- 状态对象可外部持有（`TableState(...)`），方便"外部读页码/换页"；
- `@ft.component` 函数**不保留自身类型**：按类型断言的探针要断言它渲染出的
  真实控件（`/layout` 页现在是 `Card` + `DataTable`）。
- 辅助函数：`pandas_to_datatable(df)` 直接把 DataFrame 转成表。""",
    },
    {
        "topic": "flet-1.2.3",
        "title": "flet 1.2.3 适配：基线、Web FileStorage、嵌入键盘事件与构建修复",
        "tags": [
            "版本",
            "flet",
            "ClientPolicy",
            "SegmentedButton",
            "set",
            "View",
            "KeyboardKey",
            "use_page_size",
            "DataTable",
            "滚动模式",
            "use_compact",
            "BarChart",
            "重渲染",
            "异常隔离",
            "OAuth",
            "page.login",
            "FileStorage",
            "Safari",
            "FletApp",
            "键盘事件",
            "AndroidManifest",
        ],
        "body": """\
cs-ui 当前基线是 **flet 1.2.3 正式版**：`pyproject.toml` 的 `version` /
`dependencies` 是 `1.2.3` / `flet[all]>=1.2.3,<1.3.0` / `flet-charts>=1.2.3,<1.3.0`
（图表包与 flet 同基线、上界与 `FLET_SERIES` 一致），`ui.version.FLET_MIN` 为
`1.2.3`，`FLET_SERIES` 是 `1.2`，`scripts/_version_logic.py` 断言不漂移。
升级完要重建 `ui-mcp` 索引，否则 `meta.flet` 仍是旧版，`ui-mcp check` 报漂移。

**1.2.3 补丁：纯修复版，Python API 无变化，cs-ui 组件不需要改代码。** 三处修复：
Web 端 `FileStorage` 在别的标签页 / 应用实例同时替换文件时，读、`list()` /
`exists()` / `size()` 与配额内写入不再报 `NotReadableError` / `NotFoundError`，
Safari 上保存新文件不再报 `TypeError: Not enough arguments`；用 `FletApp` 嵌入
宿主应用的页面里，`page.on_keyboard_event` 不再收到宿主应用里敲的键，只在焦点位于
嵌入应用内（点击 / 轻点在它里面会拿到焦点）或无人持有焦点时收到；`flet build apk`
/ `aab` 配置了 WebAuth 回调 scheme（`--web-auth-callback-scheme` 或
`pyproject.toml` 的 `callback_scheme`）时不再因解析 `AndroidManifest.xml` 失败。
cs-ui 自身不封装 `FileStorage`、不注册 `page.on_keyboard_event`、不负责打包，所以
这次只需把基线版本、依赖区间与索引元数据跟到 1.2.3；flet-charts 1.2.3 的 Python
源码与组件 API 也与 1.2.2 一致。

**1.2.2 补丁：OAuth 回调只认发起登录的那个浏览器。** `page.login()` 走
`/oauth_callback`（带 `provider.redirect_url` 的 Web 应用）时，1.2.2 起回调必须
回到**发起登录的同一个浏览器**（按浏览器 ID cookie 与会话绑定）：应用要与
`redirect_url` **同 host**（`www.example.com` 发起的登录不能在 `example.com` 完成；
本机 `localhost` 与 `127.0.0.1` 互通）；嵌在别的站点 `<iframe>` 里的应用不能这样
登录，必须单独开标签页；Python 跑在另一台机器上的桌面端会在浏览器里先出确认页。
cs-ui 不封装登录，但应用若用 flet 内置 `page.login()` 必须升到 1.2.2；本地开发
把应用地址与 `redirect_url` 用同一个 host 名即可。HTML 侧另有安全头
（`frame-ancestors 'none'`、`Referrer-Policy: no-referrer`）。

**1.2.1 补丁：组件重渲染出错不再冻结整页。** 1.2.0 及以前，声明式应用里只要某个
`@ft.component` 重渲染抛异常，整页会静默卡死（无报错，其余组件也一起停更）；
1.2.1 起该异常会记录日志并经页面错误通道展示，**其余组件继续更新**。同一轮
待更新控件也改为**父先于子**执行：父组件即将移除的子树会被跳过，不再拿着已经
失效的状态（如登出后的 `state.user.email`）渲染出半截界面。这不是解冻 —— 组件
函数体仍要保证渲染时状态可用；错误隔离只是兜底，不能当作"抛了也没事"。

**一、客户端只能回写白名单字段。** 1.2 用 `Annotated[..., ft.ClientPolicy.WRITABLE]`
标记 Flutter 能改的 Python 字段；**子类重声明字段时，以自己的注解为准**。
自己写 `@ft.control` 子类时，凡是用户操作会改变的值（选中项、输入值、开关）
不要重复声明；确需重声明就带上 `ft.ClientPolicy.WRITABLE`，否则「客户端改了、
Python 里没变」。`ENABLED_ONLY` 让控件禁用时不受理输入，`SERVER_ONLY_EVENT`
只用于纯 Python 触发的 `on_*`。方案里 cs-ui 的组件没有重声明可写字段。

**二、`SegmentedButton.selected` 是 `set[str]`。** 不能按下标读：单选取
`next(iter(selected), None)`，多选要顺序就 `sorted()`；事件载荷 `e.data` 是列表。
cs-ui `SegmentedButton` 在 init 里把列表归一成集合。`set` / `frozenset` 可直接
作为控件属性。

**三、View 与尺寸。** `View` 的 `width` / `height` / `left` / `top` / `align` /
`margin` / 变换 / `animate_*` 全部**弃用且无效**（1.5.0 删除），要限宽请在
View 内部用 Container；`View.on_size_change` 现在真的触发（报告 appbar 与底栏
之间的正文区，含 padding），整页尺寸看 `Page.on_resize`。
**`ft.use_page_size(select)` 是页面尺寸钩子**：按组件订阅页面宽度、只在跨过断点
时重渲染，不占 `page.on_resize` 单槽位。cs-ui 的 `use_compact()` 走它
（无页面环境退回全局状态），表单族不调 `apply_responsive(page)` 也能跟窗口
跨档；`use_responsive()` 仍靠 `apply_responsive` 驱动全局 `ResponsiveState`。

**四、DataTable 滚动模式（原 DataTable2 并入）。** `ft.DataTable(scroll=...)`
让表格自己纵横滚动、固定表头（`fixed_top_rows=1`）、冻结左侧列
（`fixed_left_columns` + `fixed_columns_color`）、用 `min_content_width`
控制横向滚动阈值、用 `empty` 放空态；`DataColumn.size` 可按比例分宽，
`DataRow` 可设 `height` / `decoration` / 点击回调。需要**有界高度**（表格的
`height` 或父级 expand）。cs-ui `Table(scroll=True, fixed_left_columns=None,
min_content_width=..., height=...)` 包了这套，默认自动冻结编号列、空态默认文案
走 `ui.table.empty`（三语）；`scroll=False`（默认）保持原来的内容宽 + 外层横向
滚动。原 `DataTable2.min_width` / `bottom_margin` 改名为
`DataTable.min_content_width` / `bottom_padding`。

**五、flet-charts 1.2。** `BarChartRod.label` 支持柱顶数值（cs-ui `BarChart
show_values=True`，与 tooltip 共用 `format_value`）；`BarChartRodStackItem.label` /
`label_style`、`BarChartRodStackItem.gradient`；`LineChartData.gradient_area` /
`gradient`；`ChartAxis.label_alignment`；`PieChartSection.
corner_radius` 与 `segments`；`ChartEventType` 新增右键与长按。新增 **`GaugeChart`**
（活动环 / 进度 / 速度表，来自 `flet_charts`，cs-ui 未另外封装，可直接用）。
图表悬停提示字色仍是 flet-charts 写死的系列色，气泡底色必须走
`ui.chart._data.tooltip_style()`（表面色 + 描边）。

**六、键盘与输入。** `ft.KeyboardKey` / `ft.PhysicalKeyboardKey` 是枚举（成员与自己的字符串值
相等，未知键仍是普通字符串）；cs-ui `Code` 的修饰键与 Escape / Tab 都按枚举比较。
`TextField.clear()` / `blur()`、`SearchBar` / `Dropdown` / `AutoComplete` 的
`blur()`、`SearchBar` / `Dropdown` / `AutoComplete` 的 `text_input_action`
可省掉手写焦点与提交；**状态绑在 observable / use_state 的组件仍改状态触发重渲染，
不直接调控件方法**。`Dropdown` 1.2 修了 `height` / `dense` / `menu_width` /
`menu_height` 与无宽度时填满拉伸父容器（建议不要再手写菜单宽补偿）；
`Chip` 无回调不再看起来像禁用态。

**输入框高度的实测陷阱**：1.2 客户端**不应用** `TextField.height`——只传
`height=36` 仍会得到约 23px 的扁框。真实高度由 `dense` + `content_padding`
+ `size_constraints` 决定：cs-ui `Input` 用 `outline_input_padding_y()` 按
`INPUT_HEIGHT`（36）反推纵向内边距，单行另给 `BoxConstraints(min_height=36,
max_height=36)` 防前后缀顶高；但带 `helper_text` / `error_text` 时**不能**下
发紧高度约束（Flutter 会把副文本翻到框上方并压扁输入框）。自定义输入框别只调
`height`，照 `get_api("input_content_padding")` 的思路走。

**七、页面方法与弹层。** `page.show_dialog()` / `page.add()` 等页面方法现在会
顺带下发同一轮 handler 的改动；控件被隐藏、移除或移到别的 View 时，对话框 /
选择器不再卡在屏幕上；`page.pop_views_until()` 不再重置调用方 auto-update。
frozen 树**没有解冻**，结构仍只在构建期定；cs-ui 对浮层复用所需的 flet 私有
运行时细节统一走 `ui.core._flet_compat`（行为探测 + 失败降级为整块重建），
业务/组件代码不要直接访问这些私有字段或方法。

**八、破坏性变更 / 弃用速查。** `View` 布局属性无效（见三）；`DataTable2`
弃用（见四）；`DropdownM2` 不再接受 `fit_parent_size` / `text_vertical_align`
（改到 TextField 上）；`ReorderableListView.semantic_child_count` 移除；
`CupertinoBottomSheet` 里的 picker 需要 `height=220` 才保持旧尺寸；
扩展作者需给回写字段标注 `ClientPolicy.WRITABLE`；Linux 客户端 glibc /
pango / libwebkit2gtk 要求、Android 需要 JDK 21 / AGP 9.1.1 / Kotlin 2.4.10；
`flet-ads` 的 `PaidAdEvent.value` 从微单位改为货币单位。

**九、平台/嵌入式能力（cs-ui 不封装，可直接用 ft）。** `FileStorage` 跨运行
存文件（web 走 OPFS）、`WebAuth` / `OIDCProvider`、`FletApp.describe()` /
`act()` / `request_host()` / `isolated`、WebView（Windows/Linux + web）、
`FluentUI` 扩展、移动广告；这些属于应用层与平台能力，组件库不包一层。

**十、一直成立的行为事实（早先版本修好、1.2 仍然如此）。** 这些不是可选建议，
写错会静默退化：

- **大表按需构建**：`ft.DataTable.build_rows_on_demand` 默认 `True`（≥100 行只
  构建可视区附近的行），别设 `False`。cs-ui `Table` 每页 10 行、行由页码纯函数
  派生；`with_paged=False` 时整表交给按需构建，编号列与斑马纹按全局行号算。
- **observable / hooks**：`@ft.observable` 的列表/字典原地改动（含 `+=`）会通知
  订阅者，`use_memo` / `use_effect` 依赖容器原地改动也会重算；仍优先用**字段赋值**
  表达状态变更（`TableState.set_page` 就是）。普通函数返回 coroutine 的事件处理器 /
  effect setup 会被 await —— 这是兜底，显式 `async def` 更好读。
- **文字与控件级**：`Text(spans=[...], overflow=TextOverflow.ELLIPSIS)` 在
  `max_lines` 处正常收省略号；控件级 `theme` / `theme_mode` 改动立即生效；
  动画属性 `False` 表示关闭；`on_size_change` 同帧多次布局只报最终尺寸。
- **嵌入与链接安全**：`FletApp.storage_prefix` 给每个嵌入式应用独立的
  SharedPreferences / SecureStorage 空间（`""` 才与宿主共享）；Web 上
  `javascript:` / `blob:` / `filesystem:` 不能从 `UrlLauncher.launch_url()` /
  `open_window()`、控件 `url` 或 `Markdown` 链接触发（前导空白伪装也识破），
  `open_window()` 标题以 `_` 开头不再当浏览器 target。外链只放 `http(s:)`。
- **frozen 边界没松**：树仍然只在构建期定，运行期只能改属性（见 `frozen` 条款）。

想确认环境真的在 1.2.3 上，跑 `python scripts/_flet_compat_logic.py`：它实测
`ClientPolicy`、`SegmentedButton.selected` 的 set 语义、`View.on_size_change`、
DataTable 滚动字段、图表 1.2 字段、`KeyboardKey`、`use_page_size`，1.2.1 的
重渲染异常隔离与父先于子调度、1.2.2 的 OAuth 回调绑定字段、1.2.3 的嵌入键盘
焦点契约，以及第十节那些“一直成立”的行为事实。""",
    },
    {
        "topic": "layout",
        "title": "布局陷阱：无界高度、STRETCH、限宽",
        "tags": ["Row", "Column", "expand", "intrinsic_height", "STRETCH", "Stack", "Grid"],
        "body": """\
**一、无界高度里不能 expand。** 在可滚动 `Column` / `ListView` 项里给子控件
`expand=True`，会抛 `RenderFlex children have non-zero flex but incoming height
constraints are unbounded`，或者干脆不显示。

**二、`CrossAxisAlignment.STRETCH` 必须配 `intrinsic_height=True`。**
STRETCH 会给交叉轴一个"等于容器尺寸"的紧约束，而 Row 在 Column 里高度是
**无界**的 —— Flutter 收到 infinite height 直接断言失败。

致命之处：**Python 侧毫无异常**。控件树、`copy`、`update` 全部正常，只是渲染端
退回错误态：所有控件按 0 高布局、内容溢出绘制，看上去像"整页重叠"。
（Quote 组件页就这么整页叠过一次。）

    # 等高 + 竖条拉满，正确写法：
    ft.Row(
        intrinsic_height=True,                          # ← 不能省
        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[ft.Container(width=3, bgcolor=ft.Colors.PRIMARY),  # 不写 height
                  ft.Container(expand=True, content=body)],
    )

`Descriptions` / `Steps` / `Quote` 都靠这条活着。诊断顺序：先确认根控件有
`expand`/`scroll`（无 expand 的 Column 高度为 0，子项溢出同样"看起来像重叠"），
再二分到具体控件，最后查这个开关。

**三、画绝对定位的线/装饰用 `Stack` + `left/top/bottom`**，
不要用 `expand` 硬撑，也不要用 `border-left`（Flutter 不允许「非均匀边框 + 圆角」）。

**四、一行 n 格等宽用 `Grid`**，别自己算宽度：

    Grid(controls=cards, min_col_width=260, max_cols=4)

它内部是 `ResponsiveRow`，虚拟列数 = 每行格数、子项恒 `col=1`。

**五、限宽用 `min(cap, 可用宽度)`，字段名避开父类已有字段。**
`PageLayout(max_content_width=...)` 量的是**自身**宽度（侧栏、分栏、对话框里
同样正确）；宽度过 `max_width` 时必须是 `max_content_width`，写成 `max_width`
会撞 flet 自带字段，Dart 侧报 `type 'String' is not a subtype of type 'double?'` 白屏。""",
    },
    {
        "topic": "responsive",
        "title": "响应式：三档、只在跨档通知、量自己",
        "tags": ["响应式", "断点", "use_responsive", "viewport", "Grid", "apply_responsive"],
        "body": """\
**断点表与 `ft.ResponsiveRow` 逐项相同**（`0 / 576 / 768 / 992 / 1200 / 1400`，
Bootstrap 那套，见 `get_api("BREAKPOINT")`）。六个断点归三档窗口类：

    compact   < 768     单列、侧栏收起、页头操作折行、内边距 16
    medium    768–1199  两列、侧栏可常驻、内边距 24
    expanded  ≥ 1200    侧栏 + 内容 + 大纲、内容居中限宽、内边距 32

为什么必须同源：另采 Material 的 600/840/1200 会出现"栅格已换列、页面还以为
自己是窄屏"。md(768) / xl(1200) 正好是两处分界。

**只有跨档才通知。** `ResponsiveState` 只有 `size_class` 一个 observable 字段，
赋值前先比较；精确宽度在不可变的 `Viewport` 快照里，更新它不触发重绘。
所以拖窗口不会把界面拖成幻灯片。

    @ft.component
    def Page():
        r = use_responsive()                 # 跨档时本组件重绘
        return PageLayout(
            title="用户管理",
            controls=[Grid(min_col_width=260, controls=cards)]
            if r.is_compact else
            [Row(controls=[Grid(min_col_width=260, controls=cards, expand=True),
                           ViewPanel])],
        )

三条硬规矩：
1. **`apply_responsive(page)` 必须在 `main()` 里调一次**，否则 `use_responsive()`
   永远停在 expanded。它内部还会"首帧后补读"：窗口的**启动尺寸不触发
   `on_resize`**，`main()` 里读到的 `page.width` 是上一次的尺寸（实测 640 的窗口
   读到 1266）。没这一步，"启动就是窄屏"的应用会按宽屏建整页且再也回不来。
2. **量自己，不量窗口。** `PageLayout` / `Descriptions` 用 `on_size_change` 读自身
   宽度 —— 窗口很宽、但控件在侧栏里很窄，两种情况同时成立。
3. **连续性变化交给 Flutter**（`Grid` / `ResponsiveRow` / `expand` /
   `on_size_change`），结构性变化交给 Python（跨档 → 组件重渲染）。
   不要用 `size_class` 做逐像素算术。

辅助函数：`size_class(w)`、`at_least(w, "md")`、`pick(w, compact=..., expanded=...)`、
`resolve(value, w)`（属性支持断点字典时用它）。""",
    },
    {
        "topic": "colors",
        "title": "颜色串：flet 是 #AARRGGBB，不是 CSS 顺序",
        "tags": ["颜色", "with_opacity", "hex8", "ColorPicker", "色板"],
        "body": """\
flet / Flutter 的 8 位十六进制是 **`#AARRGGBB`（透明度在前）**，
与 CSS 的 `#RRGGBBAA` **正好相反**。搞反会得到"完全透明"或"颜色乱掉"。

- 组件 `value` 必须回 **flet 原生色串**：不透明用 `"#RRGGBB"`；
  带透明度用 `ft.Colors.with_opacity(a, "#RRGGBB")`，产物形如 `"#RRGGBB,0.8"`；
- 需要 CSS 顺序的 8 位时另给 `hex8` 属性（`hex6` / `hex8` / `native_color` /
  `parse_color` 都在 `ui/input/color_picker.py`）；
- 透明度取 **3 位小数**，才能让 256 档往返零漂移；
- `ft.Colors` 里只有 **Material 基础色名**（`red` / `teal` …）Python 侧能拿到 RGB；
  带色阶的（`red500`）、强调色（`redAccent`）、主题角色（`primary` / `onsurface`）
  拿不到，必须"原值透传"给 Flutter 解析。

**自己配色时不要用 `ft.Theme(color_scheme_seed=...)`。** M3 的 tonalSpot 会把
种子映射到固定 tone 并大幅降彩度（`#1F6FEB` → `#465D91`，品牌色被抽掉一半彩度）。
本项目走 `ui.core.palette.build_scheme()`：色相不动、只按对比度解算明度，
46 个角色一次算全。详见 `get_guidelines("theme")`。""",
    },
    {
        "topic": "tokens",
        "title": "设计令牌：别写裸色值 / 裸圆角 / 裸字号",
        "tags": ["tokens", "semantic", "WCAG", "间距", "字号", "圆角", "theme_mode", "theme_colors", "ThemeModeColors"],
        "body": """\
组件里**不写裸色值、裸圆角、裸字号**，一律走 `ui/core/tokens.py`。
取值不用猜，索引里有：

    get_api("SPACE")        # {"0":0,"1":4,"2":8,"3":12,"4":16,"5":20,"6":24,"8":32,…}
    get_api("RADIUS")       # none/xs 2/sm 4/md 6/lg 8/xl 12/full 999
    get_api("FONT_SIZE")    # caption 11 / small 12 / **body 14** / title 16 / headline 20 …
    get_api("BREAKPOINT")   # xs 0 / sm 576 / md 768 / lg 992 / xl 1200 / xxl 1400
    get_api("CONTENT_MAX")  # reading 720 / content 1120 / wide 1440

- **主题感知令牌** = `ft.Colors` 角色名（`ft.Colors.PRIMARY`、
  `SURFACE_CONTAINER_LOW`），Flutter 绘制时解析 ⇒ 切主题**零 Python 重渲染**；
- **框架解析令牌**：`SPACE`、`RADIUS`、`FONT_SIZE`（正文 14）、`FONT_WEIGHT`、
  `CONTROL_HEIGHT`、`ICON_SIZE`、`DURATION`、`elevation(0..4)`、`overlay(a)`、
  `scrim()`、`hairline()`、`state_layer()` / `selected_layer()` / `disabled_layer()`；
- **语义色必须三档**（实测 `#10B981` 对白底只有 2.54:1，压白字也读不出来）：
  `semantic("success")` 实心填充 / `on_semantic("success")` 填充上的前景 /
  `semantic_text("success")` 页面文字。角色：success / warning / danger / info / neutral。
  `palette.semantic_scale` 按**实际承载面**解到"浅色 5.0:1 / 深色 7.0:1"：`fill` 对表面解，
  `text` 对自身 12% 淡底解（比实底再深/亮一档，淡底上仍 ≥ 4.5），两档不再同值；
- 强调色四联：`accent_fill` / `accent_on` / `accent_text` / `accent_soft`（+`accent_wash`）。
  八个角色（primary / secondary / tertiary + 五个语义）按 `theme_mode` 汇总成配置：
  `THEME_COLORS["light" | "dark"]` / `theme_colors(mode)` → `ThemeModeColors`，
  每组 `AccentTone` 提供 `.fill` / `.on` / `.text` / `.soft` / `.wash`（未知角色退回 neutral）；
- 动效不写裸时长 / 裸曲线：组件里只调 `ui.core.motion`（见 `get_guidelines("motion")`）。

配色分五层（表面 / 前景 / 交互 / 强调 / 数据），**不要跨层借用**：
跨层就是"同一种绿在五个地方长得不一样"的来源。

验证：`python scripts/_tokens_logic.py`、`python scripts/_palette_logic.py`、
`python scripts/_theme_mode_logic.py`（明暗两档配置同源 + 淡底/实底 WCAG 对比度断言）。""",
    },
    {
        "topic": "motion",
        "title": "动效：按角色取 motion，不写裸时长 / 裸曲线",
        "tags": ["motion", "动效", "动画", "时长", "缓动", "过渡", "150ms", "ease-out", "Geist", "Material Design 3", "减弱动效"],
        "body": """\
组件里**不写裸时长、裸缓动**（`ft.Animation(160, ...)` / `120` / `EASE_OUT`），
一律走 `ui.core.motion`：时长刻度在 `tokens.DURATION`（instant 0 / fast 150 /
normal 200 / slow 320），缓动刻度在 `motion.EASING`，编排表在 `motion.MOTION`。
设计对标 Material Design 3 Motion 与 Vercel Geist（hover 150ms ease-out）。

    from ui.core.motion import animate, animate_style, duration_of, curve_of

    ft.Container(animate=animate("state"), ...)            # 悬停 / 选中 / 开关 / 图标旋转
    ft.Container(animate_opacity=animate("enter"), ...)    # 浮层 / 提示 / 卡片进场（opacity+offset 共用）
    ft.Container(animation_style=animate_style("expand"))  # 折叠面板展开 / 收起
    await control.scroll_to(duration=duration_of("move"), curve=curve_of("move"))

六个角色（`get_api("MOTION")` / `motion_table()` 可查完整表）：

| 角色 | 时长 | 缓动 | 用在哪 |
|---|---|---|---|
| state | fast 150 | ease_out | 悬停 / 按下 / 焦点 / 选中 / 开关 / 图标旋转（Geist 150ms ease-out） |
| enter | normal 200 | ease_out | 浮层 / 提示 / 通知 / 卡片进场 |
| exit | fast 150 | ease_in | 浮层 / 提示 / 通知退场（比 enter 快一档） |
| expand | normal 200 | ease_out | 折叠展开 / 尺寸变化（AnimationStyle） |
| move | normal 200 | emphasized | 标签定位 / 指示条 / 程序化滚动 |
| slide | slow 320 | standard | 轮播整页切换等大面积移动 |

规则：
- 成对属性（opacity + offset）共用一个 `animate(role)` 返回值，同起同落；
- 组件在**构建期**调用 `animate(...)`（不要缓存模块级 ft.Animation 常量），
  否则 `set_reduced_motion(True)` 无法生效；开启后 animate/animate_style/
  duration_of 一律归零；
- 只动 opacity / offset / scale / rotate / position / 颜色；不排队不阻塞，
  隐式动画天然从当前值续上；产品界面不用 bounce / elastic；
- 浮层挂载后先让出一帧 `FRAME_MS=16` 再写终值，退场多等 `FRAME_MS` 再移除节点；
- 未知角色名静默退回 `state`，不抛异常；
- 边界：`NumberAnimation` 数值滚动是数据呈现（默认 1000ms、调用方自定时长与缓动），
  不并入这张交互编排表。

验证：`python scripts/_motion_logic.py`（AST 断言组件无裸 ft.Animation /
ft.AnimationCurve，六个角色都有真实调用），规范全文见 `docs/motion-guidelines.md`。""",
    },
    {
        "topic": "theme",
        "title": "主题：品牌色 → 46 个角色，明暗两套一起下发",
        "tags": ["ThemeProvider", "theme_state", "toggle_mode", "主色", "build_scheme", "theme_mode", "use_theme_colors", "themed", "THEME_COLORS", "深色"],
        "body": """\
**主题只有一个出口**：品牌色 → `ui.core.palette.build_scheme()` → 46 个 M3 角色
→ `ft.ColorScheme(**scheme)`。**不要再引入 `color_scheme_seed`**：Flutter 的
tonalSpot 会把 `#1F6FEB` 推成 `#465D91`，品牌色被改掉一半彩度。
`build_theme` 已把种子字段删掉，留着会误导。

- `ThemeProvider(build=...)` 用 `use_memo(build, [])` 构建子树 ⇒ **切主题不重建
  控件树**，表单已输入内容不丢；它必须包在**最外层**（放在页面组件里会晚一帧，
  切换时闪旧配色）。
- 换主色：`theme_state().set_primary(PRIMARY_SEEDS["violet"])`；8 个种子见
  `get_api("PRIMARY_SEEDS")`。`ThemeState` 还有 `surfaces`（中性色掺多少品牌色相：
  `neutral` / `tonal`）与 `font_family`。
- 明暗三档别混：
  `toggle_mode()` 切到与**当前可见**相反那档（☀/🌙 按钮用，点了必定看得见变化）；
  `cycle_mode()` 走 `system→light→dark→system`（下拉用）；
  `set_mode("system")` 跟随系统亮度。
- 手写入口（不用 ThemeProvider 时）：

      apply_theme(page)        # 同时写 page.theme 与 page.dark_theme，
                              # 并补 page.bgcolor = ft.Colors.SURFACE

  只写 `page.theme` 等于没有深色模式（flet 在 `theme_mode=DARK` 时用的是
  `page.dark_theme`）；不补 `bgcolor` 页面底色会是 Flutter 默认的 `#121212`。

**一个陷阱：读 observable 字段不会订阅。** 订阅只发生在三处：组件参数是
`Observable`、`use_state`、`use_context`。所以组件里要用 `use_theme()`（内部是
`use_context(theme_context)`），直接 `theme_state().mode` 只会读一次。
同理，`semantic("success")` 这类 Python 算出的 hex 需要组件订阅主题才会更新；
而 `ft.Colors.PRIMARY` 这种角色名由 Flutter 解析，切主题零成本。

**按 theme_mode 的配色配置 —— 语义色控件的唯一取色入口。** `semantic("success")` 这类
hex 按调用那一刻的模式拍定，`@ft.control` 类在 `init()` 里把树建死后切主题不重绘 ——
深色模式下就是深墨字压深底，对比度崩。控件里取色一律走这份明暗两档配置：

    from ui.core.theme import themed, use_theme_colors
    from ui.core.tokens import THEME_COLORS, theme_colors

    colors = use_theme_colors()            # @ft.component 体内：订阅主题 + 当前档五色组
    colors.fill("success")                 # 实底；colors.on() 实底前景；colors.text() 文字
    colors.soft("success")                 # 12% 淡底；colors.wash() 8% 大块淡底
    themed(lambda c: _build_tag(c, ...))   # 返回随主题重绘的节点（命令式 page.add 也能用）

- 八个角色：primary / secondary / tertiary / success / warning / danger / info / neutral；
  未知角色退回 neutral；`theme_colors()` 跟随当前模式，非法 mode 退回 light；
- Tag / Button / ProgressBar / MetricCard / StatusBar 用 `themed(...)`；Tasks / Tool /
  LogContainer / CodeEditor / CodeView 在组件体内 `use_theme_colors()`；
- 新写带语义色的控件照此办理：公开函数返回 `themed(lambda colors: _build_x(colors, ...))`，
  纯构造函数只收 `colors: ThemeModeColors`，别在其它地方直接调 `semantic()`；
- 自检：`python scripts/_theme_mode_logic.py`（明暗两档 × 各控件换色 + 淡底/实底 ≥ 4.5）。""",
    },
    {
        "topic": "i18n",
        "title": "多语言：组件内 use_t，组件外 t",
        "tags": ["i18n", "翻译", "use_t", "语言切换", "格式化"],
        "body": """\
文案全部走 `ui.core.i18n`，语言包按 key 组织（内置 zh-CN / en-US，可注册新语言）。

    from ui import use_t, t

    @ft.component
    def Toolbar():
        tr = use_t()                        # 订阅：切语言时本组件重绘
        return Text(tr("app.title"))

    t("app.title")                          # 组件外（日志 / 构造菜单）：不订阅

**为什么必须用 `use_t()`**：flet 只在三处订阅 observable（组件参数是
`Observable`、`use_state`、`use_context`），组件体里直接调全局 `t()` 只读一次，
切语言不重绘。用 `use_t()` 的代价是"只有订阅过的组件更新" —— 这正是要的
（表单内容不会因为切语言被重建）。

- 注册自己的文案：`register_messages("zh-CN", {"app.title": "..."})`；
- 带数量用 `tn(key, n)`（复数规则按语言注册），富文本用 `tl(...)`；
- 缺 key 会沿 `zh-CN` 回退并记进 `missing_keys()`，不会抛异常；
- 日期 / 数字 / 列表也用这一层：`format_date` / `format_number` / `format_list`，
  `DateInput` / `CalendarPanel` 的标题与星期名已全部走它；
- 切换语言：`set_locale("en-US")`；持久化用 `FileStore`（见 `get_api("FileStore")`）。""",
    },
    {
        "topic": "overlay",
        "title": "浮层：page.overlay 的三条硬规则",
        "tags": ["overlay", "浮层", "TransparentPointer", "Message", "Notification", "点击穿透"],
        "body": """\
- **撑满宽度的浮层节点会吞掉自己那条横带里的全部点击**。`left=0, right=0` 或
  `expand=True` 的节点，即使里面只有一个居中卡片，也会挡住它下面的按钮（实测：
  10×10 的节点不吞、撑满的吞）。居中摆放改用 `ft.TransparentPointer`（空白穿透、
  子控件照常响应）；`ignore_interactions=True` **不行** —— 它连子控件一起放行，
  关闭按钮就点不到了。四角摆放用普通 `Container`，保证 `on_click` 只触发一次。
- **同一 page + 同一位置只挂一个节点**，新卡片只改里面 `Column.controls`。每次
  push 都 `page.overlay.append` 的话，浮层节点会随消息条数线性增长，还会让
  进出场动画互相打断。
- **计时不要指望取消句柄**：`page.run_task` 返回的 Future 没有 `cancel()`。
  用自增 token（`token += 1`，旧回调发现 token 不是最新就 return），合并计数与
  悬停续计时才不会出现两个计时器抢着关同一条。
- 进出场只动 `opacity` / `offset`（隐式动画在 Flutter 端插值，无逐帧回调）：
  首帧以"透明 + 偏移"挂上，隔一帧（16ms）再改终值。见 `feedback/_overlay.py`。""",
    },
    {
        "topic": "a11y",
        "title": "键盘与语义契约（Radix 范式 + WCAG 2.2 AA）",
        "tags": ["键盘", "焦点", "无障碍", "WCAG", "Radix", "契约", "Agent", "语义"],
        "body": """\
焦点与键盘不是"每个控件加个 on_key_down"，而是一份**可机检的契约**，唯一事实源在
`src/ui/core/a11y.py`（纯标准库、不 import flet，Agent 可直接 import 复算）：

    from ui.core.a11y import CONTRACT, WCAG_AA, FOCUS_CONTRACT, KeyBinding, FocusPolicy
    from ui.core.a11y import normalize_key, roving_next, grid_next, trap_focus

Agent / 开发的查询入口（不用翻源码）：

    python scripts/audit_a11y.py --list                # 47 个交互族契约键
    python scripts/audit_a11y.py --doc menu            # 单个组件的键位/角色/流程
    python scripts/audit_a11y.py --check               # 7 条门禁规则
    python scripts/audit_a11y.py --gaps                # partial 组件已知缺口
    python scripts/audit_a11y.py --contract-json a11y.json   # 导出完整机器可读契约

契约状态分三档：`native`（Flutter/Flet 原生保证，如 Tabs/TextField）、
`adapted`（框架已落地语义与键盘适配，如 menu/pagination/calendar_panel）、
`partial`（已登记、仍有已知缺口，默认审计不失败，但 `--gaps` 会列出来，禁止悄悄漏掉）。

**Flet 1.2.3 的能力边界（先认清再写）**：
- 没有 `ft.Focus` widget、`ft.Control.focus()` 或 `page` 焦点查询 API；
  自绘可聚焦节点统一用 `ft.Semantics(label=..., button=True, focusable=...,
  identifier=..., on_did_gain_accessibility_focus=..., on_did_lose_accessibility_focus=...)`。
- `ft.KeyboardKey.ARROW_DOWN.value == "Arrow Down"`、`SPACE.value == " "`，
  所以**别拿 `.value` 当契约 ID**；契约键名一律是 `KeyboardKey` 成员名
  （`ARROW_DOWN` / `ENTER` / `SPACE` / `ESCAPE` / `shift+TAB`），
  事件进来先过 `normalize_key(e.key)`。
- 焦点环只走 `ui.core.tokens.focus_ring()`：实色 `PRIMARY`、2px spread、0 blur、
  opacity 1.0（8 主色 × 明暗主题实测 PRIMARY/SURFACE ≥5.00:1，满足 WCAG 2.2 AA
  1.4.11 的 3:1 与 2.4.7 焦点可见）；不要自造半透明光晕。

**运行时原语**（`src/ui/core/focus.py`）：`use_focus_visible()`、
`focus_indicator()`、`semantic_button()`、`roving_key_handler()`、`trap_key_handler()`。
以 Radix 为范式：`roving` 组内单 Tab 停靠点 + 方向键/Home/End 走焦并跳过禁用项；
`trap` 模态内 Tab/Shift+Tab 循环且 Escape 必有退出；浮层默认可 `escape_dismiss=True`
并在关闭时 `restore_focus` 归还触发者。只有键盘/读屏走焦时亮焦点环，鼠标悬停不误亮。

新增组件时：先在 `a11y.py` 登记契约与 `wcag` 条款，再落地实现，最后补
`scripts/_a11y_logic.py` 纯逻辑断言并跑 `audit_a11y.py --check`；
文案要短且走 `ui.core.locales.t()`，避免把可访问标签堆成说明文。""",
    },
    {
        "topic": "verify",
        "title": "改完怎么验证（脚本清单）",
        "tags": ["验证", "测试", "探针", "截图", "check_all"],
        "body": """\
Python 侧不抛异常 **≠** Flutter 侧渲染成功：裸字符串混进 `controls` 只会渲染成
灰色 ErrorWidget，日志一片安静；`STRETCH` 少个 `intrinsic_height` 更是整页叠在
左上角、Python 全绿。所以改完按下表跑：

    python scripts/check_all.py                 # 唯一入口，分钟级（项数随逻辑测试增长）
    python scripts/check_all.py --stage fast    # 改样式时够用（含键盘与语义契约审计）
    python scripts/check_all.py --stage visual  # 才开窗口截图
    python scripts/audit_a11y.py --check        # 键盘与语义契约 7 条门禁
    python scripts/audit_a11y.py --gaps         # partial 组件已知缺口
    ui-mcp check                                # 索引是否落后源码 / ui / flet 版本

分项（多数是纯逻辑断言，不开窗）：

    python scripts/_tokens_logic.py             # 令牌取值与阶梯
    python scripts/_motion_logic.py             # 动效令牌、编排表与组件采纳率（无裸动画）
    python scripts/_palette_logic.py            # 色板规则 + WCAG 对比度
    python scripts/_theme_logic.py              # 主题装配（明暗两棵树）
    python scripts/_theme_mode_logic.py         # theme_mode 配色配置 + 语义色控件明暗换色 + 淡底对比度
    python scripts/_responsive_logic.py         # 响应式契约（100 条）
    python scripts/_text_logic.py               # Quote/Heading 结构不变量
    python scripts/_table_logic.py              # Table 分页纯函数
    python scripts/_input_logic.py              # Input 补高公式与前后缀内边距
    python scripts/_float_layer_logic.py        # 浮层节点复用 / 焦点保持
    python scripts/_a11y_logic.py               # 键盘与语义契约 / 导航算法 / 焦点环对比度
    python scripts/_flet_compat_logic.py        # flet 1.2.3 基线行为实测
    python scripts/_ui_mcp_logic.py             # MCP 索引、别名与经验条款契约
    python scripts/_ui_mcp_bootstrap_logic.py   # 服务启动自动建索引 / 失败回退
    python scripts/_heatmap_logic.py            # Heatmap 网格 / 色阶
    python scripts/_feedback_logic.py           # Message / Notification 栈
    python scripts/_calendar_logic.py           # Calendar 网格 / 状态机
    python scripts/_color_picker_logic.py       # 颜色数学与 hex 往返
    python scripts/_doc_check.py                # 组件文档（--strict table）

真机 / 截图（要开窗，分批跑）：

    python scripts/_ui_audit.py <module>        # 单模块渲染审计（输出 @@OK@@）
    python scripts/smoke_test.py docs.main main --routes /,/docs/quickstart,/components
    python scripts/_visual_check.py --routes /components/form/button /components/form/rating

真机交互验证要按 PID 清场（`taskkill /F /T /PID`），**绝不** `taskkill /IM flet.exe`。
截图坐标别靠肉眼估：界面缩略图与实际图像尺寸差 2 倍多，用
`scripts/_locate.py` 按像素特征定位。

Python 解释器优先用 `py -3.12`；若 shell 里的 `python` 指向未安装 flet 的版本，
改用明确的 Python 3.12 解释器路径。""",
    },
    {
        "topic": "performance",
        "title": "热路径性能：逐行 / 逐格造控件用 fast_control，先量再改",
        "tags": ["性能", "fastpath", "渲染", "构建", "bench"],
        "body": """**先量再改**（`python scripts/bench.py`）：三条曲线 —— 冷启动（子进程 import）、
组件构建（`ui()` 到控件树，无页面渲染器）、热路径纯函数。`--json` 存档，
`--baseline scripts/bench_baseline.json` 比对（超 +25% 且 ≥0.5ms 才报回归）。

**构建期的钱花在哪儿**：flet 控件是 dataclass + Prop 描述符，`ft.Container()` 会把
74 个字段逐个赋值（其中 70 个是默认值）。所以「一屏几百行」的渲染函数里：

    from ui.core.fastpath import fast_control
    row = fast_control(ft.Container, height=32, padding=..., content=...)   # ≈1.2µs
    label = fast_control(ft.Text, value=text, size=14, no_wrap=True)         # ≈1.1µs

与 `ft.X(...)` **同参同义**，但只收关键字参数（`ft.Icon(ft.Icons.ADD)` → `icon=ft.Icons.ADD`）。
首次使用会做快 / 慢等价自检，不一致 / 子类 / 非准入类自动退回正常构造；
`ui.core.fastpath.explain()` 可查 `eligible` / `verified` / `rejected` / `calls`。

**别做的事**：不要缓存已挂载的控件（冻结树不能复用）；不要在组件里每次重绘新建
`ft.Padding` / `ft.BorderRadius` / `ft.Animation`（走模块级常量或 `motion.animate()`）；
悬停 / 选中这类高频状态放在**行组件**里（`use_state`），不要放在列表对象上 —— 否则
划过一行重绘整棵树。

**回归门禁**：`python scripts/_fastpath_logic.py`（快路径等价 + 导入纯净度）、
`python scripts/_perf_logic.py`（样式缓存 / 面板闭合不构建 / 行不外包手势层）。
规范全文：`docs/performance.md`。""",
    },

]


def topics() -> list[dict[str, str]]:
    return [
        {"topic": g["topic"], "title": g["title"], "tags": ", ".join(g["tags"])}
        for g in GUIDELINES
    ]


def get(topic: str | None = None) -> dict[str, Any]:
    if topic is None or not topic.strip():
        return {
            "topics": topics(),
            "note": "用 get_guidelines('<topic>') 读全文；这些是查 API 查不到的范式条款。",
        }
    wanted = topic.strip().lower()
    for guide in GUIDELINES:
        if wanted in (guide["topic"].lower(), guide["title"].lower()):
            return guide
    for guide in GUIDELINES:
        haystack = " ".join([guide["topic"], guide["title"], *guide["tags"]]).lower()
        if wanted in haystack:
            return guide
    return {
        "error": f"没有 '{topic}' 这条",
        "topics": [t["topic"] for t in topics()],
    }
