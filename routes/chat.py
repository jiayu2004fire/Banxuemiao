"""AI 问答 JSON 接口。

前端用 fetch 调用 /api/chat，后端流程：
参数校验 → 查会话（校验归属）→ 取学生档案 → Agent 调模型 → 写 MySQL → 返回 JSON
"""

import logging
import time

from flask import Blueprint, request

from config import Config
from services.agent_service import run_agent
from services.conversation_service import (add_turn, clear_conversation,
                                           get_conversation, get_messages,
                                           get_or_create_conversation,
                                           list_conversations)
from services.learning_service import get_chat_history, get_statistics
from services.llm_service import LLMError
from services.user_service import get_learning_profile
from utils.auth import (api_login_required, current_user,
                        get_chat_session_id)
from utils.response import error, success
from utils.validators import clean_text, normalize_learning_mode

chat_bp = Blueprint("chat", __name__)
logger = logging.getLogger(__name__)


def _resolve_conversation(user_id):
    """优先用前端传入的 conversation_id，同时校验它属于当前用户。"""

    conversation_id = request.args.get("conversation_id", type=int)

    if request.method == "POST":
        payload = request.get_json(silent=True) or {}
        conversation_id = payload.get("conversation_id") or conversation_id

    if conversation_id:
        conversation = get_conversation(int(conversation_id), user_id)
        if conversation:
            return conversation, None
        return None, "会话不存在或无权访问"

    conversation = get_or_create_conversation(user_id, get_chat_session_id(user_id))
    return conversation, None


@chat_bp.route("/chat", methods=["POST"])
@api_login_required
def chat():

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return error("请求数据必须是 JSON 对象", 400)

    question = clean_text(payload.get("question"), Config.MAX_QUESTION_LENGTH)
    learning_mode = normalize_learning_mode(payload.get("learning_mode"))

    if not question:
        return error("问题不能为空", 400)

    if len(question) > Config.MAX_QUESTION_LENGTH:
        return error(f"问题长度不能超过 {Config.MAX_QUESTION_LENGTH} 个字符", 400)

    user = current_user()

    conversation, message = _resolve_conversation(user["id"])
    if not conversation:
        return error(message, 404)

    profile = get_learning_profile(user["id"])

    started = time.time()

    try:
        result = run_agent(
            student=profile,
            question=question,
            learning_mode=learning_mode,
            conversation_id=conversation["id"],
        )

    except LLMError as exc:
        logger.warning("模型调用失败 user_id=%s：%s", user["id"], exc)
        return error(f"老师暂时无法回答，请稍后再试（{exc}）", 502)

    except Exception:
        logger.exception("AI 问答异常 user_id=%s", user["id"])
        return error("AI 服务暂时不可用，请稍后再试", 500)

    elapsed_ms = int((time.time() - started) * 1000)

    answer = result["answer"]

    try:
        add_turn(
            conversation_id=conversation["id"],
            user_id=user["id"],
            student_id=profile["student_id"],
            question=question,
            answer=answer,
            learning_mode=learning_mode,
            question_type=result["question_type"],
        )
    except Exception:
        logger.exception(
            "问答写入数据库失败 conversation_id=%s", conversation["id"]
        )
        return error("回答已生成，但保存记录失败，请检查数据库", 500)

    return success({
        "conversation_id": conversation["id"],
        "question": question,
        "answer": answer,
        "learning_mode": learning_mode,
        "question_type": result["question_type"],
        "intent": result["intent"],
        "history_count": result["history_count"],
        "elapsed_ms": elapsed_ms,
        "saved": True,
    }, "回答成功")


@chat_bp.route("/messages", methods=["GET"])
@api_login_required
def messages():

    user = current_user()
    conversation, message = _resolve_conversation(user["id"])

    if not conversation:
        return error(message, 404)

    limit = request.args.get("limit", default=50, type=int)

    return success({
        "conversation_id": conversation["id"],
        "title": conversation["title"],
        "messages": get_messages(conversation["id"], limit=min(limit or 50, 200)),
    })


@chat_bp.route("/history", methods=["GET"])
@api_login_required
def history():

    user = current_user()

    page = request.args.get("page", default=1, type=int) or 1
    page_size = request.args.get("page_size", default=Config.HISTORY_PAGE_SIZE, type=int)

    records, total, total_pages = get_chat_history(user["id"], page, page_size)

    return success({
        "records": records,
        "total": total,
        "page": page,
        "total_pages": total_pages,
    })


@chat_bp.route("/clear", methods=["POST"])
@api_login_required
def clear():

    user = current_user()
    conversation, message = _resolve_conversation(user["id"])

    if not conversation:
        return error(message, 404)

    try:
        clear_conversation(conversation["id"], user["id"])
    except PermissionError as exc:
        return error(str(exc), 403)
    except Exception:
        logger.exception("清空对话失败 conversation_id=%s", conversation["id"])
        return error("清空失败，请稍后重试", 500)

    return success({"conversation_id": conversation["id"]}, "对话已清空")


@chat_bp.route("/conversations", methods=["GET"])
@api_login_required
def conversations():

    user = current_user()
    return success(list_conversations(user["id"]))


@chat_bp.route("/statistics", methods=["GET"])
@api_login_required
def statistics():

    user = current_user()
    return success(get_statistics(user["id"]))
