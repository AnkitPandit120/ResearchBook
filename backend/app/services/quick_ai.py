"""Một lần gọi AI nhỏ, rẻ, không stream ra giao diện (tự đặt tên notebook, dịch câu hỏi để tìm kiếm...).

- pick_low_cost_model(): model rẻ nhất đang dùng được (ưu tiên cờ "cheap", tắt được suy luận, giá đầu vào thấp);
  provider=... thì chỉ chọn trong hãng đó (câu hỏi không bị gửi sang hãng khác với hãng người dùng đang chat).
- complete(): gọi model với mức suy luận thấp nhất, gom chữ trả về, ghi chi phí vào usage_log (kể cả khi lỗi
  giữa chừng: phần đã sinh vẫn tính tiền). Lỗi -> None, không ném exception.
"""

# i18n-ignore-file: không có chữ giao diện (chỉ gọi AI và ghi nhật ký chi phí).

from __future__ import annotations

import logging

from ..providers.base import ChatMessage
from ..providers.pricing import usage_cost

log = logging.getLogger("researchbook.quick_ai")

# Model bắt buộc suy luận (không có mức "off"): dư trần output cho phần suy luận "low" (chỉ tính tiền số token
# thực sự sinh ra).
REASONING_EXTRA_TOKENS = 412


def pick_low_cost_model(registry, provider: str | None = None):
    """Model rẻ nhất đang dùng được (None = không có)."""
    available = [m for m in registry.available_models() if provider is None or m.provider == provider]
    if not available:
        return None
    return min(
        available,
        key=lambda m: (
            not m.cheap,
            "off" not in m.reasoning_levels and m.supports_reasoning,
            m.price.input if m.price else 1.0,
        ),
    )


def lowest_effort(model) -> str | None:
    """Mức suy luận thấp nhất của model ("off", không có thì "low"; model không suy luận -> None)."""
    if "off" in model.reasoning_levels:
        return "off"
    if "low" in model.reasoning_levels:
        return "low"
    return None


async def complete(provider, model, system: str, prompt: str, *, kind: str, notebook_id: str | None,
                   max_tokens: int = 100) -> str | None:
    """Gọi model một lần (mức suy luận thấp nhất), trả về toàn bộ chữ; lỗi -> None. Ghi chi phí với `kind`."""
    from . import budget

    effort = lowest_effort(model)
    limit = max_tokens + REASONING_EXTRA_TOKENS if effort == "low" else max_tokens
    out: list[str] = []
    totals: dict = {}
    failed = False
    stream = provider.stream_chat([ChatMessage("user", prompt)], system, model, effort, max_output_tokens=limit)
    try:
        async for ev in stream:
            if ev.type == "token":
                out.append(ev.text)
            elif ev.type == "usage" and ev.usage:
                for k, v in ev.usage.as_dict().items():
                    if isinstance(v, (int, float)):
                        totals[k] = totals.get(k, 0) + v
            elif ev.type == "error":
                failed = True
                break
    finally:
        aclose = getattr(stream, "aclose", None)
        if aclose:
            try:
                await aclose()
            except Exception:  # noqa: BLE001 - đang dọn dẹp
                pass
        if totals:
            cost = usage_cost(model.price, totals)
            if cost is not None:
                totals["cost_usd"] = cost
            try:
                budget.record(kind, notebook_id=notebook_id, model_id=model.id, provider=model.provider,
                              usage=totals)
            except Exception:  # noqa: BLE001
                log.exception("Không ghi được nhật ký chi phí")
    return None if failed else "".join(out)


__all__ = ["complete", "lowest_effort", "pick_low_cost_model"]
