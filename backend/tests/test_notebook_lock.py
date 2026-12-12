"""Mô tả + mật khẩu bảo vệ notebook (v1.6)."""

from __future__ import annotations

import io
import json
import zipfile

import pytest

from app.db import connect
from app.services import notebook_lock as lock

HDR = "X-Notebook-Key"


@pytest.fixture(autouse=True)
def _clean_lock_state():
    lock.reset()
    yield
    lock.reset()


def _make(client, **body):
    r = client.post("/api/notebooks", json={"title": "Bí mật", **body})
    assert r.status_code == 201, r.text
    return r.json()


def _seed_content(nb_id: str) -> dict[str, str | int]:
    """Thêm thẳng vào DB một nguồn + đoạn + tin nhắn + ghi chú (không cần chạy xử lý nguồn)."""
    c = connect()
    try:
        with c:
            c.execute("INSERT INTO sources (id, notebook_id, type, title, status, enabled, created_at, updated_at)"
                      " VALUES (?, ?, 'text', 'Nhật ký', 'ready', 1, 't', 't')", (f"s-{nb_id}", nb_id))
            c.execute("INSERT INTO source_contents (source_id, text) VALUES (?, 'Mật mã là 1234')", (f"s-{nb_id}",))
            cur = c.execute(
                "INSERT INTO chunks (source_id, notebook_id, position, content, search_text, char_start, char_end)"
                " VALUES (?, ?, 0, 'Mật mã là 1234', 'mat ma la 1234', 0, 14)", (f"s-{nb_id}", nb_id))
            chunk_id = cur.lastrowid
            c.execute("INSERT INTO messages (id, notebook_id, role, content, status, created_at)"
                      " VALUES (?, ?, 'assistant', 'Câu trả lời', 'done', 't')", (f"m-{nb_id}", nb_id))
            c.execute("INSERT INTO notes (id, notebook_id, title, content, created_at, updated_at)"
                      " VALUES (?, ?, 'Ghi chú', 'nội dung', 't', 't')", (f"n-{nb_id}", nb_id))
    finally:
        c.close()
    return {"source": f"s-{nb_id}", "chunk": chunk_id, "message": f"m-{nb_id}", "note": f"n-{nb_id}"}


# ------------------------------------------------------------------ tạo notebook

def test_create_defaults_unchanged(client):
    nb = client.post("/api/notebooks", json={}).json()
    try:
        assert nb["title"] == "Notebook chưa đặt tên"
        assert nb["description"] is None
        assert nb["has_password"] is False and nb["locked"] is False
        assert nb["unlock_token"] is None
    finally:
        client.delete(f"/api/notebooks/{nb['id']}")


def test_create_with_description_and_blank_password(client):
    nb = _make(client, emoji="🐉", description="  Ôn thi\r\nKinh tế vĩ mô  ", password="")
    try:
        assert nb["emoji"] == "🐉"
        assert nb["description"] == "Ôn thi\nKinh tế vĩ mô"
        assert nb["has_password"] is False
        got = client.get(f"/api/notebooks/{nb['id']}").json()
        assert got["description"] == "Ôn thi\nKinh tế vĩ mô"
        # Sửa / xoá mô tả.
        r = client.patch(f"/api/notebooks/{nb['id']}", json={"description": "Mới"})
        assert r.json()["description"] == "Mới"
        r = client.patch(f"/api/notebooks/{nb['id']}", json={"description": "   "})
        assert r.json()["description"] is None
    finally:
        client.delete(f"/api/notebooks/{nb['id']}")


@pytest.mark.parametrize("bad", ["abc", "    "])
def test_create_rejects_weak_password(client, bad):
    r = client.post("/api/notebooks", json={"password": bad})
    assert r.status_code == 422


def test_password_is_hashed_not_stored(client):
    nb = _make(client, password="matkhau-bi-mat")
    try:
        c = connect()
        try:
            stored = c.execute("SELECT password_hash FROM notebooks WHERE id = ?", (nb["id"],)).fetchone()[0]
        finally:
            c.close()
        assert stored.startswith("pbkdf2_sha256$600000$")
        assert "matkhau" not in stored
        # Người vừa tạo được cấp vé, vào thẳng notebook.
        assert nb["unlock_token"] and nb["locked"] is False and nb["has_password"] is True
    finally:
        client.delete(f"/api/notebooks/{nb['id']}", headers={HDR: nb["unlock_token"]})


# ------------------------------------------------------------------ khoá / mở khoá

def test_locked_notebook_hides_content_everywhere(client):
    nb = _make(client, description="Không ai được đọc", password="1234abcd")
    ids = _seed_content(nb["id"])
    token = nb["unlock_token"]
    nid = nb["id"]
    try:
        # Danh sách / thông tin: lộ tên + biểu tượng, giấu mô tả và số nguồn.
        listed = next(n for n in client.get("/api/notebooks").json() if n["id"] == nid)
        assert listed["locked"] is True and listed["description"] is None and listed["source_count"] == 0
        assert client.get(f"/api/notebooks/{nid}").json()["locked"] is True

        blocked = [
            ("GET", f"/api/notebooks/{nid}/sources"),
            ("GET", f"/api/notebooks/{nid}/messages"),
            ("GET", f"/api/notebooks/{nid}/notes"),
            ("GET", f"/api/notebooks/{nid}/ai-settings"),
            ("GET", f"/api/notebooks/{nid}/chat-config"),
            ("GET", f"/api/notebooks/{nid}/index-status"),
            ("GET", f"/api/notebooks/{nid}/export.zip"),
            ("POST", f"/api/notebooks/{nid}/chat"),
            ("POST", f"/api/notebooks/{nid}/studio/summary"),
            ("POST", f"/api/notebooks/{nid}/retrieve"),
            ("PATCH", f"/api/notebooks/{nid}"),
            ("DELETE", f"/api/notebooks/{nid}"),
            ("DELETE", f"/api/notebooks/{nid}/messages"),
            ("GET", f"/api/sources/{ids['source']}"),
            ("GET", f"/api/sources/{ids['source']}/content"),
            ("DELETE", f"/api/sources/{ids['source']}"),
            ("GET", f"/api/chunks/{ids['chunk']}"),
            ("GET", f"/api/notes/{ids['note']}"),
            ("GET", f"/api/notes/{ids['note']}/export.md"),
            ("POST", f"/api/messages/{ids['message']}/save-as-note"),
        ]
        for method, url in blocked:
            r = client.request(method, url, json={} if method in ("POST", "PATCH") else None)
            assert r.status_code == 423, (method, url, r.status_code)
            assert r.json()["locked"] is True
            assert "1234" not in r.text
            # Vé sai / của notebook khác cũng không qua.
            r = client.request(method, url, headers={HDR: "khong-hop-le"},
                               json={} if method in ("POST", "PATCH") else None)
            assert r.status_code == 423, (method, url)

        # Có vé: dùng bình thường (header hoặc ?unlock= khi tải file).
        assert client.get(f"/api/notebooks/{nid}/sources", headers={HDR: token}).status_code == 200
        assert client.get(f"/api/sources/{ids['source']}/content", headers={HDR: token}).json()["text"] == "Mật mã là 1234"
        assert client.get(f"/api/notes/{ids['note']}/export.md", params={"unlock": token}).status_code == 200
        assert client.get(f"/api/notebooks/{nid}/export.zip", params={"unlock": token}).status_code == 200
        info = client.get(f"/api/notebooks/{nid}", headers={HDR: token}).json()
        assert info["locked"] is False and info["description"] == "Không ai được đọc" and info["source_count"] == 1
        # Nhiều vé cùng lúc (cách nhau dấu phẩy) vẫn nhận đúng vé của notebook này.
        assert client.get(f"/api/notebooks/{nid}/notes", headers={HDR: f"xyz,{token}"}).status_code == 200
        # ?unlock= chỉ dùng cho GET (tải file), không mở khoá thao tác ghi.
        assert client.delete(f"/api/notebooks/{nid}/messages", params={"unlock": token}).status_code == 423
    finally:
        client.delete(f"/api/notebooks/{nid}", headers={HDR: token})


def test_unlock_flow_and_lock_again(client):
    nb = _make(client, password="Mật khẩu có dấu")
    nid = nb["id"]
    try:
        r = client.post(f"/api/notebooks/{nid}/unlock", json={"password": "sai rồi"})
        assert r.status_code == 403 and r.json()["detail"] == "Mật khẩu không đúng."
        r = client.post(f"/api/notebooks/{nid}/unlock", json={"password": "Mật khẩu có dấu"})
        assert r.status_code == 200
        token = r.json()["token"]
        assert client.get(f"/api/notebooks/{nid}/messages", headers={HDR: token}).status_code == 200
        # Khoá lại: vé hết hiệu lực.
        assert client.post(f"/api/notebooks/{nid}/lock", headers={HDR: token}).status_code == 204
        assert client.get(f"/api/notebooks/{nid}/messages", headers={HDR: token}).status_code == 423
        # Notebook không có mật khẩu: unlock trả 409.
        plain = client.post("/api/notebooks", json={}).json()
        assert client.post(f"/api/notebooks/{plain['id']}/unlock", json={"password": "x"}).status_code == 409
        client.delete(f"/api/notebooks/{plain['id']}")
    finally:
        r = client.post(f"/api/notebooks/{nid}/unlock", json={"password": "Mật khẩu có dấu"})
        client.delete(f"/api/notebooks/{nid}", headers={HDR: r.json()["token"]})


def test_token_only_opens_its_own_notebook(client):
    a = _make(client, password="aaaa1111")
    b = _make(client, password="bbbb2222")
    try:
        assert client.get(f"/api/notebooks/{b['id']}/notes", headers={HDR: a["unlock_token"]}).status_code == 423
        assert client.get(f"/api/notebooks/{a['id']}/notes", headers={HDR: a["unlock_token"]}).status_code == 200
    finally:
        client.delete(f"/api/notebooks/{a['id']}", headers={HDR: a["unlock_token"]})
        client.delete(f"/api/notebooks/{b['id']}", headers={HDR: b["unlock_token"]})


def test_too_many_wrong_passwords_waits(client):
    nb = _make(client, password="dung-roi")
    nid = nb["id"]
    try:
        for _ in range(lock.MAX_FAILS):
            assert client.post(f"/api/notebooks/{nid}/unlock", json={"password": "sai"}).status_code == 403
        r = client.post(f"/api/notebooks/{nid}/unlock", json={"password": "dung-roi"})
        assert r.status_code == 429 and "giây" in r.json()["detail"]
    finally:
        client.delete(f"/api/notebooks/{nid}", headers={HDR: nb["unlock_token"]})


def test_unlocked_notebooks_unaffected(client):
    """Notebook không đặt mật khẩu vẫn dùng như cũ khi có notebook khác bị khoá."""
    locked = _make(client, password="khoa-lai")
    plain = client.post("/api/notebooks", json={"title": "Mở"}).json()
    try:
        assert client.get(f"/api/notebooks/{plain['id']}/messages").status_code == 200
        assert client.patch(f"/api/notebooks/{plain['id']}", json={"emoji": "🐱"}).json()["emoji"] == "🐱"
    finally:
        client.delete(f"/api/notebooks/{plain['id']}")
        client.delete(f"/api/notebooks/{locked['id']}", headers={HDR: locked["unlock_token"]})


# ------------------------------------------------------------------ đặt / đổi / gỡ mật khẩu

def test_set_change_remove_password(client):
    nb = client.post("/api/notebooks", json={"title": "Sổ"}).json()
    nid = nb["id"]
    try:
        # Chưa có mật khẩu: đặt mới (không cần mật khẩu hiện có).
        assert client.put(f"/api/notebooks/{nid}/password", json={}).status_code == 422
        r = client.put(f"/api/notebooks/{nid}/password", json={"new_password": "mot-hai-ba"})
        assert r.status_code == 200 and r.json()["has_password"] is True
        token1 = r.json()["unlock_token"]
        assert client.get(f"/api/notebooks/{nid}/notes", headers={HDR: token1}).status_code == 200

        # Đổi: phải đúng mật khẩu hiện có.
        r = client.put(f"/api/notebooks/{nid}/password",
                       json={"current_password": "sai", "new_password": "bon-nam-sau"})
        assert r.status_code == 403
        r = client.put(f"/api/notebooks/{nid}/password", json={"new_password": "bon-nam-sau"})
        assert r.status_code == 403
        r = client.put(f"/api/notebooks/{nid}/password",
                       json={"current_password": "mot-hai-ba", "new_password": "bon-nam-sau"})
        assert r.status_code == 200
        token2 = r.json()["unlock_token"]
        # Vé cũ hết hiệu lực, vé mới dùng được; mật khẩu cũ không mở được nữa.
        assert client.get(f"/api/notebooks/{nid}/notes", headers={HDR: token1}).status_code == 423
        assert client.get(f"/api/notebooks/{nid}/notes", headers={HDR: token2}).status_code == 200
        assert client.post(f"/api/notebooks/{nid}/unlock", json={"password": "mot-hai-ba"}).status_code == 403
        assert client.post(f"/api/notebooks/{nid}/unlock", json={"password": "bon-nam-sau"}).status_code == 200

        # Mật khẩu mới quá ngắn -> 422.
        r = client.put(f"/api/notebooks/{nid}/password",
                       json={"current_password": "bon-nam-sau", "new_password": "ab"})
        assert r.status_code == 422

        # Gỡ mật khẩu: notebook mở cho mọi người.
        r = client.put(f"/api/notebooks/{nid}/password", json={"current_password": "bon-nam-sau", "new_password": None})
        assert r.status_code == 200 and r.json() == {"has_password": False, "unlock_token": None}
        assert client.get(f"/api/notebooks/{nid}/notes").status_code == 200
        assert client.get(f"/api/notebooks/{nid}").json()["has_password"] is False
    finally:
        client.delete(f"/api/notebooks/{nid}")


# ------------------------------------------------------------------ xuất / nhập

def test_export_drops_password_keeps_description(client):
    nb = _make(client, description="Mô tả đi theo", password="xuat-file")
    nid = nb["id"]
    try:
        r = client.get(f"/api/notebooks/{nid}/export.zip", headers={HDR: nb["unlock_token"]})
        assert r.status_code == 200
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            data = json.loads(z.read("notebook.json"))
        assert "password_hash" not in data["notebook"]
        assert data["notebook"]["description"] == "Mô tả đi theo"

        r = client.post("/api/notebooks/import", files={"file": ("nb.zip", r.content, "application/zip")})
        assert r.status_code == 201
        new_id = r.json()["notebook_id"]
        got = client.get(f"/api/notebooks/{new_id}").json()
        assert got["has_password"] is False and got["description"] == "Mô tả đi theo"
        client.delete(f"/api/notebooks/{new_id}")
    finally:
        client.delete(f"/api/notebooks/{nid}", headers={HDR: nb["unlock_token"]})


def test_verify_password_rejects_bad_hashes():
    assert lock.verify_password("x", None) is False
    assert lock.verify_password("x", "plain-text") is False
    assert lock.verify_password("x", "pbkdf2_sha256$99999999$AAAAAAAAAAAAAAAAAAAAAA==$" + "A" * 44) is False
    h = lock.hash_password("Tiếng Việt")
    import unicodedata
    assert lock.verify_password(unicodedata.normalize("NFD", "Tiếng Việt"), h) is True
