"""页面路由：主页、历史记录、健康检查、资料修改。"""

import logging

from flask import (Blueprint, flash, jsonify, redirect, render_template,
                   request, url_for)

from config import Config, LEARNING_MODES
from database.db import ping
from services.conversation_service import get_messages, get_or_create_conversation
from services.learning_service import get_chat_history, get_statistics
from services.user_service import get_learning_profile, update_learning_profile
from utils.auth import current_user, get_chat_session_id, login_required
from utils.validators import clean_text

pages_bp = Blueprint("pages", __name__)
logger = logging.getLogger(__name__)


@pages_bp.route("/")
@login_required
def index():

    user = current_user()
    profile = get_learning_profile(user["id"])
    conversation = get_or_create_conversation(user["id"], get_chat_session_id(user["id"]))

    messages = get_messages(conversation["id"], limit=50)
    stats = get_statistics(user["id"])

    return render_template(
        "index.html",
        user=user,
        profile=profile,
        conversation=conversation,
        messages=messages,
        stats=stats,
        modes=LEARNING_MODES,
    )


@pages_bp.route("/history")
@login_required
def history():

    user = current_user()

    page = request.args.get("page", default=1, type=int) or 1
    page_size = request.args.get("page_size", default=Config.HISTORY_PAGE_SIZE, type=int)

    records, total, total_pages = get_chat_history(user["id"], page, page_size)

    # 页码越界时回到最后一页，避免出现“空白页”
    if page > total_pages:
        page = total_pages
        records, total, total_pages = get_chat_history(user["id"], page, page_size)

    return render_template(
        "history.html",
        user=user,
        records=records,
        total=total,
        page=page,
        total_pages=total_pages,
        page_size=page_size,
        stats=get_statistics(user["id"]),
    )


@pages_bp.route("/profile", methods=["POST"])
@login_required
def update_profile():

    user = current_user()

    name = clean_text(request.form.get("name"), 50)
    grade = request.form.get("grade")
    english_level = request.form.get("english_level")

    try:
        update_learning_profile(
            user["id"],
            name=name,
            grade=grade,
            english_level=english_level,
        )
        flash("学习档案已更新，老师会按新的年级水平回答你", "success")
    except Exception:
        logger.exception("更新学习档案失败 user_id=%s", user["id"])
        flash("更新失败，请稍后重试", "error")

    return redirect(url_for("pages.index"))


@pages_bp.route("/health")
def health():
    """部署后先用它确认 Flask 与 MySQL 都通。"""

    try:
        ping()
        return jsonify({
            "status": "ok",
            "database": "connected",
            "llm_configured": bool(Config.LLM_API_KEY),
            "model": Config.LLM_MODEL,
        })
    except Exception as exc:
        logger.exception("健康检查失败")
        return jsonify({
            "status": "error",
            "database": "disconnected",
            "detail": str(exc)[:200],
        }), 500
