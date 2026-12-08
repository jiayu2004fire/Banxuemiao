"""项目配置：所有可调参数集中在这里，业务代码不直接读 os.environ。"""

import os

from dotenv import load_dotenv

# 始终以项目根目录下的 .env 为准，避免从其它工作目录启动时读不到配置
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _env_bool(name, default="false"):
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


class Config:
    # ---------- Flask ----------
    SECRET_KEY = (
        os.getenv("SECRET_KEY")
        or os.getenv("FLASK_SECRET_KEY")
        or "dev-secret-key-please-change"
    )

    # 勾选“记住我”时登录状态保留 N 天；不勾选则关闭浏览器即失效
    PERMANENT_SESSION_LIFETIME_DAYS = int(os.getenv("SESSION_DAYS", 7))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    MAX_CONTENT_LENGTH = 256 * 1024

    # ---------- 数据库双模式 ----------
    # 本机开发默认 MySQL；云端发布平台不提供 MySQL，自动切 SQLite。
    # 可用 DB_DRIVER=mysql|sqlite 显式覆盖。
    DB_DRIVER = (
        os.getenv("DB_DRIVER")
        or ("sqlite" if os.getenv("PORT") else "mysql")
    ).strip().lower()
    SQLITE_PATH = os.getenv(
        "SQLITE_PATH", os.path.join(BASE_DIR, "data", "english_agent.db")
    )

    # ---------- MySQL ----------
    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", 3306))
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "english_agent")

    # ---------- 大模型 ----------
    LLM_API_KEY = os.getenv("LLM_API_KEY")
    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
    LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-flash")
    LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", 60))
    LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", 1200))
    LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", 0.6))

    # ---------- 业务规则 ----------
    MAX_QUESTION_LENGTH = 1000          # 单次提问最大字符数
    MAX_CONTEXT_MESSAGES = 20           # 送入模型的历史消息条数（约 10 轮）
    HISTORY_PAGE_SIZE = 10              # 历史记录默认分页大小
    ENABLE_LLM_INTENT = _env_bool("ENABLE_LLM_INTENT", "false")

    # ---------- 日志 ----------
    LOG_DIR = os.path.join(BASE_DIR, "logs")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

    # ---------- 启动时自动建表 ----------
    AUTO_MIGRATE = _env_bool("AUTO_MIGRATE", "true")


# 学习模式白名单：前端只能从这里取值，避免随意传参影响 Prompt
LEARNING_MODES = ["综合问答", "单词学习", "语法讲解", "情景对话", "作业辅导", "智能出题"]

# 年级白名单
GRADES = ["一年级", "二年级", "三年级", "四年级", "五年级", "六年级"]

# 英语水平
ENGLISH_LEVELS = ["入门", "初级", "中级", "高级"]
