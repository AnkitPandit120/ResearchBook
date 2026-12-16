"""Cài đặt → Bộ cài (services/addons.py): trạng thái, cài nền, gỡ (gỡ hẹn khi thư viện đang được dùng).

KHÔNG cài / gỡ thật: thay hàm gọi pip và hàm tải dữ liệu bằng hàm ghi lại.
"""

from __future__ import annotations

import time

import pytest

from app.services import addons


def _wait(pred, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture()
def fake(monkeypatch, tmp_path):
    state = {"pkgs": set(), "data": set(), "pip": [], "loaded": set()}
    monkeypatch.setattr(addons, "_state_dir", lambda: tmp_path)
    monkeypatch.setattr(addons, "_packages_ready", lambda a: a.id in state["pkgs"])
    monkeypatch.setattr(addons, "_data_ready", lambda a: a.id in state["data"])
    monkeypatch.setattr(addons, "_loaded", lambda a: a.id in state["loaded"])
    monkeypatch.setattr(addons, "_after_change", lambda a: None)

    def pip(args):
        state["pip"].append(args)
        if args[0] == "install":
            state["pkgs"].add("local-embed")

    def fetch(a, report):
        report("Đang tải mô hình (1/2 MB)", 0.5)
        state["data"].add(a.id)

    def remove(a):
        state["pkgs"].discard(a.id)
        state["data"].discard(a.id)

    monkeypatch.setattr(addons, "_pip", pip)
    monkeypatch.setattr(addons, "_fetch_data", fetch)
    monkeypatch.setattr(addons, "_remove", remove)
    addons._jobs.clear()
    yield state
    addons._jobs.clear()


def test_list_shows_sizes_and_state(client, fake):
    items = client.get("/api/addons").json()
    assert [a["id"] for a in items] == ["local-embed"]
    emb = items[0]
    assert emb["installed"] is False and emb["download_mb"] > 100 and emb["disk_mb"] > emb["download_mb"]
    assert emb["busy"] is None and emb["error"] is None


def test_install_runs_in_background_then_marks_installed(client, fake):
    r = client.post("/api/addons/local-embed/install")
    assert r.status_code == 202 and r.json()["message"] == "Đang cài Bộ đọc hiểu chạy trên máy."
    assert _wait(lambda: addons.status(addons.find("local-embed"))["installed"])
    st = client.get("/api/addons").json()[0]
    assert st["installed"] and st["busy"] is None and st["error"] is None
    assert fake["pip"][0][0] == "install" and fake["pip"][0][-1].endswith("requirements-embed.txt")


def test_install_error_is_reported(client, fake, monkeypatch):
    def broken(args):
        raise addons.AddonError("Không cài được thư viện. Kiểm tra kết nối mạng rồi thử lại.")

    monkeypatch.setattr(addons, "_pip", broken)
    client.post("/api/addons/local-embed/install")
    assert _wait(lambda: addons.status(addons.find("local-embed"))["error"])
    st = client.get("/api/addons").json()[0]
    assert not st["installed"] and st["error"].startswith("Không cài được thư viện")


def test_uninstall_now_or_after_restart(client, fake):
    fake["pkgs"].add("local-embed")
    fake["data"].add("local-embed")
    # Thư viện đang được máy chủ dùng: hẹn gỡ ở lần khởi động sau.
    fake["loaded"].add("local-embed")
    r = client.post("/api/addons/local-embed/uninstall").json()
    assert "sẽ gỡ khi ResearchBook khởi động lại" in r["message"] and r["addon"]["pending_removal"]
    # Đổi ý: bấm "Giữ lại" -> bỏ hẹn.
    client.post("/api/addons/local-embed/install")
    assert not client.get("/api/addons").json()[0]["pending_removal"]
    # Hẹn lại, rồi khởi động lại (thư viện chưa được nạp) -> gỡ.
    client.post("/api/addons/local-embed/uninstall")
    fake["loaded"].clear()
    addons.process_pending()
    st = client.get("/api/addons").json()[0]
    assert not st["installed"] and not st["pending_removal"]
    # Không bị dùng: gỡ ngay (chạy nền).
    fake["pkgs"].add("local-embed")
    fake["data"].add("local-embed")
    assert client.post("/api/addons/local-embed/uninstall").json()["message"] == "Đang gỡ Bộ đọc hiểu chạy trên máy."
    assert _wait(lambda: not addons.status(addons.find("local-embed"))["installed"])


def test_unknown_addon(client, fake):
    assert client.post("/api/addons/khong-co/install").status_code == 404


def test_removable_keeps_core_and_dev_libraries():
    """Gỡ bộ đọc hiểu không được kéo theo thư viện lõi / bộ kiểm thử (tính trên môi trường thật, không gỡ gì)."""
    names = addons._removable(addons.find("local-embed"))
    for keep in ("fastapi", "pydantic", "httpx", "httpx2", "lxml", "packaging", "pytest"):
        assert keep not in names
    if addons._packages_ready(addons.find("local-embed")):
        assert "onnxruntime" in names and "tokenizers" in names
