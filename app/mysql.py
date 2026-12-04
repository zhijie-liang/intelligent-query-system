"""MySQL：连接工具 +（可选）运行官方初始化脚本。"""

import os
import re
from pathlib import Path

import pymysql
from pymysql.cursors import DictCursor
from dotenv import load_dotenv

SQL_FILE = Path(__file__).resolve().parent.parent / "智能问数系统-数据库初始化脚本.sql"
load_dotenv(SQL_FILE.parent / ".env")

host = os.environ.get("MYSQL_HOST", "47.99.120.222")
port = int(os.environ.get("MYSQL_PORT", "3306"))
user = os.environ.get("MYSQL_USER", "intelligent_query_ro")
password = os.environ.get("MYSQL_PASSWORD", "")
database = os.environ.get("MYSQL_DATABASE", "intelligent_query_system")


def get_connection():
    """返回业务库连接（DictCursor + utf8mb4）。"""
    if not password:
        raise RuntimeError("缺少 MYSQL_PASSWORD，请配置只读数据库账号")
    return pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        cursorclass=DictCursor,
        connect_timeout=5,
    )


def split_sql(script: str) -> list[str]:
    """按分号拆语句；忽略注释；不拆开字符串里的分号。"""
    script = re.sub(r"/\*.*?\*/", "", script, flags=re.S)
    lines = []
    for line in script.splitlines():
        if "--" in line:
            in_str = False
            out = []
            i = 0
            while i < len(line):
                ch = line[i]
                if ch == "'" and not in_str:
                    in_str = True
                    out.append(ch)
                elif ch == "'" and in_str:
                    in_str = False
                    out.append(ch)
                elif ch == "-" and not in_str and i + 1 < len(line) and line[i + 1] == "-":
                    break
                else:
                    out.append(ch)
                i += 1
            line = "".join(out)
        lines.append(line)
    text = "\n".join(lines)

    stmts = []
    buf = []
    in_str = False
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "'" and not in_str:
            in_str = True
            buf.append(ch)
        elif ch == "'" and in_str:
            if i + 1 < len(text) and text[i + 1] == "'":
                buf.append("''")
                i += 2
                continue
            in_str = False
            buf.append(ch)
        elif ch == ";" and not in_str:
            stmt = "".join(buf).strip()
            if stmt:
                stmts.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
    return stmts


def run_init() -> None:
    """建库并执行官方初始化脚本。"""
    admin_user = os.environ.get("MYSQL_ADMIN_USER")
    admin_password = os.environ.get("MYSQL_ADMIN_PASSWORD")
    if not admin_user or not admin_password:
        raise RuntimeError(
            "初始化数据库需要单独设置 MYSQL_ADMIN_USER 和 MYSQL_ADMIN_PASSWORD"
        )

    db = pymysql.connect(
        host=os.environ.get("MYSQL_ADMIN_HOST", host),
        port=int(os.environ.get("MYSQL_ADMIN_PORT", str(port))),
        user=admin_user,
        password=admin_password,
        charset="utf8mb4",
        connect_timeout=5,
    )
    cursor = db.cursor()

    cursor.execute(
        f"CREATE DATABASE IF NOT EXISTS `{database}` "
        "DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    cursor.execute(f"USE `{database}`")
    print(f"已连接并使用库：{database}")

    sql_text = SQL_FILE.read_text(encoding="utf-8")
    statements = split_sql(sql_text)
    print(f"读取脚本：{SQL_FILE}（共 {len(statements)} 条语句）")

    for idx, stmt in enumerate(statements, 1):
        preview = " ".join(stmt.split())[:80]
        try:
            cursor.execute(stmt)
            print(f"[{idx}/{len(statements)}] OK  {preview}")
        except Exception as exc:
            print(f"[{idx}/{len(statements)}] FAIL {preview}")
            print(f"  错误：{exc}")
            raise

    db.commit()
    cursor.close()
    db.close()
    print("初始化完成")


if __name__ == "__main__":
    run_init()
