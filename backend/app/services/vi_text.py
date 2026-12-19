"""Xử lý văn bản cho tìm kiếm theo từ khoá: tiếng Việt, tiếng Anh, tiếng Pháp.

Hai dạng văn bản được đánh chỉ mục (xem migration 003):
- chunks.content  -> chunks_fts_exact: giữ dấu ("bán" khác "bàn") để xếp hạng chính xác.
- chunks.search_text -> chunks_fts:    bỏ dấu ("ban" khớp mọi biến thể) để không bỏ sót,
  khi người dùng gõ không dấu hoặc gõ sai dấu (tiếng Pháp cũng vậy: "eleve" khớp "élève", "francais" khớp
  "français"). Chữ ghép œ / æ của tiếng Pháp không phải "chữ + dấu" nên được tự tách: "cœur" -> "coeur"
  (migration 023 viết lại search_text cũ).

Câu hỏi (query_terms, word_variants):
- Hư từ / từ để hỏi bị bỏ theo NGÔN NGỮ của câu hỏi (services/langdetect): "le", "du", "de" là hư từ tiếng Pháp
  nhưng là "lê", "du lịch", "đề" khi gõ tiếng Việt không dấu; "an", "me", "can" là hư từ tiếng Anh nhưng là
  "an toàn", "mẹ", "cần" trong tiếng Việt -> chỉ bỏ khi câu hỏi đúng là tiếng đó.
- Mạo từ / đại từ rút gọn của tiếng Pháp ("l'école", "qu'est-ce", "d’eau") và đuôi rút gọn tiếng Anh ("what's",
  "don't") được tách riêng và bỏ.
- Tiếng Anh / Pháp có số nhiều (tiếng Việt thì không): từ trong câu hỏi được tìm thêm dạng số ít / số nhiều
  ("policy" <-> "policies", "tax" <-> "taxes", "social" <-> "sociaux", "bureau" <-> "bureaux").
"""

# i18n-ignore-file: chữ ở đây là bảng bỏ dấu, từ dừng và quy tắc số nhiều dùng cho tìm kiếm, không hiện lên giao diện.

from __future__ import annotations

import re
import unicodedata

# FTS5 "remove_diacritics 2" bỏ được dấu thanh/dấu mũ, nhưng "đ" là một chữ
# cái riêng (U+0111) chứ không phải "d" + dấu, nên phải tự đổi. Tương tự chữ ghép tiếng Pháp œ / æ ("cœur",
# "ex æquo") - người dùng thường gõ "coeur". Dấu nháy dạng chữ cái (U+02BC "lʼécole") bị FTS coi là một phần của
# từ -> đổi về dấu nháy thường để "école" tách ra được.
_D_MAP = str.maketrans({"đ": "d", "Đ": "D", "œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE", "\u02bc": "'"})
# Câu hỏi: các kiểu dấu nháy (’ ‘ ʼ ´ ` ′) đều quy về "'" trước khi tách từ.
_APOSTROPHES = str.maketrans({c: "'" for c in "\u2019\u2018\u02bc\u00b4`\u2032"})

# Dấu thanh tiếng Việt ở dạng tổ hợp (NFD): huyền, sắc, ngã, hỏi, nặng.
_TONES = "̣̀́̃̉"
_TONE_SET = frozenset(_TONES)
# Dấu chỉ tiếng Việt mới có (NFD): hỏi, nặng, móc (ơ ư), trăng (ă) - cùng với "đ" là đủ biết câu tiếng Việt.
_VI_ONLY_MARKS = frozenset("\u0309\u0323\u031b\u0306")
# Vần mà vị trí dấu thanh có hai cách viết: "hoà/hòa", "khoẻ/khỏe", "thuỷ/thủy".
_FLEX_RHYME = re.compile(r"(?:^|[^q])(oa|oe|uy)$")

# Từ của câu hỏi: mạo từ / đại từ rút gọn tiếng Pháp ("l'", "qu'", "jusqu'") và đuôi rút gọn tiếng Anh ("'s",
# "'t", "'re"...) là một "từ" riêng (luôn là hư từ), còn lại là chuỗi chữ / số.
_WORD = re.compile(
    r"(?<!\w)(?:jusqu|lorsqu|puisqu|quoiqu|presqu|qu|[cdjlmnst])'(?=\w)"
    r"|(?<=\w)'(?:s|t|re|ve|ll|d|m)(?!\w)"
    r"|\w+",
    re.UNICODE,
)

# Hư từ / từ để hỏi hay gặp trong câu hỏi, gần như không giúp tìm đúng đoạn. Chỉ bỏ khi câu hỏi còn từ khác
# (xem query_terms). Mỗi tiếng một danh sách; xem _CONTENT cho những từ trùng với từ có nghĩa của tiếng khác.
_STOP_VI = frozenset(
    """
    là của và các những có được cho với trong này đó kia thì mà một về từ để khi đã sẽ đang
    nào gì ai sao bao nhiêu hãy giúp tôi mình bạn em anh chị ơi ở theo như hay hoặc nhé ạ
    vậy thế cái rất lại cũng nữa chỉ thôi nhỉ à ừ vào ra lên xuống bị do nên vì nếu tại
    hỏi xin cho_biết
    """.split()
)
# Danh sách tiếng Anh trước khi có tiếng Pháp (giữ nguyên cách xử lý câu hỏi không rõ ngôn ngữ).
_STOP_EN_LEGACY = frozenset(
    """
    the a an of and or to in on at for with by from is are was were be been this that these
    those it its as what which who whom how why when where do does did can could please
    tell me about
    """.split()
)
_STOP_EN = _STOP_EN_LEGACY | frozenset(
    """
    i my mine you your yours we our ours us they them their theirs he him his she her hers there here
    have has had having will would shall should may might must not no yes am being into onto than then
    so such any some each also just very much many if whether while whose
    doesn isn aren wasn weren didn hasn haven hadn couldn wouldn shouldn won don
    explain describe define summarize summarise give mean means kindly
    's 't 're 've 'll 'd 'm
    u r ur pls plz abt thx
    """.split()
)
_STOP_FR = frozenset(
    """
    le la les un une des du de au aux et ou où est sont était étaient etait etaient être etre
    a à ai as avons avez ont avait avaient que qui quoi quel quelle quels quelles comment pourquoi
    combien quand dans pour avec sur sous par ce cet cette ces ça ca cela ceci il elle ils elles on je tu te
    vous nous me moi toi lui leur leurs se sa son ses mon ma mes ton ta tes notre nos votre vos ne pas
    plus y en mais donc car si dont lequel laquelle lesquels lesquelles là t tout tous toute toutes
    très tres aussi chez voici voilà voila agit
    parle parler parlez explique expliquer expliquez résume résumer résumez resume resumer resumez
    décris décrire décrivez decris decrire decrivez dis dire dites peux pouvez puis veux voudrais
    plaît plait merci
    l' d' j' n' s' c' m' t' qu' jusqu' lorsqu' puisqu' quoiqu' presqu'
    pq pk qd ds pr svp stp stv koi ke tt tjs bcp qqch qqn cad jsp mtn
    """.split()
)
# Hư từ của một tiếng nhưng là từ CÓ NGHĨA ở tiếng kia (nhất là tiếng Việt gõ không dấu): không bỏ khi câu hỏi
# thuộc tiếng ấy. "an toan" = an toàn, "me" = mẹ, "can" = cần, "y te" = y tế, "du lich" = du lịch, "que" = quê;
# tiếng Anh: "AI", "comment", "plus", "car", "son", "resume"; tiếng Pháp: "an" (năm), "or" (vàng).
_CONTENT = {
    "vi": frozenset(
        """
        an me to in be can on the no so am my he may not than don u
        le la de du que qui tu te se sa son si ma mon ton ta ne y au ca moi toi lui ke tt
        """.split()),
    "en": frozenset("ai comment plus car son resume dire hay ra t".split()),
    "fr": frozenset("an or".split()),
}
_ALL_STOP = _STOP_VI | _STOP_EN | _STOP_FR
_STOP_BY_LANG = {
    "vi": _STOP_VI | (_ALL_STOP - _CONTENT["vi"]),
    "en": _STOP_EN | (_ALL_STOP - _CONTENT["en"]),
    "fr": _STOP_FR | (_ALL_STOP - _CONTENT["fr"]),
}
# Không rõ ngôn ngữ (câu quá ngắn): như trước đây (Việt + Anh) cộng các hư từ không trùng từ có nghĩa nào.
STOPWORDS = _STOP_VI | _STOP_EN_LEGACY | (_ALL_STOP - _CONTENT["vi"] - _CONTENT["en"] - _CONTENT["fr"])


def normalize(text: str) -> str:
    """Chuẩn hoá NFC: văn bản copy từ PDF/Word hay dùng dạng tổ hợp (NFD)."""
    return unicodedata.normalize("NFC", text)


def to_search_text(text: str) -> str:
    """Văn bản cho chỉ mục không dấu (và để chuẩn hoá câu truy vấn tương ứng).

    NFKC gộp các ký tự "tương thích" về dạng thường: chữ ghép "ﬁ" -> "fi" (hay gặp
    trong PDF), chữ số toàn khổ "１２" -> "12"... rồi đổi đ -> d, œ -> oe, æ -> ae.
    """
    return unicodedata.normalize("NFKC", text).translate(_D_MAP)


def chunk_search_text(heading: str | None, content: str) -> str:
    """Giá trị cột chunks.search_text: kèm tiêu đề mục để tìm theo tên mục cũng ra."""
    if heading and heading not in content[: len(heading) + 20]:
        content = f"{heading}\n{content}"
    return to_search_text(content)


def has_diacritics(text: str) -> bool:
    """Câu có chữ tiếng Việt có dấu (hoặc đ) hay không."""
    for ch in unicodedata.normalize("NFD", text):
        if unicodedata.combining(ch) or ch in "đĐ":
            return True
    return False


def tone_variants(word: str) -> set[str]:
    """Các cách đặt dấu thanh tương đương của một âm tiết (kiểu cũ và kiểu mới).

    "hoà" -> {"hoà", "hòa"}; "thủy" -> {"thủy", "thuỷ"}; "hoàng" -> {"hoàng"}.
    """
    word = normalize(word)
    decomposed = unicodedata.normalize("NFD", word)
    tones = [ch for ch in decomposed if ch in _TONE_SET]
    if len(tones) != 1:
        return {word}
    base = normalize("".join(ch for ch in decomposed if ch not in _TONE_SET))
    if not _FLEX_RHYME.search(base.lower()):
        return {word}
    tone = tones[0]
    # Đặt dấu lên nguyên âm áp chót (kiểu cũ: hòa) hoặc nguyên âm cuối (kiểu mới: hoà).
    old_style = base[:-2] + base[-2] + tone + base[-1]
    new_style = base[:-1] + base[-1] + tone
    return {word, normalize(old_style), normalize(new_style)}


def tokenize(text: str) -> list[str]:
    """Tách từ (âm tiết) của câu truy vấn, đã chuẩn hoá NFC và viết thường.

    "l'école" -> ["l'", "école"]; "what's" -> ["what", "'s"] (phần rút gọn là một từ riêng, luôn là hư từ)."""
    text = normalize(text).lower().translate(_APOSTROPHES)
    return [m.group(0) for m in _WORD.finditer(text)]

# ------------------------------------------------------------------ ngôn ngữ của câu hỏi


def query_lang(text: str) -> str | None:
    """Ngôn ngữ của câu hỏi: "vi" / "en" / "fr", None khi không rõ (câu quá ngắn, toàn danh từ...).

    Câu có dấu chỉ tiếng Việt mới có (hỏi, nặng, ơ, ư, ă, đ) là tiếng Việt dù quá ngắn để đoán theo hư từ."""
    from .langdetect import detect  # noqa: PLC0415 - langdetect không phụ thuộc module này

    lang = detect(text)
    if lang is None and any(ch in _VI_ONLY_MARKS or ch in "đĐ" for ch in unicodedata.normalize("NFD", text)):
        return "vi"
    return lang


def stopwords(lang: str | None) -> frozenset[str]:
    """Hư từ được bỏ khỏi câu hỏi viết bằng tiếng lang (None = không rõ)."""
    return _STOP_BY_LANG.get(lang or "", STOPWORDS)


def query_terms(text: str, lang: str | None = "auto") -> list[str]:
    """Các âm tiết / từ có nghĩa trong câu hỏi, giữ thứ tự, bỏ hư từ (nếu còn từ khác).

    lang: ngôn ngữ của câu hỏi ("auto" = tự đoán, None = không rõ)."""
    if lang == "auto":
        lang = query_lang(text)
    stop = stopwords(lang)
    words = [w for w in tokenize(text) if w.replace("_", "").replace("'", "")]
    content = [w for w in words if w not in stop]
    return content or [w for w in words if "'" not in w] or words

# ------------------------------------------------------------------ số ít / số nhiều (tiếng Anh, tiếng Pháp)


# Âm tiết tiếng Việt (đã bỏ dấu): phụ âm đầu + nguyên âm (1-3 chữ) + phụ âm cuối. Câu hỏi không rõ ngôn ngữ: từ
# có dạng này có thể là tiếng Việt gõ không dấu ("ban", "can", "tin") -> không thêm dạng số nhiều.
_VI_SYLLABLE = re.compile(r"^(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnprstvx])?[aeiouy]{1,3}(?:ng|nh|ch|[cmnpt])?$")
_EN_IRREGULAR = {
    "child": "children", "man": "men", "woman": "women", "person": "people", "foot": "feet", "tooth": "teeth",
    "mouse": "mice", "goose": "geese", "criterion": "criteria", "phenomenon": "phenomena", "analysis": "analyses",
    "thesis": "theses", "crisis": "crises", "hypothesis": "hypotheses", "basis": "bases", "diagnosis": "diagnoses",
    "synthesis": "syntheses", "datum": "data", "medium": "media", "bacterium": "bacteria", "curriculum": "curricula",
    "index": "indices", "appendix": "appendices", "matrix": "matrices", "leaf": "leaves", "life": "lives",
    "wife": "wives", "knife": "knives", "half": "halves", "self": "selves", "wolf": "wolves", "shelf": "shelves",
    "thief": "thieves", "calf": "calves", "loaf": "loaves",
}
_EN_IRREGULAR_REV = {v: k for k, v in _EN_IRREGULAR.items()}
# Từ tận cùng bằng "s" nhưng không phải số nhiều (hoặc bỏ "s" thành từ khác nghĩa).
_EN_NOT_PLURAL = frozenset(
    "news series species means physics mathematics economics politics ethics lens bias gas atlas canvas chaos "
    "always perhaps towards afterwards sometimes whereas thus plus yes this its his hers ours yours theirs "
    "was has does is us".split())
_FR_NOT_PLURAL = frozenset(
    "fois temps corps pays mois prix poids bras dos cas os avis repas souris tapis permis procès succès accès "
    "progrès intérêts paris plus sous dans sans vers après depuis jamais toujours alors puis mais tres très "
    "fils gens moins".split())


def _en_variants(w: str) -> set[str]:
    out: set[str] = set()
    if w in _EN_IRREGULAR:
        out.add(_EN_IRREGULAR[w])
    if w in _EN_IRREGULAR_REV:
        out.add(_EN_IRREGULAR_REV[w])
    if w in _EN_NOT_PLURAL:
        return out
    if w.endswith(("ss", "us")):
        out.add(w + "es")                                 # class -> classes, bus -> buses
    elif w.endswith("is") and len(w) >= 5:
        out.add(w[:-2] + "es")                            # analysis -> analyses, crisis -> crises
    elif w.endswith("s") and len(w) >= 4:
        # số nhiều -> số ít: policies -> policy, taxes -> tax, churches -> church, cars -> car
        if w.endswith("ies") and len(w) >= 5:
            out.add(w[:-3] + "y")
        if w.endswith("es") and w[:-2].endswith(("s", "x", "z", "ch", "sh", "o")):
            out.add(w[:-2])
        out.add(w[:-1])
    elif not w.endswith("s"):
        # số ít -> số nhiều
        if w.endswith("y") and len(w) >= 3 and w[-2] not in "aeiou":
            out.add(w[:-1] + "ies")
        elif w.endswith(("x", "z", "ch", "sh")):
            out.add(w + "es")
        elif w.endswith("o"):
            out.update((w + "s", w + "es"))
        else:
            out.add(w + "s")
    return out


def _fr_variants(w: str) -> set[str]:
    out: set[str] = set()
    if w in _FR_NOT_PLURAL or len(w) < 3:
        return out
    if w.endswith("aux") and len(w) >= 5:
        # sociaux -> social, travaux -> travail, bureaux -> bureau, tuyaux -> tuyau
        out.update((w[:-3] + "al", w[:-3] + "ail", w[:-1]))
    elif w.endswith(("eux", "oux")) and len(w) >= 4:
        out.add(w[:-1])                                   # jeux -> jeu, genoux -> genou
    elif w.endswith("s") and len(w) >= 4 and not w.endswith("ss"):
        out.add(w[:-1])                                   # élèves -> élève, lois -> loi
    elif not w.endswith(("s", "x", "z")):
        if w.endswith("al"):
            out.update((w[:-2] + "aux", w + "s"))         # social -> sociaux, festival -> festivals
        elif w.endswith("ail"):
            out.update((w[:-3] + "aux", w + "s"))         # travail -> travaux, détail -> détails
        elif w.endswith(("au", "eu")):
            out.update((w + "x", w + "s"))                # bureau -> bureaux, jeu -> jeux, pneu -> pneus
        elif w.endswith("ou"):
            out.update((w + "s", w + "x"))                # trou -> trous, genou -> genoux
        else:
            out.add(w + "s")
    return out


# Không thêm dạng giống đực / giống cái của tính từ tiếng Pháp (social / sociale, public / publique): giống đi theo
# danh từ mà người hỏi thường dùng lại đúng danh từ của tài liệu; đo trên bộ câu hỏi mẫu chỉ thêm nhiễu ("bien
# public" kéo theo "dette publique"). Từ không có trong notebook vẫn được cứu bằng _rescue (retrieval/lexical.py).
# Viết tắt hay gặp trong câu hỏi (tiếng Việt có AI lo phần viết tắt / tiếng lóng, xem chat/prompts.py).
_ABBREV = {
    "en": {"govt": "government", "gov": "government", "dept": "department", "info": "information",
           "mgmt": "management", "intl": "international", "natl": "national", "approx": "approximately",
           "avg": "average", "max": "maximum", "univ": "university", "env": "environment", "dev": "development",
           "admin": "administration", "stats": "statistics", "econ": "economy", "edu": "education",
           "ref": "reference", "doc": "document", "docs": "documents", "yr": "year", "yrs": "years",
           "qty": "quantity", "amt": "amount", "pic": "picture", "pics": "pictures"},
    "fr": {"gouv": "gouvernement", "pb": "problème", "pbs": "problèmes", "info": "information",
           "infos": "informations", "dev": "développement", "admin": "administration", "stat": "statistique",
           "stats": "statistiques", "env": "environnement", "nb": "nombre", "tps": "temps", "svt": "souvent",
           "qte": "quantité", "qté": "quantité", "doc": "document", "docs": "documents", "max": "maximum",
           "prof": "professeur", "profs": "professeurs", "eco": "économie", "éco": "économie"},
}


def word_variants(word: str, lang: str | None) -> set[str]:
    """Dạng khác của một từ trong câu hỏi (không gồm chính nó), theo ngôn ngữ của câu hỏi: số ít / số nhiều, từ đầy
    đủ của từ viết tắt ("govt" -> government, "pb" -> problème).

    Tiếng Việt: không có. Không rõ ngôn ngữ: thử cả quy tắc Anh và Pháp, trừ từ có dạng một âm tiết tiếng Việt
    (có thể là tiếng Việt gõ không dấu). Số ít / số nhiều chỉ áp dụng cho từ toàn chữ cái, dài >= 3."""
    w = normalize(word).lower()
    if lang == "vi" or (lang not in ("en", "fr") and looks_vietnamese(w)):
        return set()
    langs = (lang,) if lang in ("en", "fr") else ("en", "fr")
    out = {_ABBREV[x][w] for x in langs if w in _ABBREV[x]}
    if len(w) >= 3 and w.isalpha():
        if "en" in langs:
            out |= _en_variants(w)
        if "fr" in langs:
            out |= _fr_variants(w)
    out.discard(w)
    return out


def fold_term(text: str) -> str:
    """Dạng một từ trong chỉ mục không dấu (từ vựng của chunks_fts): viết thường, bỏ dấu, đ -> d, œ -> oe."""
    text = unicodedata.normalize("NFD", to_search_text(text).lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def looks_vietnamese(word: str) -> bool:
    """Từ có dạng MỘT âm tiết tiếng Việt (đã bỏ dấu): "ban", "nguyen", "chuong" -> True; "policy", "tarif" -> False."""
    return bool(_VI_SYLLABLE.match(fold_term(word)))
