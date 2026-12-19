"""Nhà cung cấp tuỳ chỉnh (cổng API bên thứ 3) do người dùng thêm trong Cài đặt:

- "anthropic" (Anthropic Compatible): API kiểu Claude Messages - POST {base}/v1/messages,
  header x-api-key + anthropic-version. Vd. cổng Anthropic của DeepSeek, GLM, Kimi, các proxy.
- "openai" (OpenAI Compatible): API kiểu OpenAI Chat Completions - POST {base}/chat/completions,
  header Authorization: Bearer. Đa số cổng bên thứ 3 (LiteLLM, vLLM, Ollama, OneAPI, các dịch vụ
  bán lại key...) dùng chuẩn này và gọi được model của nhiều hãng (GPT, Claude, Gemini...).

Theo yêu cầu: nhà cung cấp tuỳ chỉnh KHÔNG có mức suy luận (không gửi tham số suy luận nào).
Request gửi đi ở dạng đơn giản nhất (không cache_control, không tệp đính kèm, system là chuỗi)
để hợp với càng nhiều cổng càng tốt.

Key lưu trong backend/.env (biến CUSTOM_<MÃ>_API_KEY), KHÔNG lưu trong database, nên bản sao
lưu .zip không chứa key.
"""

from __future__ import annotations

import os
import re
from typing import Any

from ..i18n import tr
from .anthropic import AnthropicProvider
from .base import ChatMessage, Usage
from .model_info import ModelInfo
from .openai_compat import OpenAICompatProvider

KINDS = ("anthropic", "openai")
KIND_LABELS = {"anthropic": "Anthropic Compatible", "openai": "OpenAI Compatible"}
MAX_CUSTOM_PROVIDERS = 20
CUSTOM_DEFAULT_OUTPUT = 8_192  # an toàn cho đa số model / cổng (nhiều cổng chặn > 8K)
_ID_OK = re.compile(r"^custom-([a-z0-9]{6,32})$")


def is_custom_id(provider_id: str) -> bool:
    return bool(_ID_OK.match(provider_id or ""))


def key_env_for(provider_id: str) -> str:
    m = _ID_OK.match(provider_id)
    return f"CUSTOM_{m.group(1).upper()}_API_KEY" if m else ""


def normalize_base_url(url: str, kind: str) -> str:
    """Bỏ khoảng trắng, "/" cuối và phần đường dẫn endpoint người dùng lỡ dán thừa."""
    url = (url or "").strip().rstrip("/")
    for tail in ("/chat/completions", "/v1/messages", "/messages", "/completions", "/models"):
        if url.endswith(tail):
            url = url[: -len(tail)].rstrip("/")
    if kind == "anthropic" and url.endswith("/v1"):
        url = url[:-3]  # AnthropicProvider tự thêm /v1/...
    return url


class _CustomMixin:
    """Thông tin chung của nhà cung cấp tuỳ chỉnh (tên hiển thị, loại, base URL)."""

    custom = True
    kind = ""
    default_max_output_tokens = CUSTOM_DEFAULT_OUTPUT
    attachment_types: tuple[str, ...] = ()  # không gửi ảnh/PDF: không biết cổng/model có đọc được

    def _setup(self, provider_id: str, label: str) -> None:
        self.id = provider_id
        self.label = label
        self.key_env = key_env_for(provider_id)

    def error(self, code: str, model: str = "", detail: str = "", retry_after: float | None = None):
        err = super().error(code, model, detail, retry_after)  # type: ignore[misc]
        if code in ("auth", "missing_key"):
            # Không nhắc tên biến .env kỹ thuật: hướng dẫn sửa ngay trên web.
            err.message = tr("API key của {provider} không hợp lệ, đã hết hạn hoặc đã bị thu hồi. Hãy kiểm tra "
                             "lại key, rồi bấm \"Sửa kết nối\" trong Cài đặt → AI & API key để nhập key mới.",
                             provider=self.label)
        elif code == "model_not_found":
            err.message = tr('Cổng {provider} không có model "{model}" (hoặc key không được dùng model này). '
                             "Hãy kiểm tra lại đúng tên model.", provider=self.label, model=model)
        return err


class CustomAnthropicProvider(_CustomMixin, AnthropicProvider):
    kind = "anthropic"
    can_count_tokens = False  # nhiều cổng không có /v1/messages/count_tokens

    def __init__(self, provider_id: str, label: str, api_key: str | None, base_url: str, *, timeout: float = 300):
        super().__init__(api_key, timeout=timeout, base_url=normalize_base_url(base_url, "anthropic"))
        self._setup(provider_id, label)

    def _headers(self) -> dict[str, str]:
        # Một số cổng nhận Bearer thay cho x-api-key: gửi cả hai. Dùng phiên bản API phổ biến nhất.
        return {"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                "Authorization": f"Bearer {self.api_key}"}

    def _body(self, messages, system, model: ModelInfo) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model.model,
            "messages": [{"role": m.role, "content": m.text} for m in messages],
        }
        if system:
            body["system"] = system
        return body

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        body = self._body(messages, system, model)
        body["max_tokens"] = max_output_tokens
        body["stream"] = True
        return f"{self.base_url}/v1/messages", {**self._headers(), "accept": "text/event-stream"}, body

    def key_check_request(self):
        return f"{self.base_url}/v1/models", self._headers()

    async def list_remote_models(self) -> list[dict[str, Any]]:
        async with self._client() as client:
            resp = await client.get(f"{self.base_url}/v1/models", headers=self._headers(), params={"limit": 1000})
            if resp.status_code >= 400:
                raise await self.abort_from_http(resp)
            data = resp.json()
        items = data.get("data") if isinstance(data, dict) else data
        out = []
        for m in items or []:
            if isinstance(m, dict) and m.get("id"):
                out.append({"model": str(m["id"]), "label": str(m.get("display_name") or m["id"]),
                            "context_window": m.get("max_input_tokens") or m.get("context_length"),
                            "max_output_tokens": m.get("max_tokens"), "supports_reasoning": False})
        return out


class CustomOpenAIProvider(_CustomMixin, OpenAICompatProvider):
    kind = "openai"
    max_tokens_field = "max_tokens"  # cổng cũ không hiểu max_completion_tokens
    reasoning_fields = ("reasoning_content", "reasoning")

    def __init__(self, provider_id: str, label: str, api_key: str | None, base_url: str, *, timeout: float = 300):
        super().__init__(api_key, timeout=timeout, base_url=normalize_base_url(base_url, "openai"))
        self._setup(provider_id, label)

    def build_request(self, messages: list[ChatMessage], system, model: ModelInfo, max_output_tokens):
        # Chỉ gửi chữ (không ảnh), system là một tin nhắn "system" bình thường.
        msgs: list[dict[str, Any]] = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs += [{"role": m.role, "content": m.text} for m in messages]
        body: dict[str, Any] = {"model": model.model, "messages": msgs, "stream": True,
                                "max_tokens": max_output_tokens, "stream_options": {"include_usage": True}}
        return f"{self.base_url}/chat/completions", self.headers(), body

    def merge_usage(self, usage: Usage, u: dict) -> None:
        super().merge_usage(usage, u)
        usage.cost_usd = None  # "cost" của cổng bên thứ 3 có thể không phải USD -> không dùng

    def remote_model(self, m: dict) -> dict[str, Any]:
        out = super().remote_model(m)
        out["supports_reasoning"] = False
        return out


def build_custom_provider(item: dict, timeout: float = 300):
    """Provider cho một nhà cung cấp tuỳ chỉnh đã lưu; key đọc từ biến môi trường (backend/.env)."""
    cls = CustomAnthropicProvider if item.get("kind") == "anthropic" else CustomOpenAIProvider
    key = os.environ.get(key_env_for(str(item["id"])), "")
    return cls(str(item["id"]), str(item.get("label") or tr("Nhà cung cấp tuỳ chỉnh")), key,
               str(item.get("base_url") or ""), timeout=timeout)


__all__ = ["CUSTOM_DEFAULT_OUTPUT", "CustomAnthropicProvider", "CustomOpenAIProvider", "KINDS", "KIND_LABELS",
           "MAX_CUSTOM_PROVIDERS", "build_custom_provider", "is_custom_id", "key_env_for", "normalize_base_url"]
