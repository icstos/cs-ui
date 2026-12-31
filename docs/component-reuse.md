# 组件复用与组成规范

> 目标：复合组件只负责「编排」，视觉与交互统一复用本框架已实现的组件；只有底层原语和确实需要无边框内嵌 / 高亮叠层的专用编辑器才直接使用 `ft.*`。
>
> 验证：`python scripts/_reuse_logic.py`（静态 AST 白名单 + 目标组件复用断言），并随 `scripts/check_all.py --stage logic` 一起回归。

## 1. 分层规则

| 层级 | 职责 | 是否允许直接 `ft.*` |
| --- | --- | --- |
| 底层原语 | `Input` / `SelectBox` / `SearchField` / `NumberInput` / `MultiSelect` / `Slider` / `Checkbox` / `Radio` / `Switch` / `ProgressBar` / `ListTile` | 允许在自身实现文件里包一次 Flet 控件 |
| 复合组件 | `Pagination`、`Transfer`、`SearchBar`、`Tree` 示例、`AlertDialog` 示例、`Tasks`、`ImageGridView`、`Tour` 示例等 | 禁止；必须组合框架组件 |
| 专用编辑器 | `CodeEditor`、`Composer`、`ColorPicker`、`DateInput`、`DateTimeInput`、`Cascader`、`Questionnaire` 的内嵌输入 | 允许保留，但需在本文登记原因 |
| 缺失原语 | `IconButton`、`PopupMenuButton`、`ExpansionTile` | 暂无同能力框架组件，保留原生；新增框架组件后再迁移 |

### 给基础组件补「变体」而不是在调用方重写

窄槽位需要更紧的内边距、对齐或只读态时，优先给基础组件增加语义明确的属性，而不是在复合组件里复制一张裸 Flet 控件：

- `Input.text_align = ft.TextAlign.START | CENTER | ...`：分页跳页框用 `CENTER` 对齐数字。
- `Input.tight = True`：工具条窄槽位横向留白 12 → 4，高度 / 圆角 / 聚焦描边不变。
- `SelectBox.tight = True`：内嵌工具条紧凑档，左 4 / 右 0、箭头 16px，76px 宽可完整显示两位数字。
- `SearchField.disabled = True`：只读 + 禁用回调，由调用方 `palette` 负责降灰。
- `Slider.width` / `RangeSlider.width`：工具条固定轨道长度（如 ImageGridView 头部 180px）。

## 2. 已完成的复用映射

| 位置 | 原实现 | 现复用 | 说明 |
| --- | --- | --- | --- |
| `navigation/pagination.py` 跳页框 | `ft.TextField` | `Input(tight=True, text_align=CENTER)` | 保持 48px 宽、32px 基线，圆角统一 6px |
| `navigation/pagination.py` 条数下拉 | `ft.Dropdown` | `SelectBox(tight=True, editable=False)` | 76px 基准、数字可见、不可输入筛选 |
| `input/transfer.py` 列内搜索 | `ft.TextField` + 自绘搜索图标 | `SearchField(palette=...)` | 面板底色 + 细线，禁用只读且降灰 |
| `input/search_bar.py` 建议行 | `ft.ListTile` | `display.ListTile` | 紧凑密度 40px 行高，与列表页一致 |
| `layout/list_view.py` 示例行 | `ft.ListTile` | `display.ListTile` | 同上 |
| `layout/page.py` 示例行 | `ft.ListTile` | `display.ListTile` | 同上 |
| `display/tree.py` 过滤示例 | `ft.TextField(height=40)` | `SearchField(width=240)` | 32px 基线、聚焦态与全站一致 |
| `feedback/alert_dialog.py` 邀请表单 | `ft.TextField(prefix_icon=...)` | `Input().ui(prefix=...)` | 标签 + 32px 输入 + 居中前缀图标 |
| `feedback/progress_bar.py` 示例滑块 | `ft.Slider` | `input.Slider` | 复用框架滑块（32px 高与气泡逻辑） |
| `feedback/_tour_spec.py` 示例开关 | `ft.Switch` | `input.Switch` | 复用自绘 40×24 轨道与居中滑块（演示随 SPEC 拆分） |
| `ai/tasks.py` 进度条 | `ft.ProgressBar` | `feedback.ProgressBar(progress=...)` | 轨道自动取前景色 15% 透明 |
| `display/image_gridview.py` 尺寸滑块 | `ft.Slider` | `input.Slider(width=180)` | 复用框架滑块与回调语义 `float -> None` |

## 3. 仍保留原生 `ft.*` 的登记清单

| 文件 | 原生控件 | 保留原因 |
| --- | --- | --- |
| `input/input.py` | `TextField`、`IconButton`（清除按钮） | `Input` 自身的底层实现 |
| `input/select_box.py` | `Dropdown` | `SelectBox` 自身的底层实现 |
| `input/search_field.py` | `TextField` | `SearchField` 自身的底层实现 |
| `input/number_input.py` | `TextField` | 数字框 + 步进按钮一体化实现 |
| `input/multi_select.py` | `TextField` | 多选标签 + 输入组合的底层输入 |
| `input/date_input.py` / `datetime_input.py` | `TextField` | 面板触发态需要 `ignore_pointers` / 无边框 |
| `input/_color_picker_view.py` | `TextField` | 色值十六进制 / RGB 数值是面板内无边框专用输入（ColorPicker 视图层） |
| `input/code.py` | `TextField` | 代码编辑器需要透明输入层叠在高亮层上 |
| `input/cascader.py` | `TextField` | 级联面板内的无边框过滤输入 |
| `ai/questionnaire.py` / `ai/composer.py` / `ai/chat_container.py` | `TextField` | 问卷行内填空、对话输入多行/附件槽位等专用编辑区域 |
| `layout/expander.py` | `ExpansionTile` | 折叠面板底层原语（暂无替代框架组件） |
| 各组件内 `IconButton` / `PopupMenuButton` | 原生实现 | 框架暂无对应 `IconButton` / 弹出菜单组件，待补充后再迁移 |

## 4. 新增组件 / 修改组件自检

1. 先查本目录已有组件能否直接组合；禁止复制同功能 Flet 控件。
2. 只在底层原语文件内出现 `ft.TextField` / `ft.Dropdown` / `ft.Slider` / `ft.ListTile` / `ft.Switch` / `ft.ProgressBar`。
3. 需要窄槽位、居中、只读等差异时，给基础组件加显式参数并补契约断言。
4. 新例外必须更新 `scripts/_reuse_logic.py` 白名单与本文登记清单，否则 `logic` 阶段会失败。