"""ui 的全局日志器。

**惰性建链**：``Logger`` 对象在导入时只记下路径与级别，真正的 handler（建日志目录 /
开文件这两步 I/O）推迟到**第一条日志**才发生。``import ui`` 会顺着组件模块走到
这里 —— 构造即建目录的话，「装到只读的 site-packages 里」或「冻结成单文件 exe」时
任何一次 import 都会因为 ``mkdir`` 失败而炸掉，而调用方根本没打算写日志。

日志是**旁路能力**：文件 sink 失败就降级成只走控制台并警告一次，不留异常。
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

__all__ = ["Logger"]

_LOG_FORMAT = (
    "%(asctime)s.%(msecs)03d | %(levelname)s | %(filename)s:%(lineno)d | %(message)s"
)
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class Logger:
    """控制台 + 按大小轮转的单文件日志器；首次写日志时才建 handler。"""

    def __init__(
        self,
        file: str | Path,
        name: str = "ui",
        level: int = logging.INFO,
        max_bytes: int = 10 * 1024 * 1024,
        backup_count: int = 10,
    ) -> None:
        self.file = Path(file)
        self.name = name
        self.level = level
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self._logger: logging.Logger | None = None

    @property
    def logger(self) -> logging.Logger:
        """底层 :class:`logging.Logger`（首次访问时完成配置）。"""
        if self._logger is None:
            self._logger = self._build()
        return self._logger

    def _build(self) -> logging.Logger:
        logger = logging.getLogger(self.name)
        if logger.handlers:
            return logger
        logger.setLevel(self.level)
        formatter = logging.Formatter(fmt=_LOG_FORMAT, datefmt=_DATE_FORMAT)
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        logger.addHandler(stream)
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                self.file,
                mode="a",
                maxBytes=self.max_bytes,
                backupCount=self.backup_count,
                encoding="utf-8",
            )
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except OSError as exc:  # 只读安装、权限不足、磁盘满……
            logger.warning("日志文件不可写（%s），本次仅输出到控制台", exc)
        return logger

    # ---- 代理方法 ----
    # 签名与 ``logging.Logger`` 一致（``msg, *args, **kwargs``）：收窄成
    # ``debug(self, msg)`` 会让 ``logger.debug("...", exc_info=True)`` 抛 TypeError
    # —— 而那正是"已经在处理异常"的分支，报错会顶掉原始异常，现场全丢。
    def debug(self, msg: str, *args: object, **kwargs: object) -> None:
        self.logger.debug(msg, *args, **kwargs)

    def info(self, msg: str, *args: object, **kwargs: object) -> None:
        self.logger.info(msg, *args, **kwargs)

    def warning(self, msg: str, *args: object, **kwargs: object) -> None:
        self.logger.warning(msg, *args, **kwargs)

    def error(self, msg: str, *args: object, **kwargs: object) -> None:
        self.logger.error(msg, *args, **kwargs)

    def critical(self, msg: str, *args: object, **kwargs: object) -> None:
        self.logger.critical(msg, *args, **kwargs)
