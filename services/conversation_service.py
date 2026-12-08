"""会话与消息（conversations / messages）。

职责划分：
- messages：保存 role + content 的消息流水，是构建模型上下文的唯一来源
- chat_records：由 learning_service 在同一事务里写入问答台账
"""

import logging

from config import Config
from database.db import fetch_all, fetch_one, get_cursor
from services.learning_service import insert_chat_record

logger = logging.getLogger(__name__)


def get_or_create_conversation(user_id, session_id):
    """按 (用户, 浏览器会话标识) 查找会话，没有就建一个。

    唯一索引是 (user_id, session_id)，所以同一浏览器里换账号登录也不会冲突。
    """

    conversation = fetch_one(
        "SELECT id, user_id, session_id, title, created_at, updated_at "
        "FROM conversations WHERE user_id = %s AND session_id = %s",
        (user_id, session_id),
    )

    if conversation:
        return conversation

    with get_cursor(commit=True) as cursor:
        cursor.execute(
            "INSERT INTO conversations (user_id, session_id, title) VALUES (%s, %s, %s)",
            (user_id, session_id, "新的对话"),
        )
        conversation_id = cursor.lastrowid

    logger.info("创建新会话 user_id=%s conversation_id=%s", user_id, conversation_id)

    return fetch_one(
        "SELECT id, user_id, session_id, title, created_at, updated_at "
        "FROM conversations WHERE id = %s",
        (conversation_id,),
    )


def get_conversation(conversation_id, user_id):
    """带权限校验的会话查询，防止通过猜 ID 读到别人的会话。"""

    return fetch_one(
        "SELECT id, user_id, session_id, title, created_at, updated_at "
        "FROM conversations WHERE id = %s AND user_id = %s",
        (conversation_id, user_id),
    )


def get_context_messages(conversation_id, limit=None):
    """取最近 N 条消息，按时间正序返回，直接可用于 messages。

    先倒序取最近 limit 条，再反转成正序，避免历史太长时把全部内容发给模型。
    """

    limit = limit or Config.MAX_CONTEXT_MESSAGES

    rows = fetch_all(
        """
        SELECT role, content
        FROM messages
        WHERE conversation_id = %s
        ORDER BY id DESC
        LIMIT %s
        """,
        (conversation_id, limit),
    )

    return list(reversed(rows))


def get_messages(conversation_id, limit=50):
    """页面展示用：取最近 limit 条消息，返回时间正序的展示数据。"""

    rows = fetch_all(
        """
        SELECT id, role, content, created_at
        FROM messages
        WHERE conversation_id = %s
        ORDER BY id DESC
        LIMIT %s
        """,
        (conversation_id, limit),
    )

    rows = list(reversed(rows))

    for item in rows:
        if item.get("created_at"):
            item["time_text"] = item["created_at"].strftime("%H:%M")

    return rows


def add_turn(conversation_id, user_id, student_id, question, answer,
             learning_mode="综合问答", question_type=None):
    """把一轮问答写入数据库：2 条消息 + 1 条台账，同一个事务。"""

    with get_cursor(commit=True) as cursor:
        cursor.execute(
            "INSERT INTO messages (conversation_id, user_id, role, content) VALUES (%s, %s, %s, %s)",
            (conversation_id, user_id, "user", question),
        )
        cursor.execute(
            "INSERT INTO messages (conversation_id, user_id, role, content) VALUES (%s, %s, %s, %s)",
            (conversation_id, user_id, "assistant", answer),
        )

        insert_chat_record(
            cursor,
            student_id=student_id,
            user_id=user_id,
            conversation_id=conversation_id,
            question=question,
            answer=answer,
            question_type=question_type or learning_mode,
            learning_mode=learning_mode,
        )

        # 会话标题取第一次提问，方便以后做会话列表
        cursor.execute(
            """
            UPDATE conversations
            SET updated_at = NOW(),
                title = CASE
                    WHEN title = '新的对话' THEN %s
                    ELSE title
                END
            WHERE id = %s
            """,
            (question[:30], conversation_id),
        )

    logger.info(
        "本轮问答已入库 conversation_id=%s mode=%s len_q=%s len_a=%s",
        conversation_id, learning_mode, len(question), len(answer),
    )


def count_messages(conversation_id):
    row = fetch_one(
        "SELECT COUNT(*) AS total FROM messages WHERE conversation_id = %s",
        (conversation_id,),
    )
    return int(row["total"]) if row else 0


def clear_conversation(conversation_id, user_id):
    """清空当前会话的聊天内容（消息 + 台账），保留会话外壳。"""

    if not get_conversation(conversation_id, user_id):
        raise PermissionError("无权清空该会话")

    with get_cursor(commit=True) as cursor:
        cursor.execute(
            "DELETE FROM chat_records WHERE conversation_id = %s AND user_id = %s",
            (conversation_id, user_id),
        )
        cursor.execute(
            "DELETE FROM messages WHERE conversation_id = %s",
            (conversation_id,),
        )
        cursor.execute(
            "UPDATE conversations SET title = '新的对话', updated_at = NOW() WHERE id = %s",
            (conversation_id,),
        )

    logger.info("清空会话 conversation_id=%s user_id=%s", conversation_id, user_id)


def list_conversations(user_id, limit=20):
    rows = fetch_all(
        """
        SELECT c.id, c.title, c.updated_at,
               (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
        FROM conversations c
        WHERE c.user_id = %s
        ORDER BY c.updated_at DESC
        LIMIT %s
        """,
        (user_id, limit),
    )

    for item in rows:
        if item.get("updated_at"):
            item["updated_at"] = item["updated_at"].strftime("%Y-%m-%d %H:%M")

    return rows
