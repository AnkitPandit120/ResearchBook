"""Studio theo "Ngôn ngữ trả lời" của notebook (Việt / Anh / Pháp / Trung / Tây Ban Nha): chọn ngôn ngữ cho mỗi lần chạy, prompt và nhãn
định dạng theo ngôn ngữ, tiêu đề ghi chú, người dẫn podcast + giọng đọc, xuất Markdown, và bộ đọc nhãn ở giao diện
(frontend/src/components/studio/markers.ts) đọc được nhãn của mọi ngôn ngữ lẫn nhãn tiếng Việt cũ."""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx
import pytest
from conftest import wait_for_source
from test_studio import ScriptedProvider, run
from test_studio_audio import FakeGemini

from app.main import app
from app.providers.base import StreamEvent, Usage
from app.providers.gemini import GeminiProvider
from app.providers.registry import ModelRegistry, get_registry
from app.studio import audio as audio_mod
from app.studio import service as studio_service
from app.studio.export import export_lang, note_to_markdown
from app.studio.prompts import (HOST_NAMES, LANGS, SYSTEM_PROMPT, TASKS, WORDS, flashcard_instructions,
                                language_rule, note_title, quiz_instructions, system_prompt, task_instructions)

EN_TEXT = ("The French Revolution began in 1789 when the people of Paris stormed the Bastille. It ended the monarchy "
           "and the king was executed in 1793. Napoleon took power in 1799 and became emperor in 1804. ") * 6
FR_TEXT = ("La Révolution française commence en 1789 avec la prise de la Bastille par le peuple de Paris. Elle met "
           "fin à la monarchie et le roi est exécuté en 1793. Napoléon prend le pouvoir en 1799. ") * 6
VI_TEXT = "Năm 938 Ngô Quyền thắng ở Bạch Đằng. Năm 1010 Lý Thái Tổ dời đô về Thăng Long."

SCRIPTS = {
    "vi": "Minh: Chào Lan, hôm nay kể chuyện Bạch Đằng nhé [1].\nLan: Vâng, năm 938 Ngô Quyền thắng [1].",
    "en": "James: Welcome back, Emma! Today it's the French Revolution [1].\n**Emma:** It all began in 1789 [1].",
    "fr": "Hugo : Bonjour Léa, on parle de la Révolution [1].\nLéa : Oui, tout commence en 1789 [1].",
    "zh": "小明：小雅你好，今天我们聊聊法国大革命 [1]。\n**小雅：** 好的，一切始于 1789 年 [1]。",
    "es": "Carlos: ¡Hola, Lucía! Hoy hablamos de la Revolución francesa [1].\nLucía: Sí, todo empezó en 1789 [1].",
    "de": "Jonas: Hallo Lena, heute geht es um die Französische Revolution [1].\n**Lena:** Ja, alles begann 1789 [1].",
}
# Tên ngôn ngữ trong mục NGÔN NGỮ ĐẦU RA của prompt -> mã ngôn ngữ (kịch bản giả trả về theo đó).
PROMPT_LANG = {"tiếng Anh (English)": "en", "tiếng Pháp (français)": "fr", "tiếng Trung giản thể (简体中文)": "zh",
               "tiếng Tây Ban Nha (español)": "es", "tiếng Đức (Deutsch)": "de"}

class LangProvider(ScriptedProvider):
    """Kịch bản podcast theo ngôn ngữ của yêu cầu (đọc từ mục NGÔN NGỮ ĐẦU RA); tác vụ khác như ScriptedProvider."""

    async def _gen_for(self, prompt, n):
        if "KỊCH BẢN" in prompt or "BÀI ĐỌC" in prompt:
            lang = next((code for name, code in PROMPT_LANG.items() if name in prompt), "vi")
            yield StreamEvent.token(SCRIPTS[lang])
            yield StreamEvent.make_usage(Usage(input_tokens=100, output_tokens=60))
            return
        async for ev in super()._gen_for(prompt, n):
            yield ev

@pytest.fixture()
def studio(client, tmp_path, monkeypatch):
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"models": [
        {"provider": "fake", "model": "cheap", "label": "Cheap", "cheap": True, "context_window": 1000000,
         "reasoning_levels": ["off", "low", "high"]}]}), encoding="utf-8")
    provider = LangProvider()
    gemini = GeminiProvider("AIzaTESTKEY000000000000000000000000000")
    app.dependency_overrides[get_registry] = lambda: ModelRegistry({"fake": provider, "gemini": gemini}, models)
    fake = FakeGemini()
    real = httpx.AsyncClient
    monkeypatch.setattr(audio_mod.httpx, "AsyncClient",
                        lambda *a, **kw: real(transport=httpx.MockTransport(fake.handler), timeout=10))
    yield provider, fake
    app.dependency_overrides.pop(get_registry, None)

def _notebook(client, text: str, title: str = "Nguồn") -> str:
    nid = client.post("/api/notebooks", json={"title": "Studio ngôn ngữ"}).json()["id"]
    sid = client.post(f"/api/notebooks/{nid}/sources/text", json={"title": title, "text": text}).json()["id"]
    wait_for_source(client, sid)
    return nid

@pytest.fixture()
def nb_vi(client):
    nid = _notebook(client, VI_TEXT, "Lịch sử")
    yield nid
    client.delete(f"/api/notebooks/{nid}")

@pytest.fixture()
def nb_en(client):
    nid = _notebook(client, EN_TEXT, "Revolution")
    yield nid
    client.delete(f"/api/notebooks/{nid}")

@pytest.fixture()
def nb_fr(client):
    nid = _notebook(client, FR_TEXT, "Révolution")
    yield nid
    client.delete(f"/api/notebooks/{nid}")

def _set_lang(client, nid: str, lang: str) -> None:
    assert client.put(f"/api/notebooks/{nid}/answer-lang", json={"answer_lang": lang}).status_code == 200

def _note(client, events) -> dict:
    return client.get(f"/api/notes/{dict(events)['done']['note_id']}").json()

# ------------------------------------------------------------------ chọn ngôn ngữ cho mỗi lần chạy

def test_auto_follows_documents_then_vietnamese(client, studio, nb_vi, nb_en, nb_fr):
    provider, _ = studio
    for nid, lang, title in ((nb_vi, "vi", "Tóm tắt nguồn"), (nb_en, "en", "Source summary"),
                             (nb_fr, "fr", "Résumé des sources")):
        _, ev = run(client, nid, "summary")
        assert dict(ev)["start"]["lang"] == lang
        note = _note(client, ev)
        assert note["title"].startswith(title + " · ") and note["meta"]["lang"] == lang
        call = provider.calls[-1]
        assert call["system"] == system_prompt(lang)
        assert call["messages"][-1].content.rstrip().endswith(language_rule(lang, auto=True))
    assert client.get(f"/api/notebooks/{nb_en}/studio/lang").json() == {
        "lang": "en", "setting": "auto", "doc_lang": "en", "hosts": {"Minh": "James", "Lan": "Emma"}}

def test_auto_follows_the_language_of_the_description(client, studio, nb_vi, nb_en):
    _, ev = run(client, nb_vi, "faq", topic="What caused the battle and who won?")
    assert dict(ev)["start"]["lang"] == "en"
    _, ev = run(client, nb_vi, "faq", topic="这场战役的原因和结果")
    assert dict(ev)["start"]["lang"] == "zh" and _note(client, ev)["title"].startswith("常见问题 · ")
    _, ev = run(client, nb_en, "timeline", topic="¿Cuáles fueron las causas de la revolución?")
    assert dict(ev)["start"]["lang"] == "es" and _note(client, ev)["title"].startswith("Cronología · ")
    _, ev = run(client, nb_en, "faq", topic="Les causes de la Révolution et le rôle du peuple")
    assert dict(ev)["start"]["lang"] == "fr"
    _, ev = run(client, nb_en, "study_guide", topic="Nguyên nhân của cách mạng là gì?")
    assert dict(ev)["start"]["lang"] == "vi"
    # Mô tả không nhận ra ngôn ngữ (chỉ có tên riêng): theo tài liệu.
    _, ev = run(client, nb_en, "mindmap", topic="Napoleon Bonaparte")
    assert dict(ev)["start"]["lang"] == "en"

def test_fixed_setting_wins(client, studio, nb_vi):
    provider, _ = studio
    _set_lang(client, nb_vi, "fr")
    assert client.get(f"/api/notebooks/{nb_vi}/studio/lang").json() == {
        "lang": "fr", "setting": "fr", "doc_lang": None, "hosts": {"Minh": "Hugo", "Lan": "Léa"}}
    _, ev = run(client, nb_vi, "quiz", count=5, topic="Trận Bạch Đằng năm 938")       # mô tả tiếng Việt vẫn ra tiếng Pháp
    assert dict(ev)["start"]["lang"] == "fr"
    prompt = provider.calls[-1]["messages"][-1].content
    assert "### Question 1." in prompt and "**Réponse :**" in prompt and "**Explication :**" in prompt
    assert "**Đáp án:**" not in prompt and "### Câu" not in prompt
    assert prompt.rstrip().endswith(language_rule("fr", auto=False))
    assert "<topic>" in language_rule("fr", auto=True) and "<topic>" not in language_rule("fr", auto=False)
    note = _note(client, ev)
    assert note["title"].startswith("Quiz de 5 questions · ") and note["meta"]["lang"] == "fr"
    _set_lang(client, nb_vi, "en")
    _, ev = run(client, nb_vi, "flashcards", count=6)
    prompt = provider.calls[-1]["messages"][-1].content
    assert "### Card 1" in prompt and "**Question:**" in prompt and "**Answer:**" in prompt and "Card 6" in prompt
    assert _note(client, ev)["title"].startswith("6 flashcards · ")
    _set_lang(client, nb_vi, "vi")
    _, ev = run(client, nb_vi, "flashcards", count=6, topic="Write it in English please")
    assert dict(ev)["start"]["lang"] == "vi" and _note(client, ev)["title"].startswith("Thẻ ghi nhớ 6 thẻ · ")
    # Tiếng Trung / Tây Ban Nha cố định.
    _set_lang(client, nb_vi, "zh")
    assert client.get(f"/api/notebooks/{nb_vi}/studio/lang").json() == {
        "lang": "zh", "setting": "zh", "doc_lang": None, "hosts": {"Minh": "小明", "Lan": "小雅"}}
    _, ev = run(client, nb_vi, "quiz", count=5)
    prompt = provider.calls[-1]["messages"][-1].content
    assert dict(ev)["start"]["lang"] == "zh" and provider.calls[-1]["system"] == system_prompt("zh")
    assert "### 第 1 题：" in prompt and "**答案：**" in prompt and "**解析：**" in prompt and "第 5 题" in prompt
    assert "请用简体中文撰写全部内容。" in prompt and "### Câu" not in prompt
    assert _note(client, ev)["title"].startswith("5 题测验 · ")
    _set_lang(client, nb_vi, "es")
    assert client.get(f"/api/notebooks/{nb_vi}/studio/lang").json()["hosts"] == {"Minh": "Carlos", "Lan": "Lucía"}
    _, ev = run(client, nb_vi, "flashcards", count=6)
    prompt = provider.calls[-1]["messages"][-1].content
    assert "### Tarjeta 1" in prompt and "**Pregunta:**" in prompt and "**Respuesta:**" in prompt
    assert "Redacta todo el resultado en español." in prompt
    assert _note(client, ev)["title"].startswith("6 tarjetas de estudio · ")
    # Tiếng Đức cố định.
    _set_lang(client, nb_vi, "de")
    assert client.get(f"/api/notebooks/{nb_vi}/studio/lang").json() == {
        "lang": "de", "setting": "de", "doc_lang": None, "hosts": {"Minh": "Jonas", "Lan": "Lena"}}
    _, ev = run(client, nb_vi, "quiz", count=5)
    prompt = provider.calls[-1]["messages"][-1].content
    assert dict(ev)["start"]["lang"] == "de" and provider.calls[-1]["system"] == system_prompt("de")
    assert "### Frage 1. <Fragetext>" in prompt and "**Antwort:**" in prompt and "**Erklärung:**" in prompt
    assert "Verfasse das gesamte Ergebnis auf Deutsch." in prompt and "### Câu" not in prompt
    assert _note(client, ev)["title"].startswith("Quiz mit 5 Fragen · ")
    _, ev = run(client, nb_vi, "flashcards", count=6)
    prompt = provider.calls[-1]["messages"][-1].content
    assert "### Karte 1" in prompt and "**Frage:**" in prompt and "**Antwort:**" in prompt
    assert _note(client, ev)["title"].startswith("6 Lernkarten · ")
    assert client.get("/api/notebooks/khong-co/studio/lang").status_code == 404

def test_map_reduce_in_output_language(client, studio, monkeypatch):
    provider, _ = studio
    text = "\n\n".join(f"Chapter {i}. " + " ".join(f"Sentence {j} of chapter {i} tells the history of France."
                                                   for j in range(40)) for i in range(12))
    nid = _notebook(client, text, "Long book")
    try:
        _set_lang(client, nid, "fr")
        monkeypatch.setattr(studio_service, "part_budget_for", lambda model: 1500)
        monkeypatch.setattr(studio_service, "REDUCE_BUDGET_SHARE", 0.024)                 # gộp ghi chú nhiều tầng
        _, ev = run(client, nid, "timeline")
        assert dict(ev)["start"]["strategy"] == "map_reduce" and ev[-1][0] == "done", ev[-1]
        prompts = [c["messages"][-1].content for c in provider.calls]
        maps = [p for p in prompts if "Đây là PHẦN" in p]
        merges = [p for p in prompts if p.rstrip().endswith("Viết bằng tiếng Pháp (français).")]
        final = [p for p in prompts if "<notes>" in p][-1]
        assert maps and all("viết bằng tiếng Pháp (français)" in p for p in maps) and merges
        assert all(c["system"] == system_prompt("fr") for c in provider.calls)
        assert "## Personnages clés" in final and final.rstrip().endswith(language_rule("fr"))
        assert _note(client, ev)["title"].startswith("Chronologie · ")
    finally:
        client.delete(f"/api/notebooks/{nid}")

# ------------------------------------------------------------------ prompt, nhãn, tiêu đề

def test_prompts_per_language():
    assert "Sau câu trả lời, đề xuất" not in SYSTEM_PROMPT and "Bảo mật" in SYSTEM_PROMPT   # bỏ quy tắc gợi ý của chat
    assert SYSTEM_PROMPT == system_prompt("vi") == system_prompt(None) == system_prompt("it")
    assert "Write the entire output in English." in system_prompt("en")
    assert "Rédigez l'intégralité du résultat en français." in system_prompt("fr")
    assert "请用简体中文撰写全部内容。" in system_prompt("zh") and "Redacta todo el resultado en español." in system_prompt("es")
    assert "Verfasse das gesamte Ergebnis auf Deutsch." in system_prompt("de")
    assert set(LANGS) == {"vi", "en", "fr", "zh", "es", "de"}
    for lang in LANGS:
        w = WORDS[lang]
        quiz = quiz_instructions(7, lang)
        assert f"### {w.question_head(1)}" in quiz and f"**{w.answer}{w.colon}**" in quiz
        assert w.question_label(7) in quiz
        cards = flashcard_instructions(9, lang)
        assert f"### {w.card} 1" in cards and f"**{w.front}{w.colon}**" in cards and f"**{w.back}{w.colon}**" in cards
        for key, task in TASKS.items():
            text = task_instructions(task, count=5, minutes=2, style="dialogue", lang=lang)
            assert text.endswith(language_rule(lang)), (lang, key)
        dialogue = task_instructions(TASKS["audio"], minutes=2, style="dialogue", lang=lang)
        lead, expert = HOST_NAMES[lang]
        assert f"\n{lead}: " in dialogue and f"\n{expert}: " in dialogue
        assert ("khoảng 500 chữ Hán" if lang == "zh" else "khoảng 300 từ") in dialogue, lang
    # Tiếng Việt: nhãn cũ giữ nguyên (bộ đọc và ghi chú cũ).
    assert "### Câu 1. <nội dung câu hỏi>" in quiz_instructions(5) and "**Đáp án:** <một chữ cái A/B/C/D>" in \
        quiz_instructions(5)
    assert "### Thẻ 1\n**Hỏi:** <mặt trước>\n**Đáp:**" in flashcard_instructions(5)
    assert "## Mục tiêu học tập" in TASKS["study_guide"].instructions
    assert "## Key points" in task_instructions(TASKS["summary"], lang="en")
    assert "\"# <sujet central>\"" in task_instructions(TASKS["mindmap"], lang="fr")
    assert "\"# <中心主题>\"" in task_instructions(TASKS["mindmap"], lang="zh")
    assert "## 学习目标" in task_instructions(TASKS["study_guide"], lang="zh")
    assert "## Ideas clave" in task_instructions(TASKS["summary"], lang="es")
    assert "## Personajes clave" in task_instructions(TASKS["timeline"], lang="es")
    # Tiếng Trung: số câu nằm giữa "第" và "题", dấu hai chấm toàn khổ, không cách.
    assert "### 第 1 题：<题目内容>" in quiz_instructions(5, "zh") and "**答案：** <一个字母" in quiz_instructions(5, "zh")
    assert "### 卡片 1\n**问：** <正面" in flashcard_instructions(5, "zh")
    assert "### Pregunta 1. <enunciado" in quiz_instructions(5, "es")
    assert "## Kernaussagen" in task_instructions(TASKS["summary"], lang="de")
    assert "## Lernziele" in task_instructions(TASKS["study_guide"], lang="de")
    assert "\"# <zentrales Thema>\"" in task_instructions(TASKS["mindmap"], lang="de")
    assert "### Frage 1. <Fragetext>" in quiz_instructions(5, "de")
    assert "### Karte 1\n**Frage:** <Vorderseite" in flashcard_instructions(5, "de")

def test_note_titles_per_language():
    assert note_title("quiz", "vi", 10).startswith("Bài kiểm tra 10 câu · ")
    assert note_title("quiz", "en", 10).startswith("10-question quiz · ")
    assert note_title("flashcards", "fr", 20).startswith("20 fiches de révision · ")
    assert note_title("audio", "en", None, 5).startswith("5-minute audio overview · ")
    assert note_title("audio", "fr", None, 2).startswith("Résumé audio de 2 min · ")
    assert note_title("mindmap", "fr").startswith("Carte mentale · ")
    assert note_title("summary", "xx").startswith("Tóm tắt nguồn · ")
    assert note_title("quiz", "zh", 10).startswith("10 题测验 · ")
    assert note_title("flashcards", "zh", 20).startswith("20 张抽认卡 · ")
    assert note_title("audio", "zh", None, 5).startswith("5 分钟音频概览 · ")
    assert note_title("mindmap", "zh").startswith("思维导图 · ")
    assert note_title("quiz", "es", 10).startswith("Cuestionario de 10 preguntas · ")
    assert note_title("flashcards", "es", 20).startswith("20 tarjetas de estudio · ")
    assert note_title("audio", "es", None, 2).startswith("Resumen en audio de 2 min · ")
    assert note_title("timeline", "es").startswith("Cronología · ")
    assert note_title("quiz", "de", 10).startswith("Quiz mit 10 Fragen · ")
    assert note_title("flashcards", "de", 20).startswith("20 Lernkarten · ")
    assert note_title("audio", "de", None, 5).startswith("Audio-Zusammenfassung (5 Min.) · ")
    assert note_title("timeline", "de").startswith("Zeitleiste · ")
    assert re.fullmatch(r"Timeline · \d\d-\d\d \d\dh\d\d", note_title("timeline", "en"))

# ------------------------------------------------------------------ bộ đọc nhãn của giao diện

MARKERS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "studio" / "markers.ts"

def _js_regexes() -> dict[str, re.Pattern]:
    """Regex trong markers.ts (cú pháp các regex này giống nhau giữa JavaScript và Python)."""
    out = {}
    for m in re.finditer(r"export const (\w+)\s*=\s*/(.+?)/([dgimsuy]*);\s*$", MARKERS.read_text(encoding="utf-8"),
                         re.M):
        flags = (re.I if "i" in m.group(3) else 0) | (re.M if "m" in m.group(3) else 0)
        out[m.group(1)] = re.compile(m.group(2), flags)
    return out

def test_frontend_markers_read_every_language():
    rx = _js_regexes()
    assert {"QUIZ_SPLIT", "QUIZ_COUNT", "QUIZ_ANSWER", "QUIZ_EXPLAIN", "CARD_SPLIT", "CARD_COUNT", "CARD_SIDES",
            "SPEAKER"} <= set(rx)
    for lang in LANGS:
        w = WORDS[lang]
        quiz = (f"### {w.question_head(3)}Q?\nA. a\nB. b\nC. c\nD. d\n**{w.answer}{w.colon}** C\n"
                f"**{w.explanation}{w.colon}** e [1]")
        parts = rx["QUIZ_SPLIT"].split(quiz)
        assert parts[1] == "3" and parts[2].startswith("Q?"), lang
        assert [int(m.group(1)) for m in rx["QUIZ_COUNT"].finditer(quiz)] == [3]
        lines = parts[2].splitlines()
        assert rx["QUIZ_ANSWER"].match(lines[5]).group(1) == "C", lang
        assert rx["QUIZ_EXPLAIN"].match(lines[6]).group(1) == "e [1]", lang
        card = f"### {w.card} 2\n**{w.front}{w.colon}** Front?\n**{w.back}{w.colon}** Back [1]"
        parts = rx["CARD_SPLIT"].split(card)
        assert parts[1] == "2", lang
        sides = rx["CARD_SIDES"].search(parts[2])
        assert (sides.group(1).strip(), sides.group(2).strip()) == ("Front?", "Back [1]"), lang
        for name in HOST_NAMES[lang]:
            assert rx["SPEAKER"].match(f"{name}: hello").group(1) == name
            assert rx["SPEAKER"].match(f"**{name} :** salut").group(1) == name
            assert rx["SPEAKER"].match(f"{name}：你好").group(1) == name
    # Tiếng Pháp hay có dấu cách không ngắt trước dấu hai chấm; nhãn cũ / biến thể vẫn đọc được.
    assert rx["QUIZ_ANSWER"].match("**Réponse\u202f:** B").group(1) == "B"
    assert rx["QUIZ_ANSWER"].match("**Đáp án đúng:** D").group(1) == "D"
    assert rx["CARD_SIDES"].search("**Hỏi**: a\n**Đáp**: b").groups() == ("a\n", "b")
    assert rx["CARD_SIDES"].search("**Q:** What is **A** here?\n**A:** x").group(1).strip() == "What is **A** here?"
    # Biến thể tiếng Trung / Tây Ban Nha AI hay viết.
    for head in ("### 第3题：Q?", "### 第 3 题. Q?", "### 问题 3：Q?", "### 题 3. Q?", "### Pregunta 3: Q?"):
        parts = rx["QUIZ_SPLIT"].split(head)
        assert parts[1] == "3" and parts[2] == "Q?", head
    assert [int(m.group(1)) for m in rx["QUIZ_COUNT"].finditer("### 第 1 题：a\n### 第 2 题：b")] == [1, 2]
    assert rx["QUIZ_ANSWER"].match("**正确答案：** D").group(1) == "D"
    assert rx["QUIZ_ANSWER"].match("**答案**：B。").group(1) == "B"
    assert rx["QUIZ_ANSWER"].match("**Respuesta correcta:** A").group(1) == "A"
    assert rx["QUIZ_EXPLAIN"].match("**Explicacion:** porque [2]").group(1) == "porque [2]"
    assert rx["CARD_SIDES"].search("**问题：** 甲\n**答案：** 乙 [1]").groups() == ("甲\n", "乙 [1]")
    assert rx["CARD_SPLIT"].split("### 卡片 4\nx")[1] == "4"
    assert rx["SPEAKER"].match("Lucia: hola").group(1) == "Lucia"
    # Biến thể tiếng Đức AI hay viết.
    assert rx["QUIZ_ANSWER"].match("**Richtige Antwort:** B").group(1) == "B"
    assert rx["QUIZ_ANSWER"].match("**Lösung:** C").group(1) == "C"
    assert rx["QUIZ_EXPLAIN"].match("**Begründung:** weil [2]").group(1) == "weil [2]"
    assert rx["CARD_SIDES"].search("**Vorderseite:** a\n**Rückseite:** b").groups() == ("a\n", "b")
    assert rx["CARD_SPLIT"].split("### Lernkarte 5\nx")[1] == "5"

# ------------------------------------------------------------------ tóm tắt âm thanh

SPEAKER_IDS = {"en": ["James", "Emma"], "fr": ["Hugo", "Lea"], "zh": ["Xiaoming", "Xiaoya"], "es": ["Carlos", "Lucia"],
               "de": ["Jonas", "Lena"]}
AUDIO_TITLES = {"en": "2-minute audio overview", "fr": "Résumé audio de 2 min", "zh": "2 分钟音频概览",
                "es": "Resumen en audio de 2 min", "de": "Audio-Zusammenfassung (2 Min.)"}

@pytest.mark.parametrize("lang", ["en", "fr", "zh", "es", "de"])
def test_audio_hosts_and_voices_follow_language(client, studio, nb_vi, lang):
    provider, fake = studio
    _set_lang(client, nb_vi, lang)
    r, ev = run(client, nb_vi, "audio", minutes=2, audio_style="dialogue", voices={"Minh": "Charon", "Lan": "Aoede"})
    assert r.status_code == 200 and ev[-1][0] == "done", ev[-1]
    lead, expert = HOST_NAMES[lang]
    prompt = provider.calls[-1]["messages"][-1].content
    assert f"- {lead} (nam)" in prompt and f"- {expert} (nữ)" in prompt and "Minh" not in prompt
    body = fake.requests[0]["body"]
    speakers = [audio_mod.speaker_id(r, lang) for r in audio_mod.HOSTS]
    assert speakers == SPEAKER_IDS[lang]               # tên gửi cho Gemini: chữ Latin không dấu
    # Giọng chọn theo vai (khoá "Minh" / "Lan"), gửi cho Gemini dưới tên người dẫn của ngôn ngữ đó.
    assert body["generation_config"]["speech_config"]["speakers"] == [
        {"speaker": speakers[0], "voice": "Charon"}, {"speaker": speakers[1], "voice": "Aoede"}]
    turns = [(c["annotations"][0]["speaker"], c["annotations"][0]["style"]) for c in body["input"][0]["content"]]
    assert [s for s, _ in turns] == speakers
    assert all(style == audio_mod.STYLE_HINTS[lang]["dialogue"] for _, style in turns)
    note = _note(client, ev)
    assert note["meta"]["lang"] == lang and note["meta"]["audio"]["voices"] == {"Minh": "Charon", "Lan": "Aoede"}
    assert note["title"].startswith(AUDIO_TITLES[lang])

    # Đọc lại: dùng ngôn ngữ đã lưu; ghi chú cũ không có meta "lang" -> đoán theo tên người dẫn trong kịch bản.
    from app.db import connect
    conn = connect()
    try:
        meta = dict(note["meta"])
        meta.pop("lang")
        with conn:
            conn.execute("UPDATE notes SET meta = ? WHERE id = ?", (json.dumps(meta), note["id"]))
    finally:
        conn.close()
    fake.requests.clear()
    assert client.post(f"/api/notes/{note['id']}/audio", json={}).status_code == 200
    redo = fake.requests[-1]["body"]
    assert [s["speaker"] for s in redo["generation_config"]["speech_config"]["speakers"]] == speakers

def test_script_parsing_any_language():
    assert audio_mod.parse_turns(SCRIPTS["fr"], "dialogue") == [
        ("Minh", "Bonjour Léa, on parle de la Révolution."), ("Lan", "Oui, tout commence en 1789.")]
    assert audio_mod.parse_turns("JAMES: Hi.\n**Emma:** Hello.\nLea: Salut.", "dialogue") == [
        ("Minh", "Hi."), ("Lan", "Hello."), ("Lan", "Salut.")]
    langs = ("vi", "en", "fr", "zh", "es", "de")
    assert [audio_mod.script_lang(SCRIPTS[k]) for k in langs] == list(langs)
    assert audio_mod.script_lang("Một đoạn đọc không có người dẫn.") == "vi"
    # Bài "Một người đọc" (không có tên người dẫn): đoán theo chữ.
    assert audio_mod.script_lang("法国大革命始于一七八九年。人民攻占了巴士底狱。") == "zh"
    assert audio_mod.script_lang("La Revolución francesa empezó en 1789. El pueblo de París tomó la Bastilla y el rey "
                                 "fue ejecutado en 1793.") == "es"
    assert audio_mod.script_lang("Die Französische Revolution begann 1789. Das Volk von Paris stürmte die Bastille und "
                                 "der König wurde 1793 hingerichtet.") == "de"
    assert audio_mod.parse_turns(SCRIPTS["de"], "dialogue") == [
        ("Minh", "Hallo Lena, heute geht es um die Französische Revolution."), ("Lan", "Ja, alles begann 1789.")]
    # Tiếng Trung: dấu hai chấm toàn khổ, tên in đậm; tên tiếng Tây Ban Nha có hoặc không dấu.
    assert audio_mod.parse_turns(SCRIPTS["zh"], "dialogue") == [
        ("Minh", "小雅你好，今天我们聊聊法国大革命。"), ("Lan", "好的，一切始于 1789 年。")]
    assert audio_mod.parse_turns("Carlos: Hola.\nLucia: ¿Qué tal?", "dialogue") == [("Minh", "Hola."), ("Lan", "¿Qué tal?")]
    body = audio_mod.request_body("m", [("Lan", "好的。")], "dialogue", {}, "zh")
    assert body["input"][0]["content"][0]["annotations"][0] == {
        "type": "speech_metadata", "speaker": "Xiaoya", "style": audio_mod.STYLE_HINTS["zh"]["dialogue"]}
    assert audio_mod.request_body("m", [(None, "Hola.")], "narration", {}, "es")["input"][0]["content"][0][
        "annotations"][0]["style"] == audio_mod.STYLE_HINTS["es"]["narration"]
    assert set(audio_mod.STYLE_HINTS) == set(HOST_NAMES) == set(LANGS)
    # Tiếng Trung: đợt gọi ngắn hơn (chữ Hán đọc lâu hơn chữ cái), câu tách theo dấu toàn khổ.
    assert audio_mod.call_limit("zh") < audio_mod.call_limit("en") == audio_mod.MAX_CHARS_PER_CALL
    long_turn = "这是一个很长的句子，用来测试分段。" * 120
    groups = audio_mod.batches([("Minh", long_turn)], audio_mod.call_limit("zh"))
    assert len(groups) > 1 and all(sum(len(t) for _, t in g) <= audio_mod.call_limit("zh") for g in groups)
    assert "".join(t for g in groups for _, t in g) == long_turn
    body = audio_mod.request_body("m", [(None, "Bonjour.")], "narration", {}, "fr")
    assert body["input"][0]["content"][0]["annotations"][0]["style"] == audio_mod.STYLE_HINTS["fr"]["narration"]
    assert audio_mod.request_body("m", [("Minh", "Chào.")], "dialogue", {})["generation_config"]["speech_config"][
        "speakers"][0]["speaker"] == "Minh"                                             # mặc định: tiếng Việt như cũ

# ------------------------------------------------------------------ xuất Markdown

def test_export_chrome_follows_note_language(client, studio, nb_en):
    _, ev = run(client, nb_en, "summary")
    md = client.get(f"/api/notes/{dict(ev)['done']['note_id']}/export.md").content.decode("utf-8")
    assert md.startswith("# Source summary · ") and "_Source summary · Notebook: Studio ngôn ngữ · Updated: " in md
    assert "## Cited sources" in md and md.rstrip().endswith("_Exported from ResearchBook._")
    _set_lang(client, nb_en, "fr")
    _, ev = run(client, nb_en, "quiz", count=5)
    md = client.get(f"/api/notes/{dict(ev)['done']['note_id']}/export.md").content.decode("utf-8")
    assert "_Quiz · Notebook:" in md and "Mis à jour : " in md and "## Sources citées" in md
    assert md.rstrip().endswith("_Exporté depuis ResearchBook._")

    base = {"title": "T", "kind": "manual", "updated_at": "2026-01-01T00:00", "citations": [
        {"n": 1, "source_title": "S", "quote": "q", "page_label": "4"}]}
    vi = note_to_markdown({**base, "content": "Đây là ghi chú của tôi về chương 3 [1]."})
    assert "## Nguồn trích dẫn" in vi and "**S**, tr. 4" in vi and "_Ghi chú · Cập nhật:" in vi
    en = note_to_markdown({**base, "content": "These are my notes about the chapter and what it says [1]."})
    assert "## Cited sources" in en and "**S**, p. 4" in en
    assert export_lang({**base, "content": "x [1]"}, "fr") == "fr"                         # không đoán được: theo notebook
    assert export_lang({**base, "content": "x", "meta": {"lang": "en"}}, "fr") == "en"     # Studio đã ghi ngôn ngữ
    assert export_lang({**base, "content": "x"}) == "vi"
    zh = note_to_markdown({**base, "content": "这是我关于第三章的笔记，讲的是法国大革命的起因 [1]。"})
    assert "## 引用来源" in zh and "**S**，第 4 页" in zh and "_笔记 · Notebook: " not in zh and "_笔记 · 更新于：" in zh
    assert zh.rstrip().endswith("_导出自 ResearchBook。_")
    es = note_to_markdown({**base, "kind": "quiz", "content": "Estas son mis notas sobre el capítulo y lo que dice [1]."})
    assert "## Fuentes citadas" in es and "_Cuestionario · Actualizado:" in es
    assert es.rstrip().endswith("_Exportado desde ResearchBook._")
    assert export_lang({**base, "content": "x", "meta": {"lang": "zh"}}) == "zh"
    assert export_lang({**base, "content": "x [1]"}, "es") == "es"
    de = note_to_markdown({**base, "kind": "flashcards",
                           "content": "Das sind meine Notizen über das Kapitel und was es sagt [1]."})
    assert "## Zitierte Quellen" in de and "**S**, S. 4" in de and "_Lernkarten · Aktualisiert:" in de
    assert de.rstrip().endswith("_Exportiert aus ResearchBook._")
    assert export_lang({**base, "content": "x [1]"}, "de") == "de"
