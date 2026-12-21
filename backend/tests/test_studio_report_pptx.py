"""Studio 1.9.11: Báo cáo (report) + Bản trình bày (presentation), yêu cầu nhập ở hộp thoại cho mọi tác vụ, migration
033, tải ghi chú về .md / .txt / .docx / .pptx (tệp PowerPoint viết thẳng Office Open XML: cấu trúc gói, XML hợp lệ, đọc
lại được bằng bộ đọc .pptx của chính ResearchBook, chữ Hán, khoá notebook)."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

import pytest
from conftest import wait_for_source
from lxml import etree
from test_studio import ScriptedProvider, run

from app.db import connect, migrate
from app.ingest.office import extract_pptx
from app.main import app
from app.providers.base import StreamEvent, Usage
from app.providers.registry import ModelRegistry, get_registry
from app.services import notebook_lock as lock
from app.studio import service as studio_service
from app.studio.export import KIND_LABELS, LANGS as EXPORT_LANGS, markdown_to_text, note_to_text
from app.studio.mdblocks import inline_runs, parse_blocks
from app.studio.pptx_export import DeckError, build_pptx, count_lines, parse_deck, take_citations
from app.studio.prompts import (COUNTED_TITLES, DECK_WORDS, LANGS, TASKS, TITLES, WORDS, auto_reasoning,
                                language_rule, note_title, presentation_instructions, slide_count, task_instructions)
from app.studio.service import unwrap_fence

MEDIA_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MEDIA_PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"

REPORT = """# Hai mốc lớn của lịch sử Việt Nam

## Tóm tắt
Báo cáo điểm lại trận Bạch Đằng và việc dời đô [1].

## Bối cảnh
- Năm 938 Ngô Quyền thắng ở **Bạch Đằng** [1]
- Năm 1010 Lý Thái Tổ dời đô về *Thăng Long* [1]

### So sánh
| Sự kiện | Năm |
|---|---|
| Bạch Đằng | 938 [1] |
| Dời đô | 1010 |

## Kết luận
Hai mốc mở ra thời kỳ độc lập [1].
"""

DECK = """```markdown
# Hai mốc lớn của lịch sử Việt Nam

## Chiến thắng Bạch Đằng
- Năm 938 Ngô Quyền thắng [1]
- Mở ra thời kỳ độc lập [1]
- Dùng cọc gỗ trên sông
> Nhấn mạnh ý nghĩa của trận đánh.

## Dời đô về Thăng Long
- Năm 1010 Lý Thái Tổ dời đô [1]
- Thăng Long thành trung tâm <chính trị & văn hoá>
```"""

DECK_ZH = """# 越南历史的两个里程碑

## 白藤江之战
- 938 年吴权在白藤江获胜 [1]
- 开启独立时期 [1]
> 强调这场战役的意义。

## 迁都升龙
- 1010 年李太祖迁都升龙 [1]
"""


class DeckProvider(ScriptedProvider):
    """Báo cáo / Bản trình bày: trả nội dung đúng định dạng (bản trình bày bọc trong ```markdown để kiểm tra bỏ lớp
    bọc); tác vụ khác như ScriptedProvider."""

    async def _gen_for(self, prompt, n):
        if ("BẢN TRÌNH BÀY" in prompt or "BÁO CÁO" in prompt) and "Đây là PHẦN" not in prompt:
            if "BẢN TRÌNH BÀY" in prompt:
                text = DECK_ZH if "简体中文" in prompt else DECK
            else:
                text = REPORT
            for i in range(0, len(text), 9):
                yield StreamEvent.token(text[i:i + 9])
            yield StreamEvent.make_usage(Usage(input_tokens=100, output_tokens=50))
            return
        async for ev in super()._gen_for(prompt, n):
            yield ev


@pytest.fixture()
def studio(client, tmp_path):
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"models": [
        {"provider": "fake", "model": "full", "label": "Full", "cheap": True, "context_window": 1000000,
         "reasoning_levels": ["off", "low", "medium", "high"]},
    ]}), encoding="utf-8")
    provider = DeckProvider()
    app.dependency_overrides[get_registry] = lambda: ModelRegistry({"fake": provider}, models)
    yield provider
    app.dependency_overrides.pop(get_registry, None)


@pytest.fixture()
def nb(client):
    nid = client.post("/api/notebooks", json={"title": "Sử Việt"}).json()["id"]
    sid = client.post(f"/api/notebooks/{nid}/sources/text", json={
        "title": "Lịch sử", "text": "Năm 938 Ngô Quyền thắng ở Bạch Đằng. Năm 1010 Lý Thái Tổ dời đô về Thăng Long."
    }).json()["id"]
    wait_for_source(client, sid)
    yield nid, sid
    client.delete(f"/api/notebooks/{nid}")


def _note(client, events) -> dict:
    return client.get(f"/api/notes/{dict(events)['done']['note_id']}").json()


def _make(client, nid, task, **body) -> dict:
    r, ev = run(client, nid, task, **body)
    assert r.status_code == 200, r.text
    assert ev[-1][0] == "done", ev[-1]
    return _note(client, ev)


def _slides(z: zipfile.ZipFile) -> list[str]:
    return sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                  key=lambda n: int(re.search(r"\d+", n).group()))


# ------------------------------------------------------------------ prompt, tiêu đề, nhãn theo ngôn ngữ

def test_prompts_per_language():
    assert {"report", "presentation"} <= set(TASKS)
    assert TASKS["report"].topic_required and TASKS["presentation"].topic_required
    for lang in LANGS:
        w = WORDS[lang]
        report = task_instructions(TASKS["report"], topic="Hai mốc", lang=lang)
        assert report.startswith("<topic>\nHai mốc\n</topic>") and report.endswith(language_rule(lang))
        assert f"\"# {w.report_title}\"" in report and f"\"## {w.report_summary}\"" in report
        assert f"\"## {w.report_conclusion}\"" in report and f"\"## {w.report_recommendations}\"" in report
        deck = task_instructions(TASKS["presentation"], topic="x", count=7, lang=lang)
        assert "ĐÚNG 7 trang chiếu" in deck and deck.endswith(language_rule(lang))
        d = DECK_WORDS[lang]
        assert f"\"# {w.deck_title}\"" in deck and f"## {w.slide_title}\n- **{d['lead']}**: {w.slide_bullet} [số]" in deck
        assert f"### {d['card']}" in deck and f"- **{d['figure']}** {d['figure_label']}" in deck
        assert f"1. **{d['step']}** — {d['step_text']}" in deck and w.slide_note in deck
        assert "CHUYỂN PHẦN" not in deck          # 7 trang: chưa dùng trang chuyển phần
        assert "CHUYỂN PHẦN" in task_instructions(TASKS["presentation"], topic="x", count=12, lang=lang)
        # Tiêu đề ghi chú + nhãn loại ghi chú khi xuất: đủ 6 ngôn ngữ.
        assert note_title("report", lang).startswith(TITLES[lang]["report"] + " · ")
        assert note_title("presentation", lang, 12).startswith(COUNTED_TITLES[lang]["presentation"].format(n=12))
        assert KIND_LABELS[lang]["report"] and KIND_LABELS[lang]["presentation"]
    assert set(EXPORT_LANGS) == set(LANGS)
    assert "## Executive summary" in task_instructions(TASKS["report"], topic="x", lang="en")
    assert "## Fazit" in task_instructions(TASKS["report"], topic="x", lang="de")
    assert "\"## 摘要\"" in task_instructions(TASKS["report"], topic="x", lang="zh")
    assert note_title("presentation", "vi", 10).startswith("Bản trình bày 10 trang chiếu · ")
    assert note_title("presentation", "en", 8).startswith("8-slide presentation · ")
    assert note_title("presentation", "fr", 8).startswith("Présentation de 8 diapositives · ")
    assert note_title("presentation", "zh", 8).startswith("8 页演示文稿 · ")
    assert note_title("presentation", "es", 8).startswith("Presentación de 8 diapositivas · ")
    assert note_title("presentation", "de", 8).startswith("Präsentation mit 8 Folien · ")
    assert note_title("report", "es").startswith("Informe · ") and note_title("report", "de").startswith("Bericht · ")
    assert presentation_instructions(5) in task_instructions(TASKS["presentation"], count=5)


def test_slide_count_and_reasoning():
    assert [slide_count(c) for c in (None, 0, 3, 5, 12, 20, 21, 50)] == [10, 10, 5, 5, 12, 20, 20, 20]
    assert auto_reasoning(TASKS["report"]) == "high"
    assert auto_reasoning(TASKS["presentation"]) == auto_reasoning(TASKS["presentation"], 14) == "medium"
    assert auto_reasoning(TASKS["presentation"], 15) == auto_reasoning(TASKS["presentation"], 40) == "high"


# ------------------------------------------------------------------ chạy Studio

def test_report_and_presentation_require_a_request(client, studio, nb):
    nid, _ = nb
    for task, word in (("report", "báo cáo"), ("presentation", "bản trình bày")):
        r, _ = run(client, nid, task)
        assert r.status_code == 422 and word in r.json()["detail"]
        assert run(client, nid, task, topic="   ")[0].status_code == 422
    r, _ = run(client, nid, "mindmap")
    assert r.status_code == 422 and "sơ đồ tư duy" in r.json()["detail"]
    tasks = {t["key"]: t for t in client.get("/api/studio/tasks").json()}
    assert tasks["report"] == {"key": "report", "title": "Báo cáo", "reasoning": "high", "topic_required": True}
    assert tasks["presentation"]["topic_required"] is True and tasks["presentation"]["reasoning"] == "medium"
    assert {"outline", "timeline"} <= set(tasks)   # vẫn chạy được cho API / ghi chú cũ
    assert studio.calls == []


def test_summary_uses_the_request(client, studio, nb):
    """Hộp thoại Studio có ô yêu cầu cho MỌI tác vụ: Tóm tắt nguồn cũng gửi yêu cầu đó cho AI (không bắt buộc)."""
    nid, _ = nb
    note = _make(client, nid, "summary", topic="  Chỉ tóm tắt việc   dời đô, 3 ý  ")
    prompt = studio.calls[-1]["messages"][-1].content
    assert "<topic>\nChỉ tóm tắt việc dời đô, 3 ý\n</topic>" in prompt and "YÊU CẦU" in prompt
    assert prompt.index("<topic>") < prompt.index("## Ý chính")
    assert note["meta"]["topic"] == "Chỉ tóm tắt việc dời đô, 3 ý"
    _make(client, nid, "summary")
    assert "<topic>\n" not in studio.calls[-1]["messages"][-1].content


def test_run_report(client, studio, nb):
    nid, sid = nb
    r, ev = run(client, nid, "report", topic="So sánh hai mốc lịch sử")
    assert r.status_code == 200
    start = dict(ev)["start"]
    assert start["task"] == "report" and start["title"] == "Báo cáo" and start["reasoning_level"] == "high"
    prompt = studio.calls[-1]["messages"][-1].content
    assert "<topic>\nSo sánh hai mốc lịch sử\n</topic>" in prompt and "BÁO CÁO" in prompt
    assert prompt.index("<topic>") < prompt.index("BÁO CÁO") and "\"## Kết luận\"" in prompt
    note = _note(client, ev)
    assert note["kind"] == "report" and note["title"].startswith("Báo cáo · ")
    assert note["content"].startswith("# Hai mốc lớn") and note["meta"]["topic"] == "So sánh hai mốc lịch sử"
    assert note["citations"][0]["source_id"] == sid


def test_run_presentation_count_clamp_and_fence(client, studio, nb):
    nid, sid = nb
    assert run(client, nid, "presentation", topic="x", count=4)[0].status_code == 422     # < 5: như bài kiểm tra
    assert run(client, nid, "presentation", topic="x", count=51)[0].status_code == 422
    note = _make(client, nid, "presentation", topic="Hai mốc", source_ids=[sid])
    assert "ĐÚNG 10 trang chiếu" in studio.calls[-1]["messages"][-1].content
    assert note["title"].startswith("Bản trình bày 10 trang chiếu · ") and note["meta"]["count"] == 10
    assert note["meta"]["source_ids"] == [sid]
    # Kết quả bọc trong ```markdown: lưu đã bỏ lớp bọc.
    assert note["content"].startswith("# Hai mốc lớn") and "```" not in note["content"]
    r, ev = run(client, nid, "presentation", topic="x", count=30)
    assert dict(ev)["start"]["reasoning_level"] == "high"
    assert "ĐÚNG 20 trang chiếu" in studio.calls[-1]["messages"][-1].content
    assert _note(client, ev)["meta"]["count"] == 20
    _, ev = run(client, nid, "presentation", topic="x", count=6)
    assert dict(ev)["start"]["reasoning_level"] == "medium"
    assert "ĐÚNG 6 trang chiếu" in studio.calls[-1]["messages"][-1].content


def test_long_sources_use_map_reduce(client, studio, monkeypatch):
    nid = client.post("/api/notebooks", json={"title": "Dài"}).json()["id"]
    try:
        text = "\n\n".join(f"Chương {i}. " + " ".join(f"Câu {j} về thời kỳ thứ {i}." for j in range(60))
                           for i in range(10))
        sid = client.post(f"/api/notebooks/{nid}/sources/text", json={"title": "Sách", "text": text}).json()["id"]
        wait_for_source(client, sid)
        monkeypatch.setattr(studio_service, "part_budget_for", lambda model: 2500)
        for task in ("report", "presentation"):
            studio.calls.clear()
            r, ev = run(client, nid, task, topic="Các thời kỳ", count=8)
            assert dict(ev)["start"]["strategy"] == "map_reduce", task
            maps = [c for c in studio.calls if "Đây là PHẦN" in c["messages"][-1].content]
            final = studio.calls[-1]["messages"][-1].content
            assert maps and {c["reasoning_level"] for c in maps} == {"low"}
            assert all("Các thời kỳ" in c["messages"][-1].content for c in maps)
            assert "<notes>" in final and "Các thời kỳ" in final
            assert ("BÁO CÁO" if task == "report" else "ĐÚNG 8 trang chiếu") in final
            assert ev[-1][0] == "done"
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_output_language_follows_notebook(client, studio, nb):
    nid, _ = nb
    assert client.put(f"/api/notebooks/{nid}/answer-lang", json={"answer_lang": "zh"}).status_code == 200
    note = _make(client, nid, "presentation", topic="两个里程碑", count=5)
    assert note["title"].startswith("5 页演示文稿 · ") and note["meta"]["lang"] == "zh"
    assert "简体中文" in studio.calls[-1]["messages"][-1].content
    r = client.get(f"/api/notes/{note['id']}/export.pptx")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    slide = z.read("ppt/slides/slide2.xml").decode("utf-8")
    assert 'lang="zh-CN"' in slide and 'altLang="en-US"' in slide and '<a:ea typeface="Microsoft YaHei"/>' in slide
    assert "白藤江之战" in slide and "[1]" not in slide
    assert "引用来源" in z.read(_slides(z)[-1]).decode("utf-8")
    assert "<dc:language>zh-CN</dc:language>" in z.read("docProps/core.xml").decode("utf-8")
    assert '<a:font script="Hans" typeface="Microsoft YaHei"/>' in z.read("ppt/theme/theme1.xml").decode("utf-8")
    txt = client.get(f"/api/notes/{note['id']}/export.txt").content.decode("utf-8")
    assert txt.startswith("越南历史的两个里程碑\n") and "引用来源" in txt and "演示文稿 · Notebook: Sử Việt" in txt


# ------------------------------------------------------------------ tải về .md / .txt / .docx

def test_export_md_txt_docx(client, studio, nb):
    from docx import Document

    nid, _ = nb
    note = _make(client, nid, "report", topic="Hai mốc")
    md = client.get(f"/api/notes/{note['id']}/export.md").content.decode("utf-8")
    assert md.startswith("# Báo cáo · ") and "## Nguồn trích dẫn" in md

    r = client.get(f"/api/notes/{note['id']}/export.txt")
    assert r.status_code == 200 and r.headers["content-type"] == "text/plain; charset=utf-8"
    cd = r.headers["content-disposition"]
    assert "attachment" in cd and 'filename="Bao-cao' in cd and ".txt\"" in cd and "filename*=UTF-8''B%C3%A1o" in cd
    txt = r.content.decode("utf-8")
    assert txt.startswith("Hai mốc lớn của lịch sử Việt Nam\n=====")       # tiêu đề thật của báo cáo
    assert "Báo cáo · Notebook: Sử Việt · Cập nhật: " in txt
    assert "Tóm tắt\n-------" in txt and "\nSo sánh\n" in txt
    assert "• Năm 938 Ngô Quyền thắng ở Bạch Đằng [1]" in txt and "**" not in txt and "*Thăng" not in txt
    assert re.search(r"Sự kiện\s+\| Năm\n-+-\+-+\nBạch Đằng \| 938 \[1\]", txt)
    assert "Nguồn trích dẫn\n---------------\n\n[1] Lịch sử — “Năm 938" in txt
    assert txt.rstrip().endswith("Xuất từ ResearchBook.")

    r = client.get(f"/api/notes/{note['id']}/export.docx")
    assert r.status_code == 200 and r.headers["content-type"] == MEDIA_DOCX
    assert ".docx\"" in r.headers["content-disposition"]
    doc = Document(io.BytesIO(r.content))
    paras = [(p.style.name, p.text) for p in doc.paragraphs]
    assert paras[0] == ("Title", "Hai mốc lớn của lịch sử Việt Nam")
    assert paras[1][1].startswith("Báo cáo · Notebook: Sử Việt")
    assert ("Heading 1", "Tóm tắt") in paras and ("Heading 2", "So sánh") in paras
    assert ("Heading 1", "Nguồn trích dẫn") in paras
    assert any(s.startswith("List Bullet") and t.startswith("Năm 938") for s, t in paras)
    assert "Bạch Đằng" in [run_.text for p in doc.paragraphs for run_ in p.runs if run_.bold]
    assert [[c.text for c in row.cells] for row in doc.tables[0].rows] == [
        ["Sự kiện", "Năm"], ["Bạch Đằng", "938 [1]"], ["Dời đô", "1010"]]
    assert doc.core_properties.title == "Hai mốc lớn của lịch sử Việt Nam" and doc.core_properties.language == "vi-VN"
    assert paras[-1][1] == "Xuất từ ResearchBook."
    # Ghi chú không phải bản trình bày thì không có .pptx.
    r = client.get(f"/api/notes/{note['id']}/export.pptx")
    assert r.status_code == 400 and ".pptx" in r.json()["detail"]
    for ext in ("txt", "docx", "pptx"):
        assert client.get(f"/api/notes/khong-co/export.{ext}").status_code == 404


def test_export_manual_and_english_notes(client, nb):
    from docx import Document

    nid, _ = nb
    note = client.post(f"/api/notebooks/{nid}/notes", json={
        "title": 'Đề cương: "ôn tập"/HK1', "content": "# Không phải tiêu đề tài liệu\n\nNội dung **đậm** [9].\n"
                                                      "A. một\nB. hai\n\n1. Bước một\n2. Bước hai\n\n"
                                                      "Xem [trang](https://example.com) và `mã`.\x0b"}).json()
    txt = client.get(f"/api/notes/{note['id']}/export.txt").content.decode("utf-8")
    assert txt.startswith('Đề cương: "ôn tập"/HK1\n')          # ghi chú thường: giữ tiêu đề ghi chú
    assert "Không phải tiêu đề tài liệu\n" in txt and "Nội dung đậm." in txt and "[9]" not in txt
    assert "A. một\nB. hai" in txt and "1. Bước một\n2. Bước hai" in txt
    assert "Xem trang (https://example.com) và mã." in txt and "Nguồn trích dẫn" not in txt
    r = client.get(f"/api/notes/{note['id']}/export.docx")
    assert 'filename="De-cuong-on-tap-HK1.docx"' in r.headers["content-disposition"]
    doc = Document(io.BytesIO(r.content))
    assert doc.paragraphs[0].text == 'Đề cương: "ôn tập"/HK1'
    assert any(rel.reltype.endswith("/hyperlink") and rel.target_ref == "https://example.com"
               for rel in doc.part.rels.values())
    body = "\n".join(p.text for p in doc.paragraphs)
    assert "A. một\nB. hai" in body and "1. Bước một" in body

    en = {"title": "Report", "kind": "report", "content": "# My report\n\n## Findings\n- One [1]",
          "updated_at": "2026-01-01T00:00", "meta": {"lang": "en"},
          "citations": [{"n": 1, "source_title": "Paper", "page_label": "4", "quote": "q"}]}
    text = note_to_text(en, "NB")
    assert text.startswith("My report\n") and "Report · Notebook: NB · Updated: 2026-01-01 00:00 (UTC)" in text
    assert "Cited sources" in text and "[1] Paper, p. 4 — “q”" in text and "Exported from ResearchBook." in text


def test_create_note_kinds(client, nb):
    nid, _ = nb
    for kind in ("report", "presentation", "quiz", "mindmap", "flashcards"):
        r = client.post(f"/api/notebooks/{nid}/notes", json={"content": "# T\n\n## A\n- x", "kind": kind})
        assert r.status_code == 201 and r.json()["kind"] == kind
    for kind in ("audio", "custom", "slides"):
        assert client.post(f"/api/notebooks/{nid}/notes", json={"content": "x", "kind": kind}).status_code == 422


# ------------------------------------------------------------------ .pptx

def test_export_pptx_structure(client, studio, nb, tmp_path):
    nid, _ = nb
    note = _make(client, nid, "presentation", topic="Hai mốc", count=5)
    r = client.get(f"/api/notes/{note['id']}/export.pptx")
    assert r.status_code == 200 and r.headers["content-type"] == MEDIA_PPTX
    cd = r.headers["content-disposition"]
    assert 'filename="Ban-trinh-bay-5-trang-chieu' in cd and ".pptx\"" in cd and "filename*=UTF-8''B%E1%BA%A3n" in cd
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    assert names[0] == "[Content_Types].xml" and len(names) == len(set(names))
    for part in ("_rels/.rels", "docProps/core.xml", "docProps/app.xml", "ppt/presentation.xml",
                 "ppt/_rels/presentation.xml.rels", "ppt/presProps.xml", "ppt/viewProps.xml", "ppt/tableStyles.xml",
                 "ppt/slideMasters/slideMaster1.xml", "ppt/slideLayouts/slideLayout1.xml",
                 "ppt/slideLayouts/slideLayout2.xml", "ppt/theme/theme1.xml", "ppt/notesMasters/notesMaster1.xml",
                 "ppt/theme/theme2.xml"):
        assert part in names, part
    for n in names:                                           # mọi phần XML đều đúng cú pháp
        etree.fromstring(z.read(n))
    pres = etree.fromstring(z.read("ppt/presentation.xml"))
    size = pres.find(f"{P}sldSz")
    assert (size.get("cx"), size.get("cy")) == ("12192000", "6858000")
    slides = _slides(z)
    assert len(slides) == len(pres.findall(f"{P}sldIdLst/{P}sldId")) == 4        # bìa + 2 trang + nguồn
    # Mỗi phần có Content-Type; mỗi quan hệ trỏ tới phần có thật.
    types = z.read("[Content_Types].xml").decode("utf-8")
    for n in names:
        if n.endswith(".xml") and not n.startswith("["):
            assert f'PartName="/{n}"' in types, n
    for rel_name in (n for n in names if n.endswith(".rels")):
        base = Path(rel_name).parent.parent
        for rel in etree.fromstring(z.read(rel_name)):
            parts: list[str] = []
            for piece in (base / rel.get("Target")).as_posix().split("/"):
                if piece == "..":
                    parts.pop()
                elif piece not in ("", "."):
                    parts.append(piece)
            assert "/".join(parts) in names, (rel_name, rel.get("Target"))
    # Đọc lại bằng bộ đọc .pptx của ResearchBook.
    path = tmp_path / "deck.pptx"
    path.write_bytes(r.content)
    doc = extract_pptx(path)
    assert doc.page_count == 4
    assert "# Slide 1: Hai mốc lớn của lịch sử Việt Nam" in doc.text and "Sử Việt" in doc.text
    assert "# Slide 2: Chiến thắng Bạch Đằng\n- Năm 938 Ngô Quyền thắng\n- Mở ra thời kỳ độc lập" in doc.text
    assert "Thăng Long thành trung tâm <chính trị & văn hoá>" in doc.text
    assert "Ghi chú của người thuyết trình: Nhấn mạnh ý nghĩa của trận đánh. Nguồn trích dẫn: Lịch sử" in doc.text
    assert "# Slide 4: Nguồn trích dẫn\n- Lịch sử" in doc.text and "[1]" not in doc.text
    app_xml = z.read("docProps/app.xml").decode("utf-8")
    assert "<Slides>4</Slides>" in app_xml and "<Notes>2</Notes>" in app_xml
    # Ghi chú đã sửa thành rỗng: không có trang nào để xuất.
    client.patch(f"/api/notes/{note['id']}", json={"content": "   "})
    r = client.get(f"/api/notes/{note['id']}/export.pptx")
    assert r.status_code == 422 and "trang chiếu" in r.json()["detail"]


def test_parse_deck_and_citations():
    deck = parse_deck("Lời dẫn\n> chào\n## A [1]\n- x [1, 2].\n  - con [3]\n1. có số\n### Mục\nchữ [18, 60]\n"
                      "> ghi chú [2]\n---\n# B\n* y", {1, 2, 3}, "Dự phòng")
    assert deck.title == "Dự phòng" and deck.cover_notes == ["chào"]
    a, b = deck.slides
    assert a.title == "A" and [(i.text, i.level, i.bullet, i.bold) for i in a.items] == [
        ("x.", 0, True, False), ("con", 1, True, False), ("có số", 0, False, False), ("Mục", 0, False, True),
        ("chữ [18, 60]", 0, False, False)]
    assert [i.marker for i in a.items] == ["", "", "1.", "", ""]
    assert a.notes == ["ghi chú"] and a.cited == [1, 1, 2, 3, 2]
    assert b.title == "B" and b.items[0].text == "y"
    assert take_citations("Texte [1] : suite [2][9]", {1, 2}) == ("Texte : suite[9]", [1, 2])
    assert parse_deck("- chỉ có ý", set(), "T").slides[0].title == "T"
    with pytest.raises(DeckError):
        parse_deck("# Chỉ có tiêu đề\n\n", set(), "T")
    with pytest.raises(DeckError):
        build_pptx({"title": "T", "kind": "presentation", "content": "", "updated_at": "2026-01-01T00:00"})


def test_pptx_long_text_cjk_and_bad_characters(tmp_path):
    long_title = "Một tiêu đề cực kỳ dài " * 30
    bullets = "\n".join(f"- {'Ý rất dài cần thu nhỏ cỡ chữ và xuống dòng ' * 6}[{i}]" for i in range(1, 13))
    content = f"# {long_title}\n\n## {long_title}\n{bullets}\n\n## 中文页\n- 这是一个很长的要点\x01，测试换行 [1]\n"
    cites = [{"n": i, "source_title": f"Nguồn {i} <&>", "page_label": str(i), "source_id": f"s{i}"}
             for i in range(1, 13)]
    note = {"title": "Deck · 01-01 10h00", "kind": "presentation", "content": content, "citations": cites,
            "meta": {"lang": "vi"}, "created_at": "2026-01-01T12:00:00Z", "updated_at": "2026-01-01T12:00:00Z"}
    data = build_pptx(note, "Sổ <tay> & \"ghi\"")
    z = zipfile.ZipFile(io.BytesIO(data))
    for n in z.namelist():
        etree.fromstring(z.read(n))
    slides = _slides(z)
    # 12 ý dài không vừa một trang -> tách thành nhiều trang cùng tiêu đề; cỡ chữ đã giảm; tiêu đề dài bị cắt "…".
    titles = []
    for name in slides[1:]:
        root = etree.fromstring(z.read(name))
        ph = root.find(f".//{P}ph[@type='title']")
        sp = ph.getparent().getparent().getparent()
        titles.append("".join(t.text or "" for t in sp.iter(f"{A}t")))
    assert titles.count(titles[0]) >= 2 and titles[0].endswith("…") and len(titles[0]) <= 160
    sizes = {int(r.get("sz")) for r in etree.fromstring(z.read(slides[1])).iter(f"{A}rPr") if r.get("sz")}
    assert min(sizes) <= 1800
    zh = next(z.read(n).decode("utf-8") for n in slides if "中文页" in z.read(n).decode("utf-8"))
    assert "这是一个很长的要点，测试换行" in zh and "\x01" not in zh
    cover = z.read(slides[0]).decode("utf-8")
    assert "Sổ &lt;tay&gt; &amp; \"ghi\"" in cover and "/01/2026" in cover
    assert "Nguồn 1 &lt;&amp;&gt;, tr. 1" in z.read(slides[-1]).decode("utf-8")
    path = tmp_path / "x.pptx"
    path.write_bytes(data)
    assert "中文页" in extract_pptx(path).text
    assert count_lines("中" * 100, 20, 400) >= 5 and count_lines("short", 20, 400) == 1


def test_markdown_blocks_and_text():
    blocks = parse_blocks("# T\n\nĐoạn 1\ndòng 2\n\n- a\n    - b\n  tiếp\n1) c\n\n| x | y |\n|:--|--:|\n| 1 | 2 |\n\n"
                          "> q1\n> q2\n\n```py\nprint(1)\n```\n***")
    assert [(b.kind, b.level) for b in blocks] == [("heading", 1), ("para", 0), ("bullet", 0), ("bullet", 1),
                                                   ("number", 0), ("table", 0), ("quote", 0), ("code", 0), ("hr", 0)]
    assert blocks[1].text == "Đoạn 1\ndòng 2" and blocks[3].text == "b tiếp" and blocks[4].marker == "1)"
    assert blocks[5].rows == [["x", "y"], ["1", "2"]] and blocks[6].text == "q1\nq2"
    runs = inline_runs("a **b *c* d** `e` [f](http://x) \\*g\\* ***h*** snake_case ~~i~~")
    assert [(r.text, r.bold, r.italic, r.code, r.url) for r in runs] == [
        ("a ", False, False, False, None), ("b ", True, False, False, None), ("c", True, True, False, None),
        (" d", True, False, False, None), (" ", False, False, False, None), ("e", False, False, True, None),
        (" ", False, False, False, None), ("f", False, False, False, "http://x"),
        (" *g* ", False, False, False, None), ("h", True, True, False, None),
        (" snake_case ", False, False, False, None), ("i", False, False, False, None)]
    assert runs[-1].strike and not any(r.strike or r.underline for r in runs[:-1])
    # Gạch chân <u> / <ins>, gạch ngang ~~ / <s> / <del>, lồng trong đậm / nghiêng; thẻ lạ giữ nguyên.
    runs = inline_runs("**<u>đậm gạch</u>** <ins>x</ins> <S>y</S> <del>*z*</del> <b>t</b>")
    assert [(r.text, r.bold, r.italic, r.underline, r.strike) for r in runs] == [
        ("đậm gạch", True, False, True, False), (" ", False, False, False, False), ("x", False, False, True, False),
        (" ", False, False, False, False), ("y", False, False, False, True), (" ", False, False, False, False),
        ("z", False, True, False, True), (" <b>t</b>", False, False, False, False)]
    text = markdown_to_text("## A\n- x\n  - y\n\n| 中文 | b |\n|---|---|\n| 1 | 2 |")
    assert text == "A\n---\n\n• x\n  ◦ y\n\n中文 | b\n-----+--\n1    | 2"
    assert unwrap_fence("```markdown\n# T\n- a\n```") == "# T\n- a"
    assert unwrap_fence("```\na\n```\nb\n```\nc\n```") == "```\na\n```\nb\n```\nc\n```"


# ------------------------------------------------------------------ khoá notebook

@pytest.fixture()
def clean_lock():
    lock.reset()
    yield
    lock.reset()


def test_exports_follow_notebook_lock(client, clean_lock):
    nb = client.post("/api/notebooks", json={"title": "Bí mật", "password": "1234abcd"}).json()
    nid, token = nb["id"], nb["unlock_token"]
    c = connect()
    try:
        with c:
            c.execute("INSERT INTO notes (id, notebook_id, kind, title, content, created_at, updated_at) VALUES"
                      " (?, ?, 'presentation', 'Deck', '# D\n\n## Trang\n- ý', 't', 't')", (f"n-{nid}", nid))
    finally:
        c.close()
    try:
        for ext in ("md", "txt", "docx", "pptx"):
            url = f"/api/notes/n-{nid}/export.{ext}"
            r = client.get(url)
            assert r.status_code == 423 and r.json()["locked"] is True, ext
            assert client.get(url, headers={"X-Notebook-Key": "sai"}).status_code == 423
            assert client.get(url, params={"unlock": token}).status_code == 200, ext
            assert client.get(url, headers={"X-Notebook-Key": token}).status_code == 200, ext
    finally:
        client.delete(f"/api/notebooks/{nid}", headers={"X-Notebook-Key": token})


# ------------------------------------------------------------------ migration 033

def _schema(c, table: str):
    indexes = c.execute(f"PRAGMA index_list({table})").fetchall()
    return ([tuple(r) for r in c.execute(f"PRAGMA table_info({table})")],
            sorted((r["name"], r["unique"], tuple(x["name"] for x in c.execute(f"PRAGMA index_info({r['name']})")))
                   for r in indexes),
            sorted(tuple(r)[2:] for r in c.execute(f"PRAGMA foreign_key_list({table})")))


def _insert_fails(c, kind: str) -> bool:
    try:
        with c:
            c.execute("INSERT INTO notes (id, notebook_id, kind, title, content, created_at, updated_at)"
                      " VALUES (?, 'nb', ?, 'T', 'x', 't', 't')", (f"try-{kind}", kind))
    except Exception as exc:  # noqa: BLE001
        assert "CHECK" in str(exc)
        return True
    return False


def test_migration_033_keeps_notes_and_allows_new_kinds(tmp_path):
    db = tmp_path / "old.db"
    assert migrate(db, target=32) == 32
    c = connect(db)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb', 'N', 't', 't')")
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb2', 'N2', 't', 't')")
        c.execute("INSERT INTO messages (id, notebook_id, role, content, created_at)"
                  " VALUES ('m1', 'nb', 'assistant', 'đáp', 't')")
        for nid, nb_id, kind, msg in (("n1", "nb", "quiz", None), ("n2", "nb", "chat", "m1"),
                                      ("n3", "nb", "custom", None), ("n4", "nb2", "manual", None)):
            c.execute("INSERT INTO notes (id, notebook_id, kind, title, content, citations, message_id, meta,"
                      " created_at, updated_at) VALUES (?, ?, ?, 'T', 'nội dung', '[]', ?, '{\"a\": 1}', 'c', 'u')",
                      (nid, nb_id, kind, msg))
    assert _insert_fails(c, "report") and _insert_fails(c, "presentation")
    before = _schema(c, "notes")
    rows = [tuple(r) for r in c.execute("SELECT * FROM notes ORDER BY id")]
    c.close()

    assert migrate(db) >= 33
    c = connect(db)
    try:
        assert _schema(c, "notes") == before                       # cột, chỉ mục, khoá ngoại giữ nguyên
        assert [tuple(r) for r in c.execute("SELECT * FROM notes ORDER BY id")] == rows
        sql = c.execute("SELECT sql FROM sqlite_master WHERE name = 'notes'").fetchone()[0]
        assert "'report', 'presentation'" in sql and "notes_new" not in sql
        assert not _insert_fails(c, "report") and not _insert_fails(c, "presentation")
        assert _insert_fails(c, "slides")
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        # Khoá ngoại vẫn chạy: xoá tin nhắn -> message_id NULL; xoá notebook -> xoá ghi chú của nó.
        with c:
            c.execute("DELETE FROM messages WHERE id = 'm1'")
        assert c.execute("SELECT message_id FROM notes WHERE id = 'n2'").fetchone()[0] is None
        with c:
            c.execute("DELETE FROM notebooks WHERE id = 'nb'")
        assert [r[0] for r in c.execute("SELECT id FROM notes")] == ["n4"]
    finally:
        c.close()

    fresh = tmp_path / "fresh.db"
    migrate(fresh)
    c = connect(fresh)
    try:
        assert _schema(c, "notes") == before
    finally:
        c.close()
