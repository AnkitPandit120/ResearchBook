"""Thông tin một model trong models.json (dùng chung cho registry, provider, chat, studio)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from ..i18n import N_
from .pricing import Price

# 4 mức suy luận thống nhất trên giao diện: Tức thì / Thấp / Vừa / Cao.
# ("off" = trả lời ngay, không hoặc gần như không suy luận - tên hiển thị là "Tức thì".)
LEVELS: tuple[str, ...] = ("off", "low", "medium", "high")
LEVEL_LABELS = {"off": N_("Tức thì"), "low": N_("Thấp"), "medium": N_("Vừa"), "high": N_("Cao")}  # dịch: tr()
_RANK = {lv: i for i, lv in enumerate(LEVELS)}


def nearest_level(requested: str | None, allowed: tuple[str, ...] | list[str]) -> str | None:
    """Mức gần nhất với mức được yêu cầu trong số các mức model cho phép.

    Hoà thì chọn mức thấp hơn (rẻ hơn). Mức không hợp lệ -> None.
    """
    if not allowed or requested not in _RANK:
        return None
    if requested in allowed:
        return requested
    r = _RANK[requested]
    return min(allowed, key=lambda lv: (abs(_RANK[lv] - r), _RANK[lv]))


@dataclass(frozen=True)
class ModelInfo:
    id: str                          # id dùng trong API/DB, vd. "anthropic:claude-opus-5-5"
    provider: str                    # gemini | openai | anthropic
    model: str                       # tên model gửi cho nhà cung cấp
    label: str                       # tên hiển thị
    context_window: int | None = None
    max_output_tokens: int | None = None
    supports_reasoning: bool = False
    reasoning_levels: tuple[str, ...] = ()       # theo thứ tự off < low < medium < high
    default_reasoning: str | None = None
    # Ghi đè giá trị gửi cho nhà cung cấp theo từng mức, vd. {"high": "xhigh"} (OpenAI),
    # {"low": 1024} (Gemini 2.5 thinkingBudget), {"off": "between_tools"} (Claude Sonnet 5.5).
    reasoning_map: Mapping[str, Any] = field(default_factory=dict)
    streaming: bool = True
    price_note: str | None = None
    price: Price | None = None       # USD / 1 triệu token, để ước tính chi phí
    cheap: bool = False              # gợi ý cho tác vụ đơn giản (Studio)
    vision: bool = False             # đọc được ảnh / PDF scan (dùng cho OCR)
    options: Mapping[str, Any] = field(default_factory=dict)
    custom: bool = False             # người dùng tự thêm trong trang Cài đặt (không có trong models.json)
    unchecked: bool = False          # model tuỳ chỉnh thêm khi CHƯA có key: chưa kiểm tra tên với hãng

    def pick_reasoning(self, requested: str | None) -> str | None:
        """Mức suy luận thực sự dùng.

        - Model không hỗ trợ suy luận -> None (bỏ qua tham số, không báo lỗi).
        - Mức được yêu cầu không có ở model -> mức gần nhất.
        - Không yêu cầu -> mức mặc định của model.
        """
        if not self.supports_reasoning or not self.reasoning_levels:
            return None
        if requested:
            picked = nearest_level(requested, self.reasoning_levels)
            if picked:
                return picked
        if self.default_reasoning in self.reasoning_levels:
            return self.default_reasoning
        return self.reasoning_levels[0]
