"""Mở ResearchBook từ điện thoại trong cùng mạng WiFi (Cài đặt → Điện thoại).

Thiết kế bảo mật (máy tính vẫn dùng http://127.0.0.1 như cũ, không đổi gì):
- Điện thoại vào qua MỘT CỔNG RIÊNG (mặc định 8443) do __main__.py mở thêm khi người dùng bật tính năng và đã đặt mật
  khẩu. Cổng này chỉ có HTTPS: chứng chỉ tự tạo (ECDSA P-256, lưu ở data/remote/) nên mật khẩu và nội dung không đi
  dạng chữ thường trên WiFi. Điện thoại báo "không riêng tư" ở lần đầu vì chứng chỉ không do tổ chức cấp; dấu vân tay
  SHA-256 hiện trong Cài đặt để đối chiếu.
- RemoteGate (app/remote_gate.py) đứng trước app cho riêng cổng này: chỉ nhận máy trong mạng nội bộ (10/8, 172.16/12,
  192.168/16, link-local, IPv6 riêng), Host phải là IP nội bộ / tên máy (chống DNS rebinding), request ghi dữ liệu phải
  có Origin đúng địa chỉ này (chống CSRF), mọi /api cần phiên đăng nhập, và vài việc chỉ làm trên máy tính (API key,
  sao lưu, cập nhật / tắt, Bộ cài, cài đặt điện thoại, tệp báo lỗi).
- Mật khẩu: băm scrypt (n=2^15, muối 16 byte), so bằng compare_digest. Đoán sai: khoá theo IP (5 lần → chờ 30 giây,
  gấp đôi mỗi lần, tối đa 15 phút) và khoá chung (30 lần sai / 10 phút từ mọi IP → khoá 10 phút).
- Phiên: vé ngẫu nhiên 256 bit trong cookie HttpOnly + Secure + SameSite=Strict, hạn 30 ngày; database chỉ giữ mã
  băm SHA-256 của vé. Đổi mật khẩu / tắt tính năng / "Đăng xuất mọi thiết bị" xoá hết phiên.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import ipaddress
import logging
import os
import secrets
import socket
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from ..config import settings
from ..db import new_id, now_iso
from ..i18n import tr
from .ai_config import _get, _set

log = logging.getLogger("researchbook.remote")

KEY = "remote_access"           # app_settings: {"enabled", "port", "salt", "hash", "changed_at"}
COOKIE = "rb_remote"
DEFAULT_PORT = 8443
PORT_TRIES = 10
SESSION_DAYS = 30
IDLE_DAYS = 14
SEEN_EVERY = 300                # giây: cập nhật "lần cuối dùng" của phiên tối đa chừng này một lần
MIN_PASSWORD = 8
MAX_PASSWORD = 128
SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1, "maxmem": 128 * 1024 * 1024, "dklen": 32}
CERT_DAYS = 397
_PRIVATE = [ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "127.0.0.0/8",
    "fc00::/7", "fe80::/10", "::1/128")]


class RemoteError(ValueError):
    """Lỗi hiện cho người dùng (tiếng Việt)."""


# ------------------------------------------------------------------ cấu hình + mật khẩu


def load(conn: sqlite3.Connection) -> dict[str, Any]:
    cfg = _get(conn, KEY, {})
    cfg = cfg if isinstance(cfg, dict) else {}
    port = cfg.get("port")
    return {"enabled": bool(cfg.get("enabled")), "port": port if isinstance(port, int) and 1024 <= port <= 65535
            else DEFAULT_PORT, "salt": cfg.get("salt"), "hash": cfg.get("hash"), "changed_at": cfg.get("changed_at")}


def _save(conn: sqlite3.Connection, cfg: dict[str, Any]) -> None:
    with conn:
        _set(conn, KEY, cfg)


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, **SCRYPT)  # type: ignore[arg-type]


def check_password_rules(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise RemoteError(tr("Mật khẩu cần ít nhất {n} ký tự.", n=MIN_PASSWORD))
    if len(password) > MAX_PASSWORD:
        raise RemoteError(tr("Mật khẩu quá dài."))
    if password.strip() != password or len(set(password)) < 4:
        raise RemoteError(tr("Mật khẩu quá dễ đoán (lặp ký tự hoặc có khoảng trắng ở đầu / cuối)."))


def set_password(conn: sqlite3.Connection, password: str) -> None:
    check_password_rules(password)
    salt = secrets.token_bytes(16)
    cfg = load(conn)
    cfg.update(salt=salt.hex(), hash=_derive(password, salt).hex(), changed_at=now_iso())
    _save(conn, cfg)
    revoke_all(conn)   # đổi mật khẩu: mọi thiết bị đã đăng nhập phải đăng nhập lại


def verify_password(conn: sqlite3.Connection, password: str) -> bool:
    cfg = load(conn)
    if not cfg["salt"] or not cfg["hash"] or not password or len(password) > MAX_PASSWORD:
        return False
    try:
        got = _derive(password, bytes.fromhex(cfg["salt"]))
        return hmac.compare_digest(got, bytes.fromhex(cfg["hash"]))
    except ValueError:
        return False


def has_password(conn: sqlite3.Connection) -> bool:
    cfg = load(conn)
    return bool(cfg["salt"] and cfg["hash"])


def set_enabled(conn: sqlite3.Connection, enabled: bool) -> None:
    cfg = load(conn)
    if enabled and not has_password(conn):
        raise RemoteError(tr("Hãy đặt mật khẩu trước khi bật."))
    cfg["enabled"] = enabled
    _save(conn, cfg)
    if not enabled:
        revoke_all(conn)


def set_port(conn: sqlite3.Connection, port: int) -> None:
    cfg = load(conn)
    cfg["port"] = port
    _save(conn, cfg)


# ------------------------------------------------------------------ chống đoán mật khẩu


class Limiter:
    PER_IP_FREE = 5            # được sai chừng này lần liền
    FIRST_LOCK = 30.0          # giây, gấp đôi mỗi lần sai tiếp
    MAX_LOCK = 900.0
    GLOBAL_WINDOW = 600.0
    GLOBAL_MAX = 30
    GLOBAL_LOCK = 600.0

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ip: dict[str, tuple[int, float]] = {}    # ip -> (số lần sai liền, khoá tới lúc)
        self._recent: list[float] = []
        self._global_until = 0.0

    def wait(self, ip: str, now: float | None = None) -> int:
        """Số giây còn phải chờ trước khi được thử (0 = thử được)."""
        now = time.monotonic() if now is None else now
        with self._lock:
            until = max(self._ip.get(ip, (0, 0.0))[1], self._global_until)
            return max(0, int(until - now + 0.999))

    def failed(self, ip: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        with self._lock:
            count, _ = self._ip.get(ip, (0, 0.0))
            count += 1
            until = now + min(self.MAX_LOCK, self.FIRST_LOCK * 2 ** (count - self.PER_IP_FREE)) \
                if count >= self.PER_IP_FREE else 0.0
            self._ip[ip] = (count, until)
            self._recent = [t for t in self._recent if now - t < self.GLOBAL_WINDOW] + [now]
            if len(self._recent) >= self.GLOBAL_MAX:
                self._global_until = now + self.GLOBAL_LOCK
                log.warning("Quá nhiều lần đăng nhập sai từ điện thoại: tạm khoá đăng nhập %d phút",
                            int(self.GLOBAL_LOCK // 60))

    def succeeded(self, ip: str) -> None:
        with self._lock:
            self._ip.pop(ip, None)


limiter = Limiter()


# ------------------------------------------------------------------ phiên đăng nhập


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def create_session(conn: sqlite3.Connection, user_agent: str | None, ip: str | None) -> str:
    token = secrets.token_urlsafe(32)
    now = dt.datetime.now(dt.timezone.utc)
    with conn:
        conn.execute("DELETE FROM remote_sessions WHERE expires_at < ?", (_iso(now),))
        conn.execute(
            "INSERT INTO remote_sessions (id, token_hash, user_agent, ip, created_at, last_seen, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (new_id(), _token_hash(token), (user_agent or "")[:300], ip, _iso(now), _iso(now),
             _iso(now + dt.timedelta(days=SESSION_DAYS))))
    return token


def session_for(conn: sqlite3.Connection, token: str | None) -> str | None:
    """id phiên nếu vé còn hiệu lực (và cập nhật "lần cuối dùng"), không thì None."""
    if not token or len(token) > 200:
        return None
    row = conn.execute("SELECT id, last_seen, expires_at FROM remote_sessions WHERE token_hash = ?",
                       (_token_hash(token),)).fetchone()
    if row is None:
        return None
    now = dt.datetime.now(dt.timezone.utc)
    if row["expires_at"] < _iso(now):
        with conn:
            conn.execute("DELETE FROM remote_sessions WHERE id = ?", (row["id"],))
        return None
    try:
        seen = dt.datetime.fromisoformat(row["last_seen"].replace("Z", "+00:00"))
    except ValueError:
        seen = now - dt.timedelta(days=1)
    if now - seen > dt.timedelta(days=IDLE_DAYS):
        with conn:
            conn.execute("DELETE FROM remote_sessions WHERE id = ?", (row["id"],))
        return None
    if (now - seen).total_seconds() > SEEN_EVERY:
        with conn:
            conn.execute("UPDATE remote_sessions SET last_seen = ? WHERE id = ?", (_iso(now), row["id"]))
    return row["id"]


def end_session(conn: sqlite3.Connection, token: str | None) -> None:
    if token:
        with conn:
            conn.execute("DELETE FROM remote_sessions WHERE token_hash = ?", (_token_hash(token),))


def list_sessions(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT id, user_agent, ip, created_at, last_seen FROM remote_sessions"
                        " WHERE expires_at >= ? ORDER BY last_seen DESC", (now_iso(),)).fetchall()
    return [{"id": r["id"], "device": describe_device(r["user_agent"]), "ip": r["ip"], "created_at": r["created_at"],
             "last_seen": r["last_seen"]} for r in rows]


def revoke(conn: sqlite3.Connection, session_id: str) -> None:
    with conn:
        conn.execute("DELETE FROM remote_sessions WHERE id = ?", (session_id,))


def revoke_all(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute("DELETE FROM remote_sessions")


def describe_device(ua: str | None) -> str:
    ua = ua or ""
    os_name = next((name for key, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"),
                                           ("Windows", "Windows"), ("Mac OS X", "Mac"), ("Linux", "Linux"))
                    if key in ua), tr("Thiết bị khác"))
    browser = next((name for key, name in (("EdgA", "Edge"), ("Edg/", "Edge"), ("SamsungBrowser", "Samsung Internet"),
                                           ("CriOS", "Chrome"), ("FxiOS", "Firefox"), ("Firefox", "Firefox"),
                                           ("Chrome", "Chrome"), ("Safari", "Safari")) if key in ua), "")
    return f"{os_name} · {browser}" if browser else os_name


# ------------------------------------------------------------------ mạng nội bộ


def is_private(ip: str | None) -> bool:
    try:
        addr = ipaddress.ip_address((ip or "").split("%")[0])
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return any(addr in net for net in _PRIVATE)


def lan_addresses() -> list[str]:
    """Địa chỉ IPv4 nội bộ của máy này (địa chỉ ra mạng chính đứng đầu). Không gửi gói tin nào ra ngoài."""
    found: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))   # UDP connect chỉ chọn đường đi, không gửi dữ liệu
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(str(info[4][0]))
    except OSError:
        pass
    out: list[str] = []
    for ip in found:
        if ip not in out and is_private(ip) and not ip.startswith(("127.", "169.254.")):
            out.append(ip)
    return out


def host_names() -> set[str]:
    name = socket.gethostname().lower()
    return {"localhost", name, f"{name}.local"}


def host_allowed(host: str) -> bool:
    """Host của request (không kèm cổng): IP nội bộ hoặc tên máy này - chặn DNS rebinding (tên miền lạ trỏ về máy)."""
    h = host.strip().lower().strip("[]")
    return is_private(h) or h in host_names()


# ------------------------------------------------------------------ chứng chỉ HTTPS tự tạo


def remote_dir() -> Path:
    d = settings.data_dir / "remote"
    d.mkdir(parents=True, exist_ok=True)
    return d


def cert_paths() -> tuple[Path, Path]:
    d = remote_dir()
    return d / "cert.pem", d / "key.pem"


def _cert_ok(cert_file: Path, addresses: list[str]) -> bool:
    from cryptography import x509

    try:
        cert = x509.load_pem_x509_certificate(cert_file.read_bytes())
    except (OSError, ValueError):
        return False
    if cert.not_valid_after_utc - dt.datetime.now(dt.timezone.utc) < dt.timedelta(days=30):
        return False
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return False
    have = {str(ip) for ip in san.get_values_for_type(x509.IPAddress)}
    return set(addresses) <= have


def ensure_cert(addresses: list[str] | None = None) -> str:
    """Tạo (hoặc tạo lại khi sắp hết hạn / đổi địa chỉ IP) chứng chỉ tự ký. Trả về dấu vân tay SHA-256."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    addresses = lan_addresses() if addresses is None else addresses
    cert_file, key_file = cert_paths()
    if not (cert_file.is_file() and key_file.is_file() and _cert_ok(cert_file, addresses)):
        key = ec.generate_private_key(ec.SECP256R1())
        # i18n-ignore: tên trong chứng chỉ tự ký, tạo một lần và lưu trong tệp
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "ResearchBook trên máy này")])
        now = dt.datetime.now(dt.timezone.utc)
        alt = [x509.DNSName(n) for n in sorted(host_names())]
        alt += [x509.IPAddress(ipaddress.ip_address(ip)) for ip in [*addresses, "127.0.0.1"]]
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - dt.timedelta(minutes=5)).not_valid_after(now + dt.timedelta(days=CERT_DAYS))
                .add_extension(x509.SubjectAlternativeName(alt), critical=False)
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .sign(key, hashes.SHA256()))
        key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                               serialization.NoEncryption()))
        if os.name != "nt":
            key_file.chmod(0o600)
        cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        log.info("Đã tạo chứng chỉ HTTPS cho truy cập từ điện thoại (%s)", ", ".join(addresses) or "không có IP")
    return fingerprint()


def fingerprint() -> str | None:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes

    cert_file, _ = cert_paths()
    try:
        cert = x509.load_pem_x509_certificate(cert_file.read_bytes())
    except (OSError, ValueError):
        return None
    return ":".join(f"{b:02X}" for b in cert.fingerprint(hashes.SHA256()))


# ------------------------------------------------------------------ trạng thái máy chủ cho điện thoại


# error: câu tiếng Việt gốc (đặt lúc khởi động / trong vòng lặp sự kiện, không gắn với request) + error_args;
# dịch ở status() theo ngôn ngữ của người xem.
_runtime: dict[str, Any] = {"running": False, "port": None, "error": None, "error_args": None}


def set_runtime(**kw: Any) -> None:
    if "error" in kw and "error_args" not in kw:
        kw["error_args"] = None
    _runtime.update(kw)


def status(conn: sqlite3.Connection) -> dict[str, Any]:
    cfg = load(conn)
    addresses = lan_addresses()
    port = _runtime["port"] or cfg["port"]
    return {
        "enabled": cfg["enabled"],
        "has_password": has_password(conn),
        "running": bool(_runtime["running"]),
        "port": port,
        "urls": [f"https://{ip}:{port}" for ip in addresses],
        "fingerprint": fingerprint() if _runtime["running"] else None,
        "error": tr(_runtime["error"], **(_runtime["error_args"] or {})) if _runtime["error"] else None,
        "sessions": list_sessions(conn),
        "password_changed_at": cfg["changed_at"],
    }
