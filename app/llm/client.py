"""大模型适配层。

把"调用大模型"抽象成接口，好处：
- 没有 Key / 不想花钱时可以换 Mock 实现跑通全链路；
- 更换模型（通义、Kimi、本地模型）只加实现，业务代码不动；
- 外部依赖集中在一处，便于统一处理超时、重试、代理。
"""

from __future__ import annotations

from typing import Protocol

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class LLMError(RuntimeError):
    """大模型调用失败（网络、鉴权、限流、超时等）。"""


def _build_http_client():
    """构造 HTTP 客户端，控制是否沿用系统代理。

    本机开启了系统代理（127.0.0.1:7897），httpx 默认 trust_env=True
    会读取它，导致到 api.deepseek.com 的 TLS 握手失败：
        ConnectError: [SSL: UNEXPECTED_EOF_WHILE_READING]
    同一台机器直连是正常的（实测 200）。
    因此默认 trust_env=False 强制直连，需要走代理时把 LLM_USE_PROXY 设为 true。
    """
    if settings.llm.use_proxy:
        return None  # 交给 SDK 默认行为

    try:
        import httpx2 as _httpx
    except ImportError:
        try:
            import httpx as _httpx
        except ImportError:
            return None

    return _httpx.Client(timeout=settings.llm.timeout_seconds, trust_env=False)


class LLMClient(Protocol):
    """大模型客户端接口。"""

    name: str

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        """返回模型生成的纯文本。"""
        ...


class DeepSeekClient:
    """DeepSeek 实现（OpenAI 兼容接口）。"""

    name = "deepseek"

    def __init__(self) -> None:
        if not settings.llm.configured:
            raise LLMError(
                "未配置 DEEPSEEK_API_KEY。请设置环境变量后重启终端，"
                "或在项目根目录的 .env 中填写。"
            )

        from openai import OpenAI  # 延迟导入：未配置 Key 时不必加载

        kwargs = {
            "api_key": settings.llm.api_key,
            "base_url": settings.llm.base_url,
            "timeout": settings.llm.timeout_seconds,
            "max_retries": settings.llm.max_retries,
        }
        http_client = _build_http_client()
        if http_client is not None:
            kwargs["http_client"] = http_client

        self._client = OpenAI(**kwargs)
        self._model = settings.llm.model

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                # 生成 SQL 需要结果稳定，temperature=0 让同样的输入尽量得到同样的输出
                temperature=0,
                stream=False,
            )
        except Exception as exc:  # noqa: BLE001 - 统一包装成 LLMError
            raise LLMError(f"调用大模型失败: {exc}") from exc

        if not response.choices:
            raise LLMError("大模型返回空 choices")

        content = response.choices[0].message.content or ""
        logger.info(
            "大模型调用完成 model=%s tokens=%s",
            self._model,
            getattr(response.usage, "total_tokens", "?"),
        )
        return content


def build_llm_client() -> LLMClient:
    """按配置构造客户端。当前只有 DeepSeek 一种实现。"""
    return DeepSeekClient()


__all__ = ["LLMClient", "LLMError", "DeepSeekClient", "build_llm_client"]