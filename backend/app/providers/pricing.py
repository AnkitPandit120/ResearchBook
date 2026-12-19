"""Ước tính chi phí theo giá trong models.json (USD cho mỗi 1 triệu token).

models.json, mỗi model có thể có:
    "price": {"input": 2.0, "output": 10.0, "cached_input": 0.2,
              "long_context_threshold": 100000,       (tuỳ chọn) prompt dài hơn mức này...
              "long_input": 0.5, "long_output": 2.5}   (...thì tính theo giá này)

- Token suy luận (thinking) tính theo giá output (cả 3 hãng đều vậy và đã gộp trong
  output_tokens mà ResearchBook nhận về).
- Token đọc từ cache (cached_input_tokens, đã nằm trong input_tokens) tính theo giá
  cached_input nếu có; token GHI vào cache (cache_write_tokens - Anthropic, OpenAI GPT-5.6+
  tính ~1,25 lần giá input) theo giá cache_write nếu có, không thì theo giá input.
- Không có giá -> không ước tính (None), giao diện chỉ hiện số token.
Giá là do bạn ghi trong models.json; hãng có thể đổi giá, hãy đối chiếu trang giá của hãng.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ..i18n import N_
from .errors import Msg

PER = 1_000_000


@dataclass(frozen=True)
class Price:
    input: float
    output: float
    cached_input: float | None = None
    cache_write: float | None = None
    long_context_threshold: int | None = None
    long_input: float | None = None
    long_output: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if v is not None}


def parse_price(raw: Any) -> tuple[Price | None, str | None]:
    """(Price, lỗi). raw không có -> (None, None)."""
    if raw is None:
        return None, None
    if not isinstance(raw, Mapping):
        # Giữ "{" "}" của ví dụ JSON nguyên văn: đưa vào bằng biến.
        return None, Msg(N_('"price" phải là object {example}'), example='{"input": ..., "output": ...}')

    def num(key: str, required: bool = False) -> float | None:
        v = raw.get(key)
        if v is None:
            if required:
                raise ValueError(Msg(N_('"{field}" là bắt buộc'), field=f"price.{key}"))
            return None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
            raise ValueError(Msg(N_('"{field}" phải là số >= 0 (USD / 1 triệu token)'), field=f"price.{key}"))
        return float(v)

    try:
        threshold = raw.get("long_context_threshold")
        if threshold is not None and (isinstance(threshold, bool) or not isinstance(threshold, int) or threshold <= 0):
            raise ValueError(Msg(N_('"{field}" phải là số nguyên dương'), field="price.long_context_threshold"))
        return Price(
            input=num("input", True),  # type: ignore[arg-type]
            output=num("output", True),  # type: ignore[arg-type]
            cached_input=num("cached_input"),
            cache_write=num("cache_write"),
            long_context_threshold=threshold,
            long_input=num("long_input"),
            long_output=num("long_output"),
        ), None
    except ValueError as exc:
        return None, exc.args[0] if exc.args and isinstance(exc.args[0], Msg) else str(exc)


def estimate_cost(price: Price | None, input_tokens: int, output_tokens: int,
                  cached_input_tokens: int = 0, cache_write_tokens: int = 0) -> float | None:
    if price is None:
        return None
    long = price.long_context_threshold is not None and input_tokens > price.long_context_threshold
    in_rate = price.long_input if long and price.long_input is not None else price.input
    out_rate = price.long_output if long and price.long_output is not None else price.output
    cached = max(0, min(cached_input_tokens, input_tokens))
    written = max(0, min(cache_write_tokens, input_tokens - cached))
    cached_rate = price.cached_input if price.cached_input is not None else in_rate
    write_rate = price.cache_write if price.cache_write is not None else in_rate
    cost = ((input_tokens - cached - written) * in_rate + cached * cached_rate
            + written * write_rate + output_tokens * out_rate) / PER
    return round(cost, 6)


def usage_cost(price: Price | None, usage: Mapping[str, Any] | None) -> float | None:
    if not usage:
        return None
    reported = usage.get("cost_usd")  # chi phí thật do hãng báo (OpenRouter, xAI) - ưu tiên
    if isinstance(reported, (int, float)) and not isinstance(reported, bool):
        return round(float(reported), 9)
    if price is None:
        return None
    return estimate_cost(
        price,
        int(usage.get("input_tokens") or 0),
        int(usage.get("output_tokens") or 0),
        int(usage.get("cached_input_tokens") or 0),
        int(usage.get("cache_write_tokens") or 0),
    )
