"""Trích văn bản từ OpenDocument (LibreOffice / OpenOffice): .odt (văn bản), .ods (bảng tính), .odp (trình chiếu).

Đọc thẳng gói ZIP + content.xml như office.py (không thêm thư viện; lxml đã có). Cùng cách trình bày với bộ đọc
Word / PowerPoint / Excel để mọi loại tài liệu hiển thị và chia đoạn giống nhau:

- .odt: tiêu đề (text:h, kiểu "Title") thành "#", mục danh sách thành "- ", bảng thành "| a | b |"; giữ **in đậm**,
  *in nghiêng*, <u>gạch chân</u>, ~~gạch ngang~~ (đọc từ kiểu chữ, kể cả kiểu kế thừa). Chú thích cuối trang đặt ngay
  sau đoạn chứa nó ("[1] …"); khung chữ (text box) sau đoạn neo nó. Bỏ mục lục / chỉ mục tự sinh, bình luận và phần
  đã xoá khi bật theo dõi thay đổi. Dấu ngắt trang mềm (text:soft-page-break, LibreOffice ghi theo bố cục lúc lưu) cho
  biết số trang -> trích dẫn ghi được "trang" như PDF; tệp không có dấu này (vd. xuất từ Google Docs) thì không có trang.
- .ods: mỗi sheet một mục "# Tên sheet", mỗi hàng một dòng "| a | b | c |" (chữ hiển thị của ô); bỏ sheet ẩn. Ô / hàng
  lặp lại (number-*-repeated, LibreOffice ghi hàng nghìn ô trống ở cuối) không bị nhân lên vô ích.
- .odp: mỗi trang chiếu là một "trang" (page_map) như .pptx: "# Slide n: tiêu đề", nội dung khung chữ, bảng, ghi chú
  của người thuyết trình.
- Tệp đặt mật khẩu (content.xml bị mã hoá) không đọc được: báo rõ.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..i18n import tr
from .base import ExtractedDoc, IngestError, clean_text, has_meaningful_text
from .office import MAX_CELLS, MAX_ROWS_PER_SHEET, PAGE_SEPARATOR, _open, _xml
from .word import _wrap

NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "draw": "urn:oasis:names:tc:opendocument:xmlns:drawing:1.0",
    "presentation": "urn:oasis:names:tc:opendocument:xmlns:presentation:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
    "dc": "http://purl.org/dc/elements/1.1/",
    "manifest": "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0",
}


def q(prefix: str, name: str) -> str:
    return f"{{{NS[prefix]}}}{name}"


# Loại tệp -> (mimetype trong gói, tên hiện trong thông báo).
KINDS = {
    "odt": ("application/vnd.oasis.opendocument.text", "OpenDocument (.odt)"),
    "ods": ("application/vnd.oasis.opendocument.spreadsheet", "OpenDocument (.ods)"),
    "odp": ("application/vnd.oasis.opendocument.presentation", "OpenDocument (.odp)"),
}
MAX_REPEAT_COLUMNS = 64     # một ô có chữ lặp lại sang nhiều cột: chỉ ghi chừng này lần
MAX_REPEAT_ROWS = 1_000     # một hàng có chữ lặp lại nhiều lần (hiếm): chỉ ghi chừng này lần

_P, _H = q("text", "p"), q("text", "h")
_SPAN, _S, _TAB, _BR = q("text", "span"), q("text", "s"), q("text", "tab"), q("text", "line-break")
_NOTE, _SOFT_BREAK = q("text", "note"), q("text", "soft-page-break")
_LIST, _LIST_ITEM, _LIST_HEADER = q("text", "list"), q("text", "list-item"), q("text", "list-header")
_TABLE = q("table", "table")
_FRAME = q("draw", "frame")
# Bỏ cả khối: mục lục / chỉ mục tự sinh, bình luận, phần đã xoá (theo dõi thay đổi), khai báo biến, form, chữ ruby phụ.
_SKIP = {q("text", t) for t in ("table-of-content", "illustration-index", "table-index", "object-index",
                                "user-index", "alphabetical-index", "tracked-changes", "sequence-decls",
                                "variable-decls", "user-field-decls", "dde-connection-decls", "ruby-text")} | {
    q("office", "annotation"), q("office", "annotation-end"), q("office", "forms"), q("draw", "image"),
    q("draw", "object"), q("draw", "object-ole"), q("presentation", "notes"), q("draw", "page-thumbnail"),
    q("table", "shapes")}
_BOLD = {"bold", "600", "700", "800", "900"}
_PLAIN = (False, False, False, False)
Marks = tuple[bool, bool, bool, bool]


# ------------------------------------------------------------------ kiểu chữ


class _Styles:
    """Kiểu chữ / kiểu đoạn (content.xml: kiểu tự động; styles.xml: kiểu có tên), có kế thừa parent-style-name."""

    def __init__(self, roots) -> None:
        self.by_name: dict[tuple[str, str], tuple[str | None, Marks, str]] = {}
        for root in roots:
            if root is None:
                continue
            for st in root.iter(q("style", "style")):
                name, family = st.get(q("style", "name")), st.get(q("style", "family")) or ""
                if not name:
                    continue
                props = st.find(q("style", "text-properties"))
                marks = (None, None, None, None)
                if props is not None:
                    weight = props.get(q("fo", "font-weight"))
                    style = props.get(q("fo", "font-style"))
                    under = props.get(q("style", "text-underline-style"))
                    strike = props.get(q("style", "text-line-through-style"))
                    marks = (None if weight is None else weight in _BOLD,
                             None if style is None else style in ("italic", "oblique"),
                             None if under is None else under != "none",
                             None if strike is None else strike != "none")
                display = st.get(q("style", "display-name")) or name
                self.by_name[(family, name)] = (st.get(q("style", "parent-style-name")), marks, display)

    def marks(self, family: str, name: str | None) -> Marks:
        out: list[bool | None] = [None, None, None, None]
        for _ in range(12):
            if not name or (family, name) not in self.by_name:
                break
            parent, marks, _display = self.by_name[(family, name)]
            out = [o if o is not None else m for o, m in zip(out, marks)]
            name = parent
        return tuple(bool(x) for x in out)  # type: ignore[return-value]

    def is_title(self, name: str | None) -> bool:
        for _ in range(12):
            if not name:
                return False
            if name == "Title" or name.lower() == "title":
                return True
            entry = self.by_name.get(("paragraph", name))
            if entry is None:
                return False
            if entry[2].lower() == "title":
                return True
            name = entry[0]
        return False


# ------------------------------------------------------------------ văn bản (.odt) và khung chữ


class _Writer:
    """Duyệt nội dung OpenDocument thành các khối chữ [(trang, chữ)]."""

    def __init__(self, styles: _Styles, plain: bool = False) -> None:
        self.styles = styles
        self.plain = plain
        self.blocks: list[tuple[int, str]] = []
        self.page = 1
        self.breaks = 0
        self.notes: list[str] = []
        self.frames: list = []

    def _pieces(self, el, marks: Marks, out: list[tuple[str, Marks]]) -> None:
        if el.text:
            out.append((el.text, marks))
        for child in el:
            tag = child.tag
            if not isinstance(tag, str):   # chú thích XML
                pass
            elif tag == _SPAN:
                own = self.styles.marks("text", child.get(q("text", "style-name")))
                self._pieces(child, tuple(a or b for a, b in zip(marks, own)), out)
            elif tag == _S:
                try:
                    n = max(1, min(int(child.get(q("text", "c")) or 1), 100))
                except ValueError:
                    n = 1
                out.append((" " * n, marks))
            elif tag == _TAB:
                out.append((" ", marks))
            elif tag == _BR:
                out.append(("\n", marks))
            elif tag == _NOTE:
                self._note(child)
            elif tag == _SOFT_BREAK:
                self._page_break()
            elif tag == _FRAME or tag.startswith(f"{{{NS['draw']}}}"):
                self.frames.append(child)   # khung chữ / hình neo trong đoạn: đọc sau đoạn
            elif tag in _SKIP:
                pass
            else:
                self._pieces(child, marks, out)   # liên kết, trường (số trang, ngày...), bookmark...
            if child.tail:
                out.append((child.tail, marks))

    def inline(self, el, base: Marks = _PLAIN, plain: bool = False) -> str:
        """Chữ của một đoạn (giữ định dạng trừ khi plain). Chú thích, khung chữ, ngắt trang gặp trong đoạn được ghi
        lại để đọc sau đoạn."""
        pieces: list[tuple[str, Marks]] = []
        self._pieces(el, base, pieces)
        merged: list[tuple[str, Marks]] = []
        for text, marks in pieces:
            marks = _PLAIN if self.plain or plain else marks
            text = re.sub(r"[ \t\r\n]+", " ", text) if text != "\n" else text
            if merged and merged[-1][1] == marks:
                merged[-1] = (merged[-1][0] + text, marks)
            else:
                merged.append((text, marks))
        out = "".join(_wrap(t, *m) if any(m) else t for t, m in merged)
        return "\n".join(" ".join(line.split()) for line in out.split("\n")).strip()

    def _page_break(self) -> None:
        self.page += 1
        self.breaks += 1

    def _note(self, note) -> None:
        cite = note.find(q("text", "note-citation"))
        body = note.find(q("text", "note-body"))
        if body is None:
            return
        sub = _Writer(self.styles, plain=self.plain)
        for child in body:
            sub.block(child)
        text = " ".join(t for _, t in sub.blocks)
        label = " ".join((cite.text or "").split()) if cite is not None else ""
        if text:
            self.notes.append(f"[{label}] {text}" if label else text)

    def _emit(self, page: int, text: str) -> None:
        if text:
            self.blocks.append((page, text))
        notes, frames = self.notes, self.frames
        self.notes, self.frames = [], []
        for note in notes:
            self.blocks.append((self.page, note))
        for frame in frames:
            for child in frame:
                self.block(child)

    def paragraph(self, el, prefix: str = "") -> None:
        page = self.page
        level = 0
        if el.tag == _H:
            try:
                level = max(1, min(int(el.get(q("text", "outline-level")) or 1), 6))
            except ValueError:
                level = 1
        elif self.styles.is_title(el.get(q("text", "style-name"))):
            level = 1
        if level:   # tiêu đề: không bọc định dạng, một dòng
            text = " ".join(self.inline(el, plain=True).split())
        else:
            text = self.inline(el, self.styles.marks("paragraph", el.get(q("text", "style-name"))))
        if text:
            text = f"{'#' * level} {text}" if level else prefix + text
        self._emit(page, text)

    def table(self, el) -> None:
        rows: list[str] = []
        for row in el.iter(q("table", "table-row")):
            # Hàng của bảng con (bảng trong ô) thuộc về chữ của ô cha: chỉ lấy hàng của bảng này.
            parent = row.getparent()
            while parent is not None and parent.tag != _TABLE:
                parent = parent.getparent()
            if parent is not el:
                continue
            cells = []
            for cell in row:
                if cell.tag not in (q("table", "table-cell"), q("table", "covered-table-cell")):
                    continue
                sub = _Writer(self.styles, plain=True)
                for child in cell:
                    sub.block(child)
                cells.append(" ".join(t.lstrip("#- ") for _, t in sub.blocks))
            if any(cells):
                rows.append("| " + " | ".join(cells) + " |")
        if rows:
            self._emit(self.page, "\n".join(rows))

    def block(self, el, prefix: str = "") -> None:
        tag = el.tag
        if not isinstance(tag, str) or tag in _SKIP:
            return
        if tag in (_P, _H):
            self.paragraph(el, prefix)
        elif tag == _LIST:
            for item in el:
                if item.tag not in (_LIST_ITEM, _LIST_HEADER):
                    continue
                first = True
                for child in item:
                    if child.tag in (_P, _H):
                        self.block(child, "- " if first and item.tag == _LIST_ITEM else "")
                        first = False
                    else:
                        self.block(child)
        elif tag == _TABLE:
            self.table(el)
        elif tag == _SOFT_BREAK:
            self._page_break()
        else:
            for child in el:   # mục (text:section), khung chữ, nhóm hình, ô... : đọc phần bên trong
                self.block(child)


def _join(blocks: list[tuple[int, str]]) -> tuple[str, list[tuple[int, int]]]:
    """Ghép khối thành văn bản + page_map [(vị trí ký tự, trang)] (chỉ đổi trang mới ghi)."""
    texts: list[str] = []
    page_map: list[tuple[int, int]] = []
    offset = 0
    last = None
    for page, block in blocks:
        block = clean_text(block)
        if not block:
            continue
        if texts:
            offset += 2
        if page != last:
            page_map.append((offset, page))
            last = page
        texts.append(block)
        offset += len(block)
    return "\n\n".join(texts), page_map


# ------------------------------------------------------------------ mở gói


def _load(path: Path, kind: str):
    """(content.xml, styles của tài liệu, meta.xml) - kiểm tra mimetype và mật khẩu."""
    mimetype, label = KINDS[kind]
    with _open(path, label) as z:
        try:
            declared = z.read("mimetype")[:200].decode("ascii", "ignore").strip()
        except KeyError:
            declared = ""
        if declared and not declared.startswith(mimetype):
            raise IngestError(tr("Nội dung file không phải {label} dù có đuôi tương ứng (file hỏng hoặc bị đổi đuôi).",
                                 label=label))
        manifest = z.read("META-INF/manifest.xml") if "META-INF/manifest.xml" in z.namelist() else b""
        if b"encryption-data" in manifest:
            raise IngestError(tr("File được đặt mật khẩu nên không đọc được. Hãy mở file, bỏ mật khẩu rồi tải lên lại."))
        try:
            content = _xml(z, "content.xml")
            styles = _xml(z, "styles.xml")
            meta = _xml(z, "meta.xml")
        except IngestError:
            raise
        except Exception as exc:   # XML hỏng
            raise IngestError(tr("Không đọc được file {kind} (file hỏng hoặc không đúng định dạng).",
                                 kind=label)) from exc
    if content is None:
        raise IngestError(tr("Không đọc được file {kind} (file hỏng hoặc không đúng định dạng).", kind=label))
    return content, _Styles([styles, content]), meta


def _title(meta) -> str | None:
    if meta is None:
        return None
    el = meta.find(f".//{q('dc', 'title')}")
    if el is not None and (el.text or "").strip():
        return clean_text(el.text)[:200]
    return None


def _body(content, name: str):
    body = content.find(q("office", "body"))
    return body.find(q("office", name)) if body is not None else None


# ------------------------------------------------------------------ .odt


def extract_odt(path: Path) -> ExtractedDoc:
    content, styles, meta = _load(path, "odt")
    root = _body(content, "text")
    w = _Writer(styles)
    if root is not None:
        for child in root:
            w.block(child)
    text, page_map = _join(w.blocks)
    if not has_meaningful_text(text):
        raise IngestError(tr("File {kind} không có nội dung chữ.", kind="OpenDocument (.odt)"))
    paged = w.breaks > 0 and len(page_map) > 1
    return ExtractedDoc(text=text, title=_title(meta), page_map=page_map if paged else None,
                        page_count=max(p for _, p in page_map) if paged else None)


# ------------------------------------------------------------------ .ods


def _repeat(el, attr: str, cap: int) -> int:
    try:
        return max(1, min(int(el.get(q("table", attr)) or 1), cap))
    except ValueError:
        return 1


def _hidden_tables(content) -> set[str]:
    """Tên kiểu bảng (kiểu tự động trong content.xml) có table:display="false": sheet ẩn."""
    out: set[str] = set()
    for st in content.iter(q("style", "style")):
        props = st.find(q("style", "table-properties"))
        if props is not None and props.get(q("table", "display")) == "false":
            out.add(st.get(q("style", "name")) or "")
    return out


def extract_ods(path: Path) -> ExtractedDoc:
    content, styles, meta = _load(path, "ods")
    root = _body(content, "spreadsheet")
    hidden = _hidden_tables(content)
    blocks: list[str] = []
    cells_total = 0
    truncated = False
    for sheet in root.findall(_TABLE) if root is not None else []:
        if sheet.get(q("table", "style-name")) in hidden:
            continue
        name = sheet.get(q("table", "name")) or "Sheet"
        rows: list[str] = []
        for row in sheet.iter(q("table", "table-row")):
            if len(rows) >= MAX_ROWS_PER_SHEET or cells_total >= MAX_CELLS:
                truncated = True
                break
            values: dict[int, str] = {}
            col = 0
            for cell in row:
                if cell.tag not in (q("table", "table-cell"), q("table", "covered-table-cell")):
                    continue
                span = _repeat(cell, "number-columns-repeated", 1_000_000)
                w = _Writer(styles, plain=True)
                for child in cell:
                    if child.tag in (_P, _H):
                        w.block(child)
                val = " ".join(t for _, t in w.blocks)
                if not val:
                    val = (cell.get(q("office", "string-value")) or cell.get(q("office", "value")) or "").strip()
                if val:
                    for i in range(min(span, MAX_REPEAT_COLUMNS)):
                        values[col + i] = val
                        cells_total += 1
                col += span
            if values:
                line = "| " + " | ".join(values.get(i, "") for i in range(max(values) + 1)) + " |"
                for _ in range(_repeat(row, "number-rows-repeated", MAX_REPEAT_ROWS)):
                    rows.append(line)
        if len(rows) > MAX_ROWS_PER_SHEET:
            rows, truncated = rows[:MAX_ROWS_PER_SHEET], True
        if rows:
            blocks.append(f"# {name}\n" + "\n".join(rows))
    text = clean_text("\n\n".join(blocks))
    if not has_meaningful_text(text):
        raise IngestError(tr("File {kind} không có nội dung chữ.", kind="OpenDocument (.ods)"))
    return ExtractedDoc(text=text, title=_title(meta), meta={"truncated": truncated})


# ------------------------------------------------------------------ .odp

_SKIP_CLASSES = {"page-number", "date-time", "footer", "header", "page"}


def _slide_lines(page, styles: _Styles) -> tuple[str | None, list[str]]:
    title = None
    lines: list[str] = []
    for frame in page.iter(_FRAME, q("draw", "custom-shape"), q("draw", "rect"), q("draw", "ellipse"),
                           q("draw", "polygon"), q("draw", "path")):
        # Khung nằm trong phần ghi chú (presentation:notes) tính riêng; khung lồng trong khung khác: đã đọc theo cha.
        anc = frame.getparent()
        nested = False
        while anc is not None and anc is not page:
            if anc.tag == q("presentation", "notes") or anc.tag == _FRAME:
                nested = True
                break
            anc = anc.getparent()
        if nested:
            continue
        cls = frame.get(q("presentation", "class")) or ""
        if cls in _SKIP_CLASSES:
            continue
        w = _Writer(styles, plain=True)
        for child in frame:
            w.block(child)
        texts = [t for _, t in w.blocks]
        if cls == "title" and title is None and texts:
            title = " ".join(t.lstrip("#- ") for t in texts)
            continue
        lines.extend(t.lstrip("# ") if t.startswith("#") else t for t in texts)
    return title, lines


def _notes(page, styles: _Styles) -> list[str]:
    notes = page.find(q("presentation", "notes"))
    if notes is None:
        return []
    out: list[str] = []
    for frame in notes.iter(_FRAME):
        if (frame.get(q("presentation", "class")) or "") != "notes":
            continue
        w = _Writer(styles, plain=True)
        for child in frame:
            w.block(child)
        out.extend(t.lstrip("- ") for _, t in w.blocks)
    return out


def extract_odp(path: Path) -> ExtractedDoc:
    content, styles, meta = _load(path, "odp")
    root = _body(content, "presentation")
    pages = root.findall(q("draw", "page")) if root is not None else []
    parts: list[str] = []
    page_map: list[tuple[int, int]] = []
    offset = 0
    for i, page in enumerate(pages, start=1):
        title, lines = _slide_lines(page, styles)
        notes = _notes(page, styles)
        block = [f"# Slide {i}" + (f": {title}" if title else "")] + lines
        if notes:
            block.append("Ghi chú của người thuyết trình: " + " ".join(notes))  # i18n-ignore: nội dung nguồn
        text = clean_text("\n".join(block))
        if parts:
            offset += len(PAGE_SEPARATOR)
        page_map.append((offset, i))
        parts.append(text)
        offset += len(text)
    text = PAGE_SEPARATOR.join(parts)
    if not has_meaningful_text(re.sub(r"(?m)^# Slide \d+$", "", text)):
        raise IngestError(tr("Không tìm thấy chữ trong file trình chiếu (trang chiếu có thể chỉ chứa ảnh). "
                             "Hãy xuất ra PDF rồi tải lên để AI đọc chữ trong ảnh."))
    return ExtractedDoc(text=text, title=_title(meta), page_map=page_map, page_count=len(pages))


__all__ = ["extract_odp", "extract_ods", "extract_odt"]
