"""日志配置。"""

from __future__ import annotations

import logging
import queue
import sys
from pathlib import Path
from typing import Optional

from .core import LOGGER


class QueueLogHandler(logging.Handler):
    """把日志行推给 GUI 队列，避免跨线程直接操作控件。"""

    def __init__(self, log_queue: "queue.Queue") -> None:
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
            self.log_queue.put(("log", message))
        except Exception:  # noqa: BLE001 - 日志失败不应中断业务
            self.handleError(record)


def configure_logging(
    log_path: Optional[Path] = None,
    level: str = "INFO",
    console: bool = True,
    log_queue: Optional["queue.Queue"] = None,
) -> None:
    LOGGER.setLevel(getattr(logging, level.upper(), logging.INFO))
    LOGGER.handlers.clear()
    LOGGER.propagate = False

    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    if console:
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(formatter)
        LOGGER.addHandler(stream)

    if log_path:
        path = Path(log_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        LOGGER.addHandler(file_handler)

    if log_queue is not None:
        queue_handler = QueueLogHandler(log_queue)
        queue_handler.setFormatter(formatter)
        LOGGER.addHandler(queue_handler)
