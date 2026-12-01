-- ============================================================
-- 智能问数系统 MVP 面试题：数据库初始化脚本
-- 目标环境：MySQL 8
-- 内容：4 张业务表 + 种子数据
--   doc            文献表           40 条
--   app_user       用户表           15 条
--   search_log     检索日志表       5760 条（12 用户 x 12 关键词 x 近 40 天）
--   user_behavior  用户行为表       2400 条（15 用户 x 4 行为类型 x 近 40 天）
-- 说明：
--   1. 时间字段基于导入时的系统时间（NOW()）相对生成，保证
--      「最近 7 天 / 本月 / 上月」类演示问题在任何日期导入后均可演示。
--   2. 若改用 H2 内存库，需将 DATE_SUB / TIMESTAMPADD / CONCAT
--      改写为 H2 对应函数（DATEADD 等），其余语句 H2 兼容。
-- 使用方式（Docker）：
--   docker compose 挂载本文件到 /docker-entrypoint-initdb.d/init.sql，
--   首次启动自动导入；或手动执行：mysql -uroot -p < init.sql
-- ============================================================

-- 清理旧表（按依赖顺序）
DROP TABLE IF EXISTS user_behavior;
DROP TABLE IF EXISTS search_log;
DROP TABLE IF EXISTS app_user;
DROP TABLE IF EXISTS doc;

-- 文献表
CREATE TABLE doc (
  id           BIGINT PRIMARY KEY AUTO_INCREMENT,
  title        VARCHAR(200) NOT NULL,
  authors      VARCHAR(100),
  subject      VARCHAR(50),
  publish_year INT,
  downloads    INT DEFAULT 0,
  citations    INT DEFAULT 0
);

-- 用户表
CREATE TABLE app_user (
  id            BIGINT PRIMARY KEY AUTO_INCREMENT,
  name          VARCHAR(50),
  org           VARCHAR(100),
  user_type     VARCHAR(20),   -- 馆员 / 读者
  register_time DATETIME
);

-- 检索日志表
CREATE TABLE search_log (
  id           BIGINT PRIMARY KEY AUTO_INCREMENT,
  user_id      BIGINT,
  keyword      VARCHAR(100),
  search_type  VARCHAR(20),    -- 题名 / 作者 / 主题 / 全文 / DOI
  result_count INT,
  search_time  DATETIME,
  channel      VARCHAR(20)     -- 网站 / 移动端 / API
);

-- 用户行为表
CREATE TABLE user_behavior (
  id            BIGINT PRIMARY KEY AUTO_INCREMENT,
  user_id       BIGINT,
  behavior_type VARCHAR(20),   -- 检索 / 浏览 / 下载 / 收藏
  target_id     BIGINT,
  ip            VARCHAR(45),
  create_time   DATETIME
);

-- ============ 文献数据（40 条） ============
INSERT INTO doc (id, title, authors, subject, publish_year, downloads, citations) VALUES
(1,  '基于深度学习的医学影像诊断综述', '张伟/李娜', '生物医学', 2021, 5320, 418),
(2,  '数字图书馆用户行为分析与建模', '王强', '图书情报', 2020, 4210, 302),
(3,  '大规模语料库的检索效率优化研究', '李华', '计算机科学', 2022, 3870, 155),
(4,  '知识图谱构建技术综述', '陈静', '计算机科学', 2019, 6120, 890),
(5,  '机器学习在文献计量学中的应用', '刘洋', '图书情报', 2023, 2980, 76),
(6,  '基于语义检索的跨语言文献发现', '赵敏', '计算机科学', 2024, 2450, 35),
(7,  '基因编辑技术的伦理与法律问题', '孙丽', '生物医学', 2018, 1870, 240),
(8,  '量子计算原理与实现进展', '周涛', '物理学', 2021, 1580, 210),
(9,  '高能物理实验中的大数据分析', '吴刚', '物理学', 2020, 1320, 95),
(10, '新型催化剂设计与性能预测', '郑芳', '化学', 2022, 1760, 120),
(11, '纳米材料在能源存储中的应用', '黄健', '化学', 2023, 2090, 88),
(12, '宏观经济政策与创新投入关系研究', '林峰', '经济学', 2021, 980, 64),
(13, '数字化转型对服务业效率的影响', '徐蕾', '经济学', 2024, 870, 12),
(14, '桥梁结构健康监测系统设计', '高翔', '工程学', 2019, 1450, 130),
(15, '可再生能源并网稳定性研究', '罗成', '工程学', 2022, 1230, 67),
(16, '高维数据的降维方法比较', '韩雪', '数学', 2023, 1120, 54),
(17, '随机过程在金融风险中的应用', '唐琳', '数学', 2020, 980, 78),
(18, '深度学习模型的可解释性研究', '宋佳', '计算机科学', 2023, 4150, 260),
(19, '中文问答系统的检索增强方法', '何平', '计算机科学', 2024, 3300, 41),
(20, '科技文献开放获取政策演变', '马宁', '图书情报', 2021, 2100, 150),
(21, '引文网络分析与学术影响力评估', '杨帆', '图书情报', 2022, 2560, 180),
(22, '大语言模型时代的检索系统挑战', '魏东', '计算机科学', 2025, 1890, 9),
(23, '蛋白质结构预测算法进展', '冯雪', '生物医学', 2021, 2780, 320),
(24, '医学知识图谱的构建与应用', '郭涛', '生物医学', 2022, 2310, 145),
(25, '病毒传播动力学建模', '姜楠', '生物医学', 2020, 1650, 210),
(26, '超导材料研究前沿综述', '邵峰', '物理学', 2023, 1410, 60),
(27, '引力波探测数据分析方法', '常远', '物理学', 2024, 980, 18),
(28, '有机发光材料的分子设计', '白洁', '化学', 2021, 1520, 132),
(29, '绿色催化反应路径研究', '崔浩', '化学', 2024, 860, 15),
(30, '碳达峰与产业结构调整研究', '苏晴', '经济学', 2022, 1130, 58),
(31, '数字经济规模测算方法研究', '叶帆', '经济学', 2023, 1290, 44),
(32, '智能建造技术在隧道工程中的应用', '沈波', '工程学', 2023, 1020, 39),
(33, '无人机巡检的路径规划算法', '孟祥', '工程学', 2024, 950, 22),
(34, '偏微分方程数值解法综述', '程远', '数学', 2022, 780, 52),
(35, '组合优化问题的近似算法', '袁晨', '数学', 2021, 860, 90),
(36, '面向数字图书馆的个性化推荐研究', '谢芳', '图书情报', 2023, 2350, 110),
(37, '网络爬虫与学术资源聚合技术', '龚平', '计算机科学', 2020, 1980, 160),
(38, '语义网与本体技术在文献组织中的应用', '罗丹', '图书情报', 2024, 1560, 25),
(39, '机器学习在网络安全入侵检测中的应用', '曹阳', '计算机科学', 2023, 2680, 130),
(40, '期刊评价指标的比较研究', '熊燕', '图书情报', 2025, 720, 5);

-- ============ 用户数据（15 条） ============
INSERT INTO app_user (id, name, org, user_type, register_time) VALUES
(1,  '刘志强', '中国科学院文献情报中心',   '馆员', '2023-03-15 09:00:00'),
(2,  '王晓梅', '北京大学',               '读者', '2024-01-20 10:30:00'),
(3,  '张建国', '清华大学',               '读者', '2023-11-05 14:20:00'),
(4,  '李秀英', '国家图书馆',             '馆员', '2022-06-18 08:45:00'),
(5,  '陈志远', '复旦大学',               '读者', '2024-05-12 16:10:00'),
(6,  '赵雪梅', '上海交通大学',           '读者', '2023-09-08 11:05:00'),
(7,  '孙宏伟', '浙江大学',               '读者', '2024-07-01 09:40:00'),
(8,  '周丽娟', '中国农业大学',           '读者', '2023-04-22 13:25:00'),
(9,  '吴启明', '北京协和医院',           '读者', '2024-02-14 15:50:00'),
(10, '郑晓东', '华为技术有限公司',       '读者', '2023-08-30 10:15:00'),
(11, '王芳',   '中国科学技术信息研究所', '馆员', '2022-10-09 09:30:00'),
(12, '高远',   '武汉大学',               '读者', '2024-03-27 17:05:00'),
(13, '何静',   '四川大学',               '读者', '2023-12-15 08:55:00'),
(14, '曹磊',   '腾讯科技（北京）有限公司', '读者', '2024-06-08 14:35:00'),
(15, '冯婷',   '中国科学院大学',         '读者', '2023-05-19 11:45:00');

-- ============ 检索日志（近 40 天，按天生成，覆盖最近 7 天 / 本月 / 上月） ============
-- [修改说明] 原始脚本写的是 `WITH RECURSIVE ... INSERT INTO ... SELECT ...`，
-- 这在 MySQL 中是非法语法（MySQL 要求 WITH 出现在 INSERT ... 之后）。
-- 实测在 MySQL 8.4 上报：
--   ERROR 1064 at line 128: ... for the right syntax to use near 'INSERT INTO search_log ...'
-- 后果是 search_log / user_behavior 两张表建出来但没有数据。
-- 这里改为 `INSERT INTO ... WITH ... SELECT ...`，语义完全不变。
INSERT INTO search_log (user_id, keyword, search_type, result_count, search_time, channel)
WITH RECURSIVE day_off AS (SELECT 0 AS n UNION ALL SELECT n + 1 FROM day_off WHERE n < 39)
SELECT
  u.id,
  k.kw,
  k.st,
  k.rc,
  TIMESTAMPADD(HOUR, MOD(u.id + k.rn + d.n, 14), DATE_SUB(NOW(), INTERVAL d.n DAY)),
  k.ch
FROM (SELECT id FROM app_user WHERE id <= 12) u
CROSS JOIN (
  SELECT kw, st, rc, ch, ROW_NUMBER() OVER (ORDER BY kw) AS rn
  FROM (
    SELECT '机器学习' AS kw, '主题' AS st, 245 AS rc, '网站' AS ch
    UNION ALL SELECT '数字图书馆', '题名', 189, '网站'
    UNION ALL SELECT '深度学习', '主题', 312, '移动端'
    UNION ALL SELECT '知识图谱', '主题', 178, '网站'
    UNION ALL SELECT '文献计量', '题名', 96, 'API'
    UNION ALL SELECT '人工智能', '全文', 428, '网站'
    UNION ALL SELECT '大数据', '主题', 265, '移动端'
    UNION ALL SELECT '基因编辑', '题名', 54, '网站'
    UNION ALL SELECT '量子计算', '主题', 87, '网站'
    UNION ALL SELECT '语义检索', '题名', 132, 'API'
    UNION ALL SELECT '网络安全', '主题', 201, '移动端'
    UNION ALL SELECT '数据库', '全文', 344, '网站'
  ) kw
) k
CROSS JOIN day_off d;

-- ============ 用户行为（近 40 天，覆盖检索 / 浏览 / 下载 / 收藏） ============
-- [修改说明] 同上，修正 INSERT ... WITH ... SELECT 的语法顺序。
INSERT INTO user_behavior (user_id, behavior_type, target_id, ip, create_time)
WITH RECURSIVE day_off AS (SELECT 0 AS n UNION ALL SELECT n + 1 FROM day_off WHERE n < 39)
SELECT
  u.id,
  b.bt,
  MOD(u.id + d.n * 7, 40) + 1,
  CONCAT('192.168.', MOD(u.id, 5), '.', MOD(u.id * 31 + d.n * 17, 250) + 2),
  TIMESTAMPADD(HOUR, MOD(u.id + d.n, 16), DATE_SUB(NOW(), INTERVAL d.n DAY))
FROM (SELECT id FROM app_user) u
CROSS JOIN (
  SELECT '检索' AS bt
  UNION ALL SELECT '浏览'
  UNION ALL SELECT '下载'
  UNION ALL SELECT '收藏'
) b
CROSS JOIN day_off d;

-- ============ 索引 ============
CREATE INDEX idx_doc_year         ON doc (publish_year);
CREATE INDEX idx_doc_subject      ON doc (subject);
CREATE INDEX idx_search_time      ON search_log (search_time);
CREATE INDEX idx_search_user      ON search_log (user_id);
CREATE INDEX idx_behavior_time    ON user_behavior (create_time);
CREATE INDEX idx_behavior_type    ON user_behavior (behavior_type);
CREATE INDEX idx_behavior_user    ON user_behavior (user_id);
