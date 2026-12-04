"""Validate model-generated SQL and enforce application-level query limits."""

from __future__ import annotations

from copy import deepcopy

from sqlglot import exp, parse
from sqlglot.errors import SqlglotError


class SQLValidationError(ValueError):
    """Raised when generated SQL is outside the application's read-only scope."""


ALLOWED_TABLES = {"doc", "app_user", "search_log", "user_behavior"}
TIME_COLUMNS = {
    "app_user": "register_time",
    "search_log": "search_time",
    "user_behavior": "create_time",
}
COLUMN_LABELS = {
    "title": "文献标题",
    "authors": "作者",
    "subject": "学科",
    "publish_year": "发表年份",
    "downloads": "下载量",
    "citations": "被引次数",
    "name": "用户姓名",
    "org": "机构",
    "user_type": "用户类型",
    "register_time": "注册时间",
    "keyword": "检索词",
    "search_type": "检索类型",
    "result_count": "结果数量",
    "search_time": "检索时间",
    "channel": "检索渠道",
    "behavior_type": "行为类型",
    "target_id": "目标编号",
    "create_time": "行为时间",
}


def _projection_label(projection: exp.Expression, tables: set[str]) -> str | None:
    expression = projection.this if isinstance(projection, exp.Alias) else projection
    if isinstance(expression, exp.Column):
        return COLUMN_LABELS.get(expression.name.lower())

    if isinstance(expression, exp.Count):
        argument = expression.this
        if isinstance(argument, exp.Distinct):
            columns = list(argument.find_all(exp.Column))
            if columns and columns[0].name.lower() == "user_id":
                return "用户数"
        if "search_log" in tables:
            return "检索次数"
        if "user_behavior" in tables:
            return "行为次数"
        if "app_user" in tables:
            return "用户数量"
        return "文献数量" if "doc" in tables else "数量"

    for aggregate in (exp.Avg, exp.Sum, exp.Max, exp.Min):
        if isinstance(expression, aggregate) and isinstance(expression.this, exp.Column):
            column_label = COLUMN_LABELS.get(expression.this.name.lower())
            if column_label:
                if aggregate is exp.Avg:
                    return f"平均{column_label}"
                if aggregate is exp.Sum:
                    return f"{column_label[:-1]}总量" if column_label.endswith("量") else f"{column_label}总数"
                if aggregate is exp.Max:
                    return f"最高{column_label}"
                return f"最低{column_label}"
    return None


def _normalize_projection_aliases(root: exp.Expression) -> None:
    selects = [root] if isinstance(root, exp.Select) else list(root.find_all(exp.Select))
    for select in selects:
        tables = {table.name.lower() for table in select.find_all(exp.Table)}
        renamed_aliases: dict[str, str] = {}
        for projection in select.expressions:
            label = _projection_label(projection, tables)
            if not label:
                continue
            if isinstance(projection, exp.Alias):
                old_alias = projection.alias
                if old_alias and old_alias.lower() != label.lower():
                    renamed_aliases[old_alias.lower()] = label
                projection.set("alias", exp.to_identifier(label, quoted=True))
            else:
                projection.replace(exp.alias_(projection.copy(), label, quoted=True))

        for clause_name in ("order", "group", "having"):
            clause = select.args.get(clause_name)
            if clause is None:
                continue
            for column in list(clause.find_all(exp.Column)):
                if not column.table and column.name.lower() in renamed_aliases:
                    column.replace(
                        exp.column(renamed_aliases[column.name.lower()], quoted=True)
                    )


def _exclude_future_rows(root: exp.Expression) -> None:
    for table in list(root.find_all(exp.Table)):
        time_column = TIME_COLUMNS.get(table.name.lower())
        if not time_column:
            continue

        inner_table = table.copy()
        inner_table.set("alias", None)
        filtered_select = exp.select("*").from_(inner_table).where(
            exp.LTE(
                this=exp.column(time_column),
                expression=exp.CurrentTimestamp(),
            )
        )
        alias = deepcopy(table.args.get("alias")) or exp.TableAlias(
            this=table.this.copy()
        )
        table.replace(exp.Subquery(this=filtered_select, alias=alias))


def validate_sql(sql: str) -> str:
    """Allow one read-only SELECT over approved tables and normalize its output."""
    if not isinstance(sql, str) or not sql.strip():
        raise SQLValidationError("SQL 为空")

    try:
        statements = parse(sql, read="mysql")
    except SqlglotError as exc:
        raise SQLValidationError("SQL 无法解析") from exc

    if len(statements) != 1 or statements[0] is None:
        raise SQLValidationError("只允许执行一条查询")

    root = statements[0]
    if not isinstance(root, exp.Query) or not any(root.find_all(exp.Select)):
        raise SQLValidationError("只允许执行只读查询")

    cte_names = {
        cte.alias_or_name.lower()
        for cte in root.find_all(exp.CTE)
        if cte.alias_or_name
    }
    for table in root.find_all(exp.Table):
        name = table.name.lower()
        if name not in ALLOWED_TABLES and name not in cte_names:
            raise SQLValidationError(f"不允许查询数据表：{name}")

    if not any(table.name.lower() in ALLOWED_TABLES for table in root.find_all(exp.Table)):
        raise SQLValidationError("查询必须读取业务数据表")

    for select in root.find_all(exp.Select):
        if select.args.get("into") or select.args.get("locks"):
            raise SQLValidationError("不允许导出文件或锁定数据")

    for function in root.find_all(exp.Anonymous):
        if function.name.upper() in {"SLEEP", "BENCHMARK", "LOAD_FILE", "GET_LOCK", "RELEASE_LOCK"}:
            raise SQLValidationError("查询包含不允许的函数")

    _exclude_future_rows(root)
    _normalize_projection_aliases(root)
    return root.sql(dialect="mysql")
