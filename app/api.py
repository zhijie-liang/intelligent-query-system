import os
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.graph import graph
from app.schemas import AskRequest
from app.sql_guard import SQLValidationError

ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT_DIR / "static"
load_dotenv(ROOT_DIR / ".env")

app = FastAPI(title="智能问数系统", description="自然语言 → SQL → 查询 → 结果展示")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


def _recommend_chart(columns: list[str], rows: list[list[Any]]) -> str:
    """简单图表推荐：占比类用饼图，避免与次数共轴看不见。"""
    if not columns or len(columns) < 2 or not rows:
        return "table"
    if any(any(h in str(c).lower() for h in ("占比", "比例", "百分比", "percent", "ratio", "pct")) for c in columns[1:]):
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
    rows = [[row.get(column) for column in columns] for row in dict_rows]
    return {
        "success": True, "question": question, "sql": result.get("sql"),
        "columns": columns, "rows": rows, "row_count": len(rows),
        "truncated": False, "chart_type": _recommend_chart(columns, rows),
        "elapsed_ms": elapsed_ms, "error_type": None, "message": None,
    }


def _error_payload(question: str, elapsed_ms: int, error_type: str, message: str) -> dict:
    return {
        "success": False, "question": question, "sql": None, "columns": [],
        "rows": [], "row_count": 0, "truncated": False, "chart_type": "table",
        "elapsed_ms": elapsed_ms, "error_type": error_type, "message": message,
    }


@app.post("/api/ask")
def ask(body: AskRequest):
    started = time.perf_counter()
    question = body.question.strip()
    try:
        result = graph.invoke({"question": question})
        elapsed = int((time.perf_counter() - started) * 1000)
        return _to_frontend_payload(question, result, elapsed)
    except SQLValidationError:
        elapsed = int((time.perf_counter() - started) * 1000)
        return _error_payload(question, elapsed, "sql_invalid", "生成的查询未通过安全检查，请换一种问法。")
    except Exception:
        elapsed = int((time.perf_counter() - started) * 1000)
        return _error_payload(question, elapsed, "db_error", "查询暂时失败，请稍后重试。")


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
        pass

    llm_ok = bool(os.getenv("DASHSCOPE_API_KEY"))
    return {
        "status": "ok" if db_ok and llm_ok else "degraded",
        "db": db_ok, "llm": llm_ok, "model": "qwen4-max" if llm_ok else None,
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
