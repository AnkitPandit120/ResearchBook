"""Tìm theo từ khoá tiếng Anh / tiếng Pháp ngang tiếng Việt: gõ không dấu, chữ ghép œ, mạo từ rút gọn (l', qu'),
hư từ theo ngôn ngữ của câu hỏi, số ít / số nhiều, từ gõ sai / dạng khác, nhãn chương / phần (chapitre premier,
3e partie, third chapter...), hỏi chéo ngôn ngữ - và tiếng Việt không bị ảnh hưởng."""

from __future__ import annotations

import pytest
from corpus_multilang import (
    CROSS_FOCUS,
    EN_DOCS,
    EN_FOCUS,
    EN_KEYWORD,
    EN_TYPO,
    FR_DOCS,
    FR_FOCUS,
    FR_KEYWORD,
    FR_TYPO,
    VI_DOCS,
    VI_FOCUS,
    VI_KEYWORD,
)
from test_retrieval import insert_source

from app.db import connect, migrate, new_id, now_iso
from app.retrieval import focus
from app.retrieval.base import Scope
from app.retrieval.lexical import LexicalRetriever, build_match
from app.services import chunker
from app.services.vi_text import (
    chunk_search_text,
    looks_vietnamese,
    query_lang,
    query_terms,
    to_search_text,
    tokenize,
    word_variants,
)

# ------------------------------------------------------------------ tách từ, hư từ, ngôn ngữ


def test_elisions_and_contractions_are_dropped():
    assert tokenize("L’école d'été, qu'est-ce ?") == ["l'", "école", "d'", "été", "qu'", "est", "ce"]
    assert tokenize("lʼeau") == ["l'", "eau"]  # dấu nháy dạng chữ cái (U+02BC)
    assert query_terms("Qu'est-ce que l'école primaire ?") == ["école", "primaire"]
    assert query_terms("What's the role of decomposers?") == ["role", "decomposers"]
    assert query_terms("aujourd'hui") == ["aujourd", "hui"]  # không phải mạo từ rút gọn: giữ nguyên
    # câu chỉ toàn hư từ: giữ lại các từ (trừ phần rút gọn) thay vì trả về rỗng
    assert query_terms("c'est quoi ?") == ["est", "quoi"]


def test_stopwords_follow_question_language():
    # tiếng Pháp
    assert query_terms("Quelles sont les fonctions de la monnaie ?") == ["fonctions", "monnaie"]
    assert query_terms("le prix de la baguette", "fr") == ["prix", "baguette"]
    # hư từ tiếng Pháp / Anh nhưng là từ có nghĩa trong tiếng Việt gõ không dấu: giữ khi câu hỏi là tiếng Việt
    assert query_terms("du lich da lat", "vi") == ["du", "lich", "da", "lat"]
    assert query_terms("de thi mon toan", "vi") == ["de", "thi", "mon", "toan"]
    assert query_terms("an toan lao dong", "vi") == ["an", "toan", "lao", "dong"]
    assert query_terms("an toàn lao động là gì") == ["an", "toàn", "lao", "động"]
    # tiếng Anh: "AI" là từ có nghĩa (hư từ tiếng Việt / Pháp)
    assert query_terms("how does AI change jobs", "en") == ["ai", "change", "jobs"]
    assert "ai" not in query_terms("ai là tác giả", "vi")
    # không rõ ngôn ngữ: như trước (Việt + Anh) cộng hư từ không trùng từ nào ("les")
    assert query_terms("les impots locaux", None) == ["impots", "locaux"]
    assert query_terms("le loi", None) == ["le", "loi"]  # "Lê Lợi" gõ không dấu


def test_followup_questions_are_short_in_every_language():
    """chat.service.contextual_query: câu có < 4 từ có nghĩa là câu hỏi tiếp nối (ghép câu hỏi trước để tìm)."""
    assert len(query_terms("Et pour le chapitre suivant ?")) < 4
    assert len(query_terms("Et qu'en est-il des autres ?")) < 4
    assert len(query_terms("What about the next one?")) < 4
    assert len(query_terms("còn chương sau thì sao?")) < 4


def test_question_language():
    assert query_lang("Qu'est-ce que la monnaie scripturale ?") == "fr"
    assert query_lang("What is an ecosystem?") == "en"
    assert query_lang("Chương 3 nói gì") == "vi"
    assert query_lang("khám sức khỏe") == "vi"  # quá ngắn để đoán theo hư từ, nhưng có dấu chỉ tiếng Việt có
    assert query_lang("compteur intelligent") is None


# ------------------------------------------------------------------ bỏ dấu, chữ ghép


def test_search_text_folds_french_ligatures_only():
    assert to_search_text("Le cœur, l'Œuvre, ex æquo, lʼécole") == "Le coeur, l'OEuvre, ex aequo, l'école"
    vi = "Đà Nẵng, hoà bình, thuỷ lợi, ﬁ"
    assert to_search_text(vi) == "Dà Nẵng, hoà bình, thuỷ lợi, fi"


# ------------------------------------------------------------------ số ít / số nhiều


@pytest.mark.parametrize(("word", "lang", "expected"), [
    ("policy", "en", {"policies"}), ("policies", "en", {"policy"}), ("tax", "en", {"taxes"}),
    ("taxes", "en", {"tax"}), ("child", "en", {"children"}), ("bacteria", "en", {"bacterium"}),
    ("wolves", "en", {"wolf"}), ("species", "en", set()), ("news", "en", set()), ("status", "en", {"statuses"}),
    ("bus", "en", {"buses"}), ("analysis", "en", {"analyses"}),
    ("social", "fr", {"sociaux"}), ("sociaux", "fr", {"social"}), ("bureau", "fr", {"bureaux"}),
    ("élèves", "fr", {"élève"}), ("travaux", "fr", {"travail"}), ("prix", "fr", set()), ("temps", "fr", set()),
])
def test_word_variants(word, lang, expected):
    assert expected <= word_variants(word, lang)
    if not expected:
        assert word_variants(word, lang) == set()


def test_no_variants_for_vietnamese():
    for w in ["ban", "nguyen", "chuong", "truong", "khuyen", "nghieng", "hoach"]:
        assert looks_vietnamese(w), w
        assert word_variants(w, None) == set()
    assert word_variants("bàn", "vi") == set()
    assert not looks_vietnamese("tarif") and "tarifs" in word_variants("tarif", None)
    # câu tiếng Việt không dấu: biểu thức tìm kiếm y như trước (không thêm dạng số nhiều, không bỏ thêm từ)
    assert build_match("chien dich dien bien phu", accent_sensitive=False) == (
        '"chien" OR "dich" OR "dien" OR "bien" OR "phu" OR "chien dich" OR "dich dien" OR "dien bien" OR "bien phu"')


def test_build_match_is_safe_with_apostrophes():
    m = build_match("l'école \"d'été\" OR NOT -x*", accent_sensitive=True)
    for clause in m.split(" OR "):
        assert clause.startswith('"') and clause.endswith('"')
    assert '"école"' in m and "\"l'\"" not in m


# ------------------------------------------------------------------ tìm kiếm thật


@pytest.fixture()
def nb(client):
    nid = client.post("/api/notebooks", json={"title": "EN FR"}).json()["id"]
    conn = connect()
    yield conn, nid
    conn.close()
    client.delete(f"/api/notebooks/{nid}")


def _top(conn, nid, ids, q):
    hits = LexicalRetriever().search(conn, q, Scope(nid, tuple(ids.values())), 5)
    sid = conn.execute("SELECT source_id FROM chunks WHERE id = ?", (hits[0].chunk_id,)).fetchone()[0] if hits else None
    return next((k for k, v in ids.items() if v == sid), None)


def test_french_accents_cedilla_and_ligatures(nb):
    conn, nid = nb
    ids = {
        "coeur": insert_source(conn, nid, "a", "Le cœur de l'élève français reçoit des leçons de garçon."),
        "oeuvre": insert_source(conn, nid, "b", "L'Œuvre complète du peintre, ex æquo avec son maître."),
        "autre": insert_source(conn, nid, "c", "Le marché du travail et le salaire minimum des jeunes."),
    }
    assert _top(conn, nid, ids, "coeur eleve") == "coeur"
    assert _top(conn, nid, ids, "francais recoit lecons garcon") == "coeur"
    assert _top(conn, nid, ids, "cœur") == "coeur"
    assert _top(conn, nid, ids, "l'oeuvre complete") == "oeuvre"
    assert _top(conn, nid, ids, "ex aequo") == "oeuvre"


def test_plural_singular_english_and_french(nb):
    conn, nid = nb
    ids = {
        "tarifs": insert_source(conn, nid, "a", "Des tarifs sociaux pour les ménages modestes."),
        "gaz": insert_source(conn, nid, "b", "Le prix du gaz augmente pour les entreprises du secteur."),
        "buses": insert_source(conn, nid, "c", "Charging depots for electric buses were built in the north."),
        "timetable": insert_source(conn, nid, "d", "The timetable changes every winter for the night routes."),
    }
    assert _top(conn, nid, ids, "tarif social menage modeste") == "tarifs"
    assert _top(conn, nid, ids, "electric bus depot") == "buses"


def test_missing_words_are_rescued_from_the_vocabulary(nb):
    """Gõ sai ("inspecter") hoặc dạng khác hẳn ("arrive" / arrived, "herite" / hérita): tìm từ gần nhất."""
    conn, nid = nb
    ids = {
        "inspector": insert_source(conn, nid, "a", "In spring the inspector from the Board arrived on the island."),
        "keeper": insert_source(conn, nid, "b", "The keeper lit the lamp in spring and watched the island."),
        "herita": insert_source(conn, nid, "c", "Hélène hérita du verger de son grand-père."),
        "verger": insert_source(conn, nid, "d", "Le verger devint un conservatoire du verger ancien."),
    }
    assert _top(conn, nid, ids, "when did the inspecter arrive") == "inspector"
    assert _top(conn, nid, ids, "qui herite du verger") == "herita"
    assert _top(conn, nid, ids, "protectionisme") is None  # không có từ gần nào: không đoán bừa


def test_corpus_hit_rates(nb):
    """Bộ câu hỏi mẫu (scripts/eval_search_en_fr.py): đoạn đúng đứng đầu với đa số câu hỏi ở cả ba thứ tiếng."""
    conn, nid = nb
    chunker_flush = chunker.HEADING_FLUSH_TOKENS
    chunker.HEADING_FLUSH_TOKENS = 1
    try:
        sids = [_insert_small(conn, nid, t, text) for t, text in {**EN_DOCS, **FR_DOCS, **VI_DOCS}.items()]
    finally:
        chunker.HEADING_FLUSH_TOKENS = chunker_flush
    scope = Scope(nid, tuple(sids))

    def hit1(questions):
        ok = 0
        for q, markers in questions:
            hits = LexicalRetriever().search(conn, q, scope, 5)
            top = conn.execute("SELECT content FROM chunks WHERE id = ?", (hits[0].chunk_id,)).fetchone()[0] if hits else ""
            ok += any(m in top for m in markers)
        return ok / len(questions)

    # Trước khi có các cải tiến tiếng Anh / Pháp: 0.82 / 0.84 / 0.81, sai chính tả 0.80 / 0.90 (database riêng,
    # scripts/eval_search_en_fr.py). Ở đây database dùng chung với test khác (IDF của BM25 tính trên mọi notebook) nên
    # ngưỡng để thấp hơn số đo một chút.
    assert hit1(EN_KEYWORD) >= 0.9
    assert hit1(FR_KEYWORD) >= 0.9
    assert hit1(VI_KEYWORD) >= 0.8
    assert hit1(EN_TYPO) >= 0.7 and hit1(FR_TYPO) >= 0.9


def _insert_small(conn, nid, title, text):
    """Như insert_source nhưng chia đoạn nhỏ (~60 token) để mỗi ý / mỗi mục một đoạn."""
    sid, ts = new_id(), now_iso()
    chunks = chunker.chunk_text(text, target_tokens=60, max_tokens=160, overlap_tokens=0)
    with conn:
        conn.execute("INSERT INTO sources (id, notebook_id, type, title, status, enabled, char_count, token_estimate,"
                     " created_at, updated_at) VALUES (?, ?, 'text', ?, 'ready', 1, ?, ?, ?, ?)",
                     (sid, nid, title, len(text), chunker.estimate_tokens(text), ts, ts))
        conn.execute("INSERT INTO source_contents (source_id, text) VALUES (?, ?)", (sid, text))
        conn.executemany(
            "INSERT INTO chunks (source_id, notebook_id, position, content, search_text, page, page_end, heading,"
            " char_start, char_end, token_estimate) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(sid, nid, c.position, c.content, chunk_search_text(c.heading, c.content), c.page, c.page_end,
              c.heading, c.char_start, c.char_end, c.token_estimate) for c in chunks])
    return sid


# ------------------------------------------------------------------ nhãn chương / phần / điều


def test_tokens_french_and_english_numbers():
    same = focus.tokens
    assert same("Chapitre premier") == same("chapitre 1") == same("Chapitre Ier") == same("1er chapitre") == [
        "chapitre", "1"]
    assert same("Deuxième partie") == same("IIe partie") == same("2e partie") == same("partie deux") == ["partie", "2"]
    assert same("la 3ème partie") == ["la", "partie", "3"] and same("troisième partie") == ["partie", "3"]
    assert same("Article 1er") == ["article", "1"]
    assert same("chapitre vingt et un") == same("vingt et unième chapitre") == ["chapitre", "21"]
    assert same("article soixante-dix-sept") == ["article", "77"]
    assert same("titre quatre-vingts") == ["titre", "80"] and same("titre quatre-vingt-onze") == ["titre", "91"]
    assert same("the 3rd chapter") == same("the third chapter") == ["the", "chapter", "3"]
    assert same("Chapter forty-second") == ["chapter", "42"] and same("the twentieth part") == ["the", "part", "20"]
    assert same("§ 3 Scope") == ["section", "3", "scope"]
    # Không quy đổi nhầm: "ce chapitre" (ce = c + e), "la vie" (vi + e), "xe số 5", "vé số"
    assert same("ce chapitre") == ["ce", "chapitre"]
    assert same("la vie chapitre 3") == ["la", "vie", "chapitre", "3"]
    assert same("xe số 5") == ["xe", "so", "5"] and same("vé số") == ["ve", "so"]
    assert focus._TOC.match(" ".join(same("Table des matières"))) and focus._TOC.match(" ".join(same("SOMMAIRE")))


def test_label_variants_for_keyword_search():
    assert {"chapter three", "chapter iii", "third chapter"} <= set(focus.label_variants("chapter 3"))
    assert {"partie trois", "partie iii", "troisième partie"} <= set(focus.label_variants("la 3e partie"))
    assert {"article premier", "chapitre cinq"} <= set(focus.label_variants("article 1, chap. 5"))
    assert focus.label_variants("chương 3 nói gì") == []  # tiếng Việt: expand_ordinals lo


@pytest.fixture()
def per_doc(client):
    """Mỗi tài liệu mẫu một notebook (đoạn nhỏ: mỗi mục một đoạn)."""
    conn = connect()
    made: dict[str, tuple[str, str]] = {}
    flush = chunker.HEADING_FLUSH_TOKENS
    chunker.HEADING_FLUSH_TOKENS = 1
    try:
        for title, text in {**EN_DOCS, **FR_DOCS, **VI_DOCS}.items():
            nid = client.post("/api/notebooks", json={"title": title}).json()["id"]
            made[title] = (nid, _insert_small(conn, nid, title, text))
    finally:
        chunker.HEADING_FLUSH_TOKENS = flush
    yield conn, made
    conn.close()
    for nid, _ in made.values():
        client.delete(f"/api/notebooks/{nid}")


def test_focus_by_label_in_english_french_vietnamese_and_across(per_doc):
    conn, made = per_doc
    wrong = []
    for q, doc, expected in EN_FOCUS + FR_FOCUS + VI_FOCUS + CROSS_FOCUS:
        nid, sid = made[doc]
        got = [h for _, h in focus.find_focus(conn, Scope(nid, (sid,)), q).sections]
        if got != expected:
            wrong.append((q, got, expected))
    assert wrong == []


def test_same_language_label_wins_in_mixed_notebook(client):
    """Notebook có cả "Chương 2" (Việt) và "Chapter 2" (Anh): hỏi "chương 2" chỉ đọc chương tiếng Việt; hỏi
    "chap. 2" (viết tắt, không khớp đúng chữ nhãn nào) đọc cả hai."""
    nid = client.post("/api/notebooks", json={"title": "Trộn"}).json()["id"]
    conn = connect()
    flush = chunker.HEADING_FLUSH_TOKENS
    chunker.HEADING_FLUSH_TOKENS = 1
    try:
        sids = [_insert_small(conn, nid, t, VI_DOCS[t] if t in VI_DOCS else EN_DOCS[t])
                for t in ("Sinh học 10", "Introduction to Ecology")]
        scope = Scope(nid, tuple(sids))
        heads = lambda q: [h for _, h in focus.find_focus(conn, scope, q).sections]  # noqa: E731
        assert heads("chương 2 nói gì") == ["Chương 2: Quang hợp"]
        assert heads("chapter 2") == ["Chapter 2: Populations"]
        assert sorted(heads("chap. 2")) == ["Chapter 2: Populations", "Chương 2: Quang hợp"]
    finally:
        chunker.HEADING_FLUSH_TOKENS = flush
        conn.close()
        client.delete(f"/api/notebooks/{nid}")


# ------------------------------------------------------------------ migration 023


def test_migration_023_rewrites_ligatures_and_keeps_fts_in_sync(tmp_path):
    path = tmp_path / "old.db"
    assert migrate(path, target=22) == 22
    c = connect(path)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb', 'N', 't', 't')")
        c.execute("INSERT INTO sources (id, notebook_id, type, title, status, created_at, updated_at)"
                  " VALUES ('s', 'nb', 'text', 'S', 'ready', 't', 't')")
        # search_text kiểu cũ: œ / æ / ʼ còn nguyên
        for pos, text in enumerate(["Le cœur et l\u02bcécole", "Ex æquo, ŒUVRE", "Điện Biên Phủ hoà bình"]):
            c.execute("INSERT INTO chunks (source_id, notebook_id, position, content, search_text, char_start, char_end)"
                      " VALUES ('s', 'nb', ?, ?, ?, 0, ?)", (pos, text, text.replace("Đ", "D"), len(text)))
    c.close()
    assert migrate(path) >= 23
    c = connect(path)
    try:
        rows = [r[0] for r in c.execute("SELECT search_text FROM chunks ORDER BY position")]
        assert rows == ["Le coeur et l'école", "Ex aequo, OEUVRE", "Diện Biên Phủ hoà bình"]  # tiếng Việt: giữ nguyên
        match = lambda q: [r[0] for r in c.execute("SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ?", (q,))]  # noqa: E731
        assert match('"coeur"') and match('"ecole"') and match('"aequo"') and match('"oeuvre"')
        assert match('"cœur"') == []  # bản cũ đã được xoá khỏi chỉ mục
        assert match('"dien" "bien" "phu"')
        c.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('integrity-check', 1)")
    finally:
        c.close()
