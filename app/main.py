"""FastAPI 应用入口。

支持两种启动方式（等价）：
    python app/main.py            # 直接运行本文件
    python -m app.main            # 以模块方式运行

访问：
    http://127.0.0.1:8000/        前端页面
    http://127.0.0.1:8000/docs    API 文档
"""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

# 关键：让"直接运行 app/main.py"时也能 import app.xxx
# 直接运行脚本时，Python 只把脚本所在目录(app/)放进 sys.path，
# 项目根目录不在其中，会导致 ModuleNotFoundError: No module named 'app'。
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from fastapi import FastAPI  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from app.api.routes import router  # noqa: E402
from app.core.config import BASE_DIR, settings  # noqa: E402
from app.core.logging import get_logger, setup_logging  # noqa: E402
from app.db.engine import dispose_engine  # noqa: E402

setup_logging()
logger = get_logger(__name__)

STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """服务启动/关闭时的钩子。"""
    logger.info(
        "服务启动 db=%s llm_configured=%s model=%s",
        settings.db.masked_dsn(), settings.llm.configured, settings.llm.model,
    )
    yield
    dispose_engine()
    logger.info("服务已关闭")


app = FastAPI(
    title="智能问数系统",
    description="自然语言 → SQL → 查询 → 结果展示",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(router, prefix="/api")

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


def main() -> None:
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=False,
        log_level=settings.app.log_level.lower(),
    )


if __name__ == "__main__":
    main()