#!/bin/sh
set -eu

case "${MYSQL_READONLY_USER:-}" in
  ""|*[!A-Za-z0-9_]*) echo "MYSQL_READONLY_USER 格式无效" >&2; exit 1 ;;
esac
case "${MYSQL_READONLY_PASSWORD:-}" in
  ""|*[!A-Za-z0-9_-]*) echo "MYSQL_READONLY_PASSWORD 格式无效" >&2; exit 1 ;;
esac
case "${MYSQL_DATABASE:-}" in
  ""|*[!A-Za-z0-9_]*) echo "MYSQL_DATABASE 格式无效" >&2; exit 1 ;;
esac

mysql --protocol=socket -uroot -p"${MYSQL_ROOT_PASSWORD}" <<SQL
CREATE USER IF NOT EXISTS '${MYSQL_READONLY_USER}'@'%' IDENTIFIED BY '${MYSQL_READONLY_PASSWORD}';
GRANT SELECT ON \`${MYSQL_DATABASE}\`.* TO '${MYSQL_READONLY_USER}'@'%';
SQL
