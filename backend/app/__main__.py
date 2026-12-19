"""Chạy server:  python -m app [--reload]   (trong thư mục backend)

HOST/PORT đọc từ backend/.env.
"""

from __future__ import annotations

import os
import sys

import uvicorn

from .config import BACKEND_DIR, settings
from .services import system


def main() -> None:
    reload = "--reload" in sys.argv[1:]
    if reload:
        os.environ["RESEARCHBOOK_DEV"] = "1"
        uvicorn.run(
            "app.main:app",
            host=settings.host,
            port=settings.port,
            reload=True,
            reload_dirs=[str(BACKEND_DIR / "app")],
            log_level="info",
        )
        return
    # Tự tạo Server để nút "Tắt" / "Cập nhật" trên giao diện tắt êm được (services/system.py).
    server = uvicorn.Server(uvicorn.Config("app.main:app", host=settings.host, port=settings.port, log_level="info"))
    system.register_server(server)
    server.run()


if __name__ == "__main__":
    main()
