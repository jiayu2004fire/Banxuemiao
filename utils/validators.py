"""输入校验与规范化。"""

import re

from config import ENGLISH_LEVELS, GRADES, LEARNING_MODES

PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


def is_valid_phone(phone):
    return bool(PHONE_PATTERN.fullmatch(phone or ""))


def check_password(password):
    """返回 (是否合法, 提示语)。"""

    if not password:
        return False, "请输入密码"

    if len(password) < MIN_PASSWORD_LENGTH or len(password) > MAX_PASSWORD_LENGTH:
        return False, f"密码长度应为 {MIN_PASSWORD_LENGTH} 至 {MAX_PASSWORD_LENGTH} 位"

    return True, ""


def normalize_learning_mode(value):
    if value in LEARNING_MODES:
        return value
    return "综合问答"


def normalize_grade(value):
    if value in GRADES:
        return value
    return "三年级"


def normalize_level(value):
    if value in ENGLISH_LEVELS:
        return value
    return "初级"


def clean_text(value, limit=None):
    text = (value or "").strip()
    if limit is not None:
        text = text[:limit]
    return text
