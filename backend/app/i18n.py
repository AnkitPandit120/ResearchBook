"""Đa ngôn ngữ cho chữ máy chủ gửi lên giao diện (thông báo lỗi, nhãn, mô tả...).

Kiểu gettext: CÂU TIẾNG VIỆT chính là khoá; thiếu bản dịch thì trả nguyên tiếng Việt.

    from ..i18n import tr, N_
    raise HTTPException(404, tr("Không tìm thấy notebook này."))
    tr("Đã xoá {n} nguồn", n=3)          # thay {n}; bản dịch có thể chia số ít / số nhiều theo n / count
    LABELS = {"x": N_("Ảnh")}            # hằng số cấp module: chỉ đánh dấu, dịch lúc trả về bằng tr(LABELS["x"])

Ngôn ngữ của mỗi request lấy từ header X-RB-Lang (giao diện luôn gửi) hoặc tham số ?lang= (link tải
file), do LangMiddleware đặt vào contextvar. Luồng nền (threading.Thread) KHÔNG thừa hưởng contextvar:
dịch lúc đọc (khi trả API) hoặc giữ ngôn ngữ bằng `with use(lang):`.

Chuỗi gửi cho AI (prompt) KHÔNG đi qua đây. Bản dịch: app/locales/<mã>.json.
Kiểm tra thiếu / thừa bản dịch: py -X utf8 scripts/i18n_check.py
"""

from __future__ import annotations

import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import Iterator
from urllib.parse import parse_qs

LANGS = ("vi", "en", "fr", "zh", "es", "de")
DEFAULT = "vi"
HEADER = b"x-rb-lang"

_lang: ContextVar[str] = ContextVar("rb_lang", default=DEFAULT)
_LOCALES = Path(__file__).resolve().parent / "locales"
_VAR = re.compile(r"\{([A-Za-z0-9_]+)\}")


def normalize(value: str | None) -> str:
    """'fr', 'fr-FR', 'FR' -> 'fr'; mã lạ -> tiếng Việt."""
    code = (value or "").strip().lower().replace("_", "-").split("-")[0]
    return code if code in LANGS else DEFAULT


def current() -> str:
    return _lang.get()


@contextmanager
def use(lang: str | None) -> Iterator[None]:
    """Chạy một đoạn code với ngôn ngữ cho trước (vd. trong luồng nền đã ghi nhớ ngôn ngữ của request)."""
    token = _lang.set(normalize(lang))
    try:
        yield
    finally:
        _lang.reset(token)


@lru_cache(maxsize=None)
def _catalog(lang: str) -> dict:
    try:
        data = json.loads((_LOCALES / f"{lang}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _plural(lang: str, n: float) -> str:
    if lang == "fr":
        return "one" if 0 <= n < 2 else "other"
    if lang in ("en", "es", "de"):
        return "one" if n == 1 else "other"
    return "other"  # vi, zh: không chia số nhiều


def _fill(text: str, kw: dict) -> str:
    if not kw:
        return text
    return _VAR.sub(lambda m: str(kw[m[1]]) if m[1] in kw and kw[m[1]] is not None else m[0], text)


def tr(text: str, /, **kw: object) -> str:
    """Dịch câu tiếng Việt sang ngôn ngữ của request hiện tại rồi thay các {biến}."""
    lang = _lang.get()
    out = text
    if lang != DEFAULT:
        entry = _catalog(lang).get(text)
        if isinstance(entry, str) and entry:
            out = entry
        elif isinstance(entry, dict):
            raw = kw.get("n", kw.get("count"))
            try:
                form = _plural(lang, float(raw)) if raw is not None else "other"
            except (TypeError, ValueError):
                form = "other"
            out = entry.get(form) or entry.get("other") or text
    return _fill(out, kw)


def fmt_num(n: int) -> str:
    """Số nguyên có dấu tách hàng nghìn theo ngôn ngữ: 1.234.567 (vi, es, de) / 1,234,567 (en, zh) / 1 234 567 (fr)."""
    return f"{n:,}".replace(",", {"en": ",", "zh": ",", "fr": "\u202f"}.get(_lang.get(), "."))


def N_(text: str) -> str:  # noqa: N802 - tên quen thuộc của gettext
    """Chỉ đánh dấu chuỗi để công cụ kiểm tra thấy; dịch lúc dùng bằng tr()."""
    return text


class LangMiddleware:
    """ASGI thuần (không dùng BaseHTTPMiddleware) để contextvar đi theo cả phản hồi dạng luồng (SSE)."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        lang = None
        for k, v in scope.get("headers", []):
            if k == HEADER:
                lang = v.decode("latin-1")
                break
        if lang is None and scope.get("query_string"):
            values = parse_qs(scope["query_string"].decode("latin-1")).get("lang")
            lang = values[0] if values else None
        token = _lang.set(normalize(lang))
        try:
            await self.app(scope, receive, send)
        finally:
            _lang.reset(token)
