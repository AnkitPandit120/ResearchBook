"""Trích văn bản từ sách điện tử EPUB (EPUB 2 và 3) - đọc thẳng gói ZIP như office.py, không thêm thư viện.

- META-INF/container.xml -> tệp OPF -> spine (thứ tự đọc) -> từng chương XHTML, đổi thành văn bản bằng
  markup.html_to_text (tiêu đề h1-h6 thành "#" để bộ chia đoạn và "đọc trọn chương" nhận ra chương / mục).
- Tên sách: dc:title trong OPF.
- Bỏ trang mục lục (nav của EPUB 3, mục lục epub:type="toc") và dấu ngắt trang in (epub:type="pagebreak").
- EPUB không có số trang cố định: không có page_map (như Word).
- Sách có DRM (META-INF/encryption.xml mã hoá các chương) không đọc được: báo rõ. Phông chữ bị "làm rối"
  (font obfuscation) cũng khai báo trong encryption.xml nhưng không ảnh hưởng chữ: bỏ qua.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from ..i18n import tr
from .base import ExtractedDoc, IngestError, clean_text, has_meaningful_text
from .markup import html_to_text, local_name, parse_html
from .office import MAX_XML_BYTES, _norm, _open, _xml

NS = {
    "c": "urn:oasis:names:tc:opendocument:xmlns:container",
    "opf": "http://www.idpf.org/2007/opf",
    "dc": "http://purl.org/dc/elements/1.1/",
    "enc": "http://www.w3.org/2001/04/xmlenc#",
}
_HTML_TYPES = {"application/xhtml+xml", "text/html", "application/x-dtbook+xml"}
# Chỉ "làm rối" phông chữ nhúng, không phải DRM.
_FONT_OBFUSCATION = {"http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC"}
_SKIP_TYPES = ("pagebreak", "toc", "landmarks", "page-list")
_SKIP_ROLES = ("doc-pagebreak", "doc-toc", "doc-pagelist")
MAX_TOTAL_BYTES = 300 * 1024 * 1024   # tổng dung lượng giải nén của các chương (chống "zip bomb")


def _skip(el) -> bool:
    kinds = (el.get("epub:type") or "").lower().split()
    role = (el.get("role") or "").lower()
    return any(k in _SKIP_TYPES for k in kinds) or role in _SKIP_ROLES


def _resolve(base: PurePosixPath, href: str) -> str:
    href = unquote(href.split("#", 1)[0])
    return href.lstrip("/") if href.startswith("/") else str(_norm(base / href))


def _drm_parts(z) -> set[str]:
    root = _xml(z, "META-INF/encryption.xml")
    if root is None:
        return set()
    out: set[str] = set()
    for data in root.iter(f"{{{NS['enc']}}}EncryptedData"):
        method = data.find("enc:EncryptionMethod", NS)
        if method is not None and method.get("Algorithm") in _FONT_OBFUSCATION:
            continue
        ref = data.find(".//enc:CipherReference", NS)
        if ref is not None and ref.get("URI"):
            out.add(unquote(ref.get("URI")).lstrip("/"))
    return out


def extract_epub(path: Path) -> ExtractedDoc:
    with _open(path, "EPUB") as z:
        container = _xml(z, "META-INF/container.xml")
        rootfile = container.find(".//c:rootfile", NS) if container is not None else None
        opf_path = unquote(rootfile.get("full-path") or "") if rootfile is not None else ""
        opf = _xml(z, opf_path) if opf_path else None
        if opf is None:
            raise IngestError(tr("Không đọc được file {kind} (file hỏng hoặc không đúng định dạng).", kind="EPUB"))
        base = PurePosixPath(opf_path).parent

        manifest: dict[str, tuple[str, str, str]] = {}
        for item in opf.iterfind("opf:manifest/opf:item", NS):
            href = item.get("href")
            if href:
                manifest[item.get("id") or ""] = (_resolve(base, href), item.get("media-type") or "",
                                                  item.get("properties") or "")
        order = [manifest[ref.get("idref") or ""] for ref in opf.iterfind("opf:spine/opf:itemref", NS)
                 if (ref.get("idref") or "") in manifest]
        chapters = [part for part, media, props in order if media in _HTML_TYPES and "nav" not in props.split()]

        locked = _drm_parts(z)
        if any(part in locked for part in chapters):
            raise IngestError(tr("Sách EPUB này có DRM (khoá bản quyền) nên không đọc được. Hãy dùng bản EPUB không DRM "
                                 "hoặc xuất ra PDF."))

        blocks: list[str] = []
        total = 0
        for part in dict.fromkeys(chapters):
            try:
                info = z.getinfo(part)
            except KeyError:
                continue
            total += info.file_size
            if info.file_size > MAX_XML_BYTES or total > MAX_TOTAL_BYTES:
                raise IngestError(tr("File quá lớn hoặc có cấu trúc bất thường, không đọc được."))
            with z.open(info) as f:
                root = parse_html(f.read())
            if root is None:
                continue
            body = next((el for el in root.iter() if local_name(el) == "body"), root)
            text = html_to_text(body, skip=_skip)
            if text:
                blocks.append(text)

        title = None
        el = opf.find("opf:metadata/dc:title", NS)
        if el is not None and (el.text or "").strip():
            title = clean_text(el.text)[:200]

    text = clean_text("\n\n".join(blocks))
    if not has_meaningful_text(text):
        raise IngestError(tr("Không tìm thấy chữ trong sách EPUB (sách có thể chỉ gồm ảnh)."))
    return ExtractedDoc(text=text, title=title)


__all__ = ["extract_epub"]
