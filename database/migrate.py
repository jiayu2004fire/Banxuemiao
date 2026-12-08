"""一键初始化 / 升级数据库结构（MySQL / SQLite 双模式）。

用法：
    python -m database.migrate            # 建库 + 建表 + 补齐老表缺失字段
    python -m database.migrate --demo     # 额外创建演示账号 13800138000 / demo1234
    python -m database.migrate --check    # 只检查表是否存在，不做修改

本机默认 MySQL；云端（DB_DRIVER=sqlite）用 schema_sqlite.sql 建表，
跳过 information_schema 相关的升级逻辑（SQLite 不支持）。
"""

import os
import sys

from config import Config
from database.db import IS_SQLITE, get_connection

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_FILE = os.path.join(HERE, "schema.sql")
SQLITE_SCHEMA_FILE = os.path.join(HERE, "schema_sqlite.sql")

# 老表需要补齐的字段：(表名, 字段名, 字段定义) —— MySQL only
LEGACY_COLUMNS = [
    ("students", "user_id", "INT DEFAULT NULL COMMENT '关联 users.id' AFTER id"),
    ("chat_records", "user_id", "INT DEFAULT NULL COMMENT '关联 users.id' AFTER student_id"),
    ("chat_records", "conversation_id", "INT DEFAULT NULL COMMENT '关联 conversations.id' AFTER user_id"),
]

# 老表需要补齐的索引：(表名, 索引名, 定义) —— MySQL only
LEGACY_INDEXES = [
    ("students", "uk_student_user", "UNIQUE KEY `uk_student_user` (`user_id`)"),
    ("chat_records", "idx_record_user_time", "KEY `idx_record_user_time` (`user_id`, `created_at`)"),
    ("chat_records", "idx_record_conv_time", "KEY `idx_record_conv_time` (`conversation_id`, `created_at`)"),
]

INDEX_REPLACEMENTS = [
    ("conversations", "uk_conversation_session", "uk_conversation_user_session",
     "UNIQUE KEY `uk_conversation_user_session` (`user_id`, `session_id`)"),
]

REQUIRED_TABLES = ["users", "students", "conversations", "messages", "chat_records"]


# ---------------------------------------------------------------------------
# 语句读取
# ---------------------------------------------------------------------------
def _read_schema_statements():
    """把 MySQL schema.sql 拆成可执行语句（仅 MySQL 模式使用）。"""

    with open(SCHEMA_FILE, "r", encoding="utf-8") as file:
        raw = file.read()

    lines = [line for line in raw.splitlines() if not line.strip().startswith("--")]
    statements = [
        chunk.strip()
        for chunk in "\n".join(lines).split(";")
        if chunk.strip()
    ]
    return [s.replace("`english_agent`", f"`{Config.MYSQL_DATABASE}`") for s in statements]


def _read_sqlite_statements():
    with open(SQLITE_SCHEMA_FILE, "r", encoding="utf-8") as file:
        raw = file.read()

    lines = [line for line in raw.splitlines() if not line.strip().startswith("--")]
    return [chunk.strip() for chunk in "\n".join(lines).split(";") if chunk.strip()]


# ---------------------------------------------------------------------------
# 建库 / 建表
# ---------------------------------------------------------------------------
def ensure_database():
    """SQLite 只需确保目录存在；MySQL 创建数据库。"""

    if IS_SQLITE:
        directory = os.path.dirname(Config.SQLITE_PATH)
        if directory:
            os.makedirs(directory, exist_ok=True)
        print(f"[1/3] SQLite 数据文件：{Config.SQLITE_PATH}")
        return

    connection = get_connection(with_database=False)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{Config.MYSQL_DATABASE}` "
                "DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        connection.commit()
    finally:
        connection.close()

    print(f"[1/3] 数据库 {Config.MYSQL_DATABASE} 已就绪")


def ensure_tables():
    statements = _read_sqlite_statements() if IS_SQLITE else _read_schema_statements()
    connection = get_connection()
    cursor = connection.cursor()

    try:
        for statement in statements:
            cursor.execute(statement)

        if IS_SQLITE:
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
            tables = [row[0] for row in cursor.fetchall()]
        else:
            cursor.execute("SHOW TABLES")
            tables = [list(row.values())[0] for row in cursor.fetchall()]
        connection.commit()
    finally:
        cursor.close()
        connection.close()

    print(f"[2/3] 表已就绪：{', '.join(tables)}")
    return tables


# ---------------------------------------------------------------------------
# 老表升级（SQLite 无需）
# ---------------------------------------------------------------------------
def _column_exists(cursor, table, column):
    cursor.execute(
        """
        SELECT COUNT(*) AS total
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = %s
          AND COLUMN_NAME = %s
        """,
        (table, column),
    )
    return cursor.fetchone()["total"] > 0


def _index_exists(cursor, table, index):
    cursor.execute(
        """
        SELECT COUNT(*) AS total
        FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = %s
          AND INDEX_NAME = %s
        """,
        (table, index),
    )
    return cursor.fetchone()["total"] > 0


def upgrade_legacy_tables():
    """给 V1 建好的老表补齐字段和索引（幂等，仅 MySQL）。"""

    if IS_SQLITE:
        print("[3/3] SQLite 使用新结构，无需升级老表")
        return

    changed = []
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            for table, column, definition in LEGACY_COLUMNS:
                if not _column_exists(cursor, table, column):
                    cursor.execute(f"ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}")
                    changed.append(f"{table}.{column}")

            for table, index, definition in LEGACY_INDEXES:
                if not _index_exists(cursor, table, index):
                    cursor.execute(f"ALTER TABLE `{table}` ADD {definition}")
                    changed.append(f"{table}.{index}")

            for table, old_index, new_index, definition in INDEX_REPLACEMENTS:
                if _index_exists(cursor, table, old_index):
                    cursor.execute(f"ALTER TABLE `{table}` DROP INDEX `{old_index}`")
                    changed.append(f"{table}.{old_index} 已删除")

                if not _index_exists(cursor, table, new_index):
                    cursor.execute(f"ALTER TABLE `{table}` ADD {definition}")
                    changed.append(f"{table}.{new_index}")

        connection.commit()
    finally:
        connection.close()

    if changed:
        print(f"[3/3] 老表已升级：{', '.join(changed)}")
    else:
        print("[3/3] 老表结构无需变更")


# ---------------------------------------------------------------------------
# 演示账号 / 检查
# ---------------------------------------------------------------------------
def seed_demo_user():
    from services.user_service import create_user, find_user_by_phone

    phone = "13800138000"
    if find_user_by_phone(phone):
        print("演示账号已存在，跳过")
        return

    create_user(
        phone=phone,
        password="demo1234",
        nickname="演示同学",
        grade="三年级",
        english_level="初级",
    )
    print("演示账号已创建：13800138000 / demo1234")


def check_tables():
    connection = get_connection()
    cursor = connection.cursor()
    try:
        if IS_SQLITE:
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
            tables = [row[0] for row in cursor.fetchall()]
        else:
            cursor.execute("SHOW TABLES")
            tables = [list(row.values())[0] for row in cursor.fetchall()]
    finally:
        cursor.close()
        connection.close()

    missing = [name for name in REQUIRED_TABLES if name not in tables]
    if missing:
        print(f"缺少数据表：{', '.join(missing)}，请运行 python -m database.migrate")
        return False

    print(f"数据表齐全：{', '.join(tables)}")
    return True


def main():
    if "--check" in sys.argv:
        check_tables()
        return

    ensure_database()
    ensure_tables()
    upgrade_legacy_tables()

    if "--demo" in sys.argv:
        seed_demo_user()

    print("数据库初始化完成，可以运行 python app.py")


if __name__ == "__main__":
    main()
