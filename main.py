import os
import time
from decimal import Decimal
from pathlib import Path
from typing import Any, TypedDict

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="智能问数系统", description="自然语言 → SQL → 查询 → 结果展示")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


class State(TypedDict, total=False):

    question: str
    standalone_question: str
    sql: str
    rows: list

_REWRITE_SYSTEM = """你是问数系统的问题改写助手。
把用户的口语问题改写成一句自包含、适合 Text-to-SQL 的独立中文问题。

要求：
1. 补全口语、指代、省略（如「它」「这个」「刚才那个」），使单句即可理解；
2. 保留表名、字段名、专有名词、数字与时间表达，不要擅自改写或翻译；
3. 只输出改写后的那一句话，不要解释、不要引号、不要前后缀。"""

def rewrite_question(state: State) -> dict:
    """问题改写 / 独立化：把口语或上下文问题整理成一句可检索的独立问题。"""
    question = state["question"]
    from app.llm import llm
    resp = llm.invoke(
        [
            {"role":"system", "content": _REWRITE_SYSTEM},
            {"role":"user", "content": question},
        ]
    )
    rewritten = resp.content
    return {"standalone_question": rewritten}

_SQL_SYSTEM = """你是 MySQL Text-to-SQL 助手。根据问题和表结构，只输出一条 SELECT，不要解释，不要 markdown，不要分号。

表：
doc(id, title, authors, subject, publish_year, downloads, citations)
app_user(id, name, org, user_type, register_time)
search_log(id, user_id, keyword, search_type, result_count, search_time, channel)
user_behavior(id, user_id, behavior_type, target_id, ip, create_time)

注意：publish_year 是年份整数；最近 N 天用 search_time/create_time。
且类似
(SELECT subject, COUNT(*) AS doc_count, AVG(downloads) AS avg_downloads FROM doc GROUP BY subject)
这样的sql语句AS后用中文。

SELECT 只保留回答问题所必需的列：
1. 标识「是哪一条」的名称列，文献用 title，用户用 name，学科用 subject，检索用 keyword 或 channel；
2. 问题明确要看的指标列，如下载量、被引次数、检索次数；
3. 只用于 WHERE、ORDER BY、GROUP BY 的字段不要再放进 SELECT。问「2024 年下载量前 10 的文献」时，年份只出现在 WHERE，SELECT 写成 title AS 文献标题, downloads AS 下载量，不要带上 authors、subject、citations、id。
不要 SELECT *。
"""

def generate_sql(state: State) -> dict:
    """独立问题 → 一条 SQL。"""
    question = state["standalone_question"]
    from app.llm import llm
    resp = llm.invoke(
        [
            {"role": "system", "content": _SQL_SYSTEM},
            {"role": "user", "content": question},
        ]
    )
    return {"sql": resp.content}


def execute_sql(state: State) -> dict:
    """执行 SQL，把结果行写入 rows。"""
    from app.mysql import get_connection

    sql = state["sql"].rstrip(";").strip()
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall() or []
    finally:
        conn.close()

    from datetime import date, datetime

    clean = []
    for row in rows:
        item = {}
        for k, v in row.items():
            if isinstance(v, datetime):
                item[k] = v.isoformat(sep=" ", timespec="seconds")
            elif isinstance(v, date):
                item[k] = v.isoformat()
            elif isinstance(v, Decimal):
                item[k] = float(v)
            else:
                item[k] = v
        clean.append(item)
    return {"rows": clean}


builder = StateGraph(State)

builder.add_node("rewrite_question", rewrite_question)
builder.add_node("generate_sql", generate_sql)
builder.add_node("execute_sql", execute_sql)

builder.add_edge(START, "rewrite_question")
builder.add_edge("rewrite_question", "generate_sql")
builder.add_edge("generate_sql", "execute_sql")
builder.add_edge("execute_sql", END)

graph = builder.compile()


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


def _recommend_chart(columns: list[str], rows: list[list[Any]]) -> str:
    """简单图表推荐：占比类用饼图，避免与次数共轴看不见。"""
    if not columns or len(columns) < 2 or not rows:
        return "table"
    # 列名像占比 → 饼图
    if any(
        any(h in str(c).lower() for h in ("占比", "比例", "百分比", "percent", "ratio", "pct"))
        for c in columns[1:]
    ):
        return "pie"
    has_numeric = any(
        isinstance(row[i], (int, float)) and not isinstance(row[i], bool)
        for row in rows[:10]
        for i in range(1, len(columns))
        if i < len(row)
    )
    if not has_numeric:
        return "table"
    first = columns[0].lower()
    sample0 = str(rows[0][0]) if rows and rows[0] else ""
    if any(h in first for h in ("date", "time", "day", "日期", "时间")) or (
        len(sample0) >= 8 and sample0[:4].isdigit() and "-" in sample0
    ):
        return "line"
    return "bar"


def _to_frontend_payload(question: str, result: dict, elapsed_ms: int) -> dict:
    dict_rows = result.get("rows") or []
    columns = list(dict_rows[0].keys()) if dict_rows else []
    rows = [[r.get(c) for c in columns] for r in dict_rows]
    return {
        "success": True,
        "question": question,
        "sql": result.get("sql"),
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "truncated": False,
        "chart_type": _recommend_chart(columns, rows),
        "elapsed_ms": elapsed_ms,
        "error_type": None,
        "message": None,
    }


@app.post("/api/ask")
def ask(body: AskRequest):
    """供 main 分支同款前端调用。"""
    started = time.perf_counter()
    question = body.question.strip()
    try:
        result = graph.invoke({"question": question})
        elapsed = int((time.perf_counter() - started) * 1000)
        return _to_frontend_payload(question, result, elapsed)
    except Exception as exc:
        elapsed = int((time.perf_counter() - started) * 1000)
        return {
            "success": False,
            "question": question,
            "sql": None,
            "columns": [],
            "rows": [],
            "row_count": 0,
            "truncated": False,
            "chart_type": "table",
            "elapsed_ms": elapsed,
            "error_type": "db_error",
            "message": str(exc),
        }


@app.get("/api/health")
def health():
    db_ok = False
    try:
        from app.mysql import get_connection

        conn = get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            db_ok = True
        finally:
            conn.close()
    except Exception:
        db_ok = False

    llm_ok = bool(os.getenv("DASHSCOPE_API_KEY"))
    return {
        "status": "ok" if (db_ok and llm_ok) else "degraded",
        "db": db_ok,
        "llm": llm_ok,
        "model": "qwen4-max" if llm_ok else None,
    }


@app.get("/search")
def search(q: str = "按学科统计文献数量和平均下载量"):
    """保留简易调试接口。"""
    result = graph.invoke({"question": q})
    return {
        "question": result.get("question"),
        "standalone_question": result.get("standalone_question"),
        "sql": result.get("sql"),
        "rows": result.get("rows"),
    }
