"""Anthropic (Claude) - Messages API, streaming SSE, gọi HTTP trực tiếp bằng httpx.

Tài liệu: https://platform.claude.com/docs/en/api/messages
- POST /v1/messages, header x-api-key + anthropic-version.
- Luồng: message_start (usage vào) -> content_block_delta (text_delta / thinking_delta)
  -> message_delta (stop_reason, usage ra) -> message_stop. Có thể có event "error"
  giữa luồng (vd. overloaded_error) và "ping".
- API version 2026-10-21 không nhận temperature/top_p/top_k -> không gửi.
- stop_reason "refusal": bộ lọc an toàn từ chối (HTTP 200) -> báo lỗi "refused".
"""

from __future__ import annotations

import base64
from collections.abc import AsyncIterator
from typing import Any

from .base import ChatMessage, HTTPProvider, StreamEvent, Usage, loads
from .errors import ProviderError, status_kind
from .model_info import ModelInfo
from .reasoning import map_reasoning
from .sse import SSEEvent

API_VERSION = "2026-10-21"
# Tự chuyển sang model dự phòng khi bị bộ lọc an toàn từ chối (bật bằng
# "fallbacks" trong models.json cho model hỗ trợ, vd. Claude Opus 5.5 / Sonnet 5.5).
FALLBACK_BETA = "server-side-fallback-2026-07-01"

_ERROR_TYPES = {
    "authentication_error": "auth",
    "permission_error": "permission",
    "billing_error": "quota",
    "not_found_error": "model_not_found",
    "rate_limit_error": "rate_limit",
    "overloaded_error": "overloaded",
    "api_error": "server",
    "timeout_error": "timeout",
    "request_too_large": "context_too_long",
}


class AnthropicProvider(HTTPProvider):
    id = "anthropic"
    label = "Anthropic (Claude)"
    key_env = "ANTHROPIC_API_KEY"
    base_url = "https://api.anthropic.com"

    can_count_tokens = True
    attachment_types = ("application/pdf", "image/png", "image/jpeg", "image/webp", "image/gif")

    @staticmethod
    def _content(m: ChatMessage) -> Any:
        """Chuỗi đơn giản, hoặc mảng block khi có tệp đính kèm / điểm cache."""
        if m.cache_point and not m.attachments and not m.cache_prefix:
            # Cuối lịch sử trò chuyện dài: lượt sau đọc lại toàn bộ phần trước điểm này từ cache.
            return [{"type": "text", "text": m.text, "cache_control": {"type": "ephemeral"}}]
        if m.role == "assistant":
            return m.text
        if not m.attachments and not m.cache_prefix:
            return m.content
        blocks: list[dict[str, Any]] = []
        for a in m.attachments:
            b64 = base64.b64encode(a.data).decode("ascii")
            kind = "document" if a.is_pdf else "image"
            blocks.append({"type": kind, "source": {"type": "base64", "media_type": a.mime, "data": b64}})
        if m.cache_prefix:
            # Prompt caching: phần nguồn dùng lại qua nhiều câu hỏi được cache (đọc lại chỉ
            # tốn ~0,05-0,1 giá input). Câu hỏi nằm sau điểm cache nên không làm hỏng cache.
            blocks.append({"type": "text", "text": m.cache_prefix, "cache_control": {"type": "ephemeral"}})
        if m.content:
            blocks.append({"type": "text", "text": m.content})
        return blocks

    def _body(self, messages, system, model: ModelInfo) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model.model,
            "messages": [{"role": m.role, "content": self._content(m)} for m in messages],
        }
        if system:
            # Đánh dấu cache cho system prompt (dài, giống nhau mọi lượt). Dưới mức tối thiểu
            # (512 token với model mới) thì hãng tự bỏ qua, không lỗi.
            body["system"] = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        return body

    def _headers(self) -> dict[str, str]:
        return {"x-api-key": self.api_key, "anthropic-version": API_VERSION}

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        body = self._body(messages, system, model)
        body["max_tokens"] = max_output_tokens
        body["stream"] = True
        headers = {**self._headers(), "accept": "text/event-stream"}
        fallbacks = model.options.get("fallbacks")
        if fallbacks:
            body["fallbacks"] = fallbacks
            headers["anthropic-beta"] = FALLBACK_BETA
        return f"{self.base_url}/v1/messages", headers, body

    async def count_tokens(self, messages, system, model: ModelInfo, reasoning_level=None) -> int | None:
        """POST /v1/messages/count_tokens - miễn phí, giới hạn riêng (không tính vào hạn mức chat)."""
        body = self._body(messages, system, model)
        plan = map_reasoning(self.id, model, reasoning_level)
        if "thinking" in plan.params:
            body["thinking"] = plan.params["thinking"]
        async with self._client() as client:
            resp = await client.post(f"{self.base_url}/v1/messages/count_tokens",
                                     headers=self._headers(), json=body)
            if resp.status_code >= 400:
                raise await self.abort_from_http(resp)
            return int(resp.json().get("input_tokens") or 0)

    async def parse_events(self, events: AsyncIterator[SSEEvent], model: str):
        usage = Usage()
        stop_reason: str | None = None
        finished = False
        async for ev in events:
            data = loads(ev.data)
            if data is None:
                continue
            kind = data.get("type") or ev.event
            if kind == "content_block_delta":
                delta = data.get("delta") or {}
                if delta.get("type") == "text_delta" and delta.get("text"):
                    yield StreamEvent.token(delta["text"])
                elif delta.get("type") == "thinking_delta" and delta.get("thinking"):
                    yield StreamEvent.thinking(delta["thinking"])
            elif kind == "message_start":
                _merge_usage(usage, (data.get("message") or {}).get("usage") or {})
            elif kind == "message_delta":
                stop_reason = (data.get("delta") or {}).get("stop_reason") or stop_reason
                _merge_usage(usage, data.get("usage") or {})
            elif kind == "message_stop":
                finished = True
                break
            elif kind == "error":
                err = data.get("error") or {}
                code = self._code(err.get("type"), str(err.get("message", "")), err)
                raise self.abort(code, model, detail=f"stream error: {err}")

        if not finished:
            raise self.abort("interrupted", model, detail="luồng kết thúc khi chưa có message_stop")  # i18n-ignore
        if stop_reason == "refusal":
            raise self.abort("refused", model, detail="stop_reason=refusal")
        finish = "length" if stop_reason in ("max_tokens", "model_context_window_exceeded") else "stop"
        yield StreamEvent.make_usage(usage, finish)

    def key_check_request(self):
        return (f"{self.base_url}/v1/models?limit=1",
                {"x-api-key": self.api_key, "anthropic-version": API_VERSION})

    async def lookup_model(self, model_name: str) -> dict[str, Any] | None:
        """GET /v1/models/{id}: nhận cả tên gọi khác (alias) của model."""
        headers = {"x-api-key": self.api_key, "anthropic-version": API_VERSION}
        async with self._client() as client:
            resp = await client.get(f"{self.base_url}/v1/models/{model_name}", headers=headers)
            if resp.status_code == 404:
                return None
            if resp.status_code >= 400:
                raise await self.abort_from_http(resp)
            m = resp.json()
        caps = m.get("capabilities") or {}
        thinking = caps.get("thinking") or {}
        effort = caps.get("effort") or {}
        types = thinking.get("types") or {}
        can_off = bool((types.get("disabled") or {}).get("supported")) if isinstance(types, dict) else False
        return {"model": model_name, "label": m.get("display_name") or model_name,
                "context_window": m.get("max_input_tokens"), "max_output_tokens": m.get("max_tokens"),
                "supports_reasoning": bool(thinking.get("supported") or effort.get("supported")),
                "can_disable_thinking": can_off, "vision": True}

    async def list_remote_models(self) -> list[dict[str, Any]]:
        """GET /v1/models: có max_input_tokens (context window) và capabilities."""
        out: list[dict[str, Any]] = []
        after: str | None = None
        headers = {"x-api-key": self.api_key, "anthropic-version": API_VERSION}
        async with self._client() as client:
            for _ in range(10):  # tối đa 10 trang
                params: dict[str, Any] = {"limit": 100}
                if after:
                    params["after_id"] = after
                resp = await client.get(f"{self.base_url}/v1/models", headers=headers, params=params)
                if resp.status_code >= 400:
                    raise await self.abort_from_http(resp)
                data = resp.json()
                for m in data.get("data") or []:
                    caps = m.get("capabilities") or {}
                    thinking = caps.get("thinking") or {}
                    effort = caps.get("effort") or {}
                    out.append({
                        "model": m.get("id"),
                        "label": m.get("display_name") or m.get("id"),
                        "context_window": m.get("max_input_tokens"),
                        "max_output_tokens": m.get("max_tokens"),
                        "supports_reasoning": bool(thinking.get("supported") or effort.get("supported")),
                    })
                if not data.get("has_more") or not data.get("last_id"):
                    break
                after = data["last_id"]
        return out

    def classify_http_error(self, status, payload, raw, model, retry_after) -> ProviderError:
        err = (payload or {}).get("error") if isinstance(payload, dict) else None
        if isinstance(err, dict):
            code = self._code(err.get("type"), str(err.get("message", "")), err)
        else:
            code = status_kind(status)
        return self.error(code, model, detail=f"HTTP {status}: {raw[:500]}", retry_after=retry_after)

    @staticmethod
    def _code(error_type: Any, message: str, err: dict) -> str:
        low = message.lower()
        if error_type == "invalid_request_error":
            if "credit balance" in low:
                return "quota"
            if "prompt is too long" in low or "context window" in low or "too many tokens" in low:
                return "context_too_long"
            return "bad_request"
        if error_type == "rate_limit_error":
            details = err.get("details") if isinstance(err.get("details"), dict) else {}
            if details.get("error_code") == "enforced_spend_limit_reached" or "spend" in low:
                return "quota"
            return "rate_limit"
        return _ERROR_TYPES.get(str(error_type), "unknown")


def _merge_usage(usage: Usage, u: dict) -> None:
    """input_tokens của Anthropic KHÔNG gồm phần đọc/ghi cache -> cộng lại thành tổng."""
    if not u:
        return
    if any(k in u for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")):
        cache_read = int(u.get("cache_read_input_tokens") or 0)
        cache_write = int(u.get("cache_creation_input_tokens") or 0)
        usage.input_tokens = int(u.get("input_tokens") or 0) + cache_read + cache_write
        usage.cached_input_tokens = cache_read
        usage.cache_write_tokens = cache_write or None
    if u.get("output_tokens") is not None:
        usage.output_tokens = int(u["output_tokens"])

