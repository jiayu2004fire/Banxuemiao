"""问答台账（chat_records）读写：历史分页、学习统计。

问答台账一问一答一行，适合分页展示和统计；
messages 表保留消息粒度，适合还原模型上下文。两者在同一事务里写入，保持一致。
"""

import logging

from database.db import fetch_all, fetch_one, get_cursor

logger = logging.getLogger(__name__)

# 意图代码 -> 给小朋友看的中文标签
TYPE_LABELS = {
    "vocabulary": "单词",
    "grammar": "语法",
    "conversation": "对话",
    "exercise": "练习",
    "homework": "作业",
    "other": "综合",
}


def insert_chat_record(cursor, student_id, user_id, conversation_id,
                       question, answer, question_type=None, learning_mode=None):
    """在调用方的事务里插入一条问答记录（供 conversation_service 复用）。"""

    cursor.execute(
        """
        INSERT INTO chat_records
            (student_id, user_id, conversation_id, question, answer, question_type, learning_mode)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (student_id, user_id, conversation_id, question, answer, question_type, learning_mode),
    )
    return cursor.lastrowid


def save_chat_record(student_id, question, answer, question_type=None,
                     learning_mode=None, user_id=None, conversation_id=None):
    """独立事务保存一条问答（兼容 V1 的调用方式）。"""

    with get_cursor(commit=True) as cursor:
        record_id = insert_chat_record(
            cursor, student_id, user_id, conversation_id,
            question, answer, question_type, learning_mode,
        )

    logger.info("问答记录已保存 record_id=%s", record_id)
    return record_id


def get_chat_history(user_id, page=1, page_size=10):
    """按用户分页查询历史问答，返回 (记录列表, 总条数, 总页数)。"""

    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 100))
    offset = (page - 1) * page_size

    total_row = fetch_one(
        "SELECT COUNT(*) AS total FROM chat_records WHERE user_id = %s",
        (user_id,),
    )
    total = int(total_row["total"]) if total_row else 0

    records = fetch_all(
        """
        SELECT id, question, answer, question_type, learning_mode, created_at
        FROM chat_records
        WHERE user_id = %s
        ORDER BY created_at DESC, id DESC
        LIMIT %s OFFSET %s
        """,
        (user_id, page_size, offset),
    )

    for item in records:
        if item.get("created_at"):
            item["created_at"] = item["created_at"].strftime("%Y-%m-%d %H:%M")

        question_type = item.get("question_type")
        item["question_type_text"] = TYPE_LABELS.get(question_type, question_type or "综合")

    total_pages = max(1, (total + page_size - 1) // page_size)

    return records, total, total_pages


def get_statistics(user_id):
    """学习统计：总轮数、各模式分布、最近活跃情况。"""

    summary = fetch_one(
        """
        SELECT COUNT(*) AS total_turns,
               MIN(created_at) AS first_at,
               MAX(created_at) AS last_at,
               COUNT(DISTINCT DATE(created_at)) AS active_days
        FROM chat_records
        WHERE user_id = %s
        """,
        (user_id,),
    ) or {}

    by_mode = fetch_all(
        """
        SELECT COALESCE(learning_mode, '综合问答') AS mode, COUNT(*) AS turns
        FROM chat_records
        WHERE user_id = %s
        GROUP BY COALESCE(learning_mode, '综合问答')
        ORDER BY turns DESC
        """,
        (user_id,),
    )

    recent_days = fetch_one(
        """
        SELECT COUNT(*) AS turns
        FROM chat_records
        WHERE user_id = %s AND created_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)
        """,
        (user_id,),
    ) or {}

    return {
        "total_turns": int(summary.get("total_turns") or 0),
        "active_days": int(summary.get("active_days") or 0),
        "last_7_days": int(recent_days.get("turns") or 0),
        "first_at": summary.get("first_at").strftime("%Y-%m-%d") if summary.get("first_at") else None,
        "last_at": summary.get("last_at").strftime("%Y-%m-%d %H:%M") if summary.get("last_at") else None,
        "by_mode": [{"mode": row["mode"], "turns": int(row["turns"])} for row in by_mode],
    }
