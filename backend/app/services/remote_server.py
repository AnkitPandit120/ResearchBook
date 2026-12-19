"""Máy chủ HTTPS thứ hai cho điện thoại (xem services/remote.py), chạy NGAY TRONG vòng sự kiện của máy chủ chính:
bật / tắt / đổi mật khẩu có hiệu lực ngay, không phải khởi động lại; dùng chung app (cùng dữ liệu, cùng kết nối tới
các hãng AI). Khởi động cùng app (lifespan trong main.py) nếu đã bật.

- Cổng tự mở (bind trước rồi mới đưa cho uvicorn): cổng bận thì thử vài cổng kế tiếp và nhớ cổng chọn được; lỗi chỉ
  ghi vào trạng thái, không làm hỏng máy chủ chính.
- Không tin header X-Forwarded-For (proxy_headers=False): địa chỉ máy gửi luôn là địa chỉ thật để kiểm tra mạng nội bộ.
- log_config=None: không cấu hình lại logging (giữ bộ đệm nhật ký của tệp báo lỗi).
"""

from __future__ import annotations

import asyncio
import logging
import os
import socket
from typing import Any

from ..db import connect
from ..i18n import N_
from . import remote

log = logging.getLogger("researchbook.remote")

# Nghe trên mọi địa chỉ để điện thoại trong WiFi tới được (RemoteGate chỉ nhận máy trong mạng nội bộ). Test / thử
# trên máy đặt RESEARCHBOOK_REMOTE_BIND=127.0.0.1 để Windows không hỏi quyền tường lửa.
def bind_host() -> str:
    return os.environ.get("RESEARCHBOOK_REMOTE_BIND", "").strip() or "0.0.0.0"


_server: Any = None
_task: asyncio.Task | None = None
_lock = asyncio.Lock()


class _PortsBusy(Exception):
    """Mọi cổng thử (first..last) đều đang bận."""


def _bind(port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt":
            # Windows: SO_REUSEADDR cho phép chương trình khác "giành" cổng đang nghe - dùng cờ độc quyền thay vào đó.
            sock.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((bind_host(), port))
    except OSError:
        sock.close()
        raise
    return sock


async def start(app: Any) -> None:
    """Mở cổng cho điện thoại nếu đã bật và đã có mật khẩu (gọi lại khi đang chạy: không làm gì)."""
    global _server, _task
    import uvicorn

    from ..remote_gate import RemoteGate

    async with _lock:
        if _task is not None and not _task.done():
            return
        conn = connect()
        try:
            cfg = remote.load(conn)
            ready = cfg["enabled"] and remote.has_password(conn)
        finally:
            conn.close()
        if not ready:
            remote.set_runtime(running=False, port=None, error=None)
            return
        try:
            await asyncio.to_thread(remote.ensure_cert)
            sock, port = None, cfg["port"]
            for candidate in range(cfg["port"], cfg["port"] + remote.PORT_TRIES):
                try:
                    sock, port = _bind(candidate), candidate
                    break
                except OSError:
                    continue
            if sock is None:
                raise _PortsBusy(cfg["port"], cfg["port"] + remote.PORT_TRIES - 1)
            if port != cfg["port"]:
                conn = connect()
                try:
                    remote.set_port(conn, port)
                finally:
                    conn.close()
            cert, key = remote.cert_paths()
            config = uvicorn.Config(RemoteGate(app), lifespan="off", log_config=None, proxy_headers=False,
                                    server_header=False, ssl_certfile=str(cert), ssl_keyfile=str(key),
                                    timeout_graceful_shutdown=3)
            _server = uvicorn.Server(config)
            _task = asyncio.get_running_loop().create_task(_server.serve(sockets=[sock]), name="remote-server")
            _task.add_done_callback(_finished)
            remote.set_runtime(running=True, port=port, error=None)
            log.warning("Điện thoại mở được ResearchBook tại %s",
                        ", ".join(f"https://{ip}:{port}" for ip in remote.lan_addresses()) or f"cổng {port}")
        except Exception as exc:  # noqa: BLE001 - máy chủ chính vẫn chạy bình thường
            log.exception("Không mở được cổng cho điện thoại")
            if isinstance(exc, _PortsBusy):
                remote.set_runtime(running=False, port=None,
                                   error=N_("Chưa mở được cổng cho điện thoại: cổng {first}–{last} đều đang bận"),
                                   error_args={"first": exc.args[0], "last": exc.args[1]})
            else:
                remote.set_runtime(running=False, port=None, error=N_("Chưa mở được cổng cho điện thoại: {error}"),
                                   error_args={"error": str(exc)})


def _finished(task: asyncio.Task) -> None:
    remote.set_runtime(running=False)
    if not task.cancelled() and task.exception() is not None:
        log.error("Máy chủ cho điện thoại dừng do lỗi: %s", task.exception())
        remote.set_runtime(error=N_("Máy chủ cho điện thoại dừng do lỗi. Tắt rồi bật lại trong Cài đặt → Điện thoại."))


async def stop() -> None:
    global _server, _task
    async with _lock:
        if _server is not None:
            _server.should_exit = True
        if _task is not None:
            try:
                await asyncio.wait_for(asyncio.shield(_task), timeout=8)
            except (asyncio.TimeoutError, Exception):  # noqa: BLE001
                _task.cancel()
        _server, _task = None, None
        remote.set_runtime(running=False, port=None)


async def restart(app: Any) -> None:
    await stop()
    await start(app)
