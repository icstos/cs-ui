"""全局日志器实例。

日志落到**用户可写目录**（见 :func:`ui.core.paths.log_dir`），不是包目录：
``Path(__file__)`` 装成 wheel 之后指向 site-packages，往那儿写日志轻则散落、
重则只读盘报错。目录也不在导入期创建 —— 真正的 mkdir 推迟到第一条日志
（见 :class:`ui.core.logger.Logger`）。
"""

from __future__ import annotations

from pathlib import Path

from ui.core.paths import log_dir as _user_log_dir

from .logger import Logger

logger = Logger(file=Path(_user_log_dir(), "ui.log"))
