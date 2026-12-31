# AGENTS.md — cs-ui 仓库协作规则

给第一次进入仓库的 AI Agent 的导航与硬规则；完整介绍看 `README_CN.md` / `README.md`，组件 API 先查 `ui-mcp` 再动代码。

## 仓库地图

- `src/ui`（包名 `ui`）：flet 1.2.3 / Python 3.12+ 组件库。
- `src/ui_mcp`：给 AI Agent 的组件库索引服务（MCP 10 个工具）。
- `docs/`：基于 cs-ui 构建的组件文档站。
- `scripts/`：唯一门禁入口 `scripts/check_all.py` + 自定义逻辑测试 `scripts/_*_logic.py`。

## 三条必须知道的规矩

1. **根视图走 `page.render` + `Router(manage_views=False)`，不要用 `page.render_views`。** 视图栈会盖住 `page.overlay` 与 `page.show_dialog`（零像素且不报错），悬挂面板类组件全部失效。
2. **`ft.View` 不能当普通控件塞进控件树。** 根视图模式下 Flutter 会反复抛 `Bad state: No element`，整页变灰块；`ft.AppBar` 只能挂 `View.appbar`，顶栏用 `Container` + `Row` 自绘。
3. **交互式组件必须构造后调 `.ui()`。** `Input` / `Checkbox` / `Switch` / `SelectBox` / `MultiSelect` 等是 `@ft.observable` 数据对象 + `@ft.component ui()`，漏掉 `.ui()` 只会得到空白且不报错。
4. 补充：`@ft.component` 构建出的树是 frozen 的，禁止 `control.update()`；回调里只改状态（`use_state` / observable 字段）。

## 三种组件范式

1. **静态控件**：`@ft.control` 继承 flet 控件，构造即用（如 `Heading("标题")`）。
2. **有状态组件**：`@ft.observable` 数据对象 + `@ft.component ui()`，使用时必须 `.ui()`（如 `Input`、`MultiSelect`）。
3. **函数组件**：`@ft.component` 函数或直接返回控件的普通函数（如 `Button`、`Table`、`Pagination`、`Tag`），直接当控件用，不需要 `.ui()`。

判断某个组件属于哪种范式，查 `ui-mcp` 的 `list_components(kind=...)` / `get_api("<Name>")`。

## 四件套分层

复杂组件尽量保持四件套：

- `*_logic.py`：纯逻辑（可直接 import 复算，对应 `scripts/_<name>_logic.py`）。
- 状态机组件 `<name>.py`：`@ft.component` 或 `@ft.observable` + `ui()`。
- `_<name>_view.py`：渲染视图。
- `_<name>_spec.py`：文档 SPEC（数据类只从 `ui.core.spec` 取）。

其余分层：

- **底座 `ui.core`**：`tokens`、`palette` / `color`、`typography`、`motion`、`responsive`、`i18n`、`theme`、`format`、`a11y`、`session`、`spec`、`doc`、`_flet_compat`。
- **门面 / 注册**：`_lazy.py`（子包惰性导出）、`_registry.py`（自动生成）、`__init__.pyi`（类型桩，自动生成）。
- **索引服务**：`ui_mcp/introspect.py`（构建期内省）→ `build.py`（写 `data/*.json`）→ `store.py` / `docs.py` / `examples.py`（查询期只读 JSON）→ `server.py`（FastMCP 工具）。
- **文档 / 门禁**：`docs/`、`scripts/`，`scripts/check_all.py` 是唯一门禁入口。

## 依赖方向与禁止事项

依赖方向（硬约束）：

- 组件层 → 底座层单向；组件之间不得互相 import 视图或私有模块，共享能力下沉 `ui.core`。
- 底座内部：`color → palette → tokens → theme → 组件`；`a11y` / `focus` 不得反向 import 组件。
- 文档数据模型在 `ui.core.spec`（轻量），渲染器在 `ui.core.doc`；组件模块只从 `ui.core.spec` 取 SPEC 数据类。
- `ui-mcp` 构建期允许 import `ui`；查询期只读 JSON，不得 import `ui`。

禁止事项：

- 裸色值 / 裸字号 / 裸圆角 / 裸动效参数；一律走 `ui.core.tokens`、`typography.text_style`、`motion.animate`。
- 在 `ui.core._flet_compat` 之外访问 flet 私有成员；该模块内必须带能力探测 + 失败降级 + 日志。
- 手改 `src/ui/_registry.py`、`src/ui/__init__.pyi` 等生成物（用脚本重新生成）。
- 从其它组件的私有模块 import（`_*_view.py`、`_*_spec.py`、`*_logic.py` 跨组件复用等）。
- 手改 `ui_mcp/data/*.json` 或文档里的统计数字（用 build / `doc_stats.py` 生成或回填）。
- 跳过失败门禁、修改门禁让它变绿、留「先这样以后再修」的 TODO。

代码要求：所有函数（含私有与嵌套）写完整类型注解；新增公开函数写 docstring（首句摘要 + Args/Returns）；新增参数必须带默认值，不破坏现有公开 API 与导出路径。

## 门禁命令清单（与 `scripts/check_all.py` 逐项一致）

| 命令 | 实际执行内容 |
|---|---|
| `python scripts/check_all.py --stage fast` | ruff（`--select F401,F811,F821,F841 --no-cache`，查 `src/scripts/docs/examples`）+ `audit_consistency.py --check` + `audit_a11y.py --check` |
| `python scripts/check_all.py --stage logic` | 自动发现并运行全部 `scripts/_*_logic.py` 纯逻辑测试 |
| `python scripts/check_all.py --stage docs` | fast 档 + `_doc_check.py` + `doc_stats.py --check` + `gen_ui_registry.py --check` + `build_docs_i18n.py --check` |
| `python scripts/check_all.py` / `--stage all` | 除 visual 外全部档位（fast + logic + docs） |
| `python scripts/check_all.py --stage visual` | `_visual_check.py` 真机截图 + 灰块检测（需要桌面窗口，不进默认 all） |

常用单独命令：

- `python -m ui_mcp.cli build` 重建 API / 示例 / 文档索引；`python -m ui_mcp.cli check` 检查索引新鲜度。
- `python scripts/gen_ui_registry.py` 重新生成导出注册表；`--check` 只校验。
- `python scripts/doc_stats.py` 回填 README / guidelines 的数字锚点；`--check` 只校验。
- `python scripts/_doc_check.py` 校验组件 SPEC / 示例 / API（示例会真跑一遍）。
- `python scripts/check_all.py -k <关键字>` 只跑名字匹配的检查项；`--verbose` 打印完整失败输出。

改完必须运行并贴出结果：至少 `--stage fast` 与 `--stage docs`（或默认 `python scripts/check_all.py`）；索引/文档类改动额外 `python -m ui_mcp.cli build && python -m ui_mcp.cli check`。

## 改动定位指南

- **改组件**：`src/ui/<input|layout|display|feedback|navigation|chart|ai>/<组件>.py`；复杂组件按四件套拆分。新增组件先登记 `src/ui/core/catalog.py`，再补 `src/ui_mcp/aliases.py` 的中文别名/近义词，然后 `gen_ui_registry.py`、`ui-mcp build`、`_doc_check.py`。
- **改底座 / 令牌 / 主题 / 响应式**：`src/ui/core/` 对应模块（`tokens.py` / `palette.py` / `typography.py` / `motion.py` / `responsive.py` / `theme.py` / `i18n.py` / `a11y.py` 等），同步补对应 `scripts/_*_logic.py`；flet 私有兼容只放 `src/ui/core/_flet_compat.py`。
- **改启动 / 路由**：`src/ui/app.py`；`auto_routing` 的相对目录以 `base_dir`（默认入口脚本所在目录，不是 cwd）解析；测试在 `scripts/_app_logic.py`。
- **改索引服务**：`ui_mcp/introspect.py` → `build.py` → `store.py` / `docs.py` / `examples.py` → `server.py` / `cli.py`；改完 `python -m ui_mcp.cli build && python -m ui_mcp.cli check` 并跑 `scripts/_ui_mcp_logic.py`。
- **改文档站**：`docs/`（`site.py` 路由 / 导航 / 统计，`pages.py`、`home.py` 页面，`i18n/site/*.json` 三语文案，`main.py` 启动）；组件页正文来自组件 SPEC，不要在 `docs/` 里硬编码；验证 `_doc_check.py` 与 `build_docs_i18n.py --check`。
- **改 README / 文档数字**：用 `<!-- STAT:name -->…<!-- /STAT -->` 锚点，由 `scripts/doc_stats.py` 从 `catalog.COMPONENT_TOTAL` 与 `api.json` / `examples.json` 元数据回填，不要手写数字。
- **改注册表 / 类型桩**：不要手改，改 `src/ui/_lazy.py` 或组件导出后用 `gen_ui_registry.py` 重新生成。

## 提交前自检清单

- [ ] 三条规矩、三种范式与依赖方向未被破坏（无跨组件私有 import、无裸值、无越界 flet 私有访问）。
- [ ] 新增 / 修改的函数有完整类型注解与 docstring；新增参数有默认值，旧调用不破。
- [ ] 新增 / 删除组件：已更新 `catalog.py`、`aliases.py`，重新生成 `_registry.py` 与 `__init__.pyi`，并重建 ui-mcp 索引。
- [ ] 涉及组件文档 / 示例 / 三语文案：SPEC 完整、语言包同步、`_doc_check.py` 通过。
- [ ] 涉及数字描述：使用 STAT 锚点，`doc_stats.py --check` 通过。
- [ ] 涉及索引服务：`ui-mcp build` 后 `ui-mcp check` 新鲜度通过，查询期未引入 `import ui`。
- [ ] 已运行并贴出 `python scripts/check_all.py --stage fast` 与 `python scripts/check_all.py`（或说明只跑的相关档位）。
- [ ] 未跳过失败门禁、未修改门禁凑绿、无 TODO 兜底。
- [ ] 最终输出：改了什么文件、为什么、验证命令与结果、剩余风险；回复语言用简体中文。
