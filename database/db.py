"""MySQL 连接与基础操作。

设计原则：
1. 每次操作使用独立连接，用完立即关闭，避免长连接在 Flask 多线程下串数据。
2. 统一返回字典（DictCursor），业务层不用关心字段下标。
3. 写操作一律参数化 SQL，杜绝字符串拼接造成的 SQL 注入。
"""

from contextlib import contextmanager

import pymysql

from config import Config


def get_connection(with_database=True):
    """创建一个 MySQL 连接。with_database=False 用于建库这类不依赖库名的操作。"""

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


@contextmanager
def get_cursor(commit=False):
    """游标上下文：正常结束按需提交，异常自动回滚，最后一定关闭连接。"""

    connection = get_connection()

    try:
        cursor = connection.cursor()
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
    """有参数就参数化执行，没有参数直接执行。

    注意：pymysql 在 params 为空元组时仍会做 % 格式化，
    遇到 SQL 里的字面量 %（例如 LIKE 'uk%'）会报错，所以这里显式区分。
    """

    if params:
        return cursor.execute(sql, params)
    return cursor.execute(sql)


def fetch_one(sql, params=None):
    with get_cursor() as cursor:
        _run(cursor, sql, params)
        return cursor.fetchone()


def fetch_all(sql, params=None):
    with get_cursor() as cursor:
        _run(cursor, sql, params)
        return cursor.fetchall()


def execute(sql, params=None):
    """执行写操作，返回 (影响行数, 自增主键)。"""

    with get_cursor(commit=True) as cursor:
        affected = _run(cursor, sql, params)
        return affected, cursor.lastrowid


def ping():
    """健康检查：能跑通 SELECT 1 就说明连接正常。"""

    with get_cursor() as cursor:
        cursor.execute("SELECT 1 AS ok")
        return cursor.fetchone()["ok"] == 1
