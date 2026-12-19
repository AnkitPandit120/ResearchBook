"""Test câu hỏi gợi ý (tách khối <followups> khi đang stream) và API ghi chú."""

from __future__ import annotations

import json

import pytest
from test_chat import FakeProvider, chat, default_script  # noqa: F401 - dùng fixture/hàm chung

from app.chat.followups import FollowupSplitter, parse_questions
from app.main import app
from app.providers.base import StreamEvent, Usage
from app.providers.registry import ModelRegistry, get_registry

ANSWER = "Ngô Quyền thắng năm 938 [1]."
BLOCK = "\n\n<followups>\n- Trận đánh dùng chiến thuật gì?\n- Ai là đối thủ? [1]\n- Kết quả ra sao?\n</followups>"


def run(chunks: list[str]) -> tuple[str, list[str]]:
    sp = FollowupSplitter()
    visible = "".join(sp.feed(c) for c in chunks) + sp.flush()
    return visible, sp.suggestions()


# ------------------------------------------------------------------ bộ tách


@pytest.mark.parametrize("size", [1, 2, 3, 5, 7, 11, 1000])
def test_splitter_any_chunking(size):
    text = ANSWER + BLOCK
    chunks = [text[i:i + size] for i in range(0, len(text), size)]
    visible, qs = run(chunks)
    assert visible.rstrip() == ANSWER
    assert "<" not in visible
    assert qs == ["Trận đánh dùng chiến thuật gì?", "Ai là đối thủ?", "Kết quả ra sao?"]


def test_splitter_without_block_keeps_everything():
    text = "So sánh a < b và <b>đậm</b>, cuối cùng là <follow"
    visible, qs = run([text[i:i + 3] for i in range(0, len(text), 3)])
    assert visible == text and qs == []


def test_splitter_unclosed_block_and_numbering():
    visible, qs = run([ANSWER, "\n<followups>\n1. Câu một?\n2) Câu hai?\n* Câu ba?\n- Câu bốn?"])
    assert visible.rstrip() == ANSWER
    assert qs == ["Câu một?", "Câu hai?", "Câu ba?"]  # tối đa 3


def test_parse_questions_cleans_and_dedupes():
    assert parse_questions('- "Câu A?"\n- Câu A?\n- \n- ab\n- Câu B [2][3]?') == ["Câu A?", "Câu B?"]


# ------------------------------------------------------------------ qua endpoint chat


def _tokens(text: str, size: int = 4) -> list[StreamEvent]:
    return [StreamEvent.token(text[i:i + size]) for i in range(0, len(text), size)]


def test_chat_streams_suggestions_separately(client, fake, nb):
    nid, _ = nb
    fake.script = [*_tokens(ANSWER + BLOCK), StreamEvent.make_usage(Usage(10, 20))]
    _, events = chat(client, nid)
    names = [e for e, _ in events]
    assert names[-4:] == ["citations", "suggestions", "usage", "done"]
    streamed = "".join(d["text"] for e, d in events if e == "token")
    assert streamed.rstrip() == ANSWER and "followups" not in streamed
    assert dict(events)["suggestions"]["questions"][0] == "Trận đánh dùng chiến thuật gì?"
    # [1] trong khối gợi ý không bị tính là trích dẫn sai.
    assert [c["n"] for c in dict(events)["citations"]["citations"]] == [1]

    msg = client.get(f"/api/notebooks/{nid}/messages").json()[-1]
    assert msg["content"] == ANSWER
    assert msg["suggestions"] == ["Trận đánh dùng chiến thuật gì?", "Ai là đối thủ?", "Kết quả ra sao?"]

    # Lượt sau: lịch sử gửi cho AI không chứa khối gợi ý.
    fake.script = default_script()
    chat(client, nid, question="Tiếp?")
    history = fake.calls[-1]["messages"][:-1]   # tin cuối là câu hỏi mới (lời nhắc ngôn ngữ có nhắc tên khối)
    assert history and all("followups" not in m.content for m in history)
    assert "Ai là đối thủ?" not in fake.calls[-1]["messages"][-1].content


def test_chat_without_followups(client, fake, nb):
    nid, _ = nb
    _, events = chat(client, nid)
    assert dict(events)["suggestions"] == {"questions": []}
    assert client.get(f"/api/notebooks/{nid}/messages").json()[-1]["suggestions"] is None


# ------------------------------------------------------------------ ghi chú


def test_notes_crud(client, nb):
    nid, _ = nb
    r = client.post(f"/api/notebooks/{nid}/notes", json={"content": "## Ý chính\n\nBạch Đằng năm 938 [1]."})
    assert r.status_code == 201
    note = r.json()
    assert note["title"] == "Ý chính" and note["kind"] == "manual"

    r = client.patch(f"/api/notes/{note['id']}", json={"title": "  Tên   mới ", "content": "Nội dung mới"})
    assert r.json()["title"] == "Tên mới" and r.json()["content"] == "Nội dung mới"
    assert client.patch(f"/api/notes/{note['id']}", json={"title": " "}).status_code == 422
    assert client.patch(f"/api/notes/{note['id']}", json={"bogus": 1}).status_code == 422

    client.post(f"/api/notebooks/{nid}/notes", json={"title": "Thứ hai", "content": ""})
    titles = [n["title"] for n in client.get(f"/api/notebooks/{nid}/notes").json()]
    assert titles == ["Thứ hai", "Tên mới"]  # mới cập nhật lên đầu

    assert client.delete(f"/api/notes/{note['id']}").status_code == 204
    assert client.get(f"/api/notes/{note['id']}").status_code == 404
    assert client.get("/api/notebooks/khong-co/notes").status_code == 404
    assert client.post(f"/api/notebooks/{nid}/notes", json={"kind": "bogus"}).status_code == 422


def test_save_answer_as_note(client, fake, nb):
    nid, _ = nb
    fake.script = [*_tokens(ANSWER + BLOCK), StreamEvent.make_usage(Usage(1, 1))]
    _, events = chat(client, nid, question="Ngô Quyền đánh thắng quân Nam Hán năm nào?")
    mid = events[0][1]["message_id"]

    r = client.post(f"/api/messages/{mid}/save-as-note")
    assert r.status_code == 201
    note = r.json()
    assert note["kind"] == "chat" and note["message_id"] == mid
    assert note["title"] == "Ngô Quyền đánh thắng quân Nam Hán năm nào?"
    assert note["content"] == ANSWER                     # không có khối gợi ý
    assert note["citations"][0]["n"] == 1                 # giữ trích dẫn

    # Bấm lại: không tạo bản trùng.
    again = client.post(f"/api/messages/{mid}/save-as-note").json()
    assert again["id"] == note["id"]
    assert len(client.get(f"/api/notebooks/{nid}/notes").json()) == 1
    assert client.get(f"/api/notebooks/{nid}/messages").json()[-1]["note_id"] == note["id"]

    # Câu hỏi của người dùng / tin nhắn không tồn tại.
    qid = events[0][1]["user_message_id"]
    assert client.post(f"/api/messages/{qid}/save-as-note").status_code == 422
    assert client.post("/api/messages/khong-co/save-as-note").status_code == 404

    # Xoá chat: ghi chú vẫn còn (message_id -> NULL).
    client.delete(f"/api/notebooks/{nid}/messages")
    kept = client.get(f"/api/notes/{note['id']}").json()
    assert kept["content"] == ANSWER and kept["message_id"] is None


def test_followup_rule_in_system_prompt():
    from app.chat.prompts import SYSTEM_PROMPT

    assert "<followups>" in SYSTEM_PROMPT and "3 câu hỏi" in SYSTEM_PROMPT


@pytest.fixture()
def fake(client, tmp_path):
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"models": [{"provider": "fake", "model": "fake-1", "label": "Fake 1"}]}),
                      encoding="utf-8")
    provider = FakeProvider()
    app.dependency_overrides[get_registry] = lambda: ModelRegistry({"fake": provider}, models)
    yield provider
    app.dependency_overrides.pop(get_registry, None)


@pytest.fixture()
def nb(client):
    from conftest import wait_for_source

    nid = client.post("/api/notebooks", json={"title": "Gợi ý"}).json()["id"]
    sid = client.post(f"/api/notebooks/{nid}/sources/text",
                      json={"text": "Năm 938 Ngô Quyền đánh tan quân Nam Hán trên sông Bạch Đằng."}).json()["id"]
    wait_for_source(client, sid)
    yield nid, sid
    client.delete(f"/api/notebooks/{nid}")
