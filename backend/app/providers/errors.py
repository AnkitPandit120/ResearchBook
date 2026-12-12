"""Phân loại lỗi của nhà cung cấp AI + thông báo tiếng Việt thân thiện.

Thông báo cho người dùng KHÔNG BAO GIỜ chứa nội dung lỗi gốc của nhà cung cấp
(có thể lộ key một phần, tên nội bộ...). Chi tiết kỹ thuật chỉ ghi vào log của
máy chủ, sau khi đã che key (redact).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Mã lỗi chung cho mọi nhà cung cấp.
MESSAGES: dict[str, str] = {
    "missing_key": (
        "Chưa có API key cho {provider}. Hãy thêm key trong Cài đặt (biểu tượng bánh răng) → AI & "
        "API key (hoặc điền {key_env} trong backend/.env)."
    ),
    "auth": (
        "API key của {provider} không hợp lệ, đã hết hạn hoặc đã bị thu hồi. Hãy nhập lại key trong "
        "Cài đặt → AI & API key (biến {key_env})."
    ),
    "permission": (
        "API key của {provider} không có quyền dùng model \"{model}\". Hãy kiểm tra quyền của "
        "tài khoản hoặc chọn model khác."
    ),
    "quota": (
        "Tài khoản {provider} đã hết hạn mức sử dụng hoặc hết tín dụng. Hãy kiểm tra trang "
        "thanh toán / hạn mức của {provider}, hoặc chọn model của hãng khác."
    ),
    "rate_limit": (
        "Đang gửi quá nhiều yêu cầu tới {provider} trong thời gian ngắn. Hãy đợi khoảng "
        "một phút rồi thử lại."
    ),
    "overloaded": "{provider} đang quá tải. Hãy thử lại sau ít phút hoặc chọn model khác.",
    "server": "Máy chủ của {provider} đang gặp sự cố. Hãy thử lại sau.",
    "timeout": (
        "{provider} phản hồi quá lâu nên ResearchBook đã ngừng chờ. Hãy thử lại, hoặc chọn "
        "mức suy luận thấp hơn."
    ),
    "connection": "Không kết nối được tới {provider}. Hãy kiểm tra kết nối Internet rồi thử lại.",
    "interrupted": (
        "Kết nối tới {provider} bị ngắt giữa chừng nên câu trả lời chưa đầy đủ. Hãy thử lại."
    ),
    "model_not_found": (
        "Model \"{model}\" không tồn tại hoặc tài khoản {provider} của bạn chưa được dùng model "
        "này. Hãy chọn model khác trong Cài đặt → AI & API key (hoặc sửa models.json)."
    ),
    "context_too_long": (
        "Nội dung gửi đi vượt quá giới hạn của model \"{model}\". Hãy tắt bớt nguồn hoặc chọn "
        "model có context lớn hơn."
    ),
    "refused": (
        "Model từ chối trả lời yêu cầu này (bộ lọc an toàn của {provider}). Hãy diễn đạt lại "
        "câu hỏi hoặc chọn model khác."
    ),
    "too_large_for_plan": (
        "Nội dung gửi đi lớn hơn giới hạn token mỗi phút của gói {provider} bạn đang dùng "
        "(gói miễn phí thường rất thấp). Hãy tắt bớt nguồn, chuyển sang chế độ \"chỉ đoạn liên "
        "quan\", hoặc chọn model của hãng khác."
    ),
    "runtime_missing": (
        "Chưa cài thành phần GitHub Copilot. Hãy chạy lại start.bat (khi đã điền GITHUB_TOKEN) "
        "để tự cài, rồi khởi động lại ResearchBook."
    ),
    "copilot_permission": (
        "Token GitHub chưa có quyền \"Copilot Requests\". Vào GitHub → Settings → Developer settings → "
        "Fine-grained tokens → bấm vào token → Edit → Permissions → Add permissions → chọn "
        "\"Copilot Requests\" → Update. Không cần đổi GITHUB_TOKEN (nếu GitHub tạo token mới thì "
        "dán lại vào backend/.env và khởi động lại)."
    ),
    "copilot_no_plan": (
        "Tài khoản GitHub này chưa bật GitHub Copilot (hoặc gói không cho dùng qua SDK). Hãy bật "
        "Copilot Free/Student tại https://github.com/settings/copilot rồi thử lại."
    ),
    "runtime_failed": (
        "Không khởi động được thành phần GitHub Copilot trên máy này (runtime bị chặn hoặc thiếu "
        "thư viện hệ thống - có thể do phần mềm diệt virus hoặc Smart App Control của Windows). "
        "Các hãng AI khác vẫn dùng bình thường. Xem mục \"GitHub Copilot\" trong README."
    ),
    "bad_request": (
        "{provider} từ chối yêu cầu vì tham số không hợp lệ. Có thể cấu hình của model "
        "\"{model}\" trong models.json chưa đúng."
    ),
    "unknown": "Đã xảy ra lỗi khi gọi {provider}. Hãy thử lại sau.",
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
    # Không dùng str.format: tên model lấy từ file cấu hình, có thể chứa "{" "}".
    return (
        template.replace("{provider}", provider)
        .replace("{key_env}", key_env or "API key")
        .replace("{model}", model or "?")
    )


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
