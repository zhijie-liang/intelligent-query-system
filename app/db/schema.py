"""数据库 Schema 描述——提示词上下文的唯一来源。

单独成层的原因：让"模型能看到什么"成为可评审、可测试的工程资产，
而不是把建表语句硬塞进提示词。后续加表、加字段只改这一个文件。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Column:
    """一个字段。enum 记录枚举取值，这是模型最需要、而建表语句最缺的信息。"""

    name: str
    type: str
    desc: str
    enum: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Table:
    """一张表。"""

    name: str
    comment: str
    columns: tuple[Column, ...]

    def to_prompt(self) -> str:
        """渲染成给大模型看的文本。"""
        lines = [f"表 {self.name} —— {self.comment}"]
        for col in self.columns:
            suffix = f"（取值：{'/'.join(col.enum)}）" if col.enum else ""
            lines.append(f"  - {col.name} {col.type}: {col.desc}{suffix}")
        return "\n".join(lines)


TABLES: tuple[Table, ...] = (
    Table(
        name="doc",
        comment="文献表，一条记录一篇文献",
        columns=(
            Column("id", "BIGINT", "文献ID，主键"),
            Column("title", "VARCHAR(200)", "文献标题"),
            Column("authors", "VARCHAR(100)", "作者，多作者用 / 分隔"),
            Column("subject", "VARCHAR(50)", "学科"),
            Column("publish_year", "INT", "出版年份（整数，如 2024），不是日期"),
            Column("downloads", "INT", "累计下载量"),
            Column("citations", "INT", "累计被引次数"),
        ),
    ),
    Table(
        name="app_user",
        comment="用户表",
        columns=(
            Column("id", "BIGINT", "用户ID，主键"),
            Column("name", "VARCHAR(50)", "用户名"),
            Column("org", "VARCHAR(100)", "所属机构"),
            Column("user_type", "VARCHAR(20)", "用户类型", ("馆员", "读者")),
            Column("register_time", "DATETIME", "注册时间"),
        ),
    ),
    Table(
        name="search_log",
        comment="检索日志表，一条记录一次检索",
        columns=(
            Column("id", "BIGINT", "日志ID，主键"),
            Column("user_id", "BIGINT", "检索用户ID，关联 app_user.id"),
            Column("keyword", "VARCHAR(100)", "检索关键词"),
            Column("search_type", "VARCHAR(20)", "检索类型", ("题名", "作者", "主题", "全文", "DOI")),
            Column("result_count", "INT", "该次检索的结果条数"),
            Column("search_time", "DATETIME", "检索发生时间"),
            Column("channel", "VARCHAR(20)", "检索渠道", ("网站", "移动端", "API")),
        ),
    ),
    Table(
        name="user_behavior",
        comment="用户行为表，一条记录一次用户行为",
        columns=(
            Column("id", "BIGINT", "行为ID，主键"),
            Column("user_id", "BIGINT", "用户ID，关联 app_user.id"),
            Column("behavior_type", "VARCHAR(20)", "行为类型", ("检索", "浏览", "下载", "收藏")),
            Column("target_id", "BIGINT", "行为目标ID，浏览/下载/收藏 时指向 doc.id"),
            Column("ip", "VARCHAR(45)", "IP 地址"),
            Column("create_time", "DATETIME", "行为发生时间"),
        ),
    ),
)

RELATIONS: tuple[str, ...] = (
    "search_log.user_id = app_user.id",
    "user_behavior.user_id = app_user.id",
    "user_behavior.target_id = doc.id（仅当 behavior_type 为 浏览/下载/收藏 时）",
)


def schema_for_prompt() -> str:
    """渲染完整 Schema 文本，供提示词使用。"""
    parts = [table.to_prompt() for table in TABLES]
    parts.append("表间关系：")
    parts.extend(f"  - {rel}" for rel in RELATIONS)
    return "\n".join(parts)


def table_names() -> list[str]:
    """表名白名单，供 SQL 安全校验层使用。"""
    return [table.name for table in TABLES]


__all__ = ["Column", "Table", "TABLES", "RELATIONS", "schema_for_prompt", "table_names"]