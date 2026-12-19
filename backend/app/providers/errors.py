"""Phân loại lỗi của nhà cung cấp AI + thông báo tiếng Việt thân thiện.

Thông báo cho người dùng KHÔNG BAO GIỜ chứa nội dung lỗi gốc của nhà cung cấp
(có thể lộ key một phần, tên nội bộ...). Chi tiết kỹ thuật chỉ ghi vào log của
máy chủ, sau khi đã che key (redact).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..i18n import N_, tr


class Msg(str):
    """Thông báo có thể được giữ lại rồi hiện ở request khác (lỗi models.json được nạp một lần, lỗi tạo trong
    luồng nền - luồng nền luôn là tiếng Việt): render() dịch lại theo ngôn ngữ của request đang đọc.

    Giá trị chuỗi là bản dịch theo ngôn ngữ LÚC TẠO (tiếng Việt trong luồng nền / test), nên dùng thẳng như
    str vẫn đúng ở request đã tạo ra nó. Biến có thể là Msg khác (dịch lồng nhau)."""

    key: str
    kw: dict

    def __new__(cls, key: str, /, **kw: object) -> Msg:
        obj = super().__new__(cls, tr(key, **kw))
        obj.key, obj.kw = key, kw
        return obj

    def render(self) -> str:
        return tr(self.key, **{k: render(v) for k, v in self.kw.items()})


def render(value: object) -> object:
    """Msg -> chuỗi theo ngôn ngữ hiện tại; giá trị khác giữ nguyên."""
    return value.render() if isinstance(value, Msg) else value


# Mã lỗi chung cho mọi nhà cung cấp.
MESSAGES: dict[str, str] = {
    "missing_key": N_(
        "Chưa có API key cho {provider}. Hãy thêm key trong Cài đặt (biểu tượng bánh răng) → AI & "
        "API key."
    ),
    "missing_endpoint": N_(
        "Chưa có endpoint của {provider}. Hãy dán endpoint (địa chỉ resource) trong Cài đặt → AI & API key."
    ),
    "auth": N_(
        "API key của {provider} không hợp lệ, đã hết hạn hoặc đã bị thu hồi. Hãy nhập lại key trong "
        "Cài đặt → AI & API key (biến {key_env})."
    ),
    "permission": N_(
        "API key của {provider} không có quyền dùng model \"{model}\". Hãy kiểm tra quyền của "
        "tài khoản hoặc chọn model khác."
    ),
    "quota": N_(
        "Tài khoản {provider} đã hết hạn mức sử dụng hoặc hết tín dụng. Hãy kiểm tra trang "
        "thanh toán / hạn mức của {provider}, hoặc chọn model của hãng khác."
    ),
    "rate_limit": N_(
        "Đang gửi quá nhiều yêu cầu tới {provider} trong thời gian ngắn. Hãy đợi khoảng "
        "một phút rồi thử lại."
    ),
    "overloaded": N_("{provider} đang quá tải. Hãy thử lại sau ít phút hoặc chọn model khác."),
    "server": N_("Máy chủ của {provider} đang gặp sự cố. Hãy thử lại sau."),
    "timeout": N_(
        "{provider} phản hồi quá lâu nên ResearchBook đã ngừng chờ. Hãy thử lại, hoặc chọn "
        "mức suy luận thấp hơn."
    ),
    "connection": N_("Không kết nối được tới {provider}. Hãy kiểm tra kết nối Internet rồi thử lại."),
    "interrupted": N_(
        "Kết nối tới {provider} bị ngắt giữa chừng nên câu trả lời chưa đầy đủ. Hãy thử lại."
    ),
    "model_not_found": N_(
        "Model \"{model}\" không tồn tại hoặc tài khoản {provider} của bạn chưa được dùng model "
        "này. Hãy chọn model khác trong Cài đặt → AI & API key."
    ),
    "context_too_long": N_(
        "Nội dung gửi đi vượt quá giới hạn của model \"{model}\". Hãy tắt bớt nguồn hoặc chọn "
        "model có context lớn hơn."
    ),
    "refused": N_(
        "Model từ chối trả lời yêu cầu này (bộ lọc an toàn của {provider}). Hãy diễn đạt lại "
        "câu hỏi hoặc chọn model khác."
    ),
    "too_large_for_plan": N_(
        "Nội dung gửi đi lớn hơn giới hạn token mỗi phút của gói {provider} bạn đang dùng "
        "(gói miễn phí thường rất thấp). Hãy tắt bớt nguồn, chuyển sang chế độ \"chỉ đoạn liên "
        "quan\", hoặc chọn model của hãng khác."
    ),
    "bad_request": N_(
        "{provider} từ chối yêu cầu vì tham số không hợp lệ. Model \"{model}\" có thể chưa hỗ trợ "
        "cách gọi này - hãy thử model khác."
    ),
    "unknown": N_("Đã xảy ra lỗi khi gọi {provider}. Hãy thử lại sau."),
}

# Lỗi tạm thời: thử lại tự động nếu chưa nhận được chữ nào.
RETRYABLE = frozenset({"overloaded", "server", "connection", "interrupted"})
MAX_RATE_LIMIT_WAIT = 10.0  # 429 chỉ thử lại khi nhà cung cấp bảo chờ <= 10 giây


@dataclass
class ProviderError:
    code: str                       # một khoá trong MESSAGES
    message: str                    # tiếng Việt, hiển thị cho người dùng
    detail: str = ""                # chi tiết kỹ thuật, CHỈ ghi log (đã che key)
    retry_after: float | None = None

    @property
    def retryable(self) -> bool:
        if self.code in RETRYABLE:
            return True
        return (
            self.code == "rate_limit"
            and self.retry_after is not None
            and self.retry_after <= MAX_RATE_LIMIT_WAIT
        )


def friendly_message(code: str, *, provider: str, key_env: str = "", model: str = "") -> str:
    template = MESSAGES.get(code, MESSAGES["unknown"])
    # Không dùng str.format: tên model lấy từ file cấu hình, có thể chứa "{" "}" (tr() chỉ thay một lượt).
    return tr(template, provider=provider, key_env=key_env or "API key", model=model or "?")


def status_kind(status: int | None) -> str:
    """Mã lỗi suy ra từ HTTP status khi nhà cung cấp không cho biết gì thêm."""
    if status is None:
        return "unknown"
    if status == 401:
        return "auth"
    if status == 402:
        return "quota"
    if status == 403:
        return "permission"
    if status == 404:
        return "model_not_found"
    if status in (408, 504):
        return "timeout"
    if status == 413:
        return "context_too_long"
    if status == 429:
        return "rate_limit"
    if status in (503, 529):
        return "overloaded"
    if status >= 500:
        return "server"
    if status in (400, 422):
        return "bad_request"
    return "unknown"


# Dạng key phổ biến: OpenAI/Anthropic/DeepSeek "sk-...", Google "AIza...", Groq "gsk_...",
# GitHub "github_pat_..." / "ghp_..." / "gho_..." / "ghu_...".
_KEY_LIKE = re.compile(
    r"(sk-[A-Za-z0-9_\-]{8,}|AIza[0-9A-Za-z_\-]{20,}|gsk_[A-Za-z0-9]{8,}|xai-[A-Za-z0-9]{8,}"
    r"|github_pat_[A-Za-z0-9_]{8,}|gh[pousr]_[A-Za-z0-9]{8,}|LLM_[A-Za-z0-9_\-]{8,})"
)


def redact(text: str, *secrets: str) -> str:
    """Che key trong chuỗi trước khi ghi log."""
    for secret in secrets:
        if secret and len(secret) >= 6:
            text = text.replace(secret, "***")
    return _KEY_LIKE.sub("***", text)
