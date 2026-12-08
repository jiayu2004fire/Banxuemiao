"""Flask 程序入口。

启动：
    python app.py
    浏览器打开 http://127.0.0.1:5000

结构：
    routes/    接口与页面（只负责取参数、调服务、返回响应）
    services/  业务逻辑（用户、会话、问答、模型调用）
    database/  数据访问（连接、SQL、建表迁移）
    prompts/   Prompt 模板
    utils/     响应格式、鉴权、校验、日志
"""

import logging
from datetime import timedelta
from os import getenv

from flask import Flask, jsonify, render_template, request

from config import Config
from routes.auth import auth_bp
from routes.chat import chat_bp
from routes.pages import pages_bp
from routes.student import student_bp
from utils.logger import setup_logging

logger = logging.getLogger(__name__)


def register_error_handlers(app):

    def wants_json():
        return request.path.startswith("/api/") or request.is_json

    @app.errorhandler(404)
    def not_found(exc):
        if wants_json():
            return jsonify({"code": 404, "message": "接口不存在", "data": None}), 404
        return render_template("error.html", code=404, message="页面不存在"), 404

    @app.errorhandler(413)
    def too_large(exc):
        if wants_json():
            return jsonify({"code": 413, "message": "提交内容过大", "data": None}), 413
        return render_template("error.html", code=413, message="提交内容过大"), 413

    @app.errorhandler(500)
    def internal_error(exc):
        app.logger.exception("服务器内部错误 path=%s", request.path)
        if wants_json():
            return jsonify({"code": 500, "message": "服务器开小差了，请稍后再试", "data": None}), 500
        return render_template("error.html", code=500, message="服务器开小差了，请稍后再试"), 500


def create_app():

    app = Flask(__name__)
    app.config.from_object(Config)

    app.secret_key = Config.SECRET_KEY
    app.permanent_session_lifetime = timedelta(days=Config.PERMANENT_SESSION_LIFETIME_DAYS)

    setup_logging(app)

    if Config.AUTO_MIGRATE:
        try:
            from database.migrate import (ensure_database, ensure_tables,
                                          upgrade_legacy_tables)

            ensure_database()
            ensure_tables()
            upgrade_legacy_tables()
        except Exception:
            app.logger.exception(
                "数据库自动初始化失败，请检查 MySQL 是否启动，"
                "或手动执行 python -m database.migrate"
            )

    app.register_blueprint(auth_bp)
    app.register_blueprint(pages_bp)
    app.register_blueprint(chat_bp, url_prefix="/api")
    app.register_blueprint(student_bp, url_prefix="/api/student")

    register_error_handlers(app)

    app.logger.info(
        "应用初始化完成 model=%s db=%s",
        Config.LLM_MODEL, Config.MYSQL_DATABASE,
    )

    return app


app = create_app()


if __name__ == "__main__":

    # 云端发布平台会注入 PORT 且要求绑定 0.0.0.0；本机默认 127.0.0.1 更安全
    host = getenv("FLASK_HOST", "0.0.0.0" if getenv("PORT") else "127.0.0.1")
    port = int(getenv("PORT") or getenv("FLASK_PORT") or 5000)
    # 对外暴露时 debug 必须关闭（Werkzeug 调试器可远程执行代码）
    debug = getenv("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")

    app.run(host=host, port=port, debug=debug)
