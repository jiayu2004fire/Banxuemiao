-- ============================================================
-- 小学英语辅导智能体 · 数据库结构
-- 执行方式：mysql -u root -p < database/schema.sql
-- 或者直接运行：python -m database.migrate
-- ============================================================

CREATE DATABASE IF NOT EXISTS `english_agent`
    DEFAULT CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE `english_agent`;

-- ------------------------------------------------------------
-- 1. 用户表：登录账号（手机号）+ 密码哈希
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `users` (
    `id`            INT          NOT NULL AUTO_INCREMENT,
    `phone`         VARCHAR(20)  NOT NULL COMMENT '登录手机号',
    `password_hash` VARCHAR(255) NOT NULL COMMENT 'werkzeug 生成的密码哈希',
    `nickname`      VARCHAR(50)  DEFAULT NULL,
    `created_at`    DATETIME     DEFAULT CURRENT_TIMESTAMP,
    `last_login_at` DATETIME     DEFAULT NULL,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_phone` (`phone`)
) ENGINE = InnoDB
  DEFAULT CHARSET = utf8mb4
  COLLATE = utf8mb4_unicode_ci COMMENT ='用户账号';

-- ------------------------------------------------------------
-- 2. 学生资料表：一个账号对应一份学习档案（年级 / 英语水平）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `students` (
    `id`            INT         NOT NULL AUTO_INCREMENT,
    `user_id`       INT         DEFAULT NULL COMMENT '关联 users.id',
    `name`          VARCHAR(50) NOT NULL,
    `grade`         VARCHAR(20) NOT NULL COMMENT '年级，例如 三年级',
    `english_level` VARCHAR(30) DEFAULT '初级',
    `created_at`    DATETIME    DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_student_user` (`user_id`),
    CONSTRAINT `fk_student_user` FOREIGN KEY (`user_id`)
        REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB
  DEFAULT CHARSET = utf8mb4
  COLLATE = utf8mb4_unicode_ci COMMENT ='学生档案';

-- ------------------------------------------------------------
-- 3. 会话表：一段连续对话（一个浏览器窗口 = 一次会话）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `conversations` (
    `id`         INT          NOT NULL AUTO_INCREMENT,
    `user_id`    INT          NOT NULL,
    `session_id` VARCHAR(64)  NOT NULL COMMENT '浏览器会话标识（UUID）',
    `title`      VARCHAR(100) DEFAULT '新的对话',
    `created_at` DATETIME     DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME     DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_conversation_user_session` (`user_id`, `session_id`),
    KEY `idx_conversation_user_time` (`user_id`, `updated_at`),
    CONSTRAINT `fk_conversation_user` FOREIGN KEY (`user_id`)
        REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB
  DEFAULT CHARSET = utf8mb4
  COLLATE = utf8mb4_unicode_ci COMMENT ='对话会话';

-- ------------------------------------------------------------
-- 4. 消息表：对话流水，一行一条消息，用于还原模型上下文
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `messages` (
    `id`              BIGINT   NOT NULL AUTO_INCREMENT,
    `conversation_id` INT      NOT NULL,
    `user_id`         INT      NOT NULL,
    `role`            VARCHAR(20) NOT NULL COMMENT 'user / assistant',
    `content`         LONGTEXT NOT NULL,
    `created_at`      DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `idx_message_conversation` (`conversation_id`, `id`),
    KEY `idx_message_user_time` (`user_id`, `created_at`),
    CONSTRAINT `fk_message_conversation` FOREIGN KEY (`conversation_id`)
        REFERENCES `conversations` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB
  DEFAULT CHARSET = utf8mb4
  COLLATE = utf8mb4_unicode_ci COMMENT ='对话消息（模型上下文来源）';

-- ------------------------------------------------------------
-- 5. 问答台账表：一问一答一行，用于历史分页、学习统计
--    （V1 的老表，这里补上 user_id / conversation_id 以支持多用户）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `chat_records` (
    `id`              BIGINT      NOT NULL AUTO_INCREMENT,
    `student_id`      INT         NOT NULL,
    `user_id`         INT         DEFAULT NULL,
    `conversation_id` INT         DEFAULT NULL,
    `question`        TEXT        NOT NULL,
    `answer`          LONGTEXT    NOT NULL,
    `question_type`   VARCHAR(50) DEFAULT NULL,
    `learning_mode`   VARCHAR(50) DEFAULT NULL,
    `created_at`      DATETIME    DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `idx_student_time` (`student_id`, `created_at`),
    KEY `idx_record_user_time` (`user_id`, `created_at`),
    KEY `idx_record_conv_time` (`conversation_id`, `created_at`),
    CONSTRAINT `fk_record_student` FOREIGN KEY (`student_id`)
        REFERENCES `students` (`id`),
    CONSTRAINT `fk_record_user` FOREIGN KEY (`user_id`)
        REFERENCES `users` (`id`) ON DELETE CASCADE,
    CONSTRAINT `fk_record_conversation` FOREIGN KEY (`conversation_id`)
        REFERENCES `conversations` (`id`) ON DELETE CASCADE
) ENGINE = InnoDB
  DEFAULT CHARSET = utf8mb4
  COLLATE = utf8mb4_unicode_ci COMMENT ='问答台账（历史与统计）';

-- ------------------------------------------------------------
-- 演示数据（可选）：手机号 13800138000 / 密码 demo1234
-- 密码哈希由 python -m database.migrate --demo 生成，避免手写哈希出错
-- ------------------------------------------------------------
