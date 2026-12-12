"""Kiểm tra GitHub Copilot: token, quyền, danh sách model, gửi thử một câu (tốn rất ít AI credits).

Cách dùng (trong thư mục ResearchBook, KHÔNG cần chạy start.bat trước):
    backend\\.venv\\Scripts\\python scripts\\copilot_check.py

Không bao giờ in token ra màn hình.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

import logging  # noqa: E402

logging.disable(logging.CRITICAL)  # giấu log nội bộ của SDK, chỉ in kết quả

from app.config import settings  # noqa: E402,F401  (nạp backend/.env)

OK, BAD = "[OK]  ", "[LỖI]"


async def main() -> int:
    token = (os.environ.get("GITHUB_TOKEN") or "").strip()
    if not token:
        print(BAD, "GITHUB_TOKEN trong backend/.env đang trống.")
        return 1
    if not token.startswith("github_pat_"):
        print(BAD, "Token không phải loại fine-grained (phải bắt đầu bằng github_pat_). Token classic không dùng được.")
        return 1
    print(OK, "Có token fine-grained.")

    from app.providers.copilot import CopilotProvider, sdk_installed

    if not sdk_installed():
        print(BAD, "Chưa cài GitHub Copilot SDK. Chạy start.bat (khi đã điền GITHUB_TOKEN) để tự cài.")
        return 1

    p = CopilotProvider(token, timeout=90)
    try:
        try:
            client = await p._get_client()
        except Exception as exc:  # noqa: BLE001
            err = p._start_error(exc, "auto")
            print(BAD, err.message)
            return 1
        auth = await client.get_auth_status()
        if not getattr(auth, "isAuthenticated", False):
            print(BAD, "GitHub không nhận token (sai, hết hạn hoặc đã bị thu hồi).")
            return 1
        print(OK, f"Đăng nhập GitHub được (tài khoản {getattr(auth, 'login', '?')}).")

        try:
            models = await client.list_models()
        except Exception as exc:  # noqa: BLE001
            err = p._start_error(exc, "auto")
            print(BAD, err.message)
            return 1
        usable = [m for m in models if getattr(getattr(m, "policy", None), "state", "enabled") != "disabled"]
        if usable:
            print(OK, f"Có quyền Copilot. Model chọn được: {', '.join(m.id for m in usable)}")
        else:
            # Gói Copilot Free / Student: GitHub không liệt kê model nào, chỉ dùng chế độ "auto".
            print(OK, 'Có quyền Copilot. Gói của bạn chỉ dùng chế độ "auto" (Copilot tự chọn model).')

        from app.providers.base import ChatMessage
        from app.providers.model_info import ModelInfo

        model = ModelInfo(id="copilot:auto", provider="copilot", model="auto", label="auto")
        text: list[str] = []
        async for ev in p.stream_chat([ChatMessage("user", "Trả lời đúng một câu ngắn: xin chào.")],
                                      "Bạn là trợ lý ngắn gọn.", model):
            if ev.type == "token":
                text.append(ev.text)
            elif ev.type == "error":
                print(BAD, ev.error.message)
                return 1
            elif ev.type == "usage" and ev.usage:
                u = ev.usage
                credits = f", {u.credits:.3f} AI credits" if u.credits is not None else ""
                print(OK, f"Gửi thử thành công: \"{''.join(text).strip()[:80]}\" "
                          f"({u.input_tokens} token vào, {u.output_tokens} ra{credits}).")
        print("\nGitHub Copilot sẵn sàng. Chọn \"GitHub Copilot (Auto)\" trong ô chat của ResearchBook.")
        return 0
    finally:
        await p.aclose()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
