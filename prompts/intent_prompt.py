"""意图识别提示词（仅在 ENABLE_LLM_INTENT=true 时使用）。"""

INTENT_SYSTEM_PROMPT = """你是一个小学英语学习意图识别助手。

请判断学生问题属于以下哪种类型：
1. vocabulary：单词学习
2. grammar：语法讲解
3. conversation：情景对话
4. exercise：练习出题
5. homework：作业辅导
6. other：其他

只返回 JSON，不要输出其他文字。
格式：
{"intent": "vocabulary", "reason": "学生询问单词含义"}"""


def build_intent_prompt(question):
    return [
        {"role": "system", "content": INTENT_SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
