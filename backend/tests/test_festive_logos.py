"""Bộ logo theo dịp lễ (Cài đặt → Bộ cài, services/festive_logos.py): chỉ tải khi bấm cài, kiểm tra SHA-256, phát hình
cho cả màn hình đăng nhập trên điện thoại, gỡ sạch. Quy tắc ngày lễ nằm ở giao diện: frontend/tests/holidays.test.mjs.

Không gọi mạng: "npm" là một máy chủ HTTP nhỏ trên máy, gói .tgz đóng từ packages/researchbook-festive-logos.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import tarfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx
import pytest

from app.main import app
from app.remote_gate import RemoteGate
from app.services import addons, festive_logos

PACKAGE = Path(__file__).resolve().parents[2] / "packages" / "researchbook-festive-logos"
ID = "festive-logos"


def _tgz(change=None) -> bytes:
    """Gói như `npm pack` tạo ra; change(tên, nội dung) -> nội dung khác, hoặc None để bỏ tệp đó."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for p in sorted(PACKAGE.rglob("*")):
            if not p.is_file():
                continue
            name, data = p.relative_to(PACKAGE).as_posix(), p.read_bytes()
            if change is not None:
                data = change(name, data)
                if data is None:
                    continue
            info = tarfile.TarInfo(f"package/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


@pytest.fixture()
def registry(monkeypatch):
    """state["body"]: gói trả về (None = 404); state["paths"]: các đường dẫn đã được hỏi."""
    state: dict = {"body": _tgz(), "paths": []}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            state["paths"].append(self.path)
            body = state["body"]
            self.send_response(200 if body is not None else 404)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("RESEARCHBOOK_REGISTRY", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(addons, "_pip", lambda args: pytest.fail(f"bộ logo không được cài / gỡ thư viện: {args}"))
    addons._jobs.clear()
    yield state
    server.shutdown()
    server.server_close()
    for d in festive_logos.folders():
        addons.shutil.rmtree(d, ignore_errors=True)
    addons._jobs.clear()


def _status(client) -> dict:
    return next(a for a in client.get("/api/addons").json() if a["id"] == ID)


def _run(client, action: str) -> dict:
    r = client.post(f"/api/addons/{ID}/{action}")
    assert r.status_code == 202, r.text
    end = time.time() + 10
    while time.time() < end:
        st = _status(client)
        if st["busy"] is None:
            return st
        time.sleep(0.02)
    raise AssertionError("cài / gỡ không xong")


def test_package_matches_the_pinned_manifest():
    raw = (PACKAGE / "manifest.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == festive_logos.MANIFEST_SHA256
    assert json.loads((PACKAGE / "package.json").read_text(encoding="utf-8"))["version"] == festive_logos.VERSION
    files = json.loads(raw)["files"]
    assert sorted(files) == [f"{n:02d}.svg" for n in range(63)]
    assert sorted(p.name for p in (PACKAGE / "logos").iterdir()) == sorted(files)
    for name, info in files.items():
        data = (PACKAGE / "logos" / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == info["sha256"] and len(data) == info["size"], name


def test_nothing_is_downloaded_until_installed(client, registry):
    st = _status(client)
    assert not st["installed"] and st["kind"] == "look" and st["title"] == "Logo theo dịp lễ"
    assert (st["download_kb"], st["disk_kb"], st["size_mb"]) == (festive_logos.DOWNLOAD_KB, festive_logos.DISK_KB, None)
    assert client.get("/api/remote/session").json()["festive_logos"] is False
    assert client.get("/holiday-logos/00.svg").status_code == 404
    assert registry["paths"] == []


def test_install_serve_and_uninstall(client, registry):
    st = _run(client, "install")
    assert st["installed"] and st["error"] is None and 200 < st["disk_kb"] < 300
    assert registry["paths"] == ["/researchbook-festive-logos/-/researchbook-festive-logos-1.0.0.tgz"]
    assert client.get("/api/remote/session").json()["festive_logos"] is True
    r = client.get("/holiday-logos/15.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert r.content == (PACKAGE / "logos" / "15.svg").read_bytes()
    assert r.headers["x-content-type-options"] == "nosniff" and "default-src 'self'" in r.headers["content-security-policy"]
    for bad in ("63.svg", "manifest.json", "0.svg"):
        assert client.get(f"/holiday-logos/{bad}").status_code == 404, bad
    assert festive_logos.path("../00.svg") is None and festive_logos.path("..\\00.svg") is None
    # Đã cài rồi thì không tải lại.
    _run(client, "install")
    assert len(registry["paths"]) == 1

    assert not _run(client, "uninstall")["installed"]
    assert client.get("/holiday-logos/15.svg").status_code == 404 and festive_logos.folders() == []
    assert client.get("/api/remote/session").json()["festive_logos"] is False


def test_status_never_says_idle_and_missing_right_after_install(client, registry, monkeypatch):
    """Cài xong đúng lúc giao diện đang hỏi trạng thái: không được trả "chưa cài, không bận" (giao diện sẽ thôi hỏi)."""
    real, addon = addons.installed, addons.find(ID)

    def finish_meanwhile(a):
        state = real(a)
        if a.id == ID:   # việc cài kết thúc ngay sau khi vừa xem trạng thái
            addons._jobs[ID] = {"action": "install", "running": False, "step": None, "progress": None, "error": None}
        return state

    addons._jobs[ID] = {"action": "install", "running": True, "step": None, "progress": None, "error": None}
    monkeypatch.setattr(addons, "installed", finish_meanwhile)
    st = addons.status(addon)
    assert not st["installed"] and st["busy"] == "install"


@pytest.mark.parametrize("change", [
    lambda name, data: data + b" " if name == "logos/15.svg" else data,       # hình bị sửa
    lambda name, data: data + b"\n" if name == "manifest.json" else data,     # manifest bị sửa
    lambda name, data: None if name == "logos/62.svg" else data,              # thiếu hình
])
def test_tampered_package_is_rejected(client, registry, change):
    registry["body"] = _tgz(change)
    st = _run(client, "install")
    assert not st["installed"] and st["error"] == "Chưa tải được bộ logo. Kiểm tra kết nối mạng rồi thử lại."
    assert festive_logos.folders() == []


def test_registry_errors_and_retry(client, registry):
    good = registry["body"]
    for body in (None, b"khong phai goi tgz"):
        registry["body"] = body
        assert _run(client, "install")["error"]
    registry["body"] = good
    st = _run(client, "install")
    assert st["installed"] and st["error"] is None


def test_new_version_replaces_the_old_folder(registry):
    old = festive_logos.folder().with_name("festive-logos-0.9.0")
    old.mkdir(parents=True)
    (old / "00.svg").write_text("<svg/>", encoding="utf-8")
    assert festive_logos.download() and festive_logos.folders() == [festive_logos.folder()]


def test_phone_login_screen_gets_the_logo_without_a_session(client, registry):
    _run(client, "install")

    async def go():
        transport = httpx.ASGITransport(app=RemoteGate(app), client=("192.168.1.23", 50000))
        async with httpx.AsyncClient(transport=transport, base_url="https://192.168.1.10:8443") as c:
            return (await c.get("/api/remote/session")).json(), (await c.get("/holiday-logos/22.svg")).status_code, \
                (await c.get("/api/addons")).status_code

    session, logo, api = asyncio.run(go())
    assert session == {"remote": True, "authenticated": False, "festive_logos": True}
    assert logo == 200 and api == 401


def test_other_add_ons_and_cleanup_are_not_affected(client, registry, monkeypatch, tmp_path):
    from app.services import cleanup, storage

    _run(client, "install")
    addon = addons.find(ID)
    assert addons._removable(addon) == [] and addons.download_mb(ID) == 0
    # Dọn sau cập nhật chỉ cắt thư viện của các bộ đọc hiểu, không coi bộ logo là "đã cài thư viện".
    pruned = []
    monkeypatch.setattr(addons, "_prune", lambda a: pruned.append(a.id) or 0)
    monkeypatch.setattr(addons, "_packages_ready", lambda a: not a.modules)
    monkeypatch.setattr(cleanup, "HOME_DIR", tmp_path)
    monkeypatch.setattr(cleanup, "_marker", lambda: tmp_path / "cleaned.txt")
    monkeypatch.setattr(cleanup, "orphan_packages", lambda: [])
    monkeypatch.setattr(cleanup, "_already_done", lambda: False)
    monkeypatch.setattr(cleanup, "_stale_dirs", lambda: [])
    monkeypatch.setattr(cleanup, "drop_unused_onnx_models", lambda: 0)
    monkeypatch.setattr(cleanup, "compact_database", lambda: 0)
    monkeypatch.delenv("RESEARCHBOOK_NO_CLEANUP", raising=False)
    cleanup.run_after_update()
    assert pruned == []
    assert all(x["id"] != ID for x in storage._models()["items"])
