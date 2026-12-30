# 组件尺寸规范（Sizing Guidelines）

本规范约束 cs-ui 全部组件的逻辑像素尺寸，目标是让同一屏里的控件**各自站对档位、共享同一条中线**，并让用户、开发者与 AI Agent 读到的是同一套取值。实现以 `ui.core.tokens` 为唯一事实源，`scripts/_sizing_logic.py` 与各组件逻辑测试负责防止回退。

## 1. 基准与推导

| 项 | 取值 | 依据 |
|---|---|---|
| 网格 | 4px 基准，控件三档按 **8px 步进** | 24 / 32 / 40 与 4px 间距网格同源，允许 28 / 36 等半档存在但不作为默认 |
| 正文锚点 | `FONT_SIZE["body"] = 14` | 桌面界面正文舒适区（13–15px）的中位；14px 配 1.618 行高得到 22.65px 行盒 |
| 默认控件高 | `CONTROL_HEIGHT["md"] = 32` | 行盒 22.65 + 上下约 4.7px；对齐 Ant Design / Element Plus / Fluent 桌面默认值，视觉密度明显优于 36 |
| 控件三档 | `sm 24 / md 32 / lg 40` | 行内小控件 / 默认表单与按钮 / 主操作与强调入口 |
| 图标 | `ICON_SIZE`：12 / 14 / **16** / 18 / 20 / 24 / 32 | 同行图标取 16（比正文大 2px 才站得稳）；默认按钮内图标 16，三档按钮 14 / 16 / 18 |
| 圆角 | `RADIUS`：`sm 4 / md 6 / lg 8` | 控件（输入框 / 按钮 / 下拉 / 数字框 / 面板输入框）统一 `md = 6`；浮层 / 卡片 / 面板 `lg = 8`；标签 / 徽标 / 小方块 `sm = 4` |

> 不要给组件另设一套高度常量。需要新尺寸时先判断它属于哪一档；确实属于新层级，再进 `tokens.py` 并补 `_sizing_logic.py`。

## 2. 组件几何速查

### 2.1 输入与操作

| 组件 | 高度 / 几何 | 备注 |
|---|---|---|
| `Input` | 32 高，6px 圆角，横向 padding 12（`tight=True` 收到 4） | 单行装饰 `min_height = max_height = 32`；`INPUT_PADDING_Y ≈ 8.3`；多行输入按行数自然增高；分页跳页框复用 `tight` + 居中对齐 |
| `Button` | 三档 24 / 32 / 40，字号 12 / 14 / 16，图标 14 / 16 / 18 | 横向 padding 8 / 12 / 16，纵向 padding 一律 0，由 `Alignment.CENTER` 负责垂直居中 |
| `NumberInput` | 32 高，6px 圆角；步进按钮宽 22 / 28 / 34，图标 14 / 16 / 18 | 与 Input 同圆角同基线 |
| `PanelField` 系（`DateInput` / `DateTimeInput` 等） | 输入框 32 高 / 6px 圆角；浮层 8px 圆角 | `FIELD_HEIGHT = CONTROL_HEIGHT["md"]` |
| `SelectBox` | 32 高，6px 圆角（`tight=True`：左 4 / 右 0、箭头 16） | 下拉面板 8px 圆角；分页条数下拉复用 `tight` + 固定宽 76 |
| `MultiSelect` | 输入框 32 高；选项行 32；框内搜索 24；页脚 36 | Chip 字号 12；面板 8px 圆角 |
| `SearchField` | 默认 32 高 | 行内搜索框，与 Input 可并排 |
| `SearchBar` | 40 高，8px 圆角，无投影；左侧图标 18，正文 14 | 承载搜索建议 / 提交；比普通输入高一档，作为页面级入口 |
| `SegmentedButton` | 32 高，`COMPACT` 密度，横向 padding 12 纵 0，图标 16，圆角 6 | 与按钮 / 输入同基线 |
| `Transfer` | 列头 40，搜索 32，行高 32 + 2px 缝，箭头按钮 32×32，复选框 16（命中 24） | 两列等宽 240，列高 320 |
| `Slider` / `RangeSlider` | 控制盒 32 高，轨道与滑块在盒内垂直居中 | 原生 Flutter 滑块 48 高在桌面端过松，显式收至 32；演示标签宽度需容下最长的标签 |
| `Switch` | 自绘轨道 **40×24**，滑块 **18**，滑块距轨道边 3；命中区 **40×32** | 弃用原生 52×32；保留 `Semantics(toggled/label/focusable/on_tap)` 与焦点环；滑块 `animate_position`、轨道 `animate` 均走 `motion.state`（150ms ease-out） |
| `Checkbox` | 方框 18（圆角 4），`VisualDensity.COMPACT` | 行高从原生 ~42 收到约 32–40，与 Radio / Switch 同级 |
| `Radio` | 行高约 32 | 与 Checkbox / Switch 同列不跳档 |
| `Rating` | 点击区 32×32，星标 24 | 悬停放大 115% 只动内层，不挤动邻星 |
| `CalendarPanel`（浮层日历） | 格宽 34 / 格高 32 / 圆角 6；页头 36、星期 24、页脚 36；选中圆 28；栅格 238×216；面板高 307；月/年单格 52，连条 32 高、端头圆角 16 | 页头 / 页脚内嵌 28px 导航按钮，上下各留 4 |
| `Code` / `CodeView` | 顶栏 28，工具按钮 24，菜单项 32，最小高 48；CodeView 折叠标题使用 `compact` 32 | 行号与正文同基线 |
| `ColorPicker` | 底部操作栏 36 | 取色区按宽度自适应 |

### 2.2 展示、反馈与布局

| 组件 | 高度 / 几何 | 备注 |
|---|---|---|
| `ListTile` 子类 | 默认 `dense=True`、`VisualDensity.COMPACT`，`content_padding` 横 12 纵 4 | 主行 14、副行 12；尾部 Switch 用紧凑 40×24 |
| `Calendar`（展示） | 日期格高 40，选中圆点 28，星期行 28 | 圆点上下各留约 6px 呼吸 |
| `Tree` | 行高 32，勾选命中区 24 | 与列表常规密度一致 |
| `Table` | 表头 40，数据行 40（`min = max`） | 固定行高 `expand` 交给调用方；不要叠加 36 表头 / 自定义 `bottom_padding` / `expand=False`，会压窄列并裁掉分页 |
| `Tabs` | 标签栏高 40 | 不要给 `ft.TabBar.padding` 传 `ft.Padding`（会整块灰屏）；用 `label_padding` 与 `height` |
| `Expander` | 标题行三档 32 / 40 / 48（compact / default / comfortable） | 默认 40 与控件 `lg` 对齐；内容区上下 padding 随密度 |
| `Step` | 大圆点 28，简洁徽章 24；圆点与标题间距 8、标题与描述 4；垂直行距 24、轴轨间距 12 | 28 圆点容 16 图标并留 12 |
| `MetricCard` | 图标块（chip）32 | 数值 24、标签 12 |
| `FormRow` | 标签列宽 96，标签与控件间距 8；示例总宽 420 ⇒ 控件列宽 316 | 示例中的 `Input` / `SelectBox` 必须 `.ui()` 后再传入，并显式给定宽 316（纵排 420），否则会渲染成灰块 |
| `Empty` | 默认块高 120；带动作时 160 | 保证图标 / 提示 / 按钮三层不溢出 |
| `Message` | 正文 14，padding 16 / 10，清空按钮 24 | |
| `Notification` | 横向 padding 12，宽 360 | |
| `AlertDialog` | 操作按钮默认 32 高 | 继承 Button 基线 |

### 2.3 导航与 AI

| 组件 | 高度 / 几何 | 备注 |
|---|---|---|
| `Menu` | 行高 `large 44 / default 36 / small 28`；圆点 6 | 默认 36 比 32 控件多 4px 呼吸，层级 / 子项按同档递减 |
| `StatusBar` | 高 28，状态点 8 | |
| `AppBar` | 栏高 56，示例头像 32 | |
| `Pagination` | 页码 / 翻页按钮 32×32、圆角 6；跳页输入复用 `Input(tight=True, text_align=CENTER, width=48)`；每页条数复用 `SelectBox(tight=True, editable=False)`，默认 76 宽（2 位数基准，3 位起每多一位 +8）；翻页箭头 18，下拉箭头 16 | 与默认控件同基线；组成复用规则见 `docs/component-reuse.md` |
| `Composer`（AI） | 输入区 32 基线，发送 / 附件按钮 32 | 多行输入自然增高 |

## 3. 对齐与居中规则

1. **同排同基线**：输入框、下拉、日期、数字框、按钮、分段按钮、滑块、Rating、Switch 命中区默认高度统一 32；同一行不允许 32 与 36/40 混排。
2. **固定高度 + 中心对齐**：按钮、SegmentedButton、Switch 等用固定高度配合 `Alignment.CENTER`（或 `Row` 的 `VERTICAL_ALIGNMENT`）垂直居中；纵向 padding 归零，避免「高度 − 文字」被双侧 padding 重复挤压。
3. **图标与文字**：图标用独立 `ICON_SIZE`，不要塞进 `FONT_SIZE`；同行默认 16，正文 14。
4. **命中区不小于视觉体**：Switch 命中区 40×32 大于轨道 40×24；Tree / Transfer 勾选命中 24 大于方框 16；Rating 点击区 32 大于星标 24。
5. **中文标签留宽**：`Slider` 等带标签控件要按「最长标签字数 × 14 + 冒号」预留宽度（如「价格区间：」需 72，而不是 64），避免 32 高行内折成两行。
6. **浮层与投影**：控件圆角 6、浮层圆角 8；SearchBar 等页面级条形不叠投影，靠表面容器色与描边分层。
7. **表格与标签栏等高**：Table 行 / 表头与 Tabs 栏统一 40，形成比 32 表单高一级的「容器级」节奏。

## 4. 三端体验约定

- **用户**：默认 32 的输入行更紧凑但不挤字；32 / 40 / 48 的间距阶梯和统一 6px 圆角让页面更安静、对齐更稳；紧凑 Switch、Checkbox、Slider 避免「一行一个大块」。
- **开发者**：改尺寸先改 `tokens.py` 或组件单一常量；控件高度、圆角、图标、字号都从令牌取值；新组件不写裸数字，不复制同源常量。
- **AI Agent**：`tokens.CONTROL_HEIGHT` / `RADIUS` / `ICON_SIZE` 与组件模块级常量（如 Switch `TRACK_W`、Table `TABLE_ROW_HEIGHT`、Tabs `TAB_HEIGHT`）命名固定且可检索，`scripts/_sizing_logic.py` 提供可执行契约，Agent 可用一条命令校验而不是靠截图猜。

## 5. 修改流程与验证

1. 改 `src/ui/core/tokens.py` 或在组件内改几何常量（优先引用令牌）。
2. 同步受影响组件的文案 / 示例 / API 说明。
3. 跑逻辑回归：`python scripts/check_all.py --stage logic`（含 `_sizing_logic.py`）。
4. 跑文档回归：`python scripts/check_all.py --stage docs`，确认三语文案与示例未漏。
5. 真机截图复查：`python scripts/_visual_check.py --routes /components/... --scroll N --boot 9`，输出在 `output/_visual_check/`；检查灰块、溢出、折行与对齐。
6. 若改了共享令牌，再跑 `--stage fast` 与暗色模式代表页。