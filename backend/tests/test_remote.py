"""Mở từ điện thoại (services/remote.py, app/remote_gate.py): mọi lớp bảo vệ của cổng cho điện thoại."""

from __future__ import annotations

import asyncio
import socket
import time

import httpx
import pytest

from app.db import connect
from app.main import app
from app.remote_gate import RemoteGate
from app.services import remote

PHONE = ("192.168.1.20", 51000)
BASE = "https://192.168.1.5:8443"
ORIGIN = {"Origin": BASE}
PASSWORD = "trà-đá-vỉa-hè-2026"


@pytest.fixture()
def phone_setup(client):
    """Đã đặt mật khẩu (chưa mở cổng thật); bộ chống đoán mật khẩu sạch."""
    conn = connect()
    remote.set_password(conn, PASSWORD)
    conn.close()
    remote.limiter = remote.Limiter()
    yield
    conn = connect()
    with conn:
        conn.execute("DELETE FROM app_settings WHERE key = ?", (remote.KEY,))
    remote.revoke_all(conn)
    conn.close()
    remote.limiter = remote.Limiter()


def run(scenario, client_addr=PHONE):
    async def go():
        transport = httpx.ASGITransport(app=RemoteGate(app), client=client_addr)
        async with httpx.AsyncClient(transport=transport, base_url=BASE) as c:
            return await scenario(c)
    return asyncio.run(go())


async def login(c, password=PASSWORD, headers=ORIGIN):
    return await c.post("/api/remote/login", json={"password": password}, headers=headers)


def test_only_local_network_and_own_host(phone_setup):
    async def s(c):
        return (await c.get("/api/remote/session")).status_code
    assert run(s, client_addr=("8.8.8.8", 4000)) == 403                       # máy ngoài Internet
    assert run(s, client_addr=("100.64.0.5", 4000)) == 403                    # không phải mạng nội bộ
    assert run(s, client_addr=("fd12::5", 4000)) == 200                       # IPv6 nội bộ

    async def rebinding(c):
        return (await c.get("/api/remote/session", headers={"Host": "attacker.example:8443"})).status_code
    assert run(rebinding) == 421

    async def docs(c):
        return [(await c.get(p)).status_code for p in ("/docs", "/openapi.json", "/redoc")]
    assert run(docs) == [404, 404, 404]


def test_login_flow_and_cookie_flags(phone_setup):
    async def s(c):
        before = await c.get("/api/notebooks")
        state = (await c.get("/api/remote/session")).json()
        wrong = await login(c, "sai-mat-khau-roi")
        no_origin = await login(c, headers={})
        ok = await login(c)
        after = await c.get("/api/notebooks")
        state2 = (await c.get("/api/remote/session")).json()
        return before, state, wrong, no_origin, ok, after, state2
    before, state, wrong, no_origin, ok, after, state2 = run(s)
    assert before.status_code == 401 and before.json()["code"] == "remote_login"
    assert before.headers["cache-control"] == "no-store"
    assert state == {"remote": True, "authenticated": False, "festive_logos": False}
    assert wrong.status_code == 401 and no_origin.status_code == 403
    assert ok.status_code == 200
    cookie = ok.headers["set-cookie"].lower()
    assert f"{remote.COOKIE}=" in cookie and "httponly" in cookie and "secure" in cookie and "samesite=strict" in cookie
    assert after.status_code == 200 and state2 == {"remote": True, "authenticated": True, "festive_logos": False}
    conn = connect()
    stored = conn.execute("SELECT token_hash, user_agent, ip FROM remote_sessions").fetchall()
    conn.close()
    token = ok.cookies[remote.COOKIE]
    assert len(stored) == 1 and stored[0]["ip"] == PHONE[0] and token not in stored[0]["token_hash"]   # chỉ lưu mã băm


def test_csrf_blocked_even_when_logged_in(phone_setup, client):
    async def s(c):
        await login(c)
        evil = await c.post("/api/notebooks", json={"title": "x"}, headers={"Origin": "https://evil.example"})
        cross = await c.post("/api/notebooks", json={"title": "x"}, headers={**ORIGIN, "Sec-Fetch-Site": "cross-site"})
        http_origin = await c.post("/api/notebooks", json={"title": "x"}, headers={"Origin": "http://192.168.1.5:8443"})
        good = await c.post("/api/notebooks", json={"title": "Từ điện thoại"}, headers=ORIGIN)
        return evil.status_code, cross.status_code, http_origin.status_code, good
    evil, cross, http_origin, good = run(s)
    assert (evil, cross, http_origin) == (403, 403, 403)
    assert good.status_code == 201
    client.delete(f"/api/notebooks/{good.json()['id']}")


def test_host_only_actions_are_blocked_from_phone(phone_setup):
    async def s(c):
        await login(c)
        return {
            "keys": (await c.put("/api/settings/ai/xai/key", json={"key": "xai-abcdefabcdef"}, headers=ORIGIN)).status_code,
            "read_settings": (await c.get("/api/settings/ai")).status_code,
            "backups": (await c.get("/api/backups")).status_code,
            "shutdown": (await c.post("/api/system/shutdown", headers=ORIGIN)).status_code,
            "system": (await c.get("/api/system")).status_code,
            "report": (await c.get("/api/system/report")).status_code,
            "remote_cfg": (await c.get("/api/remote")).status_code,
            "remote_put": (await c.put("/api/remote", json={"enabled": False}, headers=ORIGIN)).status_code,
            "addon": (await c.post("/api/addons/local-embed/install", headers=ORIGIN)).status_code,
            "budget": (await c.put("/api/budget", json={}, headers=ORIGIN)).status_code,
        }
    r = run(s)
    assert r == {"keys": 403, "read_settings": 200, "backups": 403, "shutdown": 403, "system": 200, "report": 403,
                 "remote_cfg": 403, "remote_put": 403, "addon": 403, "budget": 403}


def test_password_guessing_is_throttled(phone_setup):
    async def s(c):
        codes = [(await login(c, f"doan-sai-{i}")).status_code for i in range(6)]
        locked = await login(c)                                   # đúng mật khẩu nhưng đang bị khoá
        return codes, locked
    codes, locked = run(s)
    assert codes[:5] == [401] * 5 and codes[5] == 429
    assert locked.status_code == 429 and int(locked.headers["retry-after"]) > 0

    async def other(c):
        return (await login(c)).status_code
    assert run(other, client_addr=("192.168.1.21", 5000)) == 200   # máy khác không bị khoá theo


def test_limiter_backoff_and_global_lock():
    lim = remote.Limiter()
    for _ in range(4):
        lim.failed("a", now=0)
    assert lim.wait("a", now=0) == 0
    lim.failed("a", now=0)
    assert lim.wait("a", now=0) == 30 and lim.wait("a", now=31) == 0
    lim.failed("a", now=31)
    assert lim.wait("a", now=31) == 60                            # gấp đôi
    lim.succeeded("a")
    assert lim.wait("a", now=31) == 0
    for i in range(remote.Limiter.GLOBAL_MAX):
        lim.failed(f"ip{i}", now=100)
    assert lim.wait("ai-cung-vay", now=100) == int(remote.Limiter.GLOBAL_LOCK)


def test_password_change_disable_and_expiry_end_sessions(phone_setup):
    async def logged(c):
        r = await login(c)
        return r.cookies[remote.COOKIE]
    token = run(logged)

    async def with_cookie(c):
        c.cookies.set(remote.COOKIE, token)
        return (await c.get("/api/notebooks")).status_code
    assert run(with_cookie) == 200
    conn = connect()
    remote.set_password(conn, "mat-khau-moi-2027")
    conn.close()
    assert run(with_cookie) == 401                                # đổi mật khẩu: đăng nhập lại

    conn = connect()
    remote.set_password(conn, PASSWORD)
    conn.close()
    token = run(logged)
    conn = connect()
    with conn:
        conn.execute("UPDATE remote_sessions SET expires_at = ?", ("2000-01-01T00:00:00.000Z",))
    conn.close()
    assert run(with_cookie) == 401                                # hết hạn

    token = run(logged)
    conn = connect()
    remote.set_enabled(conn, False)
    conn.close()
    assert run(with_cookie) == 401                                # tắt tính năng


def test_password_rules(client):
    conn = connect()
    try:
        for bad in ("ngan", "aaaaaaaaaaaa", " co-khoang-trang"):
            with pytest.raises(remote.RemoteError):
                remote.set_password(conn, bad)
        with pytest.raises(remote.RemoteError, match="mật khẩu"):
            remote.set_enabled(conn, True)
    finally:
        conn.close()


def test_network_helpers():
    assert remote.is_private("192.168.0.9") and remote.is_private("10.1.2.3") and remote.is_private("::ffff:172.16.0.1")
    assert not remote.is_private("8.8.8.8") and not remote.is_private("testclient") and not remote.is_private("")
    assert remote.host_allowed("192.168.1.5") and remote.host_allowed(socket.gethostname()) and remote.host_allowed("[::1]")
    assert not remote.host_allowed("evil.example") and not remote.host_allowed("8.8.8.8")
    assert remote.describe_device("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/605") == "iPhone · Safari"
    assert remote.describe_device("Mozilla/5.0 (Linux; Android 15) Chrome/131.0 Mobile") == "Android · Chrome"


def test_self_signed_certificate(tmp_path, monkeypatch):
    from cryptography import x509

    monkeypatch.setattr(remote, "remote_dir", lambda: tmp_path)
    fp = remote.ensure_cert(["192.168.1.5"])
    assert fp and len(fp.split(":")) == 32
    assert remote.ensure_cert(["192.168.1.5"]) == fp                # còn dùng được: giữ nguyên
    cert = x509.load_pem_x509_certificate((tmp_path / "cert.pem").read_bytes())
    ips = {str(i) for i in cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
           .get_values_for_type(x509.IPAddress)}
    assert "192.168.1.5" in ips
    assert remote.ensure_cert(["192.168.7.7"]) != fp                # đổi IP: tạo lại


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_enable_opens_real_https_port(client, tmp_path, monkeypatch):
    """Bật trên máy tính: cổng HTTPS mở ngay (không khởi động lại), đăng nhập qua TLS thật, tắt là đóng cổng."""
    monkeypatch.setattr(remote, "remote_dir", lambda: tmp_path)
    port = _free_port()
    conn = connect()
    remote.set_port(conn, port)
    conn.close()
    try:
        r = client.put("/api/remote", json={"password": "ngan"})
        assert r.status_code == 400
        st = client.put("/api/remote", json={"password": PASSWORD, "enabled": True}).json()
        assert st["running"] and st["port"] == port and st["fingerprint"] and st["has_password"]
        with httpx.Client(verify=False, base_url=f"https://127.0.0.1:{port}") as phone:
            assert phone.get("/api/notebooks").status_code == 401
            ok = phone.post("/api/remote/login", json={"password": PASSWORD},
                            headers={"Origin": f"https://127.0.0.1:{port}"})
            assert ok.status_code == 200 and phone.get("/api/notebooks").status_code == 200
        with pytest.raises(httpx.HTTPError):                       # cổng điện thoại không nói HTTP thường
            httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=3)
        assert len(client.get("/api/remote").json()["sessions"]) == 1
        st = client.put("/api/remote", json={"enabled": False}).json()
        assert not st["running"] and st["sessions"] == []
        time.sleep(0.2)
        with pytest.raises(httpx.HTTPError):
            httpx.get(f"https://127.0.0.1:{port}/api/health", verify=False, timeout=2)
    finally:
        client.put("/api/remote", json={"enabled": False})
        conn = connect()
        with conn:
            conn.execute("DELETE FROM app_settings WHERE key = ?", (remote.KEY,))
        conn.close()


def test_local_session_endpoint(client):
    assert client.get("/api/remote/session").json() == {"remote": False, "authenticated": True, "festive_logos": False}
    assert client.post("/api/remote/login", json={"password": "x"}).status_code == 400



def test_logout_on_phone_ends_session_immediately(phone_setup, client):
    async def s(c):
        await login(c)
        listed = len(client.get("/api/remote").json()["sessions"])
        out = await c.post("/api/remote/logout", headers=ORIGIN)
        after = await c.get("/api/notebooks")
        state = (await c.get("/api/remote/session")).json()
        return listed, out, after.status_code, state
    listed, out, after, state = run(s)
    assert listed == 1 and out.status_code == 200
    assert "max-age=0" in out.headers["set-cookie"].lower() or "expires=" in out.headers["set-cookie"].lower()
    assert after == 401 and state == {"remote": True, "authenticated": False, "festive_logos": False}
    assert client.get("/api/remote").json()["sessions"] == []          # máy tính thấy ngay: không còn thiết bị


def test_foreign_cookies_on_same_host_do_not_break_login(phone_setup):
    """Web khác chạy cùng máy (mọi cổng cùng IP dùng chung cookie) có thể đặt cookie sai chuẩn."""
    async def s(c):
        token = (await login(c)).cookies[remote.COOKIE]
        c.cookies.clear()
        weird = f'other={{"a": "b c"}}; x:y=1; {remote.COOKIE}={token}; theme=dark'
        return (await c.get("/api/notebooks", headers={"Cookie": weird})).status_code
    assert run(s) == 200
