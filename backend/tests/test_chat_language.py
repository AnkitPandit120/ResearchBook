"""Ngôn ngữ trả lời của chat (notebooks.answer_lang) và dịch câu hỏi khi khác ngôn ngữ tài liệu.

- Mặc định (auto): dòng "NGÔN NGỮ TRẢ LỜI" trước câu hỏi theo ngôn ngữ của câu hỏi; system prompt KHÔNG đổi theo
  câu hỏi (hãng cache lại).
- Cố định (vi / en / fr / zh / es): mục NGÔN NGỮ TRẢ LỜI cuối system prompt + lời nhắc bắt buộc trước câu hỏi; thắng cả chỉ dẫn
  riêng (Tuỳ chỉnh) và Hướng dẫn học tập.
- Hỏi khác ngôn ngữ tài liệu + chế độ tìm kiếm: dịch câu hỏi (1 lần gọi AI nhỏ, có nhớ), tìm bằng cả hai câu;
  lỗi / quá giờ -> tìm bằng câu gốc. Provider giả, KHÔNG gọi API thật.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from test_chat import FakeProvider, _err, chat, default_script, nb  # noqa: F401 - dùng lại fixture

from app.chat import service as chat_service
from app.chat import translate as translate_mod
from app.chat.language import language_block, language_reminder
from app.chat.prompts import SYSTEM_PROMPT
from app.chat.styles import is_broad_question, style_block
from app.db import connect
from app.main import app
from app.providers.base import ChatMessage, StreamEvent, Usage
from app.providers.registry import ModelRegistry, get_registry

TRANSLATION = "Vì sao nhà vua dời đô về Thăng Long?"
FR_QUESTION = "Pourquoi le roi a-t-il quitté la capitale ?"


class LangFake(FakeProvider):
    """Provider giả: lần gọi dịch câu hỏi (system prompt của chat/translate.py) trả bản dịch, còn lại như FakeProvider."""

    def __init__(self):
        super().__init__()
        self.translation = TRANSLATION
        self.translate_calls: list[dict] = []
        self.translate_error = False
        self.translate_delay = 0.0

    def stream_chat(self, messages, system, model, reasoning_level=None, *, max_output_tokens=None):
        if "bộ dịch câu hỏi" in system:
            self.translate_calls.append(dict(messages=messages, system=system, model=model.id,
                                             reasoning_level=reasoning_level, max_output_tokens=max_output_tokens))
            return self._translate()
        return super().stream_chat(messages, system, model, reasoning_level, max_output_tokens=max_output_tokens)

    async def _translate(self):
        if self.translate_delay:
            await asyncio.sleep(self.translate_delay)
        if self.translate_error:
            yield StreamEvent.make_error(_err("overloaded"))
            return
        yield StreamEvent.token(self.translation)
        yield StreamEvent.make_usage(Usage(input_tokens=60, output_tokens=12), "stop")


@pytest.fixture()
def lang_fake(client, tmp_path):
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"models": [
        {"provider": "fake", "model": "fake-1", "label": "Fake 1", "context_window": 200000,
         "max_output_tokens": 4096, "reasoning_levels": ["off", "low", "high"], "default_reasoning": "low"},
        # Model rẻ cùng hãng: dùng để dịch câu hỏi (không dùng model đang chat).
        {"provider": "fake", "model": "fake-mini", "label": "Fake mini", "cheap": True,
         "price": {"input": 0.1, "output": 0.4}},
    ]}), encoding="utf-8")
    provider = LangFake()
    registry = ModelRegistry({"fake": provider}, models)
    app.dependency_overrides[get_registry] = lambda: registry
    translate_mod.clear_cache()
    yield provider
    app.dependency_overrides.pop(get_registry, None)
    translate_mod.clear_cache()


def _set_lang(client, nid, lang):
    r = client.put(f"/api/notebooks/{nid}/answer-lang", json={"answer_lang": lang})
    assert r.status_code == 200 and r.json()["answer_lang"] == lang


def _question_part(call) -> str:
    """Phần tin nhắn cuối từ sau khối tài liệu tới hết câu hỏi."""
    text = call["messages"][-1].text
    return text[text.rfind("</sources>"):] if "</sources>" in text else text


# ------------------------------------------------------------------ chỉ dẫn ngôn ngữ (đơn vị)


def test_language_block_and_reminder_units():
    assert language_block("auto") == "" and language_block(None) == "" and language_block("it") == ""
    fr = language_block("fr")
    assert "=== NGÔN NGỮ TRẢ LỜI ===" in fr and "tiếng Pháp (français)" in fr and "Rédigez" in fr
    assert "<followups>" in fr and "CÁCH TRẢ LỜI RIÊNG" in fr
    assert "English" in language_block("en") and "tiếng Việt" in language_block("vi")

    fixed = language_reminder("en", "fr")   # cố định: không quan tâm ngôn ngữ câu hỏi
    assert "bắt buộc" in fixed and "tiếng Anh (English)" in fixed and "Write the entire answer in English." in fixed
    assert "Pháp" not in fixed and fixed.endswith("\n")

    auto_fr = language_reminder("auto", "fr")
    assert "tiếng Pháp (français) (ngôn ngữ của câu hỏi)" in auto_fr and "Rédigez" in auto_fr
    assert "<followups>" in auto_fr and "chính câu hỏi" in auto_fr and "CÁCH TRẢ LỜI RIÊNG" not in auto_fr
    # Mặc định + chỉ dẫn riêng: chỉ dẫn dặn rõ ngôn ngữ thì được theo.
    assert "CÁCH TRẢ LỜI RIÊNG" in language_reminder("auto", "en", custom_style=True)
    unknown = language_reminder("auto", None)
    assert "cùng ngôn ngữ với câu hỏi" in unknown and "bắt buộc" not in unknown


def test_system_prompt_rules_are_language_neutral():
    # Quy tắc 6 theo thiết lập, gợi ý (quy tắc 8) theo ngôn ngữ trả lời, câu mẫu có bản Anh / Pháp.
    assert "6. NGÔN NGỮ TRẢ LỜI" in SYSTEM_PROMPT and "hỏi tiếng Pháp thì tiếng Pháp" in SYSTEM_PROMPT
    assert "viết bằng ngôn ngữ trả lời (quy tắc 6)" in SYSTEM_PROMPT
    assert "Beyond the documents" in SYSTEM_PROMPT and "En dehors des documents" in SYSTEM_PROMPT
    assert "không chép nguyên câu" in SYSTEM_PROMPT
    # Hiểu tiếng lóng / thiếu dấu ở cả 3 tiếng.
    assert "tl;dr" in SYSTEM_PROMPT and "c koi le" in SYSTEM_PROMPT and "chuong 3 noi gi" in SYSTEM_PROMPT


def test_custom_style_language_precedence():
    auto = style_block("custom", "default", "Luôn xưng tui.", "auto")
    fixed = style_block("custom", "default", "Luôn xưng tui. Trả lời bằng tiếng Việt.", "fr")
    # Mặc định: chỉ dẫn riêng được đổi ngôn ngữ (khi dặn rõ); cố định: thiết lập ngôn ngữ thắng.
    assert "giọng văn, ngôn ngữ trả lời" in auto and "dặn RÕ ngôn ngữ trả lời" in auto
    assert "riêng NGÔN NGỮ TRẢ LỜI thì luôn theo thiết lập" in fixed and "ngôn ngữ trả lời đã cố định" in fixed
    assert "viết bằng ngôn ngữ trả lời đã cố định" not in style_block("default", "default", None, "auto")
    # Không truyền answer_lang: như cũ (Mặc định).
    assert style_block("custom", "default", "X") == style_block("custom", "default", "X", "auto")


def test_question_language_falls_back_to_previous_question():
    history = [ChatMessage("user", "What is chapter 3 about?"), ChatMessage("assistant", "It is about...")]
    assert chat_service.question_language("ok", history) == "en"
    assert chat_service.question_language("Chương 3 nói gì?", history) == "vi"
    assert chat_service.question_language("ok", []) is None


def test_broad_question_detects_english_and_french():
    for q in ("Liệt kê tất cả nhân vật", "so sanh hai doi", "List every character", "Compare the two teams",
              "Give me an overview", "Walk me through the process", "Résume le chapitre 3",
              "resumez la deuxieme partie", "Comparer les deux équipes", "Pourquoi il part ?",
              "Explique en détail", "Quels sont les personnages ?", "Liste toutes les batailles"):
        assert is_broad_question(q), q
    for q in ("Bà Năm là ai?", "Who is Ba Nam?", "Qui est Ba Nam ?"):
        assert not is_broad_question(q), q


# ------------------------------------------------------------------ chỉ dẫn ngôn ngữ qua endpoint chat


def test_auto_mode_follows_question_language_and_keeps_system_prompt(client, lang_fake, nb):  # noqa: F811
    nid, _ = nb
    chat(client, nid, question="Ngô Quyền đánh quân Nam Hán ở đâu?")
    vi_call = lang_fake.calls[-1]
    chat(client, nid, question="Where did Ngo Quyen defeat the Southern Han army?")
    en_call = lang_fake.calls[-1]
    chat(client, nid, question="Où Ngo Quyen a-t-il vaincu l'armée des Han du Sud ?")
    fr_call = lang_fake.calls[-1]
    # System prompt giống hệt nhau giữa các câu hỏi khác ngôn ngữ (cache), Mặc định = như trước.
    assert vi_call["system"] == en_call["system"] == fr_call["system"] == \
        SYSTEM_PROMPT + style_block("default", "default", None)
    assert "=== NGÔN NGỮ TRẢ LỜI ===" not in vi_call["system"]
    # Dòng ngôn ngữ nằm NGAY TRƯỚC câu hỏi, theo ngôn ngữ của câu hỏi.
    for call, needle in ((vi_call, "tiếng Việt (ngôn ngữ của câu hỏi)"),
                         (en_call, "tiếng Anh (English) (ngôn ngữ của câu hỏi)"),
                         (fr_call, "tiếng Pháp (français) (ngôn ngữ của câu hỏi)")):
        part = _question_part(call)
        assert needle in part and part.index("NGÔN NGỮ TRẢ LỜI") < part.index("<question>")
    assert "Write the entire answer in English." in _question_part(en_call)
    # Tài liệu nhỏ (gửi toàn bộ): không dịch câu hỏi.
    assert lang_fake.translate_calls == []


def test_fixed_language_beats_question_custom_style_and_learning(client, lang_fake, nb):  # noqa: F811
    nid, _ = nb
    _set_lang(client, nid, "fr")
    chat(client, nid, question="Ngô Quyền đánh quân Nam Hán ở đâu?")
    first = lang_fake.calls[-1]
    chat(client, nid, question="Where did Ngo Quyen win?")
    second = lang_fake.calls[-1]
    assert first["system"] == second["system"]          # cố định theo notebook: vẫn cache được
    assert first["system"].endswith(language_block("fr"))
    part = _question_part(second)
    assert "NGÔN NGỮ TRẢ LỜI (bắt buộc, người dùng đã cố định): tiếng Pháp (français)" in part
    assert "Rédigez toute la réponse en français." in part and "English" not in part

    # Tuỳ chỉnh dặn trả lời tiếng Việt: thiết lập cố định vẫn thắng, lời nhắc ngôn ngữ đứng sau lời nhắc phong cách.
    client.put(f"/api/notebooks/{nid}/chat-config",
               json={"style": "custom", "length": "default", "custom_prompt": "Luôn trả lời bằng tiếng Việt, xưng tui."})
    chat(client, nid, question="Where did Ngo Quyen win?")
    call = lang_fake.calls[-1]
    assert "riêng NGÔN NGỮ TRẢ LỜI thì luôn theo thiết lập" in call["system"]
    assert call["system"].index("<user_style>") < call["system"].index("=== NGÔN NGỮ TRẢ LỜI ===")
    part = _question_part(call)
    assert part.index("</user_style_reminder>") < part.index("NGÔN NGỮ TRẢ LỜI (bắt buộc")

    # Hướng dẫn học tập + tiếng Anh cố định.
    client.put(f"/api/notebooks/{nid}/chat-config", json={"style": "learning", "length": "default"})
    _set_lang(client, nid, "en")
    chat(client, nid, question="Ngô Quyền là ai?")
    call = lang_fake.calls[-1]
    assert "Hướng dẫn học tập" in call["system"] and call["system"].endswith(language_block("en"))
    assert "Key takeaways" in call["system"]          # tên mục "Ghi nhớ" theo ngôn ngữ trả lời
    part = _question_part(call)
    assert "Hướng dẫn học tập" in part and "Write the entire answer in English." in part

    # Về Mặc định: không còn mục ngôn ngữ cố định.
    _set_lang(client, nid, "auto")
    chat(client, nid, question="Ngô Quyền là ai?")
    assert "=== NGÔN NGỮ TRẢ LỜI ===" not in lang_fake.calls[-1]["system"]


def test_auto_mode_custom_style_may_set_language(client, lang_fake, nb):  # noqa: F811
    nid, _ = nb
    client.put(f"/api/notebooks/{nid}/chat-config",
               json={"style": "custom", "length": "default", "custom_prompt": "Always answer in English."})
    chat(client, nid, question="Ngô Quyền là ai?")
    call = lang_fake.calls[-1]
    assert "giọng văn, ngôn ngữ trả lời" in call["system"]
    assert "chính câu hỏi hoặc CÁCH TRẢ LỜI RIÊNG yêu cầu rõ" in _question_part(call)


def test_context_estimate_counts_language_block(client, lang_fake, nb):  # noqa: F811
    nid, _ = nb
    before = client.post(f"/api/notebooks/{nid}/context-estimate", json={}).json()["estimated_input_tokens"]
    _set_lang(client, nid, "fr")
    after = client.post(f"/api/notebooks/{nid}/context-estimate", json={}).json()["estimated_input_tokens"]
    assert after > before


# ------------------------------------------------------------------ dịch câu hỏi khi khác ngôn ngữ tài liệu

DOC = "\n\n".join(
    [f"## CHƯƠNG {i}: CHUYỆN LÀNG\n\n" + ("Dân làng cấy lúa, đắp đê và mở chợ phiên ven sông. " * 40)
     for i in range(1, 6)]
    + ["## CHƯƠNG 6: DỜI ĐÔ\n\n" + ("Năm 1010, nhà vua dời đô từ Hoa Lư về Thăng Long vì đất rộng, bằng phẳng. " * 30)]
)


@pytest.fixture()
def big_nb(client, monkeypatch):
    """Notebook tài liệu tiếng Việt đủ lớn để phải TÌM KIẾM (ngưỡng gửi toàn bộ hạ xuống 1.000 token)."""
    from test_retrieval import insert_source

    from app.config import settings

    monkeypatch.setattr(settings, "full_context_max_tokens", 1_000)
    nid = client.post("/api/notebooks", json={"title": "Lịch sử"}).json()["id"]
    conn = connect()
    try:
        insert_source(conn, nid, "Biên niên", DOC)
    finally:
        conn.close()
    yield nid
    client.delete(f"/api/notebooks/{nid}")


def _usage_rows(nid):
    conn = connect()
    try:
        return conn.execute("SELECT kind, model_id, input_tokens, output_tokens FROM usage_log WHERE notebook_id = ?"
                            " ORDER BY id", (nid,)).fetchall()
    finally:
        conn.close()


def test_question_in_other_language_is_translated_for_search(client, lang_fake, big_nb, monkeypatch):
    nid = big_nb
    seen: list[tuple] = []
    real = chat_service._retrieve

    def spy(*args, **kw):
        seen.append(kw.get("extra_queries", ()))
        return real(*args, **kw)

    monkeypatch.setattr(chat_service, "_retrieve", spy)
    r, events = chat(client, nid, question=FR_QUESTION)
    assert r.status_code == 200
    start = dict(events)["start"]
    assert start["retrieval"]["mode"] == "search"
    assert start["retrieval"]["translated_query"] == TRANSLATION
    assert seen[-1] == (TRANSLATION,)
    # Một lần gọi dịch, bằng model RẺ cùng hãng, mức suy luận thấp nhất; câu hỏi là dữ liệu (escape, trong thẻ).
    assert len(lang_fake.translate_calls) == 1
    tcall = lang_fake.translate_calls[0]
    assert tcall["model"] == "fake:fake-mini" and "tiếng Việt" in tcall["system"]
    assert tcall["messages"][-1].content == f"<question>\n{FR_QUESTION}\n</question>"
    # Câu trả lời vẫn bằng tiếng Pháp (ngôn ngữ câu hỏi) dù tìm bằng bản dịch tiếng Việt.
    assert "tiếng Pháp (français) (ngôn ngữ của câu hỏi)" in _question_part(lang_fake.calls[-1])
    # Đoạn nói về dời đô được tìm thấy nhờ bản dịch (từ khoá tiếng Việt).
    assert "dời đô" in lang_fake.calls[-1]["messages"][-1].text
    # Chi phí: một dòng cho lần dịch (model rẻ) + một dòng cho câu trả lời, cùng loại "chat".
    rows = _usage_rows(nid)
    assert [(k, m) for k, m, *_ in rows] == [("chat", "fake:fake-mini"), ("chat", "fake:fake-1")]
    # Lưu lại để hiện dưới câu trả lời sau khi tải lại trang.
    msg = client.get(f"/api/notebooks/{nid}/messages").json()[-1]
    assert msg["usage"]["translated_query"] == TRANSLATION

    # Thử lại (regenerate): dùng bản dịch đã nhớ, không gọi / không tính tiền lần nữa.
    user_id = start["user_message_id"]
    _, events = chat(client, nid, retry_of=user_id)
    assert dict(events)["start"]["retrieval"]["translated_query"] == TRANSLATION
    assert len(lang_fake.translate_calls) == 1
    assert len(_usage_rows(nid)) == 3


def test_no_translation_when_same_language(client, lang_fake, big_nb):
    # Cùng ngôn ngữ với tài liệu.
    _, events = chat(client, big_nb, question="Vì sao nhà vua dời đô?")
    assert dict(events)["start"]["retrieval"]["mode"] == "search"
    assert dict(events)["start"]["retrieval"]["translated_query"] is None
    # Câu quá ngắn: theo ngôn ngữ câu hỏi trước (cũng tiếng Việt) -> không dịch.
    chat(client, big_nb, question="ok")
    assert lang_fake.translate_calls == []


def test_no_translation_when_whole_notebook_is_sent(client, lang_fake, nb):  # noqa: F811
    # Tài liệu nhỏ, gửi toàn bộ: AI đọc hết, không cần dịch.
    nid, _ = nb
    _, events = chat(client, nid, question=FR_QUESTION)
    assert dict(events)["start"]["retrieval"]["mode"] == "full"
    assert dict(events)["start"]["retrieval"]["translated_query"] is None
    assert lang_fake.translate_calls == []


def test_translation_failure_falls_back_to_original_question(client, lang_fake, big_nb):
    lang_fake.translate_error = True
    r, events = chat(client, big_nb, question=FR_QUESTION)
    assert r.status_code == 200 and [e for e, _ in events][-1] == "done"
    assert dict(events)["start"]["retrieval"]["translated_query"] is None
    assert len(lang_fake.translate_calls) == 1
    assert "translated_query" not in client.get(f"/api/notebooks/{big_nb}/messages").json()[-1]["usage"]
    # Model vừa lỗi: nghỉ dịch bằng model đó một lúc (không bắt người dùng chờ ở mọi câu hỏi).
    lang_fake.translate_error = False
    _, events = chat(client, big_nb, question=FR_QUESTION)
    assert dict(events)["start"]["retrieval"]["translated_query"] is None
    assert len(lang_fake.translate_calls) == 1
    # Hết thời gian nghỉ: thử dịch lại (lỗi không được nhớ như một bản dịch) và lần này được.
    translate_mod._cooldown.clear()
    _, events = chat(client, big_nb, question=FR_QUESTION)
    assert dict(events)["start"]["retrieval"]["translated_query"] == TRANSLATION
    assert len(lang_fake.translate_calls) == 2


def test_translation_timeout_falls_back(client, lang_fake, big_nb, monkeypatch):
    monkeypatch.setattr(translate_mod, "TIMEOUT", 0.05)
    lang_fake.translate_delay = 0.5
    r, events = chat(client, big_nb, question=FR_QUESTION)
    assert r.status_code == 200 and [e for e, _ in events][-1] == "done"
    assert dict(events)["start"]["retrieval"]["translated_query"] is None
    assert "fake:fake-mini" in translate_mod._cooldown     # model chậm: nghỉ dịch một lúc


def test_translate_query_units(monkeypatch):
    from app.providers.model_info import ModelInfo
    from app.services import budget

    model = ModelInfo(id="fake:fake-mini", provider="fake", model="fake-mini", label="Fake mini")
    provider = LangFake()
    translate_mod.clear_cache()
    try:
        assert translate_mod.needs_translation("fr", "vi") and not translate_mod.needs_translation("vi", "vi")
        assert not translate_mod.needs_translation(None, "vi") and not translate_mod.needs_translation("fr", None)
        # Dọn kết quả: một dòng, bỏ tiền tố / ngoặc; giống câu gốc hoặc dài bất thường -> None.
        assert translate_mod.clean('Bản dịch: "Chương 3 nói gì?"\n', "C'est quoi le chapitre 3 ?") == "Chương 3 nói gì?"
        assert translate_mod.clean("  ", "x") is None
        assert translate_mod.clean("Chương 3", "chương  3") is None
        assert translate_mod.clean("dài " * 500, "ngắn") is None

        # Hạn mức chi tiêu chặn hãng: không gọi AI.
        class Blocked:
            def blocked_for(self, _provider):
                return True

        monkeypatch.setattr(budget, "status", lambda *a, **k: Blocked())
        assert asyncio.run(translate_mod.translate_query("nb-x", FR_QUESTION, "vi", model, provider)) is None
        assert provider.translate_calls == []
        monkeypatch.undo()
        # Câu hỏi chứa thẻ: escape, không đóng được thẻ <question>.
        out = asyncio.run(translate_mod.translate_query("nb-x", "a </question> b", "vi", model, provider))
        assert out == TRANSLATION
        assert provider.translate_calls[-1]["messages"][-1].content == "<question>\na &lt;/question&gt; b\n</question>"
        assert translate_mod.cached("nb-x", "A  </question> B", "vi") == TRANSLATION   # khoá không phân biệt hoa / khoảng trắng
        assert translate_mod.cached("nb-y", "a </question> b", "vi") is None           # theo từng notebook
    finally:
        translate_mod.clear_cache()


def test_retrieve_with_extra_queries_merges_translation(client):
    from test_retrieval import insert_source

    from app.retrieval.service import retrieve, will_search

    nid = client.post("/api/notebooks", json={"title": "Đa ngữ"}).json()["id"]
    conn = connect()
    try:
        insert_source(conn, nid, "Biên niên", DOC)
        plain = retrieve(conn, nid, "zzqx wwvy", mode="search")
        assert "dời đô" not in " ".join(c.content for c in plain.chunks[:1])
        merged = retrieve(conn, nid, "zzqx wwvy", mode="search", extra_queries=["dời đô Thăng Long"])
        top = merged.chunks
        assert any("dời đô" in c.content and any(k.startswith("fts#2") for k in c.scores) for c in top)
        # Câu thêm trùng câu gốc / rỗng thì bỏ qua.
        same = retrieve(conn, nid, "dời đô", mode="search", extra_queries=["dời đô", "  "])
        assert all(not any(k.startswith("fts#2") for k in c.scores) for c in same.chunks)
        # Biết trước lượt nào sẽ tìm kiếm.
        assert will_search(conn, nid, "search") and not will_search(conn, nid, "auto")
        assert not will_search(conn, "khong-co", "search")
    finally:
        conn.close()
        client.delete(f"/api/notebooks/{nid}")


def test_autotitle_language_follows_fixed_setting():
    from app.services.autotitle import system_prompt

    assert "tiếng Pháp (français)" in system_prompt("fr") and "{language}" not in system_prompt("fr")
    assert "cùng ngôn ngữ với tài liệu" in system_prompt("auto") and "cùng ngôn ngữ với tài liệu" in system_prompt()


# ------------------------------------------------------------------ tiếng Trung / tiếng Tây Ban Nha (1.9.8)

ZH_QUESTION = "国王为什么要迁都？"
ES_QUESTION = "¿Por qué el rey trasladó la capital?"

def test_chinese_and_spanish_language_units():
    zh = language_block("zh")
    assert "tiếng Trung giản thể (简体中文)" in zh and "请用简体中文撰写完整的回答。" in zh and "<followups>" in zh
    es = language_block("es")
    assert "tiếng Tây Ban Nha (español)" in es and "Escribe toda la respuesta en español." in es
    assert "tiếng Trung giản thể (简体中文) (ngôn ngữ của câu hỏi)" in language_reminder("auto", "zh")
    assert "Escribe toda la respuesta en español." in language_reminder("auto", "es")
    fixed = language_reminder("zh", "es")
    assert "bắt buộc" in fixed and "简体中文" in fixed and "español" not in fixed
    # Chỉ dẫn riêng không đổi được ngôn ngữ đã cố định (zh / es như vi / en / fr).
    for lang in ("zh", "es"):
        block = style_block("custom", "default", "Trả lời bằng tiếng Việt.", lang)
        assert "riêng NGÔN NGỮ TRẢ LỜI thì luôn theo thiết lập" in block and "ngôn ngữ trả lời đã cố định" in block
    assert "hỏi tiếng Trung thì tiếng Trung giản thể" in SYSTEM_PROMPT and "tiếng Tây Ban Nha" in SYSTEM_PROMPT
    assert chat_service.question_language(ZH_QUESTION, []) == "zh"
    assert chat_service.question_language(ES_QUESTION, []) == "es"
    history = [ChatMessage("user", "第三章讲了什么？"), ChatMessage("assistant", "...")]
    assert chat_service.question_language("ok", history) == "zh"
    # Dịch câu hỏi: zh / es là ngôn ngữ dịch được (cả chiều đi lẫn chiều về).
    assert translate_mod.needs_translation("zh", "vi") and translate_mod.needs_translation("es", "en")
    assert translate_mod.needs_translation("vi", "zh") and not translate_mod.needs_translation("es", "es")
    assert translate_mod.clean("翻译：国王为什么迁都？", "Why?") == "国王为什么迁都？"
    assert translate_mod.clean("Traducción: ¿Por qué?", "Why?") == "¿Por qué?"

def test_chinese_and_spanish_answers_in_chat(client, lang_fake, nb):  # noqa: F811
    nid, _ = nb
    chat(client, nid, question="吴权在哪里打败了南汉军队？")
    zh_call = lang_fake.calls[-1]
    chat(client, nid, question="¿Dónde derrotó Ngo Quyen al ejército de los Han del Sur?")
    es_call = lang_fake.calls[-1]
    assert zh_call["system"] == es_call["system"]                 # Mặc định: system prompt không đổi (cache)
    assert "tiếng Trung giản thể (简体中文) (ngôn ngữ của câu hỏi)" in _question_part(zh_call)
    assert "tiếng Tây Ban Nha (español) (ngôn ngữ của câu hỏi)" in _question_part(es_call)
    _set_lang(client, nid, "es")
    chat(client, nid, question="吴权是谁？")
    call = lang_fake.calls[-1]
    assert call["system"].endswith(language_block("es"))
    part = _question_part(call)
    assert "NGÔN NGỮ TRẢ LỜI (bắt buộc, người dùng đã cố định): tiếng Tây Ban Nha (español)" in part
    _set_lang(client, nid, "zh")
    chat(client, nid, question="Who is Ngo Quyen?")
    assert lang_fake.calls[-1]["system"].endswith(language_block("zh"))

@pytest.mark.parametrize("question", [ZH_QUESTION, ES_QUESTION])
def test_chinese_and_spanish_questions_are_translated_for_search(client, lang_fake, big_nb, question):
    r, events = chat(client, big_nb, question=question)
    assert r.status_code == 200
    start = dict(events)["start"]
    assert start["retrieval"]["mode"] == "search" and start["retrieval"]["translated_query"] == TRANSLATION
    tcall = lang_fake.translate_calls[-1]
    assert "tiếng Việt" in tcall["system"] and tcall["messages"][-1].content == f"<question>\n{question}\n</question>"
    assert "dời đô" in lang_fake.calls[-1]["messages"][-1].text

def test_autotitle_and_followups_in_chinese_and_spanish():
    from app.chat.followups import parse_questions
    from app.services.autotitle import _clean_generated_title, system_prompt

    assert "tiếng Trung giản thể (简体中文)" in system_prompt("zh") and "tiếng Tây Ban Nha (español)" in system_prompt("es")
    assert "tiếng Trung thì tiếng Trung giản thể" in system_prompt("auto")
    assert _clean_generated_title("标题：《红楼梦》人物关系研究。") == "《红楼梦》人物关系研究"
    assert _clean_generated_title("Título: La Revolución francesa") == "La Revolución francesa"
    assert parse_questions("1、原因？\n2. 谁是主角？\n- ¿Qué pasa después?") == ["原因？", "谁是主角？", "¿Qué pasa después?"]

DE_QUESTION = "Warum hat der König die Hauptstadt verlegt?"

def test_german_language_units():
    from app.chat.followups import parse_questions
    from app.services.autotitle import _clean_generated_title, system_prompt

    de = language_block("de")
    assert "tiếng Đức (Deutsch)" in de and "Schreibe die gesamte Antwort auf Deutsch." in de and "<followups>" in de
    assert "tiếng Đức (Deutsch) (ngôn ngữ của câu hỏi)" in language_reminder("auto", "de")
    fixed = language_reminder("de", "es")
    assert "bắt buộc" in fixed and "Deutsch" in fixed and "español" not in fixed
    block = style_block("custom", "default", "Trả lời bằng tiếng Việt.", "de")
    assert "riêng NGÔN NGỮ TRẢ LỜI thì luôn theo thiết lập" in block
    assert "hỏi tiếng Đức thì tiếng" in SYSTEM_PROMPT
    assert chat_service.question_language(DE_QUESTION, []) == "de"
    history = [ChatMessage("user", "Worum geht es in Kapitel 3?"), ChatMessage("assistant", "...")]
    assert chat_service.question_language("ok", history) == "de"
    assert translate_mod.needs_translation("de", "vi") and translate_mod.needs_translation("en", "de")
    assert not translate_mod.needs_translation("de", "de")
    assert translate_mod.clean("Übersetzung: Warum?", "Tại sao?") == "Warum?"
    assert "tiếng Đức (Deutsch)" in system_prompt("de") and "tiếng Đức thì tiếng Đức" in system_prompt("auto")
    assert _clean_generated_title("Titel: „Die Verwandlung“.") == "Die Verwandlung"
    assert _clean_generated_title("Titel: Die Verwandlung von Kafka.") == "Die Verwandlung von Kafka"
    assert parse_questions("1. Warum?\n- Was passiert danach?") == ["Warum?", "Was passiert danach?"]
    # Hỏi AI trên mọi notebook: trả lời bằng tiếng Đức khi hỏi bằng tiếng Đức.
    from app.chat.ask import language_line

    line = language_line(DE_QUESTION)
    assert "tiếng Đức (Deutsch)" in line and "Schreibe die gesamte Antwort auf Deutsch." in line

def test_german_answers_in_chat(client, lang_fake, nb):  # noqa: F811
    nid, _ = nb
    chat(client, nid, question="Wo besiegte Ngo Quyen das Heer der Südlichen Han?")
    de_call = lang_fake.calls[-1]
    assert "tiếng Đức (Deutsch) (ngôn ngữ của câu hỏi)" in _question_part(de_call)
    _set_lang(client, nid, "de")
    chat(client, nid, question="Who is Ngo Quyen?")
    call = lang_fake.calls[-1]
    assert call["system"].endswith(language_block("de"))
    assert "NGÔN NGỮ TRẢ LỜI (bắt buộc, người dùng đã cố định): tiếng Đức (Deutsch)" in _question_part(call)

def test_german_question_is_translated_for_search(client, lang_fake, big_nb):
    r, events = chat(client, big_nb, question=DE_QUESTION)
    assert r.status_code == 200
    start = dict(events)["start"]
    assert start["retrieval"]["mode"] == "search" and start["retrieval"]["translated_query"] == TRANSLATION
    tcall = lang_fake.translate_calls[-1]
    assert "tiếng Việt" in tcall["system"] and tcall["messages"][-1].content == f"<question>\n{DE_QUESTION}\n</question>"
