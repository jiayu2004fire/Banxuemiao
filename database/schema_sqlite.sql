-- ============================================================
-- 小学英语辅导智能体 · SQLite 结构（云端发布用）
-- 与 schema.sql 的表/字段保持一致，只替换 MySQL 专有语法
-- ============================================================

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    phone         VARCHAR(20)  NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    nickname      VARCHAR(50),
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_login_at DATETIME
);

CREATE TABLE IF NOT EXISTS students (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    name          VARCHAR(50) NOT NULL,
    grade         VARCHAR(20) NOT NULL,
    english_level VARCHAR(30) DEFAULT '初级',
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS conversations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    session_id VARCHAR(64)  NOT NULL,
    title      VARCHAR(100) DEFAULT '新的对话',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, session_id)
);

CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    user_id         INTEGER NOT NULL,
    role            VARCHAR(20) NOT NULL,
    content         TEXT NOT NULL,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS chat_records (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      INTEGER NOT NULL REFERENCES students(id),
    user_id         INTEGER REFERENCES users(id) ON DELETE CASCADE,
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE CASCADE,
    question        TEXT NOT NULL,
    answer          TEXT NOT NULL,
    question_type   VARCHAR(50),
    learning_mode   VARCHAR(50),
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_conversation_user_time ON conversations(user_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_message_conversation   ON messages(conversation_id, id);
CREATE INDEX IF NOT EXISTS idx_message_user_time      ON messages(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_student_time           ON chat_records(student_id, created_at);
CREATE INDEX IF NOT EXISTS idx_record_user_time       ON chat_records(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_record_conv_time       ON chat_records(conversation_id, created_at);
