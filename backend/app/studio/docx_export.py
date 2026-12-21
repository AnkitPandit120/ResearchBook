"""Xuất ghi chú ra Word (.docx) bằng python-docx (đã có sẵn trong bản cài - dùng để đọc nguồn .docx).

Bố cục: tiêu đề (Báo cáo / Bản trình bày: dòng "# ..." đầu bài; ghi chú khác: tiêu đề ghi chú), dòng thông tin (loại
ghi chú · notebook · cập nhật), thân bài từ Markdown (tiêu đề -> Heading 1..; gạch đầu dòng / đánh số nhiều cấp; bảng;
**đậm** / *nghiêng* / <u>gạch chân</u> / ~~gạch ngang~~ / `mã`; link bấm được; trích dẫn [n] giữ nguyên), mục "Nguồn trích dẫn" và dòng "Xuất từ
ResearchBook". Chữ khung theo ngôn ngữ của ghi chú (export_doc), khổ A4 (tiếng Anh: Letter), ngôn ngữ của tài liệu đặt
theo ghi chú để Word kiểm tra chính tả đúng tiếng; tiếng Trung dùng phông Microsoft YaHei cho chữ Hán.
"""

from __future__ import annotations

import io

from .export import LOCALES, export_doc
from .mdblocks import Block, inline_runs, parse_blocks, xml_safe

FONT = "Calibri"
CODE_FONT = "Consolas"
EA_FONT = "Microsoft YaHei"
INK = "26211F"
MUTED = "7A6F69"
ACCENT = "A85C42"        # đồng đậm (dễ đọc hơn #CA7A5E trên nền trắng)
ACCENT_LINE = "CA7A5E"   # màu đồng của ResearchBook (đường kẻ)
HEADER_FILL = "F4E9E3"


def _rfonts(rpr, latin: str, ea: str | None) -> None:
    from docx.oxml.ns import qn

    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.insert(0, fonts)
    # Bỏ phông theo theme (asciiTheme... được ưu tiên hơn tên phông); phông chữ Hán chỉ đổi khi có `ea`.
    drop = ["w:asciiTheme", "w:hAnsiTheme", "w:cstheme"] + (["w:eastAsiaTheme"] if ea else [])
    for attr in drop:
        fonts.attrib.pop(qn(attr), None)
    for attr in ("w:ascii", "w:hAnsi", "w:cs"):
        fonts.set(qn(attr), latin)
    if ea:
        fonts.set(qn("w:eastAsia"), ea)


def _setup(doc, lang: str) -> None:
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    locale = LOCALES.get(lang, "vi-VN")
    ea = EA_FONT if lang == "zh" else None
    defaults = doc.styles.element.find(qn("w:docDefaults"))
    rpr = defaults.find(f"{qn('w:rPrDefault')}/{qn('w:rPr')}") if defaults is not None else None
    if rpr is not None:
        lang_el = rpr.find(qn("w:lang"))
        if lang_el is None:
            lang_el = rpr.makeelement(qn("w:lang"), {})
            rpr.append(lang_el)
        lang_el.set(qn("w:val"), locale)
        lang_el.set(qn("w:eastAsia"), "zh-CN" if lang == "zh" else locale)
        _rfonts(rpr, FONT, ea)

    sec = doc.sections[0]
    if lang != "en":
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    for side in ("left_margin", "right_margin"):
        setattr(sec, side, Cm(2.3))
    sec.top_margin = sec.bottom_margin = Cm(2.2)

    normal = doc.styles["Normal"]
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor.from_string(INK)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15
    for name, size, color in (("Title", 24, INK), ("Heading 1", 16, ACCENT), ("Heading 2", 13, INK),
                              ("Heading 3", 12, INK), ("Heading 4", 11, INK)):
        st = doc.styles[name]
        st.font.size = Pt(size)
        st.font.color.rgb = RGBColor.from_string(color)
        st.font.bold = True
        st.font.italic = False
        _rfonts(st.element.get_or_add_rPr(), FONT, ea)
        st.paragraph_format.space_before = Pt(0 if name == "Title" else 14 if name == "Heading 1" else 10)
        st.paragraph_format.space_after = Pt(4 if name != "Title" else 2)
    for name in ("Heading 5", "Heading 6"):
        _rfonts(doc.styles[name].element.get_or_add_rPr(), FONT, ea)
    # Đường kẻ dưới tiêu đề (mẫu gốc màu xanh) -> màu đồng của ResearchBook.
    ppr = doc.styles["Title"].element.pPr
    for edge in (ppr.findall(f"{qn('w:pBdr')}/*") if ppr is not None else []):
        for attr in ("w:themeColor", "w:themeTint", "w:themeShade"):   # màu theme được ưu tiên hơn w:color
            edge.attrib.pop(qn(attr), None)
        edge.set(qn("w:color"), ACCENT_LINE)


def _add_runs(par, text: str, *, bold: bool = False, italic: bool = False, size=None, color: str | None = None) -> None:
    """Thêm chữ Markdown trong dòng (xuống dòng đơn -> ngắt dòng) vào đoạn văn."""
    from docx.shared import RGBColor

    for li, line in enumerate(text.split("\n")):
        if li:
            par.add_run().add_break()
        for r in inline_runs(line):
            parts = r.text.split("\n")
            for pi, piece in enumerate(parts):
                if pi:
                    par.add_run().add_break()
                if not piece:
                    continue
                if r.url and r.url.startswith(("http://", "https://", "mailto:")):
                    _hyperlink(par, piece, r.url, bold or r.bold, italic or r.italic, r.strike)
                    continue
                run = par.add_run(piece)
                run.bold = bold or r.bold or None
                run.italic = italic or r.italic or None
                run.underline = r.underline or None
                run.font.strike = r.strike or None
                if r.code:
                    run.font.name = CODE_FONT
                if size is not None:
                    run.font.size = size
                if color:
                    run.font.color.rgb = RGBColor.from_string(color)


def _hyperlink(par, text: str, url: str, bold: bool, italic: bool, strike: bool = False) -> None:
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    rid = par.part.relate_to(url, RT.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), rid)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), ACCENT)
    rpr.append(color)
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rpr.append(u)
    if bold:
        rpr.append(OxmlElement("w:b"))
    if italic:
        rpr.append(OxmlElement("w:i"))
    if strike:
        rpr.append(OxmlElement("w:strike"))
    run.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    t.set(qn("xml:space"), "preserve")
    run.append(t)
    link.append(run)
    par._p.append(link)


def _shade(cell, fill: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def _table(doc, rows: list[list[str]]) -> None:
    from docx.shared import Pt

    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    table.style = doc.styles["Table Grid"]
    # tblLook của python-docx có thuộc tính kiểu Word 2010 (firstRow...): bỏ đi, giữ w:val, để Word 2007 cũng đọc
    # đúng chuẩn.
    from docx.oxml.ns import qn

    look = table._tbl.tblPr.find(qn("w:tblLook"))
    if look is not None:
        for attr in ("firstRow", "lastRow", "firstColumn", "lastColumn", "noHBand", "noVBand"):
            look.attrib.pop(qn(f"w:{attr}"), None)
    for ri, row in enumerate(rows):
        for ci, value in enumerate(row):
            cell = table.cell(ri, ci)
            par = cell.paragraphs[0]
            par.paragraph_format.space_after = Pt(2)
            _add_runs(par, value, bold=ri == 0)
            if ri == 0:
                _shade(cell, HEADER_FILL)
    doc.add_paragraph()


def _list_item(doc, b: Block) -> None:
    from docx.shared import Cm

    if b.kind == "bullet":
        style = ("List Bullet", "List Bullet 2", "List Bullet 3")[min(b.level, 2)]
        par = doc.add_paragraph(style=doc.styles[style])
        _add_runs(par, b.text)
    else:
        # Số giữ nguyên như bài viết (đánh số tự động của Word nối tiếp giữa các danh sách khác nhau).
        par = doc.add_paragraph()
        fmt = par.paragraph_format
        fmt.left_indent = Cm(0.75 * (b.level + 1))
        fmt.first_line_indent = Cm(-0.6)
        _add_runs(par, f"{b.marker} {b.text}")
    par.paragraph_format.space_after = Cm(0.08)


def note_to_docx(note: dict, notebook_title: str | None = None, lang: str | None = None) -> bytes:
    """Ghi chú -> nội dung tệp .docx."""
    from docx import Document
    from docx.shared import Pt

    exp = export_doc(note, notebook_title, lang)
    doc = Document()
    _setup(doc, exp.lang)
    core = doc.core_properties
    core.title = xml_safe(exp.title)[:255]
    core.author = core.last_modified_by = "ResearchBook"
    core.language = LOCALES.get(exp.lang, "vi-VN")
    core.comments = ""

    title = doc.add_paragraph(style=doc.styles["Title"])
    _add_runs(title, exp.title.replace("\n", " "))
    meta = doc.add_paragraph()
    _add_runs(meta, exp.meta, italic=True, size=Pt(9.5), color=MUTED)

    blocks = parse_blocks(exp.body)
    top = min((b.level for b in blocks if b.kind == "heading"), default=1)
    for b in blocks:
        if b.kind == "heading":
            level = min(b.level - top + 1, 6)
            _add_runs(doc.add_paragraph(style=doc.styles[f"Heading {level}"]), b.text)
        elif b.kind == "para":
            _add_runs(doc.add_paragraph(), b.text)
        elif b.kind in ("bullet", "number"):
            _list_item(doc, b)
        elif b.kind == "table":
            _table(doc, b.rows)
        elif b.kind == "quote":
            _add_runs(doc.add_paragraph(style=doc.styles["Quote"]), b.text)
        elif b.kind == "code":
            par = doc.add_paragraph()
            for i, line in enumerate(xml_safe(b.text).split("\n")):
                if i:
                    par.add_run().add_break()
                run = par.add_run(line)
                run.font.name = CODE_FONT
                run.font.size = Pt(9.5)
        elif b.kind == "hr":
            doc.add_paragraph()

    if exp.sources:
        _add_runs(doc.add_paragraph(style=doc.styles["Heading 1"]), exp.sources_label)
        for n, src, page, quote in exp.sources:
            par = doc.add_paragraph()
            par.paragraph_format.space_after = Pt(4)
            run = par.add_run(f"[{n}] ")
            run.bold = True
            run = par.add_run(xml_safe(src))
            run.bold = True
            par.add_run(xml_safe(page))
            if quote:
                q = par.add_run(xml_safe(f" — “{quote}”"))
                q.font.size = Pt(9.5)
    end = doc.add_paragraph()
    end.paragraph_format.space_before = Pt(12)
    _add_runs(end, exp.footer, italic=True, size=Pt(9), color=MUTED)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
