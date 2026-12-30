# 动效规范（Motion Guidelines）

本规范约束 cs-ui 全部隐式动画的**时长、缓动与编排**，把散落在组件里的
`ft.Animation(160, ...)`、`120` / `140` / `200` / `420` 收敛成两层令牌：
`ui.core.tokens.DURATION`（时长刻度）+ `ui.core.motion`（缓动刻度与编排表）。
可执行契约在 `scripts/_motion_logic.py`，随 `python scripts/check_all.py --stage logic` 一起跑。

设计对标 **Material Design 3 Motion** 与 **Vercel Geist**（hover 150ms ease-out）。

## 1. 时长刻度（`ui.core.tokens.DURATION`）

| 档位 | 毫秒 | 依据 | 典型用途 |
|---|---|---|---|
| `instant` | 0 | 逻辑关闭 / 减弱动效 | 瞬切（`Carousel(animate=False)`）、`set_reduced_motion(True)` |
| `fast` | **150** | Geist hover 150ms；M3 `short3` (150ms) | 状态反馈：悬停 / 按下 / 焦点 / 选中 / 开关 / 图标旋转 |
| `normal` | **200** | M3 `short4` (200ms) | 进场 / 展开 / 位移 |
| `slow` | **320** | 介于 M3 `medium2` (300) 与 `medium3` (350) | 大面积移动：轮播整页切换 |

> 只定义"多长"，"配哪条曲线、用在哪"由编排表决定。不要在组件里写裸数字。

## 2. 缓动刻度（`ui.core.motion.EASING`）

Flet 的隐式动画只接受 `ft.AnimationCurve` 枚举（不能写 cubic-bezier），下表给出每个
枚举背后的曲线及与规范的对应关系：

| 令牌 | Flet 枚举 | 曲线语义 | 规范对应 | 用在哪 |
|---|---|---|---|---|
| `emphasized` | `EASE_IN_OUT_CUBIC_EMPHASIZED` | 起步稳、中段快、收尾更稳 | M3 Emphasized | 屏内大范围位移（标签指示条、程序化滚动） |
| `ease_out` | `EASE_OUT` | cubic-bezier(0, 0, 0.58, 1) | Geist ease-out；M3 Emphasized Decelerate 最近近似 | 状态反馈与所有进场 |
| `ease_in` | `EASE_IN` | cubic-bezier(0.42, 0, 1, 1) | M3 Accelerate 方向 | 只给退场 |
| `standard` | `FAST_OUT_SLOWIN` | cubic-bezier(0.4, 0, 0.2, 1) | M3 Standard（Flutter `fastOutSlowIn`） | 整页 / 大块内容滑动 |
| `linear` | `LINEAR` | 匀速 | — | 进度、减弱动效的占位曲线 |

产品界面**只用这五条**，不引入 bounce / elastic：桌面端高频反馈要"跟手"，
弹性曲线会显得玩具化，也和 M3 的克制基调不符。

> **边界**：`NumberAnimation`（数值滚动）属于**数据呈现**而非交互过渡——
> 时长由调用方按指标刷新频率给定（默认 1000ms），缓动是 Python 逐帧的粗粒度
> 函数表（`ease-out` / `linear` / `ease-in-out`），刻意不并入上表的 UI 编排；
> 改它不改交互节奏，改交互节奏也不该把它压到 300ms 以内。

## 3. 编排表（`ui.core.motion.MOTION`）

| 角色 | 时长 | 缓动 | 模式 | 用在哪 | 不要用在哪 |
|---|---|---|---|---|---|
| `state` | `fast` 150ms | `ease_out` | 状态层过渡 | 悬停 / 按下 / 焦点 / 选中 / 开关拨动 / 图标旋转——同一元素的可逆微反馈 | 大面积进出场（用 `enter` / `exit`） |
| `enter` | `normal` 200ms | `ease_out` | 淡入 + 位移 | 提示条、通知、气泡、浮层、卡片进场；`opacity` 与 `offset` 共用同一个 Animation | 退场（用 `exit`） |
| `exit` | `fast` 150ms | `ease_in` | 淡出 + 位移 | 浮层、提示、通知退场；比进场快一档并加速离开 | 进场（加速曲线会让"出现"显得迟疑） |
| `expand` | `normal` 200ms | `ease_out` | 容器展开 | 折叠面板展开 / 收起、尺寸变化（`ft.AnimationStyle`） | 悬停反馈 |
| `move` | `normal` 200ms | `emphasized` | 共享轴位移 | 标签定位、指示条滑动、程序化滚动 | 小图标状态变化（用 `state`） |
| `slide` | `slow` 320ms | `standard` | 整页切换 | 轮播整页切换等大面积内容移动 | 小控件；会显得拖沓 |

## 4. 编排规则

1. **按角色取，不写裸值**：`animate*` / `animation_style` 字段一律经
   `animate("state")` / `animate_style("expand")`；只收时长的字段
   （`scroll_to`、`ButtonStyle.animation_duration`、`AnimatedSwitcher`）走
   `duration_of(role)`；只收曲线的字段走 `curve_of(role)`。
2. **成对属性共用一个角色**：`opacity` 与 `offset` 用同一个 `ft.Animation` 对象
   （`enter_anim = animate("enter")`），否则淡入与位移会错位。
3. **退场更快**：`exit`（150ms ease-in）严格快于 `enter`（200ms ease-out）。
4. **构建期求值**：组件里调用 `animate(...)` 而不是缓存模块级 `ft.Animation` 常量，
   这样 `set_reduced_motion(True)` 才能在运行时把时长归零。
5. **只动可合成属性**：`opacity` / `offset` / `scale` / `rotate` / `position` / 颜色由
   Flutter 端插值，不逐帧回传 Python；不让隐式动画驱动布局尺寸（展开交给
   `ft.AnimationStyle`）。
6. **不排队、不阻塞、可打断**：隐式动画从当前值续到新目标；同一交互只编排一条主
   动画，hover 底色与文字色同属 `state`，不额外错峰。
7. **浮层节奏**：挂载后先让出一帧（`FRAME_MS = 16`）再写终值，避免 Flet 合并两次
   赋值导致补间不触发；退场结束后同样多留一帧余量再移除节点。
8. **减弱动效**：`set_reduced_motion(True)` 后 `animate()` / `animate_style()` 返回
   0ms 共享实例、`duration_of()` 返回 0；默认关闭，不改变既有行为。

## 5. 组件映射（实现对照）

| 组件 / 模块 | 字段 | 角色 |
|---|---|---|
| `Button`（`ui.input.button`） | `ButtonStyle.animation_duration` | `duration_of("state")` |
| `Switch` | 轨道 `animate`、滑块 `animate_position` | `animate("state")` |
| `Rating` | 星标悬停 `animate_scale` | `animate("state")` |
| `Menu` | 行 `animate`、展开箭头 `animate_rotation` | `animate("state")` |
| `MenuBar` | 顶栏 / 下拉项 `animation_duration` | `duration_of("state")` |
| `AdvancedTabs` | 标签与分隔线 `animate_position` | `animate("move")` |
| `AdvancedTabs` | 标签面底色 / 边框 `animate` | `animate("state")` |
| `Expander`（`ui.layout.expander`） | `ExpansionTile.animation_style` | `animate_style("expand")` |
| `Carousel` | 页偏移 `animate_offset` | `animate("slide", duration=...)`，默认 `DURATION["slow"]` |
| `Carousel` | 箭头 `animate_opacity` | `animate("state")` |
| `Code` / `CodeView`（`ui.input.code`） | 复制图标 `AnimatedSwitcher` | `duration_of/curve_of("enter"/"exit")` |
| `Code` / `CodeView` | 工具按钮 `animate`、语言菜单 `popup_animation_style` | `animate("state")`、`animate_style("enter")` |
| `Message` / `Notification`（`ui.feedback._overlay`） | 进场 / 退场 `animate_opacity` + `animate_offset` | 共用 `animate("enter")` / `animate("exit")`，延时用 `duration_of("exit") + FRAME_MS` |
| `Tour` | 进度点 `animate_size`、卡片 `animate_opacity` | `animate("state")`、`animate("enter")` |
| `Composer` / `Tasks` / `Tool` | 卡片 `animate` | `animate("state")` |
| `ChatContainer` | 「回到最新」`animate_opacity`、`scroll_to` | `animate("state")`；`duration_of/curve_of("move")` |
| 文档站 `docs.kit.hover_card`、`icon_browser` 图标格 | `animate` | `animate("state")` |

## 6. 三端体验约定

- **用户**：悬停 / 按下固定在 150ms ease-out，反馈跟手且全站一致；进场"漫进来"、
  退场干脆；没有炫技式弹跳；开启减弱动效后一切瞬切。
- **开发者**：只说意图（`animate("state")`），不记数字；共享实例零分配；
  自定义时长按 `(角色, 毫秒)` 缓存；未知角色静默退回 `state` 不抛异常。
- **AI Agent**：`ui.core.motion.MOTION` / `motion_table()` 给出纯 JSON 可序列化的
  编排表（角色、时长档与毫秒、缓动档与枚举值、模式、用途）；`get_api("MOTION")` /
  `get_api("EASING")` 可查；`scripts/_motion_logic.py` 用 AST 断言组件里没有裸
  `ft.Animation` / `ft.AnimationCurve` 且六个角色都有真实调用，一条命令可复算。

## 7. 修改流程与验证

1. 改时长刻度：只动 `src/ui/core/tokens.py` 的 `DURATION`；同步 `docs/motion-guidelines.md`
   与 `scripts/_motion_logic.py` 的期望表。
2. 改缓动或编排：只动 `src/ui/core/motion.py` 的 `EASING` / `MOTION`；组件无需改动。
3. 新组件需要动画：先在编排表里选角色（优先复用 `state` / `enter` / `exit`）；
   确实需要新角色时，在 `MOTION` 增加一条规格并补齐本文件与测试。
4. 跑回归：`python scripts/_motion_logic.py`、`python scripts/check_all.py --stage fast`、
   `python scripts/check_all.py --stage logic`。
5. 改完 UI-MCP 索引：`ui-mcp build`，让 `api.json` 收录新的 motion 符号。