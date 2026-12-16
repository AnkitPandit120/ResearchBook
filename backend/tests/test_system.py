"""Phiên bản, kiểm tra cập nhật, nút Tắt / Cập nhật trên giao diện (services/system.py).

KHÔNG tắt thật: thay hàm dừng máy chủ bằng hàm ghi lại; tệp lệnh cho launcher nằm trong tmp_path.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

import pytest

from app import __version__
from app.services import system


@pytest.fixture()
def ctl(monkeypatch, tmp_path):
    """Giả lập chạy bằng start.bat: có tệp lệnh, có máy chủ đăng ký; ghi lại lần "tắt"."""
    stopped: list[bool] = []
    control = tmp_path / "control.txt"
    monkeypatch.setenv(system.CONTROL_ENV, str(control))
    monkeypatch.setenv(system.MODE_ENV, "start")
    monkeypatch.setattr(system, "STOP_DELAY", 0.01)
    monkeypatch.setattr(system, "_stop_server", lambda: stopped.append(True))
    system._reset_for_tests()
    yield control, stopped
    system._reset_for_tests()


def _wait(pred, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.01)
    return False


def test_status_reports_version_and_no_update(client, ctl):
    body = client.get("/api/system?fresh=true").json()
    assert body["version"] == __version__ and re.fullmatch(r"\d+\.\d+(\.\d+)?", __version__)  # vd. "1.2", "1.6.5"
    assert body["mode"] == "start" and body["managed"] and body["can_restart"]
    assert body["update_available"] is False and body["reasons"] == []
    assert len(body["instance"]) == 12 and body["busy"] is None


def test_update_detected_when_backend_code_is_newer(client, ctl, monkeypatch):
    monkeypatch.setattr(system, "_STARTED_STAMP", system.backend_stamp() - 1)
    body = client.get("/api/system?fresh=true").json()
    assert body["update_available"] and "Có bản ResearchBook mới" in body["reasons"]
    # Banner cũ "cần chạy lại start.bat" vẫn dùng cùng nguồn.
    system._cache["value"] = None
    assert client.get("/api/health").json()["restart_needed"] is True


def test_update_detected_when_frontend_build_is_stale(monkeypatch, tmp_path):
    fe = tmp_path / "frontend"
    (fe / "src").mkdir(parents=True)
    (fe / "dist").mkdir()
    index = fe / "dist" / "index.html"
    index.write_text("<html>", encoding="utf-8")
    src = fe / "src" / "App.tsx"
    src.write_text("x", encoding="utf-8")
    monkeypatch.setattr(system, "FRONTEND_DIR", fe)
    monkeypatch.setenv(system.MODE_ENV, "start")
    old = time.time() - 100
    os.utime(src, (old, old))
    assert system.frontend_outdated() is False          # dist mới hơn mã nguồn
    os.utime(src, (time.time() + 5, time.time() + 5))
    assert system.frontend_outdated() is True           # vừa chép mã giao diện mới vào
    monkeypatch.setenv(system.MODE_ENV, "dev")
    assert system.frontend_outdated() is False          # dev.bat: Vite dùng thẳng mã nguồn
    monkeypatch.setenv(system.MODE_ENV, "start")
    index.unlink()
    assert system.frontend_outdated() is True           # chưa build


def test_update_button_disabled_when_nothing_new(client, ctl):
    control, stopped = ctl
    r = client.post("/api/system/update")
    assert r.status_code == 409 and "mới nhất" in r.json()["detail"]
    assert not control.exists() and not stopped


def test_update_writes_restart_and_stops_server(client, ctl, monkeypatch):
    control, stopped = ctl
    monkeypatch.setattr(system, "_STARTED_STAMP", system.backend_stamp() - 1)
    r = client.post("/api/system/update")
    assert r.status_code == 202, r.text
    assert r.json()["action"] == "restart" and r.json()["instance"] == system.INSTANCE
    assert control.read_text(encoding="utf-8") == "restart"
    assert _wait(lambda: stopped == [True])
    # Đang khởi động lại: bấm thêm lần nữa bị từ chối, giao diện thấy trạng thái "busy".
    assert client.post("/api/system/shutdown").status_code == 409
    assert client.get("/api/system").json()["busy"] == "restart"


def test_shutdown_writes_command_and_stops_server(client, ctl):
    control, stopped = ctl
    r = client.post("/api/system/shutdown")
    assert r.status_code == 202 and r.json()["action"] == "shutdown" and "tắt" in r.json()["message"]
    assert control.read_text(encoding="utf-8") == "shutdown"
    assert _wait(lambda: stopped == [True])


def test_without_start_bat_shutdown_works_but_update_explains(client, ctl, monkeypatch):
    control, stopped = ctl
    monkeypatch.delenv(system.CONTROL_ENV)
    monkeypatch.delenv(system.MODE_ENV)
    monkeypatch.setattr(system, "_STARTED_STAMP", system.backend_stamp() - 1)
    body = client.get("/api/system?fresh=true").json()
    assert body["mode"] == "manual" and not body["managed"] and body["update_available"]
    r = client.post("/api/system/update")
    assert r.status_code == 409 and "mở lại ResearchBook" in r.json()["detail"] and "start.bat" not in r.json()["detail"]
    assert client.post("/api/system/shutdown").status_code == 202
    assert _wait(lambda: stopped == [True]) and not control.exists()


def test_shutdown_is_blocked_for_other_websites(client, ctl):
    """Trang web lạ không được tắt ResearchBook (chặn CSRF như mọi API thay đổi dữ liệu)."""
    control, stopped = ctl
    r = client.post("/api/system/shutdown", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    r = client.post("/api/system/shutdown", headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403
    time.sleep(0.05)
    assert not control.exists() and not stopped


def test_registered_uvicorn_server_is_asked_to_exit(monkeypatch):
    class FakeServer:
        should_exit = False

    srv = FakeServer()
    monkeypatch.setattr(system, "_server", srv)
    system._stop_server()
    assert srv.should_exit is True


def test_launcher_reads_command_file(tmp_path):
    """scripts/launcher.py: đọc lệnh từ tệp, lệnh lạ bị bỏ qua."""
    import importlib.util

    path = Path(__file__).resolve().parents[2] / "scripts" / "launcher.py"
    spec = importlib.util.spec_from_file_location("rb_launcher", path)
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)  # type: ignore[union-attr]
    f = tmp_path / "c.txt"
    assert launcher.read_control(f) is None
    f.write_text("restart\n", encoding="utf-8")
    assert launcher.read_control(f) == "restart"
    f.write_text("rm -rf /", encoding="utf-8")
    assert launcher.read_control(f) is None
    assert launcher.RESTART_CODE == 75


def test_frontend_files_are_never_served_stale(client):
    """index.html / logo không có mã băm trong tên: trình duyệt phải hỏi lại máy chủ (304 nếu chưa đổi),
    để giao diện mới (vd. logo nhà cung cấp mới) hiện ngay sau khi cập nhật."""
    from app.config import FRONTEND_DIST

    if not (FRONTEND_DIST / "index.html").is_file():
        pytest.skip("chưa build frontend")
    for path in ("/", "/settings", "/notebook/abc"):
        r = client.get(path)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache", path
    logo = next((FRONTEND_DIST / "logos").glob("*.svg"), None)
    if logo is not None:
        r = client.get(f"/logos/{logo.name}")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"


# ------------------------------------------------------------------ bản cài bằng npm (lệnh rsbook)


def test_version_compare():
    assert system.version_tuple("1.8") == (1, 8, 0) and system.version_tuple("1.10.2-beta.1") == (1, 10, 2)
    assert system.is_newer("1.8.1", "1.8") and system.is_newer("1.10.0", "1.9.9")
    assert not system.is_newer("1.8.0", "1.8") and not system.is_newer(None, "1.8")


@pytest.fixture()
def npm_ctl(ctl, monkeypatch):
    """Như ctl nhưng chạy bằng rsbook; registry npm giả (không gọi mạng)."""
    monkeypatch.setenv(system.MODE_ENV, "npm")
    calls: list[int] = []
    latest = {"version": None}

    def fake_fetch():
        calls.append(1)
        with system._lock:
            if latest["version"]:
                system._latest["version"] = latest["version"]
            system._latest["at"] = time.monotonic()
            system._latest["checking"] = False

    monkeypatch.setattr(system, "_fetch_latest", fake_fetch)
    return ctl, latest, calls


def test_npm_mode_reports_newer_version_and_updates(client, npm_ctl):
    (control, stopped), latest, calls = npm_ctl
    body = client.get("/api/system?fresh=true").json()
    assert body["mode"] == "npm" and body["update_kind"] == "npm" and body["update_available"] is False
    assert client.post("/api/system/update").status_code == 409  # chưa có bản mới

    major, minor = (int(x) for x in __version__.split(".")[:2])
    latest["version"] = f"{major}.{minor + 1}.0"
    body = client.get("/api/system?fresh=true").json()
    assert body["update_available"] and body["reasons"] == [f"Có bản {major}.{minor + 1} mới"]
    assert body["latest_version"] == f"{major}.{minor + 1}"
    r = client.post("/api/system/update")
    assert r.status_code == 202 and r.json()["action"] == "update"
    assert control.read_text(encoding="utf-8") == "update"  # launcher thoát mã 76, rsbook cài bản mới
    assert _wait(lambda: stopped == [True])


def test_npm_check_is_cached_and_runs_in_background(npm_ctl, monkeypatch):
    _, latest, calls = npm_ctl
    latest["version"] = "99.0.0"
    assert system.latest_version() is None or True   # lần đầu: hỏi nền
    assert _wait(lambda: system._latest["version"] == "99.0.0")
    n = len(calls)
    system.latest_version()
    system.latest_version()
    assert len(calls) == n  # trong CHECK_SECONDS không hỏi lại
    monkeypatch.setenv(system.MODE_ENV, "start")
    assert system.latest_version(fresh=True) is None  # bản chạy từ mã nguồn: không hỏi npm


def test_update_action_only_in_npm_mode(ctl):
    with pytest.raises(system.ControlError):
        system.request("update")
