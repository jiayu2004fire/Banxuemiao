"""登录状态与访问控制。

Session 里只放少量标识（user_id / phone / nickname），
聊天内容全部在 MySQL，避免 Cookie 越来越大。
"""

import uuid
from functools import wraps

from flask import jsonify, redirect, request, session, url_for

SESSION_USER_ID = "user_id"


def _keep_chat_session():
    """记住浏览器会话标识：退出 / 重新登录后还能接着上一段对话。"""

    session_id = session.get("chat_session_id")
    owner_id = session.get("chat_session_owner")

    session.clear()

    if session_id and owner_id:
        session["chat_session_id"] = session_id
        session["chat_session_owner"] = owner_id


def login_user(user, remember=False):
    """登录成功 / 注册成功后写入会话。

    remember=True  → session.permanent=True，按 SESSION_DAYS 保留（默认 7 天）
    remember=False → 浏览器会话 Cookie，关闭浏览器即失效
    """

    _keep_chat_session()

    session[SESSION_USER_ID] = user["id"]
    session["phone"] = user["phone"]
    session["nickname"] = user.get("nickname") or user["phone"]
    session.permanent = bool(remember)


def logout_user():
    _keep_chat_session()


def get_chat_session_id(user_id=None):
    """浏览器级会话标识：只用于找到 MySQL 里对应的 conversation。

    同一浏览器换账号登录时，会话标识会重新生成，
    保证两个账号的对话不会混在一起。
    """

    session_id = session.get("chat_session_id")
    owner_id = session.get("chat_session_owner")

    need_new = (not session_id) or (user_id is not None and owner_id != user_id)

    if need_new:
        session_id = str(uuid.uuid4())
        session["chat_session_id"] = session_id
        session["chat_session_owner"] = user_id

    return session_id


def current_user():
    """返回当前登录用户的轻量信息，未登录返回 None。"""

    user_id = session.get(SESSION_USER_ID)
    if not user_id:
        return None

    return {
        "id": user_id,
        "phone": session.get("phone"),
        "nickname": session.get("nickname"),
    }


def login_required(view):
    """页面级拦截：未登录跳转到登录页，并记住原本要访问的地址。"""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get(SESSION_USER_ID):
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapper


def api_login_required(view):
    """接口级拦截：未登录返回 401 JSON，由前端跳转登录页。"""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get(SESSION_USER_ID):
            return jsonify({
                "code": 401,
                "message": "登录状态已失效，请重新登录",
                "data": None,
            }), 401
        return view(*args, **kwargs)

    return wrapper
