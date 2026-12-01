"""SQL 安全校验层（Guard）。

大模型生成的 SQL 落库执行前的应用层防线。校验顺序：
非空 → 单条语句 → SELECT/WITH 开头 → 无危险关键字/函数 → 表白名单 → 自动补 LIMIT

与数据库只读账号构成双层防护：
  本层防"误操作"并给出友好提示，账号层防"原理性绕过"。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.db.schema import table_names

# 危险关键字：出现即拒绝
_FORBIDDEN_KEYWORDS: tuple[str, ...] = (
    "INSERT", "UPDATE", "DELETE", "REPLACE", "MERGE",
    "DROP", "ALTER", "TRUNCATE", "CREATE", "RENAME",
    "GRANT", "REVOKE", "SET", "USE", "CALL", "EXEC",
    "LOCK", "UNLOCK", "HANDLER", "LOAD", "OUTFILE", "DUMPFILE",
    "INTO", "SLEEP", "BENCHMARK", "LOAD_FILE", "SHUTDOWN", "KILL",
)

# 组合型危险用法，用正则单独判断更准确
_DANGEROUS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\binto\s+(outfile|dumpfile)\b", re.IGNORECASE),
    re.compile(r"\bload_file\s*\(", re.IGNORECASE),
    re.compile(r"\binto\s+@", re.IGNORECASE),
    re.compile(r"\b(updatexml|extractvalue)\s*\(", re.IGNORECASE),
)

_ALLOWED_STARTS: tuple[str, ...] = ("SELECT", "WITH")

# 提取查询引用到的表名
_TABLE_REF_PATTERN = re.compile(r"\b(?:from|join)\s+([`\w.]+)", re.IGNORECASE)

# CTE 定义：WITH [RECURSIVE] name AS ( ... ) [, name2 AS ( ... ) ]
_CTE_PATTERN = re.compile(
    r"(?:\bwith(?:\s+recursive)?|,)\s*([`\w]+)\s*(?:\([^)]*\)\s*)?as\s*\(",
    re.IGNORECASE,
)


class SQLGuardError(ValueError):
    """SQL 未通过安全校验。"""


@dataclass(frozen=True)
class GuardResult:
    """校验结果。"""

    sql: str
    used_tables: tuple[str, ...]
    limit_appended: bool


def strip_code_fence(text: str) -> str:
    """剥离模型返回里的 ```sql 代码块与前后解释文字。"""
    if not text:
        return ""
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    return fenced.group(1).strip() if fenced else text.strip()


def normalize(sql: str) -> str:
    """规范化：去代码块、去末尾分号、压缩空白。"""
    sql = strip_code_fence(sql).replace("\r\n", "\n").strip()
    sql = sql.rstrip().rstrip(";").strip()
    sql = re.sub(r"[ \t]+", " ", sql)
    return re.sub(r"\n{2,}", "\n", sql)


def _drop_literals(sql: str) -> str:
    """把字符串字面量替换成空串。

    关键：避免 WHERE keyword = 'a;b' 里的分号被误判成多语句，
    也避免 'SELECT' 这样的普通文本被当成关键字误拒。
    """
    return re.sub(r"'(?:[^'\\]|\\.)*'", "''", sql)


def _extract_cte_names(sql: str) -> set[str]:
    """提取 WITH 子句定义的 CTE 临时表名。

    CTE 名不是物理表，不能拿去和白名单比对，
    否则合法的 WITH 查询会被误判为"引用了未知表"。
    """
    if not re.match(r"\s*with\b", sql, re.IGNORECASE):
        return set()
    return {m.group(1).strip("`").lower() for m in _CTE_PATTERN.finditer(sql)}


def guard_sql(raw_sql: str, max_rows: int) -> GuardResult:
    """校验并规范化 SQL。

    Args:
        raw_sql: 大模型返回的原始文本（可能带代码块、解释、分号）。
        max_rows: 模型未写 LIMIT 时自动追加的最大行数。

    Raises:
        SQLGuardError: 未通过校验。
    """
    sql = normalize(raw_sql)
    if not sql:
        raise SQLGuardError("SQL 为空")

    # 1. 单条语句
    if ";" in _drop_literals(sql):
        raise SQLGuardError("只允许单条查询语句，检测到多条语句或内联分号")

    # 2. 必须只读查询开头
    if not sql.lstrip("( \n").upper().startswith(_ALLOWED_STARTS):
        raise SQLGuardError("只允许只读查询（SELECT / WITH 开头）")

    # 3. 危险关键字与函数
    body = _drop_literals(sql)
    upper = body.upper()
    for keyword in _FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{keyword}\b", upper):
            raise SQLGuardError(f"检测到禁止的关键字: {keyword}")
    for pattern in _DANGEROUS_PATTERNS:
        if pattern.search(body):
            raise SQLGuardError("检测到危险的函数或导出操作")

    # 4. 表白名单
    allowed = set(table_names())
    cte_names = _extract_cte_names(sql)
    used: list[str] = []
    for match in _TABLE_REF_PATTERN.finditer(body):
        name = match.group(1).strip("`").lower().split(".")[-1]
        if name in cte_names:
            continue
        if name not in allowed:
            raise SQLGuardError(f"引用了未知的表: {name}")
        if name not in used:
            used.append(name)
    if not used:
        raise SQLGuardError("未能识别查询引用的表，疑似非法语句")

    # 5. 自动补 LIMIT，防止全表大结果集拖垮前端
    limit_appended = False
    if re.search(r"\blimit\s+\d+", sql, re.IGNORECASE) is None:
        sql = f"{sql}\nLIMIT {max_rows}"
        limit_appended = True

    return GuardResult(sql=sql, used_tables=tuple(used), limit_appended=limit_appended)


__all__ = [
    "SQLGuardError",
    "GuardResult",
    "guard_sql",
    "normalize",
    "strip_code_fence",
]