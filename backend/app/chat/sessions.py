from __future__ import annotations

import sqlite3

from ..db import new_id, now_iso

TITLE_MAX = 80


def session_title(text: str) -> str:
    title = " ".join((text or "").split())
    return title if len(title) <= TITLE_MAX else title[: TITLE_MAX - 1].rstrip() + "…"


def latest_session_id(conn: sqlite3.Connection, notebook_id: str) -> str | None:
    row = conn.execute(
        "SELECT id FROM chat_sessions WHERE notebook_id = ? ORDER BY updated_at DESC, rowid DESC LIMIT 1",
        (notebook_id,),
    ).fetchone()
    return row["id"] if row else None


def session_belongs(conn: sqlite3.Connection, notebook_id: str, session_id: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM chat_sessions WHERE id = ? AND notebook_id = ?", (session_id, notebook_id)
    ).fetchone() is not None


def create_session(conn: sqlite3.Connection, notebook_id: str, title: str | None = None) -> str:
    sid = new_id()
    ts = now_iso()
    with conn:
        conn.execute(
            "INSERT INTO chat_sessions (id, notebook_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (sid, notebook_id, session_title(title) if title and title.strip() else None, ts, ts),
        )
    return sid


def resolve_session(conn: sqlite3.Connection, notebook_id: str, session_id: str | None) -> str | None:
    if session_id:
        return session_id if session_belongs(conn, notebook_id, session_id) else None
    return latest_session_id(conn, notebook_id)
