"""Tìm theo từ khoá tiếng Đức ngang tiếng Việt / Anh / Pháp / Tây Ban Nha / Trung: hư từ theo ngôn ngữ ("worum geht
es", "fasse ... zusammen", "erkläre", "bitte"), số ít / số nhiều và biến cách (Zelle / Zellen, Stadt / Städte, Buch /
Bücher, des Vertrags), ß -> ss trong chỉ mục không dấu (Straße = Strasse), ae / oe / ue <-> ä ö ü (Mueller = Müller),
nhãn chương / phần (drittes Kapitel, 3. Kapitel, Zweiter Teil, § 5 = Paragraph 5, Art. 5), hỏi chéo ngôn ngữ, migration
031 - và tiếng Việt / Anh / Pháp / Tây Ban Nha / Trung không bị ảnh hưởng."""

# i18n-ignore-file: dữ liệu kiểm thử tìm kiếm (câu hỏi / văn bản tiếng Đức), không phải chữ giao diện.

from __future__ import annotations

import pytest
from corpus_de import CROSS_DE_FOCUS, DE_DOCS, DE_FOCUS, DE_KEYWORD, DE_TYPO
from corpus_es_zh import ES_DOCS
from corpus_multilang import EN_DOCS, FR_DOCS, VI_DOCS
from test_retrieval import insert_source
from test_search_en_fr import _insert_small, _top

from app.db import connect, migrate
from app.retrieval import focus
from app.retrieval.base import Scope
from app.retrieval.lexical import LexicalRetriever, build_match
from app.services import chunker
from app.services.vi_text import (
    fold_term,
    query_lang,
    query_terms,
    split_han,
    term_count,
    to_search_text,
    word_variants,
)

# ------------------------------------------------------------------ hư từ, ngôn ngữ của câu hỏi

def test_german_stopwords_and_requests():
    assert query_terms("Worum geht es in Kapitel 3?", "de") == ["kapitel", "3"]
    assert query_terms("Fasse bitte Kapitel 2 zusammen", "de") == ["kapitel", "2"]
    assert query_terms("Erkläre mir bitte die Photosynthese", "de") == ["photosynthese"]
    assert query_terms("Was versteht man unter Mitose?", "de") == ["mitose"]
    assert query_terms("Gib mir eine Zusammenfassung des Berichts", "de") == ["berichts"]
    assert query_terms("Wie viele Messstationen gibt es?", "de") == ["messstationen"]
    # gõ không dấu / viết ae oe ue
    assert query_terms("erklaere den Unterschied fuer Anfaenger", "de") == ["unterschied", "anfaenger"]
    assert query_terms("was ist fur den Vertrag wichtig", "de") == ["vertrag", "wichtig"]
    # hư từ tiếng Pháp nhưng là từ có nghĩa tiếng Đức: "Ton" (âm thanh), "Mais" (ngô)
    assert query_terms("Ton und Mais", "de") == ["ton", "mais"]

def test_german_stopwords_do_not_drop_words_of_other_languages():
    # tiếng Việt gõ không dấu: "đèn", "hạt giống", "dịch vụ", "đêm nay", "mít", "nách"
    assert query_terms("den giao thong", "vi") == ["den", "giao", "thong"]
    assert query_terms("hat giong", "vi") == ["hat", "giong"]
    assert query_terms("dich vu", "vi") == ["dich", "vu"]
    assert query_terms("dem nay", "vi") == ["dem", "nay"]
    assert query_terms("mit nach", "vi") == ["mit", "nach"]
    # tiếng Anh: "die", "war", "hat", "man", "MIT", "ALS", "fur", "Uber"
    assert query_terms("war and peace", "en") == ["war", "peace"]
    assert query_terms("the man with a hat", "en") == ["man", "hat"]
    assert query_terms("die hard", "en") == ["die", "hard"]
    assert query_terms("what is ALS", "en") == ["als"]
    assert query_terms("MIT license", "en") == ["mit", "license"]
    # tiếng Pháp: "au sein de", "article 5 bis", "hier" (hôm qua), "mal" (đau)
    assert query_terms("au sein de l'entreprise", "fr") == ["sein", "entreprise"]
    assert query_terms("article 5 bis", "fr") == ["article", "5", "bis"]
    assert query_terms("hier soir", "fr") == ["hier", "soir"]
    assert query_terms("mal de tête", "fr") == ["mal", "tête"]
    # tiếng Tây Ban Nha: "mal"
    assert query_terms("el mal de altura", "es") == ["mal", "altura"]
    # không rõ ngôn ngữ (câu tiếng Việt gõ không dấu quá ngắn): như trước
    assert query_terms("le loi", None) == ["le", "loi"]
    assert query_terms("du lich da lat", None) == ["du", "lich", "da", "lat"]

def test_followup_questions_are_short_in_german():
    """chat.service.contextual_query: câu có < 4 từ có nghĩa là câu hỏi tiếp nối."""
    assert term_count("Und was ist mit dem nächsten Kapitel?") < 4
    assert term_count("Und die anderen?") < 4

def test_question_language_german():
    assert query_lang("Worum geht es in Kapitel 3?") == "de"
    assert query_lang("Was ist die Funktion der Mitochondrien?") == "de"
    # quá ngắn để đoán theo hư từ nhưng có ß / ä ö ü
    assert query_lang("Größe") == "de" and query_lang("Bücher") == "de" and query_lang("Straße") == "de"
    # ü sau g là tiếng Tây Ban Nha; å / hư từ tiếng Thuỵ Điển: không phải tiếng Đức
    assert query_lang("pingüino") != "de"
    assert query_lang("Malmö och Göteborg") != "de" and query_lang("Malmö å") != "de"
    # các tiếng khác không đổi
    assert query_lang("Chương 3 nói gì") == "vi"
    assert query_lang("¿Qué es la fotosíntesis?") == "es"
    assert query_lang("光合作用在哪里进行") == "zh"
    assert query_lang("compteur intelligent") is None

# ------------------------------------------------------------------ số ít / số nhiều, biến cách, cách viết

@pytest.mark.parametrize(("word", "expected"), [
    ("Zelle", {"zellen"}), ("Zellen", {"zelle"}), ("Tag", {"tage", "tagen", "tages"}), ("Tage", {"tag", "tagen"}),
    ("Stadt", {"städte", "stadte"}), ("Städte", {"stadt", "städten"}), ("Buch", {"bücher", "büchern", "buches"}),
    ("Bücher", {"buch"}), ("Büchern", {"buch", "bücher"}), ("Kind", {"kinder", "kindern"}), ("Kinder", {"kind"}),
    ("Haus", {"häuser", "hauses"}), ("Häuser", {"haus"}), ("Wörterbuch", {"wörterbücher"}),
    ("Vertrag", {"verträge", "vertrags", "vertrages"}), ("Vertrags", {"vertrag"}), ("Verträge", {"vertrag"}),
    ("Lösung", {"lösungen"}), ("Lösungen", {"lösung"}), ("Information", {"informationen"}),
    ("Lehrerin", {"lehrerinnen"}), ("Lehrerinnen", {"lehrerin"}), ("Ergebnis", {"ergebnisse", "ergebnissen"}),
    ("Ergebnisse", {"ergebnis"}), ("Zentrum", {"zentren"}), ("Museum", {"museen"}),
    ("Mitochondrien", {"mitochondrium"}), ("Vater", {"väter", "vaters"}), ("Väter", {"vater"}),
    ("Garten", {"gärten", "gartens"}), ("Apfel", {"äpfel"}), ("Lehrer", {"lehrern", "lehrers"}),
    ("Kapitel", {"kapiteln", "kapitels"}), ("Regeln", {"regel"}), ("Auto", {"autos"}), ("Autos", {"auto"}),
    ("Thema", {"themen"}), ("Frau", {"frauen"}), ("Theorie", {"theorien"}), ("Gesetzes", {"gesetz", "gesetze"}),
    ("Unternehmens", {"unternehmen"}), ("Fluss", {"flüsse", "flusses"}), ("Antwort", {"antworten"}),
    ("Pflicht", {"pflichten"}),
    # cách viết: ae oe ue <-> ä ö ü, ß -> ss
    ("Müller", {"mueller"}), ("Mueller", {"müller"}), ("Uebung", {"übung"}), ("Straße", {"strasse", "straßen"}),
    ("Fuß", {"füße", "fuss"}),
    # viết tắt
    ("Kap", {"kapitel"}), ("Jh", {"jahrhundert"}), ("Abb", {"abbildung"}), ("Mio", {"millionen"}),
])
def test_german_word_variants(word, expected):
    assert expected <= word_variants(word, "de")

def test_german_variants_are_conservative():
    assert word_variants("Status", "de") == set() and word_variants("Chaos", "de") == set()
    assert "kur" not in word_variants("Kurs", "de")            # Kurs không phải số nhiều
    assert "seit" not in word_variants("Seite", "de")           # không thành hư từ "seit"
    assert "war" not in word_variants("Ware", "de")
    assert "bau" not in word_variants("Bauer", "de")            # -er chỉ với số nhiều -er quen thuộc
    assert "pflichter" not in word_variants("Pflicht", "de") and "antwörter" not in word_variants("Antwort", "de")
    assert "feür" not in word_variants("Feuer", "de") and "nü" not in word_variants("neue", "de")
    assert "artikel" not in word_variants("Art", "de")         # Art = loại; nhãn "Art. 5" do focus lo
    assert "maximal" not in word_variants("Max", "de")         # tên riêng

def test_german_rules_do_not_leak_into_other_languages():
    assert "zellen" not in word_variants("zelle", "en") and "zellen" not in word_variants("zelle", "fr")
    assert "bücher" not in word_variants("buch", "es") and "bücher" not in word_variants("buch", None)
    assert word_variants("ban", None) == set() and word_variants("den", "vi") == set()
    # câu tiếng Việt không dấu: biểu thức tìm kiếm y như trước
    assert build_match("chien dich dien bien phu", accent_sensitive=False) == (
        '"chien" OR "dich" OR "dien" OR "bien" OR "phu" OR "chien dich" OR "dich dien" OR "dien bien" OR "bien phu"')

# ------------------------------------------------------------------ ß trong chỉ mục không dấu

def test_sharp_s_is_folded_to_ss():
    assert to_search_text("Die Straße ist GROẞ, der Fuß") == "Die Strasse ist GROSS, der Fuss"
    assert fold_term("Straße") == fold_term("Strasse") == fold_term("STRASSE") == "strasse"
    assert fold_term("Größe") == fold_term("Grösse") == "grosse" and fold_term("Bücher") == "bucher"
    # chữ Hán bên cạnh ß: tách chữ Hán như trước
    assert to_search_text("光ß") == split_han("光ss") == "光 ss"
    # văn bản không có ß: giữ nguyên từng ký tự (ä ö ü do tokenizer bỏ dấu)
    for text in ["Biên Phủ hoà bình", "¿Qué es la célula?", "Bücher über Städte", "Grüne Aue"]:
        assert to_search_text(text) == text

def test_folded_match_counts_accent_only_duplicates_once():
    m = build_match("Mietvertrag", accent_sensitive=False, lang="de")
    clauses = m.split(" OR ")
    assert len({fold_term(c.strip('"')) for c in clauses}) == len(clauses)
    assert '"mietvertrage"' in clauses and '"mietverträge"' not in clauses  # cùng một từ ở chỉ mục không dấu
    # chỉ mục giữ dấu: vẫn tìm đúng dạng có umlaut
    assert '"mietverträge"' in build_match("Mietvertrag", accent_sensitive=True, lang="de")

# ------------------------------------------------------------------ tìm kiếm thật

@pytest.fixture()
def nb(client):
    nid = client.post("/api/notebooks", json={"title": "DE"}).json()["id"]
    conn = connect()
    yield conn, nid
    conn.close()
    client.delete(f"/api/notebooks/{nid}")

def test_sharp_s_and_umlaut_spellings_match(nb):
    conn, nid = nb
    ids = {
        "strasse": insert_source(conn, nid, "a", "Die Hauptstraße wird wegen Bauarbeiten gesperrt."),
        "swiss": insert_source(conn, nid, "b", "Die Gemeinde erhebt eine Busse für zu schnelles Fahren."),
        "mueller": insert_source(conn, nid, "c", "Frau Müller leitet die Abteilung für Grünflächen."),
        "schmidt": insert_source(conn, nid, "d", "Frau Schmidt leitet die Bibliothek der Schule."),
        "koeln": insert_source(conn, nid, "e", "Der Zug nach Koeln fährt stündlich ab."),
    }
    assert _top(conn, nid, ids, "Hauptstrasse gesperrt") == "strasse"   # không dấu: ß = ss
    assert _top(conn, nid, ids, "Hauptstraße") == "strasse"
    assert _top(conn, nid, ids, "Buße für schnelles Fahren") == "swiss"  # Thuỵ Sĩ viết "Busse"
    assert _top(conn, nid, ids, "Wer ist Frau Mueller und was macht sie?") == "mueller"  # ue = ü
    assert _top(conn, nid, ids, "Köln") == "koeln"                       # tài liệu viết oe thay ö

def test_german_plural_and_case_forms(nb):
    conn, nid = nb
    ids = {
        "staedte": insert_source(conn, nid, "a", "Viele Städte bauen neue Radwege entlang der Flüsse."),
        "buecher": insert_source(conn, nid, "b", "Die Bibliothek verleiht Bücher und Zeitschriften an Schüler."),
        "vertrag": insert_source(conn, nid, "c", "Die Dauer des Vertrags beträgt zwei Jahre."),
        "loesungen": insert_source(conn, nid, "d", "Die Arbeitsgruppe sucht Lösungen für den Lärmschutz."),
        "anders": insert_source(conn, nid, "e", "Der Park schließt im Winter um achtzehn Uhr."),
    }
    assert _top(conn, nid, ids, "Welche Stadt baut einen Radweg am Fluss?") == "staedte"
    assert _top(conn, nid, ids, "Wo kann ich ein Buch für die Schule ausleihen?") == "buecher"
    assert _top(conn, nid, ids, "Wie lange dauert der Vertrag?") == "vertrag"
    assert _top(conn, nid, ids, "eine Lösung für Lärmschutz") == "loesungen"

def test_missing_german_words_are_rescued(nb):
    conn, nid = nb
    ids = {
        "mito": insert_source(conn, nid, "a", "Die Mitochondrien liefern die Energie der Zelle."),
        "kern": insert_source(conn, nid, "b", "Der Zellkern enthält das Erbgut der Zelle."),
    }
    assert _top(conn, nid, ids, "Mitochondiren") == "mito"
    assert _top(conn, nid, ids, "Zellkenr") == "kern"
    assert _top(conn, nid, ids, "Schwarzwaldbahn") is None  # không có từ gần nào: không đoán bừa

def test_corpus_hit_rates(nb):
    """Bộ câu hỏi mẫu (scripts/eval_search_de.py, database riêng): trước khi có phần này (chưa nhận ra tiếng Đức, ß
    không đổi) Hit@1 = 0.90, sau 0.99; sai chính tả 1.00 cả hai. Ở đây database dùng chung với test khác nên ngưỡng
    thấp hơn số đo một chút."""
    conn, nid = nb
    flush = chunker.HEADING_FLUSH_TOKENS
    chunker.HEADING_FLUSH_TOKENS = 1
    try:
        sids = [_insert_small(conn, nid, t, text) for t, text in DE_DOCS.items()]
    finally:
        chunker.HEADING_FLUSH_TOKENS = flush
    scope = Scope(nid, tuple(sids))

    def hit1(questions):
        ok = 0
        for q, markers in questions:
            hits = LexicalRetriever().search(conn, q, scope, 5)
            top = conn.execute("SELECT content FROM chunks WHERE id = ?", (hits[0].chunk_id,)).fetchone()[0] if hits else ""
            ok += any(m in top for m in markers)
        return ok / len(questions)

    assert hit1(DE_KEYWORD) >= 0.9
    assert hit1(DE_TYPO) >= 0.8

# ------------------------------------------------------------------ nhãn chương / phần / điều

def test_tokens_german_numbers_and_ordinals():
    same = focus.tokens
    assert same("Kapitel 3") == same("3. Kapitel") == same("drittes Kapitel") == same("Kapitel drei") == same(
        "Kapitel III") == ["kapitel", "3"]
    assert same("das dritte Kapitel") == ["das", "kapitel", "3"] and same("im dritten Kapitel") == ["im", "kapitel", "3"]
    assert same("Zweiter Teil") == same("II. Teil") == same("Teil II") == same("2. Teil") == same("Teil zwei") == [
        "teil", "2"]
    assert same("Erstes Kapitel") == same("I. Kapitel") == same("Kapitel eins") == ["kapitel", "1"]
    assert same("Kapitel einundzwanzig") == same("einundzwanzigstes Kapitel") == same("Kapitel XXI") == ["kapitel", "21"]
    assert same("Teil zweiunddreißig") == same("Teil zweiunddreissig") == ["teil", "32"]
    assert same("Kapitel fünf") == same("Kapitel fuenf") == same("fünftes Kapitel") == ["kapitel", "5"]
    assert same("zwölfter Artikel") == same("Artikel zwölf") == ["artikel", "12"]
    assert same("siebte Lektion") == same("siebente Lektion") == same("Lektion sieben") == ["lektion", "7"]
    assert same("Kapitel neunundneunzig") == ["kapitel", "99"] and same("Übung 3") == ["ubung", "3"]
    assert same("§ 5 Geltungsbereich") == ["section", "5", "geltungsbereich"] and same("Art. 5") == ["art", "5"]
    assert same("Kap. 4") == ["kap", "4"] and same("Bd. 2") == ["bd", "2"] and same("Abschnitt 4") == ["abschnitt", "4"]
    assert same("Am 12. Tag") == ["am", "tag", "12"] and same("Kapitel 3. Abschnitt 2") == [
        "kapitel", "3", "abschnitt", "2"]
    assert same("Die Straße") == ["die", "strasse"]
    # Không quy đổi nhầm: tiêu đề đánh số "1. Einleitung", ngày "am 3. Mai", "Teil eines Ganzen"
    assert same("1. Einleitung") == ["1", "einleitung"] and same("am 3. Mai") == ["am", "3", "mai"]
    assert same("Teil eines Ganzen") == ["teil", "eines", "ganzen"] and same("Teil des Plans") == ["teil", "des", "plans"]
    for toc in ("Inhalt", "Inhaltsverzeichnis", "Inhaltsübersicht", "Gliederung"):
        assert focus._TOC.match(" ".join(same(toc)))

def test_tokens_other_languages_unchanged_by_german_rules():
    same = focus.tokens
    assert same("Chapitre premier") == ["chapitre", "1"] and same("the third chapter") == ["the", "chapter", "3"]
    assert same("Capítulo tercero") == ["capitulo", "3"] and same("第三章") == ["章", "3"]
    assert same("chương mười hai") == ["chuong", "12"] and same("xe số 5") == ["xe", "so", "5"]
    assert same("ce chapitre") == ["ce", "chapitre"] and same("địa vị") == ["dia", "vi"]
    assert same("Figure 2. Band structure") == ["figure", "2", "band", "structure"]

def test_label_variants_german():
    assert {"kapitel drei", "kapitel iii", "drittes kapitel", "dritte kapitel", "3. kapitel"} <= set(
        focus.label_variants("Kapitel 3"))
    assert {"zweiter teil", "teil zwei", "teil ii"} <= set(focus.label_variants("Teil 2"))
    assert {"vierte lektion", "lektion vier"} <= set(focus.label_variants("Lektion 4"))
    assert {"kapitel einundzwanzig", "einundzwanzigstes kapitel"} <= set(focus.label_variants("Kap. 21"))
    assert {"artikel 5", "artikel fünf", "fünfter artikel"} <= set(focus.label_variants("Art. 5"))
    assert {"übung 3", "dritte übung"} <= set(focus.label_variants("Übung 3"))
    assert {"kapitel zwölf", "zwölftes kapitel"} <= set(focus.label_variants("Kapitel 12"))
    assert focus.label_variants("chương 3 nói gì") == []

@pytest.fixture()
def per_doc(client):
    """Mỗi tài liệu mẫu một notebook (đoạn nhỏ: mỗi mục một đoạn)."""
    conn = connect()
    made: dict[str, tuple[str, str]] = {}
    flush = chunker.HEADING_FLUSH_TOKENS
    chunker.HEADING_FLUSH_TOKENS = 1
    try:
        for title, text in {**DE_DOCS, **EN_DOCS, **FR_DOCS, **ES_DOCS, **VI_DOCS}.items():
            nid = client.post("/api/notebooks", json={"title": title}).json()["id"]
            made[title] = (nid, _insert_small(conn, nid, title, text))
    finally:
        chunker.HEADING_FLUSH_TOKENS = flush
    yield conn, made
    conn.close()
    for nid, _ in made.values():
        client.delete(f"/api/notebooks/{nid}")

def test_focus_by_label_in_german_and_across(per_doc):
    conn, made = per_doc
    wrong = []
    for q, doc, expected in DE_FOCUS + CROSS_DE_FOCUS:
        nid, sid = made[doc]
        got = [h for _, h in focus.find_focus(conn, Scope(nid, (sid,)), q).sections]
        if got != expected:
            wrong.append((q, got, expected))
    assert wrong == []

def test_same_language_label_wins_and_paragraph_only_matches_sections_sign(client):
    """Notebook có "Kapitel 2" (Đức) và "Chapter 2" (Anh): hỏi "Kapitel 2" chỉ đọc chương tiếng Đức, "chap. 2" đọc cả
    hai. "Paragraph 5" khớp "§ 5" của luật Đức nhưng không khớp "Section 5" của tài liệu tiếng Anh."""
    nid = client.post("/api/notebooks", json={"title": "Gemischt"}).json()["id"]
    conn = connect()
    flush = chunker.HEADING_FLUSH_TOKENS
    chunker.HEADING_FLUSH_TOKENS = 1
    try:
        docs = {"Zellbiologie": DE_DOCS["Zellbiologie"], "Introduction to Ecology": EN_DOCS["Introduction to Ecology"],
                "Mustergesetz über die Wohnraummiete": DE_DOCS["Mustergesetz über die Wohnraummiete"],
                "Bylaws": "**BYLAWS**\n\n# Section 4 Meetings\n\nThe board meets monthly.\n\n"
                          "# Section 5 Officers\n\nThe officers are elected for two years.\n"}
        sids = [_insert_small(conn, nid, t, text) for t, text in docs.items()]
        scope = Scope(nid, tuple(sids))
        heads = lambda q: sorted(h for _, h in focus.find_focus(conn, scope, q).sections)  # noqa: E731
        assert heads("Worum geht es in Kapitel 2?") == ["Kapitel 2: Die Zellorganellen"]
        assert heads("chapter 2") == ["Chapter 2: Populations"]
        assert heads("chap. 2") == ["Chapter 2: Populations", "Kapitel 2: Die Zellorganellen"]
        assert heads("Was steht in Paragraph 5?") == ["§ 5 Pflichten des Vermieters"]
        assert heads("§ 5") == ["Section 5 Officers", "§ 5 Pflichten des Vermieters"]  # "§" = section ở cả hai
        assert heads("section 4") == ["Section 4 Meetings", "§ 4 Mietkaution"]
    finally:
        chunker.HEADING_FLUSH_TOKENS = flush
        conn.close()
        client.delete(f"/api/notebooks/{nid}")

# ------------------------------------------------------------------ migration 031

def test_migration_031_folds_sharp_s_and_keeps_fts_in_sync(tmp_path):
    path = tmp_path / "old.db"
    assert migrate(path, target=30) == 30
    texts = ["Die Straße ist GROẞ.", "Fußgänger und Bußgeld", "光ß第3章", "Điện Biên Phủ hoà bình", "Bücher über Städte"]
    c = connect(path)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb', 'N', 't', 't')")
        c.execute("INSERT INTO sources (id, notebook_id, type, title, status, created_at, updated_at)"
                  " VALUES ('s', 'nb', 'text', 'S', 'ready', 'now', 'now')")
        for pos, text in enumerate(texts):  # search_text kiểu cũ: ß / ẞ còn nguyên
            old = split_han(text.replace("Đ", "D"))
            c.execute("INSERT INTO chunks (source_id, notebook_id, position, content, search_text, char_start, char_end)"
                      " VALUES ('s', 'nb', ?, ?, ?, 0, ?)", (pos, text, old, len(text)))
    c.close()
    assert migrate(path) >= 31
    c = connect(path)
    try:
        rows = [r[0] for r in c.execute("SELECT search_text FROM chunks ORDER BY position")]
        assert rows == [to_search_text(t) for t in texts]  # đúng từng ký tự như code mới
        assert rows[3] == "Diện Biên Phủ hoà bình" and rows[4] == "Bücher über Städte"  # không có ß: giữ nguyên
        match = lambda q: [r[0] for r in c.execute("SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ?", (q,))]  # noqa: E731
        assert match('"strasse"') and match('"gross"') and match('"fussganger"') and match('"bussgeld"')
        assert match('"ss" "光"') and match('"buecher"') == [] and match('"bucher" "uber" "stadte"')
        assert match('"straße"') == []  # bản cũ đã được xoá khỏi chỉ mục
        assert match('"dien" "bien" "phu"')
        c.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('integrity-check', 1)")
    finally:
        c.close()
