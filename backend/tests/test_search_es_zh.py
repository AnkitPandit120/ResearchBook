"""Tìm theo từ khoá tiếng Tây Ban Nha / tiếng Trung ngang tiếng Việt / Anh / Pháp: hư từ theo ngôn ngữ (¿ ¡, "del",
"al"; 的, 是, 什么, 哪些...), số ít / số nhiều tiếng Tây Ban Nha (-s / -es, -z -> -ces, dấu sắc dời chỗ), tách chữ Hán
(mỗi chữ một từ trong chỉ mục, câu hỏi tìm theo cụm + cặp hai chữ), nhãn chương / phần (capítulo tercero, 4.ª parte,
第三章, 第3章, 第二部分, 第五条), hỏi chéo ngôn ngữ, migration 025 - và tiếng Việt / Anh / Pháp không bị ảnh hưởng."""

from __future__ import annotations

import pytest
from corpus_es_zh import (
    CROSS_ES_ZH_FOCUS,
    ES_DOCS,
    ES_FOCUS,
    ES_KEYWORD,
    ES_TYPO,
    ZH_DOCS,
    ZH_FOCUS,
    ZH_KEYWORD,
)
from corpus_multilang import EN_DOCS, VI_DOCS
from test_retrieval import insert_source
from test_search_en_fr import _insert_small, _top

from app.db import connect, migrate
from app.retrieval import focus
from app.retrieval.base import Scope
from app.retrieval.lexical import LexicalRetriever, build_match
from app.services import chunker
from app.services.vi_text import (
    han_bigrams,
    query_lang,
    query_terms,
    split_han,
    term_count,
    to_search_text,
    tokenize,
    word_variants,
)

# ------------------------------------------------------------------ tiếng Tây Ban Nha: hư từ, số nhiều

def test_spanish_stopwords_and_inverted_marks():
    assert query_terms("¿Cuál es la función de las mitocondrias?", "es") == ["función", "mitocondrias"]
    assert query_terms("¡Explícame el ciclo del agua!", "es") == ["ciclo", "agua"]
    assert query_terms("¿Para qué sirve la mitocondria?", "es") == ["mitocondria"]
    # "sur" (phía nam) là hư từ tiếng Pháp nhưng là từ có nghĩa tiếng Tây Ban Nha
    assert query_terms("viento del sur", "es") == ["viento", "sur"]
    # hư từ tiếng Tây Ban Nha trùng âm tiết tiếng Việt / từ tiếng Anh: giữ khi câu hỏi là tiếng đó
    assert query_terms("con mèo của tôi", "vi") == ["con", "mèo"]
    assert query_terms("mi quang", "vi") == ["mi", "quang"]
    assert query_terms("the con artist", "en") == ["con", "artist"]
    assert query_terms("a new era", "en") == ["new", "era"]


def test_question_language_spanish_and_chinese():
    assert query_lang("¿Qué es la fotosíntesis?") == "es"
    assert query_lang("光合作用在哪里进行") == "zh"
    assert query_lang("什么是 Python") == "zh"
    assert query_lang("ひらがなと漢字") is None  # tiếng Nhật (có kana): không coi là tiếng Trung
    assert query_lang("compteur intelligent") is None


@pytest.mark.parametrize(("word", "expected"), [
    ("célula", {"células"}), ("mitocondrias", {"mitocondria"}), ("ciudad", {"ciudades"}),
    ("ciudades", {"ciudad"}), ("luz", {"luces"}), ("luces", {"luz"}), ("ley", {"leyes"}), ("leyes", {"ley"}),
    ("canción", {"canciones"}), ("canciones", {"canción"}), ("cancion", {"canciones"}), ("inglés", {"ingleses"}),
    ("ingleses", {"inglés"}), ("país", {"paises"}), ("mes", {"meses"}), ("perro", {"perros"}),
    ("pág", {"página"}), ("art", {"artículo"}),
    ("crisis", set()), ("lunes", set()), ("análisis", set()), ("tres", set()),
])
def test_spanish_word_variants(word, expected):
    assert expected <= word_variants(word, "es")
    if not expected:
        assert word_variants(word, "es") == set()


def test_spanish_rules_do_not_leak_into_other_languages():
    assert "luces" not in word_variants("luz", "en") and "luces" not in word_variants("luz", "fr")
    assert word_variants("ban", None) == set()       # tiếng Việt không dấu: vẫn không thêm gì
    assert "canciones" not in word_variants("cancion", None)
    # câu tiếng Việt không dấu: biểu thức tìm kiếm y như trước
    assert build_match("chien dich dien bien phu", accent_sensitive=False) == (
        '"chien" OR "dich" OR "dien" OR "bien" OR "phu" OR "chien dich" OR "dich dien" OR "dien bien" OR "bien phu"')


# ------------------------------------------------------------------ tiếng Trung: tách chữ Hán

def test_split_han_rule():
    assert split_han("数据库abc。数据 库\n第3章Python编程") == "数 据 库 abc。 数 据 库\n第 3 章 Python 编 程"
    assert split_han("  光光  ") == "  光 光  " and split_han("光") == "光" and split_han("a光") == "a 光"
    assert split_han(split_han("植物细胞，第一章")) == split_han("植物细胞，第一章")  # chạy lại không đổi
    # văn bản không có chữ Hán: giữ nguyên từng ký tự
    for text in ["Điện Biên Phủ hoà bình", "Le cœur de l'élève", "¿Qué es la célula?", "ﬁ １２"]:
        assert split_han(text) == text
    assert to_search_text("光合作用（１２）") == "光 合 作 用 (12)"


def test_chinese_question_is_split_into_phrases_and_bigrams():
    assert tokenize("植物细胞有哪些结构？") == ["植物细胞", "有哪些", "结构"]
    assert query_terms("植物细胞有哪些结构？") == ["植物细胞", "结构"]
    assert query_terms("目的是什么") == ["目的"]                          # "目的" không bị cắt ở "的"
    assert query_terms("请介绍申请流程") == ["申请流程"]                  # "请" đầu câu là hư từ, "申请" thì không
    assert tokenize("第3章的主要内容") == ["第", "3", "章", "的", "主要内容"]
    assert query_terms("Python 的 list 是什么") == ["python", "list"]
    assert han_bigrams("光合作用") == ["光合", "合作", "作用"] and han_bigrams("作用") == []
    # độ dài câu hỏi (câu hỏi tiếp nối ngắn): cụm chữ Hán tính theo số chữ
    assert term_count("第三章呢") == 3 and term_count("植物细胞有哪些结构") == 6
    assert term_count("What about the next one?") == len(query_terms("What about the next one?"))
    m = build_match("光合作用在哪里进行", accent_sensitive=False)
    assert m == '"光 合 作 用" OR "进 行" OR "光 合" OR "合 作" OR "作 用"'


# ------------------------------------------------------------------ tìm kiếm thật

@pytest.fixture()
def nb(client):
    nid = client.post("/api/notebooks", json={"title": "ES ZH"}).json()["id"]
    conn = connect()
    yield conn, nid
    conn.close()
    client.delete(f"/api/notebooks/{nid}")


def test_chinese_keyword_search_finds_words_inside_sentences(nb):
    conn, nid = nb
    ids = {
        "photo": insert_source(conn, nid, "a", "光合作用在叶绿体中进行，叶绿素主要吸收红光和蓝紫光。"),
        "root": insert_source(conn, nid, "b", "根毛大大增加了根的吸收面积，水分经过导管向上运输。"),
        "dog": insert_source(conn, nid, "c", "携犬出户时，应当为犬只束犬链，由成年人牵领。"),
    }
    assert _top(conn, nid, ids, "叶绿体") == "photo"
    assert _top(conn, nid, ids, "什么是光合作用") == "photo"
    assert _top(conn, nid, ids, "根毛有什么作用") == "root"
    assert _top(conn, nid, ids, "遛狗要束犬链吗") == "dog"
    assert _top(conn, nid, ids, "细胞壁") is None  # không có chữ nào khớp đủ: không đoán bừa


def test_spanish_plural_and_accents(nb):
    conn, nid = nb
    ids = {
        "luces": insert_source(conn, nid, "a", "Describían luces extrañas en la cala del norte."),
        "canciones": insert_source(conn, nid, "b", "Las canciones populares de la región se cantan en otoño."),
        "otro": insert_source(conn, nid, "c", "El faro funcionaba con aceite y había que subir escalones."),
    }
    assert _top(conn, nid, ids, "luz extraña") == "luces"
    assert _top(conn, nid, ids, "¿una canción popular?") == "canciones"
    assert _top(conn, nid, ids, "cancion popular") == "canciones"


def test_corpus_hit_rates(nb):
    """Bộ câu hỏi mẫu (scripts/eval_search_es_zh.py): trước khi có phần này tiếng Trung Hit@1 = 0.00, tiếng Tây Ban Nha
    0.93 (database riêng). Ở đây database dùng chung với test khác nên ngưỡng thấp hơn số đo một chút."""
    conn, nid = nb
    flush = chunker.HEADING_FLUSH_TOKENS
    chunker.HEADING_FLUSH_TOKENS = 1
    try:
        sids = [_insert_small(conn, nid, t, text) for t, text in {**ES_DOCS, **ZH_DOCS}.items()]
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

    assert hit1(ES_KEYWORD) >= 0.9
    assert hit1(ES_TYPO) >= 0.8
    # _insert_small chia đoạn ~60 token (tiếng Trung: vài đoạn văn một đoạn) - khắt khe kém eval, ngưỡng vẫn cao
    assert hit1(ZH_KEYWORD) >= 0.85


# ------------------------------------------------------------------ nhãn chương / phần / điều

def test_tokens_spanish_numbers_and_ordinals():
    same = focus.tokens
    assert same("Capítulo tercero") == same("capitulo 3") == same("tercer capítulo") == same("3.er capítulo") == [
        "capitulo", "3"]
    assert same("Segunda parte") == same("la 2.ª parte")[1:] == same("parte II") == same("parte dos") == ["parte", "2"]
    assert same("artículo 1.º") == same("artículo primero") == same("Artículo 1") == ["articulo", "1"]
    assert same("capítulo veintiuno") == same("capítulo XXI") == ["capitulo", "21"]
    assert same("parte treinta y dos") == ["parte", "32"]
    assert same("capítulo décimo tercero") == same("capítulo decimotercero") == ["capitulo", "13"]
    assert same("el duodécimo artículo") == ["el", "articulo", "12"]
    # "día" chỉ quy đổi chữ số / số tiếng Tây Ban Nha: "địa vị", "đĩa tám" (tiếng Việt) không thành "día 6" / "día 8"
    assert same("día 3") == ["dia", "3"] and same("địa vị") == ["dia", "vi"] and same("dia tam") == ["dia", "tam"]
    assert focus._TOC.match(" ".join(same("Índice"))) and focus._TOC.match(" ".join(same("Tabla de contenidos")))


def test_tokens_chinese_labels():
    same = focus.tokens
    assert same("第三章 根和水分吸收") == ["章", "3", "根", "和", "水", "分", "吸", "收"]
    assert same("第3章") == same("第三章") == same("第 3 章") == ["章", "3"]
    assert same("第十一条") == same("第11条") == ["条", "11"]
    assert same("第二十五条") == ["条", "25"] and same("第一百零五条") == ["条", "105"]
    assert same("第二部分") == same("第2部分") == ["部分", "2"]
    assert same("附录3") == ["附录", "3"] and same("表３") == ["表", "3"]
    assert same("周一") == ["周", "一"]  # thứ Hai, không phải "tuần 1"
    assert focus._TOC.match(" ".join(same("目录")))


def test_label_variants_spanish_and_chinese():
    assert {"capítulo tres", "capítulo iii", "tercer capítulo", "capítulo tercero"} <= set(
        focus.label_variants("capítulo 3"))
    assert {"segunda parte", "parte segunda", "parte dos"} <= set(focus.label_variants("la 2.ª parte"))
    assert {"第3章", "第三章"} <= set(focus.label_variants("第3章讲了什么"))
    assert {"第12条", "第十二条"} <= set(focus.label_variants("第十二条"))
    assert focus.label_variants("chương 3 nói gì") == []


@pytest.fixture()
def per_doc(client):
    """Mỗi tài liệu mẫu một notebook (đoạn nhỏ: mỗi mục một đoạn)."""
    conn = connect()
    made: dict[str, tuple[str, str]] = {}
    flush = chunker.HEADING_FLUSH_TOKENS
    chunker.HEADING_FLUSH_TOKENS = 1
    try:
        for title, text in {**ES_DOCS, **ZH_DOCS, **EN_DOCS, **VI_DOCS}.items():
            nid = client.post("/api/notebooks", json={"title": title}).json()["id"]
            made[title] = (nid, _insert_small(conn, nid, title, text))
    finally:
        chunker.HEADING_FLUSH_TOKENS = flush
    yield conn, made
    conn.close()
    for nid, _ in made.values():
        client.delete(f"/api/notebooks/{nid}")


def test_focus_by_label_in_spanish_chinese_and_across(per_doc):
    conn, made = per_doc
    wrong = []
    for q, doc, expected in ES_FOCUS + ZH_FOCUS + CROSS_ES_ZH_FOCUS:
        nid, sid = made[doc]
        got = [h for _, h in focus.find_focus(conn, Scope(nid, (sid,)), q).sections]
        if got != expected:
            wrong.append((q, got, expected))
    assert wrong == []


# ------------------------------------------------------------------ migration 025

def test_migration_025_splits_han_and_keeps_fts_in_sync(tmp_path):
    path = tmp_path / "old.db"
    assert migrate(path, target=24) == 24
    old = ["光合作用在叶绿体中进行。第3章Python编程", "数据 库\n𠀀〇豈", "Điện Biên Phủ hoà bình", "  光光  ", "a光", "光"]
    c = connect(path)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb', 'N', 't', 't')")
        c.execute("INSERT INTO sources (id, notebook_id, type, title, status, created_at, updated_at)"
                  " VALUES ('s', 'nb', 'text', 'S', 'ready', 't', 't')")
        for pos, text in enumerate(old):  # search_text kiểu cũ: chữ Hán liền nhau
            c.execute("INSERT INTO chunks (source_id, notebook_id, position, content, search_text, char_start, char_end)"
                      " VALUES ('s', 'nb', ?, ?, ?, 0, ?)", (pos, text, text.replace("Đ", "D"), len(text)))
    c.close()
    assert migrate(path) >= 25
    c = connect(path)
    try:
        rows = [r[0] for r in c.execute("SELECT search_text FROM chunks ORDER BY position")]
        assert rows == [split_han(t.replace("Đ", "D")) for t in old]  # đúng từng ký tự như code mới
        assert rows[2] == "Diện Biên Phủ hoà bình"  # không có chữ Hán: giữ nguyên
        match = lambda q: [r[0] for r in c.execute("SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ?", (q,))]  # noqa: E731
        assert match('"叶 绿 体"') and match('"python"') and match('"数 据"') and match('"𠀀"')
        assert match('"光合作用在叶绿体中进行"') == []  # bản cũ đã được xoá khỏi chỉ mục
        assert match('"dien" "bien" "phu"')
        c.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('integrity-check', 1)")
    finally:
        c.close()
