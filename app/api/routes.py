"""FastAPI 路由。"""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import settings
from app.db.engine import ping
from app.models import AskRequest, AskResponse, HealthResponse
from app.services.text_to_sql import ask

router = APIRouter()


@router.get("/health", response_model=HealthResponse, summary="健康检查")
def health() -> HealthResponse:
    """检查数据库与大模型是否可用。

    分开返回 db / llm 两个状态，前端能准确提示到底缺什么。
    """
    db_ok = ping()
    llm_ok = settings.llm.configured
    return HealthResponse(
        status="ok" if (db_ok and llm_ok) else "degraded",
        db=db_ok,
        llm=llm_ok,
        model=settings.llm.model if llm_ok else None,
    )


@router.post("/ask", response_model=AskResponse, summary="自然语言提问")
def ask_question(payload: AskRequest) -> AskResponse:
    """把中文问题转成 SQL、执行并返回结果。"""
    return ask(payload.question)