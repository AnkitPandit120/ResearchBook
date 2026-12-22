"""uv chỉ có mặt khi cần (services/uvtool.py) và gỡ thư viện không cần công cụ cài (addons._remove_dists)."""

from __future__ import annotations

import hashlib
import http.server
import io
import sys
import threading
import zipfile
import tarfile
from pathlib import Path

import pytest

from app.services import addons, uvtool


def _archive(ext: str, exe: str, payload: bytes) -> bytes:
    buf = io.BytesIO()
    if ext == "zip":
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("README.md", "x")
            z.writestr(exe, payload)
    else:
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            info = tarfile.TarInfo(f"uv-dir/{exe}")
            info.size = len(payload)
            t.addfile(info, io.BytesIO(payload))
    return buf.getvalue()


@pytest.fixture()
def server(tmp_path, monkeypatch):
    """Máy chủ tải về cục bộ giả làm trang phát hành của uv."""
    files: dict[str, bytes] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body = files.get(self.path.rsplit("/", 1)[-1])
            self.send_response(200 if body is not None else 404)
            self.end_headers()
            if body is not None:
                self.wfile.write(body)

        def log_message(self, *a):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setenv("RESEARCHBOOK_UV_URL", f"http://127.0.0.1:{httpd.server_address[1]}")
    monkeypatch.delenv("RESEARCHBOOK_UV", raising=False)
    monkeypatch.delenv("RESEARCHBOOK_KEEP_UV", raising=False)
    monkeypatch.setattr(uvtool, "HOME_DIR", tmp_path / "home")
    yield files
    httpd.shutdown()


def _publish(files, payload=b"uv-binary", sha=None):
    name, ext = uvtool._asset()
    data = _archive(ext, uvtool._exe(), payload)
    files[f"{name}.{ext}"] = data
    files[f"{name}.{ext}.sha256"] = f"{sha or hashlib.sha256(data).hexdigest()}  {name}.{ext}\n".encode()


def test_downloads_only_when_needed_then_releases(server, tmp_path):
    _publish(server)
    assert uvtool.find() is None
    path = uvtool.ensure()
    assert path == str(tmp_path / "home" / "bin" / uvtool._exe())
    assert Path(path).read_bytes() == b"uv-binary"
    assert uvtool.find() == path                      # có rồi: không tải lại
    uvtool.release()
    assert not Path(path).exists() and uvtool.find() is None


def test_rejects_tampered_download(server, tmp_path):
    _publish(server, sha="0" * 64)
    with pytest.raises(uvtool.UvError, match="hỏng"):
        uvtool.ensure()
    assert not (tmp_path / "home" / "bin").exists() or not any((tmp_path / "home" / "bin").iterdir())


def test_never_deletes_machine_uv(server, tmp_path, monkeypatch):
    machine = tmp_path / "machine" / uvtool._exe()
    machine.parent.mkdir()
    machine.write_bytes(b"system uv")
    monkeypatch.setenv("RESEARCHBOOK_UV", str(machine))
    assert uvtool.ensure() == str(machine)            # dùng uv của máy, không tải
    uvtool.release()
    assert machine.exists()


def test_not_npm_install_uses_pip(server, monkeypatch):
    monkeypatch.setattr(uvtool, "HOME_DIR", None)
    assert uvtool.ensure() is None


def test_remove_dists_deletes_only_recorded_files(tmp_path, monkeypatch):
    prefix = tmp_path / "venv"
    sp = prefix / "Lib" / "site-packages"
    pkg = sp / "fakepkg_rb"
    (pkg / "sub").mkdir(parents=True)
    (pkg / "__pycache__").mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "sub" / "a.py").write_text("")
    (pkg / "__pycache__" / "x.pyc").write_bytes(b"")
    shared = sp / "shared_ns"
    shared.mkdir()
    (shared / "mine.py").write_text("")
    (shared / "theirs.py").write_text("")             # của thư viện khác: giữ
    outside = tmp_path / "outside.txt"
    outside.write_text("không được xoá", encoding="utf-8")
    info = sp / "fakepkg_rb-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: fakepkg-rb\nVersion: 1.0\n")
    (info / "INSTALLER").write_text("uv")             # không ghi trong RECORD: vẫn bị xoá cùng thư mục .dist-info
    (info / "RECORD").write_text("\n".join([
        "fakepkg_rb/__init__.py,,", "fakepkg_rb/sub/a.py,,", "shared_ns/mine.py,,",
        "fakepkg_rb-1.0.dist-info/METADATA,,", "fakepkg_rb-1.0.dist-info/RECORD,,", "../../../outside.txt,,",
    ]) + "\n")
    monkeypatch.syspath_prepend(str(sp))
    monkeypatch.setattr(sys, "prefix", str(prefix))
    monkeypatch.setattr(addons, "_site_packages", lambda: sp)

    addons._remove_dists(["fakepkg-rb", "khong-co-thu-vien-nay"])

    assert not pkg.exists() and not info.exists()
    assert not (shared / "mine.py").exists() and (shared / "theirs.py").exists()
    assert outside.exists() and sp.is_dir()


def test_uninstall_without_any_installer_removes_files(monkeypatch):
    calls = []
    monkeypatch.setattr(addons, "_installer", lambda download: None)
    monkeypatch.setattr(addons, "_remove_dists", lambda names: calls.append(names))
    addons._pip(["uninstall", "onnxruntime", "tokenizers"])
    assert calls == [["onnxruntime", "tokenizers"]]
    with pytest.raises(addons.AddonError):
        addons._pip(["install", "-r", "x.txt"])
