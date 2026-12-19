"""Trích văn bản từ PDF bằng pypdf (thuần Python, nhẹ), giữ số trang."""

from __future__ import annotations

import io
import logging
from pathlib import Path

from ..i18n import tr
from .base import ExtractedDoc, IngestError, clean_text, has_meaningful_text

# pypdf ghi rất nhiều cảnh báo vô hại với PDF "không chuẩn".
logging.getLogger("pypdf").setLevel(logging.ERROR)

PAGE_SEPARATOR = "\n\n"
MAX_LABEL_CHARS = 20


class NeedsOCR(IngestError):
    """PDF không có lớp chữ (bản scan): cần AI đọc chữ (ingest/ocr.py)."""

    def __init__(self, page_count: int, page_labels: list[str] | None):
        super().__init__(tr(
            "PDF không có lớp chữ (bản scan/ảnh chụp) và chưa đọc được chữ bằng AI. "
            "Hãy điền API key của hãng có model đọc ảnh (Gemini, Claude, GPT) rồi xử lý lại, "
            "hoặc dùng công cụ OCR để chuyển sang PDF có chữ."
        ))
        self.page_count = page_count
        self.page_labels = page_labels


def _page_labels(reader, page_count: int) -> list[str] | None:
    """Nhãn trang gốc (số in trên trang, vd. i, ii, 1, 2...). None nếu không có hoặc trùng 1..n."""
    try:
        labels = [str(x).strip()[:MAX_LABEL_CHARS] for x in reader.page_labels]
    except Exception:
        return None
    if len(labels) != page_count or labels == [str(i) for i in range(1, page_count + 1)]:
        return None
    return [lb or str(i) for i, lb in enumerate(labels, start=1)]


def extract_pdf(source: Path | bytes) -> ExtractedDoc:
    """source: đường dẫn file, hoặc nội dung PDF (khi tải từ URL)."""
    import pypdf  # import muộn: chỉ nạp khi cần, khởi động server nhanh hơn
    from pypdf.errors import FileNotDecryptedError, PdfReadError

    try:
        reader = pypdf.PdfReader(io.BytesIO(source) if isinstance(source, bytes) else str(source))
        if reader.is_encrypted:
            # Nhiều PDF chỉ "khoá" quyền in/sửa với mật khẩu rỗng - mở được.
            try:
                ok = reader.decrypt("")
            except Exception:
                ok = 0
            if not ok:
                raise IngestError(tr(
                    "PDF được bảo vệ bằng mật khẩu. Hãy mở file, bỏ mật khẩu "
                    "(hoặc in ra PDF mới) rồi tải lên lại."
                ))
        pages = reader.pages
        page_count = len(pages)
    except IngestError:
        raise
    except (PdfReadError, FileNotDecryptedError, ValueError, KeyError, OSError) as exc:
        raise IngestError(tr("Không đọc được file PDF (file hỏng hoặc không đúng định dạng): {error}",
                             error=exc)) from exc

    if page_count == 0:
        raise IngestError(tr("File PDF không có trang nào."))

    parts: list[str] = []
    page_map: list[tuple[int, int]] = []
    offset = 0
    failed_pages = 0
    for index in range(page_count):
        try:
            raw = pages[index].extract_text() or ""
        except Exception:
            failed_pages += 1
            continue
        page_text = clean_text(raw)
        if not page_text:
            continue
        if parts:
            offset += len(PAGE_SEPARATOR)
        page_map.append((offset, index + 1))
        parts.append(page_text)
        offset += len(page_text)

    text = PAGE_SEPARATOR.join(parts)
    if not has_meaningful_text(text):
        if failed_pages == page_count:
            raise IngestError(tr("Không trích được chữ từ PDF (file có thể bị hỏng)."))
        raise NeedsOCR(page_count, _page_labels(reader, page_count))

    title = None
    try:
        meta_title = reader.metadata.title if reader.metadata else None
        if meta_title and str(meta_title).strip():
            title = clean_text(str(meta_title))[:200]
    except Exception:
        pass

    return ExtractedDoc(
        text=text,
        title=title,
        page_map=page_map,
        page_count=page_count,
        page_labels=_page_labels(reader, page_count),
        meta={"failed_pages": failed_pages, "empty_pages": page_count - len(page_map)},
    )
