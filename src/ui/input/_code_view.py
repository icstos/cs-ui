"""源码面板 CodeView：演示控件 + 可折叠源码 + 复制 / 折行。"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import flet as ft

from ui.core.i18n import use_t
from ui.core.motion import animate
from ui.core.theme import use_theme_colors
from ui.core.tokens import FONT_SIZE, RADIUS, SPACE
from ui.layout.expander import Expander

from ._code_block import Code
from ._code_editor import _LANGUAGE_LABELS, _copy_icon, _log, _wrap_toggle
from ._code_text import CodeLanguage, CodePalette

__all__ = ["CodeView"]

@ft.component
def CodeView(
    code: str = "",
    *,
    component: ft.Control | None = None,
    language: str | CodeLanguage = CodeLanguage.PYTHON,
    title: str = "",
    expanded: bool = False,
    height: int | None = None,
    copyable: bool = True,
    on_copy: Callable[[], None] | None = None,
    palette: CodePalette | None = None,
    word_wrap: bool = True,
    **kwargs: Any,
) -> ft.Control:
    """演示控件 + 可折叠源码：语言标签、折行开关、复制按钮与高亮代码。"""
    tr = use_t()
    colors = use_theme_colors()  # 订阅主题：复制成功态的语义绿按当前档取
    copied, set_copied = ft.use_state(False)
    clipboard_ref = ft.use_ref(None)
    copy_seq_ref = ft.use_ref(0)
    # 折行状态在本组件：开关画在 Expander 标题栏，源码块在里面，自己拿着最直接。
    wrapped, set_wrapped = ft.use_state(bool(word_wrap))
    success = str(colors.text("success"))

    trailing: list[ft.Control] = [
        ft.Text(
            _LANGUAGE_LABELS.get(
                str(language), str(language).replace("-", " ").title()
            ),
            size=FONT_SIZE["caption"],
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
    ]
    if code:
        trailing.append(
            _wrap_toggle(
                wrapped,
                color=ft.Colors.ON_SURFACE,
                muted=ft.Colors.ON_SURFACE_VARIANT,
                tooltip=tr("ui.code.nowrap" if wrapped else "ui.code.wrap"),
                on_click=lambda: set_wrapped(not wrapped),
            )
        )
    if copyable and code:
        trailing.append(
            ft.Container(
                width=26,
                height=26,
                border_radius=RADIUS["xs"],
                bgcolor=ft.Colors.with_opacity(0.12, success) if copied else None,
                animate=animate("state"),
                alignment=ft.Alignment.CENTER,
                ink=True,
                tooltip=tr("ui.code.copied" if copied else "ui.code.copy"),
                on_click=lambda e: _copy(),
                content=_copy_icon(
                    copied,
                    success if copied else ft.Colors.ON_SURFACE_VARIANT,
                ),
            )
        )

    async def _copy() -> None:
        cb = clipboard_ref.current
        if cb is None:
            cb = ft.Clipboard()
            clipboard_ref.current = cb
        try:
            await cb.set(code)
        except (ft.FletException, RuntimeError, TimeoutError, OSError) as exc:
            _log.warning("复制代码失败：%s", exc)
            return
        copy_seq_ref.current += 1
        seq = copy_seq_ref.current
        set_copied(True)
        if on_copy is not None:
            on_copy()
        await asyncio.sleep(1.2)
        if copy_seq_ref.current == seq:
            set_copied(False)

    controls = [x for x in (component,) if x is not None]
    controls.append(
        Expander(
            title=title or tr("ui.code.view_source"),
            trailing=ft.Row(
                spacing=SPACE["1"],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=trailing,
            ),
            density="compact",
            expanded=expanded,
            controls=[
                Code(
                    code,
                    language=language,
                    height=height,
                    palette=palette,
                    word_wrap=wrapped,
                    **kwargs,
                )
            ],
        )
    )
    return ft.Column(
        controls=controls,
        spacing=SPACE["2"],
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
