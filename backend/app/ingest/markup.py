"""HTML / XHTML -> văn bản dạng Markdown gọn (dùng cho EPUB và tệp .html / .htm tải lên).

Giữ cấu trúc như bộ đọc Word (word.py) để bộ chia đoạn nhận ra mục và trình đọc nguồn hiển thị đúng: tiêu đề h1-h6
thành "#", mục danh sách thành "- ", bảng thành "| a | b |", **in đậm**, *in nghiêng*. Bỏ script, style, phần tử ẩn.

Tệp .html: KHÔNG dùng trafilatura (bộ lấy nội dung chính khi thêm trang web) - với tài liệu xuất ra HTML (Word, Notion,
Google Docs, ghi chú...) nó hay bỏ sót tiêu đề, bảng, danh sách ngắn hoặc lẫn menu. Thay vào đó đọc trọn trang theo cấu
trúc, bỏ phần khung của trang web (menu, đầu / chân trang, khung bên, form); trang có đúng một <main> / <article> chứa
phần lớn chữ thì chỉ lấy phần đó. Bảng mã: BOM, <meta charset>, UTF-8, cuối cùng đoán.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..i18n import tr
from .base import ExtractedDoc, IngestError, clean_text, has_meaningful_text

_WS = re.compile(r"\s+")
_HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
_BLOCKS = frozenset(
    "p div section article main header footer nav aside blockquote figure figcaption address dd dt dl ul ol "
    "body html center details summary fieldset form hr pre table li caption tr td th tbody thead tfoot".split()
)
_ALWAYS_SKIP = frozenset("head script style noscript template svg math iframe object embed button select "
                         "textarea input canvas video audio map".split())
_BOLD = frozenset({"b", "strong"})
_ITALIC = frozenset({"i", "em", "cite", "dfn"})
# Trang web lưu về máy: phần khung của trang (menu, đầu / chân trang, khung bên, form) không phải nội dung.
PAGE_CHROME = frozenset({"nav", "header", "footer", "aside", "form"})
MAX_HTML_BYTES = 50 * 1024 * 1024
# <main> / <article> duy nhất chứa ít nhất chừng này phần chữ của trang thì coi là nội dung chính.
MAIN_SHARE = 0.4


def local_name(el) -> str:
    """Tên thẻ viết thường, bỏ namespace ("{http://www.w3.org/1999/xhtml}p" -> "p") và tiền tố ("epub:switch")."""
    tag = el.tag
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1].rsplit(":", 1)[-1].lower()


def _hidden(el) -> bool:
    if el.get("hidden") is not None:
        return True
    style = (el.get("style") or "").replace(" ", "").lower()
    return "display:none" in style or "visibility:hidden" in style


def _wrap(text: str, bold: bool, italic: bool) -> str:
    """Bọc chữ bằng ** / *; khoảng trắng hai đầu để ngoài dấu (Markdown yêu cầu)."""
    core = text.strip()
    if not core or "*" in core:
        return text
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()):]
    if bold and italic:
        core = f"***{core}***"
    elif bold:
        core = f"**{core}**"
    elif italic:
        core = f"*{core}*"
    return f"{lead}{core}{trail}"


class _Writer:
    def __init__(self, drop: frozenset[str], skip) -> None:
        self.drop = drop | _ALWAYS_SKIP
        self.skip = skip
        self.blocks: list[str] = []
        self.buf: list[str] = []
        self.prefix = ""

    # ---------------------------------------------------------- chung

    def _skipped(self, el, name: str) -> bool:
        return name in self.drop or _hidden(el) or bool(self.skip and self.skip(el))

    def flush(self) -> None:
        raw = "".join(self.buf)
        self.buf = []
        lines = [" ".join(line.split()) for line in raw.split("\n")]
        text = "\n".join(line for line in lines if line)
        if text:
            self.blocks.append(self.prefix + text)
            self.prefix = ""

    def _has_block(self, el) -> bool:
        return any(local_name(d) in _BLOCKS or local_name(d) in _HEADINGS for d in el.iterdescendants())

    def inline(self, el, bold: bool = False, italic: bool = False) -> str:
        """Chữ trong một phần tử nội dòng (giữ in đậm / nghiêng, <br> thành xuống dòng)."""
        out = [_WS.sub(" ", el.text or "")]
        for child in el:
            name = local_name(child)
            if name and not self._skipped(child, name):
                if name == "br":
                    out.append("\n")
                elif name in _BOLD or name in _ITALIC:
                    b, i = bold or name in _BOLD, italic or name in _ITALIC
                    inner = self.inline(child, b, i)
                    # Chỉ bọc ở lớp ngoài cùng (đã ở trong ** / * thì giữ nguyên chữ, tránh dấu lồng nhau).
                    out.append(inner if bold or italic else _wrap(inner, b, i))
                else:
                    out.append(self.inline(child, bold, italic))
            out.append(_WS.sub(" ", child.tail or ""))
        return "".join(out)

    def _flat_text(self, el) -> str:
        """Gom chữ của tiêu đề / ô bảng thành một dòng: thêm dấu cách ở <br> và ranh giới thẻ khối."""
        parts: list[str] = []

        def collect(node) -> None:
            if node.text:
                parts.append(node.text)
            for child in node:
                cname = local_name(child)
                if cname and not (_hidden(child) if cname == "math" else self._skipped(child, cname)):
                    if cname == "br":
                        parts.append(" ")
                    elif cname in _BLOCKS or cname in _HEADINGS:
                        parts.append(" ")
                        collect(child)
                        parts.append(" ")
                    else:
                        collect(child)
                if child.tail:
                    parts.append(child.tail)

        collect(el)
        return " ".join("".join(parts).split())

    # ---------------------------------------------------------- duyệt cây

    def walk(self, el) -> None:
        name = local_name(el)
        if not name:  # chú thích / chỉ thị xử lý
            return
        if self._skipped(el, name):
            return
        if name in _HEADINGS:
            self.flush()
            text = self._flat_text(el)
            if text:
                self.blocks.append(f"{'#' * _HEADINGS[name]} {text}")
            return
        if name == "br":
            self.buf.append("\n")
            return
        if name == "hr":
            self.flush()
            return
        if name == "pre":
            self.flush()
            text = "".join(el.itertext()).strip("\n")
            if text.strip():
                self.blocks.append(text)
            return
        if name == "table":
            self.flush()
            self._table(el)
            return
        if (name in _BOLD or name in _ITALIC) and not self._has_block(el):
            self.buf.append(_wrap(self.inline(el, name in _BOLD, name in _ITALIC), name in _BOLD, name in _ITALIC))
            return
        block = name in _BLOCKS
        if block:
            self.flush()
            if name == "li":
                self.prefix = "- "
        self.buf.append(_WS.sub(" ", el.text or ""))
        for child in el:
            self.walk(child)
            self.buf.append(_WS.sub(" ", child.tail or ""))
        if block:
            self.flush()
            self.prefix = ""

    def _table(self, table) -> None:
        rows: list[str] = []
        for tr_el in table.iter():
            if local_name(tr_el) != "tr":
                continue
            # Hàng của bảng lồng trong ô (bảng con) đã nằm trong chữ của ô cha: chỉ lấy hàng của bảng này.
            parent = tr_el.getparent()
            while parent is not None and local_name(parent) != "table":
                parent = parent.getparent()
            if parent is not table:
                continue
            cells = [self._flat_text(c) for c in tr_el if local_name(c) in ("td", "th")]
            if any(cells):
                rows.append("| " + " | ".join(cells) + " |")
        if rows:
            self.blocks.append("\n".join(rows))


def html_to_text(root, *, drop: frozenset[str] = frozenset(), skip=None) -> str:
    """Văn bản dạng Markdown của một cây HTML (lxml). drop: thẻ bỏ cả khối; skip(el) -> True: bỏ phần tử đó."""
    w = _Writer(drop, skip)
    w.walk(root)
    w.flush()
    return clean_text("\n\n".join(w.blocks))


_META_CHARSET = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9_.:-]+)""", re.I)


def sniff_encoding(data: bytes) -> str:
    """Bảng mã của tài liệu HTML: BOM -> <meta charset> -> UTF-8 nếu hợp lệ -> đoán (charset-normalizer)."""
    import codecs

    if data.startswith(codecs.BOM_UTF8):
        return "utf-8"
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    m = _META_CHARSET.search(data[:4096])
    if m:
        name = m.group(1).decode("ascii", "ignore")
        try:
            return codecs.lookup(name).name
        except LookupError:
            pass
    try:
        data.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        pass
    from charset_normalizer import from_bytes

    best = from_bytes(data[:200_000]).best()
    return best.encoding if best is not None else "utf-8"


def parse_html(data: bytes, encoding: str | None = None):
    """Cây HTML (lxml.html, chấp nhận HTML lỗi, thực thể &nbsp;...); None nếu không đọc được."""
    from lxml import etree, html

    parser = html.HTMLParser(encoding=encoding or sniff_encoding(data), remove_comments=True)
    try:
        return html.document_fromstring(data, parser=parser)
    except (etree.ParserError, ValueError, LookupError):
        return None


def _title(root) -> str | None:
    for el in root.iter():
        if local_name(el) == "title":
            text = " ".join("".join(el.itertext()).split())
            return text[:200] or None
    return None


def _text_len(el) -> int:
    return len("".join(el.itertext()).split())


def main_content(root):
    """Phần nội dung chính của trang: đúng MỘT <main> (hoặc một <article>) chứa phần lớn chữ của trang thì lấy riêng
    phần đó (trang web lưu về máy: bỏ được danh sách bài liên quan, bình luận...); không thì cả <body>."""
    body = root.find("body")
    body = body if body is not None else root
    total = _text_len(body)
    for tag in ("main", "article"):
        found = [el for el in body.iter() if local_name(el) == tag]
        if len(found) == 1 and total and _text_len(found[0]) >= MAIN_SHARE * total:
            return found[0]
    return body


def extract_html_file(path: Path) -> ExtractedDoc:
    """Tệp .html / .htm (trang web lưu về máy, tài liệu xuất ra HTML)."""
    from .text import extract_text_bytes

    try:
        if path.stat().st_size > MAX_HTML_BYTES:
            raise IngestError(tr("File quá lớn hoặc có cấu trúc bất thường, không đọc được."))
        data = path.read_bytes()
    except OSError as exc:
        raise IngestError(tr("Không đọc được file: {error}", error=exc)) from exc
    if b"\x00" in data[:8192] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise IngestError(tr("Nội dung file không phải {label} dù có đuôi tương ứng (file hỏng hoặc bị đổi đuôi).",
                             label="HTML"))
    if b"<" not in data[:65536] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return extract_text_bytes(data)  # văn bản thuần đặt đuôi .html

    root = parse_html(data)
    if root is None:
        raise IngestError(tr("Nội dung file không phải {label} dù có đuôi tương ứng (file hỏng hoặc bị đổi đuôi).",
                             label="HTML"))
    text = html_to_text(main_content(root), drop=PAGE_CHROME)
    if not has_meaningful_text(text):
        raise IngestError(tr("File {kind} không có nội dung chữ.", kind="HTML"))
    return ExtractedDoc(text=text, title=_title(root))


__all__ = ["PAGE_CHROME", "extract_html_file", "html_to_text", "local_name", "main_content", "parse_html",
           "sniff_encoding"]
