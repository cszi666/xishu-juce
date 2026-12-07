# -*- coding: utf-8 -*-
"""在 Navicat 或 mysql 命令行里执行本文件，即可建出 SQLens 的元数据库。

    CREATE DATABASE sqlens DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;
    SOURCE deploy/mysql/schema.sql;

表结构与 app/store.py 中的 _DDL_MYSQL 完全一致——改了这边要同步改那边，
或者直接运行 `python scripts/init_mysql.py` 让代码自己建表。
"""

CREATE DATABASE IF NOT EXISTS `sqlens`
    DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE `sqlens`;

-- 数据源：一次上传对应一行，profile_json 保存字段剖析结果
CREATE TABLE IF NOT EXISTS `datasource` (
    `id`            VARCHAR(32)  NOT NULL COMMENT '主键，ds_ 前缀',
    `name`          VARCHAR(255) NOT NULL COMMENT '展示名，通常是上传的文件名',
    `filename`      VARCHAR(255) NOT NULL COMMENT '原始文件名',
    `db_path`       VARCHAR(512) NOT NULL COMMENT 'DuckDB 文件路径',
    `profile_json`  LONGTEXT     NOT NULL COMMENT '字段类型/空值率/基数/样例值',
    `created_at`    DOUBLE       NOT NULL COMMENT 'Unix 时间戳',
    PRIMARY KEY (`id`),
    KEY `idx_ds_created` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='数据源登记表';

-- 轨迹：一条提问一行，steps_json 保存“检索→生成→校验→执行”每步耗时
CREATE TABLE IF NOT EXISTS `trace` (
    `trace_id`      VARCHAR(32)   NOT NULL COMMENT '主键，tr_ 前缀',
    `datasource_id` VARCHAR(32)   NOT NULL COMMENT '外键：datasource.id',
    `question`      VARCHAR(1000) NOT NULL COMMENT '用户的中文提问',
    `sql_text`      LONGTEXT      NULL     COMMENT '最终执行的 SQL',
    `status`        VARCHAR(16)   NOT NULL COMMENT 'ok / failed',
    `latency_ms`    INT           NULL     COMMENT '端到端耗时',
    `tokens_json`   TEXT          NULL     COMMENT '{"prompt":..,"completion":..}',
    `cost_usd`      DOUBLE        NULL     COMMENT '按单价估算的费用',
    `steps_json`    LONGTEXT      NOT NULL COMMENT '各阶段轨迹',
    `created_at`    DOUBLE        NOT NULL,
    PRIMARY KEY (`trace_id`),
    KEY `idx_trace_ds` (`datasource_id`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='执行轨迹表';

-- 评测：一次评测一行，report_json 保存准确率、分组指标与失败用例
CREATE TABLE IF NOT EXISTS `eval_run` (
    `run_id`        VARCHAR(32) NOT NULL COMMENT '主键，ev_ 前缀',
    `datasource_id` VARCHAR(32) NOT NULL,
    `status`        VARCHAR(16) NOT NULL COMMENT 'running / done / failed',
    `report_json`   LONGTEXT    NULL     COMMENT '评测报告',
    `created_at`    DOUBLE      NOT NULL,
    `updated_at`    DOUBLE      NOT NULL,
    PRIMARY KEY (`run_id`),
    KEY `idx_eval_ds` (`datasource_id`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='评测运行表';

-- 给本应用用的最小权限账号（按需执行，密码自行替换）
-- CREATE USER IF NOT EXISTS 'sqlens'@'127.0.0.1' IDENTIFIED BY 'change-me';
-- GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX ON sqlens.* TO 'sqlens'@'127.0.0.1';
-- FLUSH PRIVILEGES;
