"""Ngôn ngữ trả lời của notebook + đoán ngôn ngữ câu hỏi / tài liệu (app/services/langdetect.py)."""

from __future__ import annotations

import time

import pytest

from app.db import connect
from app.services.langdetect import detect, detect_doc, effective_lang, notebook_doc_lang

FR_TEXT = "Le changement climatique est un défi majeur pour les sociétés, et les gouvernements doivent agir. " * 30
EN_TEXT = "Climate change is a major challenge for societies, and governments must act quickly on it. " * 30
VI_TEXT = "Biến đổi khí hậu là thách thức lớn với các xã hội, và chính phủ cần hành động nhanh chóng. " * 30


@pytest.mark.parametrize("question,lang", [
    ("What is chapter 3 about?", "en"),
    ("Who is the main character?", "en"),
    ("C'est quoi le chapitre 3 ?", "fr"),
    ("Quel est le rôle de Marie dans la deuxième partie ?", "fr"),
    ("resume la deuxieme partie stp", "fr"),           # tiếng Pháp gõ không dấu
    ("Chương 3 nói gì?", "vi"),
    ("chuong 3 noi gi", "vi"),                         # tiếng Việt gõ không dấu
    ("giai thich thue carbon", "vi"),
    ("¿De qué trata el capítulo 3?", None),            # tiếng Tây Ban Nha: không nhận nhầm thành tiếng Pháp
    ("OK", None),
])
def test_detect_question(question, lang):
    assert detect(question) == lang


def test_detect_document():
    assert detect_doc(FR_TEXT) == "fr"
    assert detect_doc(EN_TEXT) == "en"
    assert detect_doc(VI_TEXT) == "vi"
    assert detect_doc("El cambio climático es un gran desafío y los gobiernos deben actuar rápido. " * 20) == ""
    assert detect_doc("気候変動は大きな課題です。" * 50) == ""


def test_effective_lang():
    assert effective_lang("fr", "Chương 3 nói gì?", "vi") == "fr"        # cố định: luôn ngôn ngữ đó
    assert effective_lang("auto", "Who is the hero?", "vi") == "en"       # mặc định: theo câu hỏi
    assert effective_lang("auto", None, "fr") == "fr"                     # Studio: theo tài liệu
    assert effective_lang("auto", "OK", None) is None


def test_answer_lang_endpoint_keeps_order(client, notebook):
    assert notebook["answer_lang"] == "auto"
    r = client.put(f"/api/notebooks/{notebook['id']}/answer-lang", json={"answer_lang": "fr"})
    assert r.status_code == 200
    assert r.json()["answer_lang"] == "fr"
    assert r.json()["updated_at"] == notebook["updated_at"]   # thiết lập, không đẩy notebook lên đầu danh sách
    assert client.get(f"/api/notebooks/{notebook['id']}").json()["answer_lang"] == "fr"
    assert client.put(f"/api/notebooks/{notebook['id']}/answer-lang", json={"answer_lang": "de"}).status_code == 422


def _wait_ready(client, nb_id: str) -> None:
    for _ in range(100):
        rows = client.get(f"/api/notebooks/{nb_id}/sources").json()
        if rows and all(s["status"] in ("ready", "error") for s in rows):
            return
        time.sleep(0.05)
    raise AssertionError("nguồn chưa xử lý xong")


def test_document_language_is_stored_and_summarised(client, notebook):
    nb = notebook["id"]
    client.post(f"/api/notebooks/{nb}/sources/text", json={"title": "fr", "text": FR_TEXT})
    _wait_ready(client, nb)
    conn = connect()
    try:
        assert [r[0] for r in conn.execute("SELECT doc_lang FROM sources WHERE notebook_id = ?", (nb,))] == ["fr"]
        assert notebook_doc_lang(conn, nb) == "fr"
        # Nguồn cũ chưa phân tích (doc_lang NULL) được tính bù khi cần.
        with conn:
            conn.execute("UPDATE sources SET doc_lang = NULL WHERE notebook_id = ?", (nb,))
        assert notebook_doc_lang(conn, nb) == "fr"
    finally:
        conn.close()
    # Trộn hai tiếng gần ngang nhau: không có ngôn ngữ chính.
    client.post(f"/api/notebooks/{nb}/sources/text", json={"title": "vi", "text": VI_TEXT})
    _wait_ready(client, nb)
    conn = connect()
    try:
        assert notebook_doc_lang(conn, nb) is None
    finally:
        conn.close()
