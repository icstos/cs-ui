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

## UI 特性与方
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
字号阶梯：12 / 13 / 14 / 16 / 20 / 28 / 40，只允许取这 7 个值
行高：正文 1.6，标题 1.2
字重只用：常规的400、中等的500、强调的600

形状与层次
圆角：3px（控件）/ 6px（面板），全站两档
层次靠 1px 边框和背景色差表达，不靠阴影

交互
所有 hover 150ms ease-out
所有可点元素必须有 focus-visible 样式

禁止蓝紫渐变、发光阴影
docs/ 官网介绍程序的组件

### 色彩
主色、背景色、强调色
浅色背景，白色内容区域，主色为清爽的蓝色；
### 字体
无衬线
几何字体

### 布局
单栏、双栏、卡片式、网格

### 组件
圆角
边框
阴影
### 密度
信息密集与舒展程度
文字层级清晰
### 禁用
禁止使用渐变、玻璃拟态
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
- [ ]  声明式范式收敛：把仍用 `@ft.observable` + `.ui()` 的组件（`Input` / `Checkbox` /
      `Switch` / `SelectBox` / `MultiSelect` …）迁到 `@ft.component` + hooks，统一成一套心智模型
- [ ] 补齐数据展示类控件：Statistic / Result / Skeleton / Avatar / Badge
- [ ] 补齐输入类控件：AutoComplete（联想建议）、Dropdown 菜单（多级 + 分组）
- [ ] `PageLayout` 的限宽目前靠 `on_size_change` 运行期写 `width`，在 `@ft.component` 的冻结树里
      只能静态化。改成 `Container(max_width=...)` + `alignment` 把限宽交给渲染层
      （`docs.kit.bounded` 已是这个写法），顺带去掉 8px 量化那条重绘路径
- [ ] 验证脚本收敛为 `tests/`：`_*_logic.py` 仍是"文件名即注册表"的临时约定，
      `check_all.py` 靠目录扫描而不是测试框架
- [ ] 组件清单与 API 文档自动生成（现在 `ui-mcp` 已能看到全部签名，README 不必再手抄）


## 参考
[github.com](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)：没啥大用，可以参考下demo
2026-11-30：[Shadcn Components - Extra components for Shadcn UI](https://www.shadcnblocks.com/components)：大量样式demo，可参考
[shadcn/ui - The Foundation for your Design System](https://ui.shadcn.com/)
