"""Mục "Có gì mới" và hướng dẫn lần đầu (trạng thái lưu trong app_settings).

Có gì mới: mỗi phiên bản trong app/changelog.py (chỉ bản <= bản đang chạy) là một thông báo; người dùng đánh dấu
đã đọc hoặc xoá từng thông báo. Cài mới thì mọi bản đều chưa đọc (thấy đủ nhật ký phiên bản); cập nhật thì bản vừa
lên hiện thêm. Mỗi phiên bản tự mở hộp thoại MỘT lần nếu còn thông báo chưa đọc.

Hướng dẫn lần đầu: hiện khi chưa hãng AI nào dùng được và người dùng chưa xong / chưa bỏ qua hướng dẫn.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from .. import __version__
from ..changelog import RELEASES
from ..i18n import tr
from ..services.ai_config import _get, _set
from .system import version_tuple

KEY = "whatsnew"          # {"read": [...], "hidden": [...], "opened": "1.9"}
ONBOARDING_KEY = "onboarding"


def _state(conn: sqlite3.Connection) -> dict[str, Any]:
    st = _get(conn, KEY, {})
    st = st if isinstance(st, dict) else {}
    return {"read": [v for v in st.get("read") or [] if isinstance(v, str)],
            "hidden": [v for v in st.get("hidden") or [] if isinstance(v, str)],
            "opened": st.get("opened") if isinstance(st.get("opened"), str) else None}


def releases() -> list[dict]:
    """Các bản đã phát hành tới bản đang chạy, mới nhất trước."""
    cur = version_tuple(__version__)
    out = [r for r in RELEASES if version_tuple(r["version"]) <= cur]
    return sorted(out, key=lambda r: version_tuple(r["version"]), reverse=True)


def known(version: str) -> bool:
    return any(r["version"] == version for r in releases())


def status(conn: sqlite3.Connection) -> dict[str, Any]:
    st = _state(conn)
    entries = [{**r, "title": tr(r["title"]), "items": [tr(i) for i in r["items"]],
                "read": r["version"] in st["read"], "current": r["version"] == _short(__version__)}
               for r in releases() if r["version"] not in st["hidden"]]
    unread = sum(1 for e in entries if not e["read"])
    return {"entries": entries, "unread": unread, "hidden": len(releases()) - len(entries),
            "auto_open": unread > 0 and st["opened"] != __version__}


def _short(v: str) -> str:
    return v[:-2] if v.count(".") == 2 and v.endswith(".0") else v


def _save(conn: sqlite3.Connection, st: dict[str, Any]) -> None:
    with conn:
        _set(conn, KEY, st)


def mark_read(conn: sqlite3.Connection, versions: list[str] | None) -> None:
    """versions=None: đánh dấu đã đọc tất cả."""
    st = _state(conn)
    targets = [r["version"] for r in releases()] if versions is None else [v for v in versions if known(v)]
    st["read"] = sorted(set(st["read"]) | set(targets), key=version_tuple)
    _save(conn, st)


def hide(conn: sqlite3.Connection, versions: list[str] | None) -> None:
    """Xoá thông báo (ẩn khỏi danh sách). versions=None: xoá tất cả."""
    st = _state(conn)
    targets = [r["version"] for r in releases()] if versions is None else [v for v in versions if known(v)]
    st["hidden"] = sorted(set(st["hidden"]) | set(targets), key=version_tuple)
    st["read"] = sorted(set(st["read"]) | set(targets), key=version_tuple)
    _save(conn, st)


def restore(conn: sqlite3.Connection) -> None:
    """Hiện lại mọi thông báo đã xoá (giữ trạng thái đã đọc)."""
    st = _state(conn)
    st["hidden"] = []
    _save(conn, st)


def opened(conn: sqlite3.Connection) -> None:
    """Hộp thoại đã tự mở ở phiên bản này: không tự mở lại nữa."""
    st = _state(conn)
    st["opened"] = __version__
    _save(conn, st)


# ------------------------------------------------------------------ hướng dẫn lần đầu


def onboarding_done(conn: sqlite3.Connection) -> bool:
    st = _get(conn, ONBOARDING_KEY, {})
    return isinstance(st, dict) and bool(st.get("done"))


def finish_onboarding(conn: sqlite3.Connection) -> None:
    with conn:
        _set(conn, ONBOARDING_KEY, {"done": True, "version": __version__})

