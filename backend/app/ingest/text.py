"""Đọc file văn bản thuần (TXT, MD), tự nhận dạng bảng mã."""

from __future__ import annotations

import codecs
from pathlib import Path

from ..i18n import tr
from .base import ExtractedDoc, IngestError, clean_text, has_meaningful_text


def decode_bytes(data: bytes) -> str:
    """Đọc theo BOM hoặc UTF-8, rồi dùng charset-normalizer nếu cần."""
    if data.startswith(codecs.BOM_UTF8):
        return data[len(codecs.BOM_UTF8):].decode("utf-8", errors="replace")
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        if b"\x00" in data[:8192]:
            raise IngestError(tr("File không phải văn bản thuần (có vẻ là file nhị phân)."))
        repaired = _recover_utf8(data)
        if repaired is not None:
            return repaired

    from charset_normalizer import from_bytes

    best = from_bytes(data).best()
    if best is None:
        raise IngestError(tr(
            "Không nhận dạng được bảng mã của file. Hãy lưu lại file với bảng mã UTF-8."
        ))
    return str(best)


def _recover_utf8(data: bytes) -> str | None:
    text = data.decode("utf-8", errors="replace")
    # Một ký tự thay thế đã có trong tệp không phải là lỗi giải mã.
    damaged = text.count("\ufffd") - data.count(b"\xef\xbf\xbd")
    intact_non_ascii = sum(not char.isascii() and char != "\ufffd" for char in text)
    # Chỉ cứu văn bản có nhiều ký tự UTF-8 hợp lệ và rất ít lỗi giải mã.
    if intact_non_ascii >= 3 and damaged * 3 <= intact_non_ascii:
        return text
    return None


def extract_text_file(path: Path) -> ExtractedDoc:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise IngestError(tr("Không đọc được file: {error}", error=exc)) from exc
    return extract_text_bytes(data)


def extract_text_bytes(data: bytes) -> ExtractedDoc:
    text = clean_text(decode_bytes(data))
    if not has_meaningful_text(text, min_letters=1):
        raise IngestError(tr("File văn bản rỗng."))
    return ExtractedDoc(text=text)
