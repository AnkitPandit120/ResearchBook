"""Trích xuất văn bản từ các loại nguồn."""

from __future__ import annotations

from pathlib import Path

from ..i18n import N_, tr
from .base import ExtractedDoc, IngestError

# Đuôi file được hỗ trợ -> loại nguồn (cột sources.type)
FILE_TYPES: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "txt",
    ".text": "txt",
    ".md": "md",
    ".markdown": "md",
    ".pptx": "pptx",
    ".xlsx": "xlsx",
    ".epub": "epub",
    ".html": "html",
    ".htm": "html",
    ".odt": "odt",
    ".ods": "ods",
    ".odp": "odp",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
}
AUDIO_MIME = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".wav": "audio/wav", ".ogg": "audio/ogg",
              ".oga": "audio/ogg", ".opus": "audio/ogg", ".flac": "audio/flac", ".aac": "audio/aac"}
VIDEO_MIME = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
              ".mpeg": "video/mpeg", ".mpg": "video/mpeg"}
FILE_TYPES.update({ext: "audio" for ext in AUDIO_MIME})
FILE_TYPES.update({ext: "video" for ext in VIDEO_MIME})
MEDIA_MIME = {**AUDIO_MIME, **VIDEO_MIME}
# Ảnh: kiểu MIME gửi cho AI khi đọc chữ.
IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}

# Dịch lúc dùng: tr(UNSUPPORTED_HINTS[ext]).
UNSUPPORTED_HINTS: dict[str, str] = {
    ".doc": N_("File Word cũ (.doc) chưa được hỗ trợ. Hãy mở bằng Word và lưu lại thành .docx."),
    ".rtf": N_("File .rtf chưa được hỗ trợ. Hãy lưu lại thành .docx hoặc .txt."),
    ".ppt": N_("File PowerPoint cũ (.ppt) chưa được hỗ trợ. Hãy lưu lại thành .pptx hoặc xuất ra PDF."),
    ".xls": N_("File Excel cũ (.xls) chưa được hỗ trợ. Hãy lưu lại thành .xlsx."),
    ".heic": N_("Ảnh .heic chưa được hỗ trợ. Hãy chuyển sang .jpg hoặc .png."),
}


def extract_file(path: Path, source_type: str) -> ExtractedDoc:
    if source_type == "pdf":
        from .pdf import extract_pdf

        return extract_pdf(path)
    if source_type == "docx":
        from .word import extract_docx

        return extract_docx(path)
    if source_type in ("txt", "md", "text"):
        from .text import extract_text_file

        return extract_text_file(path)
    if source_type == "pptx":
        from .office import extract_pptx

        return extract_pptx(path)
    if source_type == "xlsx":
        from .office import extract_xlsx

        return extract_xlsx(path)
    if source_type == "epub":
        from .epub import extract_epub

        return extract_epub(path)
    if source_type == "html":
        from .markup import extract_html_file

        return extract_html_file(path)
    if source_type in ("odt", "ods", "odp"):
        from . import odf

        return {"odt": odf.extract_odt, "ods": odf.extract_ods, "odp": odf.extract_odp}[source_type](path)
    raise IngestError(tr("Loại nguồn không hỗ trợ: {type}", type=source_type))


__all__ = ["AUDIO_MIME", "ExtractedDoc", "IngestError", "FILE_TYPES", "IMAGE_MIME", "MEDIA_MIME", "UNSUPPORTED_HINTS",
           "VIDEO_MIME", "extract_file"]
