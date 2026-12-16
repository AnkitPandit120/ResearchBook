"""Sao lưu / khôi phục.

1) Sao lưu toàn bộ (một nút bấm): file .zip gồm bản chụp database (dùng API backup của SQLite
   nên an toàn kể cả khi app đang chạy) + thư mục uploads. Lưu vào data/backups và cho tải về.
   Khôi phục toàn bộ: tắt app, giải nén đè vào thư mục data (hướng dẫn trong README) - không
   làm trong app để tránh ghi đè dữ liệu đang mở.
2) Xuất một notebook (.zip): notebook.json (nguồn, nội dung, đoạn, chat, ghi chú) + file gốc.
   Nhập notebook: tạo notebook MỚI với id mới (không ghi đè gì), đoạn được đánh chỉ mục lại.

An toàn khi nhập: chỉ đọc đúng các tên file mong đợi trong zip, giới hạn kích thước giải nén,
tên file đích do app tạo (không dùng đường dẫn trong zip) -> không bị path traversal / zip bomb.
"""

from __future__ import annotations

import json
import sqlite3
import time
import zipfile
from pathlib import Path
from typing import Any

from ..config import settings
from ..chat.styles import clip_words
from ..db import connect, new_id, now_iso
from .vi_text import chunk_search_text

FORMAT = "researchbook-notebook"
FORMAT_VERSION = 1
MAX_IMPORT_JSON = 500 * 1024 * 1024     # notebook.json giải nén tối đa 500 MB
MAX_IMPORT_FILE = 200 * 1024 * 1024     # mỗi file gốc giải nén tối đa 200 MB
KEEP_BACKUPS = 10


class BackupError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def backups_dir() -> Path:
    d = settings.data_dir / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ sao lưu toàn bộ


def create_full_backup() -> Path:
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    out = backups_dir() / f"researchbook-backup-{stamp}.zip"
    tmp_db = backups_dir() / f".snapshot-{stamp}.db"
    src = connect()
    try:
        dst = sqlite3.connect(tmp_db)
        try:
            src.backup(dst)  # bản chụp nhất quán, kể cả khi đang có ghi
        finally:
            dst.close()
    finally:
        src.close()
    try:
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            z.write(tmp_db, "researchbook.db")
            uploads = settings.uploads_dir
            if uploads.is_dir():
                for f in uploads.rglob("*"):
                    if f.is_file():
                        z.write(f, f"uploads/{f.relative_to(uploads).as_posix()}")
            z.writestr("README.txt", (
                "Ban sao luu ResearchBook.\n"
                "Khoi phuc: tat ResearchBook, doi ten thu muc data cu (de phong), giai nen file nay "
                "vao thu muc data (researchbook.db va uploads/), roi chay lai start.bat.\n"
            ))
    finally:
        tmp_db.unlink(missing_ok=True)
    _prune()
    return out


def _prune() -> None:
    files = sorted(backups_dir().glob("researchbook-backup-*.zip"), key=lambda p: p.stat().st_mtime)
    for f in files[:-KEEP_BACKUPS]:
        f.unlink(missing_ok=True)


def list_backups() -> list[dict[str, Any]]:
    out = []
    for f in sorted(backups_dir().glob("researchbook-backup-*.zip"), key=lambda p: -p.stat().st_mtime):
        st = f.stat()
        out.append({"name": f.name, "size_bytes": st.st_size,
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime))})
    return out


def backup_path(name: str) -> Path | None:
    """Đường dẫn bản sao lưu theo tên - chỉ nhận đúng mẫu tên do app tạo (chống path traversal)."""
    import re

    if not re.fullmatch(r"researchbook-backup-\d{4}-\d{2}-\d{2}_\d{6}\.zip", name):
        return None
    p = backups_dir() / name
    return p if p.is_file() else None


# ------------------------------------------------------------------ xuất / nhập notebook


def _rows(conn, sql: str, params) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def export_notebook(conn: sqlite3.Connection, notebook_id: str, dest: Path) -> Path:
    nb = conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    if nb is None:
        raise BackupError("Không tìm thấy notebook")
    sources = _rows(conn, "SELECT * FROM sources WHERE notebook_id = ? ORDER BY created_at, rowid", (notebook_id,))
    ids = [s["id"] for s in sources]
    contents, chunks = [], []
    for sid in ids:
        contents += _rows(conn, "SELECT * FROM source_contents WHERE source_id = ?", (sid,))
        chunks += _rows(conn, "SELECT source_id, position, content, page, page_end, heading, char_start,"
                              " char_end, token_estimate FROM chunks WHERE source_id = ? ORDER BY position", (sid,))
    data = {
        "format": FORMAT, "version": FORMAT_VERSION, "exported_at": now_iso(),
        # Không xuất mã băm mật khẩu: file .zip là bản sao KHÔNG mã hoá, mật khẩu chỉ khoá giao diện trên máy này.
        "notebook": {k: v for k, v in dict(nb).items() if k != "password_hash"}, "sources": sources, "source_contents": contents, "chunks": chunks,
        "messages": _rows(conn, "SELECT * FROM messages WHERE notebook_id = ? ORDER BY created_at, rowid",
                          (notebook_id,)),
        "notes": _rows(conn, "SELECT * FROM notes WHERE notebook_id = ? ORDER BY created_at", (notebook_id,)),
    }
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("notebook.json", json.dumps(data, ensure_ascii=False))
        for s in sources:
            if s.get("file_path"):
                f = settings.uploads_dir / s["file_path"]
                if f.is_file():
                    z.write(f, f"files/{s['id']}{f.suffix}")
    return dest


def _read_member(z: zipfile.ZipFile, name: str, limit: int) -> bytes:
    info = z.getinfo(name)
    if info.file_size > limit:
        raise BackupError("File sao lưu quá lớn hoặc không hợp lệ.")
    with z.open(info) as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise BackupError("File sao lưu quá lớn hoặc không hợp lệ.")
    return data


def import_notebook(path: Path) -> str:
    """Nhập notebook từ file .zip đã xuất. Trả về id notebook mới."""
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise BackupError("File không phải bản xuất notebook của ResearchBook (.zip).") from exc
    with z:
        names = set(z.namelist())
        if "notebook.json" not in names:
            raise BackupError("File .zip không có notebook.json - không phải bản xuất của ResearchBook.")
        try:
            data = json.loads(_read_member(z, "notebook.json", MAX_IMPORT_JSON).decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise BackupError("notebook.json bị hỏng.") from exc
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise BackupError("File không đúng định dạng xuất notebook của ResearchBook.")
        if int(data.get("version") or 0) > FORMAT_VERSION:
            raise BackupError("File được xuất từ phiên bản ResearchBook mới hơn. Hãy cập nhật ResearchBook.")
        return _import_data(z, names, data)


def _import_data(z: zipfile.ZipFile, names: set[str], data: dict) -> str:
    nb = data.get("notebook") or {}
    new_nb = new_id()
    ts = now_iso()
    src_map: dict[str, str] = {}
    msg_map: dict[str, str] = {}
    written: list[Path] = []
    allowed_types = {"pdf", "docx", "txt", "md", "text", "url", "pptx", "xlsx", "image"}
    conn = connect()
    try:
        with conn:
            style = nb.get("chat_style") if nb.get("chat_style") in ("default", "learning", "custom") else "default"
            length = nb.get("chat_length") if nb.get("chat_length") in ("short", "default", "long") else "default"
            custom = nb.get("chat_custom_prompt")
            custom = clip_words(str(custom)) if custom else None
            if style == "custom" and not custom:
                style = "default"
            conn.execute(
                "INSERT INTO notebooks (id, title, emoji, description, title_locked, created_at, updated_at,"
                " chat_model, chat_reasoning, studio_model, studio_reasoning, chat_style, chat_length,"
                " chat_custom_prompt, embedding) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (new_nb, str(nb.get("title") or "Notebook đã nhập")[:200] + " (đã nhập)", nb.get("emoji"),
                 str(nb.get("description") or "").strip()[:2000] or None,
                 ts, ts, nb.get("chat_model"), nb.get("chat_reasoning"), nb.get("studio_model"),
                 nb.get("studio_reasoning"), style, length, custom, _embedding_choice(nb.get("embedding"))),
            )
            for s in data.get("sources") or []:
                if s.get("type") not in allowed_types:
                    continue
                sid = new_id()
                src_map[str(s.get("id"))] = sid
                rel = None
                old = str(s.get("id"))
                member = next((n for n in names if n.startswith(f"files/{old}.") and "/" not in n[6:]), None)
                if member:
                    suffix = Path(member).suffix.lower()[:10]
                    rel = f"{new_nb}/{sid}{suffix}"
                    dest = settings.uploads_dir / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(_read_member(z, member, MAX_IMPORT_FILE))
                    written.append(dest)
                status = s.get("status") if s.get("status") in ("ready", "error") else "error"
                conn.execute(
                    "INSERT INTO sources (id, notebook_id, type, title, status, enabled, error, original_name,"
                    " url, file_path, size_bytes, page_count, char_count, token_estimate, ocr_model,"
                    " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (sid, new_nb, s["type"], str(s.get("title") or "Nguồn")[:200], status,
                     1 if s.get("enabled", 1) else 0, s.get("error"), s.get("original_name"), s.get("url"), rel,
                     s.get("size_bytes"), s.get("page_count"), s.get("char_count"), s.get("token_estimate"),
                     s.get("ocr_model"), s.get("created_at") or ts, ts),
                )
            for c in data.get("source_contents") or []:
                sid = src_map.get(str(c.get("source_id")))
                if sid and isinstance(c.get("text"), str):
                    conn.execute("INSERT INTO source_contents (source_id, text, page_map, page_labels)"
                                 " VALUES (?, ?, ?, ?)", (sid, c["text"], c.get("page_map"), c.get("page_labels")))
            for ch in data.get("chunks") or []:
                sid = src_map.get(str(ch.get("source_id")))
                if not sid or not isinstance(ch.get("content"), str):
                    continue
                conn.execute(
                    "INSERT INTO chunks (source_id, notebook_id, position, content, search_text, page, page_end,"
                    " heading, char_start, char_end, token_estimate) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (sid, new_nb, int(ch.get("position") or 0), ch["content"],
                     chunk_search_text(ch.get("heading"), ch["content"]), ch.get("page"), ch.get("page_end"),
                     ch.get("heading"), int(ch.get("char_start") or 0), int(ch.get("char_end") or 0),
                     ch.get("token_estimate")),
                )
            chunk_ids = _chunk_id_map(conn, data, src_map)
            for m in data.get("messages") or []:
                mid = new_id()
                msg_map[str(m.get("id"))] = mid
            for m in data.get("messages") or []:
                if m.get("role") not in ("user", "assistant"):
                    continue
                conn.execute(
                    "INSERT INTO messages (id, notebook_id, role, content, citations, model_id, reasoning, status,"
                    " usage, created_at, thinking, reply_to, suggestions) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (msg_map[str(m.get("id"))], new_nb, m["role"], str(m.get("content") or ""),
                     _remap_citations(m.get("citations"), src_map, chunk_ids), m.get("model_id"), m.get("reasoning"),
                     m.get("status") if m.get("status") in ("done", "error", "stopped") else "done",
                     m.get("usage"), m.get("created_at") or ts, m.get("thinking"),
                     msg_map.get(str(m.get("reply_to"))), m.get("suggestions")),
                )
            for n in data.get("notes") or []:
                kind = n.get("kind") if n.get("kind") in (
                    "manual", "chat", "summary", "faq", "outline", "timeline", "briefing", "study_guide",
                    "quiz", "mindmap") else "manual"
                conn.execute(
                    "INSERT INTO notes (id, notebook_id, kind, title, content, citations, message_id, meta,"
                    " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (new_id(), new_nb, kind, str(n.get("title") or "Ghi chú")[:200], str(n.get("content") or ""),
                     _remap_citations(n.get("citations"), src_map, chunk_ids), msg_map.get(str(n.get("message_id"))),
                     n.get("meta"), n.get("created_at") or ts, ts),
                )
    except Exception:
        for f in written:
            f.unlink(missing_ok=True)
        raise
    finally:
        conn.close()
    from ..retrieval.embedding import embed_in_background

    embed_in_background(new_nb)
    return new_nb


def _embedding_choice(value: Any) -> str | None:
    """Bộ đọc hiểu đã chọn trong file nhập: chỉ nhận mã hợp lệ ("local" / "<hãng>:<model>"); bộ chưa dùng
    được trên máy này (thiếu key...) thì sổ tay tự dùng bộ mặc định cho tới khi có."""
    from ..retrieval.choice import parse

    value = str(value).strip()[:300] if isinstance(value, str) else ""
    return value if parse(value) else None


def _chunk_id_map(conn, data: dict, src_map: dict[str, str]) -> dict[tuple[str, int], int]:
    """(id nguồn MỚI, char_start) -> id đoạn mới. Trích dẫn cũ lưu source_id + char_start nên
    ánh xạ lại được chính xác; đoạn không khớp thì refresh_citations tự tìm theo trích đoạn."""
    out: dict[tuple[str, int], int] = {}
    for new_sid in src_map.values():
        for r in conn.execute("SELECT id, char_start FROM chunks WHERE source_id = ?", (new_sid,)):
            out[(new_sid, r["char_start"])] = r["id"]
    return out


def _remap_citations(raw: Any, src_map: dict[str, str], chunk_ids: dict[tuple[str, int], int]) -> str | None:
    if not raw:
        return None
    try:
        cites = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return None
    if not isinstance(cites, list):
        return None
    out = []
    for c in cites:
        if not isinstance(c, dict):
            continue
        sid = src_map.get(str(c.get("source_id")))
        if not sid:
            continue
        new = {**c, "source_id": sid}
        cid = chunk_ids.get((sid, c.get("char_start")))  # type: ignore[arg-type]
        new["chunk_id"] = cid if cid is not None else -1
        out.append(new)
    return json.dumps(out, ensure_ascii=False)


__all__ = ["BackupError", "backup_path", "create_full_backup", "export_notebook", "import_notebook",
           "list_backups"]
