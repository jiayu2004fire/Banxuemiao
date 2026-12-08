"""数据库连接与基础操作（MySQL / SQLite 双模式）。

设计原则：
1. 每次操作使用独立连接，用完立即关闭，避免长连接在 Flask 多线程下串数据。
2. 统一返回字典，业务层不用关心字段下标。
3. 写操作一律参数化 SQL，杜绝字符串拼接造成的 SQL 注入。
4. MySQL 与 SQLite 只在**这一层**适配：占位符、时间函数、日期函数、连接工厂。
   业务 SQL 继续按 MySQL 风格写，由 _adapt() 统一转换。

模式判断见 Config.DB_DRIVER：
    mysql  → 本机开发，连接 Config.MYSQL_*（默认）
    sqlite → 云端发布（平台只有一个 HTTP 端口，不提供 MySQL），落本地文件
"""

import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from config import Config

IS_SQLITE = Config.DB_DRIVER == "sqlite"

# 唯一约束冲突异常：业务层统一从这里取，避免直接依赖 pymysql
if IS_SQLITE:
    INTEGRITY_ERROR = sqlite3.IntegrityError
else:
    import pymysql

    INTEGRITY_ERROR = pymysql.err.IntegrityError


# ---------------------------------------------------------------------------
# SQL 方言适配
# ---------------------------------------------------------------------------
def _adapt(sql, params=None):
    """把业务层写的 MySQL 风格 SQL 转成 SQLite 方言。

    MySQL → SQLite 的转换点（本项目实际用到的）：
      %s                                   → ?
      NOW()                                → CURRENT_TIMESTAMP
      DATE(created_at)                     → date(created_at)
      DATE_SUB(NOW(), INTERVAL 7 DAY)      → datetime('now', '-7 days')
      DATE_SUB(NOW(), INTERVAL %s HOUR)    → datetime('now', '-' || ? || ' hours')（暂未用到）
    """

    if not IS_SQLITE:
        return sql, params

    # 先处理带 NOW() 的复合日期函数，再处理裸 NOW()
    sql = re.sub(
        r"DATE_SUB\s*\(\s*NOW\(\)\s*,\s*INTERVAL\s+(\d+)\s+DAY\s*\)",
        lambda m: "datetime('now', '-%s days')" % m.group(1),
        sql,
        flags=re.I,
    )
    sql = re.sub(r"\bNOW\(\)", "CURRENT_TIMESTAMP", sql, flags=re.I)
    sql = re.sub(r"\bDATE\((\w+)\)", r"date(\1)", sql, flags=re.I)
    sql = sql.replace("%s", "?")

    return sql, params


def _sqlite_connection():
    """SQLite 连接：返回 sqlite3.Row 以支持 row['field'] 字典式访问。"""

    path = Config.SQLITE_PATH
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    conn = sqlite3.connect(path, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def get_connection(with_database=True):
    """创建连接。SQLite 模式下 with_database 参数被忽略。"""

    if IS_SQLITE:
        return _sqlite_connection()

    import pymysql  # 延迟导入：SQLite 模式/云端环境无需安装 pymysql

    kwargs = {
        "host": Config.MYSQL_HOST,
        "port": Config.MYSQL_PORT,
        "user": Config.MYSQL_USER,
        "password": Config.MYSQL_PASSWORD,
        "charset": "utf8mb4",
        "cursorclass": pymysql.cursors.DictCursor,
        "autocommit": False,
    }
    if with_database:
        kwargs["database"] = Config.MYSQL_DATABASE

    return pymysql.connect(**kwargs)


class _Cursor:
    """游标代理：所有 execute 都经过 SQL 方言适配，业务层无感知。"""

    def __init__(self, raw):
        self._raw = raw

    def execute(self, sql, params=None):
        sql, params = _adapt(sql, params)
        if params:
            return self._raw.execute(sql, params)
        return self._raw.execute(sql)

    def fetchone(self):
        row = self._raw.fetchone()
        return _to_dict(row) if row is not None else None

    def fetchall(self):
        return [_to_dict(row) for row in self._raw.fetchall()]

    def __getattr__(self, name):
        return getattr(self._raw, name)


@contextmanager
def get_cursor(commit=False):
    """游标上下文：正常结束按需提交，异常自动回滚，最后一定关闭连接。"""

    connection = get_connection()

    try:
        cursor = _Cursor(connection.cursor())
        try:
            yield cursor
        finally:
            cursor.close()

        if commit:
            connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def _run(cursor, sql, params=None):
    """参数化执行；无参数时不传 params，避免字面量 % 被当成格式符。"""

    if params:
        return cursor.execute(sql, params)
    return cursor.execute(sql)


# SQLite 把 DATETIME 存成文本，而 MySQL 驱动会返回 datetime 对象。
# 为让业务层两种模式行为一致，这里统一把时间列还原成 datetime。
_DATETIME_COLUMNS = {
    "created_at", "updated_at", "last_login_at", "first_at", "last_at",
}


def _to_dict(row):
    """行 → dict，并把 SQLite 的时间文本转成 datetime。"""

    data = dict(row)
    if IS_SQLITE:
        for key in _DATETIME_COLUMNS:
            value = data.get(key)
            if isinstance(value, str) and value:
                for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                    try:
                        data[key] = datetime.strptime(value, fmt)
                        break
                    except ValueError:
                        continue
    return data


def fetch_one(sql, params=None):
    with get_cursor() as cursor:
        _run(cursor, sql, params)
        row = cursor.fetchone()
        return _to_dict(row) if row is not None else None


def fetch_all(sql, params=None):
    with get_cursor() as cursor:
        _run(cursor, sql, params)
        return [_to_dict(row) for row in cursor.fetchall()]


def execute(sql, params=None):
    """执行写操作，返回 (影响行数, 自增主键)。"""

    with get_cursor(commit=True) as cursor:
        affected = _run(cursor, sql, params)
        return affected, cursor.lastrowid


def ping():
    """健康检查：能跑通 SELECT 1 就说明连接正常。"""

    with get_cursor() as cursor:
        cursor.execute("SELECT 1 AS ok")
        row = cursor.fetchone()
        return (row["ok"] if isinstance(row, dict) else row[0]) == 1
