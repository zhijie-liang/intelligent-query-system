"""API 契约。

前后端只通过这里定义的结构交互，字段变更在一处体现。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ChartType = Literal["table", "bar", "line"]


class AskRequest(BaseModel):
    """提问请求。"""

    question: str = Field(min_length=1, max_length=500, description="用户的中文问题")


class AskResponse(BaseModel):
    """提问响应。"""

    success: bool
    question: str
    sql: str | None = Field(default=None, description="实际执行的 SQL")
    columns: list[str] = Field(default_factory=list)
    rows: list[list[Any]] = Field(default_factory=list)
    row_count: int = 0
    truncated: bool = Field(default=False, description="结果是否被截断")
    chart_type: ChartType = Field(default="table", description="建议的图表类型")
    elapsed_ms: int = 0
    error_type: str | None = Field(default=None, description="错误分类，如 no_llm / sql_invalid / db_error")
    message: str | None = Field(default=None, description="错误或提示信息")


class HealthResponse(BaseModel):
    """健康检查响应。"""

    status: Literal["ok", "degraded"]
    db: bool
    llm: bool
    model: str | None = None


__all__ = ["AskRequest", "AskResponse", "HealthResponse", "ChartType"]