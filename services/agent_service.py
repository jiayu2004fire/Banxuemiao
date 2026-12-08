"""AI Agent 核心流程：意图识别 → 组织 Prompt → 拼接上下文 → 调用模型。

Agent 与 Flask 路由解耦：路由只负责取参数、存数据、返回响应。
"""

import logging

from config import Config
from prompts.teacher_prompt import build_teacher_prompt
from services.conversation_service import get_context_messages
from services.intent_service import recognize_intent
from services.llm_service import call_llm

logger = logging.getLogger(__name__)


def build_messages(student, question, learning_mode="综合问答", conversation_id=None):
    """把「学生档案 + 历史消息 + 当前问题」组装成模型需要的 messages。"""

    system_prompt = build_teacher_prompt(student, learning_mode)

    history = []
    if conversation_id:
        history = get_context_messages(conversation_id, Config.MAX_CONTEXT_MESSAGES)

    messages = [{"role": "system", "content": system_prompt}]

    for item in history:
        if item["role"] in ("user", "assistant") and item["content"]:
            messages.append({"role": item["role"], "content": item["content"]})

    messages.append({"role": "user", "content": question})

    return messages, len(history)


def run_agent(student, question, learning_mode="综合问答", conversation_id=None):
    """执行一次完整问答，返回答案和诊断信息。"""

    intent_info = recognize_intent(question)

    messages, history_count = build_messages(
        student=student,
        question=question,
        learning_mode=learning_mode,
        conversation_id=conversation_id,
    )

    logger.info(
        "调用模型：mode=%s intent=%s history=%s messages=%s",
        learning_mode, intent_info["intent"], history_count, len(messages),
    )

    answer = call_llm(messages)

    # 记录类型：优先用意图，方便后续学情分析
    question_type = intent_info["intent"]

    return {
        "answer": answer,
        "question_type": question_type,
        "intent": intent_info,
        "history_count": history_count,
    }
