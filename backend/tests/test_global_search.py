from __future__ import annotations

from conftest import wait_for_source


def _notebook(client, title, text, password=None):
    body = {"title": title}
    if password:
        body["password"] = password
    nid = client.post("/api/notebooks", json=body).json()["id"]
    sid = client.post(f"/api/notebooks/{nid}/sources/text",
                      json={"title": f"Nguồn {title}", "text": text}).json().get("id")
    if sid:
        wait_for_source(client, sid)
    return nid, sid


def test_search_across_notebooks(client):
    a, sa = _notebook(client, "Sử Việt", "Năm 938 Ngô Quyền đánh tan quân Nam Hán trên sông Bạch Đằng.")
    b, sb = _notebook(client, "Địa lý", "Sông Bạch Đằng chảy qua Quảng Ninh và Hải Phòng ra vịnh Bắc Bộ.")
    c, _ = _notebook(client, "Toán", "Định lý Pythagoras nói về tam giác vuông.")
    try:
        r = client.post("/api/search", json={"query": "sông Bạch Đằng"})
        assert r.status_code == 200
        data = r.json()
        assert data["notebooks_searched"] >= 3 and data["retrievers"]
        hits = {(h["notebook_id"], h["source_id"]) for h in data["results"]}
        assert (a, sa) in hits and (b, sb) in hits
        top = [h for h in data["results"] if h["notebook_id"] in (a, b)]
        assert all("Bạch Đằng" in h["content"] for h in top)
        hit = next(h for h in data["results"] if h["notebook_id"] == a)
        assert hit["notebook_title"] == "Sử Việt" and hit["source_title"] == "Nguồn Sử Việt"
        assert client.get(f"/api/chunks/{hit['chunk_id']}").json()["source_id"] == sa
    finally:
        for nid in (a, b, c):
            client.delete(f"/api/notebooks/{nid}")


def test_search_skips_password_notebooks_and_disabled_sources(client):
    a, sa = _notebook(client, "Mở", "Thăng Long được Lý Thái Tổ chọn làm kinh đô năm 1010.")
    b, sb = _notebook(client, "Tắt", "Thăng Long là tên cũ của Hà Nội.")
    try:
        client.patch(f"/api/sources/{sb}", json={"enabled": False})
        locked = client.post("/api/notebooks", json={"title": "Khoá", "password": "matkhau123"}).json()["id"]
        try:
            data = client.post("/api/search", json={"query": "Thăng Long"}).json()
            ids = {h["notebook_id"] for h in data["results"]}
            assert a in ids and b not in ids and locked not in ids
            assert data["locked_skipped"] >= 1
        finally:
            client.delete(f"/api/notebooks/{locked}")
    finally:
        client.delete(f"/api/notebooks/{a}")
        client.delete(f"/api/notebooks/{b}")


def test_search_validation_and_limit(client):
    assert client.post("/api/search", json={"query": "   "}).status_code == 422
    assert client.post("/api/search", json={"query": "x", "top_k": 0}).status_code == 422
    assert client.post("/api/search", json={"query": "x", "extra": 1}).status_code == 422
    data = client.post("/api/search", json={"query": "không có gì khớp zzqx", "top_k": 5}).json()
    assert len(data["results"]) <= 5
