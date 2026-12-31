# Roadmap
- 多语言：i18n
- 代码即文档，ui代码生成文档网站（docs/）
- ui-mcp：
精致的组件
流畅的动画
- [ ] 2026-11-23：中英文配置不同字体
一套跨平台的Python UI组件库
- 组件：简洁、易用、功能强大
- 跨平台：一套代码支持多个平台
扁平化设计（Flat Design）
  
面向智能体交互


- 基于ui-mcp，生成AGENTS.md
```ini
vibe coding守则
 先查后写：生成前先调用 ui-mcp get_api / search_examples / get_guidelines，不凭记忆猜组件签名与令牌名。

02 一次一件事
一条提示词只对应一个编号的问题点，必须带明确的验收命令；不在同一轮里顺手重构别的模块。
03 令牌优先
组件里不写裸色值、裸字号、裸圆角、裸动画参数；统一走 ui.core.tokens 与 typography.text_style。

04 断言不写死值
测试断言不变量（对比度极差、刻度单调、状态层递进），换品牌色相时不会假报警。
05 门禁闭环
改样式至少跑 check_all --stage fast；改组件补 SPEC 与示例；改导出表跑 gen_ui_registry.py --check。

```


## 设计原则
整体风格：科技感、简约现代、轻量化动效

### 高性能
- 输入零延迟、操作毫秒级响应、滚动流畅不卡顿
- 极致响应速度与极低资源占用
面向设计原则：高性能，优化UI框架设计与实现
### 美观
- 美观：精致、现代化、高级感
- 质感：精致、细腻、高级感
高颜值
美观：合理融入黄金比例与三分法则，科学设计行距、字距、行高
优化UI框架美观性，合理融入黄金比例与三分法则，科学设计行距、字距、行高、字重，美化对比度设计，提高可读性。
**质感细腻精致**：圆角、阴影、渐变恰到好处
### 简洁
 简洁：界面整洁、清晰，合理对比度（文字与背景等的不同可视化层级），提高可读性与可访问性

### 准确清晰有效
- 状态可见原则（Visibility of system status）： 系统应该让用户时刻清楚当前发生了什么事情，也就是快速地让用户了解自己处于何种状态，对过去发生、当前目标、以及对未来去向有所了解，一般的方法是在合适的时间给用户适当的反馈，防止用户使用出现错误。
- **反馈** — 每一次操作都要有可见的回应：悬停、选中、加载、结果。点了没反应比报错更糟。
- 清晰：对用户而言，每个服务、功能与操作是明确的。从视觉（颜色、样式、间距、字号、字距、行高、行距、图标等）、布局（大小、位置）、交互三个部分
- 主次与层级：通过色彩、大小（文字大小、卡片块的大小）等
- 间距统一协调：卡片间距、内边距遵循统一的视觉节奏
- 

### 动效-交互
- 流畅、自然，每个动效都有意义
- 克制但有惊喜感，比如hover时的微妙反馈
- 动效像物理一样缓入缓出并稳稳落下，不弹、不抖、不越界。
- **动效流畅自然**：hover、transition效果丝滑不生硬
#### 示例
- Input组件激活时边框变框架主颜色显示
### 一致性
 一致性：颜色、字体、图标、布局
- 统一：统一风格、颜色，设计、间距、圆角、阴影

静态组件与交互式组件各守一套范式；同样的"划过"在菜单、分页、日历、穿梭框里
  是同一个轻重
 面向一致性：颜色：设计一套一致的配色方案，确保组件与整体框架的和谐
 使用一致的配色方案：使用 631 原则来平衡配色：配色的时候使用 60% 主色、30% 辅助色和 10% 强调色，以创建视觉上和谐的效果。
 使用 631 原则来平衡配色：配色的时候使用 60% 主色、30% 辅助色和 10% 强调色，以创建视觉上和谐的效果。
### 响应式布局
- 在不同的设备（桌面端与移动端）和屏幕尺寸上都能正常显示，并保持良好的用户体验

- 先为小屏而做，断点跟着内容走，不跟着模板走
- **效率** — 默认值对得起"直接用"；异常路径不静默（不报错但画出灰块是这里最大的敌人）。
- **可控** — 颜色、间距、字号都能从令牌推翻，组件里没有裸值。
### 标准化、模块化、可组合性

### 灵活性

### 可定制性
 可访问性：考虑到所有用户的需求，包括视力障碍、听力障碍等特殊群体。在设计过程中，应该尽量使用清晰的文字、图标和颜色，避免使用过于复杂的动画和特效。

- 强大：覆盖可能的所有界面设计开发需求
### 意图与情感
与用户建立情感连接
每个设计元素都有明确目的

## UI 特性
- 可维护性
- 可靠性
- 
## 方向
色彩、排版、布局、图片、图标、组件、动画
- 可定制性
- 开发者体验
- 一致性：提升整体感
  - 排版：行高、字距
  - 字体、字号、字重
  - 配色方案：参考WCAG 2.1 / M3 色彩体系，对表面、前景、交互、强调、数据
- 对比与强调：通过对比不同元素之间的差异，突出页面中的重点。比如不同的颜色、字体大小、字重，使标题、正文等具有层次感。
- **一致** — 静态组件与交互式组件各守一套范式；同样的"划过"在菜单、分页、日历、穿梭框里
  是同一个轻重。
- **反馈** — 每一次操作都要有可见的回应：悬停、选中、加载、结果。点了没反应比报错更糟。
- **效率** — 默认值对得起"直接用"；异常路径不静默（不报错但画出灰块是这里最大的敌人）。
- **可控** — 颜色、间距、字号都能从令牌推翻，组件里没有裸值。

字号：一般说是14px（客户端） -16px（网页），
字重：正文使用 400（Regular）
字号：

颜色
- 语义化颜色
- 清晰的层级
- 有意识的强调
light, dark
accent
accent-hover
accent-foreground
accent-soft-hover
accent-soft-foregound
使用语义命名（primary、secondary、tertiary、danger），而非视觉描述（solid、flat、bordered）

一般圆角：4px
反馈类圆角：4px
卡片圆角：8px

行高：1.5
文字粗细：normal

任务状态：
Success
Error
Warning
Waiting
Running
Skipped
Canceled
Invalid
Initial

成员状态
ready：绿色：就绪，等待任务
busy：蓝色：忙碌，正在执行任务
restarting：紫色：重启中
shutdown_requested：橙色：关闭请求中
shutdown：灰色：已关闭
error：红色：发生错误


设计契约（AI 开工前必读）

视觉基调
冷峻、工程感、克制。参考 Linear / Vercel Dashboard / Stripe Docs。
明确禁止：蓝紫渐变、霓虹色、玻璃拟态、发光阴影、emoji 图标、
大圆角卡片堆叠、三栏并列的"我们的优势"式排版。

色彩
主色仅用于强调，单屏占比不超过 5%
中性色阶：墨黑 → 石板灰 → 白，共 7 级，全站只用这一套
语义色（成功/警告/危险）各一个固定值，禁止自定义新色

排版
字号：
行高：
字重只用：

形状与层次
圆角：3px（控件）/ 6px（面板），全站两档
层次靠 1px 边框和背景色差表达，不靠阴影

交互
所有 hover 150ms ease-out
所有可点元素必须有 focus-visible 样式

禁止蓝紫渐变、发光阴影
docs/ 官网介绍程序的组件


### 颜色-Color
主色、背景色、强调色
浅色背景，白色内容区域，主色为清爽的蓝色；
既满足WCAG，又敢于采用单一色相的配色
- 对比度：
### 字体-Font
无衬线
几何字体

- 层次分明、有韵律、保证可读性

### 图标-Icon

### 布局-排版-Layout
单栏、双栏、卡片式、网格
- 间距设计：靠留白与节奏搭结构，而不是拿一排一模一样的卡片再套更多卡片
- 合适间距对相关元素进行分组
### 阴影

### 圆角

### 边框

### 动画-Animatin
### 密度
信息密集与舒展程度
文字层级清晰
### 禁用
禁止使用渐变、玻璃拟态

## UI设计思维
面向功能设计：核心是用处
## UI框架
- [ ] 2026-11-29：[AgnosticUI](https://www.agnosticui.com/)
[HeroUI - Never start from scratch again](https://heroui.com/)
[Arco Design - 企业级产品的完整设计和开发解决方案](https://arco.design/)
[BoardUI - React Design System for Dashboards](https://www.boardui.com/)：有不错的AI交互的组件
[BoardUI — 面向仪表盘的 React 设计系统](https://www.boardui.com/zh-hans)
[Fluid Functionalism](https://www.fluidfunctionalism.com/)
[daisyUI - Tailwind CSS Component Library](https://daisyui.com/)
[Chakra UI - A simple, modular and accessible component library that gives you the building blocks you need to build your React applications. - Chakra UI](https://v2.chakra-ui.com/)
[Welcome - Docs ⋅ Storybook](https://storybook-v3.heroui.com/?path=/docs/welcome--docs)
[Why React-Bootstrap? | React Bootstrap](https://react-bootstrap.github.io/)
[Headless UI - Unstyled, fully accessible UI components](https://headlessui.com/)
[Quasar Framework](https://quasar.dev/)
[HeroUI - Never start from scratch again](https://heroui.com/)
[Vexip UI | Make interesting in development](https://www.vexipui.com/zh-CN/)：参考 Tour 组件
[React Rainbow Components](https://react-rainbow.io/#/GettingStarted)
[Mantine UI](https://ui.mantine.dev/)
[Radix UI](https://www.radix-ui.com/)
[beUI Pro — Animated React & React Native Blocks and Templates](https://pro.beui.dev/)
- [ ] 2026-11-29：[Unstyled UI components for accessible design systems · Base UI](https://base-ui.com/)：不好看，过于简洁（至简陋）
- [ ] 2026-11-30：[Reverse UI | Premium Animated UI Components for Modern Apps](https://reverseui.com/#components-section)：比较炫酷的特效
- [ ] 2026-11-30：[Interactive Keyboard | Vengeance UI](https://www.vengenceui.com/)：炫酷的特效
- [ ] 2026-11-30：[Browse Free Vue Components | Vue Bits](https://vue-bits.dev/)：炫酷特效
- [ ] 2026-11-30：[Animate UI - Animated primitives for React](https://animate-ui.com/)：炫酷动画
- [ ] 2026-11-30：[Devsloka UI | Free Animated React Components & Blocks](https://ui.devsloka.in/)
- [ ] 2026-11-30：[SmoothUI - Animated React Components for shadcn/ui | Motion & Tailwind](https://smoothui.dev/)
- [ ] 2026-11-30：[Composition with Base UI (render) | ShadcnStore](https://shadcnstore.com/docs/)
一致的标题大小、权重以及跟踪方式。
段落格式清晰易读，行距也恰到好处。
样式化的列表、块引用、内嵌代码以及链接。
Plain Tailwind 工具集，无需任何插件即可使用。
可以轻松切换明暗两种主题风格。
[A modern React UI component library – coss ui](https://coss.com/ui)
[BuouUI - React & Tailwind CSS Animated UI Components and Templates](https://buouui.com/)
2026-11-30：[Motion Primitives Pro](https://pro.motion-primitives.com/docs)
[Kokonut UI: Open-Source AI Components for React](https://kokonutui.com/)：含AI组件
[Landing page components & templates that you can copy & paste](https://pageui.shipixen.com/)
[BoardUI — 面向仪表盘的 React 设计系统](https://www.boardui.com/zh-hans)：精致的界面
## TODO
- [x] 2026-11-29：Checkbox组件选中后，复选框的边框颜色需要与内部一致（当前为灰色，不协调）
- [x] 2026-11-29：对Button进行多款样式的设计与展示
- [x] 2026-11-29：Rating评分组件，hover至星星上进行放大（放大后需保持点击功能正常）
- [x] 2026-11-29：Switch在未选中时，边框颜色需要与内部一致（当前为深灰色，不协调）
- [ ] 2026-11-29：优化输入框（Input、NumberInput等），默认状态无边框、编辑时内部背景变白有边框，保持整体简洁


## 参考
[github.com](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)：没啥大用，可以参考下demo
2026-11-30：[Shadcn Components - Extra components for Shadcn UI](https://www.shadcnblocks.com/components)：大量样式demo，可参考
[shadcn/ui - The Foundation for your Design System](https://ui.shadcn.com/)
