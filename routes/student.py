"""学生档案接口：查询与更新年级 / 英语水平。"""

import logging

from flask import Blueprint, request

from services.learning_service import get_statistics
from services.user_service import get_learning_profile, update_learning_profile
from utils.auth import api_login_required, current_user
from utils.response import error, success
from utils.validators import clean_text

student_bp = Blueprint("student", __name__)
logger = logging.getLogger(__name__)


@student_bp.route("/me", methods=["GET"])
@api_login_required
def get_me():

    user = current_user()

    return success({
        "user": user,
        "profile": get_learning_profile(user["id"]),
        "statistics": get_statistics(user["id"]),
    })


@student_bp.route("/me", methods=["POST", "PUT"])
@api_login_required
def update_me():

    user = current_user()

    payload = request.get_json(silent=True) or {}

    try:
        profile = update_learning_profile(
            user["id"],
            name=clean_text(payload.get("name"), 50) or None,
            grade=payload.get("grade"),
            english_level=payload.get("english_level"),
        )
    except Exception:
        logger.exception("更新学生档案失败 user_id=%s", user["id"])
        return error("更新失败，请稍后重试", 500)

    return success(profile, "学习档案已更新")
