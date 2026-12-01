"""日志配置。

同时输出到控制台和滚动文件。
模型的请求/响应、生成的 SQL、执行耗时、错误信息都会打到这里，
既是调试手段，也是后面整理"开发过程"材料的证据来源。
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from app.core.config import BASE_DIR, settings

_LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging() -> None:
    """初始化根日志器。重复调用是安全的。"""
    root = logging.getLogger()

    # 防止重复调用导致每条日志打印两遍
    if getattr(root, "_configured", False):
        return

    root.setLevel(settings.app.log_level)
    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    root.addHandler(console)

    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    # 单文件上限 5MB，最多保留 3 个历史文件，防止日志无限增长撑爆磁盘
    file_handler = RotatingFileHandler(
        log_dir / "app.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    # 第三方库降噪：这些库默认会打大量 HTTP 细节，淹没有效信息
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    root._configured = True  # type: ignore[attr-defined]


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


__all__ = ["setup_logging", "get_logger"]