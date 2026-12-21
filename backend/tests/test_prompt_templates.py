from __future__ import annotations

from test_studio import long_nb, nb, run, studio  # noqa: F401

from app.db import connect, migrate
from app.studio import service as studio_service
from app.studio.templates import BUILTINS


def test_lists_builtins_and_translates_names(client):
    items = client.get("/api/prompt-templates").json()
    builtin = [t for t in items if t["builtin"]]
    assert [t["id"] for t in builtin] == [t.id for t in BUILTINS]
    assert all(t["prompt"] for t in builtin)
    en = client.get("/api/prompt-templates", headers={"X-RB-Lang": "en"}).json()
    assert {t["id"] for t in en} == {t["id"] for t in items}


def test_create_update_delete_own_template(client):
    r = client.post("/api/prompt-templates", json={
        "name": "  Tóm tắt   cho sếp ", "description": "Ngắn gọn", "prompt": "  Viết 5 gạch đầu dòng.  "})
    assert r.status_code == 201
    t = r.json()
    assert t["name"] == "Tóm tắt cho sếp" and t["prompt"] == "Viết 5 gạch đầu dòng." and not t["builtin"]
    try:
        r = client.put(f"/api/prompt-templates/{t['id']}", json={"name": "Báo cáo", "prompt": "Viết 3 ý."})
        assert r.status_code == 200 and r.json()["name"] == "Báo cáo" and r.json()["description"] == ""
        listed = client.get("/api/prompt-templates").json()
        assert listed[0]["id"] == t["id"]
    finally:
        assert client.delete(f"/api/prompt-templates/{t['id']}").status_code == 204
    assert client.delete(f"/api/prompt-templates/{t['id']}").status_code == 404


def test_validation_and_builtins_are_read_only(client):
    assert client.post("/api/prompt-templates", json={"name": " ", "prompt": "x"}).status_code == 422
    assert client.post("/api/prompt-templates", json={"name": "A", "prompt": "   "}).status_code == 422
    assert client.post("/api/prompt-templates", json={"name": "A", "prompt": "x", "extra": 1}).status_code == 422
    bid = BUILTINS[0].id
    assert client.put(f"/api/prompt-templates/{bid}", json={"name": "A", "prompt": "x"}).status_code == 403
    assert client.delete(f"/api/prompt-templates/{bid}").status_code == 403


def test_run_custom_template_saves_custom_note(client, studio, nb):
    nid, sid = nb
    t = client.post("/api/prompt-templates", json={"name": "Phân tích nhân vật", "prompt": "Liệt kê nhân vật."}).json()
    try:
        r, events = run(client, nid, "custom", template_id=t["id"])
        assert r.status_code == 200
        ev = dict(events)
        assert ev["start"]["task"] == "custom" and ev["start"]["title"] == "Phân tích nhân vật"
        sent = studio.calls[-1]["messages"][-1].content
        assert "<instructions>\nLiệt kê nhân vật.\n</instructions>" in sent
        assert '<source id="1" title="Lịch sử">' in sent
        note = client.get(f"/api/notes/{ev['done']['note_id']}").json()
        assert note["kind"] == "custom" and note["title"].startswith("Phân tích nhân vật · ")
        assert note["meta"]["template_id"] == t["id"] and note["meta"]["template"] == "Phân tích nhân vật"
        assert note["citations"][0]["source_id"] == sid
    finally:
        client.delete(f"/api/prompt-templates/{t['id']}")


def test_run_builtin_template_with_topic(client, studio, nb):
    nid, _ = nb
    r, events = run(client, nid, "custom", template_id="builtin-takeaways", topic="Nhà Lý")
    assert r.status_code == 200
    sent = studio.calls[-1]["messages"][-1].content
    assert "<topic>\nNhà Lý\n</topic>" in sent and BUILTINS[1].prompt in sent


def test_run_custom_requires_existing_template(client, studio, nb):
    nid, _ = nb
    assert run(client, nid, "custom")[0].status_code == 404
    assert run(client, nid, "custom", template_id="nope")[0].status_code == 404


def test_custom_template_map_reduce_keeps_prompt(client, studio, long_nb, monkeypatch):
    nid, _ = long_nb
    monkeypatch.setattr(studio_service, "part_budget_for", lambda model: 2500)
    r, events = run(client, nid, "custom", template_id="builtin-concepts")
    assert dict(events)["start"]["strategy"] == "map_reduce"
    map_calls = [c for c in studio.calls if "Đây là PHẦN" in c["messages"][-1].content]
    reduce_calls = [c for c in studio.calls if "<notes>" in c["messages"][-1].content]
    assert map_calls and "Lập bảng Markdown" in map_calls[0]["messages"][-1].content
    assert "<instructions>" in reduce_calls[-1]["messages"][-1].content


def test_migration_027_keeps_notes_and_allows_custom(tmp_path):
    db = tmp_path / "old.db"
    assert migrate(db, target=26) == 26
    c = connect(db)
    with c:
        c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES ('nb', 'N', 't', 't')")
        c.execute("INSERT INTO notes (id, notebook_id, kind, title, content, created_at, updated_at)"
                  " VALUES ('n1', 'nb', 'quiz', 'Q', 'x', 't', 't')")
    c.close()
    assert migrate(db) >= 27
    c = connect(db)
    try:
        assert c.execute("SELECT kind FROM notes WHERE id = 'n1'").fetchone()[0] == "quiz"
        with c:
            c.execute("INSERT INTO notes (id, notebook_id, kind, title, content, created_at, updated_at)"
                      " VALUES ('n2', 'nb', 'custom', 'C', 'y', 't', 't')")
        assert c.execute("SELECT COUNT(*) FROM prompt_templates").fetchone()[0] == 0
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        c.close()


def test_run_template_on_one_source(client, studio, nb):
    nid, sid = nb
    other = client.post(f"/api/notebooks/{nid}/sources/text", json={
        "title": "Địa lý", "text": "Sông Hồng bồi đắp đồng bằng Bắc Bộ."}).json()["id"]
    from conftest import wait_for_source
    wait_for_source(client, other)
    client.patch(f"/api/sources/{other}", json={"enabled": False})
    r, events = run(client, nid, "custom", template_id="builtin-takeaways", source_ids=[other])
    assert r.status_code == 200
    sent = studio.calls[-1]["messages"][-1].content
    assert 'title="Địa lý"' in sent and 'title="Lịch sử"' not in sent
    note = client.get(f"/api/notes/{dict(events)['done']['note_id']}").json()
    assert note["title"].endswith(" · Địa lý") and note["meta"]["source_ids"] == [other]

    assert run(client, nid, "custom", template_id="builtin-takeaways", source_ids=["nope"])[0].status_code == 404
    with connect() as conn:
        conn.execute("UPDATE sources SET status = 'processing' WHERE id = ?", (other,))
    assert run(client, nid, "custom", template_id="builtin-takeaways", source_ids=[other])[0].status_code == 409
    assert run(client, nid, "custom", template_id="builtin-takeaways", source_ids=[])[0].status_code == 422


def test_auto_template_setting(client, nb):
    nid, _ = nb
    assert client.get(f"/api/notebooks/{nid}/auto-template").json() == {
        "template_id": None, "template_name": None, "running": 0, "last_error": None}
    t = client.post("/api/prompt-templates", json={"name": "Tự động", "prompt": "Tóm tắt."}).json()
    r = client.put(f"/api/notebooks/{nid}/auto-template", json={"template_id": t["id"]})
    assert r.status_code == 200 and r.json()["template_name"] == "Tự động"
    assert client.put(f"/api/notebooks/{nid}/auto-template", json={"template_id": "nope"}).status_code == 404
    client.delete(f"/api/prompt-templates/{t['id']}")
    assert client.get(f"/api/notebooks/{nid}/auto-template").json()["template_id"] is None
    assert client.put("/api/notebooks/nope/auto-template", json={"template_id": None}).status_code == 404


def test_new_source_triggers_auto_template_once(client, studio, nb, monkeypatch):
    import asyncio
    import time

    from app.main import app as fastapi_app
    from app.providers.registry import get_registry
    from app.studio import auto

    nid, sid = nb
    registry = fastapi_app.dependency_overrides[get_registry]()
    seen = []

    async def fake_run(notebook_id, source_id, registry=None):
        seen.append((notebook_id, source_id))
        return True

    monkeypatch.setattr(auto, "run_one", fake_run)
    client.put(f"/api/notebooks/{nid}/auto-template", json={"template_id": "builtin-takeaways"})
    new = client.post(f"/api/notebooks/{nid}/sources/text", json={
        "title": "Mới", "text": "Nhà Trần ba lần đánh thắng quân Nguyên Mông."}).json()["id"]
    from conftest import wait_for_source
    wait_for_source(client, new)
    for _ in range(100):
        if seen and auto.pending(nid) == 0:
            break
        time.sleep(0.05)
    assert seen == [(nid, new)]

    monkeypatch.undo()
    assert asyncio.run(auto.run_one(nid, new, registry)) is True
    notes = [n for n in client.get(f"/api/notebooks/{nid}/notes").json() if n["kind"] == "custom"]
    assert len(notes) == 1 and notes[0]["meta"]["auto_source"] == new and notes[0]["title"].endswith(" · Mới")
    assert asyncio.run(auto.run_one(nid, new, registry)) is False
    assert auto.schedule(nid, new) is False
    client.put(f"/api/notebooks/{nid}/auto-template", json={"template_id": None})
    assert auto.schedule(nid, sid) is False


def test_auto_template_failure_is_reported(client, studio, nb, monkeypatch):
    import asyncio

    from app.main import app as fastapi_app
    from app.providers.registry import get_registry
    from app.studio import auto
    from app.studio import service as svc

    nid, sid = nb
    registry = fastapi_app.dependency_overrides[get_registry]()
    client.put(f"/api/notebooks/{nid}/auto-template", json={"template_id": "builtin-takeaways"})

    async def failing(req):
        yield "event: start\ndata: {}\n\n"
        yield 'event: error\ndata: {"code": "auth", "message": "Key hỏng"}\n\n'

    monkeypatch.setattr(svc, "run_studio", failing)
    assert asyncio.run(auto.run_one(nid, sid, registry)) is False
    assert client.get(f"/api/notebooks/{nid}/auto-template").json()["last_error"] == "Key hỏng"
    client.put(f"/api/notebooks/{nid}/auto-template", json={"template_id": "builtin-takeaways"})
    assert client.get(f"/api/notebooks/{nid}/auto-template").json()["last_error"] is None
    client.put(f"/api/notebooks/{nid}/auto-template", json={"template_id": None})
