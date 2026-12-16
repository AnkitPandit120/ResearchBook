"""Cài đặt → Bộ cài (services/addons.py): hai bộ đọc hiểu chạy trên máy (Việt–Anh / Đa ngôn ngữ) dùng chung thư viện,
chỉ giữ một; cài nền; gỡ (hẹn gỡ khi thư viện đang được dùng); gợi ý theo tài liệu.

KHÔNG cài / gỡ / xoá thật: thay hàm gọi pip, hàm tải mô hình và thư mục mô hình bằng bản giả.
"""

from __future__ import annotations

import time

import pytest
from test_retrieval import insert_source

from app.db import connect
from app.services import addons

VIEN, MULTI = "local-embed", "local-embed-multi"


def _wait(pred, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture()
def fake(monkeypatch, tmp_path):
    """libs: đã cài thư viện dùng chung chưa; data: add-on nào đã có mô hình; mỗi add-on một thư mục giả."""
    state = {"libs": False, "data": set(), "pip": [], "loaded": False}
    dirs = {a.id: tmp_path / a.id for a in addons.ADDONS}
    monkeypatch.setattr(addons, "_state_dir", lambda: tmp_path)
    monkeypatch.setattr(addons, "_packages_ready", lambda a: state["libs"])
    monkeypatch.setattr(addons, "_data_ready", lambda a: a.id in state["data"])
    monkeypatch.setattr(addons, "_loaded", lambda a: state["loaded"])
    monkeypatch.setattr(addons, "_after_change", lambda a: None)
    monkeypatch.setattr(addons, "_data_dirs", lambda a: [dirs[a.id]])
    monkeypatch.setattr(addons, "_prune", lambda a: 0)

    def pip(args):
        state["pip"].append(args)
        if args[0] == "install":
            state["libs"] = True
        elif args[0] == "uninstall":
            state["libs"] = False

    def fetch(a, report):
        report("Đang tải mô hình (1/2 MB)", 0.5)
        dirs[a.id].mkdir(exist_ok=True)
        state["data"].add(a.id)

    real_rmtree = addons.shutil.rmtree

    def rmtree(path, ignore_errors=False):
        for aid, d in dirs.items():
            if path == d:
                state["data"].discard(aid)
        real_rmtree(path, ignore_errors=True)

    monkeypatch.setattr(addons, "_pip", pip)
    monkeypatch.setattr(addons, "_fetch_data", fetch)
    monkeypatch.setattr(addons.shutil, "rmtree", rmtree)
    monkeypatch.setattr(addons, "_removable", lambda a: [] if any(
        o.id != a.id and o.id in state["data"] for o in addons.ADDONS) else ["onnxruntime"])
    addons._jobs.clear()
    yield state
    addons._jobs.clear()


def _status(client):
    return {a["id"]: a for a in client.get("/api/addons").json()}


def test_two_reading_addons_with_sizes(client, fake):
    st = _status(client)
    assert list(st) == [VIEN, MULTI]
    assert st[VIEN]["download_mb"] < st[MULTI]["download_mb"] and st[VIEN]["disk_mb"] < st[MULTI]["disk_mb"]
    assert not st[VIEN]["installed"] and st[VIEN]["switch_from"] is None and st[VIEN]["busy"] is None


def test_install_then_switch_keeps_only_one(client, fake):
    r = client.post(f"/api/addons/{VIEN}/install")
    assert r.status_code == 202 and r.json()["message"].startswith("Đang cài Bộ đọc hiểu chạy trên máy · Việt–Anh")
    assert _wait(lambda: addons.status(addons.find(VIEN))["installed"])
    assert fake["pip"][0][:2] == ["install", "--no-deps"]
    st = _status(client)
    assert st[MULTI]["switch_from"] == addons.find(VIEN).title  # cài bộ kia = chuyển sang
    # Chuyển sang Đa ngôn ngữ: không cài lại thư viện, mô hình Việt–Anh bị gỡ.
    client.post(f"/api/addons/{MULTI}/install")
    assert _wait(lambda: not addons._jobs.get(MULTI, {}).get("running") and MULTI in fake["data"])
    assert len(fake["pip"]) == 1 and fake["data"] == {MULTI}
    st = _status(client)
    assert st[MULTI]["installed"] and not st[VIEN]["installed"] and st[VIEN]["switch_from"]


def test_uninstall_keeps_shared_libraries_while_other_installed(client, fake):
    fake["libs"] = True
    fake["data"] |= {VIEN}
    # Gỡ bộ duy nhất đang cài -> gỡ cả thư viện.
    assert client.post(f"/api/addons/{VIEN}/uninstall").json()["message"].startswith("Đang gỡ")
    assert _wait(lambda: VIEN not in fake["data"])
    assert ["uninstall", "onnxruntime"] in fake["pip"]


def test_uninstall_is_scheduled_when_libraries_are_loaded(client, fake):
    fake["libs"] = True
    fake["data"] |= {MULTI}
    fake["loaded"] = True
    r = client.post(f"/api/addons/{MULTI}/uninstall").json()
    assert "sẽ gỡ khi ResearchBook khởi động lại" in r["message"] and r["addon"]["pending_removal"]
    client.post(f"/api/addons/{MULTI}/install")  # đổi ý: "Giữ lại"
    assert not _status(client)[MULTI]["pending_removal"]


def test_install_error_is_reported(client, fake, monkeypatch):
    def broken(args):
        raise addons.AddonError("Không cài được thư viện. Kiểm tra kết nối mạng rồi thử lại.")

    monkeypatch.setattr(addons, "_pip", broken)
    client.post(f"/api/addons/{VIEN}/install")
    assert _wait(lambda: addons.status(addons.find(VIEN))["error"])
    st = _status(client)[VIEN]
    assert not st["installed"] and st["error"].startswith("Không cài được thư viện")


def test_hints_follow_the_documents(client, fake):
    """Có tài liệu chữ nước ngoài -> gợi ý bộ Đa ngôn ngữ; chỉ tiếng Việt / Anh mà đang dùng Đa ngôn ngữ -> gợi ý
    bộ Việt–Anh nhẹ hơn."""
    fake["libs"] = True
    fake["data"] |= {MULTI}
    st = _status(client)
    assert st[MULTI]["hint"] and "Việt–Anh là đủ" in st[MULTI]["hint"]
    nid = client.post("/api/notebooks", json={"title": "Truyện Nhật"}).json()["id"]
    conn = connect()
    try:
        insert_source(conn, nid, "Chương 1", "ぼくらの旅は、ここから始まる。夏の終わりに、僕たちは海へ向かった。" * 20)
    finally:
        conn.close()
    try:
        st = _status(client)
        assert st[MULTI]["hint"] is None  # đang dùng đúng bộ
        fake["data"] = {VIEN}
        st = _status(client)
        assert "Nên cài" in st[MULTI]["hint"] and "Truyện Nhật" in st[MULTI]["hint"] and "tiếng Nhật" in st[MULTI]["hint"]
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_unknown_addon(client, fake):
    assert client.post("/api/addons/khong-co/install").status_code == 404


def test_removable_keeps_core_and_dev_libraries():
    """Gỡ bộ đọc hiểu không được kéo theo thư viện lõi / bộ kiểm thử (tính trên môi trường thật, không gỡ gì)."""
    names = addons._removable(addons.find(VIEN))
    for keep in ("fastapi", "pydantic", "httpx", "httpx2", "lxml", "packaging", "pytest"):
        assert keep not in names


def test_model_dirs_from_outside_are_never_deleted():
    """Thư mục mô hình do bên ngoài chỉ định (LOCAL_EMBED_DIR - như khi chạy test) không thuộc add-on nào."""
    assert addons._data_dirs(addons.find(VIEN)) == [] and addons._data_dirs(addons.find(MULTI)) == []
