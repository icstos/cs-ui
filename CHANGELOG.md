# Changelog

本项目的所有重要变更都记录在此文件中。

格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### Changed

- 拆分巨型组件模块，保持公开导入路径与行为不变：
  - `advanced_tabs`：纯逻辑 `advanced_tabs_logic.py`（原 `_tab_logic.py` 保留兼容
    re-export）、状态机 `advanced_tabs.py`、视图 `_advanced_tabs_view.py`、文档
    `_advanced_tabs_spec.py`；渲染从状态机中独立出来，`SPEC` 改为按需加载。
  - `tour`：纯逻辑 `tour_logic.py`（锚点 / 卡片 / 遮罩 / 宿主几何）、状态机
    `tour.py`、视图 `_tour_view.py`、文档 `_tour_spec.py`。
  - `color_picker`：纯逻辑 `color_picker_logic.py`、状态机 `color_picker.py`、
    视图 `_color_picker_view.py`、文档 `_color_picker_spec.py`。
  - 拆分涉及的 `advanced_tabs` / `tour` / `color_picker` 拆分后各文件均 ≤ 870 行
    （最大为 `advanced_tabs.py` 的 865 行），所有函数带完整类型注解；
    纯逻辑模块可直接 import 复算，`SPEC` 不再随导入组件构建。
- ui-mcp 索引内容刷新：组件描述统一取官网 `SPEC` 摘要；`Text` 与普通函数组件
  （`Button`、`Tag`、`MetricCard`、`MenuBar`、`StatusBar`、`ProgressBar`、`CodeEditor`）
  补齐进索引与组件清单；同步 README 索引统计与「三套组件形态」说明。
- 统一输入类组件的变化回调契约：公开回调为 `on_change: Callable[[T], None] | None`
  （`T` 与 `value` 同类型），旧回调名保留为 deprecated 别名，主回调与别名同时触发
  且值只写一次（`Switch.on_toggle`、`Slider.on_value_change`、`RangeSlider.on_value_change`
  旧两参签名、`Radio.on_select`、`Calendar.on_select`、`Menu.on_select` 等）；
  内部写回方法改名为 `_apply_change` / `_write_value`，不再占用 `on_change` 名。
  - 新增 `Input.on_change(str)`、`Checkbox.on_change(bool)`、`CheckboxGroup.on_change(list[str])`。
  - **迁移**：`SelectBox.on_change` 由「接收 flet 原始事件」改为接收最新的值
    （`str | None`）；需要原始事件的旧调用改用 deprecated 别名 `on_change_event`。
    `SegmentedButton.on_change` 同理改为接收 `set[str]`，原始事件走 `on_change_event`。
    `Transfer.on_change` 改为单参接收 `target_keys`（`list[str]`）；旧三参签名
    `(target_keys, direction, moved)` 仍兼容调用（内部按签名适配，deprecated）。
    `Calendar` / `Menu` 新增 `on_change` 值回调（`date` / `selected_key`），旧 `on_select` 保留。
  - 日期回调注解收窄为 `datetime.date | Sequence[datetime.date] | None`（DateInput）
    与 `datetime.datetime | None`（DateTimeInput），清理全部裸 `Callable | None` 与
    `Callable[[object], None]` 注解；`ui.core.events` 新增 `ChangeCallback` / `notify_change`。
  - 新增 `scripts/_event_api_logic.py`：基于 `api.json` 白名单校验输入组件事件名与签名、
    禁止裸 `Callable`、断言 `Checkbox` / `CheckboxGroup` / `Input` 具备 `on_change`，
    并验证新旧回调同时触发与值只写一次；同步更新受影响组件 SPEC 事件说明与示例。

### Fixed

- 修正文档与实际实现不一致的描述：README 两语的代码类组件说明、组件 / 数据类 /
  函数 / 页面数量、CHANGELOG 单文件行数统计，以及 `ui_mcp.guidelines` 的组件数量
  口径；新增 `scripts/doc_stats.py` 数字锚点校验并纳入 `check_all.py` docs 档位。
- 修复 `App.run()` 吞掉所有异常、退出码仍为 0 的问题：启动渲染失败时清掉残留
  浮层，在页面上渲染错误控件（异常摘要 + 可滚动 traceback + 提示），窗口关闭后
  以 `SystemExit(1)` 结束（`__cause__` 为原始异常）；`ft.run` 自身抛出的启动前
  异常记录日志后原样上抛。补充 `ui.app.error_title` / `ui.app.error_hint` 三语
  文案与 `scripts/_app_logic.py` 单测。
- 修复 ui-mcp 中 `Text` 缺失、`list_components()` 漏掉普通函数组件的问题。
- 修复 ui-mcp 类型描述携带 `Annotated[...]` 闭包内存地址、索引内容不可复现的问题。

## [1.2.3] - 2026-12-31

### Added

- 新增 `Heading` 组件：默认按 H2（28px / 700 / 行高 1.366）呈现的常用标题入口。
- 新增页面级 `UiSession`：同进程多页面的主题、语言、窗口档位、减弱动效等设置互不影响。
- 引入 `motion` 动效令牌与编排规范，把零散动画收口为统一设计。

### Changed

- 重构 `Rating`、`PageLayout`、`Step` 组件，改用 `ft.component` 设计。
- 优化明暗主题配色，语义色控件随 `theme_mode` 自动切换。
- 避免直接访问 Flet 私有实现，浮层能力不可用时改为安全重建的降级路径。
- `ui.ai` 等组件默认文案支持多语言，英文 / 繁体界面不再显示硬编码中文。
- 补齐项目类型注解，收敛分页 / 日期复用逻辑，清理未使用代码与导入。
- 整体性能优化；优化居中、文本可复制等交互细节。
- 适配 flet V1.2.3，依赖调整为 `flet[all]>=1.2.3,<1.3.0`。
- ui-mcp：`examples.json`、`api.json`、`docs.json` 不再纳入 Git，由 `build()` 运行时生成，
  服务启动时自动补齐缺失或过期的索引。

### Fixed

- 修复文档站引用不存在的组件 `Heading`（`from ui import Heading` 报错）的问题。
- 修复 `Tag` 组件使用问题。

## [1.2.2] - 2026-12-30

### Added

- 完善焦点、键盘与语义（a11y）契约体系。

### Changed

- 基于标准字号与行高，科学优化组件尺寸（如 14px 字号输入框高度 32px、紧凑型 `Switch`）。
- 提升组件复用性：子组件优先复用 cs-ui 内部实现，而非重新包装 flet 控件。
- `DateTimeInput` 时 / 分步进实时响应；日期类组件中非本月日期的数字颜色变浅。
- 优化组件居中与显示效果等细节。
- 适配 flet V1.2.2。

## [1.2.1] - 2026-12-27

### Added

- 添加 MIT 许可证。

### Changed

- 根据 flet V1.1.4 至 V1.2.0 的更新深度梳理项目，去除面向旧版本的兼容与冗余设计。
- ui-mcp 适配 V1.2.0，更新索引与组件描述。
- 适配 flet V1.2.1。

### Fixed

- 修复浮层应用问题。
- 修复 `Input` 高度偏低的问题。

## [1.2.0] - 2026-12-25

### Added

- 原生实现 `Code`、`CodeEditor`、`CodeView`、`Json` 组件（不依赖 `flet-code-editor`）：
  语法高亮、行号、折行开关、复制成功动态反馈、JSON 节点折叠等。
- 新增 `AdvancedTabs` 高级标签页组件：拖拽排序、左右拆分拖拽等。
- 框架默认使用阿里巴巴普惠体 + JetBrains Mono 等宽字体，并补齐 Bold 字重文件。

### Changed

- 响应式布局设计：各组件与 docs 官网适配不同设备与屏幕尺寸。
- 补齐全量类型注解；逐组件分析并优化性能。
- 统一按钮风格，优化 `FilePicker`、`FileSaver` 等组件的按钮与 `ui.Button` 一致。
- `SelectBox` 呈现效果、`StatusBar` 圆点（8px）、`FormRow` 必填标记居中等细节优化。
- 代码块中文字体优先阿里巴巴普惠体，英文保持 JetBrains Mono。
- 收敛 `Code` 相关组件的文件名 / 路径展示，由 docs 按需在对应区域展示。
- docs 官网视觉、布局与颜色指南完善；代码展示统一使用 `Code` 相关组件。
- 适配 flet V1.2.0 正式版；ui-mcp 面向省 Token、高效率继续优化；注释按「代码即文档」重构。

### Fixed

- 修复 `CodeEditor` 中按 Tab 光标异常跳转到末端的问题。
- 修复代码块语法高亮失效的问题。
- 修复 `Button` 组件未正常应用字体的问题。
- 修复与 `cs-markdown-editor` 集成相关的标签问题。

## [1.2.0.dev0] - 2026-12-09

### Added

- 新增 `AutoComplete` 自动完成输入组件。
- 新增 `Tour` 漫游指引组件。
- 新增 AI 组件大类及组件：`Composer`（对话输入框）、`Tasks`（任务列表）、
  `Questionnaire`（问卷）、`Tool`（工具调用卡）、`ChatContainer`（对话容器）。
- `Rating` 支持悬停放大预览与实时编辑反馈；`Button` 增加多款样式、扁平化与动效。
- docs 官网新增颜色、排版、图标指南页，组件二级菜单按英文名称排序。

### Changed

- 面向扁平化设计优化组件视觉：按钮、对话框、开关、复选框等配色与样式统一。
- `AlertDialog` 重构：去除冗余横线，统一高度与示例。
- 文件选择相关组件移动到表单分类。
- 适配 flet V1.2.0.dev0，`flet-charts` 固定同一基线；后续在 1.2.0 升级为正式版。
- ui-mcp 重构：最少调用次数、最低 Token 消耗、最快控件定位。
- 清理冗余代码、注释与旧版本兼容元素，优化 Python 3.12+ 语法与代码架构。

### Fixed

- 修复 `Step` 点击时 `RuntimeError: Frozen controls cannot be updated` 及竖向连接线插入圆中的问题。
- 修复 `Tag` 示例文字未垂直居中、`AlertDialog` 自定义正文高度异常的问题。
- 修复 `Tour` 首次与后续弹窗按钮风格不一致的问题。
- 修复 `Notification.success()` 参数 `title` 冲突报错。
- 修复 docs 官网底部出现大块灰色框的问题。

### Removed

- 移除面向旧版本的兼容代码、冗余 UI 元素与无效功能。

## [1.1.4] - 2026-11-28

### Changed

- 适配 flet V1.1.3 / V1.1.4。
- 美化语义图标：去除图标周边浅色背景、放大图标，保持简洁清晰。
- docs 导航与标题统一采用「英文 中文」的组件名称形式。
- 优化各平台字体配置，移除未使用的 `AlibabaPuHuiTi-3-55-Regular.otf` 以减小包体积。

### Fixed

- 修复 `ColorPicker` 弹出面板输入框逐字符修改时失焦的问题。
- 修复 `Loading` 组件运行显示为灰色块的问题。

## [0.3.1] - 2026-11-16

### Added

- 新增 `SearchField`、`MenuBar`、`FormRow`、`MetricCard`、`Kbd`、`StatusBar` 组件。
- 新增全局字体配置，应用无需额外配置字体。

### Changed

- 面向一致性统一框架按钮风格，并同步 `FilePicker`、`FileSaver` 等组件的按钮。
- 正文字号默认调整为 14px；设计统一配色方案并基于 flet `Theme` / `ColorScheme` 适配。
- 融入黄金比例优化行距、字距、行高、字重与对比度。
- 面向响应式设计优化整体框架与组件。
- 全局性能优化；清理冗余元素与历史兼容代码。
- ui-mcp 跟随组件更新适配。
- 适配 cs-video-player、cs-project-management、cs-search、cs-markdown-editor 等应用。
- docs 官网内容与结构更新。

### Removed

- 移除 `flet-audio`、`flet-video`、`flet-webview`、`flet-code-editor` 依赖，
  音频 / 视频 / PDF 阅读相关能力拆分到 `cs-music-player`、`cs-video-player`、`cs-pdf-reader` 等独立应用。

### Fixed

- 修复 `Rating` 的 `RuntimeError: Frozen control cannot be updated`。
- 修复 `Menu` 子菜单有选中项时无法取消展开的问题。
- 修复 `Quote` 页面内容重叠的问题。

## [0.2.0] - 2026-11-07

### Added

- 实现 `docs/` 官网介绍程序，作为基于 cs-ui 构建的组件文档站；`demo.py` 升级为官网级文档生成程序。
- 新增组件：`Cascader`、`Tree`、`Step`（替代 `Timeline`）、`Descriptions`、`Heatmap`、
  `Notification`（由 `Toast` 更名）、`Calendar`、`Transfer`、`Carousel`、`Menu`、`NumberAnimation`。
- 新增 i18n 国际化支持（简体中文 / 繁体中文 / 英文），并完成框架与组件层面的多语言适配。
- 各组件实现文件内嵌 SPEC 介绍（定义、构成、何时使用、示例、API），支持直接运行查看。

### Changed

- 日期选择器完善：支持周 / 月 / 年、多选、多个月、多年份以及日期 / 月份范围。
- `NumberInput` 参考 layui 优化：区分左右与右侧堆叠按钮、精度、后缀等。
- `Message` 与 `Notification` 职责区分：前者用于主动操作反馈，后者用于系统级被动通知。
- 分页组件由 `Paging` 更名为 `Pagination`。
- 图表子包采用懒加载，避免常规导入时加载 matplotlib / plotly。
- 适配 flet V1.1.0；更新 demo 代码与脚本；重构 docs 组件展示为两级菜单。

## [0.1.1] - 2026-11-02

### Added

- 实现 `ui-mcp`：参考 flet-mcp 的组件库 MCP 服务，为 AI Agent 提供组件 API 索引与查询。
- 新增国际化（i18n）基础设施（简体中文 / 繁体中文 / 英文），方便后续扩展语言。

### Changed

- 升级 flet 至 V1.0.5。
- 优化 `Expander` 效果；同步优化 demo 与 cstos 应用。
- 整体（框架级、组件）多语言适配并更新 `demo.py`。

## [0.1.0] - 2026-10-13

### Added

- 新增 `MultiSelect` 多选下拉组件、`IconButton` 图标按钮、`ui` logger 与 `MyControl` 示例。
- 跟进 flet 0.86.0 与 1.0.0，更新 `examples/demo.py` 并补齐各组件与 demo 效果。
- 引入声明式输入组件与 `State(InputState) -> ui(State)` 设计。

### Changed

- 输入类与时间类组件持续重构：`DateInput`、`DateTimeInput`、`TimeLine`、`ColorPicker` 等。
- 升级项目依赖并对齐 flet V1.0.0 API；统一 Ruff 双引号风格与代码细节。

### Fixed

- 修复 `Toast` 组件 `RecursionError: maximum recursion depth exceeded`。
- 修复运行时错误与若干细节问题。

## [0.0.5] - 2026-05-27

### Added

- 初始化 cs-ui 项目与 README，基于 flet 0.85.x 添加首批基础控件。
- 建立声明式组件写法、状态输入设计与示例文档。

### Changed

- 梳理框架结构：引入 `ft.control`、`ft.component`、路由与控制机制，统一绝对导入路径。
- 面向 Python 3.12+ / 3.13 语法整理代码风格，进行多轮代码优化与细节打磨。
- 清理无意义的冗余函数（如 `resolve_icon()`），重写部分输入组件实现。

### Fixed

- 修复早期运行时错误与声明式改造过程中的显示问题。
