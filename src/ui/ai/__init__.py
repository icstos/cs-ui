"""AI 交互组件：对话容器、对话输入、任务日志、问卷与生成式界面控件。

门面惰性（见 :mod:`ui._lazy`）：``Composer`` 只加载 ``composer``，
``Tasks`` 只加载 ``tasks``，``Questionnaire`` 只加载 ``questionnaire``，
``ChatContainer`` 只加载 ``chat_container``。
"""

from ui._lazy import lazy_exports

lazy_exports(
    globals(),
    {
        "ChatContainer": ".chat_container",
        "Composer": ".composer",
        "ComposerAttachment": ".composer",
        "ComposerOption": ".composer",
        "Question": ".questionnaire",
        "QuestionAnswer": ".questionnaire",
        "QuestionOption": ".questionnaire",
        "Questionnaire": ".questionnaire",
        "TaskChip": ".tasks",
        "TaskItem": ".tasks",
        "TaskStep": ".tasks",
        "Tasks": ".tasks",
        "Tool": ".tool",
        "ToolCall": ".tool",
    },
    __name__,
)
