"""注册 / 登录 / 退出。

关键点：
1. 密码只存哈希（werkzeug），永不存明文。
2. 注册成功直接写入 Session，免二次登录。
3. “记住我” 用 session.permanent 控制 Cookie 生命周期。
"""

import logging

from flask import (Blueprint, flash, redirect, render_template, request,
                   url_for)

from config import ENGLISH_LEVELS, GRADES
from services.user_service import (UserServiceError, create_user,
                                   find_user_by_phone, touch_last_login,
                                   verify_credentials)
from utils.auth import current_user, login_user, logout_user
from utils.validators import (check_password, clean_text, is_valid_phone,
                              normalize_grade, normalize_level)

auth_bp = Blueprint("auth", __name__)
logger = logging.getLogger(__name__)


def _safe_next(target):
    """只允许跳回本站内部地址，避免被利用做开放重定向。"""

    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("pages.index")


LAST_PHONE_COOKIE = "last_phone"
LAST_PHONE_MAX_AGE = 30 * 24 * 3600  # 30 天


def _remember_phone(response, phone):
    """把上次登录的手机号记在独立 Cookie 里，下次登录自动填好。

    只记手机号，不记密码，也不记登录状态：
    退出登录 = 注销会话，但不用再重新敲一遍号码。
    """

    response.set_cookie(
        LAST_PHONE_COOKIE,
        phone,
        max_age=LAST_PHONE_MAX_AGE,
        httponly=True,
        samesite="Lax",
    )
    return response


def _last_phone():
    return request.cookies.get(LAST_PHONE_COOKIE, "")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():

    if current_user():
        return redirect(url_for("pages.index"))

    form = {
        "phone": "",
        "nickname": "",
        "grade": "三年级",
        "english_level": "初级",
    }

    if request.method == "GET":
        return render_template("register.html", form=form)

    form["phone"] = clean_text(request.form.get("phone"), 20)
    form["nickname"] = clean_text(request.form.get("nickname"), 50)
    form["grade"] = normalize_grade(request.form.get("grade"))
    form["english_level"] = normalize_level(request.form.get("english_level"))

    password = request.form.get("password", "")
    confirm = request.form.get("confirm_password", "")

    if not is_valid_phone(form["phone"]):
        flash("请输入正确的 11 位中国大陆手机号码", "error")
        return render_template("register.html", form=form), 400

    ok, message = check_password(password)
    if not ok:
        flash(message, "error")
        return render_template("register.html", form=form), 400

    if password != confirm:
        flash("两次输入的密码不一致", "error")
        return render_template("register.html", form=form), 400

    try:
        create_user(
            phone=form["phone"],
            password=password,
            nickname=form["nickname"],
            grade=form["grade"],
            english_level=form["english_level"],
        )

    except UserServiceError as exc:
        flash(str(exc), "error")
        return render_template("register.html", form=form), 400

    except Exception:
        logger.exception("注册失败 phone=%s", form["phone"])
        flash("注册失败，请稍后重试", "error")
        return render_template("register.html", form=form), 500

    user = find_user_by_phone(form["phone"])
    login_user(user, remember=True)
    flash("注册成功，欢迎来到英语小课堂！", "success")

    return _remember_phone(redirect(url_for("pages.index")), form["phone"])


@auth_bp.route("/login", methods=["GET", "POST"])
def login():

    if current_user():
        return redirect(url_for("pages.index"))

    next_url = request.values.get("next", "")

    if request.method == "GET":
        return render_template("login.html", phone=_last_phone(), next_url=next_url)

    phone = clean_text(request.form.get("phone"), 20)
    password = request.form.get("password", "")
    remember = request.form.get("remember") == "on"

    if not is_valid_phone(phone) or not password:
        flash("请输入手机号码和密码", "error")
        return render_template("login.html", phone=phone, next_url=next_url), 400

    try:
        user = verify_credentials(phone, password)

        if not user:
            flash("手机号码或密码错误", "error")
            return render_template("login.html", phone=phone, next_url=next_url), 401

        login_user(user, remember=remember)
        touch_last_login(user["id"])
        logger.info("用户登录成功 user_id=%s remember=%s", user["id"], remember)

    except Exception:
        logger.exception("登录异常 phone=%s", phone)
        flash("登录失败，请稍后重试", "error")
        return render_template("login.html", phone=phone, next_url=next_url), 500

    return _remember_phone(redirect(_safe_next(next_url)), phone)


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():

    user = current_user()

    # 清空登录状态（保留浏览器会话标识，下次登录还能接着聊）
    logout_user()

    if user:
        logger.info("用户退出登录 user_id=%s", user["id"])

    flash("已退出登录，出于安全考虑请重新输入密码", "success")
    return redirect(url_for("auth.login"))


# 模板里需要用到的下拉选项
@auth_bp.app_context_processor
def inject_options():
    return {"grade_options": GRADES, "level_options": ENGLISH_LEVELS}
