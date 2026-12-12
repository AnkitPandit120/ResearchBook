"""Kiểu dữ liệu chung cho truy xuất và giao diện Retriever.

Muốn thêm một cách truy xuất mới (vd. embedding qua API), chỉ cần viết một lớp
có thuộc tính `name` và phương thức `search(...)` trả về list[Hit], rồi đăng ký
trong `registry.default_retrievers()`. Phần còn lại (lọc nguồn đang bật, trộn
kết quả, giới hạn token, chế độ gửi toàn bộ) dùng chung, không phải sửa.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Literal, Protocol, runtime_checkable

RetrievalMode = Literal["auto", "full", "search"]


@dataclass(frozen=True)
class Scope:
    """Phạm vi tìm: một notebook, chỉ các nguồn trong source_ids (đã bật + đã xử lý xong)."""

    notebook_id: str
    source_ids: tuple[str, ...]


@dataclass
class Hit:
    """Một kết quả thô của retriever: id chunk + điểm (càng lớn càng liên quan)."""

    chunk_id: int
    score: float
    details: dict[str, float] = field(default_factory=dict)


@runtime_checkable
class Retriever(Protocol):
    name: str

    def search(
        self, conn: sqlite3.Connection, query: str, scope: Scope, limit: int
    ) -> list[Hit]:
        """Trả về tối đa `limit` Hit, sắp theo điểm giảm dần, chỉ trong `scope`."""
        ...


@dataclass
class RetrievedChunk:
    chunk_id: int
    source_id: str
    source_title: str
    source_type: str
    position: int
    # Nội dung để gửi cho AI. Khi hai đoạn liền nhau của cùng nguồn đều được
    # chọn, phần chồng lấn bị cắt khỏi đoạn sau để không gửi trùng; khi đó
    # char_start được dời tương ứng, nên luôn có content == text[char_start:char_end].
    content: str
    char_start: int
    char_end: int
    page: int | None
    page_end: int | None
    heading: str | None
    token_estimate: int
    score: float                       # điểm tổng hợp, 0..1 (1 = liên quan nhất)
    scores: dict[str, float] = field(default_factory=dict)  # điểm theo từng retriever


@dataclass
class RetrievalResult:
    mode: Literal["full", "search", "none"]
    chunks: list[RetrievedChunk]
    query: str
    source_count: int            # số nguồn trong phạm vi (đang bật, đã xử lý xong)
    total_source_tokens: int     # tổng token của các nguồn đó
    used_tokens: int             # tổng token các đoạn trả về
    full_budget_tokens: int      # ngưỡng token cho chế độ gửi toàn bộ
    reason: str                  # giải thích ngắn (tiếng Việt) vì sao chọn chế độ này
    retrievers: list[str] = field(default_factory=list)
