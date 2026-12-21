"""Google Gemini - streamGenerateContent (SSE), gọi HTTP trực tiếp bằng httpx.

Tài liệu: https://aistudio.google.com/api-reference/generate-content/stream-generate-content
- POST /v1beta/models/{model}:streamGenerateContent?alt=sse, header x-goog-api-key.
- Vai trò: "user" / "model" (thay cho "assistant"); system prompt ở systemInstruction.
- Mỗi chunk SSE là một GenerateContentResponse: candidates[0].content.parts[]
  (part.thought = true là suy luận), finishReason ở chunk cuối, usageMetadata.
"""

from __future__ import annotations

import base64
import re
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import quote

from .base import ChatMessage, HTTPProvider, StreamEvent, Usage, loads
from .errors import ProviderError, status_kind
from .model_info import ModelInfo
from .sse import SSEEvent

_BLOCKED = {
    "SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII",
    "IMAGE_SAFETY", "IMAGE_PROHIBITED_CONTENT",
}
_STATUS_CODES = {
    "UNAUTHENTICATED": "auth",
    "NOT_FOUND": "model_not_found",
    "UNAVAILABLE": "overloaded",
    "INTERNAL": "server",
    "DEADLINE_EXCEEDED": "timeout",
    "FAILED_PRECONDITION": "permission",
}
_RETRY_DELAY = re.compile(r"^(\d+(?:\.\d+)?)s$")


class GeminiProvider(HTTPProvider):
    id = "gemini"
    label = "Google Gemini"
    key_env = "GEMINI_API_KEY"
    base_url = "https://generativelanguage.googleapis.com"

    can_count_tokens = True
    attachment_types = ("application/pdf", "image/png", "image/jpeg", "image/webp")

    @staticmethod
    def _parts(m: ChatMessage) -> list[dict[str, Any]]:
        parts: list[dict[str, Any]] = []
        for a in m.attachments:
            # Tài liệu Gemini: đặt tệp TRƯỚC lời nhắc cho kết quả tốt hơn.
            if a.uri:
                parts.append({"file_data": {"mime_type": a.mime, "file_uri": a.uri}})
                continue
            parts.append({"inline_data": {"mime_type": a.mime,
                                          "data": base64.b64encode(a.data).decode("ascii")}})
        # Gemini tự cache theo tiền tố (implicit caching) - không cần đánh dấu.
        parts.append({"text": m.text})
        return parts

    def _body(self, messages, system) -> dict[str, Any]:
        body: dict[str, Any] = {
            "contents": [
                {"role": "model" if m.role == "assistant" else "user", "parts": self._parts(m)}
                for m in messages
            ],
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        return body

    def _model_url(self, model: ModelInfo, method: str) -> str:
        return f"{self.base_url}/v1beta/models/{quote(model.model, safe='')}:{method}"

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        body = self._body(messages, system)
        body["generationConfig"] = {"maxOutputTokens": max_output_tokens}
        files = [a for m in messages for a in m.attachments]
        if any(a.mime.startswith("video/") for a in files):
            body["generationConfig"]["mediaResolution"] = "MEDIA_RESOLUTION_LOW"
        elif files and not any(a.uri for a in files):
            # OCR: tài liệu Gemini khuyên độ phân giải "medium" cho PDF (cao hơn hiếm khi tốt hơn).
            body["generationConfig"]["mediaResolution"] = "MEDIA_RESOLUTION_MEDIUM"
        url = self._model_url(model, "streamGenerateContent") + "?alt=sse"
        headers = {"x-goog-api-key": self.api_key, "accept": "text/event-stream"}
        return url, headers, body

    async def count_tokens(self, messages, system, model: ModelInfo, reasoning_level=None) -> int | None:
        """models/{model}:countTokens - miễn phí, không tính vào hạn mức."""
        inner = self._body(messages, system)
        inner["model"] = f"models/{model.model}"
        async with self._client() as client:
            resp = await client.post(self._model_url(model, "countTokens"),
                                     headers={"x-goog-api-key": self.api_key},
                                     json={"generateContentRequest": inner})
            if resp.status_code >= 400:
                raise await self.abort_from_http(resp)
            return int(resp.json().get("totalTokens") or 0)

    async def parse_events(self, events: AsyncIterator[SSEEvent], model: str):
        usage = Usage()
        finish: str | None = None
        async for ev in events:
            data = loads(ev.data)
            if data is None:
                continue
            if isinstance(data.get("error"), dict):
                err = data["error"]
                raise self.abort(_code(err), model, detail=f"stream error: {err}")
            block = (data.get("promptFeedback") or {}).get("blockReason")
            if block:
                raise self.abort("refused", model, detail=f"promptFeedback.blockReason={block}")
            candidates = data.get("candidates") or []
            if candidates:
                cand = candidates[0] or {}
                for part in (cand.get("content") or {}).get("parts") or []:
                    text = part.get("text")
                    if not text:
                        continue
                    yield StreamEvent.thinking(text) if part.get("thought") else StreamEvent.token(text)
                finish = cand.get("finishReason") or finish
            if isinstance(data.get("usageMetadata"), dict):
                _merge_usage(usage, data["usageMetadata"])

        if finish is None:
            raise self.abort("interrupted", model, detail="luồng kết thúc khi chưa có finishReason")  # i18n-ignore
        if finish in _BLOCKED:
            raise self.abort("refused", model, detail=f"finishReason={finish}")
        yield StreamEvent.make_usage(usage, "length" if finish == "MAX_TOKENS" else "stop")

    def key_check_request(self):
        return f"{self.base_url}/v1beta/models?pageSize=1", {"x-goog-api-key": self.api_key}

    async def lookup_model(self, model_name: str) -> dict[str, Any] | None:
        """GET /v1beta/models/{name}: một request, không cần duyệt cả danh sách."""
        async with self._client() as client:
            resp = await client.get(f"{self.base_url}/v1beta/models/{quote(model_name, safe='')}",
                                    headers={"x-goog-api-key": self.api_key})
            if resp.status_code in (400, 404):
                return None
            if resp.status_code >= 400:
                raise await self.abort_from_http(resp)
            m = resp.json()
        methods = m.get("supportedGenerationMethods") or []
        if methods and "generateContent" not in methods and "streamGenerateContent" not in methods:
            return None
        return {"model": model_name, "label": m.get("displayName") or model_name,
                "context_window": m.get("inputTokenLimit"), "max_output_tokens": m.get("outputTokenLimit"),
                "supports_reasoning": m.get("thinking"), "vision": True}

    async def list_remote_models(self) -> list[dict[str, Any]]:
        """GET /v1beta/models: có inputTokenLimit, outputTokenLimit, thinking."""
        out: list[dict[str, Any]] = []
        token: str | None = None
        async with self._client() as client:
            for _ in range(10):
                params: dict[str, Any] = {"pageSize": 100}
                if token:
                    params["pageToken"] = token
                resp = await client.get(f"{self.base_url}/v1beta/models",
                                        headers={"x-goog-api-key": self.api_key}, params=params)
                if resp.status_code >= 400:
                    raise await self.abort_from_http(resp)
                data = resp.json()
                for m in data.get("models") or []:
                    methods = m.get("supportedGenerationMethods") or []
                    if "generateContent" not in methods and "streamGenerateContent" not in methods:
                        continue
                    name = str(m.get("name") or "").removeprefix("models/")
                    out.append({
                        "model": name,
                        "label": m.get("displayName") or name,
                        "context_window": m.get("inputTokenLimit"),
                        "max_output_tokens": m.get("outputTokenLimit"),
                        "supports_reasoning": m.get("thinking"),
                    })
                token = data.get("nextPageToken")
                if not token:
                    break
        return out

    def classify_http_error(self, status, payload, raw, model, retry_after) -> ProviderError:
        # Lỗi của luồng streaming đôi khi là một mảng JSON [{"error": {...}}].
        if isinstance(payload, list) and payload and isinstance(payload[0], dict):
            payload = payload[0]
        err = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(err, dict):
            code = _code(err, status)
            retry_after = retry_after if retry_after is not None else _retry_delay(err)
        else:
            code = status_kind(status)
        return self.error(code, model, detail=f"HTTP {status}: {raw[:500]}", retry_after=retry_after)


def _reasons(err: dict) -> set[str]:
    out = set()
    for d in err.get("details") or []:
        if isinstance(d, dict) and d.get("reason"):
            out.add(str(d["reason"]))
    return out


def _code(err: dict, http_status: int | None = None) -> str:
    status = str(err.get("status") or "")
    message = str(err.get("message") or "")
    low = message.lower()
    reasons = _reasons(err)
    if "API_KEY_INVALID" in reasons or "api key not valid" in low or "api key expired" in low:
        return "auth"
    if status == "PERMISSION_DENIED":
        return "auth" if ("api key" in low or "leaked" in low) else "permission"
    if status == "RESOURCE_EXHAUSTED":
        quota_words = ("billing", "credit", "prepay", "balance", "per day", "perday")
        return "quota" if any(w in low for w in quota_words) else "rate_limit"
    if status == "INVALID_ARGUMENT":
        if "token" in low and ("exceed" in low or "maximum" in low or "too long" in low):
            return "context_too_long"
        return "bad_request"
    if status in _STATUS_CODES:
        return _STATUS_CODES[status]
    code = err.get("code")
    return status_kind(code if isinstance(code, int) else http_status)


def _retry_delay(err: dict) -> float | None:
    for d in err.get("details") or []:
        if isinstance(d, dict) and str(d.get("@type", "")).endswith("RetryInfo"):
            m = _RETRY_DELAY.match(str(d.get("retryDelay", "")))
            if m:
                return float(m.group(1))
    return None


def _merge_usage(usage: Usage, um: dict) -> None:
    thoughts = um.get("thoughtsTokenCount")
    usage.input_tokens = int(um.get("promptTokenCount") or usage.input_tokens or 0)
    usage.output_tokens = int(um.get("candidatesTokenCount") or 0) + int(thoughts or 0)
    if thoughts is not None:
        usage.thinking_tokens = int(thoughts)
    if um.get("cachedContentTokenCount") is not None:
        usage.cached_input_tokens = int(um["cachedContentTokenCount"])

