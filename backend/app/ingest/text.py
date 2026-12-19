"""Đọc file văn bản thuần (TXT, MD), tự nhận dạng bảng mã."""

from __future__ import annotations

import codecs
from pathlib import Path

from ..i18n import tr
from .base import ExtractedDoc, IngestError, clean_text, has_meaningful_text


def decode_bytes(data: bytes) -> str:
    """UTF-8/UTF-16 (có BOM) trước, sau đó UTF-8, cuối cùng đoán bằng charset-normalizer."""
    if data.startswith(codecs.BOM_UTF8):
        return data[len(codecs.BOM_UTF8):].decode("utf-8", errors="replace")
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass

    if b"\x00" in data[:8192]:
        raise IngestError(tr("File không phải văn bản thuần (có vẻ là file nhị phân)."))

    from charset_normalizer import from_bytes

    best = from_bytes(data).best()
    if best is None:
        raise IngestError(tr(
            "Không nhận dạng được bảng mã của file. Hãy lưu lại file với bảng mã UTF-8."
        ))
    return str(best)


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
