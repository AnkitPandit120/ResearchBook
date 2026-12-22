"""Nguồn EPUB, HTML (.html / .htm) và OpenDocument (.odt / .ods / .odp): trích chữ giữ cấu trúc, tải lên qua API,
tệp hỏng / đổi đuôi / có mật khẩu / có DRM báo lỗi rõ, migration 032 nới CHECK của sources.type."""

from __future__ import annotations

import io
import sqlite3
import zipfile

import pytest
from conftest import wait_for_source

from app.db import connect, migrate
from app.ingest import FILE_TYPES, UNSUPPORTED_HINTS, IngestError, extract_file

# ------------------------------------------------------------------ dựng tệp mẫu

ODF_NS = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
    'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
    'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
    'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0" '
    'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
    'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/" '
    'xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0"'
)
MIME = {"odt": "application/vnd.oasis.opendocument.text", "ods": "application/vnd.oasis.opendocument.spreadsheet",
        "odp": "application/vnd.oasis.opendocument.presentation"}


def _odf(kind: str, body: str, auto_styles: str = "", styles: str = "", title: str | None = None,
         encrypted: bool = False) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), MIME[kind])
        manifest = ('<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
                    '<manifest:file-entry manifest:full-path="content.xml">'
                    + ('<manifest:encryption-data manifest:checksum-type="SHA1"/>' if encrypted else "")
                    + "</manifest:file-entry></manifest:manifest>")
        z.writestr("META-INF/manifest.xml", manifest)
        tag = {"odt": "text", "ods": "spreadsheet", "odp": "presentation"}[kind]
        content = (f'<office:document-content {ODF_NS}><office:automatic-styles>{auto_styles}'
                   f'</office:automatic-styles><office:body><office:{tag}>{body}</office:{tag}></office:body>'
                   f'</office:document-content>')
        z.writestr("content.xml", b"\x93\x00garbage" if encrypted else content.encode("utf-8"))
        z.writestr("styles.xml", f'<office:document-styles {ODF_NS}><office:styles>{styles}</office:styles>'
                                 f'</office:document-styles>')
        if title:
            z.writestr("meta.xml", f'<office:document-meta {ODF_NS}><office:meta><dc:title>{title}</dc:title>'
                                   f'</office:meta></office:document-meta>')
    return buf.getvalue()


def _odt() -> bytes:
    auto = ('<style:style style:name="T1" style:family="text"><style:text-properties fo:font-weight="bold"/>'
            '</style:style>'
            '<style:style style:name="T2" style:family="text" style:parent-style-name="Emphasis"/>'
            '<style:style style:name="P1" style:family="paragraph" style:parent-style-name="Title"/>')
    named = ('<style:style style:name="Emphasis" style:family="text"><style:text-properties fo:font-style="italic"/>'
             '</style:style><style:style style:name="Title" style:family="paragraph"/>')
    body = (
        '<text:sequence-decls><text:sequence-decl text:name="Table"/></text:sequence-decls>'
        '<text:tracked-changes><text:changed-region><text:deletion><text:p>CHỮ ĐÃ XOÁ</text:p></text:deletion>'
        '</text:changed-region></text:tracked-changes>'
        '<text:p text:style-name="P1">Lịch sử nhà Lý</text:p>'
        '<text:table-of-content><text:index-body><text:p>Chương 1 ..... 1</text:p></text:index-body>'
        '</text:table-of-content>'
        '<text:h text:outline-level="1">Chương 1. Dời đô</text:h>'
        '<text:p>Năm 1010 vua <text:span text:style-name="T1">Lý Thái Tổ</text:span> dời đô về'
        '<text:s text:c="3"/><text:span text:style-name="T2">Thăng Long</text:span>.'
        '<text:note text:note-class="footnote"><text:note-citation>1</text:note-citation><text:note-body>'
        '<text:p>Nay là Hà Nội.</text:p></text:note-body></text:note>'
        '<office:annotation><text:p>BÌNH LUẬN</text:p></office:annotation></text:p>'
        '<text:list><text:list-item><text:p>Chiếu dời đô</text:p></text:list-item>'
        '<text:list-item><text:p>Đổi tên thành Thăng Long<text:line-break/>năm 1010</text:p></text:list-item></text:list>'
        '<text:soft-page-break/>'
        '<text:h text:outline-level="2">1.1 Số liệu</text:h>'
        '<table:table table:name="B1"><table:table-column table:number-columns-repeated="2"/>'
        '<table:table-row><table:table-cell><text:p>Năm</text:p></table:table-cell>'
        '<table:table-cell><text:p>Sự kiện</text:p></table:table-cell></table:table-row>'
        '<table:table-row><table:table-cell><text:p>1010</text:p></table:table-cell>'
        '<table:table-cell><text:p>Dời đô</text:p></table:table-cell></table:table-row></table:table>'
        '<text:section text:name="S"><text:p>Đoạn trong mục.</text:p>'
        '<text:p><draw:frame><draw:text-box><text:p>Chữ trong khung</text:p></draw:text-box></draw:frame></text:p>'
        '</text:section>'
    )
    return _odf("odt", body, auto, named, title="Nhà Lý")


def _ods() -> bytes:
    auto = ('<style:style style:name="ta2" style:family="table"><style:table-properties table:display="false"/>'
            '</style:style>')
    body = (
        '<table:table table:name="Doanh thu">'
        '<table:table-row><table:table-cell office:value-type="string"><text:p>Tháng</text:p></table:table-cell>'
        '<table:table-cell office:value-type="string"><text:p>Doanh thu</text:p></table:table-cell>'
        '<table:table-cell table:number-columns-repeated="1020"/></table:table-row>'
        '<table:table-row><table:table-cell office:value-type="float" office:value="1"><text:p>1</text:p>'
        '</table:table-cell><table:table-cell/><table:table-cell><text:p>ghi chú</text:p></table:table-cell>'
        '</table:table-row>'
        '<table:table-row table:number-rows-repeated="1048570"><table:table-cell '
        'table:number-columns-repeated="1024"/></table:table-row></table:table>'
        '<table:table table:name="Ẩn" table:style-name="ta2"><table:table-row><table:table-cell>'
        '<text:p>BÍ MẬT</text:p></table:table-cell></table:table-row></table:table>'
    )
    return _odf("ods", body, auto)


def _odp() -> bytes:
    def page(name, title, items, notes):
        lis = "".join(f"<text:list-item><text:p>{i}</text:p></text:list-item>" for i in items)
        return (f'<draw:page draw:name="{name}">'
                f'<draw:frame presentation:class="title"><draw:text-box><text:p>{title}</text:p></draw:text-box>'
                f'</draw:frame><draw:frame presentation:class="outline"><draw:text-box><text:list>{lis}</text:list>'
                f'</draw:text-box></draw:frame>'
                f'<draw:frame presentation:class="page-number"><draw:text-box><text:p>99</text:p></draw:text-box>'
                f'</draw:frame>'
                f'<presentation:notes><draw:page-thumbnail/><draw:frame presentation:class="notes"><draw:text-box>'
                f'<text:p>{notes}</text:p></draw:text-box></draw:frame></presentation:notes></draw:page>')

    return _odf("odp", page("p1", "Nhà Lý", ["Dời đô về Thăng Long năm 1010"], "Nhấn mạnh năm 1010")
                + page("p2", "Nhà Trần", ["Ba lần thắng quân Nguyên Mông"], "Kể chuyện Bạch Đằng"))


def _epub(drm: bool = False, chapters: list[tuple[str, str]] | None = None) -> bytes:
    chapters = chapters or [
        ("c1.xhtml", '<h1>Chương 1. Dời đô</h1><p>Năm 1010 vua <b>Lý Thái Tổ</b> dời đô về Thăng Long.</p>'
                     '<span epub:type="pagebreak" title="12">12</span><p>Chiếu dời đô&nbsp;viết bằng chữ Hán.</p>'),
        ("Text/c%202.xhtml", '<h2>Chương 2. Đánh Tống</h2><ul><li>Lý Thường Kiệt</li><li>Sông Như Nguyệt</li></ul>'),
    ]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")
        z.writestr("META-INF/container.xml",
                   '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles>'
                   '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
                   '</rootfiles></container>')
        items = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                 '<item id="css" href="style.css" media-type="text/css"/>']
        spine = ['<itemref idref="nav"/>']
        for i, (href, _) in enumerate(chapters):
            items.append(f'<item id="c{i}" href="{href}" media-type="application/xhtml+xml"/>')
            spine.append(f'<itemref idref="c{i}"/>')
        z.writestr("OEBPS/content.opf",
                   '<package xmlns="http://www.idpf.org/2007/opf" version="3.0"><metadata '
                   'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Đại Việt sử lược</dc:title></metadata>'
                   f'<manifest>{"".join(items)}</manifest><spine>{"".join(spine)}</spine></package>')
        z.writestr("OEBPS/nav.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml" '
                                      'xmlns:epub="http://www.idpf.org/2007/ops"><body><nav epub:type="toc"><ol>'
                                      '<li>MỤC LỤC CHƯƠNG 1</li></ol></nav></body></html>')
        for href, html in chapters:
            from urllib.parse import unquote

            z.writestr(f"OEBPS/{unquote(href)}",
                       '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml" '
                       'xmlns:epub="http://www.idpf.org/2007/ops"><head><title>x</title>'
                       f'<style>p {{color: red}}</style></head><body>{html}</body></html>')
        if drm:
            z.writestr("META-INF/encryption.xml",
                       '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
                       'xmlns:enc="http://www.w3.org/2001/04/xmlenc#"><enc:EncryptedData>'
                       '<enc:EncryptionMethod Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/>'
                       '<enc:CipherData><enc:CipherReference URI="OEBPS/c1.xhtml"/></enc:CipherData>'
                       '</enc:EncryptedData></encryption>')
        else:   # phông chữ bị "làm rối" (không phải DRM): vẫn đọc được
            z.writestr("META-INF/encryption.xml",
                       '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
                       'xmlns:enc="http://www.w3.org/2001/04/xmlenc#"><enc:EncryptedData>'
                       '<enc:EncryptionMethod Algorithm="http://www.idpf.org/2008/embedding"/>'
                       '<enc:CipherData><enc:CipherReference URI="OEBPS/font.otf"/></enc:CipherData>'
                       '</enc:EncryptedData></encryption>')
    return buf.getvalue()


def _write(tmp_path, name: str, data: bytes):
    p = tmp_path / name
    p.write_bytes(data)
    return p

# ------------------------------------------------------------------ trích chữ


def test_file_types_registered():
    for ext, kind in {".epub": "epub", ".html": "html", ".htm": "html", ".odt": "odt", ".ods": "ods",
                      ".odp": "odp"}.items():
        assert FILE_TYPES[ext] == kind
    assert ".odt" not in UNSUPPORTED_HINTS


def test_odt_structure_formatting_notes_pages(tmp_path):
    doc = extract_file(_write(tmp_path, "a.odt", _odt()), "odt")
    text = doc.text
    assert doc.title == "Nhà Lý"
    assert text.startswith("# Lịch sử nhà Lý\n\n# Chương 1. Dời đô")       # kiểu "Title" + text:h
    assert "Năm 1010 vua **Lý Thái Tổ** dời đô về *Thăng Long*." in text      # kiểu chữ tự động + kế thừa
    assert "[1] Nay là Hà Nội." in text                                       # chú thích cuối trang sau đoạn
    assert "- Chiếu dời đô" in text and "- Đổi tên thành Thăng Long\nnăm 1010" in text
    assert "## 1.1 Số liệu" in text and "| Năm | Sự kiện |\n| 1010 | Dời đô |" in text
    assert "Đoạn trong mục." in text and "Chữ trong khung" in text
    for hidden in ("CHỮ ĐÃ XOÁ", "BÌNH LUẬN", "....."):                     # đã xoá, bình luận, mục lục tự sinh
        assert hidden not in text
    # Ngắt trang mềm: trang 1 tới danh sách, trang 2 từ "1.1 Số liệu".
    assert doc.page_count == 2
    assert [p for _, p in doc.page_map] == [1, 2]
    assert text[doc.page_map[1][0]:].startswith("## 1.1 Số liệu")


def test_odt_without_page_breaks_has_no_pages(tmp_path):
    doc = extract_file(_write(tmp_path, "b.odt", _odf("odt", "<text:p>" + "Một đoạn văn bản dài. " * 5 + "</text:p>")),
                       "odt")
    assert doc.page_map is None and doc.page_count is None and doc.title is None


def test_ods_sheets_repeats_hidden(tmp_path):
    doc = extract_file(_write(tmp_path, "c.ods", _ods()), "ods")
    assert doc.text == "# Doanh thu\n| Tháng | Doanh thu |\n| 1 | | ghi chú |"   # ô lặp trống không nhân lên
    assert doc.meta["truncated"] is False


def test_odp_slides_titles_notes(tmp_path):
    doc = extract_file(_write(tmp_path, "d.odp", _odp()), "odp")
    assert doc.page_count == 2 and [p for _, p in doc.page_map] == [1, 2]
    assert doc.text.startswith("# Slide 1: Nhà Lý\n- Dời đô về Thăng Long năm 1010\n"
                               "Ghi chú của người thuyết trình: Nhấn mạnh năm 1010")
    assert doc.text[doc.page_map[1][0]:].startswith("# Slide 2: Nhà Trần")
    assert "99" not in doc.text                                               # số trang của khung chân trang


def test_epub_spine_order_skips_nav_and_pagebreaks(tmp_path):
    doc = extract_file(_write(tmp_path, "e.epub", _epub()), "epub")
    assert doc.title == "Đại Việt sử lược"
    assert doc.text == ("# Chương 1. Dời đô\n\nNăm 1010 vua **Lý Thái Tổ** dời đô về Thăng Long.\n\n"
                        "Chiếu dời đô viết bằng chữ Hán.\n\n## Chương 2. Đánh Tống\n\n- Lý Thường Kiệt\n\n"
                        "- Sông Như Nguyệt")
    assert doc.page_map is None


def test_html_file_encoding_main_and_chrome(tmp_path):
    page = ('<html><head><meta charset="windows-1252"><title>Café</title></head><body><header>Site menu</header>'
            '<nav>Home | About</nav><main><h1>Café prices</h1><p>Prices rose by <em>5%</em> this month in every '
            'café of the city, the report says.</p><table><tr><td>A</td><td>B</td></tr></table></main>'
            '<div><h3>Related</h3><p>Other</p></div><footer>(c) 2026</footer><script>var x = 1;</script>'
            '</body></html>')
    doc = extract_file(_write(tmp_path, "f.html", page.encode("cp1252")), "html")
    assert doc.title == "Café"
    assert doc.text == ("# Café prices\n\nPrices rose by *5%* this month in every café of the city, the report "
                        "says.\n\n| A | B |")
    # Tài liệu xuất ra HTML (không có <main>): đọc trọn, UTF-8 không khai báo, giữ bảng / danh sách.
    note = ("<h2>Ghi chú</h2><p>Dòng một<br>Dòng hai</p><ol><li>Ý <strong>một</strong></li><li>Ý hai</li></ol>"
            "<p style='display:none'>ẩn</p>")
    doc = extract_file(_write(tmp_path, "g.htm", note.encode("utf-8")), "html")
    assert doc.text == "## Ghi chú\n\nDòng một\nDòng hai\n\n- Ý **một**\n\n- Ý hai"
    # Văn bản thuần đặt đuôi .html vẫn đọc được.
    assert extract_file(_write(tmp_path, "h.html", "Chỉ là chữ thường thôi.".encode()), "html").text == \
        "Chỉ là chữ thường thôi."


def test_line_breaks_do_not_glue_words_in_html_epub_and_pptx(tmp_path):
    html = (
        "<html><body>"
        "<h1>Chapter 1<br>The Beginning</h1>"
        "<h2><b>Re</b>search</h2>"
        "<table>"
        "<tr><td><p>Mức phạt</p><p>Từ 1 triệu</p></td><td>Mức phạt<br>Từ 1 triệu</td></tr>"
        "<tr><td><b>Re</b>search</td><td><div>Dòng 1</div><div>Dòng 2</div></td></tr>"
        "<tr><td>Năng lượng</td><td><math><mi>E</mi><mo>=</mo><mi>m</mi></math></td></tr>"
        "</table>"
        "</body></html>"
    )
    doc = extract_file(_write(tmp_path, "breaks.html", html.encode("utf-8")), "html")
    assert "# Chapter 1 The Beginning" in doc.text
    assert "## Research" in doc.text
    assert "| Mức phạt Từ 1 triệu | Mức phạt Từ 1 triệu |" in doc.text
    assert "| Research | Dòng 1 Dòng 2 |" in doc.text
    assert "| Năng lượng | E=m |" in doc.text

    epub = _epub(chapters=[(
        "c1.xhtml",
        (
            "<h1>Chapter 1<br/>The Beginning</h1>"
            "<h2><b>Re</b>search</h2>"
            "<table><tr><td><p>Mức phạt</p><p>Từ 1 triệu</p></td></tr></table>"
        ),
    )])
    epub_doc = extract_file(_write(tmp_path, "breaks.epub", epub), "epub")
    assert "# Chapter 1 The Beginning" in epub_doc.text
    assert "## Research" in epub_doc.text
    assert "| Mức phạt Từ 1 triệu |" in epub_doc.text

    slide = (
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        "<p:cSld><p:spTree>"
        '<p:sp><p:nvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr><p:txBody>'
        "<a:p><a:r><a:t>Chapter 1</a:t></a:r><a:br/><a:r><a:t>The Beginning</a:t></a:r></a:p>"
        "</p:txBody></p:sp>"
        '<p:sp><p:nvSpPr><p:nvPr><p:ph type="body"/></p:nvPr></p:nvSpPr><p:txBody>'
        "<a:p><a:r><a:t>Re</a:t></a:r><a:r><a:t>search</a:t></a:r></a:p>"
        "</p:txBody></p:sp>"
        "<p:graphicFrame><a:graphic><a:graphicData><a:tbl><a:tr>"
        "<a:tc><a:txBody><a:p><a:r><a:t>Mức phạt</a:t></a:r></a:p>"
        "<a:p><a:r><a:t>Từ 1 triệu</a:t></a:r></a:p></a:txBody></a:tc>"
        "<a:tc><a:txBody><a:p><a:r><a:t>Re</a:t></a:r><a:r><a:t>search</a:t></a:r>"
        "<a:br/><a:r><a:t>Book</a:t></a:r></a:p></a:txBody></a:tc>"
        "</a:tr></a:tbl></a:graphicData></a:graphic></p:graphicFrame>"
        "</p:spTree></p:cSld></p:sld>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "ppt/presentation.xml",
            '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst></p:presentation>',
        )
        z.writestr(
            "ppt/_rels/presentation.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="slides/slide1.xml"/></Relationships>',
        )
        z.writestr("ppt/slides/slide1.xml", slide.encode("utf-8"))
    pptx_doc = extract_file(_write(tmp_path, "breaks.pptx", buf.getvalue()), "pptx")
    assert "# Slide 1: Chapter 1 The Beginning" in pptx_doc.text
    assert "- Research" in pptx_doc.text
    assert "| Mức phạt Từ 1 triệu | Research Book |" in pptx_doc.text


@pytest.mark.parametrize("name,kind,data,msg", [
    ("x.odt", "odt", _odf("odt", "<text:p>x</text:p>", encrypted=True), "mật khẩu"),
    ("x.odt", "odt", _odf("ods", "<table:table/>"), "OpenDocument (.odt)"),          # .ods đổi đuôi thành .odt
    ("x.odt", "odt", b"PK\x03\x04garbage", "OpenDocument (.odt)"),
    ("x.ods", "ods", _odf("ods", '<table:table table:name="S"/>'), "không có nội dung chữ"),
    ("x.odp", "odp", _odf("odp", '<draw:page draw:name="a"/>'), "trình chiếu"),
    ("x.epub", "epub", _epub(drm=True), "DRM"),
    ("x.epub", "epub", _epub(chapters=[("c.xhtml", '<img src="a.png"/>')]), "chỉ gồm ảnh"),
    ("x.epub", "epub", b"PK\x03\x04garbage", "EPUB"),
    ("x.html", "html", b"\x00\x01\x02<html>", "HTML"),
    ("x.html", "html", b"<html><body><script>x</script></body></html>", "không có nội dung chữ"),
])
def test_bad_files_give_clear_errors(tmp_path, name, kind, data, msg):
    with pytest.raises(IngestError) as exc:
        extract_file(_write(tmp_path, name, data), kind)
    assert msg in exc.value.message


def test_odf_xxe_is_not_resolved(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET", encoding="utf-8")
    body = f'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///{secret.as_posix()}">]>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", MIME["odt"])
        z.writestr("content.xml", body + f'<office:document-content {ODF_NS}><office:body><office:text>'
                                         '<text:p>Xin chào &e; các bạn, đây là một đoạn văn.</text:p>'
                                         '</office:text></office:body></office:document-content>')
    try:
        doc = extract_file(_write(tmp_path, "xxe.odt", buf.getvalue()), "odt")
    except IngestError:
        return
    assert "TOP SECRET" not in doc.text

# ------------------------------------------------------------------ qua API


def test_upload_new_formats(client):
    nid = client.post("/api/notebooks", json={"title": "Định dạng mới"}).json()["id"]
    html = "<html><body><h1>Trang lưu</h1><p>Nội dung trang web đã lưu về máy.</p></body></html>".encode()
    created = []
    for files in ([("files", ("sach.epub", _epub(), "application/epub+zip")),
                   ("files", ("trang.html", html, "text/html")),
                   ("files", ("van-ban.odt", _odt(), MIME["odt"]))],
                  [("files", ("bang.ods", _ods(), MIME["ods"])),
                   ("files", ("trinh-chieu.odp", _odp(), MIME["odp"]))]):
        r = client.post(f"/api/notebooks/{nid}/sources/upload", files=files)
        assert r.status_code == 201, r.text
        created += r.json()["created"]
    got = {s["original_name"]: wait_for_source(client, s["id"]) for s in created}
    assert {k: (v["status"], v["type"]) for k, v in got.items()} == {
        "sach.epub": ("ready", "epub"), "trang.html": ("ready", "html"), "van-ban.odt": ("ready", "odt"),
        "bang.ods": ("ready", "ods"), "trinh-chieu.odp": ("ready", "odp")}
    assert got["van-ban.odt"]["page_count"] == 2 and got["trinh-chieu.odp"]["page_count"] == 2
    content = client.get(f"/api/sources/{got['van-ban.odt']['id']}/content").json()
    assert [p["page"] for p in content["pages"]] == [1, 2]
    # Tìm được nội dung vừa thêm.
    text = client.get(f"/api/sources/{got['sach.epub']['id']}/content").json()["text"]
    assert "Lý Thường Kiệt" in text
    # Đổi đuôi: tệp không phải ZIP mà đặt tên .epub / .odp bị từ chối ngay lúc tải lên.
    r = client.post(f"/api/notebooks/{nid}/sources/upload", files=[("files", ("gia.epub", b"not zip", "x/y"))])
    assert r.status_code == 400 and "EPUB" in r.json()["detail"]
    r = client.post(f"/api/notebooks/{nid}/sources/upload", files=[("files", ("gia.odp", b"%PDF-1.4", "x/y"))])
    assert r.status_code == 400 and "OpenDocument (.odp)" in r.json()["detail"]
    client.delete(f"/api/notebooks/{nid}")

# ------------------------------------------------------------------ migration


def test_migration_032_keeps_sources_and_allows_new_types(tmp_path):
    db = tmp_path / "v31.db"
    assert migrate(db, target=31) == 31
    c = connect(db)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb', 'N', 't', 't')")
        c.execute("INSERT INTO sources (id, notebook_id, type, title, status, enabled, created_at, updated_at,"
                  " ocr_model, lang_note, doc_lang, page_count) VALUES ('s1', 'nb', 'pdf', 'A', 'ready', 0, 't1', 't2',"
                  " 'gemini', 'tiếng Nhật', 'vi', 7)")
        c.execute("INSERT INTO source_contents (source_id, text) VALUES ('s1', 'Ngô Quyền')")
        c.execute("INSERT INTO chunks (source_id, notebook_id, position, content, search_text, char_start, char_end)"
                  " VALUES ('s1', 'nb', 0, 'Ngô Quyền', 'ngo quyen', 0, 9)")
        try:
            c.execute("INSERT INTO sources (id, notebook_id, type, title, created_at, updated_at)"
                      " VALUES ('s2', 'nb', 'epub', 'B', 't', 't')")
            raise AssertionError("trước 032 CHECK phải chặn 'epub'")
        except sqlite3.IntegrityError:
            pass
    cols = [r[1] for r in c.execute("PRAGMA table_info(sources)")]
    c.close()

    assert migrate(db) >= 32
    c = connect(db)
    try:
        assert [r[1] for r in c.execute("PRAGMA table_info(sources)")] == cols
        row = c.execute("SELECT type, status, enabled, ocr_model, lang_note, doc_lang, page_count, created_at,"
                        " updated_at FROM sources").fetchone()
        assert tuple(row) == ("pdf", "ready", 0, "gemini", "tiếng Nhật", "vi", 7, "t1", "t2")
        assert c.execute("SELECT COUNT(*) FROM chunks_fts WHERE chunks_fts MATCH 'quyen'").fetchone()[0] == 1
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        with c:
            for i, kind in enumerate(("epub", "html", "odt", "ods", "odp")):
                c.execute("INSERT INTO sources (id, notebook_id, type, title, created_at, updated_at)"
                          " VALUES (?, 'nb', ?, 'x', 't', 't')", (f"n{i}", kind))
        try:
            with c:
                c.execute("INSERT INTO sources (id, notebook_id, type, title, created_at, updated_at)"
                          " VALUES ('bad', 'nb', 'doc', 'x', 't', 't')")
            raise AssertionError("CHECK phải chặn loại lạ")
        except sqlite3.IntegrityError:
            pass
        with c:
            c.execute("DELETE FROM notebooks WHERE id = 'nb'")
        assert c.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == 0   # xoá dây chuyền vẫn hoạt động
    finally:
        c.close()
