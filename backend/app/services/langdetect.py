"""Đoán ngôn ngữ (Việt / Anh / Pháp / Trung / Tây Ban Nha / Đức) của câu hỏi hoặc tài liệu, và ngôn ngữ trả lời của notebook.

Nhanh, không cần thư viện, không gọi AI: đếm chữ có dấu chỉ tiếng Việt / chỉ tiếng Pháp / chỉ tiếng Tây Ban Nha / chỉ
tiếng Đức mới có,
cộng các hư từ hay gặp của từng tiếng (so trên chữ đã bỏ dấu, nên câu gõ không dấu như "chuong 3 noi gi" vẫn nhận ra
tiếng Việt). Tiếng Trung: đếm chữ Hán; chữ kana (Nhật) / Hangul (Hàn) tính cho nhóm "khác" nên văn bản tiếng Nhật
(có chữ Hán lẫn kana) không bị nhận nhầm thành tiếng Trung. Tiếng Bồ Đào Nha cũng là nhóm "khác" (không nhận nhầm
thành tiếng Tây Ban Nha / tiếng Pháp); tiếng Hà Lan cũng vậy (không nhận nhầm thành tiếng Đức).

Ngôn ngữ trả lời (notebooks.answer_lang, menu Tuỳ chỉnh → Ngôn ngữ trả lời):
- "auto" (Mặc định): theo ngôn ngữ của câu hỏi; Studio (không có câu hỏi) theo ngôn ngữ chính của tài liệu.
- "vi" / "en" / "fr" / "zh" / "es" / "de": luôn trả lời bằng ngôn ngữ đó, dù hỏi bằng tiếng nào hay tài liệu viết bằng tiếng nào.
"""

# i18n-ignore-file: hư từ / tên ngôn ngữ dùng để nhận diện và để viết prompt cho AI, không hiện lên giao diện.

from __future__ import annotations

import re
import sqlite3
import unicodedata

LANGS = ("vi", "en", "fr", "zh", "es", "de")
ANSWER_LANGS = ("auto", *LANGS)
# Tên ngôn ngữ trong prompt (prompt viết bằng tiếng Việt) và tên tự gọi (để AI không nhầm).
PROMPT_NAMES = {"vi": "tiếng Việt", "en": "tiếng Anh (English)", "fr": "tiếng Pháp (français)",
                "zh": "tiếng Trung giản thể (简体中文)", "es": "tiếng Tây Ban Nha (español)",
                "de": "tiếng Đức (Deutsch)"}
NATIVE_NAMES = {"vi": "Tiếng Việt", "en": "English", "fr": "Français", "zh": "简体中文", "es": "Español",
                "de": "Deutsch"}

DOC_SAMPLE_CHARS = 20_000   # đọc chừng này ký tự đầu nguồn để đoán ngôn ngữ (đủ, không chậm với sách dài)
DOC_MAJORITY = 0.6          # một ngôn ngữ chiếm >= 60% số ký tự các nguồn thì là ngôn ngữ chính của notebook
# Cùng một nội dung, bản tiếng Trung ít ký tự hơn chừng 3 lần (mỗi chữ Hán ~ một từ): khi so tỉ lệ giữa các nguồn,
# một ký tự của nguồn tiếng Trung tính bằng chừng này ký tự chữ Latin.
ZH_CHAR_WEIGHT = 3

_FR_LETTERS = set("àâæçéèêëîïôœùûüÿ")
# Chữ có dấu CHỈ tiếng Việt mới có (ă đ ơ ư, dấu hỏi, dấu nặng, dấu ngã trên e i u y, dấu kép như ấ ặ ở...): điểm mạnh.
# Chữ có dấu tiếng Việt dùng chung với tiếng khác (á í ó ú ý ì ò ã õ - Tây Ban Nha, Bồ Đào Nha, Ý...): điểm nhẹ.
_VI_ALL = {
    c
    for base in "aăâeêioôơuưy"
    for tone in ("", "\u0300", "\u0301", "\u0303", "\u0309", "\u0323")
    if (c := unicodedata.normalize("NFC", base + tone)) not in _FR_LETTERS and not c.isascii()
} | {"đ"}
_VI_SHARED = set("áíóúýìòỳãõ")
_VI_MARKS = _VI_ALL - _VI_SHARED
_FR_MARKS = {"ç", "œ", "æ", "ë", "î", "ï", "û", "ÿ", "«", "»"}
# Dấu hiệu tiếng Tây Ban Nha (hay bị nhầm với tiếng Pháp vì chung "de", "que"...) và tiếng Bồ Đào Nha (nhóm "khác").
_ES_MARKS = {"ñ", "¿", "¡"}
_PT_MARKS = {"ã", "õ"}
# Tiếng Đức: ß chỉ tiếng Đức mới có (điểm mạnh); ä ö ü dùng chung với tiếng Thuỵ Điển, Phần Lan, Thổ Nhĩ Kỳ, Hungary...
# (điểm nhẹ, hư từ quyết định). ü rất hiếm trong tiếng Pháp ("capharnaüm") nên không còn tính cho tiếng Pháp.
_DE_MARKS = {"ß"}
_DE_SHARED = {"ä", "ö", "ü"}
# Chữ của tiếng Bắc Âu (nhóm "khác"): tiếng Thuỵ Điển có ä ö như tiếng Đức nhưng còn å.
_NORDIC_MARKS = {"å", "ø"}

# Chữ viết Đông Á. Chữ Hán: mỗi chữ ~ một từ -> 1 điểm cho tiếng Trung. Kana (tiếng Nhật luôn có, tiếng Trung gần như
# không bao giờ) / Hangul: điểm nặng cho nhóm "khác", để văn bản tiếng Nhật (chữ Hán + kana) không thành tiếng Trung.
_HAN_RANGES = ((0x4E00, 0x9FFF), (0x3400, 0x4DBF), (0xF900, 0xFAFF), (0x20000, 0x2FA1F))
_KANA_RANGES = ((0x3040, 0x30FF), (0x31F0, 0x31FF), (0xFF66, 0xFF9F))
_HANGUL_RANGES = ((0xAC00, 0xD7AF), (0x1100, 0x11FF), (0x3130, 0x318F))
_KANA_WEIGHT = 5.0

def _in(ranges: tuple[tuple[int, int], ...], cp: int) -> bool:
    return any(lo <= cp <= hi for lo, hi in ranges)

# Hư từ hay gặp (đã bỏ dấu, viết thường). Từ trùng giữa các tiếng (vd. "la", "the", "de") chỉ được nửa điểm.
_WORDS = {
    "vi": set(
        "la cua va cac nhung co duoc cho voi trong nay khong gi nao sao bao nhieu nhu the thi mot ve den tu de khi "
        "da se dang nguoi chuong phan tom tat noi ai o ra len cung rat lai hay hoac neu vi tai giup toi minh ban "
        "hoi xin biet chi tiet y nghia nhan vat chu de bai muc dieu giai thich liet ke so sanh phan tich danh gia "
        "nhung gi bao gio o dau".split()),
    "en": set(
        "the and of to is are was were what how why which who whom does do did in on with for this that these those "
        "about can could you your please tell me my it its be been have has an from by as at or not there their they "
        "he she we will would should when where explain summarize summary chapter list give".split()),
    "fr": set(
        "le la les des du de un une et est sont que qui quoi quel quelle quels quelles comment pourquoi dans pour "
        "avec sur ce cette ces au aux il elle ils elles je vous nous pas plus ou mais donc par son sa ses leur leurs "
        "mon ma mes se ne en y ete etre avoir ont etait c qu l j parle resume resumer chapitre expliquer "
        "personnage personnages livre partie premiere deuxieme troisieme stp".split()),
    "es": set(
        "el los las del de la que y en por con una un es lo al como pero muy esta este estos estas esa ese eso "
        "trata cual cuales donde porque por para se su sus le les no hay son fue era ser sobre entre tambien "
        "puede pueden tiene tienen dice segun cuando quien quienes cuanto cuantos capitulo resumen resumir "
        "explica explicar personaje personajes libro parte idea principal usted ustedes".split()),
    # Tiếng Đức (đã bỏ dấu: "für" -> "fur", "über" -> "uber", "erkläre" -> "erklare"; ß giữ nguyên). Không có "da"
    # (= "đã" gõ không dấu); "den", "es", "des", "du", "was", "in", "an"... trùng tiếng khác nên chỉ được nửa điểm.
    "de": set(
        "der die das den dem des ein eine einen einem einer eines und oder aber nicht kein keine ist sind war waren "
        "wird werden wurde wurden hat haben hatte hatten sein seine ihre ihr ich du er sie es wir mit von vom zu zum "
        "zur im ins auf fur uber unter nach bei beim aus durch gegen ohne um als wie was wer wo wann warum wieso "
        "weshalb welche welcher welches welchen auch noch nur schon sehr mehr kann konnen muss mussen soll sollte "
        "dass daß sich diese dieser dieses diesem diesen man dann denn doch wenn weil ob gibt geht worum bitte "
        "kapitel abschnitt teil buch zusammenfassung zusammenfassen fasse erklare erklaren beschreibe hauptfigur "
        "figur figuren erste ersten zweite zweiten dritte dritten".split()),
    # Bồ Đào Nha: không phải ngôn ngữ trả lời, chỉ để khỏi nhận nhầm thành tiếng Tây Ban Nha / tiếng Pháp.
    "pt": set(
        "um uma os da dos das em na no nao sao mais voce voces isso essa esse ele ela eles elas tambem entao muito "
        "pelo pela ao aos diz seu sua quais qual onde capitulo resumo livro personagem para que como por".split()),
    # Hà Lan: không phải ngôn ngữ trả lời, chỉ để khỏi nhận nhầm thành tiếng Đức ("die", "er", "als", "was"...).
    "nl": set(
        "de het een van en is niet dat op te zijn voor met aan ook maar wordt worden werd hij zij wij naar uit bij "
        "over door als wat hoe waarom welke wie waar deze dit die er kan moet hebben heeft geen hoofdstuk deel boek "
        "samenvatting".split()),
    # Thuỵ Điển / Na Uy / Đan Mạch: nhóm "khác", để văn bản có ä ö không bị nhận nhầm thành tiếng Đức.
    "sv": set(
        "och att det som en ett är ar var för for med på pa inte av till om har jag han hon vi ni sig men så sa kan "
        "ska skulle från fran vid efter eller också ocksa og ikke af til er med".split()),
}
_COUNTS: dict[str, int] = {}
for _lang, _ws in _WORDS.items():
    for _w in _ws:
        _COUNTS[_w] = _COUNTS.get(_w, 0) + 1

_TOKEN = re.compile(r"\w+", re.UNICODE)

# Câu hỏi tiếng Đức rất ngắn, không có ä ö ü ß ("sind Hunde erlaubt?", "Zusammenfassung"): chỉ một hư từ nên chưa đủ
# điểm. Vẫn nhận là tiếng Đức nếu có ít nhất một từ CHẮC CHẮN là tiếng Đức (chỉ tiếng Đức có trong _WORDS, không thể là
# một âm tiết tiếng Việt gõ không dấu như "hat" = hát, "den" = đến, "mit" = mít, không trùng từ tiếng Anh / Pháp hay
# gặp như "war", "man", "sein") và không có dấu hiệu của ngôn ngữ nào khác.
_VI_SYLLABLE = re.compile(r"^(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnprstvx])?[aeiouy]{1,3}"
                          r"(?:ng|nh|ch|[cmnpt])?$")
_DE_SURE = (frozenset(w for w in _WORDS["de"] if _COUNTS[w] == 1 and not _VI_SYLLABLE.match(w))
            - {"war", "man", "sein", "fur", "uber"})


def _fold(word: str) -> str:
    word = unicodedata.normalize("NFD", word.replace("đ", "d"))
    return "".join(ch for ch in word if not unicodedata.combining(ch))


def scores(text: str) -> dict[str, float]:
    """Điểm của từng ngôn ngữ cho một đoạn văn bản (càng cao càng giống).

    Ngoài LANGS còn các nhóm "khác" (không phải ngôn ngữ trả lời, chỉ để khỏi nhận nhầm): "pt" = Bồ Đào Nha,
    "nl" = Hà Lan, "sv" = Bắc Âu, "cjk" = tiếng Nhật / tiếng Hàn."""
    out = {lang: 0.0 for lang in _WORDS}
    out["zh"] = 0.0
    out["cjk"] = 0.0
    text = unicodedata.normalize("NFC", text.lower())
    for ch in text:
        cp = ord(ch)
        # (Chữ Việt có dấu nằm ở U+1E00-1EFF, cũng >= 0x1100: chỉ bỏ qua khi đúng là chữ Đông Á.)
        if cp >= 0x1100 and _in(_HAN_RANGES, cp):
            out["zh"] += 1.0
        elif cp >= 0x1100 and (_in(_KANA_RANGES, cp) or _in(_HANGUL_RANGES, cp)):
            out["cjk"] += _KANA_WEIGHT
        elif ch in _ES_MARKS:
            out["es"] += 1.5
        elif ch in _PT_MARKS:
            out["pt"] += 1.5
        elif ch in _DE_MARKS:
            out["de"] += 1.5
        elif ch in _DE_SHARED:
            out["de"] += 0.3
        elif ch in _NORDIC_MARKS:
            out["sv"] += 1.5
        elif ch in _VI_MARKS:
            out["vi"] += 1.5
        elif ch in _VI_SHARED:
            out["vi"] += 0.3
        elif ch in _FR_MARKS:
            out["fr"] += 1.5
    for tok in _TOKEN.findall(text):
        w = _fold(tok)
        n = _COUNTS.get(w)
        if not n:
            continue
        for lang, words in _WORDS.items():
            if w in words:
                out[lang] += 1.0 / n
    return out


def detect(text: str | None, *, min_score: float = 1.5) -> str | None:
    """"vi" / "en" / "fr" / "zh" / "es" / "de", hoặc None khi quá ngắn / không rõ / là ngôn ngữ khác."""
    if not text or not text.strip():
        return None
    s = scores(text)
    ranked = sorted(s.items(), key=lambda kv: -kv[1])
    (best, top), (_, second) = ranked[0], ranked[1]
    if best not in LANGS or top < min_score or top < second * 1.4:
        if best == "de" and second == 0 and any(_fold(t) in _DE_SURE for t in _TOKEN.findall(text.lower())):
            return "de"
        return None
    return best


def detect_doc(text: str | None) -> str:
    """Ngôn ngữ chính của một tài liệu: "vi" / "en" / "fr" / "zh" / "es" / "de", "" = ngôn ngữ khác hoặc không rõ (giá trị sources.doc_lang)."""
    if not text:
        return ""
    sample = text[:DOC_SAMPLE_CHARS]
    s = scores(sample)
    # Chữ Hán / kana không cách nhau bằng dấu cách: mỗi chữ tính là một từ (thay cho cả cụm \w+ liền nhau).
    words = max(len(_TOKEN.findall(sample)) + int(s["zh"] + s["cjk"] / _KANA_WEIGHT), 1)
    best = max(s, key=s.get)
    # Tài liệu thật có hư từ dày đặc (~20-40% số từ); dưới 5% là ngôn ngữ khác (Nga, Ý, Ả Rập...).
    if s[best] < max(3.0, words * 0.05):
        return ""
    second = max(v for k, v in s.items() if k != best)
    return best if best in LANGS and s[best] >= second * 1.4 else ""


# ------------------------------------------------------------------ notebook

def notebook_answer_lang(conn: sqlite3.Connection, notebook_id: str) -> str:
    """Thiết lập "Ngôn ngữ trả lời" của notebook: auto / vi / en / fr / zh / es / de."""
    row = conn.execute("SELECT answer_lang FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    value = row[0] if row else None
    return value if value in ANSWER_LANGS else "auto"


def _backfill(conn: sqlite3.Connection, notebook_id: str) -> None:
    rows = conn.execute("SELECT id FROM sources WHERE notebook_id = ? AND status = 'ready' AND doc_lang IS NULL",
                        (notebook_id,)).fetchall()
    for (sid,) in rows:
        row = conn.execute("SELECT substr(text, 1, ?) FROM source_contents WHERE source_id = ?",
                           (DOC_SAMPLE_CHARS, sid)).fetchone()
        with conn:
            conn.execute("UPDATE sources SET doc_lang = ? WHERE id = ?", (detect_doc(row[0] if row else ""), sid))


def notebook_doc_lang(conn: sqlite3.Connection, notebook_id: str) -> str | None:
    """Ngôn ngữ chính của các nguồn đang bật (vi / en / fr / zh / es / de), None khi trộn nhiều tiếng hoặc chưa có nguồn."""
    _backfill(conn, notebook_id)
    weight: dict[str, int] = {}
    total = 0
    for lang, chars in conn.execute(
            "SELECT doc_lang, COALESCE(char_count, 0) FROM sources"
            " WHERE notebook_id = ? AND status = 'ready' AND enabled = 1", (notebook_id,)):
        if lang == "zh":
            chars *= ZH_CHAR_WEIGHT
        total += chars
        if lang:
            weight[lang] = weight.get(lang, 0) + chars
    if not total or not weight:
        return None
    best = max(weight, key=weight.get)
    return best if weight[best] >= total * DOC_MAJORITY else None


def effective_lang(setting: str | None, question: str | None = None, doc_lang: str | None = None) -> str | None:
    """Ngôn ngữ thực sự dùng cho một câu trả lời / một kết quả Studio.

    Thiết lập cố định -> ngôn ngữ đó. "auto" -> ngôn ngữ của câu hỏi; không có câu hỏi (Studio) hoặc không đoán được
    -> ngôn ngữ chính của tài liệu; vẫn không rõ -> None (để AI tự theo ngôn ngữ của câu hỏi / tài liệu).
    """
    if setting in LANGS:
        return setting
    return detect(question) or doc_lang or None


__all__ = ["ANSWER_LANGS", "LANGS", "NATIVE_NAMES", "PROMPT_NAMES", "detect", "detect_doc", "effective_lang",
           "notebook_answer_lang", "notebook_doc_lang", "scores"]
