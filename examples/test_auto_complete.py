"""AutoComplete 最小宿主：中文显示、拼音检索、业务值回传。

运行::

    py -3.12 examples/test_auto_complete.py
"""

import os
import sys

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_root, "src"))
sys.path.insert(0, _root)

import flet as ft

from ui import AutoComplete, AutoCompleteOption

CITIES = (
    AutoCompleteOption("bj", "北京", ("beijing", "BJ")),
    AutoCompleteOption("sh", "上海", ("shanghai", "SH")),
    AutoCompleteOption("gz", "广州", ("guangzhou", "GZ")),
    AutoCompleteOption("sz", "深圳", ("shenzhen", "SZ")),
)


@ft.component
def App() -> ft.Control:
    result, set_result = ft.use_state("尚未选择")

    def _picked(option: AutoCompleteOption) -> None:
        set_result(f"{option.display} → {option.value}")

    return ft.Column(
        spacing=16,
        controls=[
            ft.Text("AutoComplete 自动完成", size=20, weight=ft.FontWeight.BOLD),
            AutoComplete(
                options=CITIES,
                label="城市",
                placeholder="输入中文、拼音或缩写…",
                helper_text="显示中文，提交的是编码；最多下发 5 条候选。",
                max_suggestions=5,
                width=360,
                on_select=_picked,
            ),
            ft.Text(f"选中：{result}"),
        ],
    )


def main(page: ft.Page) -> None:
    page.title = "AutoComplete 自动完成"
    page.padding = 24
    page.render(App)


if __name__ == "__main__":
    ft.run(main)
