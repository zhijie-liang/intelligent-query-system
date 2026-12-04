"""应用启动入口：保留 `uvicorn main:app` 的运行方式。"""

from app.api import app

__all__ = ["app"]
