import re
from datetime import date, datetime
from decimal import Decimal

from app.prompts import INTENT_UNCLEAR_MARKER, REWRITE_SYSTEM, SQL_SYSTEM
from app.schemas import State
from app.sql_guard import SQLValidationError, validate_sql


# 清洗md围栏
def _clean_sql_text(text: str) -> str:
    """去掉模型可能附带的 ```sql ... ``` 代码块围栏。"""
    cleaned = text.strip()
    match = re.match(r"^```(?:sql)?\s*(.*?)\s*```$", cleaned, flags=re.IGNORECASE | re.DOTALL)
    if match:
        return match.group(1).strip()
    return cleaned


class QuestionClarificationRequired(ValueError):
    """Raised when the input does not express a clear query intent."""


def rewrite_question(state: State) -> dict:
    """把口语或上下文问题整理成一句可检索的独立问题。"""
    from app.llm import llm

    resp = llm.invoke([
        {"role": "system", "content": REWRITE_SYSTEM},
        {"role": "user", "content": state["question"]},
    ])
    rewritten = resp.content.strip()
    first_line = rewritten.splitlines()[0].strip() if rewritten else ""
    if first_line == INTENT_UNCLEAR_MARKER:
        raise QuestionClarificationRequired("无法判断用户意图")
    return {"standalone_question": rewritten}


def generate_sql(state: State) -> dict:
    """根据独立问题生成 SQL。"""
    from app.llm import llm

    resp = llm.invoke([
        {"role": "system", "content": SQL_SYSTEM},
        {"role": "user", "content": state["standalone_question"]},
    ])
    return {"sql": _clean_sql_text(resp.content)}


def validate_generated_sql(state: State) -> dict:
    """拒绝非只读 SQL，并在执行前统一别名和时间边界。"""
    return {"sql": validate_sql(state["sql"]), "sql_validated": True}


def execute_sql(state: State) -> dict:
    """执行已校验 SQL，把结果行写入 rows。"""
    if not state.get("sql_validated"):
        raise SQLValidationError("SQL 尚未通过安全校验")

    from app.mysql import get_connection

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(state["sql"].rstrip(";").strip())
            rows = cur.fetchall() or []
    finally:
        conn.close()

    clean = []
    for row in rows:
        item = {}
        for key, value in row.items():
            if isinstance(value, datetime):
                item[key] = value.isoformat(sep=" ", timespec="seconds")
            elif isinstance(value, date):
                item[key] = value.isoformat()
            elif isinstance(value, Decimal):
                item[key] = float(value)
            else:
                item[key] = value
        clean.append(item)
    return {"rows": clean}
