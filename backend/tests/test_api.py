from app.db import connect, new_id, now_iso
from app.services.vi_text import to_search_text


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    from app.db import _migration_files

    assert body["schema_version"] == _migration_files()[-1][0]
    assert body["restart_needed"] is False


def test_health_reports_restart_needed_when_code_changes(client, monkeypatch):
    """Mã nguồn trên đĩa mới hơn bản đang chạy -> giao diện nhắc chạy lại start.bat."""
    from app.services import system

    monkeypatch.setattr(system, "_STARTED_STAMP", system.backend_stamp() - 1)
    monkeypatch.setattr(system, "_cache", {"at": 0.0, "value": None})
    assert client.get("/api/health").json()["restart_needed"] is True


def test_notebook_crud(client):
    r = client.post("/api/notebooks", json={"title": "  Lịch sử   Việt Nam  "})
    assert r.status_code == 201
    nb = r.json()
    assert nb["title"] == "Lịch sử Việt Nam"
    assert nb["source_count"] == 0
    nid = nb["id"]

    assert any(n["id"] == nid for n in client.get("/api/notebooks").json())
    assert client.get(f"/api/notebooks/{nid}").json()["title"] == "Lịch sử Việt Nam"

    r = client.patch(f"/api/notebooks/{nid}", json={"title": "Đổi tên", "emoji": "📚"})
    assert r.status_code == 200
    assert r.json()["title"] == "Đổi tên"
    assert r.json()["emoji"] == "📚"
    assert r.json()["updated_at"] >= nb["updated_at"]

    assert client.delete(f"/api/notebooks/{nid}").status_code == 204
    assert client.get(f"/api/notebooks/{nid}").status_code == 404
    assert client.delete(f"/api/notebooks/{nid}").status_code == 404


def test_notebook_default_title(client):
    r = client.post("/api/notebooks", json={})
    assert r.status_code == 201
    assert r.json()["title"] == "Notebook chưa đặt tên"


def test_notebook_validation(client):
    r = client.post("/api/notebooks", json={"title": "   "})
    assert r.status_code == 422
    assert "trống" in r.json()["detail"]

    nid = client.post("/api/notebooks", json={"title": "x"}).json()["id"]
    assert client.patch(f"/api/notebooks/{nid}", json={"title": None}).status_code == 422
    assert client.patch(f"/api/notebooks/{nid}", json={"bogus": 1}).status_code == 422
    assert client.post("/api/notebooks", json={"title": "a" * 201}).status_code == 422


def test_cascade_and_fts_vietnamese(client):
    """Xoá notebook phải xoá theo nguồn, chunk và chỉ mục FTS; tìm kiếm bỏ dấu."""
    nid = client.post("/api/notebooks", json={"title": "FTS"}).json()["id"]
    conn = connect()
    try:
        sid, ts = new_id(), now_iso()
        text = "Học máy là một nhánh của trí tuệ nhân tạo. Đồng hồ Đà Nẵng."
        with conn:
            conn.execute(
                "INSERT INTO sources (id, notebook_id, type, title, created_at, updated_at)"
                " VALUES (?, ?, 'text', 't', ?, ?)",
                (sid, nid, ts, ts),
            )
            conn.execute(
                "INSERT INTO chunks (source_id, notebook_id, position, content, search_text,"
                " char_start, char_end) VALUES (?, ?, 0, ?, ?, 0, ?)",
                (sid, nid, text, to_search_text(text), len(text)),
            )

        def search(q: str) -> int:
            return conn.execute(
                "SELECT COUNT(*) FROM chunks_fts WHERE chunks_fts MATCH ?",
                (to_search_text(q),),
            ).fetchone()[0]

        for q in ["hoc may", "trí tuệ", "dong ho", "Đà Nẵng", "da nang"]:
            assert search(q) == 1, q
        assert client.get(f"/api/notebooks/{nid}").json()["source_count"] == 1

        assert client.delete(f"/api/notebooks/{nid}").status_code == 204
        assert conn.execute("SELECT COUNT(*) FROM chunks WHERE notebook_id = ?", (nid,)).fetchone()[0] == 0
        assert search("hoc may") == 0
    finally:
        conn.close()


def test_api_unknown_route_is_404(client):
    assert client.get("/api/khong-ton-tai").status_code == 404


def test_json_responses_declare_utf8(client):
    """Thiếu charset thì PowerShell 5.1 đọc tiếng Việt thành ký tự rác."""
    nid = client.post("/api/notebooks", json={"title": "Tiếng Việt"}).json()["id"]
    responses = [
        client.get("/api/notebooks"),
        client.get(f"/api/notebooks/{nid}"),
        client.get("/api/notebooks/khong-co"),  # HTTPException 404
        client.post("/api/notebooks", json={"title": " "}),  # 422
        client.get("/api/health"),
    ]
    for r in responses:
        assert r.headers["content-type"] == "application/json; charset=utf-8", r.url
    assert responses[2].json()["detail"] == "Không tìm thấy notebook"
