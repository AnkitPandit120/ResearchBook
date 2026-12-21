"""Sao lưu / khôi phục.

1) Sao lưu toàn bộ (một nút bấm): file .zip gồm bản chụp database (dùng API backup của SQLite
   nên an toàn kể cả khi app đang chạy) + thư mục uploads. Lưu vào data/backups và cho tải về.
   Khôi phục toàn bộ: tắt app, giải nén đè vào thư mục data (hướng dẫn trong README) - không
   làm trong app để tránh ghi đè dữ liệu đang mở.
   Sao lưu tự động trước khi cập nhật (before_update): lần đầu bản mới chạy trên dữ liệu của bản cũ,
   chụp database TRƯỚC khi chạy migration (bắt được mọi cách cập nhật: nút Cập nhật, rsbook update, chép
   đè mã). Chỉ chụp database - cập nhật không đụng tới file đã tải lên - để bản sao nhỏ; giữ KEEP_AUTO bản.
2) Xuất một notebook (.zip): notebook.json (nguồn, nội dung, đoạn, chat, ghi chú) + file gốc.
   Nhập notebook: tạo notebook MỚI với id mới (không ghi đè gì), đoạn được đánh chỉ mục lại.

An toàn khi nhập: chỉ đọc đúng các tên file mong đợi trong zip, giới hạn kích thước giải nén,
tên file đích do app tạo (không dùng đường dẫn trong zip) -> không bị path traversal / zip bomb.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

from .. import __version__
from ..config import settings
from ..chat.styles import LENGTHS, clip_words
from ..db import connect, new_id, now_iso
from ..i18n import tr
from .vi_text import chunk_search_text

FORMAT = "researchbook-notebook"
FORMAT_VERSION = 1
MAX_IMPORT_JSON = 500 * 1024 * 1024     # notebook.json giải nén tối đa 500 MB
MAX_IMPORT_FILE = 200 * 1024 * 1024     # mỗi file gốc giải nén tối đa 200 MB
KEEP_BACKUPS = 10
KEEP_AUTO = 3                          # bản tự sao lưu trước khi cập nhật (chỉ database)
MANUAL_GLOB = "researchbook-backup-*.zip"
AUTO_GLOB = "researchbook-auto-*.zip"
_NAME_RE = re.compile(r"researchbook-(?:backup-\d{4}-\d{2}-\d{2}_\d{6}|auto-\d{4}-\d{2}-\d{2}_\d{6}-to-v[\d.]{1,20})\.zip")
_AUTO_TO_RE = re.compile(r"-to-v([\d.]+)\.zip$")
VERSION_MARK = ".app-version"          # trong thư mục data: phiên bản đã chạy trên dữ liệu này lần cuối


class BackupError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def backups_dir() -> Path:
    d = settings.data_dir / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ sao lưu toàn bộ


def _snapshot(dest: Path) -> None:
    """Bản chụp nhất quán của database (API backup của SQLite), kể cả khi đang có ghi."""
    src = sqlite3.connect(settings.db_path, timeout=10)
    try:
        dst = sqlite3.connect(dest)
        try:
            src.backup(dst)
            _strip_remote_access(dst)
        finally:
            dst.close()
    finally:
        src.close()


def _strip_remote_access(conn: sqlite3.Connection) -> None:
    from . import remote

    conn.row_factory = sqlite3.Row
    try:
        if remote.load(conn)["enabled"]:
            remote.set_enabled(conn, False)
        else:
            remote.revoke_all(conn)
    except sqlite3.OperationalError:
        pass

RESTORE_NOTE = (
    "Khoi phuc: tat ResearchBook, doi ten thu muc data cu (de phong), giai nen file nay "
    "vao thu muc data (researchbook.db va uploads/), xoa researchbook.db-wal va researchbook.db-shm "
    "neu co, roi mo lai ResearchBook.\n"
)

_backup_lock = threading.Lock()


def _free_backup_name() -> Path:
    for _ in range(5):
        out = backups_dir() / f"researchbook-backup-{time.strftime('%Y-%m-%d_%H%M%S')}.zip"
        if not out.exists():
            return out
        time.sleep(1.05)
    raise BackupError(tr("Đang có bản sao lưu khác được tạo, hãy thử lại sau ít giây."))


def create_full_backup() -> Path:
    with _backup_lock:
        out = _free_backup_name()
        part = out.with_name(out.name + ".part")
        tmp_db = backups_dir() / f".snapshot-{out.stem}.db"
        connect().close()  # tạo database nếu chưa có (bật WAL như mọi kết nối của app)
        try:
            _snapshot(tmp_db)
            with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
                z.write(tmp_db, "researchbook.db")
                uploads = settings.uploads_dir
                if uploads.is_dir():
                    for f in uploads.rglob("*"):
                        if f.is_file():
                            z.write(f, f"uploads/{f.relative_to(uploads).as_posix()}")
                z.writestr("README.txt", "Ban sao luu ResearchBook.\n" + RESTORE_NOTE)
            with zipfile.ZipFile(part) as z:
                if z.testzip() is not None:
                    raise BackupError(tr("Bản sao lưu vừa tạo bị hỏng, hãy thử lại."))
            part.replace(out)
        finally:
            tmp_db.unlink(missing_ok=True)
            part.unlink(missing_ok=True)
        _prune()
        return out

def _prune() -> None:
    for pattern, keep in ((MANUAL_GLOB, KEEP_BACKUPS), (AUTO_GLOB, KEEP_AUTO)):
        files = sorted(backups_dir().glob(pattern), key=lambda p: p.stat().st_mtime)
        for f in files[:-keep]:
            f.unlink(missing_ok=True)

# ------------------------------------------------------------------ tự sao lưu trước khi cập nhật

def _version_mark() -> Path:
    return settings.data_dir / VERSION_MARK

def before_update() -> Path | None:
    """Gọi lúc khởi động, TRƯỚC migrate(). Phiên bản đổi so với lần chạy trước (và đã có dữ liệu): chụp
    database vào data/backups. Bản sao cho đúng bản đích đã có (lần trước cập nhật dở) thì không chụp lại."""
    db = settings.db_path
    try:
        previous = _version_mark().read_text(encoding="utf-8").strip() or None
    except OSError:
        previous = None
    if previous == __version__ or not db.is_file() or db.stat().st_size == 0:
        return None
    if any(backups_dir().glob(f"researchbook-auto-*-to-v{__version__}.zip")):
        return None
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    out = backups_dir() / f"researchbook-auto-{stamp}-to-v{__version__}.zip"
    tmp_db = backups_dir() / f".snapshot-auto-{stamp}.db"
    log = logging.getLogger("researchbook")
    log.warning("Đang sao lưu dữ liệu trước khi chạy bản %s…", __version__)
    try:
        _snapshot(tmp_db)
        part = out.with_suffix(".part")
        with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            z.write(tmp_db, "researchbook.db")
            z.writestr("README.txt", (
                f"Ban sao luu tu dong truoc khi cap nhat ResearchBook {previous or '(ban cu)'} -> {__version__}.\n"
                "Chi gom database (file da tai len khong bi cap nhat dong toi).\n" + RESTORE_NOTE))
        part.replace(out)
    except Exception:  # noqa: BLE001 - sao lưu hỏng không được chặn khởi động; vẫn ghi log
        log.exception("Không sao lưu được trước khi cập nhật")
        for f in (out.with_suffix(".part"), out):
            f.unlink(missing_ok=True)
        return None
    finally:
        tmp_db.unlink(missing_ok=True)
    _prune()
    return out

def mark_version() -> None:
    """Gọi SAU migrate() thành công: dữ liệu này đã chạy với phiên bản hiện tại."""
    try:
        _version_mark().write_text(__version__, encoding="utf-8")
    except OSError:
        pass

def list_backups() -> list[dict[str, Any]]:
    out = []
    files = [*backups_dir().glob(MANUAL_GLOB), *backups_dir().glob(AUTO_GLOB)]
    for f in sorted(files, key=lambda p: -p.stat().st_mtime):
        if not _NAME_RE.fullmatch(f.name):
            continue
        st = f.stat()
        to = _AUTO_TO_RE.search(f.name)
        out.append({"name": f.name, "size_bytes": st.st_size,
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime)),
                    "auto": f.name.startswith("researchbook-auto-"),
                    "to_version": to.group(1) if to else None})
    return out

def delete_all_backups() -> int:
    """Xoá mọi bản sao lưu do app tạo. Trả về số byte đã giải phóng (file đang mở thì bỏ qua)."""
    freed = 0
    for b in list_backups():
        p = backups_dir() / b["name"]
        try:
            size = p.stat().st_size
            p.unlink()
            freed += size
        except OSError:
            pass
    return freed

def backup_path(name: str) -> Path | None:
    """Đường dẫn bản sao lưu theo tên - chỉ nhận đúng mẫu tên do app tạo (chống path traversal)."""
    if not _NAME_RE.fullmatch(name):
        return None
    p = backups_dir() / name
    return p if p.is_file() else None

# ------------------------------------------------------------------ xuất / nhập notebook


def _rows(conn, sql: str, params) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def export_notebook(conn: sqlite3.Connection, notebook_id: str, dest: Path) -> Path:
    nb = conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    if nb is None:
        raise BackupError(tr("Không tìm thấy notebook"))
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
        "chat_sessions": _rows(conn, "SELECT id, title, created_at, updated_at FROM chat_sessions"
                                     " WHERE notebook_id = ? ORDER BY created_at, rowid", (notebook_id,)),
        "notes": _rows(conn, "SELECT * FROM notes WHERE notebook_id = ? ORDER BY created_at", (notebook_id,)),
        # Thư mục nguồn (1.9.2): tên, thứ tự và id các nguồn bên trong (id cũ, ánh xạ lại khi nhập).
        "folders": [{"name": f["name"], "position": f["position"],
                     "source_ids": [r[0] for r in conn.execute(
                         "SELECT source_id FROM source_folder_items WHERE folder_id = ?", (f["id"],))]}
                    for f in _rows(conn, "SELECT id, name, position FROM source_folders WHERE notebook_id = ?"
                                         " ORDER BY position, created_at", (notebook_id,))],
    }
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("notebook.json", json.dumps(data, ensure_ascii=False))
        for s in sources:
            if s.get("file_path"):
                f = settings.uploads_dir / s["file_path"]
                if f.is_file():
                    z.write(f, f"files/{s['id']}{f.suffix}")
        # Tóm tắt âm thanh: tệp MP3 đã nén sẵn - lưu nguyên (không nén thêm).
        from ..studio.audio import audio_path

        for n in data["notes"]:
            if n.get("kind") == "audio":
                f = audio_path(notebook_id, n["id"])
                if f.is_file():
                    z.write(f, f"audio/{n['id']}.mp3", compress_type=zipfile.ZIP_STORED)
    return dest


def _read_member(z: zipfile.ZipFile, name: str, limit: int) -> bytes:
    info = z.getinfo(name)
    if info.file_size > limit:
        raise BackupError(tr("File sao lưu quá lớn hoặc không hợp lệ."))
    with z.open(info) as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise BackupError(tr("File sao lưu quá lớn hoặc không hợp lệ."))
    return data


def import_notebook(path: Path) -> str:
    """Nhập notebook từ file .zip đã xuất. Trả về id notebook mới."""
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise BackupError(tr("File không phải bản xuất notebook của ResearchBook (.zip).")) from exc
    with z:
        names = set(z.namelist())
        if "notebook.json" not in names:
            raise BackupError(tr("File .zip không có notebook.json - không phải bản xuất của ResearchBook."))
        try:
            data = json.loads(_read_member(z, "notebook.json", MAX_IMPORT_JSON).decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise BackupError(tr("notebook.json bị hỏng.")) from exc
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise BackupError(tr("File không đúng định dạng xuất notebook của ResearchBook."))
        if int(data.get("version") or 0) > FORMAT_VERSION:
            raise BackupError(tr("File được xuất từ phiên bản ResearchBook mới hơn. Hãy cập nhật ResearchBook."))
        return _import_data(z, names, data)


def _import_data(z: zipfile.ZipFile, names: set[str], data: dict) -> str:
    nb = data.get("notebook") or {}
    new_nb = new_id()
    ts = now_iso()
    src_map: dict[str, str] = {}
    msg_map: dict[str, str] = {}
    written: list[Path] = []
    allowed_types = {"pdf", "docx", "txt", "md", "text", "url", "pptx", "xlsx", "image", "audio", "video", "epub", "html",
                     "odt", "ods", "odp"}
    conn = connect()
    try:
        with conn:
            style = nb.get("chat_style") if nb.get("chat_style") in ("default", "learning", "custom") else "default"
            length = nb.get("chat_length") if nb.get("chat_length") in LENGTHS else "default"
            custom = nb.get("chat_custom_prompt")
            custom = clip_words(str(custom)) if custom else None
            if style == "custom" and not custom:
                style = "default"
            conn.execute(
                "INSERT INTO notebooks (id, title, emoji, description, title_locked, created_at, updated_at,"
                " chat_model, chat_reasoning, studio_model, studio_reasoning, chat_style, chat_length,"
                " chat_custom_prompt, embedding) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (new_nb, tr("{title} (đã nhập)", title=str(nb.get("title") or tr("Notebook đã nhập"))[:200]),
                 nb.get("emoji"),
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
                    (sid, new_nb, s["type"], str(s.get("title") or tr("Nguồn"))[:200], status,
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
            session_map: dict[str, str] = {}
            for cs in data.get("chat_sessions") or []:
                if not isinstance(cs, dict):
                    continue
                csid = new_id()
                session_map[str(cs.get("id"))] = csid
                title = " ".join(str(cs.get("title") or "").split())[:200] or None
                conn.execute("INSERT INTO chat_sessions (id, notebook_id, title, created_at, updated_at)"
                             " VALUES (?, ?, ?, ?, ?)",
                             (csid, new_nb, title, cs.get("created_at") or ts, cs.get("updated_at") or ts))
            fallback_session: str | None = None
            for m in data.get("messages") or []:
                if m.get("role") not in ("user", "assistant"):
                    continue
                msid = session_map.get(str(m.get("session_id")))
                if msid is None:
                    if fallback_session is None:
                        fallback_session = new_id()
                        conn.execute("INSERT INTO chat_sessions (id, notebook_id, title, created_at, updated_at)"
                                     " VALUES (?, ?, NULL, ?, ?)", (fallback_session, new_nb, ts, ts))
                    msid = fallback_session
                conn.execute(
                    "INSERT INTO messages (id, notebook_id, session_id, role, content, citations, model_id, reasoning,"
                    " status, usage, created_at, thinking, reply_to, suggestions)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (msg_map[str(m.get("id"))], new_nb, msid, m["role"], str(m.get("content") or ""),
                     _remap_citations(m.get("citations"), src_map, chunk_ids), m.get("model_id"), m.get("reasoning"),
                     m.get("status") if m.get("status") in ("done", "error", "stopped") else "done",
                     m.get("usage"), m.get("created_at") or ts, m.get("thinking"),
                     msg_map.get(str(m.get("reply_to"))), m.get("suggestions")),
                )
            for n in data.get("notes") or []:
                kind = n.get("kind") if n.get("kind") in (
                    "manual", "chat", "summary", "faq", "outline", "timeline", "briefing", "study_guide",
                    "quiz", "mindmap", "flashcards", "audio", "custom", "report", "presentation") else "manual"
                note_id = new_id()
                member = f"audio/{n.get('id')}.mp3"
                if kind == "audio" and member in names:
                    from ..studio.audio import audio_path

                    dest = audio_path(new_nb, note_id)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(_read_member(z, member, MAX_IMPORT_FILE))
                    written.append(dest)
                conn.execute(
                    "INSERT INTO notes (id, notebook_id, kind, title, content, citations, message_id, meta,"
                    " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (note_id, new_nb, kind, str(n.get("title") or tr("Ghi chú"))[:200], str(n.get("content") or ""),
                     _remap_citations(n.get("citations"), src_map, chunk_ids), msg_map.get(str(n.get("message_id"))),
                     n.get("meta"), n.get("created_at") or ts, ts),
                )
            seen_names: set[str] = set()
            for pos, f in enumerate(data.get("folders") or []):
                name = " ".join(str((f or {}).get("name") or "").split())[:80]
                if not name or name.casefold() in seen_names:
                    continue
                seen_names.add(name.casefold())
                fid = new_id()
                conn.execute("INSERT INTO source_folders (id, notebook_id, name, position, created_at)"
                             " VALUES (?, ?, ?, ?, ?)", (fid, new_nb, name, pos, ts))
                members = {src_map[str(x)] for x in (f.get("source_ids") or []) if str(x) in src_map}
                conn.executemany("INSERT INTO source_folder_items (folder_id, source_id) VALUES (?, ?)",
                                 [(fid, sid) for sid in members])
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
