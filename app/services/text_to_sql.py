"""问数主流程。

一次问答的完整链路：
    问题 -> 提示词 -> 大模型生成 SQL -> 安全校验 -> 执行 -> 图表推荐 -> 响应

错误处理策略（这是本模块的核心价值）：
- SQL 执行报错时，把数据库的错误信息回灌给模型让它修正，重试一次（自愈）；
- 模型返回 NO_QUERY 表示问题超出数据范围，转成友好提示而不是硬报错；
- 查询成功但 0 行，明确提示"无数据"，与"执行失败"区分开；
- 大模型不可用（无 Key/网络/限流）返回可识别的错误类型，前端据此提示。
"""

from __future__ import annotations

import time
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger
from app.db.engine import execute_readonly
from app.llm.client import LLMError, build_llm_client
from app.llm.prompts import build_system_prompt, build_user_prompt
from app.models import AskResponse
from app.services.chart import recommend_chart
from app.sql.guard import SQLGuardError, guard_sql

logger = get_logger(__name__)

NO_QUERY_MARKER = "NO_QUERY"

# 重试提示：把上一次的 SQL 和数据库报错都告诉模型，让它定点修正
_RETRY_HINT = """你上一次生成的 SQL 执行失败了。

上一次的 SQL：
{sql}

数据库返回的错误：
{error}

请修正后重新输出一条可以直接执行的 SQL。只输出 SQL 本身。

业务人员的问题：{question}
"""


def _fail(question: str, error_type: str, message: str, elapsed_ms: int,
          sql: str | None = None) -> AskResponse:
    """构造一个失败响应。集中在这里，避免各处手写导致字段遗漏。"""
    return AskResponse(
        success=False,
        question=question,
        sql=sql,
        error_type=error_type,
        message=message,
        elapsed_ms=elapsed_ms,
    )


def ask(question: str) -> AskResponse:
    """处理一次自然语言提问。"""
    started = time.perf_counter()
    question = question.strip()

    if not question:
        return _fail(question, "empty_question", "问题不能为空", 0)

    # ---- 1. 调用大模型生成 SQL ----
    try:
        client = build_llm_client()
        raw_sql = client.complete(build_system_prompt(), build_user_prompt(question))
    except LLMError as exc:
        elapsed = int((time.perf_counter() - started) * 1000)
        logger.warning("大模型调用失败: %s", exc)
        return _fail(question, "no_llm", str(exc), elapsed)

    # ---- 2. 模型判断问题不可答 ----
    if NO_QUERY_MARKER in raw_sql.upper():
        elapsed = int((time.perf_counter() - started) * 1000)
        return _fail(
            question,
            "unanswerable",
            "这个问题无法用现有数据回答。"
            "当前可查询：文献（下载量/被引/学科/年份）、用户、检索日志、用户行为。",
            elapsed,
        )

    # ---- 3. 安全校验 ----
    try:
        guard = guard_sql(raw_sql, settings.query.max_result_rows)
    except SQLGuardError as exc:
        elapsed = int((time.perf_counter() - started) * 1000)
        logger.warning("SQL 校验未通过: %s | raw=%r", exc, raw_sql[:300])
        return _fail(question, "sql_invalid", f"生成的 SQL 未通过安全检查：{exc}",
                     elapsed, sql=raw_sql.strip())

    sql = guard.sql
    logger.info("生成 SQL: %s", sql)

    # ---- 4. 执行；失败则把错误回灌给模型重试一次 ----
    try:
        result = execute_readonly(sql)
    except Exception as first_exc:  # noqa: BLE001
        first_error = str(first_exc)
        logger.warning("SQL 执行失败，尝试让模型修正: %s", first_error)

        try:
            retry_raw = build_llm_client().complete(
                build_system_prompt(),
                _RETRY_HINT.format(sql=sql, error=first_error, question=question),
            )
            sql = guard_sql(retry_raw, settings.query.max_result_rows).sql
            logger.info("重试生成的 SQL: %s", sql)
            result = execute_readonly(sql)
        except (LLMError, SQLGuardError) as retry_exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            return _fail(question, "sql_invalid", f"SQL 修正失败：{retry_exc}", elapsed, sql=sql)
        except Exception:  # noqa: BLE001
            elapsed = int((time.perf_counter() - started) * 1000)
            return _fail(question, "db_error", f"查询执行失败：{first_error}", elapsed, sql=sql)

    # ---- 5. 结果分析 ----
    columns: list[str] = result["columns"]
    rows: list[list[Any]] = result["rows"]
    truncated = len(rows) >= settings.query.max_result_rows
    chart_type = recommend_chart(columns, rows)
    elapsed = int((time.perf_counter() - started) * 1000)

    message: str | None = None
    if not rows:
        message = "查询执行成功，但没有符合条件的数据。"
    elif truncated:
        message = f"结果超过 {settings.query.max_result_rows} 行，已截断显示。"

    return AskResponse(
        success=True,
        question=question,
        sql=sql,
        columns=columns,
        rows=rows,
        row_count=len(rows),
        truncated=truncated,
        chart_type=chart_type,
        elapsed_ms=elapsed,
        message=message,
    )


__all__ = ["ask"]