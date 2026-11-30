"""AI 交互组件：对话输入、任务日志与生成式界面控件。

门面惰性（见 :mod:`ui._lazy`）：``Composer`` 只加载 ``composer``，
``Tasks`` 只加载 ``tasks``。
"""

from ui._lazy import lazy_exports

lazy_exports(
    globals(),
    {
        "Composer": ".composer",
        "ComposerAttachment": ".composer",
        "ComposerOption": ".composer",
        "TaskChip": ".tasks",
        "TaskItem": ".tasks",
        "TaskStep": ".tasks",
        "Tasks": ".tasks",
    },
    __name__,
)
