-- ============================================================
-- 只读账号授权（在 init.sql 建表与灌数据之后执行）
--
-- 目的：应用层用只读账号连接，从数据库层面保证"只能查、不能改"。
--       这是自然语言生成 SQL 场景下的最后一道防线——
--       即使提示词注入或模型幻觉产出了写操作，也会被数据库拒绝。
--
-- 【坑 1：GRANT 是叠加，不是替换】
--   官方 mysql 镜像通过 MYSQL_USER / MYSQL_PASSWORD 创建的账号，
--   会自动获得 `GRANT ALL PRIVILEGES ON <库名>.*`。
--   因此只写 GRANT SELECT 是【无效的】，必须在授权前先 REVOKE ALL，
--   否则只读防线形同虚设。这个问题只有真正执行一次写操作才会暴露。
--
-- 【坑 2：库名中的下划线是通配符】
--   在 GRANT / REVOKE 语句里，库名支持通配符：
--     _  匹配任意单个字符
--     %  匹配任意多个字符
--   本项目库名 intelligent_query_system 含两个下划线，
--   若直接写 `intelligent_query_system`，它并不等于字面量，
--   会导致 REVOKE 找不到目标并报：
--     ERROR 1141 (42000): There is no such grant defined for user 'lzj' on host '%'
--   镜像自身创建的是转义形式 `intelligent\_query\_system`。
--   因此这里必须对下划线做转义（\_），才能精确匹配该库。
-- ============================================================

-- 1. 先收回镜像自动授予的全部库内权限（注意库名中的 \_ 转义）
REVOKE ALL PRIVILEGES ON `intelligent\_query\_system`.* FROM 'lzj'@'%';

-- 2. 只授予 SELECT
GRANT SELECT ON `intelligent\_query\_system`.* TO 'lzj'@'%';
FLUSH PRIVILEGES;

-- 3. 打印最终权限，便于启动时人工确认（应只剩 SELECT）
SELECT
  GRANTEE,
  TABLE_SCHEMA,
  GROUP_CONCAT(PRIVILEGE_TYPE) AS privileges
FROM information_schema.SCHEMA_PRIVILEGES
WHERE GRANTEE LIKE '%lzj%'
GROUP BY GRANTEE, TABLE_SCHEMA;
