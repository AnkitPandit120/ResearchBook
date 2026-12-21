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
Tiếng Tây Ban Nha cũng vậy ("capítulo tercero", "tercer capítulo", "4.ª parte", "artículo 1.º"); tiếng Trung: mỗi chữ
Hán là một từ, "第三章" = "第3章" = 章 3, "第二部分" = 部分 2, "第十一条" = 条 11. Tiếng Đức: "Kapitel drei", "drittes
Kapitel", "3. Kapitel", "Zweiter Teil", "II. Teil", "Kapitel einundzwanzig", "§ 5" (= Paragraph 5), "Art. 5".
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

from ..services.vi_text import HAN_CLASS
from .base import Scope

TITLE_SCAN_CHARS = 1500     # đọc chừng này ký tự đầu tài liệu để lấy khối tiêu đề
TITLE_MAX_LINES = 5
TITLE_LINE_MAX_CHARS = 90
MIN_NAME_TOKENS = 3         # tên (không có số) phải dài ít nhất chừng này âm tiết mới được dùng để khớp

# Đọc trọn phần / chương: phần ngữ cảnh tối đa (theo context window của model) và trần token mặc định.
FOCUS_WINDOW_SHARE = 0.25
FOCUS_MAX_TOKENS = 64_000
FOCUS_UNKNOWN_WINDOW = 32_000

# Chữ Latin / chữ số liền nhau là một từ; mỗi chữ Hán là một từ (tiếng Trung không có dấu cách giữa các từ).
_TOKEN = re.compile(f"[a-z0-9]+|[{HAN_CLASS}]")
_TOC = re.compile(r"^(muc luc|noi dung chinh|contents|table of contents|table des matieres|sommaire|indice|"
                  r"indice general|tabla de contenidos?|contenidos?|sumario|目 录|目 次|"
                  r"inhalt|inhaltsverzeichnis|inhaltsubersicht|gliederung)$")
# Số thứ tự tiếng Tây Ban Nha viết bằng chữ số: "1.º", "4.ª", "2º", "3.er" -> "1er", "4er", "2er", "3er" (như "1er"
# tiếng Pháp).
_ORDINAL_MARK = re.compile(r"(\d)\s?\.?\s?[ºª]|(\d)\.(?=er\b)", re.IGNORECASE)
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
# Tiếng Tây Ban Nha (đã bỏ dấu). "dia" (día) trùng "địa" / "đĩa" gõ không dấu: sau "dia" chỉ quy đổi chữ số và số
# tiếng Tây Ban Nha ("địa vị" không thành "día 6"). Không có "cap" (cap.) vì trùng "cấp" ("cấp 3").
_ES_STRUCTURE = frozenset({
    "capitulo", "parte", "libro", "tomo", "volumen", "seccion", "leccion", "articulo", "anexo", "apendice", "semana",
    "sesion", "episodio", "acto", "escena", "tabla", "cuadro", "figura", "grafico", "paso", "etapa", "fase", "nivel",
    "dia", "jornada", "unidad", "titulo", "ejercicio", "problema", "pregunta", "tema", "modulo", "parrafo",
    "clausula",
})
_ES_DIGITS_ONLY = frozenset({"dia"})
# Tiếng Đức (đã bỏ dấu, ß -> ss; kể cả viết tắt "Kap.", "Abschn.", "Bd.", "Abb.", "Abs."). Không từ nào trùng một âm
# tiết tiếng Việt gõ không dấu ("kap" không phải cách viết tiếng Việt: "cấp" viết bằng c). Không có "Vers" (tiếng Pháp
# "vers" = về phía) và "Nr." (đứng chen giữa nhãn và số: "Aufgabe Nr. 3").
_DE_STRUCTURE = frozenset({
    "kapitel", "kap", "teil", "abschnitt", "abschn", "artikel", "buch", "band", "bd", "lektion", "einheit", "anhang",
    "anlage", "woche", "sitzung", "akt", "szene", "folge", "tabelle", "abbildung", "abb", "schritt", "stufe", "tag",
    "titel", "absatz", "abs", "ubung", "aufgabe", "frage", "modul", "thema", "paragraf",
})
# Các từ có số thứ tự đứng TRƯỚC ("third chapter", "troisième partie", "tercer capítulo", "drittes Kapitel").
_LATIN_STRUCTURE = _EN_FR_STRUCTURE | _ES_STRUCTURE | _DE_STRUCTURE
# "3. Kapitel", "II. Teil": số thứ tự tiếng Đức viết bằng chữ số / số La Mã + dấu chấm, chỉ trước từ chỉ cấu trúc
# tiếng Đức (để "1. Einleitung", "am 3. Mai" không bị đụng tới) -> "3e kapitel", "2e teil" như "3e partie".
_DE_ORDINAL_DOT = re.compile(r"\b(\d{1,3}|[ivx]{1,6})\.\s*(?=(?:"
                             + "|".join(sorted(_DE_STRUCTURE, key=len, reverse=True)) + r")\b)")
# Tiếng Trung: "第三章", "第3章", "第二部分", "第五条"... -> [章, 3], [部分, 2], [条, 5] (xem _zh_pass). Từ hai chữ
# được gộp thành một từ; nhãn không có "第" chỉ quy đổi khi số viết bằng chữ số ("表3", "图2", "附录1").
_ZH_STRUCTURE_2 = frozenset({"部分", "单元", "附录"})
_ZH_STRUCTURE_1 = frozenset("章 节 条 款 项 编 卷 册 课 回 篇 讲 周 天 日 集 幕 场 级 步 题 部 期 季 段 表 图".split())
_ZH_STRUCTURE = _ZH_STRUCTURE_2 | _ZH_STRUCTURE_1
STRUCTURE_WORDS = _VI_STRUCTURE | _LATIN_STRUCTURE | _ZH_STRUCTURE
# Nghĩa chung của từ chỉ cấu trúc (viết tắt, tiếng khác) - chỉ dùng khi không nhãn nào khớp theo đúng chữ.
_CANON = {w: group.split()[0] for group in (
    "chapter chapitre chap chapt ch chuong capitulo 章 回 kapitel kap", "part partie pt phan parte 部分 编 部 篇 teil",
    "section sec sect muc seccion 节 abschnitt abschn", "article art dieu articulo 条 artikel",
    "volume vol tome quyen tomo volumen 卷 册 band bd", "book livre libro buch", "lesson lecon bai leccion 课 讲 lektion",
    "unit unite unidad 单元 einheit", "appendix annex annexe anexo apendice 附录 anhang anlage",
    "week semaine tuan semana 周 woche", "session seance buoi sesion sitzung", "act acte acto 幕 akt",
    "table tableau tab tabla cuadro 表 tabelle", "figure fig figura 图 abbildung abb", "step etape paso 步 schritt",
    "level niveau nivel 级 stufe", "day jour tag", "title titre titulo titel",
    "paragraph paragraphe para parrafo 段 paragraf absatz abs", "clause khoan clausula 款",
    "exercise exercice ejercicio 题 ubung aufgabe", "problem probleme problema", "episode episodio 集 folge",
    "scene escena 场 szene", "question pregunta frage", "module modulo modul",
) for w in group.split()}
# Luật Đức: "§ 5" đọc là "Paragraph 5" / "Paragraf 5" (tiếng Anh gọi là Section 5; fold đổi "§" thành "section"):
# câu hỏi "Paragraph 5" khớp nhãn "§ 5" (chỉ với tiêu đề có "§", "paragraph 5" không khớp "Section 5" tiếng Anh).
_PARAGRAPH = frozenset({"paragraph", "paragraf"})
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
# Tiếng Tây Ban Nha (đã bỏ dấu): 0-29 viết liền (dieciséis, veintiuno), 31-99 = treinta y uno...; số thứ tự primero /
# primer / primera, tercero / tercer, décimo tercero / decimotercero, vigésimo primero...
_ES_UNITS = {w: i for i, w in enumerate(
    "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete "
    "dieciocho diecinueve veinte veintiuno veintidos veintitres veinticuatro veinticinco veintiseis veintisiete "
    "veintiocho veintinueve".split())}
_ES_UNITS.update({"un": 1, "una": 1, "veintiun": 21, "veintiuna": 21})
_ES_TENS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80,
            "noventa": 90}
_ES_ORD = {}
for _i, _w in enumerate("primer segund tercer cuart quint sext septim octav noven decim undecim duodecim".split(), 1):
    _ES_ORD.update({_w + "o": _i, _w + "a": _i})
_ES_ORD.update({"primer": 1, "tercer": 3, "setimo": 7, "setima": 7, "nono": 9, "nona": 9})
for _i, _w in enumerate("primer segund tercer cuart quint sext septim octav noven".split(), 1):
    _ES_ORD.update({"decimo" + _w + "o": 10 + _i, "decimo" + _w + "a": 10 + _i})  # decimotercero, decimoséptima
_ES_ORD.update({"decimotercer": 13, "decimoctavo": 18, "decimoctava": 18})
_ES_TENS_ORD = {}
for _i, _w in zip(range(20, 100, 10), "vigesim trigesim cuadragesim quincuagesim sexagesim septuagesim octogesim "
                                        "nonagesim".split()):
    _ES_TENS_ORD.update({_w + "o": _i, _w + "a": _i})
# Tiếng Đức: 1-12 riêng, 13-19 = "dreizehn"..., 21-99 viết liền "einundzwanzig", "zweiunddreißig"; số thứ tự = gốc +
# -t (2-19) / -st (từ 20) + đuôi tính từ (-e, -er, -es, -en, -em): "zweites", "vierter", "einundzwanzigsten"; bất quy
# tắc: erste, dritte, siebte / siebente, achte. Dạng có dấu (để tạo cách viết khác, label_variants) và dạng đã bỏ dấu
# / viết ae oe ue để nhận ra ("funf", "fuenf", "zwolf", "dreissig").
_DE_UNIT_WORDS = ["", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun"]
_DE_TEEN_WORDS = ["zehn", "elf", "zwölf", "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn",
                  "neunzehn"]
_DE_TENS_WORDS = {2: "zwanzig", 3: "dreißig", 4: "vierzig", 5: "fünfzig", 6: "sechzig", 7: "siebzig", 8: "achtzig",
                  9: "neunzig"}
_DE_ORD_IRREGULAR = {1: "erst", 3: "dritt", 7: "siebt", 8: "acht"}
_DE_ORD_ENDINGS = ("e", "er", "es", "en", "em")


def _de_words(n: int) -> str | None:
    """1..99 bằng chữ tiếng Đức (có dấu): 3 -> "drei", 12 -> "zwölf", 21 -> "einundzwanzig", 30 -> "dreißig"."""
    if 0 < n < 10:
        return _DE_UNIT_WORDS[n]
    if 10 <= n < 20:
        return _DE_TEEN_WORDS[n - 10]
    if 20 <= n < 100:
        tens, unit = divmod(n, 10)
        return (("ein" if unit == 1 else _DE_UNIT_WORDS[unit]) + "und" if unit else "") + _DE_TENS_WORDS[tens]
    return None


def _de_ordinal_stem(n: int) -> str | None:
    """Gốc số thứ tự (chưa có đuôi): 1 -> "erst", 2 -> "zweit", 3 -> "dritt", 20 -> "zwanzigst"."""
    if n in _DE_ORD_IRREGULAR:
        return _DE_ORD_IRREGULAR[n]
    w = _de_words(n)
    return None if w is None else w + ("st" if n >= 20 else "t")


def _de_spellings(word: str) -> set[str]:
    """Dạng đã bỏ dấu (như fold) và dạng viết ae / oe / ue: "fünf" -> {"funf", "fuenf"}, "dreißig" -> {"dreissig"}."""
    plain = word.replace("ä", "a").replace("ö", "o").replace("ü", "u").replace("ß", "ss")
    return {plain, word.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")}


_DE_CARD: dict[str, int] = {"zwo": 2}
_DE_ORD: dict[str, int] = {}
for _i in range(1, 100):
    _DE_CARD.update(dict.fromkeys(_de_spellings(_de_words(_i) or ""), _i))
    for _s in _de_spellings(_de_ordinal_stem(_i) or "") | ({"siebent"} if _i == 7 else set()):
        _DE_ORD.update({_s + _e: _i for _e in _DE_ORD_ENDINGS})
# Tiếng Trung: 一...九十九 (và 百 / 千), 两, 〇 / 零; chữ số viết kiểu "大写" (壹贰叁...) trong văn bản hành chính.
_ZH_DIGITS = {**{c: i for i, c in enumerate("零一二三四五六七八九")}, "〇": 0, "两": 2,
              **{c: i for i, c in enumerate("零壹贰叁肆伍陆柒捌玖") if i}}
_ZH_MULT = {"十": 10, "拾": 10, "百": 100, "佰": 100, "千": 1000, "仟": 1000}
# "3rd", "21st", "4th"; "3e", "3eme", "1er", "1re", "1ere", "2nd", "2nde"; tiếng Tây Ban Nha "1ro", "2do", "3ra", "4to"
# ("1.º" / "4.ª" đã thành "1er" / "4er" ở fold)
_DIGIT_ORDINAL = re.compile(r"^(\d{1,3})(?:st|nd|rd|th|e|eme|er|re|ere|nde|ro|ra|do|da|to|ta|vo|va|mo|ma|no|na)$")
# Số La Mã thứ tự kiểu Pháp: "IIe", "IVe", "XXIe", "Ier" (chỉ i, v, x và >= 2 chữ: "ce", "ve", "xe" là từ).
_ROMAN_ORDINAL = re.compile(r"^(?:([ivx]{2,})(?:e|eme|ere)|i(?:er|re))$")
_ROMAN = re.compile(r"^(?=[ivxlc]+$)(c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$")
_ROMAN_VALUES = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def fold(text: str) -> str:
    """Chữ thường, bỏ dấu, đ -> d, œ -> oe, æ -> ae, ß -> ss, "§" -> "section"; NFKC (chữ số toàn khổ "３" -> "3", chữ
    ghép "ﬁ"); số thứ tự "1.º" / "4.ª" -> "1er" / "4er", "3. Kapitel" / "II. Teil" -> "3e kapitel" / "2e teil"."""
    text = unicodedata.normalize("NFKC", _ORDINAL_MARK.sub(lambda m: m.group(1) + "er" if m.group(1) else m.group(2),
                                                           text or ""))
    text = text.lower().replace("đ", "d").replace("œ", "oe").replace("æ", "ae").replace("ß", "ss")
    text = unicodedata.normalize("NFD", text.replace("§", " section "))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return _DE_ORDINAL_DOT.sub(_de_dot_ordinal, text) if "." in text else text


def _de_dot_ordinal(m: re.Match) -> str:
    n = m.group(1)
    value = int(n) if n.isdigit() else _roman(n)
    return f"{value}e " if value else m.group(0)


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


def _es_number(toks: list[str], i: int) -> tuple[int, int, bool] | None:
    """Số tiếng Tây Ban Nha tới 99: "dos", "veintiuno", "treinta y dos", "tercero", "décimo tercero", "vigésimo
    primera" -> (giá trị, số từ, là số thứ tự)."""
    t, nxt, nxt2 = _tok(toks, i), _tok(toks, i + 1), _tok(toks, i + 2)
    if t in _ES_TENS:
        unit = _ES_UNITS.get(nxt2, 0) if nxt == "y" else 0
        return (_ES_TENS[t] + unit, 3, False) if 0 < unit < 10 else (_ES_TENS[t], 1, False)
    tens_ord = _ES_TENS_ORD.get(t) or (10 if t in ("decimo", "decima") else 0)
    if tens_ord:
        unit = _ES_ORD.get(nxt, 0)
        return (tens_ord + unit, 2, True) if 0 < unit < 10 else (tens_ord, 1, True)
    if t in _ES_UNITS:
        return _ES_UNITS[t], 1, False
    if t in _ES_ORD:
        return _ES_ORD[t], 1, True
    return None


def _de_number(toks: list[str], i: int) -> tuple[int, int, bool] | None:
    """Số tiếng Đức tới 99 (một từ): "drei", "zwölf", "einundzwanzig", "drittes", "zweiter", "zwanzigsten"."""
    t = _tok(toks, i)
    if t in _DE_CARD:
        return _DE_CARD[t], 1, False
    if t in _DE_ORD:
        return _DE_ORD[t], 1, True
    return None


def _zh_number(toks: list[str], i: int) -> tuple[int, int] | None:
    """Số tiếng Trung (mỗi chữ một từ) hoặc chữ số bắt đầu ở toks[i] -> (giá trị, số từ): "三" -> 3, "十二" -> 12,
    "二十五" -> 25, "一百零五" -> 105, "二〇二五" -> 2025 (đọc từng chữ số), "12" -> 12."""
    t = _tok(toks, i)
    if t.isdigit():
        return int(t), 1
    j = i
    while _tok(toks, j) in _ZH_DIGITS or _tok(toks, j) in _ZH_MULT:
        j += 1
    chars = toks[i:j]
    if not chars:
        return None
    if all(c in _ZH_DIGITS for c in chars):
        return int("".join(str(_ZH_DIGITS[c]) for c in chars)), j - i
    total = cur = 0
    for c in chars:
        if c in _ZH_DIGITS:
            cur = _ZH_DIGITS[c]
        else:
            total += (cur or 1) * _ZH_MULT[c]
            cur = 0
    return total + cur, j - i


def _zh_pass(raw: list[str]) -> list[str]:
    """Nhãn tiếng Trung: "第 三 章" -> [章, 3], "第 2 部 分" -> [部分, 2], "第 十 一 条" -> [条, 11]; từ chỉ cấu trúc hai
    chữ ("部分", "单元", "附录") gộp thành một từ ("附 录 3" -> [附录, 3]). Văn bản không có chữ Hán: giữ nguyên."""
    out: list[str] = []
    i = 0
    while i < len(raw):
        t = raw[i]
        pair = t + _tok(raw, i + 1)
        if t == "第" and (num := _zh_number(raw, i + 1)) is not None:
            j = i + 1 + num[1]
            word = _tok(raw, j) + _tok(raw, j + 1)
            if word in _ZH_STRUCTURE_2:
                out += [word, str(num[0])]
                i = j + 2
                continue
            if _tok(raw, j) in _ZH_STRUCTURE_1:
                out += [raw[j], str(num[0])]
                i = j + 1
                continue
        if pair in _ZH_STRUCTURE_2:
            out.append(pair)
            i += 2
            continue
        out.append(t)
        i += 1
    return out


def _es_digits(toks: list[str], i: int) -> tuple[int, int, bool] | None:
    """Sau "día": chỉ chữ số và số tiếng Tây Ban Nha (không quy đổi số tiếng Việt / La Mã: "địa vị", "đĩa ba")."""
    t = toks[i]
    if t.isdigit():
        return int(t), 1, False
    m = _DIGIT_ORDINAL.match(t)
    return (int(m.group(1)), 1, True) if m else _es_number(toks, i)


def _parse_number(toks: list[str], i: int) -> tuple[int, int, bool] | None:
    """Số bắt đầu ở toks[i] -> (giá trị, số âm tiết đã dùng, là số thứ tự). Chữ số ("12", "3rd", "3e", "1er"),
    La Mã ("XII", "IIe"), chữ tiếng Việt / Anh / Pháp / Tây Ban Nha / Đức tới 99 (số tiếng Trung: _zh_pass)."""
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
    es = _es_number(toks, i)
    if es is not None:
        return es
    de = _de_number(toks, i)
    if de is not None:
        return de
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
    "third chapter" / "3rd chapter" -> chapter 3, "deuxième partie" / "IIe partie" -> partie 2. Tiếng Tây Ban Nha
    tương tự ("capítulo dos" -> capitulo 2, "tercer capítulo" / "3.er capítulo" -> capitulo 3, "4.ª parte" ->
    parte 4); tiếng Đức ("Kapitel drei" / "drittes Kapitel" / "3. Kapitel" -> kapitel 3, "II. Teil" -> teil 2); tiếng
    Trung: mỗi chữ Hán một từ, "第三章" / "第3章" -> 章 3, "第二部分" -> 部分 2 (_zh_pass)."""
    raw = _TOKEN.findall(fold(text))
    if any(t >= "\u3000" for t in raw):
        raw = _zh_pass(raw)
    out: list[str] = []
    i = 0
    while i < len(raw):
        if out and out[-1] in STRUCTURE_WORDS:
            num = _parse_number(raw, i) if out[-1] not in _ES_DIGITS_ONLY else _es_digits(raw, i)
            if num is not None:
                out.append(str(num[0]))
                i += num[1]
                continue
        near = raw[i] not in STRUCTURE_WORDS and any(_tok(raw, i + k) in _LATIN_STRUCTURE for k in (1, 2, 3, 4))
        num = _parse_number(raw, i) if near else None
        if num is not None and num[2] and _tok(raw, i + num[1]) in _LATIN_STRUCTURE:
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
        cq_par = ["section" if x in _PARAGRAPH else c for x, c in zip(q, cq)]  # "Paragraph 5" = "§ 5" (luật Đức)
        for sid, heading, _ in rows:
            label = _label(tokens(heading))
            if label and _CANON.get(label[0]) and (sid, heading) not in focus.sections \
                    and (_contains(cq, _canon(label)) or "§" in heading and _contains(cq_par, _canon(label))):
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


# Cách viết khác của nhãn chương / phần tiếng Anh / Pháp / Tây Ban Nha / Trung / Đức (tìm theo từ khoá): "chapter 3" ->
# "chapter three", "chapter iii", "third chapter"; "3e partie" -> "partie 3", "partie trois", "partie iii", "troisième
# partie"; "capítulo 3" -> "capítulo tres", "tercer capítulo", "capítulo tercero"; "第3章" -> "第三章"; "Kapitel 3" ->
# "Kapitel drei", "drittes Kapitel", "3. Kapitel".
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
_ABBREV.update({"art": ("article", "articulo"), "vol": ("volume", "volumen"), "fig": ("figure", "figura"),
                "sec": ("section", "seccion"), "sect": ("section", "seccion")})
_ABBREV.update({"art": ("article", "articulo", "artikel"), "tab": ("table", "tableau", "tabelle"), "kap": ("kapitel",),
                "abschn": ("abschnitt",), "bd": ("band",), "abb": ("abbildung",), "abs": ("absatz",)})
# Tiếng Đức: số thứ tự đứng trước mang đuôi theo giống của danh từ ("dritter Teil", "dritte Lektion", "drittes
# Kapitel"; sau mạo từ thì luôn "-e": "das dritte Kapitel"); "Übung" viết có dấu cho chỉ mục giữ dấu.
_DE_GENDER = {**dict.fromkeys("teil abschnitt artikel band anhang akt schritt tag titel absatz paragraf".split(), "er"),
              **dict.fromkeys("kapitel buch thema modul".split(), "es")}
_DE_ACCENTED = {"ubung": "übung"}
# Tiếng Tây Ban Nha: dạng có dấu để tìm đúng cả ở chỉ mục giữ dấu; giống cái (primera parte / parte primera);
# số thứ tự rút gọn trước danh từ giống đực ("primer capítulo", "tercer capítulo").
_ES_ACCENTED = {"capitulo": "capítulo", "seccion": "sección", "leccion": "lección", "articulo": "artículo",
                "apendice": "apéndice", "sesion": "sesión", "titulo": "título", "modulo": "módulo",
                "parrafo": "párrafo", "clausula": "cláusula", "dia": "día", "grafico": "gráfico"}
_ES_FEMININE = frozenset({"parte", "semana", "sesion", "leccion", "seccion", "escena", "tabla", "figura", "unidad",
                          "pregunta", "etapa", "fase", "jornada", "clausula"})
_ES_CARD = {v: k for k, v in _ES_UNITS.items() if k not in ("un", "una", "veintiun", "veintiuna")}
_ES_CARD.update({16: "dieciséis", 22: "veintidós", 23: "veintitrés", 26: "veintiséis"})
_ES_ORD_WORDS = ["", "primero", "segundo", "tercero", "cuarto", "quinto", "sexto", "séptimo", "octavo", "noveno",
                 "décimo", "undécimo", "duodécimo", "decimotercero", "decimocuarto", "decimoquinto", "decimosexto",
                 "decimoséptimo", "decimoctavo", "decimonoveno", "vigésimo"]
_ZH_NUM_WORDS = "零一二三四五六七八九"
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


def _es_words(n: int) -> str | None:
    if n in _ES_CARD:
        return _ES_CARD[n]
    tens = {v: k for k, v in _ES_TENS.items()}
    if 30 <= n < 100:
        return tens[n - n % 10] + (f" y {_ES_CARD[n % 10]}" if n % 10 else "")
    return None


def _es_ordinal(n: int, feminine: bool, before: bool) -> str | None:
    """"tercero" / "tercera" / "tercer" (trước danh từ giống đực)."""
    if not 0 < n < len(_ES_ORD_WORDS):
        return None
    word = _ES_ORD_WORDS[n]
    if feminine:
        return word[:-1] + "a"
    if before and n in (1, 3, 13):
        return word[:-1]  # primer, tercer, decimotercer
    return word


def _zh_words(n: int) -> str | None:
    """1..99 bằng chữ Hán: 3 -> 三, 12 -> 十二, 20 -> 二十, 45 -> 四十五."""
    if not 0 < n < 100:
        return None
    tens, unit = divmod(n, 10)
    head = "" if tens == 0 else "十" if tens == 1 else _ZH_NUM_WORDS[tens] + "十"
    return head + (_ZH_NUM_WORDS[unit] if unit else "")


def label_variants(query: str, limit: int = 16) -> list[str]:
    """Các cách viết khác của nhãn chương / phần / điều tiếng Anh / Pháp / Tây Ban Nha / Trung / Đức có trong câu hỏi (để
    tìm theo từ khoá): tài liệu viết "Chapter Three", "CHAPITRE III", "Troisième partie", "Capítulo tercero", "第三章",
    "Drittes Kapitel" còn người hỏi gõ "chapter 3", "3e partie", "capítulo 3", "第3章", "Kapitel 3"..."""
    t = tokens(query)
    out: list[str] = []
    for word, num in zip(t, t[1:]):
        if word not in _LATIN_STRUCTURE and word not in _ZH_STRUCTURE or not num.isdigit() or not 0 < int(num) < 100:
            continue
        n = int(num)
        if word in _ZH_STRUCTURE:
            forms = [f"第{n}{word}", f"第{_zh_words(n)}{word}"]
            if word in ("表", "图", "附录", "单元"):
                forms.append(f"{word}{n}")
            out += [f for f in forms if f not in out]
            continue
        full = _ABBREV.get(word, (word,))
        for w in full:
            if w in _ES_STRUCTURE:
                shown = _ES_ACCENTED.get(w, w)
                fem = w in _ES_FEMININE
                forms = [f"{shown} {n}"]
                if n <= 50:
                    forms.append(f"{shown} {_to_roman(n)}")
                if (es := _es_words(n)) is not None:
                    forms.append(f"{shown} {es}")
                if (before := _es_ordinal(n, fem, True)) is not None:
                    forms += [f"{before} {shown}", f"{shown} {_es_ordinal(n, fem, False)}"]
                out += [f for f in forms if f not in out]
                continue
            if w in _DE_STRUCTURE:
                shown = _DE_ACCENTED.get(w, w)
                forms = [f"{shown} {n}", f"{n}. {shown}"]  # "Kapitel 3", "3. Kapitel"
                if n <= 50:
                    forms.append(f"{shown} {_to_roman(n)}")
                if (de := _de_words(n)) is not None:
                    forms.append(f"{shown} {de}")
                if (stem := _de_ordinal_stem(n)) is not None:
                    forms += [f"{stem}{_DE_GENDER.get(w, 'e')} {shown}", f"{stem}e {shown}"]  # drittes / dritte Kapitel
                out += [f for f in dict.fromkeys(forms) if f not in out]
                continue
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
