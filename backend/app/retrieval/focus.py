"""Đọc TRỌN phần / chương / mục mà câu hỏi gọi đúng tên (truy xuất theo cấu trúc tài liệu).

Áp dụng cho MỌI tài liệu có tiêu đề mục: giáo trình (Chương 3 – Đạo hàm), văn bản luật (Điều 5. Phạm vi điều
chỉnh), báo cáo (Phần II – Kết quả khảo sát), luận văn (Mục 3.2), sách / truyện (Chapter Two, Hồi thứ ba),
tài liệu học (Bài 4, Unit 2, Phụ lục B), tài liệu tiếng Pháp (Chapitre premier, Article 5, Deuxième partie, Titre II)...

Vì sao cần: tìm theo từng đoạn nhỏ (từ khoá + ý nghĩa) không biết một đoạn thuộc phần / chương nào. Tên của một
phần thường chỉ nằm ở tiêu đề, còn các đoạn bên trong không nhắc lại tên ấy - nên câu hỏi "Chương 3 nói gì",
"tóm tắt Phần II" hay câu hỏi gọi phần bằng tên riêng của nó chỉ nhặt được vài đoạn lẻ rải khắp tài liệu, AI
không đọc được trọn nội dung cần thiết. Ở đây so câu hỏi với TÊN:
- tên nguồn và khối tiêu đề ở đầu tài liệu (các dòng ngắn trước mục đầu tiên / trước "Mục lục");
- tiêu đề chương / mục (chunks.heading): cả tiêu đề, nhãn ("Điều 5", "Mục 3.2") và phần tên sau nhãn.
So khớp theo CỤM liền nhau, trên chữ đã bỏ dấu và viết thường. Số đứng sau một từ chỉ cấu trúc (phần, chương,
điều, mục, bài, thứ, part, chapter, section, chapitre, partie, titre...) được quy về chữ số dù viết kiểu nào:
"chương 12" = "chương mười hai" = "chương XII", "thứ 3" = "thứ ba", "chapter 2" = "chapter two", "chapitre
vingt et un" = "chapitre 21". Số thứ tự đứng TRƯỚC từ chỉ cấu trúc (tiếng Anh / Pháp) cũng vậy: "third chapter",
"3rd chapter", "troisième partie", "3e partie", "IIIe partie", "1er chapitre" = chapter 3 / partie 3 / chapitre 1.
Không khớp nhãn nào theo đúng chữ thì thử theo NGHĨA của từ chỉ cấu trúc (viết tắt, tiếng khác): "ch. 6", "chap 5",
"art. 4" khớp "Chapter 6", "Chapitre cinq", "Article 4"; hỏi "chapter 2" về tài liệu Việt khớp "Chương 2", hỏi
"chương 2" về tài liệu Anh khớp "Chapter 2". Khớp thì đưa nguyên nguồn / mục ấy vào ngữ cảnh, trong ngân sách;
nguồn dài hơn ngân sách thì lấy trọn những mục liên quan nhất (theo điểm tìm kiếm), mục được gọi đích danh luôn
được ưu tiên; kết quả giữ thứ tự đọc.

Để tránh khớp nhầm: cụm dùng để khớp phải có số và >= 2 âm tiết ("điều 5", "unit 2") hoặc >= 3 âm tiết nếu
không có số; dòng tiêu đề giống nhau ở nhiều nguồn (tên tác phẩm, tên cơ quan...) bị bỏ qua; vài từ hay đi với
số theo nghĩa khác ("cậu ba", "để ba", "hỏi ba") không được quy đổi.
"""

from __future__ import annotations

# i18n-ignore-file: chỉ có regex / danh sách từ dùng để so khớp câu hỏi với tiêu đề tài liệu (không phải chữ giao diện).

import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field

from .base import Scope

TITLE_SCAN_CHARS = 1500     # đọc chừng này ký tự đầu tài liệu để lấy khối tiêu đề
TITLE_MAX_LINES = 5
TITLE_LINE_MAX_CHARS = 90
MIN_NAME_TOKENS = 3         # tên (không có số) phải dài ít nhất chừng này âm tiết mới được dùng để khớp

# Đọc trọn phần / chương: phần ngữ cảnh tối đa (theo context window của model) và trần token mặc định.
FOCUS_WINDOW_SHARE = 0.25
FOCUS_MAX_TOKENS = 64_000
FOCUS_UNKNOWN_WINDOW = 32_000

_TOKEN = re.compile(r"[a-z0-9]+")
_TOC = re.compile(r"^(muc luc|noi dung chinh|contents|table of contents|table des matieres|sommaire)$")
# Từ chỉ cấu trúc (đã bỏ dấu): số đứng ngay sau được quy về chữ số. Không gồm từ hay đi với số theo nghĩa khác
# (câu/cậu, đề/để, hỏi/hồi, bảng/bằng, hình): với các từ đó chỉ số viết bằng chữ số mới khớp.
_VI_STRUCTURE = frozenset({
    "thu", "phan", "chuong", "tap", "quyen", "bai", "truyen", "muc", "dieu", "khoan", "tiet", "tuan", "buoi",
    "ky", "luc", "so", "lan",
})
# Tiếng Anh / Pháp (kể cả viết tắt "ch.", "chap.", "art.", "sec.", "vol."): số thứ tự đứng TRƯỚC cũng được quy
# đổi ("third chapter", "troisième partie"). Không từ nào trùng một âm tiết tiếng Việt (đã bỏ dấu).
_EN_FR_STRUCTURE = frozenset({
    # tiếng Anh
    "part", "chapter", "book", "volume", "section", "unit", "lesson", "module", "article", "appendix", "week",
    "session", "episode", "act", "scene", "table", "figure", "step", "level", "day", "night", "paragraph",
    "clause", "schedule", "title", "annex", "stage", "phase", "round", "verse", "canto", "exercise", "problem",
    "question", "item",
    # tiếng Pháp
    "chapitre", "partie", "livre", "tome", "lecon", "annexe", "semaine", "seance", "acte", "tableau", "etape",
    "niveau", "jour", "titre", "paragraphe", "alinea", "unite", "exercice", "probleme", "sequence", "theme",
    # viết tắt
    "ch", "chap", "chapt", "sec", "sect", "art", "vol", "fig", "pt", "para", "tab",
})
STRUCTURE_WORDS = _VI_STRUCTURE | _EN_FR_STRUCTURE
# Nghĩa chung của từ chỉ cấu trúc (viết tắt, tiếng khác) - chỉ dùng khi không nhãn nào khớp theo đúng chữ.
_CANON = {w: group.split()[0] for group in (
    "chapter chapitre chap chapt ch chuong", "part partie pt phan", "section sec sect muc", "article art dieu",
    "volume vol tome quyen", "book livre", "lesson lecon bai", "unit unite", "appendix annex annexe",
    "week semaine tuan", "session seance buoi", "act acte", "table tableau tab", "figure fig", "step etape",
    "level niveau", "day jour", "title titre", "paragraph paragraphe para", "clause khoan",
    "exercise exercice", "problem probleme",
) for w in group.split()}
_VI_UNITS = {"khong": 0, "mot": 1, "nhat": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4, "nam": 5, "lam": 5,
             "sau": 6, "bay": 7, "tam": 8, "chin": 9}
_EN_NUMBERS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
_EN_ORDINALS = {w: i for i, w in enumerate(
    "_ first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth "
    "fifteenth sixteenth seventeenth eighteenth nineteenth".split()) if w != "_"}
_EN_NUMBERS.update(_EN_ORDINALS)
_EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
            "ninety": 90}
_EN_TENS_ORD = {"twentieth": 20, "thirtieth": 30, "fortieth": 40, "fiftieth": 50, "sixtieth": 60,
                "seventieth": 70, "eightieth": 80, "ninetieth": 90}
# Tiếng Pháp (đã bỏ dấu): 0-16 viết riêng, 17-19 = dix-sept..., 70 = soixante-dix, 80 = quatre-vingts,
# 90 = quatre-vingt-dix (Bỉ / Thuỵ Sĩ: septante, huitante / octante, nonante); số thứ tự -ième, premier, second.
_FR_UNITS = {"zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7,
             "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15,
             "seize": 16}
_FR_UNITS_ORD = {"premier": 1, "premiere": 1, "unieme": 1, "second": 2, "seconde": 2, "deuxieme": 2,
                 "troisieme": 3, "quatrieme": 4, "cinquieme": 5, "sixieme": 6, "septieme": 7, "huitieme": 8,
                 "neuvieme": 9, "dixieme": 10, "onzieme": 11, "douzieme": 12, "treizieme": 13, "quatorzieme": 14,
                 "quinzieme": 15, "seizieme": 16}
_FR_TENS = {"vingt": 20, "vingts": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60,
            "septante": 70, "huitante": 80, "octante": 80, "nonante": 90}
_FR_TENS_ORD = {"vingtieme": 20, "trentieme": 30, "quarantieme": 40, "cinquantieme": 50, "soixantieme": 60,
                "septantieme": 70, "huitantieme": 80, "octantieme": 80, "nonantieme": 90}
# "3rd", "21st", "4th"; "3e", "3eme", "1er", "1re", "1ere", "2nd", "2nde"
_DIGIT_ORDINAL = re.compile(r"^(\d{1,3})(?:st|nd|rd|th|e|eme|er|re|ere|nde)$")
# Số La Mã thứ tự kiểu Pháp: "IIe", "IVe", "XXIe", "Ier" (chỉ i, v, x và >= 2 chữ: "ce", "ve", "xe" là từ).
_ROMAN_ORDINAL = re.compile(r"^(?:([ivx]{2,})(?:e|eme|ere)|i(?:er|re))$")
_ROMAN = re.compile(r"^(?=[ivxlc]+$)(c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$")
_ROMAN_VALUES = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def fold(text: str) -> str:
    """Chữ thường, bỏ dấu, đ -> d, œ -> oe, æ -> ae, "§" -> "section"."""
    text = (text or "").lower().replace("đ", "d").replace("œ", "oe").replace("æ", "ae").replace("§", " section ")
    text = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _roman(tok: str) -> int | None:
    if not tok or not _ROMAN.match(tok):
        return None
    total, prev = 0, 0
    for ch in reversed(tok):
        v = _ROMAN_VALUES[ch]
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    return total if 0 < total < 400 else None


def _tok(toks: list[str], i: int) -> str:
    return toks[i] if i < len(toks) else ""


def _fr_simple(toks: list[str], i: int) -> tuple[int, int, bool] | None:
    """0-19 tiếng Pháp (kể cả dix-sept... dix-neuvième) -> (giá trị, số từ, là số thứ tự)."""
    t, nxt = _tok(toks, i), _tok(toks, i + 1)
    if t == "dix" and nxt in ("sept", "huit", "neuf"):
        return 10 + _FR_UNITS[nxt], 2, False
    if t == "dix" and nxt in ("septieme", "huitieme", "neuvieme"):
        return 10 + _FR_UNITS_ORD[nxt], 2, True
    if t in _FR_UNITS:
        return _FR_UNITS[t], 1, False
    if t in _FR_UNITS_ORD:
        return _FR_UNITS_ORD[t], 1, True
    return None


def _fr_number(toks: list[str], i: int) -> tuple[int, int, bool] | None:
    """Số tiếng Pháp tới 99: "vingt et un", "soixante-dix-sept", "quatre-vingts", "quatre-vingt-dixième"..."""
    t, nxt = _tok(toks, i), _tok(toks, i + 1)
    if t == "quatre" and nxt in ("vingt", "vingts", "vingtieme"):
        tens, j, ordinal = 80, i + 2, nxt == "vingtieme"
    elif t in _FR_TENS:
        tens, j, ordinal = _FR_TENS[t], i + 1, False
    elif t in _FR_TENS_ORD:
        return _FR_TENS_ORD[t], 1, True
    else:
        return _fr_simple(toks, i)
    if not ordinal:
        k = j + 1 if _tok(toks, j) == "et" else j
        rest = _fr_simple(toks, k)
        # 60 / 80 + 1..19 (soixante-dix-sept, quatre-vingt-onze); các hàng chục khác + 1..9; "et" chỉ trước un / onze
        if rest and 0 < rest[0] < (20 if tens in (60, 80) else 10) and (k == j or rest[0] in (1, 11)):
            return tens + rest[0], k - i + rest[1], rest[2]
    return tens, j - i, ordinal


def _parse_number(toks: list[str], i: int) -> tuple[int, int, bool] | None:
    """Số bắt đầu ở toks[i] -> (giá trị, số âm tiết đã dùng, là số thứ tự). Chữ số ("12", "3rd", "3e", "1er"),
    La Mã ("XII", "IIe"), chữ tiếng Việt / Anh / Pháp tới 99."""
    t = toks[i]
    if t.isdigit():
        return int(t), 1, False
    m = _DIGIT_ORDINAL.match(t)
    if m:
        return int(m.group(1)), 1, True
    nxt, nxt2 = _tok(toks, i + 1), _tok(toks, i + 2)
    # tiếng Việt: "mười", "mười hai", "hai mươi", "hai mươi lăm", "thứ nhất", "thứ tư"
    if t == "muoi":
        return (10 + _VI_UNITS[nxt], 2, False) if nxt in _VI_UNITS and nxt != "khong" else (10, 1, False)
    if t in _VI_UNITS:
        if nxt == "muoi":
            unit = _VI_UNITS.get(nxt2)
            if unit is not None and nxt2 != "khong":
                return _VI_UNITS[t] * 10 + unit, 3, False
            return _VI_UNITS[t] * 10, 2, False
        return _VI_UNITS[t], 1, False
    # tiếng Anh: "two", "twelve", "twenty one", "third", "twenty first", "fortieth"
    if t in _EN_TENS:
        unit = _EN_NUMBERS.get(nxt, 0)
        if 0 < unit < 10:
            return _EN_TENS[t] + unit, 2, nxt in _EN_ORDINALS
        return _EN_TENS[t], 1, False
    if t in _EN_TENS_ORD:
        return _EN_TENS_ORD[t], 1, True
    if t in _EN_NUMBERS:
        return _EN_NUMBERS[t], 1, t in _EN_ORDINALS
    fr = _fr_number(toks, i)
    if fr is not None:
        return fr
    m = _ROMAN_ORDINAL.match(t)
    if m and t != "vie":
        r = _roman(m.group(1)) if m.group(1) else 1
        if r is not None:
            return r, 1, True
    r = _roman(t)
    return (r, 1, False) if r is not None else None


def _number_at(toks: list[str], i: int) -> tuple[int, int] | None:
    """Số bắt đầu ở toks[i] -> (giá trị, số âm tiết đã dùng); xem _parse_number."""
    num = _parse_number(toks, i)
    return (num[0], num[1]) if num else None


def tokens(text: str) -> list[str]:
    """Âm tiết đã chuẩn hoá: bỏ dấu, viết thường; số sau một từ chỉ cấu trúc ("chương", "điều", "part"...)
    quy về chữ số ("chương mười hai" -> chuong 12, "phần IV" -> phan 4, "chapter two" -> chapter 2,
    "chapitre vingt et un" -> chapitre 21). Số thứ tự đứng trước từ chỉ cấu trúc tiếng Anh / Pháp được đưa ra sau:
    "third chapter" / "3rd chapter" -> chapter 3, "deuxième partie" / "IIe partie" -> partie 2."""
    raw = _TOKEN.findall(fold(text))
    out: list[str] = []
    i = 0
    while i < len(raw):
        if out and out[-1] in STRUCTURE_WORDS:
            num = _parse_number(raw, i)
            if num is not None:
                out.append(str(num[0]))
                i += num[1]
                continue
        near = raw[i] not in STRUCTURE_WORDS and any(_tok(raw, i + k) in _EN_FR_STRUCTURE for k in (1, 2, 3, 4))
        num = _parse_number(raw, i) if near else None
        if num is not None and num[2] and _tok(raw, i + num[1]) in _EN_FR_STRUCTURE:
            out += [raw[i + num[1]], str(num[0])]
            i += num[1] + 1
            continue
        out.append(raw[i])
        i += 1
    return out


def _contains(hay: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return n > 0 and any(hay[i:i + n] == needle for i in range(len(hay) - n + 1))


def _usable(phrase: list[str]) -> bool:
    """Cụm đủ đặc trưng để khớp: có số (nhãn "điều 5", "chapter 2") và >= 2 âm tiết, hoặc >= 3 âm tiết."""
    if any(t.isdigit() for t in phrase):
        return len(phrase) >= 2
    return len(phrase) >= MIN_NAME_TOKENS


def _clean_line(line: str) -> str:
    line = re.sub(r"^[#>\s]+", "", line)
    line = line.replace("**", "").replace("__", "").strip().strip("*_ ").strip()
    return " ".join(line.split())


def title_blocks(conn: sqlite3.Connection, source_ids: tuple[str, ...] | list[str]) -> dict[str, list[str]]:
    """Khối tiêu đề ở đầu mỗi tài liệu (các dòng ngắn trước mục đầu tiên hoặc trước "Mục lục"), đã bỏ các dòng
    giống nhau ở nhiều nguồn (tên tác phẩm, tác giả, cơ quan ban hành...). Nguồn không có tiêu đề mục -> không
    lấy (tránh nhặt nhầm câu văn đầu tiên)."""
    if not source_ids:
        return {}
    marks = ",".join("?" for _ in source_ids)
    # SQLite: cột "trần" đi cùng MIN() lấy giá trị ở chính dòng có position nhỏ nhất.
    first_heading = {r[0]: r[1] for r in conn.execute(
        f"SELECT source_id, heading, MIN(position) FROM chunks WHERE source_id IN ({marks}) AND heading IS NOT NULL"
        f" AND heading <> '' GROUP BY source_id", list(source_ids))}
    titles = {r[0]: r[1] for r in conn.execute(
        f"SELECT id, title FROM sources WHERE id IN ({marks})", list(source_ids))}
    blocks: dict[str, list[str]] = {}
    for sid, text in conn.execute(
            f"SELECT source_id, substr(text, 1, {TITLE_SCAN_CHARS}) FROM source_contents"
            f" WHERE source_id IN ({marks})", list(source_ids)):
        head = first_heading.get(sid)
        if not head or not text:
            continue
        head_tokens = tokens(head)
        own = tokens(titles.get(sid, ""))
        lines: list[str] = []
        for raw in text.splitlines():
            line = _clean_line(raw)
            if not line:
                continue
            t = tokens(line)
            if _TOC.match(" ".join(t)) or (head_tokens and t[:len(head_tokens)] == head_tokens):
                break
            if len(line) > TITLE_LINE_MAX_CHARS or len(lines) >= TITLE_MAX_LINES:
                break
            if t and t != own:
                lines.append(line)
        if lines:
            blocks[sid] = lines
    # Dòng có ở >= 2 nguồn (tên tác phẩm, tác giả, cơ quan...) không giúp phân biệt nguồn -> bỏ.
    seen: dict[tuple[str, ...], int] = {}
    for lines in blocks.values():
        for line in {tuple(tokens(x)) for x in lines}:
            seen[line] = seen.get(line, 0) + 1
    return {sid: kept for sid, lines in blocks.items()
            if (kept := [x for x in lines if seen.get(tuple(tokens(x)), 0) < 2])}


def _heading_phrases(heading: str) -> list[list[str]]:
    """Các cụm của một tiêu đề dùng để khớp: cả tiêu đề, nhãn và phần tên sau nhãn.

    "Điều 5. Phạm vi điều chỉnh" -> [dieu 5 pham vi dieu chinh], [dieu 5], [pham vi dieu chinh]
    "Mục 3.2 Phương pháp"        -> [muc 3 2 phuong phap], [muc 3 2], [phuong phap] (2 âm tiết: không dùng)
    "Ngoại truyện 7 – Người gọi" -> tách theo gạch ngang / dấu hai chấm như trên."""
    t = tokens(heading)
    out = [t]
    label = _label(t)  # số nhiều cấp: 3.2.1
    if label:
        out += [label, t[len(label):]]
    parts = re.split(r"\s+[–—-]\s+|:\s+", heading, maxsplit=1)
    if len(parts) == 2:
        out += [tokens(parts[0]), tokens(parts[1])]
    unique: list[list[str]] = []
    for p in out:
        if _usable(p) and p not in unique:
            unique.append(p)
    return unique


@dataclass
class Focus:
    source_ids: list[str] = field(default_factory=list)             # đọc trọn nguồn
    sections: list[tuple[str, str]] = field(default_factory=list)   # đọc trọn chương: (nguồn, tiêu đề)
    labels: list[str] = field(default_factory=list)                 # mô tả cho người dùng / lý do

    def __bool__(self) -> bool:
        return bool(self.source_ids or self.sections)


def find_focus(conn: sqlite3.Connection, scope: Scope, query: str) -> Focus:
    """Nguồn / chương mà câu hỏi gọi đúng tên. Không khớp gì -> Focus rỗng."""
    focus = Focus()
    q = tokens(query)
    if not q or not scope.source_ids:
        return focus
    marks = ",".join("?" for _ in scope.source_ids)
    titles = {r[0]: r[1] for r in conn.execute(
        f"SELECT id, title FROM sources WHERE id IN ({marks})", scope.source_ids)}
    blocks = title_blocks(conn, scope.source_ids)
    # Tên nguồn và khối tiêu đề: chỉ những cụm đủ đặc trưng (_usable) mới được dùng để khớp.
    for sid in scope.source_ids:
        phrases = [tokens(titles.get(sid, ""))] + [tokens(x) for x in blocks.get(sid, [])]
        if any(_usable(p) and _contains(q, p) for p in phrases):
            focus.source_ids.append(sid)
            sub = " · ".join(blocks.get(sid, []))
            focus.labels.append(f"{titles.get(sid, '')}" + (f" ({sub})" if sub else ""))
    rows = conn.execute(
        f"SELECT source_id, heading, MIN(position) FROM chunks WHERE source_id IN ({marks})"
        f" AND heading IS NOT NULL AND heading <> '' GROUP BY source_id, heading ORDER BY source_id, 3",
        scope.source_ids).fetchall()
    label_hit = False
    for sid, heading, _ in rows:
        matched = [p for p in _heading_phrases(heading) if _contains(q, p)]
        if matched:
            # Chương nằm trong nguồn đã đọc trọn vẫn được ghi lại: nguồn dài hơn ngân sách thì ưu tiên chương này.
            focus.sections.append((sid, heading))
            if sid not in focus.source_ids:
                focus.labels.append(" ".join(heading.split()))
            label_hit = label_hit or any(t.isdigit() for p in matched for t in p)
    # Không nhãn nào khớp theo đúng chữ: so theo nghĩa của từ chỉ cấu trúc - viết tắt ("ch. 6", "art. 4") hoặc tiếng
    # khác ("chapter 2" với "Chương 2", "điều 5" với "Article 5"). Notebook có cả "Chương 2" lẫn "Chapter 2": câu hỏi
    # "chương 2" đã khớp đúng chữ ở trên nên không lấy thêm chương của tài liệu tiếng kia.
    if not label_hit and any(t.isdigit() and _CANON.get(prev) for prev, t in zip(q, q[1:])):
        cq = _canon(q)
        for sid, heading, _ in rows:
            label = _label(tokens(heading))
            if label and _CANON.get(label[0]) and (sid, heading) not in focus.sections \
                    and _contains(cq, _canon(label)):
                focus.sections.append((sid, heading))
                if sid not in focus.source_ids:
                    focus.labels.append(" ".join(heading.split()))
    return focus


def _label(t: list[str]) -> list[str] | None:
    """Nhãn ở đầu tiêu đề đã chuẩn hoá: [chapter, 3], [muc, 3, 2]; không có -> None."""
    if len(t) >= 2 and t[0] in STRUCTURE_WORDS and t[1].isdigit():
        j = 2
        while j < len(t) and t[j].isdigit():
            j += 1
        return t[:j]
    return None


def _canon(t: list[str]) -> list[str]:
    return [_CANON.get(x, x) for x in t]


def focus_budget(context_window: int | None, factor: float = 1.0) -> int:
    """Số token tối đa dành cho phần / chương được đọc trọn (theo context window và độ dài câu trả lời)."""
    if not context_window:
        return int(FOCUS_UNKNOWN_WINDOW * factor)
    return min(int(context_window * FOCUS_WINDOW_SHARE), int(FOCUS_MAX_TOKENS * max(factor, 1.0)))


def focus_tokens(conn: sqlite3.Connection, focus: Focus) -> int:
    """Tổng token của các nguồn / chương được nhắm tới (chưa cắt theo ngân sách)."""
    total = 0
    for sid in focus.source_ids:
        total += conn.execute("SELECT COALESCE(SUM(token_estimate), 0) FROM chunks WHERE source_id = ?",
                              (sid,)).fetchone()[0]
    for sid, heading in focus.sections:
        total += conn.execute("SELECT COALESCE(SUM(token_estimate), 0) FROM chunks WHERE source_id = ?"
                              " AND heading = ?", (sid, heading)).fetchone()[0]
    return total


def select_focus_chunks(conn: sqlite3.Connection, focus: Focus, budget: int,
                        relevance: dict[int, float], columns: str) -> list[sqlite3.Row]:
    """Các đoạn của nguồn / chương được nhắm tới, TRỌN TỪNG CHƯƠNG, trong ngân sách.

    Nguồn dài hơn ngân sách: xếp các chương theo độ liên quan (tổng điểm tìm kiếm của các đoạn trong chương),
    lấy trọn những chương liên quan nhất còn vừa ngân sách. Kết quả theo thứ tự đọc."""
    units: list[tuple[float, int, list[sqlite3.Row]]] = []   # (điểm, thứ tự, các đoạn của một chương)
    order = 0
    named = set(focus.sections)  # chương được gọi đúng tên: luôn ưu tiên trước
    NAMED_BOOST = 1_000.0

    def add_unit(rows: list[sqlite3.Row], boost: float) -> None:
        nonlocal order
        if rows:
            score = boost + sum(relevance.get(r["id"], 0.0) for r in rows)
            units.append((score, order, rows))
            order += 1

    for sid in focus.source_ids:
        rows = conn.execute(f"SELECT {columns} FROM chunks c JOIN sources s ON s.id = c.source_id"
                            f" WHERE c.source_id = ? ORDER BY c.position", (sid,)).fetchall()
        group: list[sqlite3.Row] = []

        def flush() -> None:
            if group:
                add_unit(list(group), NAMED_BOOST if (sid, group[0]["heading"]) in named else 0.0)

        for r in rows:  # cắt nguồn thành từng mục (các đoạn liền nhau cùng tiêu đề)
            if group and r["heading"] != group[-1]["heading"]:
                flush()
                group = []
            group.append(r)
        flush()
    for sid, heading in focus.sections:
        if sid in focus.source_ids:
            continue  # đã nằm trong nguồn đọc trọn ở trên
        rows = conn.execute(f"SELECT {columns} FROM chunks c JOIN sources s ON s.id = c.source_id"
                            f" WHERE c.source_id = ? AND c.heading = ? ORDER BY c.position",
                            (sid, heading)).fetchall()
        add_unit(rows, NAMED_BOOST)

    total = sum(r["token_estimate"] or 0 for _, _, rows in units for r in rows)
    chosen: list[list[sqlite3.Row]] = []
    if total <= budget:
        chosen = [rows for _, _, rows in units]
    else:
        used = 0
        for _, _, rows in sorted(units, key=lambda u: (-u[0], u[1])):
            cost = sum(r["token_estimate"] or 0 for r in rows)
            if used + cost <= budget:
                chosen.append(rows)
                used += cost
    seen: set[int] = set()
    out: list[sqlite3.Row] = []
    for rows in chosen:
        for r in rows:
            if r["id"] not in seen:
                seen.add(r["id"])
                out.append(r)
    out.sort(key=lambda r: (r["source_id"], r["position"]))
    return out


def expand_ordinals(query: str) -> str:
    """Tìm theo từ khoá: số thứ tự viết bằng chữ số cũng tìm dạng chữ ("tuần thứ 3" -> thêm "thứ ba"), vì văn
    bản thường viết bằng chữ còn người hỏi hay gõ số."""
    words = {"1": "nhất", "2": "hai", "3": "ba", "4": "tư", "5": "năm", "6": "sáu", "7": "bảy", "8": "tám",
             "9": "chín", "10": "mười"}
    extra = [f"thứ {words[m.group(1)]}" for m in re.finditer(r"(?i)\bthứ\s+(\d{1,2})\b", query) if m.group(1) in words]
    return f"{query} {' '.join(extra)}" if extra else query


# Cách viết khác của nhãn chương / phần tiếng Anh / Pháp (tìm theo từ khoá): "chapter 3" -> "chapter three",
# "chapter iii", "third chapter"; "3e partie" -> "partie 3", "partie trois", "partie iii", "troisième partie".
_EN_ONLY = frozenset({"part", "chapter", "book", "lesson", "appendix", "week", "day", "night", "paragraph", "clause",
                      "schedule", "title", "annex", "step", "level", "round", "verse", "canto", "exercise",
                      "problem", "item", "table", "unit", "act", "stage"})
_FR_ONLY = frozenset({"chapitre", "partie", "livre", "tome", "lecon", "annexe", "semaine", "seance", "acte",
                      "tableau", "etape", "niveau", "jour", "titre", "paragraphe", "alinea", "unite", "exercice",
                      "probleme", "sequence"})
_FR_FEMININE = frozenset({"partie", "lecon", "annexe", "semaine", "seance", "scene", "etape", "unite", "section",
                          "question", "sequence", "figure", "phase"})
_ABBREV = {"ch": ("chapter", "chapitre"), "chap": ("chapter", "chapitre"), "chapt": ("chapter", "chapitre"),
           "sec": ("section",), "sect": ("section",), "art": ("article",), "vol": ("volume",), "fig": ("figure",),
           "pt": ("part", "partie"), "para": ("paragraph", "paragraphe"), "tab": ("table", "tableau")}
_EN_CARD = {v: k for k, v in _EN_NUMBERS.items() if k not in _EN_ORDINALS}
_EN_ORD = {v: k for k, v in _EN_ORDINALS.items()}
_FR_CARD = {v: k for k, v in _FR_UNITS.items() if k != "une"}
_FR_ORD = {1: "premier", 2: "deuxième", 3: "troisième", 4: "quatrième", 5: "cinquième", 6: "sixième", 7: "septième",
           8: "huitième", 9: "neuvième", 10: "dixième", 11: "onzième", 12: "douzième", 13: "treizième",
           14: "quatorzième", 15: "quinzième", 16: "seizième", 17: "dix-septième", 18: "dix-huitième",
           19: "dix-neuvième", 20: "vingtième"}
_FR_TENS_WORDS = {20: "vingt", 30: "trente", 40: "quarante", 50: "cinquante", 60: "soixante", 80: "quatre vingt"}


def _to_roman(n: int) -> str:
    out = ""
    for value, letters in ((50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= value:
            out += letters
            n -= value
    return out


def _en_words(n: int) -> str | None:
    if n in _EN_CARD:
        return _EN_CARD[n]
    tens = {v: k for k, v in _EN_TENS.items()}
    if 20 <= n < 100:
        return tens[n - n % 10] + (f" {_EN_CARD[n % 10]}" if n % 10 else "")
    return None


def _fr_words(n: int) -> str | None:
    if n in _FR_CARD:
        return _FR_CARD[n]
    if 17 <= n <= 19:
        return f"dix {_FR_CARD[n - 10]}"
    if 20 <= n < 100:
        base = 60 if 70 <= n < 80 else 80 if n >= 80 else n - n % 10
        rest = n - base
        if rest == 0:
            return "quatre vingts" if base == 80 else _FR_TENS_WORDS[base]
        link = " et " if rest in (1, 11) and base != 80 else " "
        return _FR_TENS_WORDS[base] + link + (_fr_words(rest) or "")
    return None


def label_variants(query: str, limit: int = 16) -> list[str]:
    """Các cách viết khác của nhãn chương / phần / điều tiếng Anh / Pháp có trong câu hỏi (để tìm theo từ khoá):
    tài liệu viết "Chapter Three", "CHAPITRE III", "Troisième partie" còn người hỏi gõ "chapter 3", "3e partie"..."""
    t = tokens(query)
    out: list[str] = []
    for word, num in zip(t, t[1:]):
        if word not in _EN_FR_STRUCTURE or not num.isdigit() or not 0 < int(num) < 100:
            continue
        n = int(num)
        full = _ABBREV.get(word, (word,))
        for w in full:
            forms = [f"{w} {n}"]
            if n <= 50:
                forms.append(f"{w} {_to_roman(n)}")
            if w not in _FR_ONLY:
                if (en := _en_words(n)) is not None:
                    forms.append(f"{w} {en}")
                if n in _EN_ORD:
                    forms.append(f"{_EN_ORD[n]} {w}")
            if w not in _EN_ONLY:
                if n == 1:
                    first = "première" if w in _FR_FEMININE else "premier"
                    forms += [f"{w} {first}", f"{first} {w}"]
                else:
                    if (fr := _fr_words(n)) is not None:
                        forms.append(f"{w} {fr}")
                    if n in _FR_ORD:
                        forms.append(f"{_FR_ORD[n]} {w}")
            out += [f for f in forms if f not in out]
    return out[:limit]


__all__ = ["Focus", "expand_ordinals", "find_focus", "focus_budget", "focus_tokens", "fold", "label_variants",
           "select_focus_chunks", "title_blocks", "tokens"]
