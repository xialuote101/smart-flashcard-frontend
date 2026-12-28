"""OpenAI 兼容的大模型客户端（DeepSeek / 通义千问 / 智谱等）。

只用标准库 + httpx 直接调用 {api_base}/chat/completions，不绑定具体厂商 SDK。
- 密钥只从环境变量注入（Settings.llm_api_key），不写入数据库、不打印到日志；
- 对超时、网络错误、429 与 5xx 做指数退避重试；401/403 直接报鉴权失败；其余 4xx 不重试；
- 测试可注入 httpx.MockTransport 与 sleep 函数，不产生真实网络请求。
"""

from __future__ import annotations

import logging
import time
from typing import Any, Callable

import httpx

from .config import Settings
from .exceptions import LLMConfigError, LLMError

logger = logging.getLogger("app.ai.llm")

_RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


class LLMClient:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.settings = settings
        self._sleep = sleep
        self._client = httpx.Client(
            timeout=httpx.Timeout(settings.llm_timeout, connect=min(10.0, settings.llm_timeout)),
            transport=transport,
            headers={"Content-Type": "application/json"},
        )

    def close(self) -> None:
        self._client.close()

    def _endpoint(self) -> str:
        return self.settings.llm_api_base.rstrip("/") + "/chat/completions"

    def _payload(self, prompt: str, system: str | None) -> dict[str, Any]:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": messages,
            "temperature": self.settings.llm_temperature,
            "max_tokens": self.settings.llm_max_tokens,
            "stream": False,
        }
        if self.settings.llm_json_mode:
            payload["response_format"] = {"type": "json_object"}
        return payload

    def generate(self, prompt: str, *, system: str | None = None) -> str:
        """调用大模型并返回文本内容；失败抛出 LLMError / LLMConfigError。"""
        key = (self.settings.llm_api_key or "").strip()
        if not key:
            raise LLMConfigError("大模型尚未配置：请在后端环境变量 AI_LLM_API_KEY 中填写接口密钥")
        if not (prompt or "").strip():
            raise LLMError("Prompt 不能为空")

        url = self._endpoint()
        payload = self._payload(prompt, system)
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        max_retries = max(0, int(self.settings.llm_max_retries))
        last_error = ""

        for attempt in range(max_retries + 1):
            try:
                response = self._client.post(url, json=payload, headers=headers)
            except httpx.TimeoutException:
                last_error = "调用大模型超时"
                logger.warning("LLM 请求超时（第 %d 次尝试），模型=%s", attempt + 1, self.settings.llm_model)
            except httpx.HTTPError as exc:
                last_error = f"调用大模型网络错误：{exc.__class__.__name__}"
                logger.warning("LLM 网络错误（第 %d 次尝试）：%s", attempt + 1, exc.__class__.__name__)
            else:
                status = response.status_code
                if 200 <= status < 300:
                    return self._parse_response(response)
                if status in (401, 403):
                    raise LLMError(f"大模型鉴权失败（HTTP {status}），请检查 AI_LLM_API_KEY 是否正确")
                if status not in _RETRYABLE_STATUS:
                    detail = self._safe_detail(response)
                    raise LLMError(f"大模型请求被拒绝（HTTP {status}）：{detail}")
                last_error = f"大模型服务暂时不可用（HTTP {status}）"
                if status == 429:
                    last_error = "大模型接口限流（HTTP 429），请稍后重试或降低生成数量"
                logger.warning("LLM 返回 HTTP %s（第 %d 次尝试），将重试", status, attempt + 1)

            if attempt < max_retries:
                self._sleep(min(0.5 * (2**attempt), 4.0))

        raise LLMError(f"{last_error}（已重试 {max_retries} 次）")

    def _parse_response(self, response: httpx.Response) -> str:
        try:
            data = response.json()
        except ValueError as exc:
            raise LLMError("大模型返回的不是合法 JSON 响应") from exc
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("大模型响应格式异常，缺少 choices[0].message.content") from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMError("大模型返回内容为空")
        return content

    @staticmethod
    def _safe_detail(response: httpx.Response) -> str:
        """截取错误响应中的简短信息（不包含密钥；仅用于排错提示）。"""
        try:
            data = response.json()
            if isinstance(data, dict):
                error = data.get("error")
                if isinstance(error, dict) and error.get("message"):
                    return str(error["message"])[:200]
                if data.get("message"):
                    return str(data["message"])[:200]
        except ValueError:
            pass
        return (response.text or "").strip()[:200] or "无详细信息"
