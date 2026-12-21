"""Bản trình bày (ghi chú Studio kind="presentation") -> tệp PowerPoint .pptx, viết thẳng Office Open XML.

Không dùng python-pptx (kéo theo Pillow, XlsxWriter... - bản cài cơ bản phải nhỏ): chỉ zipfile + chuỗi XML. Tệp mở
được trong PowerPoint, LibreOffice Impress, Google Slides, Keynote mà không bị báo "sửa chữa": có đủ
[Content_Types].xml, _rels, docProps (core / app), presentation.xml (sldSz 12192000 x 6858000 = 16:9), presProps,
viewProps, tableStyles, slide master + 2 layout + theme, notes master + theme riêng khi có ghi chú người trình bày.

Định dạng Markdown của bản trình bày (AI viết theo studio/prompts.py: presentation_instructions; giao diện xem trước
cùng định dạng):

    # Tiêu đề bản trình bày             dòng "#" đầu tiên (thiếu -> dùng tiêu đề ghi chú)
    > lời mở đầu                        "> " trước trang đầu tiên -> ghi chú của trang bìa
    ## Tiêu đề trang chiếu              mỗi dòng "##" (hoặc "#" thứ hai trở đi) mở một trang chiếu nội dung
    - Ý ngắn [1]                        gạch đầu dòng "- " / "* " / "+ " / "• " (thụt lề = cấp 2)
    1. Ý có số                          giữ nguyên số, không có dấu chấm đầu dòng
    ### Mục nhỏ / dòng chữ thường       chữ đậm / đoạn chữ không có dấu đầu dòng
    > Lời thuyết trình                  -> ghi chú người trình bày (notes) của trang đó

**đậm**, *nghiêng*, `mã` giữ định dạng. Trích dẫn [n] bị bỏ khỏi chữ trên trang chiếu, gom vào trang cuối "Nguồn trích
dẫn" (theo ngôn ngữ của ghi chú): mỗi nguồn một dòng "Tên nguồn, tr. 3, 5", theo thứ tự xuất hiện; ghi chú người trình
bày của mỗi trang có thêm dòng nguồn của riêng trang đó. Không có trang nội dung nào -> DeckError.

Thiết kế: 16:9, nền trung tính ấm, điểm nhấn màu đồng #CA7A5E của ResearchBook, phông Arial (có trên mọi máy; chữ Hán:
Microsoft YaHei qua phông "ea" + bảng phông theo chữ viết của theme). Trang bìa nền tối: tiêu đề lớn, vạch đồng, tên
notebook + ngày. Trang nội dung: tiêu đề + vạch đồng ngắn + các ý; cỡ chữ tự giảm (24 -> 14 pt) theo số ý / độ dài ước
lượng, không vừa nữa thì tách sang trang tiếp cùng tiêu đề; tiêu đề quá dài cũng tự giảm cỡ / cắt "…".
"""

from __future__ import annotations

# i18n-ignore-file: nội dung tệp PowerPoint xuất ra (như nội dung ghi chú) và tên phần trong gói Office - không phải chữ
# giao diện. Thông báo lỗi cho người dùng do routers/notes.py dịch.

import io
import math
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from .export import CHROME, LANGS, LOCALES, PAGES, export_lang
from .mdblocks import Run, inline_runs, xml_safe

EMU = 914400                    # 1 inch
SLIDE_W, SLIDE_H = 12192000, 6858000
MARGIN_X = int(0.75 * EMU)
CONTENT_W = SLIDE_W - 2 * MARGIN_X

INK = "26211F"           # chữ chính
BODY = "3A3330"          # chữ nội dung
MUTED = "8A7F78"         # chữ phụ (số trang, chân trang)
ACCENT = "CA7A5E"        # màu đồng của ResearchBook
PAPER = "FBF8F5"         # nền trang nội dung
DARK = "26211F"          # nền trang bìa
ON_DARK = "FFFFFF"
ON_DARK_SOFT = "E8D6CC"
FONT = "Arial"
EA_FONT = "Microsoft YaHei"

TITLE_BOX = (MARGIN_X, int(0.45 * EMU), CONTENT_W, int(1.15 * EMU))
RULE_BOX = (MARGIN_X, int(1.68 * EMU), int(0.8 * EMU), int(0.06 * EMU))
BODY_BOX = (MARGIN_X, int(2.05 * EMU), CONTENT_W, int(4.1 * EMU))
FOOT_Y = SLIDE_H - int(0.62 * EMU)
FOOT_H = int(0.36 * EMU)
COVER_TITLE = (int(1.1 * EMU), int(1.35 * EMU), int(10.6 * EMU), int(2.75 * EMU))
COVER_RULE = (int(1.1 * EMU), int(4.32 * EMU), int(1.0 * EMU), int(0.07 * EMU))
COVER_SUB = (int(1.1 * EMU), int(4.6 * EMU), int(10.6 * EMU), int(1.3 * EMU))

BODY_SIZES = (24, 22, 20, 18, 16, 14)
SOURCE_SIZES = (18, 16, 14, 12)
TITLE_SIZES = (32, 28, 24, 20)
COVER_SIZES = (44, 40, 36, 32, 28)
BULLET_INDENT_PT = 27            # 342900 EMU
LEVEL_INDENT_PT = 27
MAX_TITLE_CHARS = 160

NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CT = "application/vnd.openxmlformats-officedocument.presentationml"

MONTHS_EN = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December")


class DeckError(ValueError):
    """Ghi chú không có trang chiếu nào để xuất."""


# ------------------------------------------------------------------ đọc Markdown của bản trình bày

@dataclass
class Item:
    text: str                    # Markdown trong dòng (đã bỏ [n])
    level: int = 0
    bullet: bool = True
    bold: bool = False


@dataclass
class Slide:
    title: str
    items: list[Item] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    cited: list[int] = field(default_factory=list)


@dataclass
class Deck:
    title: str
    slides: list[Slide]
    cover_notes: list[str] = field(default_factory=list)


_CITE = re.compile(r"\s*\[(\s*\d{1,3}(?:\s*(?:[,;]|[-–])\s*\d{1,3})*\s*)\](?!\()")
_PART = re.compile(r"(\d{1,3})\s*[-–]\s*(\d{1,3})|(\d{1,3})")
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_BULLET = re.compile(r"^(\s*)[-*+•]\s+(.*)$")
_NUMBER = re.compile(r"^(\s*)(\d{1,3}[.)])\s+(.*)$")
_QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
_HR = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_FENCE = re.compile(r"^\s{0,3}(```|~~~)")


def take_citations(text: str, valid: set[int]) -> tuple[str, list[int]]:
    """Bỏ các cụm [n] là trích dẫn (mọi số đều là nguồn có thật) khỏi chữ -> (chữ sạch, các số theo thứ tự).
    Cụm không phải trích dẫn ("[18, 60]" khi không có nguồn 60) giữ nguyên."""
    found: list[int] = []

    def repl(m: re.Match) -> str:
        nums: list[int] = []
        for part in _PART.finditer(m.group(1)):
            if part.group(3):
                nums.append(int(part.group(3)))
            else:
                a, b = int(part.group(1)), int(part.group(2))
                nums += list(range(a, b + 1)) if 0 < b - a <= 20 else [a, b]
        if not nums or not all(n in valid for n in nums):
            return m.group(0)
        found.extend(nums)
        return ""

    # Cụm [n] bị bỏ cùng khoảng trắng ngay trước nó: "ý [1]." -> "ý."; khoảng trắng kiểu Pháp ("texte :") giữ nguyên.
    return " ".join(_CITE.sub(repl, text).split()), found


def parse_deck(md: str, valid: set[int], fallback_title: str = "") -> Deck:
    title: str | None = None
    slides: list[Slide] = []
    cover_notes: list[str] = []
    loose: list[Item] = []          # chữ trước trang đầu tiên (chỉ dùng khi không có "##" nào)
    in_fence = False
    stack: list[int] = []

    def target_items() -> list[Item]:
        return slides[-1].items if slides else loose

    for raw in (md or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if _FENCE.match(raw):
            in_fence = not in_fence      # bỏ lớp ``` bọc ngoài (nếu có); chữ bên trong vẫn đọc như thường
            continue
        line = raw.rstrip()
        if not line.strip() or _HR.match(line):
            stack = []
            continue
        m = _HEADING.match(line)
        if m:
            stack = []
            text, nums = take_citations(m.group(2), valid)
            level = len(m.group(1))
            if level == 1 and title is None and not slides:
                title = text
            elif level <= 2:
                slides.append(Slide(text, cited=list(nums)))
            else:
                target_items().append(Item(text, bullet=False, bold=True))
                if slides:
                    slides[-1].cited += nums
            continue
        m = _QUOTE.match(line)
        if m:
            text, nums = take_citations(m.group(1), valid)
            if text:
                (slides[-1].notes if slides else cover_notes).append(text)
            if slides:
                slides[-1].cited += nums
            continue
        m = _BULLET.match(line)
        n = None if m else _NUMBER.match(line)
        if m or n:
            indent = len((m or n).group(1).replace("\t", "    "))
            while stack and stack[-1] > indent:
                stack.pop()
            if not stack or stack[-1] < indent:
                stack.append(indent)
            level = min(len(stack) - 1, 2)
            body = m.group(2) if m else f"{n.group(2)} {n.group(3)}"
            text, nums = take_citations(body, valid)
            if text:
                target_items().append(Item(text, level=level, bullet=m is not None))
            if slides:
                slides[-1].cited += nums
            continue
        stack = []
        text, nums = take_citations(line.strip(), valid)
        if text:
            target_items().append(Item(text, bullet=False))
        if slides:
            slides[-1].cited += nums
    deck_title = title or fallback_title
    if not slides and loose:
        slides = [Slide(deck_title, loose)]
    if not slides:
        raise DeckError("empty deck")
    return Deck(title=deck_title, slides=slides, cover_notes=cover_notes)


# ------------------------------------------------------------------ ước lượng chữ có vừa khung không

def _char_em(ch: str) -> float:
    if unicodedata.east_asian_width(ch) in "WF":
        return 1.0
    if unicodedata.combining(ch):
        return 0.0
    if ch == " ":
        return 0.28
    if ch.isupper() or ch in "mwMW@%":
        return 0.68
    if ch in "ilIjtf.,;:!'|()[]":
        return 0.3
    return 0.55


def _tokens(text: str) -> list[str]:
    """Chia chữ thành các đơn vị xuống dòng: từ (kèm dấu cách sau) hoặc từng chữ Hán."""
    out: list[str] = []
    buf = ""
    for ch in text:
        if unicodedata.east_asian_width(ch) in "WF":
            if buf:
                out.append(buf)
                buf = ""
            out.append(ch)
        elif ch == " ":
            out.append(buf + " ")
            buf = ""
        else:
            buf += ch
    if buf:
        out.append(buf)
    return out


def count_lines(text: str, size_pt: float, width_pt: float, bold: bool = False) -> int:
    """Số dòng chữ chiếm khi xuống dòng theo từ trong khung rộng width_pt (ước lượng, hơi dư cho an toàn)."""
    scale = size_pt * (1.06 if bold else 1.0)
    lines, used = 1, 0.0
    for tok in _tokens(text):
        w = sum(_char_em(c) for c in tok) * scale
        if used and used + w - (0.28 * scale if tok.endswith(" ") else 0) > width_pt:
            lines += 1
            used = 0.0
        while w > width_pt:                      # một "từ" dài hơn cả dòng (link...)
            lines += 1
            w -= width_pt
        used += w
    return lines


def _plain(md: str) -> str:
    return "".join(r.text for r in inline_runs(md))


def _items_height(items: list[Item], size: float, width_pt: float) -> float:
    total = 0.0
    for i, it in enumerate(items):
        indent = (BULLET_INDENT_PT if it.bullet else 0) + LEVEL_INDENT_PT * it.level
        sz = size * (0.9 if it.level else 1.0)
        total += count_lines(_plain(it.text), sz, width_pt - indent, it.bold) * sz * 1.2
        if i:
            total += size * 0.45
    return total


def fit_size(items: list[Item], sizes: tuple[int, ...], box: tuple[int, int, int, int]) -> int | None:
    """Cỡ chữ lớn nhất để các ý vừa khung; không cỡ nào vừa -> None."""
    width_pt, height_pt = box[2] / 12700, box[3] / 12700
    for size in sizes:
        if _items_height(items, size, width_pt) <= height_pt:
            return size
    return None


def _split(items: list[Item], sizes: tuple[int, ...], box) -> list[tuple[list[Item], int]]:
    """Chia các ý thành các phần vừa khung (mỗi phần một trang chiếu, cùng tiêu đề)."""
    size = fit_size(items, sizes, box)
    if size is not None or len(items) <= 1:
        return [(items, size or sizes[-1])]
    half = math.ceil(len(items) / 2)
    return _split(items[:half], sizes, box) + _split(items[half:], sizes, box)


def _fit_title(text: str, sizes: tuple[int, ...], width_emu: int, height_emu: int, max_lines: int) -> tuple[str, int]:
    """(tiêu đề, cỡ chữ) vừa khung: giảm cỡ, vẫn không vừa thì cắt bớt + "…"."""
    text = " ".join(text.split())
    if len(text) > MAX_TITLE_CHARS:
        text = text[:MAX_TITLE_CHARS].rsplit(" ", 1)[0] + "…"
    width_pt, height_pt = width_emu / 12700, height_emu / 12700
    for size in sizes:
        lines = count_lines(text, size, width_pt, bold=True)
        if lines <= max_lines and lines * size * 1.0 <= height_pt:
            return text, size
    size = sizes[-1]
    while len(text) > 10 and count_lines(text, size, width_pt, bold=True) > max_lines:
        text = text[:int(len(text) * 0.9)].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"
    return text, size


# ------------------------------------------------------------------ XML

def _x(text: str) -> str:
    return escape(xml_safe(text))


class _Lang:
    def __init__(self, lang: str):
        self.code = LOCALES.get(lang, "vi-VN")

    def rpr(self, size: float | None = None, color: str | None = None, bold: bool = False, italic: bool = False,
            code: bool = False, tag: str = "a:rPr") -> str:
        attrs = f' lang="{self.code}" altLang="en-US"'
        if size:
            attrs += f' sz="{int(round(size * 100))}"'
        if bold:
            attrs += ' b="1"'
        if italic:
            attrs += ' i="1"'
        attrs += ' dirty="0"'
        fill = f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>' if color else ""
        latin = "Consolas" if code else FONT
        return (f'<{tag}{attrs}>{fill}<a:latin typeface="{latin}"/><a:ea typeface="{EA_FONT}"/>'
                f'<a:cs typeface="{FONT}"/></{tag}>')


def _runs_xml(runs: list[Run], lg: _Lang, size: float, color: str, bold: bool = False) -> str:
    out = []
    for r in runs:
        if not r.text:
            continue
        for i, piece in enumerate(r.text.split("\n")):
            if i:
                out.append(f'<a:br>{lg.rpr(size, color)}</a:br>')
            if piece:
                out.append(f'<a:r>{lg.rpr(size, color, bold or r.bold, r.italic, r.code)}<a:t>{_x(piece)}</a:t></a:r>')
    return "".join(out)


def _para(text_xml: str, lg: _Lang, size: float, color: str, *, ppr: str = "<a:pPr/>", end_color: str | None = None
          ) -> str:
    return f'<a:p>{ppr}{text_xml}{lg.rpr(size, end_color or color, tag="a:endParaRPr")}</a:p>'


def _sp_rect(sid: int, name: str, box, color: str) -> str:
    x, y, cx, cy = box
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{name}"/><p:cNvSpPr/><p:nvPr userDrawn="1"/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
            f'<a:ln><a:noFill/></a:ln></p:spPr></p:sp>')


def _sp_text(sid: int, name: str, box, paras: str, *, ph: str = "", anchor: str = "t", autofit: bool = False,
             user_drawn: bool = False) -> str:
    x, y, cx, cy = box
    nvpr = f"<p:nvPr>{ph}</p:nvPr>" if ph else ('<p:nvPr userDrawn="1"/>' if user_drawn else "<p:nvPr/>")
    locks = '<a:spLocks noGrp="1"/>' if ph else ""
    cnv = f"<p:cNvSpPr>{locks}</p:cNvSpPr>" if ph else '<p:cNvSpPr txBox="1"/>'
    geom = "" if ph else '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/>'
    fit = "<a:normAutofit/>" if autofit else "<a:noAutofit/>"
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{name}"/>{cnv}{nvpr}</p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>{geom}</p:spPr>'
            f'<p:txBody><a:bodyPr vert="horz" wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" rtlCol="0" '
            f'anchor="{anchor}">{fit}</a:bodyPr><a:lstStyle/>{paras}</p:txBody></p:sp>')


_TREE_HEAD = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
              '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/>'
              '<a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')


def _bg(color: str) -> str:
    return f'<p:bg><p:bgPr><a:solidFill><a:srgbClr val="{color}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'


def _slide_num(sid: int, n: int, lg: _Lang, color: str) -> str:
    box = (SLIDE_W - MARGIN_X - int(1.2 * EMU), FOOT_Y, int(1.2 * EMU), FOOT_H)
    fld = (f'<a:fld id="{{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}}" type="slidenum">{lg.rpr(11, color)}'
           f'<a:t>{n}</a:t></a:fld>')
    return _sp_text(sid, "Slide Number", box, _para(fld, lg, 11, color, ppr='<a:pPr algn="r"/>'), anchor="ctr")


def _bullet_ppr(item: Item, size: float) -> str:
    space = int(round(size * 0.45 * 100))
    spacing = f'<a:lnSpc><a:spcPct val="100000"/></a:lnSpc><a:spcBef><a:spcPts val="{space}"/></a:spcBef>'
    if item.bullet:
        mar = int((BULLET_INDENT_PT + LEVEL_INDENT_PT * item.level) * 12700)
        char = "•" if item.level == 0 else "–"
        return (f'<a:pPr marL="{mar}" indent="-{BULLET_INDENT_PT * 12700}" lvl="{min(item.level, 8)}">{spacing}'
                f'<a:buClr><a:srgbClr val="{ACCENT}"/></a:buClr><a:buSzPct val="100000"/>'
                f'<a:buFont typeface="{FONT}"/><a:buChar char="{char}"/></a:pPr>')
    mar = int(LEVEL_INDENT_PT * item.level * 12700)
    return f'<a:pPr marL="{mar}" indent="0">{spacing}<a:buNone/></a:pPr>'


def _content_slide(title: str, items: list[Item], size: int, number: int, lg: _Lang) -> str:
    text, tsize = _fit_title(title, TITLE_SIZES, TITLE_BOX[2], TITLE_BOX[3], 2)
    title_p = _para(_runs_xml(inline_runs(text), lg, tsize, INK, bold=True), lg, tsize, INK,
                    ppr='<a:pPr><a:lnSpc><a:spcPct val="95000"/></a:lnSpc><a:buNone/></a:pPr>')
    shapes = [_sp_text(2, "Title 1", TITLE_BOX, title_p, ph='<p:ph type="title"/>', anchor="b")]
    if items:
        paras = "".join(
            _para(_runs_xml(inline_runs(it.text), lg, size * (0.9 if it.level else 1.0), BODY, bold=it.bold), lg,
                  size, BODY, ppr=_bullet_ppr(it, size))
            for it in items)
        shapes.append(_sp_text(3, "Content Placeholder 2", BODY_BOX, paras, ph='<p:ph idx="1"/>', autofit=True))
    shapes.append(_slide_num(4, number, lg, MUTED))
    return (f'{XML_HEAD}<p:sld {NS}><p:cSld><p:spTree>{_TREE_HEAD}{"".join(shapes)}</p:spTree></p:cSld>'
            f'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


def _cover_slide(title: str, subtitle: list[str], lg: _Lang) -> str:
    text, size = _fit_title(title, COVER_SIZES, COVER_TITLE[2], COVER_TITLE[3], 3)
    title_p = _para(_runs_xml(inline_runs(text), lg, size, ON_DARK, bold=True), lg, size, ON_DARK,
                    ppr='<a:pPr algn="l"><a:lnSpc><a:spcPct val="95000"/></a:lnSpc><a:buNone/></a:pPr>')
    sub = "".join(
        _para(_runs_xml([Run(line)], lg, 20 if i == 0 else 14, ON_DARK_SOFT), lg, 20 if i == 0 else 14, ON_DARK_SOFT,
              ppr=f'<a:pPr algn="l"><a:spcBef><a:spcPts val="{0 if i == 0 else 600}"/></a:spcBef><a:buNone/></a:pPr>')
        for i, line in enumerate(subtitle)) or _para("", lg, 20, ON_DARK_SOFT)
    shapes = [_sp_text(2, "Title 1", COVER_TITLE, title_p, ph='<p:ph type="ctrTitle"/>', anchor="b"),
              _sp_text(3, "Subtitle 2", COVER_SUB, sub, ph='<p:ph type="subTitle" idx="1"/>')]
    return (f'{XML_HEAD}<p:sld {NS}><p:cSld><p:spTree>{_TREE_HEAD}{"".join(shapes)}</p:spTree></p:cSld>'
            f'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


def _notes_slide(lines: list[str], lg: _Lang) -> str:
    paras = "".join(_para(_runs_xml(inline_runs(line), lg, 12, "000000"), lg, 12, "000000") for line in lines)
    return (f'{XML_HEAD}<p:notes {NS}><p:cSld><p:spTree>{_TREE_HEAD}'
            '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide Image Placeholder 1"/><p:cNvSpPr><a:spLocks noGrp="1" '
            'noRot="1" noChangeAspect="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldImg"/></p:nvPr></p:nvSpPr>'
            '<p:spPr/></p:sp>'
            '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Notes Placeholder 2"/><p:cNvSpPr><a:spLocks noGrp="1"/>'
            '</p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/>{paras}</p:txBody></p:sp>'
            '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>')


def _theme(name: str) -> str:
    def font(tag: str) -> str:
        return (f'<a:{tag}><a:latin typeface="{FONT}"/><a:ea typeface=""/><a:cs typeface=""/>'
                f'<a:font script="Hans" typeface="{EA_FONT}"/><a:font script="Hant" typeface="Microsoft JhengHei"/>'
                f'<a:font script="Jpan" typeface="Yu Gothic"/><a:font script="Hang" typeface="Malgun Gothic"/>'
                f'</a:{tag}>')

    def lines() -> str:
        return "".join(f'<a:ln w="{w}" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/>'
                       f'</a:solidFill><a:prstDash val="solid"/><a:miter lim="800000"/></a:ln>'
                       for w in (6350, 12700, 19050))

    colors = (("dk1", INK), ("lt1", "FFFFFF"), ("dk2", BODY), ("lt2", PAPER), ("accent1", ACCENT),
              ("accent2", "8C6A5D"), ("accent3", "5E8C7A"), ("accent4", "5E7A8C"), ("accent5", "C9A14A"),
              ("accent6", "8C5E7A"), ("hlink", "A85C42"), ("folHlink", "7A5A4E"))
    clr = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in colors)
    fills = ('<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
             '<a:solidFill><a:schemeClr val="phClr"><a:tint val="50000"/></a:schemeClr></a:solidFill>'
             '<a:solidFill><a:schemeClr val="phClr"><a:shade val="80000"/></a:schemeClr></a:solidFill>')
    return (f'{XML_HEAD}<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="{name}">'
            f'<a:themeElements><a:clrScheme name="ResearchBook">{clr}</a:clrScheme>'
            f'<a:fontScheme name="ResearchBook">{font("majorFont")}{font("minorFont")}</a:fontScheme>'
            f'<a:fmtScheme name="ResearchBook"><a:fillStyleLst>{fills}</a:fillStyleLst>'
            f'<a:lnStyleLst>{lines()}</a:lnStyleLst>'
            '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/>'
            '</a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
            f'<a:bgFillStyleLst>{fills}</a:bgFillStyleLst></a:fmtScheme></a:themeElements>'
            '<a:objectDefaults/><a:extraClrSchemeLst/></a:theme>')


_CLR_MAP = ('bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" '
            'accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"')


def _lvl(n: int, size: int, color: str, bullet: bool) -> str:
    mar = BULLET_INDENT_PT * 12700 * (n + 1) if bullet else 0
    bu = (f'<a:buClr><a:srgbClr val="{ACCENT}"/></a:buClr><a:buFont typeface="{FONT}"/><a:buChar char="•"/>'
          if bullet else "<a:buNone/>")
    ind = f' marL="{mar}" indent="-{BULLET_INDENT_PT * 12700}"' if bullet else ' marL="0" indent="0"'
    return (f'<a:lvl{n + 1}pPr{ind} algn="l" defTabSz="914400" rtl="0" eaLnBrk="1" latinLnBrk="0" '
            f'hangingPunct="1"><a:lnSpc><a:spcPct val="100000"/></a:lnSpc><a:spcBef><a:spcPts val="900"/></a:spcBef>'
            f'{bu}<a:defRPr sz="{size * 100}" kern="1200"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
            '<a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr>'
            f'</a:lvl{n + 1}pPr>')


def _master(lg: _Lang) -> str:
    title_p = _para(f'<a:r>{lg.rpr()}<a:t>Title</a:t></a:r>', lg, 32, INK)
    body_p = _para(f'<a:r>{lg.rpr()}<a:t>Text</a:t></a:r>', lg, 22, BODY, ppr='<a:pPr lvl="0"/>')
    shapes = (_sp_text(2, "Title Placeholder 1", TITLE_BOX, title_p, ph='<p:ph type="title"/>', anchor="b")
              + _sp_text(3, "Text Placeholder 2", BODY_BOX, body_p, ph='<p:ph type="body" idx="1"/>'))
    title_style = ('<p:titleStyle><a:lvl1pPr algn="l" defTabSz="914400" rtl="0" eaLnBrk="1" latinLnBrk="0" '
                   'hangingPunct="1"><a:lnSpc><a:spcPct val="95000"/></a:lnSpc><a:spcBef><a:spcPct val="0"/>'
                   f'</a:spcBef><a:buNone/><a:defRPr sz="3200" b="1" kern="1200"><a:solidFill><a:srgbClr val="{INK}"/>'
                   '</a:solidFill><a:latin typeface="+mj-lt"/><a:ea typeface="+mj-ea"/><a:cs typeface="+mj-cs"/>'
                   '</a:defRPr></a:lvl1pPr></p:titleStyle>')
    body_style = "<p:bodyStyle>" + "".join(_lvl(i, 22 if i == 0 else 20, BODY, True) for i in range(3)) + \
        "</p:bodyStyle>"
    other_style = "<p:otherStyle>" + _lvl(0, 18, BODY, False) + "</p:otherStyle>"
    return (f'{XML_HEAD}<p:sldMaster {NS}><p:cSld>{_bg(PAPER)}<p:spTree>{_TREE_HEAD}{shapes}</p:spTree></p:cSld>'
            f'<p:clrMap {_CLR_MAP}/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/>'
            '<p:sldLayoutId id="2147483650" r:id="rId2"/></p:sldLayoutIdLst>'
            f'<p:txStyles>{title_style}{body_style}{other_style}</p:txStyles></p:sldMaster>')


def _layout_cover(lg: _Lang) -> str:
    bar = _sp_rect(4, "Accent Bar", (0, 0, int(0.22 * EMU), SLIDE_H), ACCENT)
    rule = _sp_rect(5, "Accent Rule", COVER_RULE, ACCENT)
    brand = _sp_text(6, "Brand", (COVER_TITLE[0], FOOT_Y, int(4 * EMU), FOOT_H),
                     _para(_runs_xml([Run("ResearchBook")], lg, 12, "B3A49B"), lg, 12, "B3A49B"),
                     anchor="ctr", user_drawn=True)
    title = _sp_text(2, "Title 1", COVER_TITLE, _para("", lg, 44, ON_DARK), ph='<p:ph type="ctrTitle"/>', anchor="b")
    sub = _sp_text(3, "Subtitle 2", COVER_SUB, _para("", lg, 20, ON_DARK_SOFT), ph='<p:ph type="subTitle" idx="1"/>')
    return (f'{XML_HEAD}<p:sldLayout {NS} type="title" preserve="1"><p:cSld name="Title Slide">{_bg(DARK)}'
            f'<p:spTree>{_TREE_HEAD}{bar}{rule}{brand}{title}{sub}</p:spTree></p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')


def _layout_content(lg: _Lang, deck_title: str) -> str:
    rule = _sp_rect(4, "Accent Rule", RULE_BOX, ACCENT)
    foot_text, _ = _fit_title(deck_title, (11,), int(8 * EMU), FOOT_H, 1)
    foot = _sp_text(5, "Deck Title", (MARGIN_X, FOOT_Y, int(8 * EMU), FOOT_H),
                    _para(_runs_xml([Run(_plain(foot_text))], lg, 11, MUTED), lg, 11, MUTED), anchor="ctr",
                    user_drawn=True)
    title = _sp_text(2, "Title 1", TITLE_BOX, _para("", lg, 32, INK), ph='<p:ph type="title"/>', anchor="b")
    body = _sp_text(3, "Content Placeholder 2", BODY_BOX, _para("", lg, 22, BODY), ph='<p:ph idx="1"/>')
    return (f'{XML_HEAD}<p:sldLayout {NS} type="obj" preserve="1"><p:cSld name="Title and Content">'
            f'<p:spTree>{_TREE_HEAD}{rule}{foot}{title}{body}</p:spTree></p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')


def _notes_master() -> str:
    lg = _Lang("en")
    img = ('<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide Image Placeholder 1"/><p:cNvSpPr><a:spLocks noGrp="1" '
           'noRot="1" noChangeAspect="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldImg" idx="2"/></p:nvPr></p:nvSpPr>'
           '<p:spPr><a:xfrm><a:off x="685800" y="1143000"/><a:ext cx="5486400" cy="3086100"/></a:xfrm>'
           '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/><a:ln w="12700"><a:solidFill>'
           '<a:prstClr val="black"/></a:solidFill></a:ln></p:spPr></p:sp>')
    body = ('<p:sp><p:nvSpPr><p:cNvPr id="3" name="Notes Placeholder 2"/><p:cNvSpPr><a:spLocks noGrp="1"/>'
            '</p:cNvSpPr><p:nvPr><p:ph type="body" sz="quarter" idx="3"/></p:nvPr></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="685800" y="4400550"/><a:ext cx="5486400" cy="3600450"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr vert="horz" lIns="91440" tIns="45720" rIns="91440" bIns="45720" rtlCol="0"/>'
            f'<a:lstStyle/>{_para("", lg, 12, "000000")}</p:txBody></p:sp>')
    style = ('<p:notesStyle><a:lvl1pPr marL="0" algn="l" defTabSz="914400" rtl="0" eaLnBrk="1" latinLnBrk="0" '
             'hangingPunct="1"><a:defRPr sz="1200" kern="1200"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>'
             '<a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl1pPr>'
             '</p:notesStyle>')
    return (f'{XML_HEAD}<p:notesMaster {NS}><p:cSld>{_bg("FFFFFF")}<p:spTree>{_TREE_HEAD}{img}{body}</p:spTree>'
            f'</p:cSld><p:clrMap {_CLR_MAP}/>{style}</p:notesMaster>')


def _rels(items: list[tuple[str, str]]) -> str:
    body = "".join(f'<Relationship Id="rId{i}" Type="{REL}/{kind}" Target="{target}"/>'
                   for i, (kind, target) in enumerate(items, start=1))
    return (f'{XML_HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{body}</Relationships>')


# ------------------------------------------------------------------ dựng cả gói

def _date_label(iso: str | None, lang: str) -> str:
    try:
        when = datetime.fromisoformat((iso or "").replace("Z", "+00:00")).astimezone()
    except ValueError:
        when = datetime.now().astimezone()
    d, m, y = when.day, when.month, when.year
    return {"en": f"{MONTHS_EN[m - 1]} {d}, {y}", "zh": f"{y}年{m}月{d}日", "de": f"{d}.{m:02d}.{y}"}.get(
        lang, f"{d:02d}/{m:02d}/{y}")


def _source_lines(order: list[int], by_n: dict[int, dict], lang: str) -> list[str]:
    """Các nguồn được trích theo thứ tự xuất hiện: "Tên nguồn, tr. 3, 5" (gộp các trang của cùng một nguồn)."""
    fmt, sep = PAGES[lang]
    groups: dict[tuple[str, str], list[str]] = {}
    for n in order:
        c = by_n.get(n)
        if c is None:
            continue
        title = str(c.get("source_title") or "?")
        pages = groups.setdefault((c.get("source_id") or title, title), [])
        label = str(c.get("page_label") or "").strip()
        if label and label not in pages:
            pages.append(label)

    def natural(p: str):
        m = re.match(r"\d+", p)
        return (0, int(m.group()), p) if m else (1, 0, p)

    return [title + (fmt.format(pages=sep.join(sorted(pages, key=natural))) if pages else "")
            for (_, title), pages in groups.items()]


def _note_sources(cited: list[int], by_n: dict[int, dict], lang: str) -> str | None:
    lines = _source_lines(list(dict.fromkeys(cited)), by_n, lang)
    return f"{CHROME[lang]['sources']}: " + "; ".join(lines) if lines else None


def build_pptx(note: dict, notebook_title: str | None = None, lang: str | None = None) -> bytes:
    """Ghi chú Bản trình bày -> nội dung tệp .pptx. Không có trang chiếu nào -> DeckError."""
    lang = lang if lang in LANGS else export_lang(note)
    lg = _Lang(lang)
    citations = [c for c in (note.get("citations") or []) if isinstance(c.get("n"), int)]
    by_n = {int(c["n"]): c for c in citations}
    fallback = str(note.get("title") or "").rsplit(" · ", 1)[0]
    deck = parse_deck(note.get("content") or "", set(by_n), fallback)

    # (xml của trang, ghi chú người trình bày)
    slides: list[tuple[str, list[str]]] = []
    subtitle = [x for x in (notebook_title, _date_label(note.get("created_at") or note.get("updated_at"), lang)) if x]
    slides.append((_cover_slide(deck.title, subtitle, lg), deck.cover_notes))
    order: list[int] = []
    for s in deck.slides:
        order += s.cited
        src = _note_sources(s.cited, by_n, lang)
        notes = s.notes + ([src] if src else [])
        parts = _split(s.items, BODY_SIZES, BODY_BOX) if s.items else [([], BODY_SIZES[0])]
        for i, (items, size) in enumerate(parts):
            slides.append((_content_slide(s.title, items, size, len(slides) + 1, lg), notes if i == 0 else []))
    lines = _source_lines(list(dict.fromkeys(order)), by_n, lang)
    if lines:
        items = [Item(line) for line in lines]
        for items_part, size in _split(items, SOURCE_SIZES, BODY_BOX):
            slides.append((_content_slide(CHROME[lang]["sources"], items_part, size, len(slides) + 1, lg), []))

    has_notes = any(notes for _, notes in slides)
    files: dict[str, str] = {}
    ct = [("/ppt/presentation.xml", f"{CT}.presentation.main+xml"),
          ("/ppt/slideMasters/slideMaster1.xml", f"{CT}.slideMaster+xml"),
          ("/ppt/slideLayouts/slideLayout1.xml", f"{CT}.slideLayout+xml"),
          ("/ppt/slideLayouts/slideLayout2.xml", f"{CT}.slideLayout+xml"),
          ("/ppt/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml"),
          ("/ppt/presProps.xml", f"{CT}.presProps+xml"),
          ("/ppt/viewProps.xml", f"{CT}.viewProps+xml"),
          ("/ppt/tableStyles.xml", f"{CT}.tableStyles+xml"),
          ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
          ("/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml")]

    pres_rels = [("slideMaster", "slideMasters/slideMaster1.xml")]
    sld_ids = []
    notes_count = 0
    for i, (xml, notes) in enumerate(slides, start=1):
        files[f"ppt/slides/slide{i}.xml"] = xml
        ct.append((f"/ppt/slides/slide{i}.xml", f"{CT}.slide+xml"))
        rels = [("slideLayout", f"../slideLayouts/slideLayout{1 if i == 1 else 2}.xml")]
        if notes:
            notes_count += 1
            rels.append(("notesSlide", f"../notesSlides/notesSlide{i}.xml"))
            files[f"ppt/notesSlides/notesSlide{i}.xml"] = _notes_slide(notes, lg)
            files[f"ppt/notesSlides/_rels/notesSlide{i}.xml.rels"] = _rels(
                [("notesMaster", "../notesMasters/notesMaster1.xml"), ("slide", f"../slides/slide{i}.xml")])
            ct.append((f"/ppt/notesSlides/notesSlide{i}.xml", f"{CT}.notesSlide+xml"))
        files[f"ppt/slides/_rels/slide{i}.xml.rels"] = _rels(rels)
        pres_rels.append(("slide", f"slides/slide{i}.xml"))
        sld_ids.append(f'<p:sldId id="{255 + i}" r:id="rId{len(pres_rels)}"/>')
    notes_master_lst = ""
    if has_notes:
        pres_rels.append(("notesMaster", "notesMasters/notesMaster1.xml"))
        notes_master_lst = f'<p:notesMasterIdLst><p:notesMasterId r:id="rId{len(pres_rels)}"/></p:notesMasterIdLst>'
        files["ppt/notesMasters/notesMaster1.xml"] = _notes_master()
        files["ppt/notesMasters/_rels/notesMaster1.xml.rels"] = _rels([("theme", "../theme/theme2.xml")])
        files["ppt/theme/theme2.xml"] = _theme("ResearchBook Notes")
        ct += [("/ppt/notesMasters/notesMaster1.xml", f"{CT}.notesMaster+xml"),
               ("/ppt/theme/theme2.xml", "application/vnd.openxmlformats-officedocument.theme+xml")]
    pres_rels += [("presProps", "presProps.xml"), ("viewProps", "viewProps.xml"), ("theme", "theme/theme1.xml"),
                  ("tableStyles", "tableStyles.xml")]

    default_style = ("<p:defaultTextStyle>" + "".join(
        f'<a:lvl{i + 1}pPr marL="{i * 457200}" algn="l" defTabSz="914400" rtl="0" eaLnBrk="1" latinLnBrk="0" '
        f'hangingPunct="1"><a:defRPr sz="1800" kern="1200"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>'
        f'<a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl{i + 1}pPr>'
        for i in range(3)) + "</p:defaultTextStyle>")
    files["ppt/presentation.xml"] = (
        f'{XML_HEAD}<p:presentation {NS} saveSubsetFonts="1">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        f'{notes_master_lst}<p:sldIdLst>{"".join(sld_ids)}</p:sldIdLst>'
        f'<p:sldSz cx="{SLIDE_W}" cy="{SLIDE_H}"/><p:notesSz cx="6858000" cy="9144000"/>'
        f'{default_style}</p:presentation>')
    files["ppt/_rels/presentation.xml.rels"] = _rels(pres_rels)
    files["ppt/slideMasters/slideMaster1.xml"] = _master(lg)
    files["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = _rels(
        [("slideLayout", "../slideLayouts/slideLayout1.xml"), ("slideLayout", "../slideLayouts/slideLayout2.xml"),
         ("theme", "../theme/theme1.xml")])
    files["ppt/slideLayouts/slideLayout1.xml"] = _layout_cover(lg)
    files["ppt/slideLayouts/slideLayout2.xml"] = _layout_content(lg, deck.title)
    for i in (1, 2):
        files[f"ppt/slideLayouts/_rels/slideLayout{i}.xml.rels"] = _rels(
            [("slideMaster", "../slideMasters/slideMaster1.xml")])
    files["ppt/theme/theme1.xml"] = _theme("ResearchBook")
    files["ppt/presProps.xml"] = f"{XML_HEAD}<p:presentationPr {NS}/>"
    files["ppt/viewProps.xml"] = (f'{XML_HEAD}<p:viewPr {NS}><p:normalViewPr><p:restoredLeft sz="15620"/>'
                                  '<p:restoredTop sz="94660"/></p:normalViewPr><p:gridSpacing cx="76200" cy="76200"/>'
                                  '</p:viewPr>')
    files["ppt/tableStyles.xml"] = (f'{XML_HEAD}<a:tblStyleLst xmlns:a="http://schemas.openxmlformats.org/'
                                    'drawingml/2006/main" def="{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"/>')
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    files["docProps/core.xml"] = (
        f'{XML_HEAD}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/'
        'core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<dc:title>{_x(_plain(deck.title)[:255])}</dc:title><dc:creator>ResearchBook</dc:creator>'
        f'<cp:lastModifiedBy>ResearchBook</cp:lastModifiedBy><cp:revision>1</cp:revision>'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>'
        f'<dc:language>{lg.code}</dc:language></cp:coreProperties>')
    files["docProps/app.xml"] = (
        f'{XML_HEAD}<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        '<Application>ResearchBook</Application><PresentationFormat>Widescreen</PresentationFormat>'
        f'<Slides>{len(slides)}</Slides><Notes>{notes_count}</Notes><HiddenSlides>0</HiddenSlides>'
        '<Company>ResearchBook</Company><AppVersion>16.0000</AppVersion></Properties>')
    files["_rels/.rels"] = (
        f'{XML_HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{REL}/officeDocument" Target="ppt/presentation.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/'
        'core-properties" Target="docProps/core.xml"/>'
        f'<Relationship Id="rId3" Type="{REL}/extended-properties" Target="docProps/app.xml"/></Relationships>')
    types = "".join(f'<Override PartName="{name}" ContentType="{kind}"/>' for name, kind in ct)
    content_types = (
        f'{XML_HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        f'<Default Extension="xml" ContentType="application/xml"/>{types}</Types>')

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", files.pop("_rels/.rels"))
        for name in sorted(files):
            z.writestr(name, files[name])
    return buf.getvalue()
