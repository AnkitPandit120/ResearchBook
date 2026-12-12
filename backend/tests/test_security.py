"""Rà soát bảo mật: key không lộ, CSRF / DNS rebinding, giới hạn body, upload, path traversal."""

from __future__ import annotations

import json

import pytest
from conftest import FIXTURES

from app.config import settings
from app.main import app

API = "/api/notebooks"


# ------------------------------------------------------------------ trang web lạ trong trình duyệt


@pytest.mark.parametrize("headers", [
    {"origin": "https://evil.example"},
    {"origin": "http://127.0.0.1.evil.example"},
    {"origin": "null"},                       # iframe sandbox / file://
    {"sec-fetch-site": "cross-site"},
])
def test_cross_site_writes_are_blocked(client, headers):
    before = len(client.get(API).json())
    r = client.post(API, json={"title": "từ trang lạ"}, headers=headers)
    assert r.status_code == 403 and "trang web khác" in r.json()["detail"]
    assert len(client.get(API).json()) == before  # không tạo được gì


@pytest.mark.parametrize("origin", ["http://127.0.0.1:8000", "http://localhost:8000", "http://127.0.0.1:5173"])
def test_same_app_and_dev_server_allowed(client, origin):
    r = client.post(API, json={"title": "ok"}, headers={"origin": origin, "sec-fetch-site": "same-origin"})
    assert r.status_code == 201
    client.delete(f"{API}/{r.json()['id']}", headers={"origin": origin})


def test_scripts_without_origin_still_work(client):
    """curl / PowerShell / scripts/chat.py không gửi Origin."""
    r = client.post(API, json={"title": "từ script"})
    assert r.status_code == 201
    client.delete(f"{API}/{r.json()['id']}")


def test_reads_are_not_blocked_by_origin(client):
    assert client.get(API, headers={"origin": "https://evil.example"}).status_code == 200


def test_dns_rebinding_host_rejected(client):
    r = client.get(API, headers={"host": "evil.example"})
    assert r.status_code == 421
    r = client.get(API, headers={"host": "evil.example:8000"})
    assert r.status_code == 421
    for ok in ("127.0.0.1:8000", "localhost:8000", "localhost", "[::1]:8000"):
        assert client.get(API, headers={"host": ok}).status_code == 200, ok


def test_simple_cross_site_form_post_cannot_create(client):
    """<form> HTML từ trang khác: không đặt được Content-Type JSON -> server từ chối."""
    r = client.post(API, content='{"title":"x"}', headers={"content-type": "text/plain"})
    assert r.status_code == 422


# ------------------------------------------------------------------ giới hạn kích thước


def test_json_body_limit_with_and_without_content_length(client):
    big = json.dumps({"text": "a" * (11 * 1024 * 1024)})
    r = client.post(f"{API}/x/sources/text", content=big, headers={"content-type": "application/json"})
    assert r.status_code == 413

    def chunked():
        for _ in range(12):
            yield b"a" * (1024 * 1024)

    r = client.post(f"{API}/x/sources/text", content=chunked(), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"


def test_csp_on_frontend_pages(client):
    if not (settings.data_dir and (app.state.__dict__ is not None)):
        pytest.skip()
    from app.config import FRONTEND_DIST

    if not (FRONTEND_DIST / "index.html").is_file():
        pytest.skip("frontend chưa build")
    r = client.get("/")
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "unsafe-eval" not in csp and "frame-ancestors 'none'" in csp
    assert "<script>" not in r.text  # không còn script viết thẳng trong HTML


def test_api_docs_page_not_blocked_by_csp(client):
    # Swagger UI dùng script inline + CDN: không gắn CSP để trang /docs vẫn mở được.
    r = client.get("/docs")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers
    assert r.headers["x-frame-options"] == "DENY"


# ------------------------------------------------------------------ API key không lộ


def test_api_keys_never_returned(client, monkeypatch):
    from app.providers.registry import ModelRegistry, build_providers, get_registry

    secret = "sk-ant-api03-TOPSECRET-abcdefghij"
    reg = ModelRegistry(build_providers({"ANTHROPIC_API_KEY": secret}), settings.models_file)
    app.dependency_overrides[get_registry] = lambda: reg
    try:
        nid = client.post(API, json={"title": "k"}).json()["id"]
        for path in ["/api/models", "/api/health", f"{API}/{nid}", f"{API}/{nid}/ai-settings",
                     "/api/models/remote/gemini", "/openapi.json"]:
            r = client.get(path)
            assert secret not in r.text and "TOPSECRET" not in r.text, path
        client.delete(f"{API}/{nid}")
    finally:
        app.dependency_overrides.pop(get_registry, None)


def test_env_file_not_served(client):
    for path in ["/../backend/.env", "/..%2fbackend%2f.env", "/%2e%2e/%2e%2e/backend/.env",
                 "/assets/..%2f..%2f..%2fbackend%2f.env", "/backend/.env", "/.env", "/models.json"]:
        r = client.get(path)
        assert "API_KEY" not in r.text, path


# ------------------------------------------------------------------ upload & đường dẫn file


def test_upload_filename_traversal_is_neutralised(client):
    nid = client.post(API, json={"title": "u"}).json()["id"]
    try:
        for name in ["../../evil.txt", "..\\..\\evil.txt", "/etc/passwd.txt", "C:\\Windows\\win.txt",
                     "a/../../b.txt", "\x00evil.txt"]:
            r = client.post(f"{API}/{nid}/sources/upload", files=[("files", (name, b"noi dung", "text/plain"))])
            assert r.status_code == 201, (name, r.text)
            src = r.json()["created"][0]
            assert "/" not in src["original_name"] and "\\" not in src["original_name"]
        files = list((settings.uploads_dir / nid).iterdir())
        assert files and all(f.parent == settings.uploads_dir / nid for f in files)
        assert all(len(f.stem) == 32 for f in files)  # tên file trên đĩa = id ngẫu nhiên, không dùng tên người dùng
    finally:
        client.delete(f"{API}/{nid}")


def test_notebook_id_traversal_in_upload_path(client):
    """id notebook lạ (../..) không bao giờ thành đường dẫn: server chỉ ghi file khi notebook tồn tại."""
    for bad in ["..%2f..%2fx", "..", "%2e%2e"]:
        r = client.post(f"{API}/{bad}/sources/upload", files=[("files", ("a.txt", b"x", "text/plain"))])
        assert r.status_code in (404, 405), (bad, r.status_code)
    assert not (settings.uploads_dir.parent / "x").exists()
    assert not any(p.suffix == ".txt" for p in settings.data_dir.rglob("*") if p.parent == settings.data_dir)


def test_note_export_and_source_ids_cannot_escape(client):
    for path in ["/api/notes/..%2f..%2fbackend%2f.env/export.md", "/api/sources/..%2f..%2fx/content",
                 "/api/chunks/..%2f1"]:
        r = client.get(path)
        assert r.status_code in (404, 422) and "API_KEY" not in r.text, path


def test_disguised_files_rejected(client):
    nid = client.post(API, json={"title": "d"}).json()["id"]
    try:
        r = client.post(f"{API}/{nid}/sources/upload", files=[("files", ("x.pdf", b"MZ\x90\x00 exe", "application/pdf"))])
        assert r.status_code == 400
        r = client.post(f"{API}/{nid}/sources/upload", files=[("files", ("x.docx", b"%PDF-1.4", "application/msword"))])
        assert r.status_code == 400
        r = client.post(f"{API}/{nid}/sources/upload", files=[("files", ("x.exe", b"MZ", "application/octet-stream"))])
        assert r.status_code == 400
        pdf = (FIXTURES / "sample.pdf").read_bytes()
        assert client.post(f"{API}/{nid}/sources/upload", files=[("files", ("ok.pdf", pdf, "application/pdf"))]).status_code == 201
    finally:
        client.delete(f"{API}/{nid}")


def test_url_sources_cannot_reach_local_services(client):
    from conftest import wait_for_source

    nid = client.post(API, json={"title": "url"}).json()["id"]
    try:
        for url in ["http://127.0.0.1:8000/api/models", "http://localhost/", "http://[::1]:8000/",
                    "http://169.254.169.254/latest/meta-data/", "file:///C:/Windows/win.ini"]:
            r = client.post(f"{API}/{nid}/sources/url", json={"url": url})
            if r.status_code == 422:
                continue
            src = wait_for_source(client, r.json()["id"])
            assert src["status"] == "error", url
    finally:
        client.delete(f"{API}/{nid}")
