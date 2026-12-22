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
    except UnicodeDecodeError as error:
        if b"\x00" in data[:8192]:
            raise IngestError(tr("File không phải văn bản thuần (có vẻ là file nhị phân)."))
        repaired = _repair_utf8_byte(data, error)
        if repaired is not None:
            return repaired

    from charset_normalizer import from_bytes

    best = from_bytes(data).best()
    if best is None:
        raise IngestError(tr(
            "Không nhận dạng được bảng mã của file. Hãy lưu lại file với bảng mã UTF-8."
        ))
    return str(best)


def _repair_utf8_byte(data: bytes, error: UnicodeDecodeError) -> str | None:
    if error.end - error.start != 1:
        return None

    before = data[:error.start].decode("utf-8")
    try:
        after = data[error.end:].decode("utf-8")
    except UnicodeDecodeError:
        return None

    # Một byte lỗi giữa nhiều ký tự UTF-8 hợp lệ khác với văn bản mã cũ gần như toàn ASCII.
    if sum(not char.isascii() for char in before + after) < 3:
        return None
    return before + "\ufffd" + after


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
