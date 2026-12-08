"""意图识别：判断学生到底想做什么。

默认使用关键词规则（零 Token 消耗、响应快、可预测）；
在 .env 里开启 ENABLE_LLM_INTENT=true 后，会额外调用大模型给出更细的判断。
"""

import json
import logging

from config import Config
from prompts.intent_prompt import build_intent_prompt

logger = logging.getLogger(__name__)

# intent -> 推荐的学习模式
INTENT_TO_MODE = {
    "vocabulary": "单词学习",
    "grammar": "语法讲解",
    "conversation": "情景对话",
    "exercise": "智能出题",
    "homework": "作业辅导",
    "other": "综合问答",
}

# 顺序即优先级：越具体的意图越靠前
KEYWORD_RULES = [
    ("exercise", ["出题", "几道题", "练习题", "做题", "考考我", "测试我", "quiz", "exercise"]),
    ("homework", ["作业", "这道题", "为什么错", "错在哪", "批改", "检查答案", "homework", "correct my"]),
    ("grammar", ["语法", "时态", "一般现在时", "一般过去时", "第三人称", "单数", "复数", "句型",
                 "介词", "冠词", "grammar", "tense"]),
    ("conversation", ["对话", "情景", "口语", "聊天", "角色扮演", "conversation", "dialogue"]),
    ("vocabulary", ["单词", "什么意思", "的意思", "怎么读", "音标", "翻译", "怎么拼", "怎么念",
                    "vocabulary", "what does", "mean"]),
]


def _rule_based(question):
    text = (question or "").lower()

    for intent, keywords in KEYWORD_RULES:
        for keyword in keywords:
            if keyword.lower() in text:
                return intent, f"命中关键词「{keyword}」"

    return "other", "未命中关键词，按综合问答处理"


def _llm_based(question):
    """可选的模型识别，失败时返回 None 由调用方回退到规则。"""

    try:
        from services.llm_service import call_llm

        raw = call_llm(build_intent_prompt(question), temperature=0, max_tokens=120)
        data = json.loads(raw.strip().strip("`"))

        intent = data.get("intent")
        if intent in INTENT_TO_MODE:
            return intent, data.get("reason", "模型识别")

    except Exception as exc:  # 识别失败不应影响主流程
        logger.warning("模型意图识别失败，回退规则：%s", exc)

    return None


def recognize_intent(question):
    """返回 {intent, suggested_mode, reason, source}。"""

    intent, reason = _rule_based(question)
    source = "rule"

    if Config.ENABLE_LLM_INTENT and intent == "other":
        result = _llm_based(question)
        if result:
            intent, reason = result
            source = "llm"

    return {
        "intent": intent,
        "suggested_mode": INTENT_TO_MODE.get(intent, "综合问答"),
        "reason": reason,
        "source": source,
    }
