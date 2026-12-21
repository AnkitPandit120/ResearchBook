"""Đọc Markdown của ghi chú thành các khối đơn giản để xuất .txt / .docx / .pptx (không thêm thư viện Markdown).

Chỉ cần đủ cho nội dung ghi chú (Studio, câu trả lời đã lưu, ghi chú tự viết): tiêu đề #, đoạn văn (GIỮ xuống dòng
đơn - bài kiểm tra "A. / B. / C.", kịch bản podcast "Minh: ..." viết mỗi ý một dòng), danh sách gạch đầu dòng và
đánh số (lồng nhiều cấp), bảng | a | b |, trích dẫn "> ", khối mã ```, đường kẻ ---. Trong dòng: **đậm**, *nghiêng*,
<u>gạch chân</u> (cả <ins>), ~~gạch ngang~~ (cả <s>, <del>), `mã`, [chữ](link), ![ảnh](link) -> chữ thay thế. Thanh định
dạng của ô sửa ghi chú viết đúng các dấu này; giao diện hiển thị chúng (frontend/src/lib/inlineTags.ts).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# Ký tự không hợp lệ trong XML 1.0 (python-docx / tệp .pptx từ chối): bỏ đi.
_BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")


def xml_safe(text: str) -> str:
    return _BAD_XML.sub("", text)


@dataclass
class Block:
    kind: str                     # heading | para | bullet | number | table | quote | code | hr
    text: str = ""
    level: int = 0                # tiêu đề: 1-6; danh sách: cấp lồng (0 = ngoài cùng)
    marker: str = ""              # danh sách đánh số: "3." / "3)"
    rows: list[list[str]] = field(default_factory=list)   # bảng (hàng đầu = tiêu đề cột)


@dataclass
class Run:
    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    url: str | None = None
    underline: bool = False
    strike: bool = False

    def style(self) -> tuple:
        return self.bold, self.italic, self.code, self.url, self.underline, self.strike


_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_HR = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_BULLET = re.compile(r"^(\s*)[-*+•]\s+(.*)$")
_NUMBER = re.compile(r"^(\s*)(\d{1,4}[.)])\s+(.*)$")
_QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _indent(prefix: str) -> int:
    return len(prefix.replace("\t", "    "))


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def parse_blocks(md: str) -> list[Block]:
    lines = (md or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[Block] = []
    para: list[str] = []
    stack: list[int] = []          # thụt lề của các cấp danh sách đang mở
    in_list = False

    def flush() -> None:
        if para:
            blocks.append(Block("para", "\n".join(para)))
            para.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        fence = _FENCE.match(line)
        if fence:
            flush()
            mark = fence.group(1)
            body: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(mark):
                body.append(lines[i])
                i += 1
            blocks.append(Block("code", "\n".join(body)))
            i += 1
            in_list = False
            continue
        if not stripped:
            flush()
            i += 1
            continue
        m = _HEADING.match(line)
        if m:
            flush()
            blocks.append(Block("heading", m.group(2), level=len(m.group(1))))
            in_list = False
            i += 1
            continue
        if _HR.match(line):
            flush()
            blocks.append(Block("hr"))
            in_list = False
            i += 1
            continue
        if "|" in stripped and i + 1 < len(lines) and "|" in lines[i + 1] and _TABLE_SEP.match(lines[i + 1]):
            flush()
            rows = [_cells(line)]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_cells(lines[i]))
                i += 1
            width = max(len(r) for r in rows)
            blocks.append(Block("table", rows=[r + [""] * (width - len(r)) for r in rows]))
            in_list = False
            continue
        m = _BULLET.match(line) or _NUMBER.match(line)
        if m and not _HR.match(line):
            flush()
            ind = _indent(m.group(1))
            if not in_list:
                stack = []
            while stack and stack[-1] > ind:
                stack.pop()
            if not stack or stack[-1] < ind:
                stack.append(ind)
            level = len(stack) - 1
            if m.re is _NUMBER:
                blocks.append(Block("number", m.group(3).strip(), level=level, marker=m.group(2)))
            else:
                blocks.append(Block("bullet", m.group(2).strip(), level=level))
            in_list = True
            i += 1
            continue
        m = _QUOTE.match(line)
        if m:
            flush()
            text = m.group(1)
            if blocks and blocks[-1].kind == "quote" and i > 0 and _QUOTE.match(lines[i - 1]):
                blocks[-1].text += "\n" + text
            else:
                blocks.append(Block("quote", text))
            in_list = False
            i += 1
            continue
        # Dòng thụt lề ngay sau một mục danh sách: phần tiếp của mục đó.
        if in_list and not para and blocks and blocks[-1].kind in ("bullet", "number") and _indent(
                line[:len(line) - len(line.lstrip())]) >= 2:
            blocks[-1].text += " " + stripped
            i += 1
            continue
        in_list = False
        para.append(stripped)
        i += 1
    flush()
    return blocks


# ------------------------------------------------------------------ trong dòng

_ESCAPES = {c: chr(0xE000 + n) for n, c in enumerate("\\`*_{}[]()#+-.!|>~")}
_UNESCAPE = {v: k for k, v in _ESCAPES.items()}
_INLINE = re.compile(
    r"(?P<tick>`+)(?P<code>.+?)(?P=tick)"
    r"|!\[(?P<img>[^\]]*)\]\([^)]*\)"
    r"|\[(?P<link>[^\]]+)\]\((?P<url>[^)\s]+)(?:\s+\"[^\"]*\")?\)"
    r"|<(?P<auto>https?://[^>\s]+)>"
    r"|\*\*\*(?P<bi>.+?)\*\*\*"
    r"|(?P<bmark>\*\*|__)(?P<bold>.+?)(?P=bmark)"
    r"|~~(?P<strike>.+?)~~"
    r"|<(?P<utag>u|ins)>(?P<under>.+?)</(?P=utag)>"
    r"|<(?P<stag>s|del|strike)>(?P<strike2>.+?)</(?P=stag)>"
    r"|(?<![\w*])\*(?P<it>[^*\s](?:[^*]*?[^*\s])?)\*(?![\w*])"
    r"|(?<![\w_])_(?P<it2>[^_\s](?:[^_]*?[^_\s])?)_(?![\w_])"
    r"|(?P<br><br\s*/?>)",
    re.I,
)


def _escape(text: str) -> str:
    return re.sub(r"\\([\\`*_{}\[\]()#+\-.!|>~])", lambda m: _ESCAPES[m.group(1)], text)


def _restore(text: str) -> str:
    return "".join(_UNESCAPE.get(ch, ch) for ch in text)


@dataclass(frozen=True)
class _Style:
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False

    def run(self, text: str, **kw) -> Run:
        return Run(text, self.bold, self.italic, underline=self.underline, strike=self.strike, **kw)

    def but(self, **kw) -> "_Style":
        return _Style(**{**self.__dict__, **kw})


def _runs(text: str, st: _Style) -> list[Run]:
    out: list[Run] = []
    pos = 0
    for m in _INLINE.finditer(text):
        if m.start() > pos:
            out.append(st.run(text[pos:m.start()]))
        if m.group("code") is not None:
            out.append(st.run(m.group("code"), code=True))
        elif m.group("img") is not None:
            if m.group("img").strip():
                out.append(st.run(m.group("img")))
        elif m.group("link") is not None:
            for r in _runs(m.group("link"), st):
                r.url = m.group("url")
                out.append(r)
        elif m.group("auto") is not None:
            out.append(st.run(m.group("auto"), url=m.group("auto")))
        elif m.group("bi") is not None:
            out += _runs(m.group("bi"), st.but(bold=True, italic=True))
        elif m.group("bold") is not None:
            out += _runs(m.group("bold"), st.but(bold=True))
        elif m.group("strike") is not None:
            out += _runs(m.group("strike"), st.but(strike=True))
        elif m.group("under") is not None:
            out += _runs(m.group("under"), st.but(underline=True))
        elif m.group("strike2") is not None:
            out += _runs(m.group("strike2"), st.but(strike=True))
        elif m.group("it") is not None or m.group("it2") is not None:
            out += _runs(m.group("it") if m.group("it") is not None else m.group("it2"), st.but(italic=True))
        elif m.group("br") is not None:
            out.append(st.run("\n"))
        pos = m.end()
    if pos < len(text):
        out.append(st.run(text[pos:]))
    return out


def inline_runs(text: str) -> list[Run]:
    """Chữ trong một dòng -> các đoạn chữ có định dạng (đậm / nghiêng / gạch chân / gạch ngang / mã / link)."""
    runs = _runs(_escape(xml_safe(text)), _Style())
    merged: list[Run] = []
    for r in runs:
        r.text = _restore(r.text)
        if not r.text:
            continue
        prev = merged[-1] if merged else None
        if prev and prev.style() == r.style():
            prev.text += r.text
        else:
            merged.append(r)
    return merged


def plain(text: str) -> str:
    """Bỏ cú pháp Markdown trong dòng; link -> "chữ (địa chỉ)" khi địa chỉ khác chữ."""
    out = []
    for r in inline_runs(text):
        if r.url and r.url != r.text and r.url.startswith(("http://", "https://", "mailto:")):
            out.append(f"{r.text} ({r.url})")
        else:
            out.append(r.text)
    return "".join(out)


def display_width(text: str) -> int:
    """Độ rộng hiển thị trên màn hình chữ đều (chữ Hán / toàn khổ = 2 ô)."""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 0 if unicodedata.combining(ch) else 1
               for ch in text)


def strip_title(md: str) -> tuple[str | None, str]:
    """Dòng có chữ đầu tiên là "# Tiêu đề" -> (tiêu đề, phần còn lại). Không có -> (None, nguyên văn)."""
    lines = (md or "").split("\n")
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        m = _HEADING.match(line)
        if m and len(m.group(1)) == 1 and m.group(2).strip():
            return plain(m.group(2)).strip(), "\n".join(lines[i + 1:]).strip("\n")
        break
    return None, md
