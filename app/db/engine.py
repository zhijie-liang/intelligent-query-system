"""数据库连接层。

1. 使用只读账号连接，从数据库层面兜底"只能查不能改"。
2. 连接池 + PyMySQL，结果统一成 {"columns": [...], "rows": [[...]]}。
3. 本模块不提供任何写接口，也不拼接写语句。
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_engine: Engine | None = None


def get_engine() -> Engine:
    """惰性创建并复用连接池。"""
    global _engine
    if _engine is None:
        db = settings.db
        url = (
            f"mysql+pymysql://{db.user}:{db.password}@{db.host}:{db.port}/{db.name}"
            "?charset=utf8mb4&use_unicode=1"
        )
        _engine = create_engine(
            url,
            pool_size=db.pool_size,
            max_overflow=db.pool_size,
            pool_timeout=db.pool_timeout,
            # 取连接前先探测，避免用到已被 MySQL 断开的死连接
            pool_pre_ping=True,
            # 30 分钟回收，避免超过 MySQL 的 wait_timeout 被服务端切断
            pool_recycle=1800,
            echo=False,
            connect_args={"charset": "utf8mb4", "use_unicode": True},
        )
        logger.info("数据库连接池已创建: %s", db.masked_dsn())
    return _engine


@contextmanager
def get_connection() -> Iterator[Any]:
    """获取连接，用完自动归还到池里。"""
    conn = get_engine().connect()
    try:
        yield conn
    finally:
        conn.close()


def execute_readonly(sql: str) -> dict[str, Any]:
    """执行一条已校验的只读 SQL。

    调用方必须确保 sql 已经过 app.sql.guard 校验。
    """
    with get_connection() as conn:
        result = conn.execute(text(sql))
        return {
            "columns": [str(c) for c in result.keys()],
            "rows": [list(row) for row in result.fetchall()],
        }


def ping() -> bool:
    """健康检查：确认数据库可连。"""
    try:
        with get_connection() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:  # noqa: BLE001 - 健康检查要吞掉所有异常
        logger.warning("数据库健康检查失败: %s", exc)
        return False


def dispose_engine() -> None:
    """服务关闭时释放连接池。"""
    global _engine
    if _engine is not None:
        _engine.dispose()
        _engine = None
        logger.info("数据库连接池已释放")


__all__ = ["get_engine", "get_connection", "execute_readonly", "ping", "dispose_engine"]