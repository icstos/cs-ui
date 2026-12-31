"""ui-mcp 服务启动时的索引自举测试（不启动 MCP 服务，独立子进程）。

仓库用 ``.gitignore`` 忽略 ``data/api.json`` / ``data/examples.json`` /
``data/docs.json`` 三份生成索引（全部由 ``build()`` 重建），所以新克隆的工作区
首次启动服务时索引必然缺失；升级 ui / flet 后索引也会过期。``ui_mcp.server``
在模块加载时检查 ``api_store.meta`` 与 ``staleness()``：

1. **缺失 → 自动构建**：把数据目录指向空临时目录，import server 后三份索引
   全部生成、stderr 只有一行提示、``_INDEX_ERROR`` / ``_INDEX_WARNING`` 为空；
2. **过期 → 自动重建**：mtime 早于源码（staleness 不通过）也会触发重建；
3. **单份缺失 → 自动重建**：api.json 正常但 docs.json / examples.json 被删，
   staleness 仍判过期并补齐三份；
4. **缺失且构建失败 → 可读错误提示**：不抛异常，stderr / instructions / 各工具
   都回退为包含原因与修复命令的可读文案；
5. **过期但构建失败 → 保留旧索引**：不阻断服务，仅在 stderr 与 instructions 里
   提示旧索引继续可用。

用法::

    python scripts/_ui_mcp_bootstrap_logic.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_passed = 0
_fails: list[str] = []


def check(name: str, got: object, want: object) -> None:
    """记录一条断言结果。"""
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: got={got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def run_child(code: str, tmp: Path) -> tuple[list[str], list[str]]:
    """在独立进程里执行一段启动脚本，返回 ``(stdout 行, 含 ui-mcp 的 stderr 行)``。"""
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "src"),
        "PYTHONIOENCODING": "utf-8",
    }
    proc = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code), str(tmp)],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"子进程退出码 {proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    stdout = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    stderr = [
        line for line in proc.stderr.splitlines() if line.startswith("ui-mcp:")
    ]
    return stdout, stderr


_PATCH_HEADER = """
import sys
from pathlib import Path
import ui_mcp.paths as paths
_tmp = Path(sys.argv[1])
paths.data_dir = lambda: _tmp
"""

# 1) 索引缺失 → 自动 build，stderr 一行
_MISSING_OK = _PATCH_HEADER + """
import ui_mcp.server as server
meta = server.api_store.meta
print(server._INDEX_ERROR == "")
print(server._INDEX_WARNING == "")
print(bool(meta.get("version")))
print(meta.get("counts", {}).get("components", 0) > 60)
print((_tmp / "api.json").exists())
print((_tmp / "docs.json").exists())
print((_tmp / "examples.json").exists())
print("索引状态" not in (server.mcp.instructions or ""))
print("Button (" in str(server.get_api("Button")))
"""

# 2) 索引过期（mtime 早于源码）→ 自动重建
_STALE_OK = _PATCH_HEADER + """
import os
import ui_mcp.build as build_mod
build_mod.build()
api_path = _tmp / "api.json"
os.utime(api_path, (1, 1))
before = api_path.stat().st_mtime
import ui_mcp.server as server
print(server._INDEX_ERROR == "")
print(server._INDEX_WARNING == "")
print(api_path.stat().st_mtime > before)
print((_tmp / "docs.json").exists())
"""

# 3) 只有 docs.json / examples.json 缺失（api.json 还在且新鲜）→ staleness 判过期并补齐
_PARTIAL_MISSING = _PATCH_HEADER + """
import ui_mcp.build as build_mod
build_mod.build()
(_tmp / "docs.json").unlink()
(_tmp / "examples.json").unlink()
import ui_mcp.server as server
print(server._INDEX_ERROR == "")
print(server._INDEX_WARNING == "")
print((_tmp / "api.json").exists())
print((_tmp / "docs.json").exists())
print((_tmp / "examples.json").exists())
print("Button (" in str(server.get_api("Button")))
"""

# 4) 缺失且 build 失败 → 可读错误提示，不抛异常
_MISSING_FAIL = _PATCH_HEADER + """
import ui_mcp.build as build_mod
def _boom(*args, **kwargs):
    raise RuntimeError("磁盘只读")
build_mod.build = _boom
import ui_mcp.server as server
print(bool(server._INDEX_ERROR))
print(server._INDEX_WARNING == "")
print("自动重建失败" in server._INDEX_ERROR)
print("磁盘只读" in server._INDEX_ERROR)
print("ui-mcp build" in server._INDEX_ERROR)
print(server._INDEX_ERROR in (server.mcp.instructions or ""))
r1 = server.get_api("Button")
print(isinstance(r1, dict) and "自动重建失败" in r1.get("error", ""))
r2 = server.list_components()
print(isinstance(r2, str) and "自动重建失败" in r2)
r3 = server.search_components("按钮")
print(isinstance(r3, str) and "自动重建失败" in r3)
r4 = server.get_enum("StyleType")
print(isinstance(r4, dict) and "自动重建失败" in r4.get("error", ""))
r5 = server.search_examples("按钮")
print(isinstance(r5, str) and "自动重建失败" in r5)
r6 = server.get_example("nope")
print(isinstance(r6, dict) and "自动重建失败" in r6.get("error", ""))
r7 = server.search_docs("令牌")
print(isinstance(r7, list) and r7 and "自动重建失败" in r7[0].get("error", ""))
r8 = server.get_doc("nope")
print(isinstance(r8, dict) and "自动重建失败" in r8.get("error", ""))
print(not (_tmp / "api.json").exists())
"""

# 5) 过期但 build 失败 → 保留旧索引，只提醒
_STALE_FAIL = _PATCH_HEADER + """
import os
import ui_mcp.build as build_mod
build_mod.build()
api_path = _tmp / "api.json"
os.utime(api_path, (1, 1))
def _boom(*args, **kwargs):
    raise RuntimeError("磁盘只读")
build_mod.build = _boom
import ui_mcp.server as server
print(server._INDEX_ERROR == "")
print("自动重建失败" in server._INDEX_WARNING)
print("磁盘只读" in server._INDEX_WARNING)
print("索引状态" in (server.mcp.instructions or ""))
print("自动重建失败" in (server.mcp.instructions or ""))
result = server.get_api("Button")
print("Button (" in result if isinstance(result, str) else result.get("name") == "Button")
"""


def main() -> int:
    """依次跑四种启动场景。"""
    print("\n== 场景 1：索引缺失 → 自动构建 ==")
    with tempfile.TemporaryDirectory() as folder:
        stdout, stderr = run_child(_MISSING_OK, Path(folder))
        check("退出正常且全部断言为 True", stdout, ["True"] * 9)
        check("stderr 恰好一行 ui-mcp 提示", len(stderr), 1)
        check("提示说明已自动重建索引", "已自动重建索引" in stderr[0], True)

    print("\n== 场景 2：索引过期 → 自动重建 ==")
    with tempfile.TemporaryDirectory() as folder:
        stdout, stderr = run_child(_STALE_OK, Path(folder))
        check("退出正常且重建写入新 mtime", stdout, ["True"] * 4)
        check("stderr 恰好一行 ui-mcp 提示", len(stderr), 1)
        check("提示说明已自动重建索引", "已自动重建索引" in stderr[0], True)

    print("\n== 场景 3：单份索引缺失（docs / examples）→ 自动重建 ==")
    with tempfile.TemporaryDirectory() as folder:
        stdout, stderr = run_child(_PARTIAL_MISSING, Path(folder))
        check("退出正常且三份索引补齐", stdout, ["True"] * 6)
        check("stderr 恰好一行 ui-mcp 提示", len(stderr), 1)
        check("提示说明已自动重建索引", "已自动重建索引" in stderr[0], True)

    print("\n== 场景 4：缺失且构建失败 → 可读错误提示 ==")
    with tempfile.TemporaryDirectory() as folder:
        stdout, stderr = run_child(_MISSING_FAIL, Path(folder))
        check("退出正常且全部断言为 True", stdout, ["True"] * 15)
        check("stderr 恰好一行 ui-mcp 提示", len(stderr), 1)
        check("提示包含自动重建失败与原因", "自动重建失败" in stderr[0] and "磁盘只读" in stderr[0], True)
        check("提示包含手动修复命令", "ui-mcp build" in stderr[0], True)

    print("\n== 场景 5：过期但构建失败 → 保留旧索引 ==")
    with tempfile.TemporaryDirectory() as folder:
        stdout, stderr = run_child(_STALE_FAIL, Path(folder))
        check("退出正常且旧索引仍可用", stdout, ["True"] * 6)
        check("stderr 恰好一行 ui-mcp 提示", len(stderr), 1)
        check("提示包含自动重建失败", "自动重建失败" in stderr[0], True)

    print(
        f"\nRESULT: {'ALL PASS' if not _fails else f'{len(_fails)} FAILED'}"
        f"  (passed={_passed})"
    )
    if _fails:
        for line in _fails:
            print("  -", line)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
