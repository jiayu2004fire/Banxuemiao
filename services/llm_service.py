"""大模型调用模块（DeepSeek / 任意 OpenAI 兼容接口）。

只做一件事：把 messages 发出去，把文本拿回来。
换模型服务商时，只需要改 config.py 里的 LLM_BASE_URL 和 LLM_MODEL。
"""

import logging
import time

import requests

from config import Config

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """模型调用失败（网络、鉴权、额度、返回格式等）。"""


def is_configured():
    return bool(Config.LLM_API_KEY)


def call_llm(messages, temperature=None, max_tokens=None, retries=2):
    """调用 Chat Completions 接口，返回纯文本答案。

    messages: [{"role": "system|user|assistant", "content": "..."}]
    retries: 网络类错误的重试次数（不含首次）
    """

    if not Config.LLM_API_KEY:
        raise LLMError("未配置 LLM_API_KEY，请检查 .env")

    url = Config.LLM_BASE_URL.rstrip("/") + "/chat/completions"

    headers = {
        "Authorization": f"Bearer {Config.LLM_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": Config.LLM_MODEL,
        "messages": messages,
        "temperature": Config.LLM_TEMPERATURE if temperature is None else temperature,
        "max_tokens": Config.LLM_MAX_TOKENS if max_tokens is None else max_tokens,
        "stream": False,
    }

    last_error = None

    for attempt in range(retries + 1):
        try:
            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=Config.LLM_TIMEOUT,
            )
        except requests.Timeout as exc:
            last_error = LLMError(f"模型响应超时（{Config.LLM_TIMEOUT}s）")
            logger.warning("第 %s 次调用超时：%s", attempt + 1, exc)
        except requests.RequestException as exc:
            last_error = LLMError(f"模型网络请求失败：{exc}")
            logger.warning("第 %s 次调用网络异常：%s", attempt + 1, exc)
        else:
            if response.status_code == 200:
                return _extract_answer(response)

            # 4xx 一般是参数或密钥问题，重试没有意义
            if 400 <= response.status_code < 500 and response.status_code != 429:
                raise LLMError(
                    f"模型接口返回 {response.status_code}：{response.text[:200]}"
                )

            last_error = LLMError(f"模型接口返回 {response.status_code}")
            logger.warning("第 %s 次调用返回 %s", attempt + 1, response.status_code)

        if attempt < retries:
            time.sleep(1 + attempt)

    raise last_error or LLMError("模型调用失败")


def _extract_answer(response):
    try:
        data = response.json()
        answer = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError) as exc:
        raise LLMError(f"模型返回格式异常：{exc}") from exc

    if not answer or not answer.strip():
        raise LLMError("模型返回了空内容")

    return answer.strip()
