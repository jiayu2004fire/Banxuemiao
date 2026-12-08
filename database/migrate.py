"""一键初始化 / 升级数据库结构。

用法：
    python -m database.migrate            # 建库 + 建表 + 补齐老表缺失字段
    python -m database.migrate --demo     # 额外创建演示账号 13800138000 / demo1234
    python -m database.migrate --check    # 只检查表是否存在，不做修改

为什么需要这个脚本：
V1 版本已经建过 students / chat_records 两张表，而新版要增加 users、conversations、
messages，并给老表补上 user_id、conversation_id。IF NOT EXISTS 只能建新表，
不会给已有表加字段，所以这里用 information_schema 判断后再 ALTER。
"""

import os
import sys

from config import Config
from database.db import get_connection

SCHEMA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")

# 老表需要补齐的字段：(表名, 字段名, 字段定义)
LEGACY_COLUMNS = [
    ("students", "user_id", "INT DEFAULT NULL COMMENT '关联 users.id' AFTER id"),
    ("chat_records", "user_id", "INT DEFAULT NULL COMMENT '关联 users.id' AFTER student_id"),
    ("chat_records", "conversation_id", "INT DEFAULT NULL COMMENT '关联 conversations.id' AFTER user_id"),
]

# 老表需要补齐的索引：(表名, 索引名, 定义)
LEGACY_INDEXES = [
    ("students", "uk_student_user", "UNIQUE KEY `uk_student_user` (`user_id`)"),
    ("chat_records", "idx_record_user_time", "KEY `idx_record_user_time` (`user_id`, `created_at`)"),
    ("chat_records", "idx_record_conv_time", "KEY `idx_record_conv_time` (`conversation_id`, `created_at`)"),
]

# 需要替换的索引：同一浏览器会话标识在不同账号下可以各有一段对话
INDEX_REPLACEMENTS = [
    ("conversations", "uk_conversation_session", "uk_conversation_user_session",
     "UNIQUE KEY `uk_conversation_user_session` (`user_id`, `session_id`)"),
]

REQUIRED_TABLES = ["users", "students", "conversations", "messages", "chat_records"]


def _read_schema_statements():
    """把 schema.sql 拆成一条条可执行语句（去掉注释与空行）。"""

    with open(SCHEMA_FILE, "r", encoding="utf-8") as file:
        raw = file.read()

    lines = [line for line in raw.splitlines() if not line.strip().startswith("--")]
    content = "\n".join(lines)

    statements = []
    for chunk in content.split(";"):
        statement = chunk.strip()
        if statement:
            # 允许通过 .env 的 MYSQL_DATABASE 换库名
            statements.append(statement.replace("`english_agent`", f"`{Config.MYSQL_DATABASE}`"))

    return statements


def ensure_database():
    """不依赖库名连接，确保数据库存在。"""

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
    """执行 schema.sql，创建所有缺失的表。"""

    statements = _read_schema_statements()
    connection = get_connection()

    try:
        with connection.cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)
            # USE english_agent 之后连接已经切库，这里打印的是表清单
            cursor.execute("SHOW TABLES")
            tables = [list(row.values())[0] for row in cursor.fetchall()]
        connection.commit()
    finally:
        connection.close()

    print(f"[2/3] 表已就绪：{', '.join(tables)}")
    return tables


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
    """给 V1 建好的老表补齐新版需要的字段和索引（幂等）。"""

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


def seed_demo_user():
    """创建演示账号，方便不注册也能直接体验。"""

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
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW TABLES")
            tables = [list(row.values())[0] for row in cursor.fetchall()]
    finally:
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
