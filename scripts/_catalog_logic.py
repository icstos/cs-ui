"""组件目录结构契约（纯逻辑，不需要窗口）。

文档站的侧边栏、分类页、路由与搜索索引都从 ``ui.core.catalog`` 长出来，
所以「组件归在哪一组」不是展示细节，而是站点结构的唯一事实源。

这一档守住一条已经踩过的坑：文件选择类组件曾经单列一级 ``upload``，
和「表单」里的各种选择控件被切成两处，读者要找两次。现在它们统一归到
``form``，本测试同时盯住三处会漂移的地方：

* 目录：五个组件都在 ``form``，``upload`` 分类不再存在；
* 站点：路由换成 ``/components/form/...``，分类配色表不多不少；
* 语言：生成物里有 ``nav.form.*``，旧的 ``nav.upload.*`` 已下线。

用法::

    python scripts/_catalog_logic.py
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from docs import site  # noqa: E402
from ui import _registry  # noqa: E402
from ui.core import catalog  # noqa: E402

_fails: list[str] = []
_passed = 0


def check(name: str, got: object, want: object) -> None:
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: got={got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


FILE_KEYS = (
    "file_picker",
    "file_dialog",
    "dir_picker",
    "file_saver",
    "image_picker",
)

# ---------------------------------------------------------------------------
print("\n== 目录：文件选择归表单 ==")
check(
    "upload 分类已下线",
    "upload" in catalog.CATEGORIES,
    False,
)
check(
    "五个组件都在 form",
    [catalog.GROUP_OF[key] for key in FILE_KEYS],
    ["form"] * len(FILE_KEYS),
)
_form_keys = [item.key for item in catalog.group("form").visible]
_first_file = _form_keys.index(FILE_KEYS[0])
check(
    "form 组内顺序连续（Append 不打断原顺序）",
    tuple(_form_keys[_first_file : _first_file + len(FILE_KEYS)]),
    FILE_KEYS,
)
check(
    "每个组件只登记一次",
    sorted(key for key in FILE_KEYS if list(catalog.ENTRIES).count(key) == 1),
    sorted(FILE_KEYS),
)

# ---------------------------------------------------------------------------
print("\n== 站点：路由 / 导航 / 配色 ==")
check(
    "组件页路由跟随 form",
    [catalog.route(key) for key in FILE_KEYS],
    [f"/components/form/{key}" for key in FILE_KEYS],
)
check(
    "旧路由已不存在",
    any(route.startswith("/components/upload/") for route in site.PAGE_BY_ROUTE),
    False,
)
check(
    "新路由都可到达",
    all(f"/components/form/{key}" in site.PAGE_BY_ROUTE for key in FILE_KEYS),
    True,
)
check(
    "分类配色表与目录一一对应",
    set(site.CATEGORY_ROLE) == set(catalog.CATEGORIES),
    True,
)
check(
    "分类数量 = 站点统计",
    len(site.CATEGORIES),
    len(catalog.CATEGORIES),
)

# ---------------------------------------------------------------------------
print("\n== 目录：每个条目都对应真实存在的导出组件 ==")
# 文档站侧边栏 / 路由全部从目录长出来：目录里有、库里没有的组件，页面标题写着
# "Heading"，用户照着 `from ui import Heading` 却直接 ImportError。
missing_exports: list[str] = []
for _key, _item in catalog.ENTRIES.items():
    _module = importlib.import_module(_item.module)
    _declared = getattr(_module, "__all__", None)
    if not hasattr(_module, _item.attr) or (
        _declared is not None and _item.attr not in _declared
    ):
        missing_exports.append(f"{_key} -> {_item.attr}")
check("目录条目都在实现模块里且被 __all__ 声明", missing_exports, [])
check(
    "目录条目都在 ui 的导出注册表里（from ui import X 可用）",
    sorted(
        item.attr
        for item in catalog.ENTRIES.values()
        if item.attr not in _registry.COMPONENT_MODULES
    ),
    [],
)
check("Heading 已登记为 ui 导出", _registry.COMPONENT_MODULES.get("Heading"), "ui.display")

# ---------------------------------------------------------------------------
print("\n== 语言：生成物与分类同步 ==")
messages = json.loads(
    (ROOT / "docs" / "i18n" / "site" / "zh_CN.json").read_text(encoding="utf-8")
)
check("表单导航标题仍在", messages.get("nav.form.title"), "表单")
check(
    "表单摘要提到文件",
    "文件" in messages.get("nav.form.desc", ""),
    True,
)
check(
    "旧 upload 导航已清理",
    any(key.startswith("nav.upload.") for key in messages),
    False,
)

print(
    f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
    f"  (passed={_passed})"
)
if _fails:
    for line in _fails:
        print("  -", line)
    sys.exit(1)
