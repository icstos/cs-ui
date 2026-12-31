# 性能工程（Performance）

本规范约束 cs-ui 的**冷启动、组件构建、热路径**三条性能曲线，并给出可复算的测量方法。
目标不是"感觉快"，而是：每一次重绘只付必要的钱，且**快与慢产出同一棵控件树**。
实现以 `ui.core.fastpath` + `ui.core._flet_compat` 为事实源，`scripts/bench.py` 计时、
`scripts/_fastpath_logic.py` 守不变量。

## 1. 结论（本机实测）

环境：Windows / CPython 3.12.10 / flet 1.2.2。命令：`python scripts/bench.py --json …`。

### 1.1 组件构建（无页面渲染器，median of 9）

| 用例 | 优化前 | 优化后 | 变化 |
|---|---:|---:|---:|
| `menu` 60 顶层 / 240 项 / 10 分组 | 12.88 ms | 3.80 ms | **−70%** |
| `tree` 60 顶层（折叠） | 7.59 ms | 2.41 ms | **−68%** |
| `tree` 60×4（全展开） | 21.90 ms | 6.41 ms | **−71%** |
| `tree` 60×4（全展开 + 勾选框） | 33.31 ms | 8.11 ms | **−76%** |
| `table` 200×6（分页 10 行） | 2.16 ms | 1.06 ms | **−51%** |
| `descriptions` 24 字段 | 2.83 ms | 0.57 ms | **−80%** |
| `pagination` 1286 项 | 1.65 ms | 0.73 ms | **−56%** |
| `calendar` 月视图 | 4.39 ms | 1.12 ms | **−75%** |
| `heatmap` 365 天 | 9.81 ms | 2.15 ms | **−78%** |

### 1.2 冷启动（子进程 import，median of 5）

| 用例 | 优化前 | 优化后 | 变化 |
|---|---:|---:|---:|
| `import flet`（参照线） | 52.5 ms | 51.3 ms | — |
| `import ui` | 55.2 ms | 53.8 ms | — |
| `import ui.navigation.menu` | 189.6 ms | 102.9 ms | **−46%** |
| `import ui.input.button` | 184.7 ms | 128.4 ms | **−30%** |
| `import ui.display.descriptions` | 194.1 ms | 123.6 ms | **−36%** |
| `import ui.layout.table` | 214.3 ms | 164.9 ms | **−23%** |
| `from ui.chart import BarChart` | 263.5 ms | 203.1 ms | **−23%** |

### 1.3 热路径函数（micro）

`menu.find_path` / `visible_rows` / `prune_expanded` / `norm_selected`、
`styles.outline_input` / `menu_surface`（缓存命中）均在 0.00–0.07 ms 量级，**未退化**
（差值小于 `bench.py` 的绝对下限 0.5 ms，视为噪声）。

### 1.4 单控件构造（微基准，关闭 GC，median of 20000）

| 构造 | 优化前 | 优化后 | 提速 |
|---|---:|---:|---:|
| `ft.Container(width=8, height=8, border_radius=3)` | 9.8 µs | 1.2 µs | **~8×** |
| `ft.Row(spacing=4, tight=True, controls=[])` | 8.4 µs | 1.2 µs | **~7×** |
| `ft.Text("hi", size=14, expand=True)` | 9.0 µs | 1.1 µs | **~8×** |

## 2. 瓶颈定位（为什么是这三处）

### 2.1 构建期：`Prop.__set__` 吃掉了 40%–60%

flet 1.2 的控件是 `@dataclass` + `Prop` 描述符（`flet/controls/value_types.py`）。
`ft.Container()` 的 dataclass `__init__` 会把**全部 74 个字段**逐个赋值 —— 其中 70 个
是默认值，但每个都要过一次 `Prop.__set__`（读 `_values` 字典、与默认值比较、判断冻结），
再加 `__post_init__` 里的 `ControlId.next()`（带锁）、`init()`、`_dirty.clear()`。

`cProfile` 下的 Tree（300 行 + 勾选框）单次渲染：`Prop.__set__` 85,083 次调用、
占 0.451 s 剖析时间的 38%（tottime 第一），而框架自己的 `_row_control` 只占 6%。
**优化框架代码的边际收益很低，钱花在"给默认值赋值"上。**

### 2.2 冷启动：三条"顺手"的导入链

`python -X importtime` 拆 `import ui.navigation.menu`（优化前 186 ms）：

| 来源 | 代价 | 原因 |
|---|---:|---|
| `ui.core.session` → `flet.controls.base_page` 等 | ~45 ms | 模块级类型别名 `_PageRef = weakref.ref[ft.Page] \| …` 在导入期**求值** `ft.Page`；flet 的 `ft.Page` 是懒属性，一求值就拉起 `base_page` + `view` + `device_info` + `keyboard_key` |
| `ui.core.doc`（77 个组件模块在顶层 `from ui.core.doc import Spec…`） | ~71 ms（含 tokens / responsive / 自身 18 ms 编译） | 组件只需要**数据类** `Spec`，却顺带加载了整台**文档渲染器**（tokens + typography + fonts + responsive） |
| `ui.core.tokens` 导入期解算语义色表 | ~7 ms | 五角色 × 两模式 × 三档 = 30 次 OKLCH 对比度解算 + 16 个 `AccentTone`，只为 `SPACE` / `RADIUS` 的模块也要付 |

### 2.3 热路径：已经是"按行/按格"的粒度

Tree / Menu 的悬停状态挂在**行组件**上（`_tree_row` / `_row_view`），划过一行只重绘那一行；
面板类组件闭合态不构建面板（`_perf_logic.py` 守）。这两条是结构契约，保持不动。

## 3. 优化清单

### 3.1 控件构造快路径 —— `ui.core.fastpath`

**做法**：`object.__new__` 跳过 dataclass `__init__`，只把**非默认值**的字段直接写进
`_values`（与 `Prop.__set__` 的稀疏存储完全同构），补上 `_i` / `_c` / `_internals` 并调用
`init()`。等价性不是"相信"，而是**每次可验证**：

1. **准入名单** `fastpath.ELIGIBLE`：只对无副作用的叶子 / 布局控件（`Container` / `Row` /
   `Column` / `Text` / `Icon` / `Semantics` / `GestureDetector` / `Stack` / `ListView` /
   `Divider` / `VerticalDivider`）与值对象（`Padding` / `BorderRadius` / `TextStyle` / `Animation` /
   `AnimationStyle` / `BoxShadow`）生效；`Page` / `View` / 子类（`ui.Container` 等）一律
   走正常构造。
2. **探测** `_flet_compat.fast_build_supported()`：导入时确认 `_prop_defaults` /
   `_structural_fields` / `ControlId.next` / `BaseControl.init` 都还在。
3. **首次自检**：每个类**第一次**被调用时，用**本次真实入参**把快 / 慢两种构造各做一遍，
   逐字段比对实例字典（去掉自增 `_i`）；不一致就永久回退正常构造，并在
   `explain()["rejected"]` 里留下原因。一个类一辈子只验一次。
4. **未知字段 / 缺必填字段**：直接退回 `cls(**fields)`，让 dataclass 抛它自己的
   `TypeError` —— 报错信息与正常构造一字不差。
5. **私有访问收口**：`_values` / `_dirty` / `_i` / `_internals` / `_c` 的读写全部在
   `ui.core._flet_compat`（`ControlBuildPlan` / `plan_fast_build` / `build_from_plan` /
   `control_state` …）；`fastpath` 只做策略。AST 门禁（`_flet_compat_logic.py`）保证
   其他生产文件不碰 flet 私有实现。

**用法**（与 `ft.X(...)` 同参同义，只是多写一个类名）：

```python
from ui.core.fastpath import fast_control

row = fast_control(ft.Container, height=32, padding=_row_padding(indent), content=...)
label = fast_control(ft.Text, value=item.text, size=14, no_wrap=True, expand=True)
```

**已接入**（逐行 / 逐格造控件的渲染函数）：`display/tree.py`、`navigation/menu.py`、
`display/heatmap.py`、`display/calendar.py`、`display/descriptions.py`、
`navigation/pagination.py`、`display/log_container.py`（顺带把每行 new 的
`ft.TextStyle(height=1.6)` 提成模块级常量：200 行 3.38 → 1.34 ms）。
其余组件渲染量小，按需接入即可（见 §6.2）。

**可查可复算**：`fastpath.explain()` 返回纯 JSON 快照 —— `enabled` / `reason` /
`eligible` / `verified` / `rejected` / `calls{fast,slow}`。

### 3.2 导入链：三处"导入期不做无用功"

| 改动 | 位置 | 效果 |
|---|---|---|
| 类型别名 `_PageRef` 移进 `if TYPE_CHECKING:`（注解不参与运行时求值） | `core/session.py` | `ui.core.session` 自身 44.7 ms → **1.5 ms**；不再拉起 `flet.controls.base_page`（每个组件模块省 ~45 ms） |
| 把**数据模型**（`Spec` / `Example` / `Note` / `Api` / `api_rows` / `run`）拆到 `ui.core.spec`；`ui.core.doc` 只做渲染器并 re-export；77 个组件模块改从 `ui.core.spec` 导入 | 新增 `core/spec.py` | 组件冷启动不再付文档渲染器（tokens / typography / responsive / 18 ms 编译）；`from ui.core.doc import Spec` 仍可用 |
| `SEMANTIC` / `SEMANTIC_ON` / `SEMANTIC_TEXT` / `THEME_COLORS` 改为模块级 `__getattr__` 惰性解算并缓存 | `core/tokens.py` | `ui.core.tokens` 自身 13.5 ms → **8.1 ms**；不访问语义色的模块不付这 7 ms |

> 惰性表是 PEP 562 模块属性：`from ui.core.tokens import SEMANTIC` 仍然可用；`ui-mcp`
> 的索引改为 `getattr(mod, name)` 取常量，惰性常量照常进 `api.json`。

### 3.3 算法级：整列只算一次日期偏移

`heatmap._cell_control` 原先每格 `self._origin + timedelta(days=col*7+row)` —— 371 格
371 个 `timedelta`。现在 `_col_origin(col)` 每列算一次，行内只加模块级 `_ROW_OFFSETS[row]`
（7 个常量）。

## 4. 不变量与门禁

| 门禁 | 守住什么 |
|---|---|
| `scripts/_fastpath_logic.py` | ① 快 / 慢构造的 `_values`、`_internals`、**序列化载荷**逐字段相等；② 未知字段 / 缺必填字段抛 `TypeError`、子类与非准入类回退、`controls` 每次新列表、`__hash__` 已补回；③ `explain()` 快照字段与计数、`reset()` 后重新自检；④ Tree / Menu / Heatmap / Calendar 渲染**确实走快路径**（`slow` 不涨）；⑤ 子进程导入纯净度（session 不拉 `base_page`、tokens 不解算语义表、spec 不拉 `doc`） |
| `scripts/_perf_logic.py` | 样式值对象缓存、面板闭合不构建、Tree 行不外包手势层 |
| `scripts/bench.py --baseline …` | 三条曲线超阈值（+25% 且 ≥0.5 ms）即退出码 1 |
| `scripts/check_all.py --stage fast/logic/docs` | 静态门禁、令牌 / 语义审计、文档规格、注册表、站点三语 |

复算命令：

```bash
python scripts/bench.py                                   # 三条曲线（人读）
python scripts/bench.py --sections render --json out.json # 存档 / 作基线
python scripts/bench.py --baseline scripts/bench_baseline.json
python scripts/_fastpath_logic.py                         # 快路径契约 + 导入纯净度
python scripts/check_all.py                               # 全部门禁（不含真机截图）
```

## 5. 面向三类读者的约定

### 5.1 用户（效果与文案密度）

- **零可见变化**：快路径构造出的控件与 `ft.X(...)` 的序列化载荷逐字段相等（`_i` 除外），
  Flutter 收到的消息一模一样 —— 布局、颜色、文案、密度、动效都不变。改动不新增 / 删除任何
  文案，也不改任何尺寸令牌（`docs/sizing-guidelines.md` 不变）。
- **体感来自"少付钱"**：一屏 300 行的树从 33 ms 降到 7 ms、365 格热力图从 10 ms 降到 2 ms ——
  展开 / 切页 / 悬停后重新排帧不再掉帧；悬停仍只重绘一行（行级组件），不会牵动整棵树。
- 视觉回归仍以 `python scripts/_visual_check.py`（真机截图 + 灰块检测）为准。

### 5.2 开发者（可读、可测）

- `fast_control(ft.Container, …)` 与 `ft.Container(…)` **同参同义**，读代码时把它当
  "同一件事的快写法"即可；不写裸私有字段，不记 flet 内部结构。
- 只收**关键字参数**（`cls` 之后的位置参数会被拒绝）—— 与 flet 的 `Icon(ft.Icons.ADD)`
  这类位置写法不同，迁移时改成 `icon=ft.Icons.ADD`。
- 新组件接入三步：① `from ui.core.fastpath import fast_control`；② 把逐行 / 逐格渲染里的
  `ft.Container/Row/Column/Text/Icon` 换成 `fast_control(ft.X, …)`（位置参数改关键字）；
  ③ 跑 `python scripts/bench.py --sections render` 与 `python scripts/_fastpath_logic.py`。
- 不在准入名单里的类 / 子类 / 带副作用的类**自动回退**，不需要自己判断能不能用。
- 需要新准入一个类：先确认它没有自定义 `__post_init__`、没有页面级副作用，加进
  `fastpath.ELIGIBLE` 并补一条 `_fastpath_logic.py` 断言；自检不过会自动拒绝（不会静默出错）。

### 5.3 AI 智能体（可查、可复算）

- 查能力：`ui.core.fastpath.explain()` → `{"enabled", "reason", "eligible", "verified",
  "rejected", "calls"}`；`probe()` 是纯探测，`reset()` 清空计数（测试用）。
- 查契约：`scripts/_fastpath_logic.py` 的 44 条断言即"快路径 = 正常构造"的可执行规格；
  `scripts/bench_baseline.json` 是优化后的基线快照，`bench.py --baseline` 直接比对。
- 查索引：`python -m ui_mcp build` 后 `api.json` 收录 `fast_control` / `fast_value` /
  `ELIGIBLE` 与惰性常量（`SEMANTIC` 等），`get_api("fast_control")` 可查签名与文档。
- 改了 `src/ui/**` 或 `examples/**` 记得重建索引（`_ui_mcp_logic.py` 会检查新鲜度）。

## 6. 边界与后续

### 6.1 不做的事

- **不 monkey-patch flet**：不替换 `ft.Container.__init__`，快路径只在调用点显式使用。
- **不给子类加速**：`ui.Container` 等 `@ft.control` 子类有自己的默认值表，走正常构造；
  它们的渲染量在文档 / 示例里，不在热路径上。
- **不缓存控件树**：已挂载的控件在 flet 里是冻结的，复用控件实例会破坏父子关系；热路径靠
  "缩小重绘粒度 + 降低单个控件成本"，不靠跨帧复用。

### 6.2 下一步（按收益排序）

1. 其余逐项列表型组件接入快路径：`input/transfer.py`、`input/cascader.py`、
   `input/select_box.py` 的选项列。
2. `ui.core.i18n` 自身 8 ms：内置三语表的 `flatten` 可延迟到首次 `t()`。
3. `ui.layout.table` 的导入链（经 `ui.navigation.pagination` → 三个输入控件）——
   可考虑把分页器的"跳页框 / 条数下拉"做成惰性导入。
