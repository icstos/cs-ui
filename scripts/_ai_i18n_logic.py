"""AI 组件与表单控件的多语言文案测试（不需要窗口）。

覆盖：
* 框架语言包三语文案齐全（``ui.ai.*`` / ``ui.autocomplete.*`` / ``ui.rating.*`` / 新增公共键）；
* ``ui.ai`` 下的五个组件（ChatContainer / Composer / Tasks / Tool / Questionnaire）
  与补齐默认文案的控件（AutoComplete / SearchField / Rating / Switch）在
  zh-CN / zh-TW / en-US 下渲染出的文字、tooltip、占位符各自对应语言，
  英文界面不残留中文；
* 显式传入的文案优先于语言包默认值，``hint=None`` / ``hint=""`` 仍能隐藏提示。

用法::

    python scripts/_ai_i18n_logic.py
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import flet as ft  # noqa: E402

from _harness import build  # noqa: E402
from ui.ai.chat_container import ChatContainer  # noqa: E402
from ui.ai.composer import Composer  # noqa: E402
from ui.ai.questionnaire import (  # noqa: E402
    Question,
    Questionnaire,
    QuestionOption,
)
from ui.ai.tasks import TaskItem, Tasks, TaskStep  # noqa: E402
from ui.ai.tool import Tool, ToolCall  # noqa: E402
from ui.core import locales as locales_mod  # noqa: E402
from ui.core.i18n import set_locale, t, validate  # noqa: E402
from ui.input.auto_complete import AutoComplete  # noqa: E402
from ui.input.rating import Rating  # noqa: E402
from ui.input.search_field import SearchField  # noqa: E402
from ui.input.switch import Switch  # noqa: E402

_fails: list[str] = []
_passed = 0
_CJK = re.compile(r"[\u4e00-\u9fff]")

#: 组件工厂：每个用例都在当前语言下重新构建一棵控件树。
Case = Callable[[], ft.Control]


def check(name: str, got: object, want: object) -> None:
    """记录一条断言结果。"""
    global _passed
    if got == want:
        _passed += 1
        print(f"PASS  {name}: got={got!r}")
    else:
        _fails.append(f"{name}: got={got!r} want={want!r}")
        print(f"FAIL  {name}: got={got!r} want={want!r}")


def walk(node: Any, out: list[Any]) -> None:
    """深度收集控件树里的所有节点（含列表 / 字典容器中的子控件）。"""
    out.append(node)
    if isinstance(node, list):
        for item in node:
            walk(item, out)
    elif isinstance(node, dict):
        for item in node.values():
            walk(item, out)
    elif isinstance(node, ft.Control):
        for name in getattr(node, "__dataclass_fields__", {}):
            if name.startswith("_"):
                continue
            try:
                value = getattr(node, name, None)
            except Exception:  # noqa: BLE001 - 冻结控件上的属性读取失败就跳过
                continue
            if isinstance(value, (ft.Control, list, dict)):
                walk(value, out)


def strings(factory: Case) -> list[str]:
    """构建组件并收集所有用户可见的字符串（Text / 占位符 / tooltip / label）。"""
    nodes: list[Any] = []
    walk(build(factory), nodes)
    out: list[str] = []
    for node in nodes:
        if isinstance(node, ft.Text) and isinstance(node.value, str):
            out.append(node.value)
            for span in node.spans or []:
                if isinstance(span.text, str):
                    out.append(span.text)
        if isinstance(node, ft.TextField) and isinstance(node.hint_text, str):
            out.append(node.hint_text)
        for attr in ("tooltip", "label"):
            value = getattr(node, attr, None)
            if isinstance(value, str) and value:
                out.append(value)
            elif isinstance(value, ft.Tooltip) and isinstance(value.message, str):
                out.append(value.message)
    return out


_QUESTIONS: tuple[Question, ...] = (
    Question(
        "scope",
        "Which areas?",
        options=(QuestionOption("ui", "UI"), QuestionOption("api", "API")),
        other="Other area",
    ),
    Question("priority", "First?", options=(QuestionOption("ui", "UI"),)),
)


def _composer_case() -> Case:
    """带附件按钮 / 语音按钮的默认 Composer。"""
    return lambda: Composer(on_attach=lambda: None, on_voice=lambda: None)


def _tool_case() -> Case:
    """展开态的工具调用卡：状态 / 参数 / 结果 / 错误 / 调用 ID 一次看全。"""
    return lambda: Tool(
        ToolCall(
            "search",
            "error",
            input={"q": "x"},
            output={"n": 1},
            error="boom",
            call_id="call_1",
        ),
        default_open=True,
    )


CASES: dict[str, Case] = {
    "chat": lambda: ChatContainer([ft.Text("hi")], height=160),
    "composer": _composer_case(),
    "tasks": lambda: Tasks([], title="Log"),
    "tool": _tool_case(),
    "questionnaire": lambda: Questionnaire(_QUESTIONS, on_dismiss=lambda: None),
    "questionnaire_empty": lambda: Questionnaire([]),
    "autocomplete": lambda: AutoComplete(options=("a", "b")),
    "search_field": lambda: SearchField(),
    "rating": lambda: Rating(value=3),
    "switch": lambda: Switch(value=True),
}

#: 每种语言下必须出现的组件文案（key 是语言码，值是用例名 → 必含文案列表）。
EXPECTED: dict[str, dict[str, tuple[str, ...]]] = {
    "en-US": {
        "chat": ("Jump to latest",),
        "composer": (
            "Message AI…",
            "Add attachment",
            "Voice input",
            "Send",
            "Enter to send · Shift+Enter for a new line",
        ),
        "tasks": ("0/0 done", "No tasks yet"),
        "tool": ("Failed", "Input", "Output", "Error", "Call ID · call_1"),
        "questionnaire": (
            "Dismiss questionnaire",
            "Back",
            "Next",
            "Other",
            "Step 1",
            "Step 2",
        ),
        "questionnaire_empty": ("No questions",),
        "autocomplete": ("Type to filter…",),
        "search_field": ("Search",),
        "rating": ("1 star", "2 stars", "3 stars"),
        "switch": ("Switch",),
    },
    "zh-TW": {
        "chat": ("回到最新",),
        "composer": ("給 AI 傳訊息…", "新增附件", "語音輸入", "傳送", "Enter 傳送 · Shift+Enter 換行"),
        "tasks": ("0/0 完成", "暫無任務"),
        "tool": ("失敗", "參數", "結果", "錯誤", "呼叫 ID · call_1"),
        "questionnaire": ("關閉問卷", "上一步", "下一步", "其他", "第 1 步", "第 2 步"),
        "questionnaire_empty": ("暫無問題",),
        "autocomplete": ("輸入關鍵字以篩選…",),
        "search_field": ("搜尋",),
        "rating": ("1 分", "2 分", "3 分"),
        "switch": ("開關",),
    },
    "zh-CN": {
        "chat": ("回到最新",),
        "composer": ("给 AI 发消息…", "添加附件", "语音输入", "发送", "Enter 发送 · Shift+Enter 换行"),
        "tasks": ("0/0 完成", "暂无任务"),
        "tool": ("失败", "参数", "结果", "错误", "调用 ID · call_1"),
        "questionnaire": ("关闭问卷", "上一步", "下一步", "其他", "第 1 步", "第 2 步"),
        "questionnaire_empty": ("暂无问题",),
        "autocomplete": ("输入关键字以筛选…",),
        "search_field": ("搜索",),
        "rating": ("1 分", "2 分", "3 分"),
        "switch": ("开关",),
    },
}


def main() -> int:
    """跑完全部断言，返回进程退出码。"""
    print("\n== 框架语言包完整性 ==")
    check("三份语言包键集一致（以 en-US 为基准）", locales_mod.missing_translations(), {"zh-CN": [], "zh-TW": []})
    check("ui.ai.* 键三语齐全", validate("zh_CN"), {"zh_TW": [], "en_US": []})

    print("\n== 组件默认文案随语言切换 ==")
    for locale, expected_by_case in EXPECTED.items():
        set_locale(locale, persist=False)
        for name, factory in CASES.items():
            texts = strings(factory)
            for want in expected_by_case[name]:
                check(f"{locale} · {name} 含 {want!r}", want in texts, True)

    print("\n== 英文界面不残留中文（组件自身文案）==")
    set_locale("en-US", persist=False)
    for name, factory in CASES.items():
        texts = strings(factory)
        leftovers = [text for text in texts if _CJK.search(text)]
        check(f"en-US · {name} 无中文残留", leftovers, [])

    print("\n== 显式文案覆盖默认值 ==")
    set_locale("en-US", persist=False)
    custom = strings(lambda: Composer(placeholder="Ask…", hint=None))
    check("Composer 自定义占位生效", "Ask…" in custom, True)
    check("Composer 不再出现默认占位", "Message AI…" in custom, False)
    check("Composer hint=None 隐藏快捷键提示", "Enter to send · Shift+Enter for a new line" in custom, False)
    check("Composer hint='' 也隐藏提示", "Enter to send · Shift+Enter for a new line" in strings(lambda: Composer(hint="")), False)
    check("Composer 自定义提示生效", "Press Enter" in strings(lambda: Composer(hint="Press Enter")), True)

    check("Tasks 自定义空态生效", "Empty!" in strings(lambda: Tasks([], empty="Empty!")), True)
    check("Tasks 空态不再出现默认文案", "No tasks yet" in strings(lambda: Tasks([], empty="Empty!")), False)
    check(
        "Tasks 进度按语言包拼装",
        "1/2 done" in strings(
            lambda: Tasks(
                [
                    TaskItem("a", "A", status="done", steps=(TaskStep("s", status="done"),)),
                    TaskItem("b", "B", status="running", steps=(TaskStep("t", status="running"),)),
                ],
                title="Log",
            )
        ),
        True,
    )

    single = (Question("only", "Only?", options=(QuestionOption("a", "A"),)),)
    check(
        "Questionnaire 自定义按钮文案生效",
        "Finish" in strings(lambda: Questionnaire(single, complete_label="Finish")),
        True,
    )
    check(
        "Questionnaire 末题走完成文案",
        "Done" in strings(lambda: Questionnaire(single)),
        True,
    )
    check(
        "Questionnaire 自定义 other 行首生效",
        "Custom" in strings(lambda: Questionnaire(_QUESTIONS, other_label="Custom")),
        True,
    )
    check(
        "Questionnaire 自定义上一步生效",
        "Prev" in strings(
            lambda: Questionnaire(
                _QUESTIONS,
                step=1,
                on_step_change=lambda _step: None,
                previous_label="Prev",
            )
        ),
        True,
    )
    tool_summary = strings(
        lambda: Tool(ToolCall("search", "running", summary="2 results"))
    )
    check("Tool 自定义摘要优先于状态文案", "2 results" in tool_summary, True)
    check("Tool 自定义摘要时不再显示状态文案", "Running" in tool_summary, False)
    check("AutoComplete 自定义占位生效", "City" in strings(lambda: AutoComplete(placeholder="City")), True)
    check("SearchField 自定义占位生效", "Find" in strings(lambda: SearchField(placeholder="Find")), True)

    print("\n== 文案取自语言包而非硬编码 ==")
    for locale in ("zh-CN", "zh-TW", "en-US"):
        set_locale(locale, persist=False)
        check(f"{locale} 的 ai.composer.placeholder", t("ui.ai.composer.placeholder") in strings(CASES["composer"]), True)
        check(f"{locale} 的 ai.tasks.empty", t("ui.ai.tasks.empty") in strings(CASES["tasks"]), True)
        check(f"{locale} 的 ai.questionnaire.empty", t("ui.ai.questionnaire.empty") in strings(CASES["questionnaire_empty"]), True)

    set_locale("zh-CN", persist=False)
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
