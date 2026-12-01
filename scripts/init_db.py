"""数据库初始化：重建数据并配置只读账号。

为什么需要这个脚本（而不是用 docker-entrypoint-initdb.d 自动导入）：
    官方 mysql 镜像的 entrypoint 执行 .sql 时，用的是默认客户端字符集 latin1。
    中文会在【写入阶段】被转坏（"生物医学" -> "ç”Ÿç‰©åŒ»å­¦"），
    这是入库即损坏，读取端修不回来。
    必须用 `mysql --default-character-set=utf8mb4` 显式导入。

    顺带一个发现：Windows PowerShell 5.1 按 ANSI 代码页读取 .ps1 文件，
    脚本里的中文注释会导致语法解析失败。所以这里用 Python 实现。

本脚本做三件事：
    1. 用 utf8mb4 导入 app/db/init.sql（建表 + 灌种子数据）
    2. 执行 app/db/grant_readonly.sql（把应用账号降为只读）
    3. 自检：行数、中文编码、最终权限

用法：
    python scripts/init_db.py             # 仅重新导入数据（容器已在运行）
    python scripts/init_db.py --recreate  # 删除数据目录并重建容器后再导入
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTAINER = "nlsql-mysql"
DB_NAME = "intelligent_query_system"
ROOT_PASSWORD = "123456"

MYSQL_BASE = [
    "docker", "exec", "-i", CONTAINER,
    "mysql", "-uroot", f"-p{ROOT_PASSWORD}",
    "--default-character-set=utf8mb4",
]


def _clean(output: str) -> str:
    """去掉 mysql 客户端关于密码出现在命令行的警告。"""
    return "\n".join(line for line in output.splitlines() if "Using a password" not in line)


def wait_healthy(timeout: int = 180) -> None:
    """等待容器 healthcheck 通过。"""
    print("等待 MySQL 就绪", end="", flush=True)
    deadline = time.time() + timeout
    while time.time() < deadline:
        proc = subprocess.run(
            ["docker", "inspect", "--format", "{{.State.Health.Status}}", CONTAINER],
            capture_output=True, text=True,
        )
        if proc.stdout.strip() == "healthy":
            print(" -> 就绪")
            return
        print(".", end="", flush=True)
        time.sleep(3)
    raise RuntimeError(f"MySQL 在 {timeout} 秒内未就绪")


def run_sql_file(sql_file: Path) -> None:
    """以 utf8mb4 导入一个 SQL 文件。"""
    if not sql_file.exists():
        raise FileNotFoundError(f"找不到 SQL 文件: {sql_file}")
    proc = subprocess.run(
        MYSQL_BASE + ["-D", DB_NAME],
        input=sql_file.read_text(encoding="utf-8"),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    output = _clean((proc.stdout or "") + (proc.stderr or ""))
    if proc.returncode != 0:
        raise RuntimeError(f"导入 {sql_file.name} 失败:\n{output}")
    if output.strip():
        print(output)


def query(sql: str) -> str:
    """执行一条查询并返回表格文本，便于人工核对。"""
    proc = subprocess.run(
        MYSQL_BASE + ["-D", DB_NAME, "-t", "-e", sql],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return _clean((proc.stdout or "") + (proc.stderr or ""))


def recreate() -> None:
    """删除数据目录并重建容器（种子数据会重新按当前时间生成）。"""
    import shutil

    print("== 重建容器与数据目录 ==")
    subprocess.run(["docker", "compose", "-p", "intelligent-query-system", "down", "-v"],
                   cwd=ROOT, capture_output=True)
    data_dir = ROOT / ".data" / "mysql"
    if data_dir.exists():
        shutil.rmtree(data_dir, ignore_errors=True)
    subprocess.run(["docker", "compose", "-p", "intelligent-query-system", "up", "-d"],
                   cwd=ROOT, capture_output=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="初始化智能问数数据库")
    parser.add_argument("--recreate", action="store_true", help="删除数据目录并重建容器")
    args = parser.parse_args()

    if args.recreate:
        recreate()

    wait_healthy()

    print("== 导入业务数据 (utf8mb4) ==")
    run_sql_file(ROOT / "app" / "db" / "init.sql")

    print("== 配置只读账号 ==")
    run_sql_file(ROOT / "app" / "db" / "grant_readonly.sql")

    print("== 自检 ==")
    print(query(
        "SELECT 'doc' AS 表名, COUNT(*) AS 行数 FROM doc "
        "UNION ALL SELECT 'app_user', COUNT(*) FROM app_user "
        "UNION ALL SELECT 'search_log', COUNT(*) FROM search_log "
        "UNION ALL SELECT 'user_behavior', COUNT(*) FROM user_behavior;"
    ))
    print(query(
        "SELECT title AS 标题, subject AS 学科 FROM doc WHERE id = 1;"
    ))
    print(query("SHOW GRANTS FOR 'lzj'@'%';"))

    print("\n完成。若「学科」显示为中文（生物医学）则编码正确；")
    print("若权限只显示 SELECT，则只读约束生效。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
