"""OpenAI - Responses API, streaming SSE, gọi HTTP trực tiếp bằng httpx.

Tài liệu: https://developers.openai.com/api/docs/guides/streaming-responses
- POST /v1/responses, header Authorization: Bearer <key>.
- Luồng: response.output_text.delta (chữ), response.reasoning_summary_text.delta
  (tóm tắt suy luận, nếu có), response.completed / response.incomplete (usage),
  response.failed hoặc event "error" khi có lỗi.
- store=false: không lưu hội thoại (và tài liệu) trên máy chủ OpenAI.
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

_NON_CHAT = ("embedding", "image", "dall-e", "tts", "whisper", "transcribe", "audio",
             "realtime", "live", "moderation", "search", "babbage", "davinci", "sora")

_ERROR_CODES = {
    "invalid_api_key": "auth",
    "invalid_authentication": "auth",
    "insufficient_quota": "quota",
    "billing_hard_limit_reached": "quota",
    "rate_limit_exceeded": "rate_limit",
    "model_not_found": "model_not_found",
    "context_length_exceeded": "context_too_long",
    "server_error": "server",
    "server_is_overloaded": "overloaded",
    "slow_down": "overloaded",
    "invalid_prompt": "bad_request",
}


class OpenAIProvider(HTTPProvider):
    id = "openai"
    label = "OpenAI"
    key_env = "OPENAI_API_KEY"
    base_url = "https://api.openai.com"

    can_count_tokens = True
    attachment_types = ("application/pdf", "image/png", "image/jpeg", "image/webp", "image/gif")

    @staticmethod
    def _content(m: ChatMessage, explicit_cache: bool) -> Any:
        if m.role == "assistant":
            return m.text
        if not m.attachments and not m.cache_prefix:
            return m.content
        parts: list[dict[str, Any]] = []
        for a in m.attachments:
            b64 = base64.b64encode(a.data).decode("ascii")
            if a.is_pdf:
                parts.append({"type": "input_file", "filename": a.name or "document.pdf",
                              "file_data": f"data:application/pdf;base64,{b64}", "detail": "high"})
            else:
                parts.append({"type": "input_image", "image_url": f"data:{a.mime};base64,{b64}",
                              "detail": "high"})
        if m.cache_prefix:
            block: dict[str, Any] = {"type": "input_text", "text": m.cache_prefix}
            if explicit_cache:
                # GPT-5.6+: điểm cache ngay sau phần nguồn; câu hỏi phía sau không bị ghi cache.
                block["prompt_cache_breakpoint"] = {"mode": "explicit"}
            parts.append(block)
        if m.content:
            parts.append({"type": "input_text", "text": m.content})
        return parts

    def _body(self, messages, system, model: ModelInfo) -> dict[str, Any]:
        # Cache tường minh chỉ có ở GPT-5.6 trở lên -> bật bằng options.explicit_cache trong
        # models.json. Model cũ: OpenAI tự cache theo tiền tố, không cần làm gì.
        explicit = bool(model.options.get("explicit_cache"))
        body: dict[str, Any] = {
            "model": model.model,
            "input": [{"role": m.role, "content": self._content(m, explicit)} for m in messages],
        }
        if system:
            body["instructions"] = system
        if explicit and any(m.cache_prefix for m in messages):
            body["prompt_cache_options"] = {"mode": "explicit"}
        return body

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        body = self._body(messages, system, model)
        body.update({"stream": True, "store": False, "max_output_tokens": max_output_tokens})
        headers = {"Authorization": f"Bearer {self.api_key}", "accept": "text/event-stream"}
        return f"{self.base_url}/v1/responses", headers, body

    async def count_tokens(self, messages, system, model: ModelInfo, reasoning_level=None) -> int | None:
        """POST /v1/responses/input_tokens - đếm chính xác, miễn phí."""
        body = self._body(messages, system, model)
        body.pop("prompt_cache_options", None)
        plan = map_reasoning(self.id, model, reasoning_level)
        if "reasoning" in plan.params:
            body["reasoning"] = {"effort": plan.params["reasoning"]["effort"]}
        async with self._client() as client:
            resp = await client.post(f"{self.base_url}/v1/responses/input_tokens",
                                     headers={"Authorization": f"Bearer {self.api_key}"}, json=body)
            if resp.status_code >= 400:
                raise await self.abort_from_http(resp)
            return int(resp.json().get("input_tokens") or 0)

    async def parse_events(self, events: AsyncIterator[SSEEvent], model: str):
        async for ev in events:
            data = loads(ev.data)
            if data is None:
                continue
            kind = data.get("type") or ev.event
            if kind in ("response.output_text.delta", "response.refusal.delta"):
                # refusal.delta: lời từ chối của model, hiển thị như câu trả lời.
                if data.get("delta"):
                    yield StreamEvent.token(data["delta"])
            elif kind in ("response.reasoning_summary_text.delta", "response.reasoning_text.delta"):
                if data.get("delta"):
                    yield StreamEvent.thinking(data["delta"])
            elif kind == "response.completed":
                yield StreamEvent.make_usage(_usage(data.get("response")), "stop")
                return
            elif kind == "response.incomplete":
                response = data.get("response") or {}
                reason = (response.get("incomplete_details") or {}).get("reason")
                if reason == "content_filter":
                    raise self.abort("refused", model, detail="incomplete: content_filter")
                yield StreamEvent.make_usage(_usage(response), "length")
                return
            elif kind == "response.failed":
                err = (data.get("response") or {}).get("error") or {}
                raise self.abort(_code(err.get("code"), str(err.get("message", ""))), model,
                                 detail=f"response.failed: {err}")
            elif kind == "error":
                raise self.abort(_code(data.get("code"), str(data.get("message", ""))), model,
                                 detail=f"stream error: {data}")
        raise self.abort("interrupted", model, detail="luồng kết thúc khi chưa có response.completed")  # i18n-ignore

    def key_check_request(self):
        return f"{self.base_url}/v1/models", {"Authorization": f"Bearer {self.api_key}"}

    async def lookup_model(self, model_name: str) -> dict[str, Any] | None:
        """GET /v1/models/{id}: 404 nếu tài khoản không có model này."""
        async with self._client() as client:
            resp = await client.get(f"{self.base_url}/v1/models/{model_name}",
                                    headers={"Authorization": f"Bearer {self.api_key}"})
            if resp.status_code == 404:
                return None
            if resp.status_code >= 400:
                raise await self.abort_from_http(resp)
        if any(x in model_name for x in _NON_CHAT):
            return None
        return {"model": model_name, "label": model_name, "context_window": None,
                "max_output_tokens": None, "supports_reasoning": None, "vision": True}

    async def list_remote_models(self) -> list[dict[str, Any]]:
        """GET /v1/models: chỉ có id (không có context window / khả năng suy luận)."""
        async with self._client() as client:
            resp = await client.get(f"{self.base_url}/v1/models",
                                    headers={"Authorization": f"Bearer {self.api_key}"})
            if resp.status_code >= 400:
                raise await self.abort_from_http(resp)
            data = resp.json()
        out = []
        for m in data.get("data") or []:
            mid = str(m.get("id") or "")
            # Chỉ gợi ý model chat (bỏ embedding, ảnh, giọng nói, kiểm duyệt...).
            if not mid or any(x in mid for x in _NON_CHAT):
                continue
            out.append({"model": mid, "label": mid, "context_window": None,
                        "max_output_tokens": None, "supports_reasoning": None,
                        "created": m.get("created")})
        out.sort(key=lambda m: -(m.get("created") or 0))
        return out

    def classify_http_error(self, status, payload, raw, model, retry_after) -> ProviderError:
        err = (payload or {}).get("error") if isinstance(payload, dict) else None
        code = status_kind(status)
        if isinstance(err, dict):
            specific = _code(err.get("code") or err.get("type"), str(err.get("message", "")),
                             default="")
            if specific:
                code = specific
            if status == 401:
                code = "auth"
        return self.error(code, model, detail=f"HTTP {status}: {raw[:500]}", retry_after=retry_after)


def _code(code: Any, message: str, default: str = "unknown") -> str:
    code = str(code or "")
    if code in _ERROR_CODES:
        return _ERROR_CODES[code]
    if "policy" in code or "safety" in code:
        return "refused"
    low = message.lower()
    if "quota" in low or "billing" in low:
        return "quota"
    if "context length" in low or "context window" in low:
        return "context_too_long"
    return default


def _usage(response: Any) -> Usage:
    u = (response or {}).get("usage") if isinstance(response, dict) else None
    if not isinstance(u, dict):
        return Usage()
    in_details = u.get("input_tokens_details") or {}
    out_details = u.get("output_tokens_details") or {}
    return Usage(
        input_tokens=int(u.get("input_tokens") or 0),
        output_tokens=int(u.get("output_tokens") or 0),
        thinking_tokens=_opt_int(out_details.get("reasoning_tokens")),
        cached_input_tokens=_opt_int(in_details.get("cached_tokens")),
        cache_write_tokens=_opt_int(in_details.get("cache_write_tokens")) or None,
    )


def _opt_int(v: Any) -> int | None:
    return int(v) if isinstance(v, (int, float)) else None
