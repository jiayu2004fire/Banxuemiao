"""用户与学习档案的读写。

一个账号 = users 一行 + students 一行（注册时在同一事务里创建）。
"""

import logging

import pymysql
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import fetch_one, get_cursor
from utils.validators import normalize_grade, normalize_level

logger = logging.getLogger(__name__)


class UserServiceError(Exception):
    """业务层可预期的错误（重复注册、账号不存在等）。"""


def create_user(phone, password, nickname=None, grade="三年级", english_level="初级"):
    """创建账号和学生档案，返回新用户 ID。

    两层防重复：先查一次给用户友好提示，最终由 users.phone 唯一索引兜底。
    """

    if find_user_by_phone(phone):
        raise UserServiceError("该手机号码已经注册，请直接登录")

    password_hash = generate_password_hash(password)
    display_name = (nickname or "").strip() or f"同学{phone[-4:]}"
    grade = normalize_grade(grade)
    english_level = normalize_level(english_level)

    try:
        with get_cursor(commit=True) as cursor:
            cursor.execute(
                "INSERT INTO users (phone, password_hash, nickname) VALUES (%s, %s, %s)",
                (phone, password_hash, display_name),
            )
            user_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO students (user_id, name, grade, english_level)
                VALUES (%s, %s, %s, %s)
                """,
                (user_id, display_name, grade, english_level),
            )

    except pymysql.err.IntegrityError as exc:
        logger.warning("重复注册拦截：%s", exc)
        raise UserServiceError("该手机号码已经注册，请直接登录") from exc

    logger.info("新用户注册成功 user_id=%s", user_id)
    return user_id


def find_user_by_phone(phone):
    return fetch_one(
        "SELECT id, phone, password_hash, nickname, created_at, last_login_at "
        "FROM users WHERE phone = %s",
        (phone,),
    )


def find_user_by_id(user_id):
    return fetch_one(
        "SELECT id, phone, password_hash, nickname, created_at, last_login_at "
        "FROM users WHERE id = %s",
        (user_id,),
    )


def verify_credentials(phone, password):
    """校验手机号 + 密码，成功返回用户字典（不含哈希），失败返回 None。"""

    user = find_user_by_phone(phone)

    if not user:
        return None

    if not check_password_hash(user["password_hash"], password):
        return None

    return {
        "id": user["id"],
        "phone": user["phone"],
        "nickname": user["nickname"],
    }


def touch_last_login(user_id):
    with get_cursor(commit=True) as cursor:
        cursor.execute(
            "UPDATE users SET last_login_at = NOW() WHERE id = %s",
            (user_id,),
        )


def get_learning_profile(user_id):
    """取学生档案；老数据没有 students 行时自动补一条，保证对话可用。"""

    student = fetch_one(
        """
        SELECT s.id AS student_id, s.user_id, s.name, s.grade, s.english_level
        FROM students s
        WHERE s.user_id = %s
        """,
        (user_id,),
    )

    if student:
        return student

    user = find_user_by_id(user_id)
    display_name = (user or {}).get("nickname") or "同学"

    with get_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO students (user_id, name, grade, english_level)
            VALUES (%s, %s, %s, %s)
            """,
            (user_id, display_name, "三年级", "初级"),
        )
        student_id = cursor.lastrowid

    logger.info("为老账号补齐学生档案 user_id=%s student_id=%s", user_id, student_id)

    return {
        "student_id": student_id,
        "user_id": user_id,
        "name": display_name,
        "grade": "三年级",
        "english_level": "初级",
    }


def update_learning_profile(user_id, name=None, grade=None, english_level=None):
    """更新年级 / 水平 / 姓名，只更新传了值的字段。"""

    profile = get_learning_profile(user_id)

    fields = []
    params = []

    if name:
        fields.append("name = %s")
        params.append(name.strip()[:50])

    if grade:
        fields.append("grade = %s")
        params.append(normalize_grade(grade))

    if english_level:
        fields.append("english_level = %s")
        params.append(normalize_level(english_level))

    if not fields:
        return profile

    params.append(profile["student_id"])

    with get_cursor(commit=True) as cursor:
        cursor.execute(
            f"UPDATE students SET {', '.join(fields)} WHERE id = %s",
            tuple(params),
        )

    return get_learning_profile(user_id)
