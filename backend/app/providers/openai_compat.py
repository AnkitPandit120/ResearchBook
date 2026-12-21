"""Nhà cung cấp dùng API kiểu OpenAI Chat Completions: DeepSeek, Groq, xAI (Grok), OpenRouter,
Moonshot AI (Kimi), Alibaba Cloud (Qwen), Z.ai (GLM), MiniMax, Meta (Muse), Command Code,
Microsoft AI (MAI), Perplexity và Mistral AI.

Các hãng cùng định dạng (POST {base}/chat/completions, SSE "data: {...}" kết thúc bằng
"data: [DONE]"), chỉ khác vài chi tiết - tra tài liệu chính thức tháng 11/2026:

DeepSeek (https://api-docs.deepseek.com)
    - Model: deepseek-flash, deepseek-v4-pro. Suy luận BẬT mặc định (effort high);
      tắt: thinking = {"type": "disabled"}; mức: reasoning_effort none | low | high | max.
    - Suy luận stream ở delta.reasoning_content. Usage luôn có ở chunk cuối:
      prompt_cache_hit_tokens (cache tự động trên đĩa), completion_tokens_details.reasoning_tokens.
    - Lỗi: 402 hết số dư, 422 tham số sai, 429 quá nhiều request đồng thời, 503 quá tải.
Groq (https://console.groq.com/docs)
    - reasoning_effort: gpt-oss chỉ low | medium | high (không tắt được); qwen3.x thêm "none".
    - gpt-oss: include_reasoning = true -> delta.reasoning. Model khác: reasoning_format = "parsed".
    - Usage: chunk cuối (stream_options.include_usage) hoặc x_groq.usage.
    - Gói miễn phí giới hạn token/phút (TPM, vd. 8.000): một request lớn hơn TPM bị 413
      "Request too large ... tokens per minute" - thử lại không bao giờ được.
xAI - Grok (https://docs.x.ai)
    - Base https://api.x.ai/v1. Chat Completions được ghi là "legacy" nhưng vẫn chạy bình thường.
    - reasoning_effort: grok-4.3 none|low|medium|high; grok-4.5/4.6/4.7 low|medium|high (không
      tắt được); grok-4.20-*-reasoning / -non-reasoning KHÔNG nhận tham số này (400).
    - Suy luận (bản tóm tắt) ở delta.reasoning_content. Chunk usage cuối có choices = [];
      usage.cost_in_usd_ticks = chi phí thật (10^10 tick = 1 USD); completion_tokens KHÔNG gồm
      token suy luận -> cộng reasoning_tokens vào.
    - Lỗi dạng phẳng {"code": "...", "error": "..."}; key sai trả 400 (không phải 401).
    - Kiểm tra key miễn phí: GET /v1/api-key.
OpenRouter (https://openrouter.ai/docs)
    - Base https://openrouter.ai/api/v1; model dạng "hãng/tên" (vd. openai/gpt-6.1-terra).
    - reasoning = {"effort": none|minimal|low|medium|high|xhigh}; "none" tắt suy luận (model có
      reasoning bắt buộc thì không nhận "none"). Suy luận ở delta.reasoning.
    - Dòng chú thích ": OPENROUTER PROCESSING" (bỏ qua). Lỗi giữa luồng: HTTP 200 nhưng chunk có
      "error" + finish_reason "error". usage luôn có, kèm cost (USD).
    - max_tokens GỒM cả token suy luận. GET /api/v1/models không cần key (không dùng để kiểm tra
      key được) -> kiểm tra key bằng GET /api/v1/key; tra một model: GET /api/v1/model/{slug}.
Moonshot AI - Kimi (https://platform.kimi.ai/docs, tra 19/11/2026)
    - Base https://api.moonshot.ai/v1 (quốc tế). Key của bản Trung Quốc (api.moonshot.cn) không
      dùng được ở bản quốc tế và ngược lại (401). Kiểm tra key: GET /v1/models.
    - Dòng K3 LUÔN suy luận (không tắt được): reasoning_effort low | high | max (KHÔNG gửi
      "thinking"). Suy luận ở delta.reasoning_content. temperature/top_p/n/penalty cố định
      (gửi giá trị khác -> lỗi) nên không gửi. max_completion_tokens.
    - Lỗi {"error": {"type", "message"}}: 401 invalid_authentication_error, 404 model không có,
      429 exceeded_current_quota_error = HẾT SỐ DƯ (không phải giới hạn tốc độ).
Alibaba Cloud Model Studio - Qwen (https://www.alibabacloud.com/help/en/model-studio)
    - Base quốc tế (Singapore) https://dashscope-intl.aliyuncs.com/compatible-mode/v1; Bắc Kinh
      dùng dashscope.aliyuncs.com (đổi bằng QWEN_BASE_URL). Key gắn với vùng (sai vùng -> 401).
    - Suy luận BẬT mặc định. qwen4-max / qwen3.8-*: reasoning_effort (none = tắt; qwen4-max:
      low | high | xhigh, qwen3.8: low | medium | xhigh). qwen3.7-*: enable_thinking true/false.
      Suy luận ở delta.reasoning_content. Usage cần stream_options.include_usage.
    - Lỗi: 401 invalid_api_key, 403 Arrearage (nợ cước / hết tiền), 429 insufficient_quota (hết
      hạn mức) hoặc Throttling (giới hạn tốc độ), 400 InvalidParameter.
Z.ai - GLM (https://docs.z.ai)
    - Base https://api.z.ai/api/paas/v4 (key "Standard"; key Coding Plan chỉ dùng cho công cụ
      lập trình). Bản Trung Quốc: open.bigmodel.cn/api/paas/v4 (đổi bằng ZAI_BASE_URL).
    - thinking = {"type": "enabled" | "disabled"}; glm-5.3* KHÔNG tắt được, reasoning_effort chỉ
      low | high | max. Suy luận ở delta.reasoning_content. Token tối đa: max_tokens.
      Usage có sẵn ở chunk cuối (không gửi stream_options). temperature chỉ 0..1.
    - Lỗi {"error": {"code": "1113", "message"}} (code là CHUỖI): 1000-1004 key, 1113 hết số dư,
      1211 không có model, 1261 prompt quá dài, 1301 nội dung nhạy cảm, 1302 tốc độ, 1305 quá tải.
      finish_reason "sensitive" / "network_error" / "model_context_window_exceeded" giữa luồng.
MiniMax (https://platform.minimax.io/docs)
    - Base https://api.minimax.io/v1 (quốc tế; bản Trung Quốc api.minimax.cn - đổi bằng
      MINIMAX_BASE_URL). Chỉ còn MiniMax-M3.1-Flash và MiniMax-M3.
    - M3.1-Flash LUÔN suy luận: reasoning_effort low..max ("none"/disabled -> lỗi 2013). M3: tắt
      bằng thinking = {"type": "disabled"} (không nhận reasoning_effort). Luôn gửi
      reasoning_split = true để suy luận nằm ở delta.reasoning_content (không lẫn <think> vào chữ).
    - Mã lỗi trong base_resp.status_code (có thể đi kèm HTTP 200): 1004/2049 key, 1008 hết số dư,
      1002 tốc độ, 2013 tham số sai, 2069 model đã ngừng.
Meta - Muse (Meta Model API, https://dev.meta.ai/docs)
    - Base https://api.meta.ai/v1, key dạng LLM_..., kiểm tra: GET /v1/models. Chưa dùng được ở
      một số nước (Trung Quốc, Campuchia, Myanmar...): key/tài khoản tạo ở dev.meta.ai.
    - Mọi model LUÔN suy luận: reasoning_effort minimal..max ("none" -> 400). Chat Completions
      KHÔNG trả nội dung suy luận (chỉ số token). Không gửi stop / n / logprobs / penalty.
    - Lỗi OpenAI: 401 invalid_api_key, 402 billing_error (chưa thanh toán / hết tiền), 429.
Command Code - Provider API (https://commandcode.ai/docs/provider, tra 18/12/2026)
    - Cổng bên thứ 3 có xét duyệt: một key gọi model của nhiều hãng. Base
      https://api.commandcode.ai/provider/v1, key Bearer (cùng key với CLI). Cần gói Provider / Pro /
      GOAT / Max hoặc trả theo lượng dùng; gói Go không có API (403 upgrade_required).
    - Model Claude chỉ gọi qua /messages (gửi vào /chat/completions -> 400 unsupported_model) nên
      không có trong danh sách; GET /models (không cần key) ghi supported_endpoints của từng model.
    - BẮT BUỘC header CommandCode-Session-Id, cùng một giá trị cho cả cuộc trò chuyện (từ 23/12/2026
      thiếu -> 400 session_id_required). Suy luận ở delta.reasoning_content.
    - Không có API kiểm tra key miễn phí (/key, /me... đều 404): kiểm tra bằng "Chạy thử".
    - Lỗi: 401 authentication_error, permission_error MODEL_NOT_IN_PLAN (gói không có model),
      400 "insufficient credits" (hết tín dụng), 429 RATE_LIMITED (hết hạn mức 5 giờ / tuần).
Microsoft AI - MAI qua Microsoft Foundry (https://learn.microsoft.com/azure/foundry/foundry-models/
how-to/use-foundry-models-mai-thinking, tra 18/12/2026)
    - Mỗi người một endpoint: https://<tên-resource>.services.ai.azure.com, gọi {endpoint}/mai/v1/
      chat/completions. Key gửi ở header "api-key" (KHÔNG phải Bearer - Bearer dành cho token Entra ID).
    - "model" = TÊN DEPLOYMENT tự đặt khi deploy trong Foundry (mặc định trùng tên model).
    - Foundry bán MAI-Code-2-Flash và MAI-Thinking-1 (MAI-Code-2 bản lớn chỉ có trong GitHub Copilot).
    - MAI-Code-2-Flash: reasoning_effort low..max; MAI-Thinking-1 luôn suy luận, không nhận mức
      và không trả nội dung suy luận. Token tối đa: max_completion_tokens (gồm cả suy luận).
    - Lỗi: 400 (tham số sai hoặc bộ lọc an toàn chặn), 401 key sai, 403 không có quyền, 404 sai
      endpoint / tên deployment, 429 tốc độ. Luồng bị chặn giữa chừng: error.type = SafetyBlockedError.
Perplexity - Orchestrator API (https://docs.perplexity.ai/docs/orchestrator, tra 18/12/2026)
    - Base https://api.perplexity.ai/orchestrator/v1, key Bearer. Một key gọi model của nhiều hãng, tên
      model có tiền tố (perplexity/hydra-1-flash, openai/gpt-6-luna...). KHÔNG tìm web (đúng ý app: chỉ
      trả lời từ nguồn) - tìm web là Agent API, không dùng ở đây. Sonar Chat Completions đã ngừng 27/9/2026.
    - reasoning_effort none..max (mỗi model nhận một phần, sai -> 400). Suy luận ở delta.reasoning_content.
      Usage cần stream_options.include_usage. Kiểm tra key: GET /models (liệt kê model theo hạng tài khoản).
    - Hạng sử dụng: model OpenAI / Claude / Gemini 4 cần Tier 1 (nạp tích luỹ $50) trở lên -> 402.
    - Lỗi OpenAI: 401 invalid_api_key, 402 hết tín dụng / chưa đủ hạng, 404 model, 429 rate_limit_error.
Mistral AI (https://docs.mistral.ai, tra 18/12/2026)
    - Base https://api.mistral.ai/v1, API riêng của Mistral (giống OpenAI nhưng khác vài chỗ). Ảnh gửi dạng
      {"type": "image_url", "image_url": "data:..."} (chuỗi, không phải object). max_tokens.
    - Suy luận: reasoning_effort. Mistral 5 Flash / Nano luôn suy luận: low | high | max ("none" -> 400),
      chỉ nhận temperature 1 (không gửi). Mistral Large 4: low | medium | high. Mistral Small 4: none | high.
    - Khi suy luận, delta.content là DANH SÁCH chunk: {"type": "thinking", "thinking": [{"type": "text",
      "text": ...}]} rồi {"type": "text", "text": ...}; sau đó là chuỗi bình thường -> đổi về
      reasoning_content / content trước khi đọc.
    - Lỗi: 401 {"detail": "..."} hoặc {"message": "..."} (không có object error), 422 tham số sai, 429.
"""

from __future__ import annotations

import base64
import hashlib
import re
from collections.abc import AsyncIterator
from typing import Any

from .base import ChatMessage, HTTPProvider, StreamEvent, Usage, loads
from .errors import ProviderError, status_kind
from .model_info import ModelInfo
from .sse import SSEEvent


def _content(m: ChatMessage, images: bool) -> Any:
    """Nội dung tin nhắn: chuỗi, hoặc mảng phần tử khi có ảnh đính kèm."""
    if not m.attachments or not images:
        return m.text
    parts: list[dict[str, Any]] = [{"type": "text", "text": m.text}]
    for a in m.attachments:
        b64 = base64.b64encode(a.data).decode("ascii")
        parts.append({"type": "image_url", "image_url": {"url": f"data:{a.mime};base64,{b64}"}})
    return parts


class OpenAICompatProvider(HTTPProvider):
    """Phần chung; mỗi hãng là một lớp con nhỏ bên dưới."""

    chat_path = "/chat/completions"
    models_path = "/models"
    max_tokens_field = "max_completion_tokens"
    # Trường suy luận trong delta (theo thứ tự ưu tiên).
    reasoning_fields: tuple[str, ...] = ("reasoning_content", "reasoning")
    include_usage_option = True

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "accept": "text/event-stream"}

    def key_check_request(self):
        return f"{self.base_url}{self.models_path}", {"Authorization": f"Bearer {self.api_key}"}

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        images = "image/png" in self.attachment_types
        msgs: list[dict[str, Any]] = []
        if system:
            msgs.append({"role": "system", "content": system})
        for m in messages:
            msgs.append({"role": m.role, "content": _content(m, images)})
        body: dict[str, Any] = {
            "model": model.model,
            "messages": msgs,
            "stream": True,
            self.max_tokens_field: max_output_tokens,
        }
        if self.include_usage_option:
            body["stream_options"] = {"include_usage": True}
        return f"{self.base_url}{self.chat_path}", self.headers(), body

    async def parse_events(self, events: AsyncIterator[SSEEvent], model: str):
        usage = Usage()
        finish: str | None = None
        done = False
        async for ev in events:
            if ev.data.strip() == "[DONE]":
                done = True
                break
            data = loads(ev.data)
            if data is None:
                continue
            err = data.get("error")
            if isinstance(err, dict) or (isinstance(err, str) and err):
                err = err if isinstance(err, dict) else {"message": err, "code": data.get("code")}
                raise self.abort(self.error_code(err, None), model, detail=f"stream error: {err}")
            for choice in data.get("choices") or []:
                delta = choice.get("delta") or {}
                for field in self.reasoning_fields:
                    text = delta.get(field)
                    if isinstance(text, str) and text:
                        yield StreamEvent.thinking(text)
                        break
                text = delta.get("content")
                if isinstance(text, str) and text:
                    yield StreamEvent.token(text)
                finish = choice.get("finish_reason") or finish
                if isinstance(choice.get("usage"), dict):
                    self.merge_usage(usage, choice["usage"])
            u = data.get("usage") or (data.get("x_groq") or {}).get("usage")
            if isinstance(u, dict):
                self.merge_usage(usage, u)
        if not done and finish is None:
            raise self.abort("interrupted", model, detail="luồng kết thúc khi chưa có [DONE]")  # i18n-ignore
        if finish == "content_filter":
            raise self.abort("refused", model, detail="finish_reason=content_filter")
        if finish == "error":
            raise self.abort("server", model, detail="finish_reason=error")
        yield StreamEvent.make_usage(usage, "length" if finish == "length" else "stop")

    def merge_usage(self, usage: Usage, u: dict) -> None:
        usage.input_tokens = int(u.get("prompt_tokens") or usage.input_tokens or 0)
        usage.output_tokens = int(u.get("completion_tokens") or usage.output_tokens or 0)
        out_details = u.get("completion_tokens_details") or {}
        in_details = u.get("prompt_tokens_details") or {}
        if isinstance(out_details, dict) and out_details.get("reasoning_tokens") is not None:
            usage.thinking_tokens = int(out_details["reasoning_tokens"])
        cached = in_details.get("cached_tokens") if isinstance(in_details, dict) else None
        if cached is None:
            cached = u.get("prompt_cache_hit_tokens")  # DeepSeek
        if cached is not None:
            usage.cached_input_tokens = int(cached)
        if isinstance(in_details, dict) and in_details.get("cache_write_tokens"):
            usage.cache_write_tokens = int(in_details["cache_write_tokens"])
        cost = u.get("cost")  # OpenRouter: chi phí thật, USD
        if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0:
            usage.cost_usd = float(cost)

    # ---- lỗi ---------------------------------------------------------------------

    def error_code(self, err: dict, status: int | None) -> str:
        message = str(err.get("message") or "")
        low = message.lower()
        etype = str(err.get("type") or "")
        code = str(err.get("code") or "")
        if status == 401 or "invalid api key" in low or "invalid_api_key" in code or etype == "authentication_error":
            return "auth"
        if status == 402 or "insufficient" in low or "balance" in low or "credits" in low:
            return "quota"
        if "context length" in low or "context window" in low or "maximum context" in low:
            return "context_too_long"
        if status == 429 or "rate limit" in low or code == "rate_limit_exceeded":
            return "rate_limit"
        if status is None:
            num = err.get("code")
            if isinstance(num, int):
                return status_kind(num)
            return "server"
        return status_kind(status)

    def classify_http_error(self, status, payload, raw, model, retry_after) -> ProviderError:
        err = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(err, str):  # dạng phẳng {"code": "...", "error": "..."} (xAI)
            err = {"message": err, "code": payload.get("code")}
        code = self.error_code(err, status) if isinstance(err, dict) else status_kind(status)
        return self.error(code, model, detail=f"HTTP {status}: {raw[:500]}", retry_after=retry_after)

    # ---- danh sách model ------------------------------------------------------------

    async def list_remote_models(self) -> list[dict[str, Any]]:
        async with self._client() as client:
            resp = await client.get(f"{self.base_url}{self.models_path}",
                                    headers={"Authorization": f"Bearer {self.api_key}"})
            if resp.status_code >= 400:
                raise await self.abort_from_http(resp)
            data = resp.json()
        # Together trả mảng trực tiếp, các API khác bọc trong data.
        rows = data if isinstance(data, list) else data.get("data") or []
        out = []
        for m in rows:
            mid = str(m.get("id") or "")
            if not mid or m.get("active") is False:
                continue
            out.append(self.remote_model(m))
        return out

    def remote_model(self, m: dict) -> dict[str, Any]:
        mid = str(m.get("id"))
        return {"model": mid, "label": m.get("name") or mid,
                "context_window": m.get("context_window") or m.get("context_length"),
                "max_output_tokens": m.get("max_output_tokens") or m.get("max_completion_tokens"),
                "supports_reasoning": None}


# ------------------------------------------------------------------ từng hãng


class DeepSeekProvider(OpenAICompatProvider):
    id = "deepseek"
    label = "DeepSeek"
    key_env = "DEEPSEEK_API_KEY"
    base_url = "https://api.deepseek.com"
    max_tokens_field = "max_tokens"
    reasoning_fields = ("reasoning_content",)
    attachment_types = ("image/png", "image/jpeg", "image/webp", "image/gif")

    def remote_model(self, m: dict) -> dict[str, Any]:
        out = super().remote_model(m)
        effort = m.get("effort") or {}
        out["supports_reasoning"] = bool(effort.get("supported_levels")) if isinstance(effort, dict) else None
        return out

    def error_code(self, err: dict, status: int | None) -> str:
        if status == 422:
            return "bad_request"
        if status == 429:
            return "rate_limit"  # DeepSeek: quá nhiều request đồng thời
        return super().error_code(err, status)


class GroqProvider(OpenAICompatProvider):
    id = "groq"
    label = "Groq"
    key_env = "GROQ_API_KEY"
    base_url = "https://api.groq.com/openai/v1"
    reasoning_fields = ("reasoning",)
    attachment_types = ("image/png", "image/jpeg", "image/webp")

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        # Ảnh chỉ gửi được cho model có thị giác; model khác chỉ nhận chữ.
        if not model.vision:
            for msg in body["messages"]:
                if isinstance(msg["content"], list):
                    msg["content"] = next(p["text"] for p in msg["content"] if p["type"] == "text")
        return url, headers, body

    def error_code(self, err: dict, status: int | None) -> str:
        low = str(err.get("message") or "").lower()
        if status == 413 or ("request too large" in low and "tokens per minute" in low):
            # Một request lớn hơn giới hạn token/phút của gói miễn phí: thử lại vô ích.
            return "too_large_for_plan"
        if status == 498:
            return "overloaded"
        return super().error_code(err, status)


class XAIProvider(OpenAICompatProvider):
    id = "xai"
    label = "xAI (Grok)"
    key_env = "XAI_API_KEY"
    base_url = "https://api.x.ai/v1"
    reasoning_fields = ("reasoning_content",)
    attachment_types = ("image/png", "image/jpeg")

    def key_check_request(self):
        return f"{self.base_url}/api-key", {"Authorization": f"Bearer {self.api_key}"}

    def check_key_response(self, resp) -> None:
        data = resp.json() if resp.content else {}
        if isinstance(data, dict) and any(data.get(k) for k in ("api_key_blocked", "api_key_disabled", "team_blocked")):
            raise self.abort("auth", detail="xAI: key hoặc team đang bị khoá")  # i18n-ignore

    def merge_usage(self, usage: Usage, u: dict) -> None:
        super().merge_usage(usage, u)
        # xAI: completion_tokens KHÔNG gồm token suy luận (OpenAI/OpenRouter thì có).
        if usage.thinking_tokens:
            usage.output_tokens += usage.thinking_tokens
        ticks = u.get("cost_in_usd_ticks")
        if isinstance(ticks, (int, float)) and not isinstance(ticks, bool) and ticks >= 0:
            usage.cost_usd = ticks / 1e10

    def remote_model(self, m: dict) -> dict[str, Any]:
        out = super().remote_model(m)
        caps = m.get("capabilities") or {}
        efforts = caps.get("reasoning_effort") if isinstance(caps, dict) else None
        out["supports_reasoning"] = bool(efforts) if efforts is not None else None
        out["aliases"] = [str(a) for a in m.get("aliases") or []]
        out["context_window"] = m.get("context_length") or out["context_window"]
        cents = m.get("prompt_text_token_price"), m.get("completion_text_token_price")
        if all(isinstance(c, (int, float)) for c in cents):
            # xAI ghi giá theo cent / 100 triệu token -> USD / 1 triệu token = giá / 10.000.
            out["price"] = {"input": cents[0] / 10_000, "output": cents[1] / 10_000}
        return out

    def error_code(self, err: dict, status: int | None) -> str:
        low = str(err.get("message") or "").lower()
        if "incorrect api key" in low or "api key" in low and "invalid" in low:
            return "auth"  # xAI trả 400 khi key sai
        if "does not support parameter" in low:
            return "bad_request"
        if status == 404 or ("model" in low and "not found" in low):
            return "model_not_found"
        if "credit" in low or "spending limit" in low:
            return "quota"
        return super().error_code(err, status)


class OpenRouterProvider(OpenAICompatProvider):
    id = "openrouter"
    label = "OpenRouter"
    key_env = "OPENROUTER_API_KEY"
    base_url = "https://openrouter.ai/api/v1"
    max_tokens_field = "max_tokens"
    reasoning_fields = ("reasoning",)
    include_usage_option = False  # OpenRouter luôn gửi usage (tham số cũ không còn tác dụng)
    attachment_types = ("image/png", "image/jpeg", "image/webp", "image/gif")

    def headers(self) -> dict[str, str]:
        return {**super().headers(), "X-OpenRouter-Title": "ResearchBook", "HTTP-Referer": "http://127.0.0.1"}

    def key_check_request(self):
        # /models không cần key nên không dùng để kiểm tra key được.
        return f"{self.base_url}/key", {"Authorization": f"Bearer {self.api_key}"}

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        if not model.vision:  # ảnh chỉ gửi cho model đọc được ảnh
            for msg in body["messages"]:
                if isinstance(msg["content"], list):
                    msg["content"] = next(p["text"] for p in msg["content"] if p["type"] == "text")
        return url, headers, body

    async def list_remote_models(self) -> list[dict[str, Any]]:
        out = await super().list_remote_models()
        # Danh sách rất dài (hàng trăm model): giữ model có thể đọc chữ và trả chữ.
        return [m for m in out if m.pop("_text", True)]

    def remote_model(self, m: dict) -> dict[str, Any]:
        out = super().remote_model(m)
        top = m.get("top_provider") or {}
        out["max_output_tokens"] = top.get("max_completion_tokens") or out["max_output_tokens"]
        params = m.get("supported_parameters") or []
        out["supports_reasoning"] = "reasoning" in params or "include_reasoning" in params
        arch = m.get("architecture") or {}
        inputs = arch.get("input_modalities") or []
        out["vision"] = "image" in inputs
        out["_text"] = "text" in inputs and "text" in (arch.get("output_modalities") or ["text"])
        reasoning = m.get("reasoning") or {}
        if isinstance(reasoning, dict):
            out["reasoning_mandatory"] = bool(reasoning.get("mandatory"))
            out["supported_efforts"] = [str(e) for e in reasoning.get("supported_efforts") or []]
        pricing = m.get("pricing") or {}
        try:
            prompt, completion = float(pricing.get("prompt")), float(pricing.get("completion"))
            if prompt >= 0 and completion >= 0:  # router "auto" ghi -1
                out["price"] = {"input": round(prompt * 1e6, 6), "output": round(completion * 1e6, 6)}
                cached = pricing.get("input_cache_read")
                if cached not in (None, ""):
                    out["price"]["cached_input"] = round(float(cached) * 1e6, 6)
        except (TypeError, ValueError):
            pass
        return out

    async def lookup_model(self, model_name: str) -> dict[str, Any] | None:
        """GET /api/v1/model/{slug}: nhận cả tên gọi khác và biến thể ":free"."""
        if "/" not in model_name:
            return None
        from urllib.parse import quote

        async with self._client() as client:
            resp = await client.get(f"{self.base_url}/model/{quote(model_name, safe='/:.-_')}",
                                    headers={"Authorization": f"Bearer {self.api_key}"})
            if resp.status_code == 404:
                return None
            if resp.status_code >= 400:
                raise await self.abort_from_http(resp)
            data = resp.json()
        item = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), dict) else data
        if not isinstance(item, dict) or not item.get("id"):
            return None
        out = self.remote_model(item)
        out.pop("_text", None)
        return out

    def error_code(self, err: dict, status: int | None) -> str:
        num = err.get("code")
        if status is None and isinstance(num, int):
            status = num
        if status == 403:
            return "refused"  # bộ lọc kiểm duyệt / guardrail của OpenRouter
        if status == 502:
            return "overloaded"
        return super().error_code(err, status)


def _drop_images(body: dict[str, Any], model: ModelInfo) -> None:
    """Ảnh chỉ gửi cho model đọc được ảnh; model khác chỉ nhận chữ."""
    if model.vision:
        return
    for msg in body["messages"]:
        if isinstance(msg["content"], list):
            msg["content"] = next(p["text"] for p in msg["content"] if p["type"] == "text")


class _VisionChatProvider(OpenAICompatProvider):
    """Chỉ gửi ảnh khi model đã bật vision trong danh mục."""
    attachment_types = ("image/png", "image/jpeg", "image/webp")

    def build_request(self, messages, system, model, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        _drop_images(body, model)
        return url, headers, body


class CohereProvider(_VisionChatProvider):
    id = "cohere"
    label = "Cohere"
    key_env = "COHERE_API_KEY"
    # COHERE_BASE_URL là gốc dùng chung với Embed và Rerank.
    base_url = "https://api.cohere.ai"
    chat_path = "/compatibility/v1/chat/completions"
    models_path = "/v1/models?endpoint=chat&page_size=100"
    max_tokens_field = "max_tokens"
    include_usage_option = False

    async def list_remote_models(self):
        url, headers = self.key_check_request()
        async with self._client() as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code >= 400:
                raise await self.abort_from_http(resp)
            return [self.remote_model({**m, "id": m["name"]})
                    for m in resp.json().get("models", []) if m.get("name") and not m.get("is_deprecated")]


class CerebrasProvider(OpenAICompatProvider):
    id = "cerebras"
    label = "Cerebras"
    key_env = "CEREBRAS_API_KEY"
    base_url = "https://api.cerebras.ai/v1"
    include_usage_option = False  # usage có sẵn trong chunk cuối


class NvidiaProvider(_VisionChatProvider):
    id = "nvidia"
    label = "NVIDIA"
    key_env = "NVIDIA_API_KEY"
    base_url = "https://integrate.api.nvidia.com/v1"
    max_tokens_field = "max_tokens"
    include_usage_option = False

    def key_check_request(self):
        # /models công khai, trả 200 ngay cả khi không có key.
        return None

    async def list_remote_models(self):
        models = await super().list_remote_models()
        return [m for m in models if not any(part in m["model"] for part in
                ("embed", "rerank", "nemoguard", "safety-guard", "detector", "nvclip", "gliner"))]


class TogetherProvider(_VisionChatProvider):
    id = "together"
    label = "Together AI"
    key_env = "TOGETHER_API_KEY"
    base_url = "https://api.together.ai/v1"
    max_tokens_field = "max_tokens"

    def remote_model(self, m):
        return {**super().remote_model(m), "_chat": m.get("type") in (None, "chat", "language")}

    async def list_remote_models(self):
        return [m for m in await super().list_remote_models() if m.pop("_chat")]


class KimiProvider(OpenAICompatProvider):
    id = "kimi"
    label = "Moonshot AI (Kimi)"
    key_env = "MOONSHOT_API_KEY"
    base_url = "https://api.moonshot.ai/v1"
    reasoning_fields = ("reasoning_content",)
    attachment_types = ("image/png", "image/jpeg", "image/webp")

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        _drop_images(body, model)
        return url, headers, body

    def remote_model(self, m: dict) -> dict[str, Any]:
        out = super().remote_model(m)
        out["context_window"] = m.get("context_length") or out["context_window"]
        if m.get("supports_reasoning") is not None:
            out["supports_reasoning"] = bool(m["supports_reasoning"])
        out["vision"] = bool(m.get("supports_image_in"))
        return out

    def error_code(self, err: dict, status: int | None) -> str:
        etype = str(err.get("type") or "")
        if etype in ("invalid_authentication_error", "incorrect_api_key_error"):
            return "auth"
        if etype == "exceeded_current_quota_error":
            return "quota"  # Kimi: 429 nhưng là HẾT SỐ DƯ, thử lại vô ích
        if etype == "engine_overloaded_error":
            return "overloaded"
        if etype == "resource_not_found_error" or status == 404:
            return "model_not_found"
        return super().error_code(err, status)


class QwenProvider(OpenAICompatProvider):
    id = "qwen"
    label = "Alibaba Cloud (Qwen)"
    key_env = "DASHSCOPE_API_KEY"
    base_url = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
    reasoning_fields = ("reasoning_content",)
    attachment_types = ("image/png", "image/jpeg", "image/webp")

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        _drop_images(body, model)
        return url, headers, body

    def error_code(self, err: dict, status: int | None) -> str:
        code = str(err.get("code") or "")
        low = str(err.get("message") or "").lower()
        if code == "invalid_api_key" or status == 401:
            return "auth"
        if code in ("Arrearage", "insufficient_quota") or "good standing" in low:
            return "quota"  # nợ cước / hết tiền / hết hạn mức miễn phí
        if code.startswith("Throttling"):
            return "rate_limit"
        if code == "model_not_found" or ("model" in low and "not exist" in low):
            return "model_not_found"
        if "range of input length" in low or "input length" in low and "exceed" in low:
            return "context_too_long"
        if code == "data_inspection_failed" or "inappropriate content" in low:
            return "refused"
        return super().error_code(err, status)


class ZaiProvider(OpenAICompatProvider):
    id = "zai"
    label = "Z.ai (GLM)"
    key_env = "ZAI_API_KEY"
    base_url = "https://api.z.ai/api/paas/v4"
    max_tokens_field = "max_tokens"
    reasoning_fields = ("reasoning_content",)
    include_usage_option = False  # usage có sẵn ở chunk cuối; stream_options không có trong tài liệu
    attachment_types = ("image/png", "image/jpeg", "image/webp")

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        _drop_images(body, model)
        return url, headers, body

    async def parse_events(self, events, model: str):
        # Z.ai báo lỗi giữa luồng qua finish_reason (không phải HTTP status).
        async for ev in super().parse_events(_zai_finish_errors(events, self, model), model):
            yield ev

    def error_code(self, err: dict, status: int | None) -> str:
        code = str(err.get("code") or "")
        if code in ("1000", "1001", "1002", "1003", "1004"):
            return "auth"
        if code == "1113":
            return "quota"  # hết số dư (HTTP 429)
        if code == "1211":
            return "model_not_found"
        if code == "1261":
            return "context_too_long"
        if code == "1301":
            return "refused"
        if code == "1302":
            return "rate_limit"
        if code == "1305":
            return "overloaded"
        if code in ("1210", "1214"):
            return "bad_request"
        return super().error_code(err, status)


async def _zai_finish_errors(events, provider: "ZaiProvider", model: str):
    """Chặn các finish_reason báo lỗi của Z.ai rồi đổi thành lỗi tiếng Việt."""
    async for ev in events:
        data = loads(ev.data) if ev.data.strip() != "[DONE]" else None
        if data:
            for choice in data.get("choices") or []:
                reason = choice.get("finish_reason")
                if reason == "sensitive":
                    raise provider.abort("refused", model, detail="finish_reason=sensitive")
                if reason == "model_context_window_exceeded":
                    raise provider.abort("context_too_long", model, detail="finish_reason=model_context_window_exceeded")
                if reason == "network_error":
                    raise provider.abort("interrupted", model, detail="finish_reason=network_error")
        yield ev


class MiniMaxProvider(OpenAICompatProvider):
    id = "minimax"
    label = "MiniMax"
    key_env = "MINIMAX_API_KEY"
    base_url = "https://api.minimax.io/v1"
    reasoning_fields = ("reasoning_content",)
    attachment_types = ("image/png", "image/jpeg", "image/webp")

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        _drop_images(body, model)
        body["reasoning_split"] = True  # suy luận ở reasoning_content, không lẫn <think> vào câu trả lời
        return url, headers, body

    async def parse_events(self, events, model: str):
        async for ev in super().parse_events(_minimax_base_resp(events, self, model), model):
            yield ev

    async def sse_lines(self, lines):
        # Lỗi có thể về dưới dạng JSON thường kèm HTTP 200 ({"base_resp": {...}}) thay vì SSE.
        async for line in lines:
            if line.startswith("{"):
                yield "data: " + line
                yield ""
            else:
                yield line

    def classify_http_error(self, status, payload, raw, model, retry_after) -> ProviderError:
        if isinstance(payload, dict) and isinstance(payload.get("base_resp"), dict):
            code = _minimax_code(payload["base_resp"])
            if code:
                return self.error(code, model, detail=f"HTTP {status}: {raw[:500]}", retry_after=retry_after)
        return super().classify_http_error(status, payload, raw, model, retry_after)

    def error_code(self, err: dict, status: int | None) -> str:
        etype = str(err.get("type") or "")
        low = str(err.get("message") or "").lower()
        if etype == "authorized_error" or "login fail" in low:
            return "auth"
        if "insufficient balance" in low:
            return "quota"
        return super().error_code(err, status)


_MINIMAX_CODES = {1002: "rate_limit", 1004: "auth", 2049: "auth", 1008: "quota", 1026: "refused", 1027: "refused",
                  1039: "rate_limit", 2013: "bad_request", 2069: "model_not_found", 1000: "server", 1001: "timeout",
                  1024: "server", 1033: "server"}


def _minimax_code(base_resp: dict) -> str | None:
    try:
        num = int(base_resp.get("status_code") or 0)
    except (TypeError, ValueError):
        return None
    if num == 0:
        return None
    return _MINIMAX_CODES.get(num, "server")


async def _minimax_base_resp(events, provider: "MiniMaxProvider", model: str):
    """MiniMax có thể trả lỗi trong base_resp với HTTP 200 (kể cả giữa luồng)."""
    async for ev in events:
        data = loads(ev.data) if ev.data.strip() != "[DONE]" else None
        if data and isinstance(data.get("base_resp"), dict):
            code = _minimax_code(data["base_resp"])
            if code:
                raise provider.abort(code, model, detail=f"base_resp: {data['base_resp']}")
        yield ev


class MetaProvider(OpenAICompatProvider):
    id = "meta"
    label = "Meta (Muse)"
    key_env = "META_API_KEY"
    base_url = "https://api.meta.ai/v1"
    reasoning_fields = ()  # Chat Completions của Meta không trả nội dung suy luận
    attachment_types = ("image/png", "image/jpeg", "image/webp")

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        _drop_images(body, model)
        return url, headers, body

    def error_code(self, err: dict, status: int | None) -> str:
        etype = str(err.get("type") or "")
        code = str(err.get("code") or "")
        if etype == "authentication_error" or code == "invalid_api_key":
            return "auth"
        if etype == "billing_error":
            return "quota"
        if code == "model_not_found":
            return "model_not_found"
        if etype == "rate_limit_error":
            return "rate_limit"
        return super().error_code(err, status)


class CommandCodeProvider(OpenAICompatProvider):
    id = "commandcode"
    label = "Command Code"
    key_env = "COMMANDCODE_API_KEY"
    base_url = "https://api.commandcode.ai/provider/v1"
    reasoning_fields = ("reasoning_content", "reasoning")
    attachment_types = ("image/png", "image/jpeg", "image/webp")

    def key_check_request(self):
        return None  # Command Code không có API kiểm tra key miễn phí (/models không cần key)

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        _drop_images(body, model)
        headers["CommandCode-Session-Id"] = session_id(messages)
        return url, headers, body

    async def list_remote_models(self) -> list[dict[str, Any]]:
        out = await super().list_remote_models()
        # Chỉ model gọi được qua Chat Completions (model Claude chỉ có ở /messages).
        return [m for m in out if m.pop("_chat", True)]

    async def lookup_model(self, model_name: str) -> dict[str, Any] | None:
        # Tên model không phân biệt hoa/thường; lưu đúng tên chuẩn mà Command Code liệt kê.
        for m in await self.list_remote_models():
            if str(m.get("model")).lower() == model_name.lower():
                return m
        return None

    def remote_model(self, m: dict) -> dict[str, Any]:
        out = super().remote_model(m)
        out["context_window"] = m.get("context_length") or out["context_window"]
        # Không chắc cổng chuyển tiếp tham số suy luận cho từng hãng: không gửi (model dùng mức mặc định).
        out["supports_reasoning"] = False
        routes = m.get("supported_endpoints")
        if isinstance(routes, list):
            out["_chat"] = "/chat/completions" in routes
        return out

    def error_code(self, err: dict, status: int | None) -> str:
        etype = str(err.get("type") or "")
        code = str(err.get("code") or "")
        low = str(err.get("message") or "").lower()
        if etype == "authentication_error":
            return "auth"
        if etype == "permission_error" or "model_not_in_plan" in low or code == "upgrade_required":
            return "permission"  # gói hiện tại không có model này / không có API (gói Go)
        if "insufficient credits" in low or "purchase more credits" in low:
            return "quota"
        if code == "RATE_LIMITED" or etype == "rate_limit_error":
            return "rate_limit"
        if code == "unsupported_model":
            return "model_not_found"
        return super().error_code(err, status)


def session_id(messages: list[ChatMessage]) -> str:
    """Mã phiên Command Code: ổn định trong cả cuộc trò chuyện (lịch sử luôn gửi lại từ tin đầu).

    Băm tin nhắn đầu tiên của người dùng - không lộ nội dung, không cần lưu gì thêm."""
    first = next((m.text for m in messages if m.role == "user"), "")
    digest = hashlib.sha256(f"researchbook:{first}".encode("utf-8")).hexdigest()
    return f"rb-{digest[:32]}"


MAI_PATH = "/mai/v1"
_MAI_URL = re.compile(r"https://[A-Za-z0-9.-]+(?::\d+)?(?:/[A-Za-z0-9._~/-]*)?")
_MAI_SUFFIX = re.compile(r"/(?:mai|openai|models)(?:/.*)?$", re.IGNORECASE)


def mai_endpoint(url: str) -> str:
    """Endpoint Foundry người dùng dán (có / không có /mai/v1, /openai/v1...) -> gốc resource.

    Trả "" nếu không phải địa chỉ https hợp lệ."""
    url = (url or "").strip().rstrip("/")
    if not _MAI_URL.fullmatch(url):
        return ""
    return _MAI_SUFFIX.sub("", url).rstrip("/")


class MAIProvider(OpenAICompatProvider):
    """Model của Microsoft AI (MAI-Code-2-Flash, MAI-Thinking-1...) qua Microsoft Foundry: cần API key VÀ
    endpoint của resource Foundry (mỗi người một địa chỉ, lưu ở MAI_BASE_URL)."""

    id = "mai"
    label = "Microsoft AI (MAI)"
    key_env = "MAI_API_KEY"
    endpoint_env = "MAI_BASE_URL"
    base_url = ""
    reasoning_fields = ("reasoning_content",)
    attachment_types = ("image/png", "image/jpeg", "image/webp")

    def __init__(self, api_key: str | None, *, timeout: float = 300, base_url: str | None = None):
        super().__init__(api_key, timeout=timeout)
        self.set_endpoint(base_url)

    def set_endpoint(self, url: str | None) -> None:
        root = mai_endpoint(url or "")
        self.endpoint = root
        self.base_url = f"{root}{MAI_PATH}" if root else ""

    @property
    def available(self) -> bool:
        return bool(self.api_key) and bool(self.base_url)

    def headers(self) -> dict[str, str]:
        return {"api-key": self.api_key, "accept": "text/event-stream"}

    def key_check_request(self):
        return None  # Foundry không có API kiểm tra key cho /mai/v1: kiểm tra bằng "Chạy thử"

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        _drop_images(body, model)
        return url, headers, body

    async def list_remote_models(self) -> list[dict[str, Any]]:
        return []  # tên model là tên deployment bạn tự đặt trong Foundry: không có danh sách chung

    async def lookup_model(self, model_name: str) -> dict[str, Any] | None:
        # Không hỏi trước được Foundry: nhận đúng tên deployment bạn gõ, "Chạy thử" để kiểm tra.
        return {"model": model_name, "label": model_name, "supports_reasoning": None}

    def error_code(self, err: dict, status: int | None) -> str:
        etype = str(err.get("type") or "")
        code = str(err.get("code") or "")
        low = str(err.get("message") or "").lower()
        if etype == "SafetyBlockedError" or code == "content_filter":
            return "refused"
        if status == 404 or code == "DeploymentNotFound":
            return "model_not_found"  # sai endpoint hoặc sai tên deployment
        if code in ("invalid_api_key", "Unauthorized", "401") or "access denied" in low and "key" in low:
            return "auth"
        return super().error_code(err, status)


class PerplexityProvider(OpenAICompatProvider):
    id = "perplexity"
    label = "Perplexity"
    key_env = "PERPLEXITY_API_KEY"
    base_url = "https://api.perplexity.ai/orchestrator/v1"
    reasoning_fields = ("reasoning_content",)
    attachment_types = ("image/png", "image/jpeg", "image/webp")

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        _drop_images(body, model)
        return url, headers, body

    def remote_model(self, m: dict) -> dict[str, Any]:
        out = super().remote_model(m)
        pricing = m.get("pricing") or {}
        try:
            out["price"] = {"input": float(pricing["input"]), "output": float(pricing["output"])}
            if pricing.get("cache_read") is not None:
                out["price"]["cached_input"] = float(pricing["cache_read"])
        except (KeyError, TypeError, ValueError):
            pass
        # Mức suy luận mỗi model nhận khác nhau (sai -> 400): model tự thêm thì không gửi mức.
        out["supports_reasoning"] = False
        return out

    def error_code(self, err: dict, status: int | None) -> str:
        etype = str(err.get("type") or "")
        low = str(err.get("message") or "").lower()
        if etype == "invalid_api_key":
            return "auth"
        if status == 402 and "tier" in low:
            return "permission"  # model cần hạng tài khoản cao hơn (nạp thêm mới mở)
        if status == 402 or "credit" in low:
            return "quota"
        if status == 404 or "invalid model" in low:
            return "model_not_found"
        if etype == "rate_limit_error":
            return "rate_limit"
        return super().error_code(err, status)


class MistralProvider(OpenAICompatProvider):
    id = "mistral"
    label = "Mistral AI"
    key_env = "MISTRAL_API_KEY"
    base_url = "https://api.mistral.ai/v1"
    max_tokens_field = "max_tokens"
    reasoning_fields = ("reasoning_content",)
    include_usage_option = False  # Mistral luôn gửi usage ở chunk cuối
    attachment_types = ("image/png", "image/jpeg", "image/webp")

    def build_request(self, messages, system, model: ModelInfo, max_output_tokens):
        url, headers, body = super().build_request(messages, system, model, max_output_tokens)
        _drop_images(body, model)
        for msg in body["messages"]:  # Mistral: image_url là chuỗi data URL
            if isinstance(msg["content"], list):
                for part in msg["content"]:
                    if part.get("type") == "image_url" and isinstance(part.get("image_url"), dict):
                        part["image_url"] = part["image_url"]["url"]
        return url, headers, body

    async def parse_events(self, events, model: str):
        async for ev in super().parse_events(_mistral_chunks(events), model):
            yield ev

    def remote_model(self, m: dict) -> dict[str, Any]:
        out = super().remote_model(m)
        caps = m.get("capabilities") or {}
        out["context_window"] = m.get("max_context_length") or out["context_window"]
        if isinstance(caps, dict):
            out["vision"] = bool(caps.get("vision"))
            out["_chat"] = caps.get("completion_chat", True) is not False
        return out

    async def list_remote_models(self) -> list[dict[str, Any]]:
        out = await super().list_remote_models()
        return [m for m in out if m.pop("_chat", True)]  # bỏ model nhúng / OCR / kiểm duyệt

    def classify_http_error(self, status, payload, raw, model, retry_after) -> ProviderError:
        if isinstance(payload, dict) and not isinstance(payload.get("error"), (dict, str)):
            # Mistral: {"detail": "..."} hoặc {"message": "...", "type": ..., "code": ...} ở cấp ngoài cùng.
            msg = payload.get("message") or payload.get("detail")
            if isinstance(msg, list):  # 422: danh sách lỗi kiểm tra tham số
                msg = "; ".join(str(x.get("msg") if isinstance(x, dict) else x) for x in msg)
            err = {"message": str(msg or ""), "type": payload.get("type"), "code": payload.get("code")}
            return self.error(self.error_code(err, status), model, detail=f"HTTP {status}: {raw[:500]}",
                              retry_after=retry_after)
        return super().classify_http_error(status, payload, raw, model, retry_after)

    def error_code(self, err: dict, status: int | None) -> str:
        low = str(err.get("message") or "").lower()
        if status == 401 or "unauthorized" in low:
            return "auth"
        if status == 422:
            return "bad_request"
        if "invalid model" in low or ("model" in low and "not found" in low):
            return "model_not_found"
        if "too large for model" in low or "context length" in low:
            return "context_too_long"
        return super().error_code(err, status)


async def _mistral_chunks(events):
    """delta.content dạng danh sách chunk (khi suy luận) -> reasoning_content + content dạng chuỗi."""
    import json

    async for ev in events:
        data = loads(ev.data) if ev.data.strip() != "[DONE]" else None
        changed = False
        if data:
            for choice in data.get("choices") or []:
                delta = choice.get("delta") or {}
                content = delta.get("content")
                if not isinstance(content, list):
                    continue
                thinking, text = [], []
                for part in content:
                    if not isinstance(part, dict):
                        continue
                    if part.get("type") == "thinking":
                        for t in part.get("thinking") or []:
                            if isinstance(t, dict) and isinstance(t.get("text"), str):
                                thinking.append(t["text"])
                    elif part.get("type") == "text" and isinstance(part.get("text"), str):
                        text.append(part["text"])
                delta["content"] = "".join(text)
                if thinking:
                    delta["reasoning_content"] = "".join(thinking)
                changed = True
        yield SSEEvent(ev.event, json.dumps(data, ensure_ascii=False)) if changed else ev


__all__ = ["CommandCodeProvider", "DeepSeekProvider", "GroqProvider", "KimiProvider", "MAIProvider", "MetaProvider",
           "MiniMaxProvider", "MistralProvider", "OpenAICompatProvider", "OpenRouterProvider", "PerplexityProvider",
           "QwenProvider", "XAIProvider", "ZaiProvider", "mai_endpoint"]
