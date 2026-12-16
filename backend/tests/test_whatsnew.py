"""Mục "Có gì mới" (nhật ký phiên bản, đánh dấu đã đọc / xoá) và hướng dẫn lần đầu."""

from __future__ import annotations

import pytest

from app import __version__
from app.changelog import RELEASES
from app.db import connect
from app.services import whatsnew
from app.services.system import version_tuple


@pytest.fixture(autouse=True)
def clean(client):
    def wipe():
        conn = connect()
        with conn:
            conn.execute("DELETE FROM app_settings WHERE key IN (?, ?)", (whatsnew.KEY, whatsnew.ONBOARDING_KEY))
        conn.close()

    wipe()
    yield
    wipe()


def test_changelog_is_well_formed():
    versions = [r["version"] for r in RELEASES]
    assert len(versions) == len(set(versions))
    assert versions == sorted(versions, key=version_tuple, reverse=True)     # mới nhất trước
    assert version_tuple(versions[0]) == version_tuple(__version__)          # bản đang chạy có ghi chú
    assert {"1.7", "1.7.5", "1.8", "1.8.1", "1.8.2", "1.8.5", "1.8.6"} <= set(versions)
    for r in RELEASES:
        assert r["title"] and r["items"] and all(i.strip() and "…" not in i for i in r["items"])


def test_fresh_install_shows_full_log_unread(client):
    body = client.get("/api/whatsnew").json()
    assert [e["version"] for e in body["entries"]] == [r["version"] for r in RELEASES]
    assert body["unread"] == len(RELEASES) and body["auto_open"] and body["hidden"] == 0
    assert body["entries"][0]["current"] and not body["entries"][1]["current"]


def test_mark_read_hide_restore(client):
    body = client.post("/api/whatsnew/read", json={"versions": ["1.8.6", "9.9.9"]}).json()   # bản lạ bị bỏ qua
    assert {e["version"]: e["read"] for e in body["entries"]}["1.8.6"] and body["unread"] == len(RELEASES) - 1
    body = client.post("/api/whatsnew/hide", json={"versions": ["1.7"]}).json()
    assert "1.7" not in [e["version"] for e in body["entries"]] and body["hidden"] == 1
    assert body["unread"] == len(RELEASES) - 2                                  # thông báo đã xoá không tính
    body = client.post("/api/whatsnew/read", json={"versions": None}).json()
    assert body["unread"] == 0 and not body["auto_open"]
    body = client.post("/api/whatsnew/restore").json()
    assert len(body["entries"]) == len(RELEASES) and body["unread"] == 0          # hiện lại, vẫn là đã đọc
    body = client.post("/api/whatsnew/hide", json={}).json()                     # xoá tất cả
    assert body["entries"] == [] and body["hidden"] == len(RELEASES)


def test_auto_open_once_per_version(client):
    assert client.get("/api/whatsnew").json()["auto_open"]
    assert not client.post("/api/whatsnew/opened").json()["auto_open"]
    assert not client.get("/api/whatsnew").json()["auto_open"]
    conn = connect()
    st = whatsnew._state(conn)
    st["opened"] = "1.0"                                                         # vừa cập nhật lên bản mới
    whatsnew._save(conn, st)
    conn.close()
    assert client.get("/api/whatsnew").json()["auto_open"]


def test_future_releases_are_not_shown(monkeypatch, client):
    monkeypatch.setattr(whatsnew, "RELEASES", [{"version": "99.0", "title": "x", "items": ["x"]}, *RELEASES])
    assert "99.0" not in [e["version"] for e in client.get("/api/whatsnew").json()["entries"]]


def test_onboarding_only_without_any_ai_key(client):
    # Môi trường test không có key nào: hiện hướng dẫn cho tới khi xong / bỏ qua.
    assert client.get("/api/onboarding").json() == {"show": True, "done": False}
    assert client.post("/api/onboarding/done").json() == {"show": False, "done": True}
    assert client.get("/api/onboarding").json() == {"show": False, "done": True}
