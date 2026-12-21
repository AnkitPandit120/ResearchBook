from __future__ import annotations

from test_chat import chat, default_script, fake, nb  # noqa: F401

from app.db import connect, migrate


def test_first_question_creates_session_with_title(client, fake, nb):
    nid, _ = nb
    assert client.get(f"/api/notebooks/{nid}/chat-sessions").json() == []
    _, ev = chat(client, nid, question="Ngô Quyền đánh quân Nam Hán ở đâu?")
    sessions = client.get(f"/api/notebooks/{nid}/chat-sessions").json()
    assert len(sessions) == 1
    assert sessions[0]["title"] == "Ngô Quyền đánh quân Nam Hán ở đâu?"
    assert sessions[0]["message_count"] == 2
    assert ev[0][1]["session_id"] == sessions[0]["id"]


def test_sessions_keep_separate_history(client, fake, nb):
    nid, _ = nb
    fake.script = default_script("Trả lời A [1].")
    chat(client, nid, question="Câu hỏi phiên A?")
    first = client.get(f"/api/notebooks/{nid}/chat-sessions").json()[0]["id"]

    second = client.post(f"/api/notebooks/{nid}/chat-sessions", json={}).json()
    assert second["title"] is None and second["message_count"] == 0
    fake.script = default_script("Trả lời B [1].")
    chat(client, nid, question="Câu hỏi phiên B?", session_id=second["id"])
    sent = fake.calls[-1]["messages"]
    assert len(sent) == 1 and "Câu hỏi phiên A?" not in sent[0].content

    a = client.get(f"/api/notebooks/{nid}/messages", params={"session_id": first}).json()
    b = client.get(f"/api/notebooks/{nid}/messages", params={"session_id": second["id"]}).json()
    assert [m["content"] for m in a if m["role"] == "user"] == ["Câu hỏi phiên A?"]
    assert [m["content"] for m in b if m["role"] == "user"] == ["Câu hỏi phiên B?"]
    assert all(m["session_id"] == second["id"] for m in b)

    fake.script = default_script("Tiếp A [1].")
    chat(client, nid, question="Còn gì nữa?", session_id=first)
    history = [m.content for m in fake.calls[-1]["messages"][:-1]]
    assert history == ["Câu hỏi phiên A?", "Trả lời A [1]."]

    latest = client.get(f"/api/notebooks/{nid}/messages").json()
    assert latest[-1]["session_id"] == first


def test_rename_clear_and_delete_session(client, fake, nb):
    nid, _ = nb
    chat(client, nid, question="Câu một?")
    sid = client.get(f"/api/notebooks/{nid}/chat-sessions").json()[0]["id"]

    r = client.patch(f"/api/notebooks/{nid}/chat-sessions/{sid}", json={"title": "  Ôn tập   chương 1 "})
    assert r.status_code == 200 and r.json()["title"] == "Ôn tập chương 1"
    assert client.patch(f"/api/notebooks/{nid}/chat-sessions/{sid}", json={"title": "   "}).status_code == 422

    assert client.delete(f"/api/notebooks/{nid}/messages", params={"session_id": sid}).status_code == 204
    kept = client.get(f"/api/notebooks/{nid}/chat-sessions").json()
    assert kept[0]["id"] == sid and kept[0]["message_count"] == 0

    assert client.delete(f"/api/notebooks/{nid}/chat-sessions/{sid}").status_code == 204
    assert client.get(f"/api/notebooks/{nid}/chat-sessions").json() == []
    assert client.delete(f"/api/notebooks/{nid}/chat-sessions/{sid}").status_code == 404


def test_session_of_other_notebook_is_rejected(client, fake, nb):
    nid, _ = nb
    other = client.post("/api/notebooks", json={"title": "Khác"}).json()["id"]
    try:
        foreign = client.post(f"/api/notebooks/{other}/chat-sessions", json={"title": "x"}).json()["id"]
        r, _ = chat(client, nid, session_id=foreign)
        assert r.status_code == 404
        assert client.get(f"/api/notebooks/{nid}/messages", params={"session_id": foreign}).status_code == 404
        assert client.patch(f"/api/notebooks/{nid}/chat-sessions/{foreign}", json={"title": "y"}).status_code == 404
    finally:
        client.delete(f"/api/notebooks/{other}")


def test_export_import_keeps_sessions(client, fake, nb):
    nid, _ = nb
    chat(client, nid, question="Phiên một?")
    second = client.post(f"/api/notebooks/{nid}/chat-sessions", json={"title": "Phiên hai"}).json()["id"]
    chat(client, nid, question="Câu trong phiên hai?", session_id=second)
    blob = client.get(f"/api/notebooks/{nid}/export.zip").content
    r = client.post("/api/notebooks/import", files={"file": ("nb.zip", blob, "application/zip")})
    assert r.status_code == 201
    new_id = r.json()["notebook_id"]
    try:
        sessions = client.get(f"/api/notebooks/{new_id}/chat-sessions").json()
        assert sorted(s["title"] for s in sessions) == ["Phiên hai", "Phiên một?"]
        assert all(s["message_count"] == 2 for s in sessions)
    finally:
        client.delete(f"/api/notebooks/{new_id}")


def test_migration_026_moves_old_messages_into_one_session(tmp_path):
    db = tmp_path / "old.db"
    assert migrate(db, target=25) == 25
    c = connect(db)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb', 'N', 't', 't')")
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('empty', 'E', 't', 't')")
        c.execute("INSERT INTO messages (id, notebook_id, role, content, created_at)"
                  " VALUES ('m1', 'nb', 'user', 'Câu hỏi\nđầu tiên', '2026-01-01')")
        c.execute("INSERT INTO messages (id, notebook_id, role, content, created_at)"
                  " VALUES ('m2', 'nb', 'assistant', 'Đáp', '2026-01-02')")
    c.close()
    assert migrate(db) >= 26
    c = connect(db)
    try:
        rows = c.execute("SELECT notebook_id, title, created_at, updated_at FROM chat_sessions").fetchall()
        assert [tuple(r) for r in rows] == [("nb", "Câu hỏi đầu tiên", "2026-01-01", "2026-01-02")]
        assert c.execute("SELECT COUNT(DISTINCT session_id) FROM messages WHERE session_id IS NOT NULL").fetchone()[0] == 1
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        c.close()
