"""Interface chung cho nhà cung cấp AI.

Mọi provider (gemini, openai, anthropic, và provider giả trong test) đều có:

    async def stream_chat(messages, system, model: ModelInfo, reasoning_level, *, max_output_tokens)
        -> AsyncIterator[StreamEvent]

reasoning_level ("off" | "low" | "medium" | "high") được map_reasoning() đổi sang tham số
riêng của hãng (providers/reasoning.py). Model không hỗ trợ suy luận: bỏ qua, không lỗi.

StreamEvent có 4 loại:
    "thinking" - một đoạn suy luận (nếu model trả về bản tóm tắt suy luận)
    "token"    - một đoạn chữ của câu trả lời
    "usage"    - số token vào/ra (thường ở cuối)
    "error"    - lỗi, kèm thông báo tiếng Việt; luồng kết thúc ngay sau event này

Provider KHÔNG ném exception ra ngoài: mọi lỗi đều thành event "error".
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

from .errors import ProviderError, friendly_message, redact, status_kind
from .model_info import ModelInfo
from .reasoning import deep_merge, map_reasoning
from .sse import SSEEvent, iter_sse

log = logging.getLogger("researchbook.providers")

Role = Literal["user", "assistant"]
ReasoningLevel = Literal["off", "low", "medium", "high"]

MAX_ATTEMPTS = 3  # tổng số lần thử với lỗi tạm thời (chỉ khi chưa nhận được chữ nào)


@dataclass(frozen=True)
class Attachment:
    """Tệp đính kèm gửi cho model (OCR): PDF hoặc ảnh, dạng bytes."""

    mime: str          # "application/pdf" | "image/png" | "image/jpeg" | "image/webp" | "image/gif"
    data: bytes
    name: str = "file"
    uri: str | None = None

    @property
    def is_pdf(self) -> bool:
        return self.mime == "application/pdf"


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str
    # Tệp đính kèm (chỉ ở tin nhắn "user", dùng cho OCR).
    attachments: tuple[Attachment, ...] = ()
    # Phần đầu "ổn định" của tin nhắn (vd. khối nguồn ở chế độ gửi toàn bộ, dùng lại qua nhiều
    # lượt hỏi). Provider hỗ trợ đánh dấu cache (Anthropic, OpenAI GPT-5.6+) đặt điểm cache ngay
    # sau phần này; provider khác chỉ ghép nó trước `content`.
    cache_prefix: str = ""
    # Điểm cache ở CUỐI tin nhắn này (cuối lịch sử trò chuyện dài): provider cần đánh dấu tường minh (Anthropic) đặt
    # cache_control; provider khác bỏ qua (tự cache theo tiền tố).
    cache_point: bool = False

    @property
    def text(self) -> str:
        """Toàn bộ chữ của tin nhắn (cache_prefix + content)."""
        return "\n\n".join(x for x in (self.cache_prefix, self.content) if x)


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int | None = None      # đã tính trong output_tokens (nếu hãng có báo)
    cached_input_tokens: int | None = None  # đọc từ cache, đã tính trong input_tokens
    cache_write_tokens: int | None = None   # ghi vào cache, đã tính trong input_tokens
    cost_usd: float | None = None           # chi phí thật do hãng báo (OpenRouter, xAI), USD

    def as_dict(self) -> dict[str, int | float]:
        d: dict[str, int | float] = {"input_tokens": self.input_tokens, "output_tokens": self.output_tokens}
        if self.thinking_tokens is not None:
            d["thinking_tokens"] = self.thinking_tokens
        if self.cached_input_tokens is not None:
            d["cached_input_tokens"] = self.cached_input_tokens
        if self.cache_write_tokens:
            d["cache_write_tokens"] = self.cache_write_tokens
        if self.cost_usd is not None:
            d["cost_usd"] = round(self.cost_usd, 9)
        return d


@dataclass
class StreamEvent:
    type: Literal["thinking", "token", "usage", "error"]
    text: str = ""
    usage: Usage | None = None
    error: ProviderError | None = None
    finish_reason: str | None = None  # ở event "usage": "stop" | "length" | ...

    @staticmethod
    def token(text: str) -> StreamEvent:
        return StreamEvent("token", text=text)

    @staticmethod
    def thinking(text: str) -> StreamEvent:
        return StreamEvent("thinking", text=text)

    @staticmethod
    def make_usage(usage: Usage, finish_reason: str | None = None) -> StreamEvent:
        return StreamEvent("usage", usage=usage, finish_reason=finish_reason)

    @staticmethod
    def make_error(err: ProviderError) -> StreamEvent:
        return StreamEvent("error", text=err.message, error=err)


class _Abort(Exception):
    """Dùng nội bộ: dừng luồng với một ProviderError."""

    def __init__(self, err: ProviderError):
        super().__init__(err.code)
        self.err = err


class LLMProvider(ABC):
    """Lớp cơ sở. Provider gọi HTTP kế thừa HTTPProvider bên dưới."""

    id: str = ""            # "gemini" | "openai" | "anthropic"
    label: str = ""         # tên hiển thị
    key_env: str = ""       # tên biến môi trường chứa API key

    def __init__(self, api_key: str | None):
        self.api_key = (api_key or "").strip()

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def error(self, code: str, model: str = "", detail: str = "",
              retry_after: float | None = None) -> ProviderError:
        return ProviderError(
            code=code,
            message=friendly_message(code, provider=self.label, key_env=self.key_env, model=model),
            detail=redact(detail, self.api_key),
            retry_after=retry_after,
        )

    @abstractmethod
    def stream_chat(
        self,
        messages: list[ChatMessage],
        system: str,
        model: ModelInfo,
        reasoning_level: ReasoningLevel | None = None,
        *,
        max_output_tokens: int | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Luồng event (thinking / token / usage / error)."""

    async def list_remote_models(self) -> list[dict[str, Any]]:
        """Danh sách model từ API của hãng (cho nút "Làm mới"). Mặc định: không hỗ trợ."""
        return []

    async def lookup_model(self, model_name: str) -> dict[str, Any] | None:
        """Thông tin một model theo đúng tên (kể cả tên gọi khác), None nếu hãng không có.

        Dùng để kiểm tra model tuỳ chỉnh người dùng gõ vào. Lỗi mạng/key -> ném _Abort."""
        for m in await self.list_remote_models():
            if m.get("model") == model_name or model_name in (m.get("aliases") or ()):
                return m
        return None

    async def verify_key(self) -> None:
        """Kiểm tra key mà KHÔNG tốn token (gọi API liệt kê model / thông tin key).

        Key sai -> ném _Abort (mã "auth"). Mặc định: không kiểm tra được -> không làm gì."""

    # Hãng có API đếm token chính xác (miễn phí) không.
    can_count_tokens: bool = False
    # Loại tệp đính kèm nhận được (OCR): () = không nhận tệp.
    attachment_types: tuple[str, ...] = ()

    async def count_tokens(
        self, messages: list[ChatMessage], system: str, model: ModelInfo,
        reasoning_level: ReasoningLevel | None = None,
    ) -> int | None:
        """Số token đầu vào CHÍNH XÁC theo API đếm token của hãng (miễn phí).

        None = hãng không có API đếm token (dùng ước lượng). Lỗi -> ném _Abort."""
        return None

    async def aclose(self) -> None:
        """Giải phóng tài nguyên dùng chung (vd. tiến trình runtime). Mặc định: không có."""


class HTTPProvider(LLMProvider):
    """Phần chung cho provider gọi REST + SSE bằng httpx: timeout, lỗi HTTP, thử lại."""

    base_url: str = ""
    default_max_output_tokens = 16_000
    # Có thể thay trong test (httpx.MockTransport) hoặc khi chạy sau proxy.
    transport: httpx.AsyncBaseTransport | None = None

    def __init__(self, api_key: str | None, *, timeout: float = 300, base_url: str | None = None):
        super().__init__(api_key)
        self.timeout = timeout
        if base_url:
            self.base_url = base_url.rstrip("/")

    # ---- phần riêng của từng hãng -------------------------------------------------

    @abstractmethod
    def build_request(
        self, messages: list[ChatMessage], system: str, model: ModelInfo, max_output_tokens: int,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        """Trả về (url, headers, body JSON) KHÔNG gồm tham số suy luận (được gộp sau)."""

    @abstractmethod
    def parse_events(self, events: AsyncIterator[SSEEvent], model: str) -> AsyncIterator[StreamEvent]:
        """Đổi luồng SSE của hãng thành StreamEvent. Lỗi giữa luồng: raise self.abort(...)."""

    def classify_http_error(
        self, status: int, payload: Any, raw: str, model: str, retry_after: float | None
    ) -> ProviderError:
        """Mặc định: dựa vào HTTP status. Hãng nào có mã lỗi chi tiết thì ghi đè."""
        return self.error(status_kind(status), model, detail=f"HTTP {status}: {raw[:500]}",
                          retry_after=retry_after)

    def abort(self, code: str, model: str = "", detail: str = "") -> _Abort:
        return _Abort(self.error(code, model, detail))

    def key_check_request(self) -> tuple[str, dict[str, str]] | None:
        """(url, headers) của một request GET rẻ để kiểm tra key; None = không có."""
        return None

    def sse_lines(self, lines: AsyncIterator[str]) -> AsyncIterator[str]:
        """Các dòng của luồng trả lời trước khi đọc SSE (hãng nào trả khác chuẩn thì ghi đè)."""
        return lines

    async def verify_key(self) -> None:
        req = self.key_check_request()
        if req is None:
            return
        url, headers = req
        try:
            async with self._client() as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code >= 400:
                    raise await self.abort_from_http(resp)
                self.check_key_response(resp)
        except httpx.TimeoutException as exc:
            raise self.abort("timeout", detail=type(exc).__name__) from exc
        except httpx.TransportError as exc:
            raise self.abort("connection", detail=f"{type(exc).__name__}: {exc}") from exc

    def check_key_response(self, resp: httpx.Response) -> None:
        """Hãng trả 200 nhưng key vẫn không dùng được (vd. bị khoá) -> ném _Abort."""

    async def abort_from_http(self, resp: httpx.Response) -> _Abort:
        return _Abort(await self._http_error(resp, ""))

    # ---- luồng chung -------------------------------------------------------------

    def _client(self) -> httpx.AsyncClient:
        # read = thời gian chờ tối đa giữa hai lần nhận dữ liệu (model suy luận lâu
        # có thể im lặng một lúc trước khi trả chữ đầu tiên).
        return httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout, connect=15.0),
            transport=self.transport,
            follow_redirects=False,
        )

    async def stream_chat(
        self,
        messages: list[ChatMessage],
        system: str,
        model: ModelInfo,
        reasoning_level: ReasoningLevel | None = None,
        *,
        max_output_tokens: int | None = None,
    ) -> AsyncIterator[StreamEvent]:
        info = model
        model_name = info.model
        if not self.available:
            # Có key mà vẫn chưa dùng được: thiếu endpoint riêng (vd. Microsoft Foundry).
            code = "missing_endpoint" if self.api_key else "missing_key"
            yield StreamEvent.make_error(self.error(code, model_name))
            return

        plan = map_reasoning(self.id, info, reasoning_level)
        out_tokens = max_output_tokens or info.max_output_tokens or self.default_max_output_tokens
        if plan.min_output_tokens:
            out_tokens = max(out_tokens, plan.min_output_tokens)
        url, headers, body = self.build_request(messages, system, info, out_tokens)
        deep_merge(body, plan.params)
        attempt = 0
        while True:
            attempt += 1
            produced = False
            err: ProviderError | None = None
            started = time.monotonic()
            try:
                async with self._client() as client:
                    async with client.stream("POST", url, headers=headers, json=body) as resp:
                        if resp.status_code >= 400:
                            err = await self._http_error(resp, model_name)
                        else:
                            lines = self.sse_lines(resp.aiter_lines())
                            async for event in self.parse_events(iter_sse(lines), model_name):
                                if event.type in ("token", "thinking"):
                                    produced = True
                                yield event
                            return
            except _Abort as exc:
                err = exc.err
            except httpx.TimeoutException as exc:
                err = self.error("timeout", model_name, detail=type(exc).__name__)
            except httpx.RemoteProtocolError as exc:
                err = self.error("interrupted" if produced else "connection", model_name,
                                 detail=f"{type(exc).__name__}: {exc}")
            except httpx.TransportError as exc:
                err = self.error("interrupted" if produced else "connection", model_name,
                                 detail=f"{type(exc).__name__}: {exc}")
            # asyncio.CancelledError / GeneratorExit (người dùng huỷ) KHÔNG bị bắt:
            # "async with" ở trên đóng kết nối tới nhà cung cấp ngay lập tức.

            assert err is not None
            log.warning(
                "%s/%s lỗi %s (lần %d, %.1fs): %s",
                self.id, model_name, err.code, attempt, time.monotonic() - started, err.detail,
            )
            if not produced and err.retryable and attempt < MAX_ATTEMPTS:
                await asyncio.sleep(_backoff(attempt, err.retry_after))
                continue
            yield StreamEvent.make_error(err)
            return

    async def _http_error(self, resp: httpx.Response, model: str) -> ProviderError:
        raw_bytes = await resp.aread()
        raw = raw_bytes.decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw) if raw.strip() else None
        except ValueError:
            payload = None
        retry_after = _parse_retry_after(resp.headers)
        return self.classify_http_error(resp.status_code, payload, raw, model, retry_after)


def _backoff(attempt: int, retry_after: float | None) -> float:
    if retry_after is not None:
        return min(max(retry_after, 0.0), 10.0)
    return min(0.5 * (2 ** (attempt - 1)), 4.0)


def _parse_retry_after(headers: Mapping[str, str]) -> float | None:
    value = headers.get("retry-after", "").strip()
    try:
        return float(value) if value else None
    except ValueError:
        return None


def loads(data: str) -> dict[str, Any] | None:
    """json.loads an toàn cho dữ liệu SSE (bỏ qua dòng hỏng thay vì làm hỏng cả luồng)."""
    try:
        value = json.loads(data)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None
