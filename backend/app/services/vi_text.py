"""Xử lý văn bản cho tìm kiếm theo từ khoá: tiếng Việt, tiếng Anh, tiếng Pháp, tiếng Tây Ban Nha, tiếng Trung, tiếng Đức.

Hai dạng văn bản được đánh chỉ mục (xem migration 003):
- chunks.content  -> chunks_fts_exact: giữ dấu ("bán" khác "bàn") để xếp hạng chính xác.
- chunks.search_text -> chunks_fts:    bỏ dấu ("ban" khớp mọi biến thể) để không bỏ sót,
  khi người dùng gõ không dấu hoặc gõ sai dấu (tiếng Pháp cũng vậy: "eleve" khớp "élève", "francais" khớp
  "français"). Chữ ghép œ / æ của tiếng Pháp không phải "chữ + dấu" nên được tự tách: "cœur" -> "coeur"
  (migration 023 viết lại search_text cũ). Tiếng Đức: ä ö ü là chữ + dấu nên tự bỏ dấu ("Bucher" khớp "Bücher");
  ß / ẞ thì không, nên được đổi thành "ss" ("Straße" = "Strasse", cách viết Thuỵ Sĩ; migration 031).

Câu hỏi (query_terms, word_variants):
- Hư từ / từ để hỏi bị bỏ theo NGÔN NGỮ của câu hỏi (services/langdetect): "le", "du", "de" là hư từ tiếng Pháp
  nhưng là "lê", "du lịch", "đề" khi gõ tiếng Việt không dấu; "an", "me", "can" là hư từ tiếng Anh nhưng là
  "an toàn", "mẹ", "cần" trong tiếng Việt -> chỉ bỏ khi câu hỏi đúng là tiếng đó.
- Mạo từ / đại từ rút gọn của tiếng Pháp ("l'école", "qu'est-ce", "d’eau") và đuôi rút gọn tiếng Anh ("what's",
  "don't") được tách riêng và bỏ.
- Tiếng Anh / Pháp / Tây Ban Nha / Đức có số nhiều (tiếng Việt thì không): từ trong câu hỏi được tìm thêm dạng số ít /
  số nhiều ("policy" <-> "policies", "tax" <-> "taxes", "social" <-> "sociaux", "bureau" <-> "bureaux", "luz" <->
  "luces", "canción" <-> "canciones", "ciudad" <-> "ciudades", "Zelle" <-> "Zellen", "Stadt" <-> "Städte", "Buch"
  <-> "Bücher", "Vertrag" <-> "Vertrags").

Tiếng Trung (và chữ Hán nói chung) không có dấu cách giữa các từ, nên tokenizer unicode61 của FTS5 coi cả một chuỗi chữ
Hán liền nhau ("光合作用在叶绿体中进行") là MỘT từ -> gần như không tìm được gì. Ở chỉ mục không dấu, mỗi chữ Hán được
tách thành một từ riêng (to_search_text chèn dấu cách: "光 合 作 用 ..."; migration 025 viết lại search_text cũ). Câu
hỏi được chia thành các cụm theo hư từ / từ để hỏi (的, 是, 什么, 哪些, 怎么...): mỗi cụm tìm như một CỤM liền nhau
(FTS5 phrase "光 合 作 用" = đúng chuỗi 光合作用) cộng các cặp hai chữ liền nhau của cụm (光合, 合作, 作用) để đoạn chỉ
chứa một phần cụm vẫn được điểm - cách "bigram" quen thuộc khi tìm kiếm tiếng Trung, không cần từ điển tách từ.
"""

# i18n-ignore-file: chữ ở đây là bảng bỏ dấu, từ dừng và quy tắc số nhiều dùng cho tìm kiếm, không hiện lên giao diện.

from __future__ import annotations

import re
import unicodedata

# FTS5 "remove_diacritics 2" bỏ được dấu thanh/dấu mũ, nhưng "đ" là một chữ
# cái riêng (U+0111) chứ không phải "d" + dấu, nên phải tự đổi. Tương tự chữ ghép tiếng Pháp œ / æ ("cœur",
# "ex æquo") - người dùng thường gõ "coeur". Dấu nháy dạng chữ cái (U+02BC "lʼécole") bị FTS coi là một phần của
# từ -> đổi về dấu nháy thường để "école" tách ra được. Chữ ß / ẞ của tiếng Đức cũng là một chữ cái riêng (FTS giữ
# nguyên "straße" khác "strasse"): đổi thành "ss" như cách viết của Thuỵ Sĩ và khi gõ bàn phím không có ß
# ("Straße" = "Strasse", "Fuß" = "Fuss"; migration 031 viết lại search_text cũ).
_D_MAP = str.maketrans({"đ": "d", "Đ": "D", "œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE", "\u02bc": "'",
                        "ß": "ss", "ẞ": "SS"})
# Câu hỏi: các kiểu dấu nháy (’ ‘ ʼ ´ ` ′) đều quy về "'" trước khi tách từ.
_APOSTROPHES = str.maketrans({c: "'" for c in "\u2019\u2018\u02bc\u00b4`\u2032"})

# Chữ Hán (CJK Unified Ideographs, mở rộng A, chữ tương thích, mở rộng B-F, số 0 kiểu Hán "〇"). Migration 025 dùng
# đúng các khoảng này (GLOB) - đổi ở đây thì phải đổi cả ở đó.
HAN_CLASS = "\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f"
_HAN = re.compile(f"[{HAN_CLASS}]")
_HAN_SPLIT = re.compile(f"[{HAN_CLASS}]+|[^{HAN_CLASS}]+")
_SPACES = " \n\r\t"  # khoảng trắng không cần chèn thêm dấu cách bên cạnh (migration 025 dùng đúng bộ này)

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
# Câu hỏi ngắn không đoán được theo hư từ: ß chỉ tiếng Đức có; ä ö ü cũng là dấu hiệu tiếng Đức (ü sau g là tiếng Tây
# Ban Nha: "pingüino", "vergüenza"), trừ khi có chữ riêng của tiếng Bắc Âu (å ø), Thổ Nhĩ Kỳ (ş ğ ı), Hungary (ő ű).
_DE_MARK = re.compile("[ßẞäöÄÖ]|(?<![gG])[üÜ]")
_NOT_DE_MARK = re.compile("[åøÅØşğıŞĞİőűŐŰ]")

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
_STOP_ES = frozenset(
    """
    el la los las lo un una unos unas al del de a ante bajo con contra desde durante en entre hacia hasta
    mediante para por según segun sin sobre tras y e ni o u que qué quien quién quienes quiénes cual cuál cuales
    cuáles cuyo cuya como cómo cuando cuándo donde dónde adonde cuanto cuánto cuanta cuánta cuantos cuántos cuantas
    cuántas porque es son era eran fue fueron ser sido siendo estar está esta están estan estaba estaban este estos
    estas ese esa esos esas eso esto aquel aquella aquello se le les me te nos os mi mis tu tus su sus nuestro
    nuestra nuestros nuestras yo tú él ella ellos ellas usted ustedes ud uds nosotros vosotros muy más mas menos tan
    también tambien pero sino pues si sí no ya hay ha han he has hemos había habia habían habian tiene tienen
    puede pueden debe deben hace hacen algo algún alguno alguna algunos algunas todo toda todos todas cada mismo misma
    dime dígame digame explica explícame explicame explique explicar resume resúmeme resumeme resumir resumen
    describe describir define definir habla háblame hablame hablar trata tratan dice decir significa favor gracias
    sirve sirven servir
    q xq pq k tb tmb porfa
    """.split()
)
# Tiếng Đức: mạo từ, đại từ, giới từ, trợ động từ, từ để hỏi và lời yêu cầu ("worum geht es", "fasse ... zusammen",
# "erkläre", "bitte"), kèm dạng gõ không dấu ("fur", "uber", "erklare") và dạng viết ae / oe / ue ("fuer", "erklaere").
# "Zusammenfassung" bỏ như "resumen" tiếng Tây Ban Nha ("gib mir eine Zusammenfassung von Kapitel 3": không phải tìm mục
# tên là "Zusammenfassung"). Không có "art" (Art = loại), "mal" có (hư từ "erklär mal"), "sage" không (Sage = truyền
# thuyết), "ware" không (Ware = hàng hoá; "wäre" thì có).
_STOP_DE = frozenset(
    """
    der die das den dem des ein eine einen einem einer eines kein keine keinen keinem keiner keines
    und oder aber sondern denn doch dass daß ob weil wenn als wie wo wann warum wieso weshalb weswegen woher wohin
    was wer wen wem wessen welche welcher welches welchen welchem worum worüber woruber worueber wofür wofur wofuer
    womit wodurch wozu woraus wovon
    ist sind war waren bin bist seid sei wird werden wirst wurde wurden worden geworden hat haben habe hast habt
    hatte hatten kann kannst können konnen koennen konnte könnte koennte könntest muss müssen mussen muessen
    musste soll sollen sollte will wollen darf dürfen durfen duerfen würde wuerde würden wuerden wäre waere
    gibt gibts gab geht gehts ging handelt bedeutet steht sagt besagt beinhaltet versteht verstehen gemeint
    ich du er sie es wir ihr mich dich sich uns euch mir dir ihm ihn ihnen mein meine meinen meinem meiner meines
    dein deine sein seine seinen seinem seiner seines ihre ihren ihrem ihrer ihres unser unsere unseren unserem
    unserer euer eure man
    dieser diese dieses diesem diesen jener jene jenes
    an am auf aus bei beim bis durch für fur fuer gegen hinter in im ins mit nach neben ohne seit über uber ueber
    um unter von vom vor zu zum zur zwischen während wahrend waehrend wegen trotz
    auch noch nur schon sehr mehr so dann da dort hier nicht nichts ja nein mal etwa eigentlich genau bitte danke
    gerne gern alle alles jede jeder jedes viel viele vielen wieviel wieviele dabei darüber daruber davon dazu damit
    daran darauf darin dafür dafur deshalb daher jedoch sowie
    erkläre erklare erklaere erklär erklar erklären erklaren erklaeren erläutere erlautere erlaeutere beschreibe
    beschreiben fasse zusammen zusammenfassen zusammenfassung nenne nennen definiere zeig zeige gib
    bzw usw etc evtl ggf zb
    """.split()
)
# Tiếng Trung: từ để hỏi / hư từ nhiều chữ (khớp dài nhất trước) và hư từ một chữ. Hư từ một chữ chỉ là chữ gần như
# không đứng trong từ có nghĩa; từ có nghĩa chứa chúng ("目的", "存在", "和平", "参与"...) được giữ nguyên (_ZH_KEEP).
# "请" chỉ là hư từ khi đứng đầu cụm ("请介绍..."; "申请" giữ nguyên).
_STOP_ZH_MULTI = frozenset(
    """
    什么时候 可不可以 为什么 是什么 什么样 怎么样 怎么办 有什么 有哪些 是不是 有没有 有多少 能不能 是多少 是哪
    什么 怎么 怎样 如何 哪些 哪个 哪里 哪儿 哪种 哪一 多少 几个 多久 多长 为何 是否 能否 可以 请问 一下
    介绍 说明 解释 总结 概括 简述 概述 描述 讲讲 讲了 讲述 讲的 说了 说的 谈谈 了解 知道 告诉 关于 以及 还是 或者
    这个 那个 这些 那些 这里 那里 这样 那样 这种 那种 这一 那一 其他 其它 我们 你们 他们 她们 它们 的话 一些
    不能 不可以 应该 必须 会不会
    """.split()
)
_STOP_ZH_SINGLE = frozenset("的 了 吗 呢 吧 啊 呀 嘛 么 哪 谁 是 在 和 与 及 或 也 很 被 把 我 你 他 她 它".split())
_STOP_ZH_LEADING = frozenset({"请"})
_ZH_KEEP = frozenset(
    """
    目的 的确 存在 潜在 内在 外在 所在 自在 在线 和平 和谐 共和 总和 缓和 温和 饱和 参与 及时 涉及 普及 及格 危及
    被告 被动 被子 被害 把握 他人 自我 我国 是非
    """.split()
)
_STOP_ZH = _STOP_ZH_MULTI | _STOP_ZH_SINGLE | _STOP_ZH_LEADING
_ZH_MAX_WORD = max(len(w) for w in _STOP_ZH_MULTI | _ZH_KEEP)


def _fold_plain(word: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", word.replace("đ", "d")) if not unicodedata.combining(ch))


# Âm tiết tiếng Việt (đã bỏ dấu): phụ âm đầu + nguyên âm (1-3 chữ) + phụ âm cuối. Câu hỏi không rõ ngôn ngữ: từ
# có dạng này có thể là tiếng Việt gõ không dấu ("ban", "can", "tin") -> không thêm dạng số nhiều.
_VI_SYLLABLE = re.compile(r"^(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnprstvx])?[aeiouy]{1,3}(?:ng|nh|ch|[cmnpt])?$")

_OLD_STOP = _STOP_VI | _STOP_EN | _STOP_FR
# Hư từ tiếng Tây Ban Nha mới trùng một âm tiết tiếng Việt (gõ không dấu): "con" (con), "un", "en", "lo", "su" (sư),
# "mi" (mì), "yo", "muy", "han" (hàn), "sin", "tan" (tan)... -> không bỏ khi câu hỏi là tiếng Việt.
_ES_VI_LIKE = frozenset(w for w in _STOP_ES - _OLD_STOP if _VI_SYLLABLE.match(_fold_plain(w)))
# Hư từ tiếng Đức trùng một âm tiết tiếng Việt gõ không dấu: "den" (đèn), "dem" (đêm), "hat" (hát), "mit" (mít),
# "dich" (dịch), "nach" (nách), "man" (mận), "da" (đã), "die", "sie", "bei", "im", "um"... -> giữ khi hỏi tiếng Việt.
_DE_VI_LIKE = frozenset(w for w in _STOP_DE - _OLD_STOP - _STOP_ES if _VI_SYLLABLE.match(_fold_plain(w)))
_CONTENT["vi"] = _CONTENT["vi"] | _ES_VI_LIKE | _DE_VI_LIKE
# Tiếng Anh: "con", "sin", "era", "solo", "dime", "tan", "para" (para. = paragraph), Han (nhà Hán); tiếng Pháp: "las"
# (mệt), "sobre" (giản dị), "solo", "para"; tiếng Tây Ban Nha: "sur" (phía nam), "par" (cặp), "IA" / "AI".
# Hư từ tiếng Đức có nghĩa ở tiếng khác - tiếng Anh: "die", "war", "hat", "man", "bin", "den", "MIT", "ALS" (bệnh),
# "fur" (lông thú), "Uber"; tiếng Pháp: "au sein de", "bis" (điều 5 bis), "hier" (hôm qua), "dort" (ngủ), "mal" (đau);
# tiếng Tây Ban Nha: "mal". Ngược lại hư từ tiếng Pháp có nghĩa ở tiếng Đức: "Ton" (âm thanh, đất sét), "Mais" (ngô).
_CONTENT["en"] = _CONTENT["en"] | frozenset("con sin era solo dime tan para han".split())
_CONTENT["en"] = _CONTENT["en"] | frozenset("die war hat man mit bin den als fur uber".split())
_CONTENT["fr"] = _CONTENT["fr"] | frozenset("las sobre solo para".split()) | frozenset("sein bis hier dort mal".split())
_CONTENT["es"] = frozenset("sur par ai ia mal".split())
_CONTENT["de"] = frozenset("ton mais".split())
_ALL_STOP = _OLD_STOP | _STOP_ES | _STOP_DE
_STOP_BY_LANG = {
    "vi": _STOP_VI | (_ALL_STOP - _CONTENT["vi"]) | _STOP_ZH,
    "en": _STOP_EN | (_ALL_STOP - _CONTENT["en"]) | _STOP_ZH,
    "fr": _STOP_FR | (_ALL_STOP - _CONTENT["fr"]) | _STOP_ZH,
    "es": _STOP_ES | (_ALL_STOP - _CONTENT["es"]) | _STOP_ZH,
    "de": _STOP_DE | (_ALL_STOP - _CONTENT["de"]) | _STOP_ZH,
}
# Câu hỏi tiếng Trung có lẫn chữ Latin thường là thuật ngữ tiếng Anh ("Python 的 list 是什么").
_STOP_BY_LANG["zh"] = _STOP_BY_LANG["en"]
# Không rõ ngôn ngữ (câu quá ngắn): như trước đây (Việt + Anh) cộng các hư từ không trùng từ có nghĩa nào.
STOPWORDS = (_STOP_VI | _STOP_EN_LEGACY | (_ALL_STOP - _CONTENT["vi"] - _CONTENT["en"] - _CONTENT["fr"])
             | _STOP_ZH)


def normalize(text: str) -> str:
    """Chuẩn hoá NFC: văn bản copy từ PDF/Word hay dùng dạng tổ hợp (NFD)."""
    return unicodedata.normalize("NFC", text)


def to_search_text(text: str) -> str:
    """Văn bản cho chỉ mục không dấu (và để chuẩn hoá câu truy vấn tương ứng).

    NFKC gộp các ký tự "tương thích" về dạng thường: chữ ghép "ﬁ" -> "fi" (hay gặp
    trong PDF), chữ số toàn khổ "１２" -> "12"... rồi đổi đ -> d, œ -> oe, æ -> ae, ß -> ss, và tách từng chữ Hán thành
    một từ riêng (split_han).
    """
    return split_han(unicodedata.normalize("NFKC", text).translate(_D_MAP))


def split_han(text: str) -> str:
    """Chèn dấu cách quanh mỗi chữ Hán để FTS5 (unicode61) coi mỗi chữ là một từ: "数据库abc。" -> "数 据 库 abc。".

    Quy tắc (migration 025 làm y hệt bằng SQL, giữ đúng từng ký tự): sau một chữ Hán thêm " " nếu còn ký tự tiếp theo
    và ký tự đó không phải khoảng trắng; trước một chữ Hán thêm " " nếu ký tự liền trước không phải chữ Hán và không
    phải khoảng trắng. Văn bản không có chữ Hán giữ nguyên."""
    if not _HAN.search(text):
        return text
    out: list[str] = []
    last = len(text) - 1
    for i, ch in enumerate(text):
        if _HAN.match(ch):
            if i and text[i - 1] not in _SPACES and not _HAN.match(text[i - 1]):
                out.append(" ")
            out.append(ch)
            if i < last and text[i + 1] not in _SPACES:
                out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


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

    "l'école" -> ["l'", "école"]; "what's" -> ["what", "'s"] (phần rút gọn là một từ riêng, luôn là hư từ).
    Chữ Hán tách khỏi chữ Latin / chữ số và chia thành cụm theo hư từ: "第3章的主要内容" -> ["第", "3", "章", "的",
    "主要内容"] (xem _split_zh)."""
    text = normalize(text).lower().translate(_APOSTROPHES)
    out: list[str] = []
    for m in _WORD.finditer(text):
        word = m.group(0)
        if not _HAN.search(word):
            out.append(word)
            continue
        for piece in _HAN_SPLIT.findall(word):
            if _HAN.match(piece):
                out += _split_zh(piece)
            elif piece.strip("_"):
                out.append(piece)
    return out


def _split_zh(run: str) -> list[str]:
    """Chia một chuỗi chữ Hán liền nhau thành cụm + hư từ (hư từ là một "từ" riêng, query_terms bỏ đi).

    "植物细胞有哪些结构" -> ["植物细胞", "有哪些", "结构"]; "目的是什么" -> ["目的", "是什么"]. Khớp dài nhất trước;
    từ có nghĩa chứa hư từ một chữ ("存在", "参与") giữ nguyên trong cụm."""
    out: list[str] = []
    seg = ""
    i = 0
    while i < len(run):
        stop = keep = ""
        for n in range(min(_ZH_MAX_WORD, len(run) - i), 1, -1):
            w = run[i:i + n]
            if w in _ZH_KEEP:
                keep = w
                break
            if w in _STOP_ZH_MULTI:
                stop = w
                break
        if not stop and not keep:
            ch = run[i]
            if ch in _STOP_ZH_SINGLE or (ch in _STOP_ZH_LEADING and not seg and not out):
                stop = ch
        if stop:
            if seg:
                out.append(seg)
                seg = ""
            out.append(stop)
            i += len(stop)
        else:
            w = keep or run[i]
            seg += w
            i += len(w)
    if seg:
        out.append(seg)
    return out

# ------------------------------------------------------------------ ngôn ngữ của câu hỏi


def query_lang(text: str) -> str | None:
    """Ngôn ngữ của câu hỏi: "vi" / "en" / "fr" / "es" / "zh" / "de", None khi không rõ (câu quá ngắn, toàn danh từ...).

    Câu có dấu chỉ tiếng Việt mới có (hỏi, nặng, ơ, ư, ă, đ) là tiếng Việt dù quá ngắn để đoán theo hư từ; câu có
    chữ Hán (ít nhất 2 chữ, không có kana Nhật) là tiếng Trung; câu có ¿ ¡ ñ là tiếng Tây Ban Nha; câu có ß hoặc ä ö ü
    (không có chữ riêng của tiếng Bắc Âu / Thổ Nhĩ Kỳ / Hungary, "güe" / "güi" là tiếng Tây Ban Nha) là tiếng Đức."""
    from .langdetect import detect, scores  # noqa: PLC0415 - langdetect không phụ thuộc module này

    lang = detect(text)
    if lang is not None:
        return lang
    if any(ch in _VI_ONLY_MARKS or ch in "đĐ" for ch in unicodedata.normalize("NFD", text)):
        return "vi"
    if len(_HAN.findall(text)) >= 2 and not re.search("[\u3040-\u30ff]", text):
        return "zh"
    if any(ch in "¿¡ñÑ" for ch in text):
        return "es"
    if _DE_MARK.search(text) and not _NOT_DE_MARK.search(text):
        s = scores(text)  # "Malmö och Göteborg": hư từ tiếng Thuỵ Điển nặng hơn chữ ö -> không phải tiếng Đức
        if s["de"] >= max(v for k, v in s.items() if k != "de"):
            return "de"
    return None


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


def term_count(text: str, lang: str | None = "auto") -> int:
    """Độ dài "có nghĩa" của câu hỏi: số từ / âm tiết của query_terms, cụm chữ Hán tính theo số chữ (một chữ Hán ~ một
    âm tiết tiếng Việt) - để so câu hỏi ngắn / dài như nhau ở mọi ngôn ngữ ("第三章呢" = 3, "植物细胞有哪些结构" = 6)."""
    return sum(len(t) if all(_HAN.match(ch) for ch in t) else 1 for t in query_terms(text, lang))

# ------------------------------------------------------------------ số ít / số nhiều (tiếng Anh, Pháp, Tây Ban Nha, Đức)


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
    "es": {"pag": "página", "pág": "página", "pags": "páginas", "num": "número", "núm": "número", "nro": "número",
           "gob": "gobierno", "admin": "administración", "dpto": "departamento", "depto": "departamento",
           "info": "información", "max": "máximo", "máx": "máximo", "min": "mínimo", "mín": "mínimo",
           "aprox": "aproximadamente", "prof": "profesor", "profe": "profesor", "profes": "profesores",
           "univ": "universidad", "ej": "ejemplo", "cap": "capítulo", "art": "artículo", "doc": "documento",
           "docs": "documentos", "dcho": "derecho", "admon": "administración", "admón": "administración",
           "tlf": "teléfono", "tel": "teléfono", "pto": "punto", "estad": "estadística"},
    # Tiếng Đức: không có "art" (Art = loại, "Art." trong nhãn điều luật do focus lo), "max" (tên riêng Max), "abs"
    # (ABS phanh xe), "min" (minute / minimum).
    "de": {"kap": "kapitel", "abschn": "abschnitt", "bd": "band", "nr": "nummer", "jh": "jahrhundert",
           "jhd": "jahrhundert", "jhdt": "jahrhundert", "abb": "abbildung", "tab": "tabelle", "anm": "anmerkung",
           "bsp": "beispiel", "hrsg": "herausgeber", "aufl": "auflage", "ziff": "ziffer", "mio": "millionen",
           "mrd": "milliarden", "std": "stunde", "prof": "professor", "uni": "universität", "unis": "universitäten",
           "info": "information", "infos": "informationen", "abt": "abteilung", "tel": "telefon",
           "bzgl": "bezüglich", "inkl": "inklusive", "dt": "deutsch", "kfz": "kraftfahrzeug", "verf": "verfasser"},
}

# Tiếng Tây Ban Nha: số nhiều thêm -s (sau nguyên âm) / -es (sau phụ âm, -y), -z -> -ces; dấu sắc ở âm tiết cuối mất
# khi thêm -es ("canción" -> "canciones", "inglés" -> "ingleses") và ngược lại. Chỉ mục không dấu không phân biệt dấu nên
# dạng nào lệch dấu vẫn khớp ở đó; ở đây cố viết đúng dấu cho chỉ mục giữ dấu.
_ES_NOT_PLURAL = frozenset(
    "dos tres seis más mas menos antes después despues entonces además ademas pues lunes martes miércoles miercoles "
    "jueves viernes crisis análisis analisis tesis síntesis sintesis hipótesis hipotesis dosis paréntesis parentesis "
    "diagnosis virus atlas caries gratis mientras quizás quizas jamás jamas atrás atras detrás detras través traves "
    "campus cactus tórax torax bíceps biceps clímax climax ómnibus omnibus".split())
_ES_ACUTE = str.maketrans("áéíóú", "aeiou")
_ES_ADD_ACUTE = {"a": "á", "e": "é", "i": "í", "o": "ó", "u": "ú"}
_ES_VOWELS = "aeiouáéíóú"


def _es_variants(w: str) -> set[str]:
    out: set[str] = set()
    if w in _ES_NOT_PLURAL or len(w) < 3:
        return out
    stressed_end = w[-2] in "áéíóú" and w[-1] in "nsl"  # canción, alemán, inglés, autobús, país, fácil...
    if w.endswith("ces") and len(w) >= 5:
        out.update((w[:-3] + "z", w[:-1]))                  # luces -> luz, veces -> vez; dulces -> dulce
    elif w.endswith("es") and len(w) >= 5 and not stressed_end:
        stem = w[:-2]                                       # ciudades -> ciudad, leyes -> ley, papeles -> papel
        out.update((stem, w[:-1]))                          # clases -> clase, partes -> parte
        if stem[-1] in "ns" and stem[-2] in "aeiou":
            # canciones -> canción, alemanes -> alemán, ingleses -> inglés (thêm dấu ở âm tiết cuối)
            out.add(stem[:-2] + _ES_ADD_ACUTE[stem[-2]] + stem[-1])
    elif w.endswith("s") and len(w) >= 4 and w[-2] in _ES_VOWELS and not stressed_end:
        out.add(w[:-1])                                     # casas -> casa, cafés -> café
    elif w.endswith("z"):
        out.add(w[:-1] + "ces")                             # luz -> luces, lápiz -> lápices
    elif w[-1] in _ES_VOWELS:
        out.add(w + "s")                                    # célula -> células, café -> cafés
    elif w[-1] == "y":
        out.add(w + "es")                                   # ley -> leyes, rey -> reyes
    else:
        # phụ âm (kể cả -s có dấu ở âm tiết cuối: país, inglés, autobús; từ 1 âm tiết: mes, gas)
        stem = w[:-2] + w[-2:].translate(_ES_ACUTE) if stressed_end else w
        out.add(stem + "es")                                # ciudad -> ciudades, canción -> canciones
    return out


# Tiếng Đức: số nhiều / biến cách của danh từ (và đuôi tính từ hay gặp). Mỗi đuôi từ vừa có thể là dạng gốc vừa có thể
# là dạng đã biến tố ("Tage" = số nhiều của "Tag", "Zelle" là số ít) nên thêm cả hai chiều; dạng không có thật
# ("zell", "täge") không khớp gì nên vô hại. Chỉ mục không dấu bỏ dấu ä ö ü ("stadte" đã khớp "Städte", "buchern"
# khớp "Büchern"); dạng có umlaut ("städte", "bücher") được thêm để chỉ mục giữ dấu cũng khớp. Số nhiều -er (Buch ->
# Bücher, Kind -> Kinder, Haus -> Häuser) là nhóm đóng: chỉ các từ gốc quen thuộc và từ ghép có đuôi là chúng
# ("Wörterbuch", "Bundesland", "Krankenhaus"); từ ngắn (Amt, Rad, Tal...) chỉ khi đứng một mình.
_DE_VOWELS = "aeiouyäöü"
_DE_EN_SUFFIX = ("ung", "heit", "keit", "schaft", "ion", "tät", "itat", "ik", "enz", "anz", "ur", "ei")
_DE_FEM_IN = ("erin", "tin", "gin", "din")  # Lehrerin, Ärztin, Kollegin, Freundin -> -innen
_DE_ER_HEADS = tuple(
    "buch haus land kind bild feld wort volk dorf blatt lied glas loch kleid licht gesicht geld nest grab schloss "
    "mann wald gott geist glied kraut huhn holz korn lamm brett tuch wurm horn rind schild mund gras fass denkmal "
    "schwert gehalt".split())
_DE_ER_WORDS = frozenset("amt rad gut tal lid dach fach rand band".split())
_DE_ER_EXCEPT = ("antwort", "pflicht")  # Antworten, Pflichten
# Không phải số nhiều -s ("Glas", "Gas"), từ Latin / Hy Lạp không biến đổi theo các quy tắc trên ("Status", "Chaos").
_DE_S_BASE = frozenset("glas gras gas".split())
_DE_NO_VARIANTS = frozenset("kosmos chaos mythos logos pathos ethos epos atlas ananas alias bias".split())
_DE_LAST_VOWELS = re.compile(f"([{_DE_VOWELS}]+)[^{_DE_VOWELS}]*$")
_DE_UMLAUT = {"a": "ä", "o": "ö", "u": "ü", "au": "äu"}
_DE_PLAIN = {"ä": "a", "ö": "o", "ü": "u"}
_DE_TRANSLIT_OUT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})
# "ae" / "oe" / "ue" gõ thay ä ö ü ("Mueller", "Koeln", "Uebung"): chỉ khi đứng sau phụ âm hoặc ở đầu từ ("Feuer",
# "neue", "Quelle" giữ nguyên).
_DE_TRANSLIT_IN = re.compile(r"(?<![aeiouyäöüq])(ae|oe|ue)")


def _de_umlaut(stem: str) -> str:
    """Umlaut ở nguyên âm cuối của gốc từ: "stadt" -> "städt", "baum" -> "bäum", "buch" -> "büch"; nguyên âm khác (i, e,
    ei, aa...) -> giữ nguyên."""
    m = _DE_LAST_VOWELS.search(stem)
    new = _DE_UMLAUT.get(m.group(1)) if m else None
    return stem[:m.start(1)] + new + stem[m.end(1):] if new else stem


def _de_plain(word: str) -> str:
    """Bỏ umlaut cuối cùng (số nhiều -> gốc): "städt" -> "stadt", "bäum" -> "baum", "väter" -> "vater"."""
    i = max(word.rfind("ä"), word.rfind("ö"), word.rfind("ü"))
    return word if i < 0 else word[:i] + _DE_PLAIN[word[i]] + word[i + 1:]


def _de_er_plural(stem: str) -> bool:
    """Danh từ có số nhiều -er (Buch -> Bücher, Kind -> Kinder, Bundesland -> Bundesländer)."""
    s = _de_plain(stem)
    return (s in _DE_ER_WORDS or s.endswith(_DE_ER_HEADS)) and not s.endswith(_DE_ER_EXCEPT)


def _de_variants(w: str) -> set[str]:
    out: set[str] = set()
    if w in _STOP_DE or w in _DE_NO_VARIANTS or w.endswith("us") and not w.endswith(("aus", "eus")) or len(w) < 3:
        return out                                          # Status, Virus, Bus, Chaos: không đoán (Haus thì có)
    if w.endswith(_DE_EN_SUFFIX):
        out.add(w + "en")                                   # lösung -> lösungen, freiheit -> freiheiten
    elif w.endswith(_DE_FEM_IN):
        out.add(w + "nen")                                  # lehrerin -> lehrerinnen
    elif w.endswith("nis"):
        out.update((w + "se", w + "sen", w + "ses"))        # ergebnis -> ergebnisse, ergebnissen, ergebnisses
    elif w.endswith(("nisse", "nissen", "nisses")):
        base = w[:w.rindex("nis") + 3]
        out.update((base, base + "se"))                     # ergebnissen -> ergebnis, ergebnisse
    elif w.endswith("innen") and len(w) >= 8:
        out.add(w[:-3])                                     # lehrerinnen -> lehrerin
    elif w.endswith("en") and w[:-2].endswith(_DE_EN_SUFFIX):
        out.add(w[:-2])                                     # lösungen -> lösung, informationen -> information
    elif w.endswith(("ie", "ee")):
        out.add(w + "n")                                    # theorie -> theorien, idee -> ideen
    elif w.endswith("um") and len(w) >= 5 and not w.endswith("aum") and not re.search(f"[^{_DE_VOWELS}]tum$", w):
        out.update((w[:-2] + "en", w + "s"))                # zentrum -> zentren, museum -> museen, datum -> daten
    elif w.endswith("e"):
        out.update((w + "n", w + "s"))                      # zelle -> zellen, tage -> tagen, gebäude -> gebäudes
        if len(w) >= 4:
            out.update((w[:-1], _de_plain(w[:-1])))         # tage -> tag, städte -> stadt, bäume -> baum
    elif w.endswith(("ern", "eln")) and len(w) >= 6:
        out.update((w[:-1], _de_plain(w[:-1])))             # kindern -> kinder, regeln -> regel, vätern -> vater
        if w.endswith("ern") and _de_er_plural(w[:-3]):
            out.add(_de_plain(w[:-3]))                      # büchern -> buch, kindern -> kind
    elif w.endswith("en") and len(w) >= 5:
        out.update((w[:-2], w[:-1], w + "s"))               # zeiten -> zeit, zellen -> zelle; leben -> lebens
        out.update((_de_plain(w), _de_umlaut(w[:-2]) + "en"))  # gärten <-> garten, böden <-> boden
        if w.endswith(("ien", "een", "tren")):
            out.add(w[:-2] + "um")                          # mitochondrien -> mitochondrium, museen, zentren
    elif w.endswith(("er", "el")) and len(w) >= 4:
        if w.endswith("er") and len(w) >= 5 and _de_er_plural(w[:-2]):
            out.add(_de_plain(w[:-2]))                      # bücher -> buch, kinder -> kind, häuser -> haus
        else:
            out.update((w + "n", w + "s", _de_plain(w), _de_umlaut(w[:-2]) + w[-2:]))
            # lehrer -> lehrern, lehrers; väter <-> vater, äpfel <-> apfel
    elif w.endswith("es") and len(w) >= 5:
        out.update((w[:-2], w[:-1]))                        # tages -> tag, tage; gesetzes -> gesetz, gesetze
    elif (w.endswith("s") and not w.endswith("ss") and w not in _DE_S_BASE and len(w) >= 4
          and (w[-2] in "aoy" and w[-3] not in _DE_VOWELS or len(w) >= 6 and w[-2] not in _DE_VOWELS)):
        out.add(w[:-1])                                     # autos -> auto, kameras -> kamera; vertrags -> vertrag
    elif w.endswith("a") and len(w) >= 4:
        out.update((w + "s", w[:-1] + "en"))                # kamera -> kameras, thema -> themen
    elif w.endswith("au"):
        out.add(w + "en")                                   # frau -> frauen
    elif w[-1] in "oiyu" and not w.endswith("eu"):
        out.add(w + "s")                                    # auto -> autos, taxi -> taxis, baby -> babys
    elif w[-1] not in _DE_VOWELS:
        # phụ âm cuối (kể cả -s của dạng gốc: Haus, Kurs, Fluss)
        plain_s = not w.endswith(("s", "ß", "x", "z", "sch"))
        if _de_er_plural(w):
            um = _de_umlaut(w)
            out.update((um + "er", um + "ern", w + "es"))   # buch -> bücher, büchern, buches; kind -> kinder
        else:
            out.update((w + "e", w + "en", w + "es", _de_umlaut(w) + "e"))
            # tag -> tage, tages; staat -> staaten; stadt -> städte; fluss -> flüsse
        if plain_s:
            out.add(w + "s")                                # vertrag -> vertrags, buch -> buchs
    # Cách viết thay chữ có dấu: "müller" -> "mueller" (tài liệu viết không có ä ö ü), "mueller" -> "müller",
    # "straße" -> "strasse" (chỉ mục không dấu đã đổi ß -> ss; dạng này cho chỉ mục giữ dấu).
    if any(ch in w for ch in "äöü"):
        out.add(w.translate(_DE_TRANSLIT_OUT))
    else:
        out.add(_DE_TRANSLIT_IN.sub(lambda m: _DE_UMLAUT[m.group(1)[0]], w))
    if "ß" in w:
        out.add(w.replace("ß", "ss"))
    out.discard(w)
    # "Seite" không thành "seit", "Ware" không thành "war": bỏ dạng trùng hư từ.
    return {v for v in out if len(v) >= 3 and v not in _ALL_STOP}


def is_han(word: str) -> bool:
    """Từ (cụm) toàn chữ Hán."""
    return bool(word) and all(_HAN.match(ch) for ch in word)


def han_bigrams(word: str) -> list[str]:
    """Các cặp hai chữ liền nhau của một cụm chữ Hán (cụm >= 3 chữ): "光合作用" -> ["光合", "合作", "作用"]."""
    if len(word) < 3 or not all(_HAN.match(ch) for ch in word):
        return []
    return list(dict.fromkeys(word[i:i + 2] for i in range(len(word) - 1)))


def word_variants(word: str, lang: str | None) -> set[str]:
    """Dạng khác của một từ trong câu hỏi (không gồm chính nó), theo ngôn ngữ của câu hỏi: số ít / số nhiều, từ đầy
    đủ của từ viết tắt ("govt" -> government, "pb" -> problème, "pág" -> página, "Kap" -> Kapitel).

    Tiếng Việt: không có. Cụm chữ Hán (mọi ngôn ngữ): các cặp hai chữ liền nhau (han_bigrams). Không rõ ngôn ngữ: thử cả
    quy tắc Anh và Pháp, trừ từ có dạng một âm tiết tiếng Việt (có thể là tiếng Việt gõ không dấu). Số ít / số nhiều chỉ
    áp dụng cho từ toàn chữ cái, dài >= 3. Tiếng Đức còn thêm cách viết ae / oe / ue <-> ä ö ü và ß -> ss."""
    w = normalize(word).lower()
    if _HAN.match(w):
        return set(han_bigrams(w)) - {w}
    if lang == "zh":
        lang = "en"  # chữ Latin trong câu hỏi tiếng Trung: thường là thuật ngữ tiếng Anh
    if lang == "vi" or (lang not in ("en", "fr", "es", "de") and looks_vietnamese(w)):
        return set()
    langs = (lang,) if lang in ("en", "fr", "es", "de") else ("en", "fr")
    out = {_ABBREV[x][w] for x in langs if w in _ABBREV[x]}
    if len(w) >= 3 and w.isalpha():
        if "en" in langs:
            out |= _en_variants(w)
        if "fr" in langs:
            out |= _fr_variants(w)
        if "es" in langs:
            out |= _es_variants(w)
        if "de" in langs and w not in _ABBREV["de"]:
            out |= _de_variants(w)
    out.discard(w)
    return out


def fold_term(text: str) -> str:
    """Dạng một từ trong chỉ mục không dấu (từ vựng của chunks_fts): viết thường, bỏ dấu, đ -> d, œ -> oe, ß -> ss."""
    text = unicodedata.normalize("NFD", to_search_text(text).lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def looks_vietnamese(word: str) -> bool:
    """Từ có dạng MỘT âm tiết tiếng Việt (đã bỏ dấu): "ban", "nguyen", "chuong" -> True; "policy", "tarif" -> False."""
    return bool(_VI_SYLLABLE.match(fold_term(word)))
