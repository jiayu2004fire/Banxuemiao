"""日志配置：写入 logs/app.log，按 1MB 轮换，保留 5 个备份。"""

import logging
import os
from logging.handlers import RotatingFileHandler

from config import Config


def setup_logging(app):
    os.makedirs(Config.LOG_DIR, exist_ok=True)

    log_path = os.path.join(Config.LOG_DIR, "app.log")

    # 避免 debug 模式重载时重复添加 handler
    for handler in app.logger.handlers:
        if isinstance(handler, RotatingFileHandler) and getattr(handler, "baseFilename", "") == os.path.abspath(log_path):
            app.logger.setLevel(getattr(logging, Config.LOG_LEVEL, logging.INFO))
            return

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s - %(levelname)s - %(name)s - %(message)s"
    ))
    file_handler.setLevel(getattr(logging, Config.LOG_LEVEL, logging.INFO))

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s"
    ))

    app.logger.setLevel(getattr(logging, Config.LOG_LEVEL, logging.INFO))
    app.logger.addHandler(file_handler)
    app.logger.addHandler(console_handler)

    # 让业务模块里的 logging.getLogger(__name__) 也能落到同一个文件
    root = logging.getLogger()
    root.setLevel(getattr(logging, Config.LOG_LEVEL, logging.INFO))
    if not any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        root.addHandler(file_handler)

    return app
