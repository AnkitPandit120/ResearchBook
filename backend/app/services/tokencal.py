"""Hiệu chỉnh ước tính token theo TỪNG HÃNG, học từ số token thật hãng báo về.

App ước tính token bằng một công thức chung (chunker.estimate_tokens: ~4 ký tự / token). Mỗi hãng có bộ tách từ
riêng nên số thật lệch nhiều, nhất là với tiếng Việt: đo 12/2026, OpenAI text-embedding-3 đếm GẤP 1,84 lần ước tính,
Voyage chỉ 1,01 lần. Ước tính lệch thì chi phí hiện trước khi gửi / khi đổi bộ đọc hiểu cũng lệch.

Cách làm: sau mỗi lượt gọi AI (chat, đọc hiểu nguồn), so số token hãng báo với số app ước tính cho đúng phần đã gửi,
rồi cập nhật tỉ lệ của hãng đó (trung bình trượt). Ước tính sau nhân với tỉ lệ này. Chưa có số liệu thì dùng giá trị
đo sẵn (SEEDS) hoặc 1. Lưu trong app_settings["token_calibration"]: {"chat:openai": {"r": 1.31, "n": 12}, ...}.
"""

from __future__ import annotations

import logging
import threading

from ..db import connect

log = logging.getLogger("researchbook.tokencal")

KEY = "token_calibration"
ALPHA = 0.25            # trọng số của lượt mới (trung bình trượt)
MIN_ESTIMATE = 300      # bỏ qua lượt quá nhỏ (phần cố định của hãng làm lệch tỉ lệ)
LOW, HIGH = 0.6, 3.0    # tỉ lệ hợp lý; ngoài khoảng này coi là bất thường, không học
# Giá trị đo sẵn (12/2026, tài liệu tiếng Việt) - dùng tới khi có số liệu thật của máy này.
SEEDS = {"embed:openai": 1.84, "embed:voyage": 1.01}

_lock = threading.Lock()
_cache: dict | None = None


def _load() -> dict:
    global _cache
    if _cache is None:
        from .ai_config import _get

        conn = connect()
        try:
            data = _get(conn, KEY, {})
        finally:
            conn.close()
        _cache = data if isinstance(data, dict) else {}
    return _cache


def factor(kind: str, provider: str | None) -> float:
    """Tỉ lệ token thật / ước tính cho hãng (kind: "chat" | "embed")."""
    if not provider:
        return 1.0
    key = f"{kind}:{provider}"
    try:
        item = _load().get(key)
    except Exception:  # noqa: BLE001 - chưa có database (test / lúc khởi động)
        item = None
    if isinstance(item, dict) and isinstance(item.get("r"), (int, float)):
        return float(item["r"])
    return SEEDS.get(key, 1.0)


def record(kind: str, provider: str | None, estimated: int, actual: int | None) -> None:
    """Học từ một lượt gọi: estimated = app ước tính cho phần đã gửi, actual = hãng báo."""
    if not provider or not actual or estimated < MIN_ESTIMATE:
        return
    ratio = actual / estimated
    if not LOW <= ratio <= HIGH:
        return
    from .ai_config import _get, _set

    key = f"{kind}:{provider}"
    with _lock:
        conn = connect()
        try:
            with conn:
                data = _get(conn, KEY, {})
                data = data if isinstance(data, dict) else {}
                item = data.get(key) if isinstance(data.get(key), dict) else None
                old = float(item["r"]) if item and isinstance(item.get("r"), (int, float)) else SEEDS.get(key)
                new = ratio if old is None else old + ALPHA * (ratio - old)
                data[key] = {"r": round(new, 4), "n": int(item.get("n", 0) if item else 0) + 1}
                _set(conn, KEY, data)
        except Exception:  # noqa: BLE001 - hiệu chỉnh không được làm hỏng lượt gọi
            log.debug("Không lưu được hiệu chỉnh token", exc_info=True)
            return
        finally:
            conn.close()
        global _cache
        _cache = data


def reset_cache() -> None:
    global _cache
    _cache = None


__all__ = ["SEEDS", "factor", "record", "reset_cache"]
