"""AI 交互组件：对话输入与生成式界面控件。

门面惰性（见 :mod:`ui._lazy`）：``Composer`` 只加载 ``composer``。
"""

from ui._lazy import lazy_exports

lazy_exports(
    globals(),
    {
        "Composer": ".composer",
        "ComposerAttachment": ".composer",
        "ComposerOption": ".composer",
    },
    __name__,
)
