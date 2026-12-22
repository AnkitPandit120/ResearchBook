"""Quản lý lưu trữ: ResearchBook chiếm bao nhiêu trên ổ đĩa, phần nào dọn được, và dọn.

Các phần (Cài đặt → Lưu trữ):
- Tài liệu gốc: file PDF, Word, ảnh... đã tải lên (data/uploads/<notebook>/). Sau khi xử lý, toàn bộ chữ đã nằm trong
  database (source_contents + chunks), file gốc chỉ còn dùng cho bản sao lưu đầy đủ: "Xử lý lại" vẫn chạy được từ phần
  chữ đã lưu (chia đoạn lại, không đọc lại file / OCR lại). Bỏ file gốc không mất nội dung, trích dẫn hay số trang.
- Nội dung & chỉ mục tìm kiếm: phần còn lại của database (chữ, các đoạn, 2 chỉ mục tìm kiếm, chat, ghi chú).
- Dữ liệu đọc hiểu (embedding): vector của các đoạn (bảng chunk_vectors), theo từng bộ đọc hiểu.
- Mô hình AI local: mô hình đọc hiểu chạy trên máy + thư viện riêng của bộ cài thêm.
- Âm thanh Studio, bản sao lưu.
- Tệp tạm & chỗ trống: thư mục của bản cũ, file mồ côi (nguồn / ghi chú đã xoá mà file còn), chỗ trống trong
  database (xoá dữ liệu xong SQLite không tự thu nhỏ tệp - phải VACUUM).

Dọn dẹp KHÔNG BAO GIỜ làm mất nội dung sổ tay: chỉ xoá thứ có thể tạo lại hoặc không còn ai dùng. Các mục có cái giá
(bỏ file gốc, xoá vector của bộ không dùng, xoá bản sao lưu cũ) mặc định không chọn.

app_settings["keep_original_files"]: true (mặc định) = giữ file gốc; false = xoá file ngay khi nguồn xử lý xong. Chỉ bỏ
file của nguồn "ready" và không đang xử lý; nguồn lỗi giữ file để người dùng bấm "Xử lý lại".
"""

from __future__ import annotations

import json
import logging
import shutil
import sqlite3
import threading
import time
from pathlib import Path

from ..config import BACKEND_DIR, MODELS_DIR, settings
from ..db import now_iso
from ..i18n import tr

log = logging.getLogger(__name__)


class CleanupBusy(RuntimeError):
    """Database đang bận (việc chạy nền): chưa nén được."""

KEEP_KEY = "keep_original_files"
COMPACT_KEY = "compact_vectors"   # true = lưu vector float16 (nửa dung lượng)
CONVERT_BATCH = 500
ORPHAN_MIN_AGE = 3600          # file mồ côi phải cũ hơn chừng này (giây): tránh xoá nhầm file đang tải lên / đang tạo
FTS_TABLES = ("chunks_fts", "chunks_fts_exact")
CLEANUP_ORDER = ("temp", "old_backups", "all_backups", "originals", "unused_vectors", "database")


# ------------------------------------------------------------------ cài đặt giữ file gốc

def keep_originals(conn: sqlite3.Connection) -> bool:
    try:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (KEEP_KEY,)).fetchone()
    except sqlite3.OperationalError:  # bảng chưa có (migration chưa chạy)
        return True
    if row is None:
        return True
    try:
        value = json.loads(row["value"])
    except ValueError:
        return True
    return value if isinstance(value, bool) else True


def set_keep_originals(conn: sqlite3.Connection, keep: bool) -> None:
    with conn:
        conn.execute(
            "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (KEEP_KEY, json.dumps(bool(keep)), now_iso()),
        )


def _get_bool(conn: sqlite3.Connection, key: str, default: bool) -> bool:
    try:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    except sqlite3.OperationalError:
        return default
    if row is None:
        return default
    try:
        value = json.loads(row["value"])
    except ValueError:
        return default
    return value if isinstance(value, bool) else default


def compact_vectors(conn: sqlite3.Connection) -> bool:
    return _get_bool(conn, COMPACT_KEY, False)


_convert_lock = threading.Lock()


def _convert_vectors(conn: sqlite3.Connection, half: bool) -> int:
    """Đổi mọi vector sang float16 (half=True) hoặc về float32. Trả về số dòng đã đổi. Theo lô nhỏ: lượt đọc
    hiểu chạy nền vẫn ghi xen được; dòng ghi xen theo cài đặt mới nên không sót."""
    from ..retrieval.embedding import to_full, to_half

    try:
        import numpy as np  # noqa: PLC0415 - nhanh hơn nhiều khi có hàng chục nghìn vector
    except ImportError:
        np = None  # type: ignore[assignment]

    def convert(b: bytes) -> bytes:
        if np is not None:
            src, dst = (np.float32, np.float16) if half else (np.float16, np.float32)
            return np.frombuffer(b, dtype=src).astype(dst).tobytes()
        return to_half(b) if half else to_full(b)

    done = 0
    while True:
        rows = conn.execute("SELECT rowid, vector FROM chunk_vectors WHERE half = ? LIMIT ?",
                            (0 if half else 1, CONVERT_BATCH)).fetchall()
        if not rows:
            return done
        with conn:
            conn.executemany("UPDATE chunk_vectors SET vector = ?, half = ? WHERE rowid = ? AND half = ?",
                             [(convert(r["vector"]), int(half), r["rowid"], 0 if half else 1) for r in rows])
        done += len(rows)


def set_compact_vectors(conn: sqlite3.Connection, on: bool) -> dict:
    """Bật: đổi vector sang float16 rồi nén database (ổ đĩa nhỏ đi thật). Tắt: đổi lại float32 (database to lại)."""
    if not _convert_lock.acquire(blocking=False):
        raise CleanupBusy(tr("Đang chuyển đổi dữ liệu đọc hiểu, đợi một chút rồi thử lại."))
    try:
        before = _db_bytes()
        with conn:
            conn.execute(
                "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (COMPACT_KEY, json.dumps(bool(on)), now_iso()),
            )
        rows = _convert_vectors(conn, on)
        if on and rows:
            try:
                compact(conn)
            except CleanupBusy:
                log.info("Chưa nén được database ngay (đang bận): chỗ trống sẽ được lấy lại ở lần dọn dẹp sau")
        log.info("Đã đổi %d vector sang %s", rows, "float16" if on else "float32")
        return {"converted": rows, "delta_bytes": _db_bytes() - before}
    finally:
        _convert_lock.release()


# ------------------------------------------------------------------ đo

def _file_size(path: Path) -> int:
    try:
        return path.stat().st_size if path.is_file() else 0
    except OSError:
        return 0


def _dir_size(path: Path) -> int:
    total = 0
    if not path.is_dir():
        return 0
    for p in path.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            pass
    return total


def _db_files() -> list[Path]:
    return [Path(str(settings.db_path) + suffix) for suffix in ("", "-wal", "-shm")]


def _db_bytes() -> int:
    return sum(_file_size(p) for p in _db_files())


def _old_enough(path: Path) -> bool:
    try:
        return time.time() - path.stat().st_mtime > ORPHAN_MIN_AGE
    except OSError:
        return False


def _file_rows(conn: sqlite3.Connection, notebook_id: str | None = None,
               source_id: str | None = None) -> list[sqlite3.Row]:
    from .ingestion import FILE_SOURCE_TYPES

    marks = ",".join("?" for _ in FILE_SOURCE_TYPES)
    sql = (f"SELECT id, notebook_id, status, file_path FROM sources"
           f" WHERE file_path IS NOT NULL AND type IN ({marks})")
    args: list = list(FILE_SOURCE_TYPES)
    if notebook_id is not None:
        sql += " AND notebook_id = ?"
        args.append(notebook_id)
    if source_id is not None:
        sql += " AND id = ?"
        args.append(source_id)
    return conn.execute(sql, args).fetchall()


def _freeable(row: sqlite3.Row) -> bool:
    # "ready" là đủ: "Xử lý lại" đặt lại 'processing' TRƯỚC khi xếp hàng, còn job vừa xong (còn trong hàng đợi thêm
    # vài mili-giây để tự đặt tên, đọc hiểu nền) đã đọc xong file gốc.
    return row["status"] == "ready"


def _orphans(conn: sqlite3.Connection) -> list[Path]:
    """File trong uploads không thuộc nguồn / ghi chú âm thanh nào (vd. xoá lúc Windows đang khoá file)."""
    root = settings.uploads_dir
    if not root.is_dir():
        return []
    notebooks = {r[0] for r in conn.execute("SELECT id FROM notebooks")}
    files = {r[0] for r in conn.execute("SELECT file_path FROM sources WHERE file_path IS NOT NULL")}
    audio = {(r[0], r[1]) for r in conn.execute("SELECT notebook_id, id FROM notes WHERE kind = 'audio'")}
    out: list[Path] = []
    for p in root.rglob("*"):
        if not p.is_file() or not _old_enough(p):
            continue
        rel = p.relative_to(root).parts
        if rel[0] not in notebooks:
            out.append(p)
        elif len(rel) == 3 and rel[1] == "audio":
            if (rel[0], p.stem) not in audio:
                out.append(p)
        elif "/".join(rel) not in files:
            out.append(p)
    return out


def _stray_backup_files() -> list[Path]:
    """Tệp tạm sót lại trong thư mục sao lưu (vd. nhập notebook bị ngắt giữa chừng)."""
    from . import backup

    d = settings.data_dir / "backups"
    if not d.is_dir():
        return []
    return [p for p in d.iterdir()
            if p.is_file() and not backup._NAME_RE.fullmatch(p.name) and _old_enough(p)]


def _stale_dirs() -> list[Path]:
    from .cleanup import _stale_dirs as stale

    return stale()


def _old_backups() -> list[Path]:
    """Bản sao lưu cũ: giữ bản mới nhất của mỗi loại (bấm tay / tự động trước cập nhật)."""
    from . import backup

    out: list[Path] = []
    seen: set[bool] = set()
    for b in backup.list_backups():  # mới nhất trước
        if b["auto"] in seen:
            out.append(backup.backups_dir() / b["name"])
        seen.add(b["auto"])
    return out


def _all_backups() -> list[Path]:
    from . import backup

    return [backup.backups_dir() / b["name"] for b in backup.list_backups()]


def _models() -> dict:
    """Mô hình đọc hiểu trên máy + thư viện CHỈ bộ cài thêm cần (không tính thư viện lõi của ResearchBook), kèm dung
    lượng từng bộ đã cài (E5 Small, BGE-M3, Granite, bộ xếp hạng lại)."""
    from . import addons
    from ..retrieval import local_embed, onnx_models

    model_dirs = {MODELS_DIR.resolve()} if MODELS_DIR.is_dir() else set()
    for extra in (local_embed._env_dir(), onnx_models.env_root()):
        if extra is not None and extra.is_dir() and not any(extra.resolve().is_relative_to(d) for d in model_dirs):
            model_dirs.add(extra.resolve())
    names: set[str] = set()
    items: list[dict] = []
    seen: set[str] = set()   # các bộ dùng chung một tệp requirements: đo thư viện một lần
    for a in addons.ADDONS:
        if not a.requirements:   # bộ logo: vài trăm KB, nằm trong thư mục dữ liệu (tính vào "Khác")
            continue
        try:
            if a.requirements not in seen and addons._packages_ready(a):
                seen.add(a.requirements)
                names |= addons._closure(addons._requirement_specs(BACKEND_DIR / a.requirements))
            size = sum(_dir_size(d) for d in addons._data_dirs(a))
            if size:
                items.append({"id": a.id, "label": tr(a.title), "bytes": size})
        except Exception:  # noqa: BLE001 - đo dung lượng không được làm hỏng trang
            log.debug("Không đo được bộ cài %s", a.id, exc_info=True)
    core = addons._closure(addons._requirement_specs(BACKEND_DIR / "requirements.txt"))
    return {"models_bytes": sum(_dir_size(d) for d in model_dirs),
            "libraries_bytes": sum(addons._dist_size(n) for n in names - core),
            "items": sorted(items, key=lambda x: -x["bytes"])}


def _database(conn: sqlite3.Connection) -> dict:
    page = conn.execute("PRAGMA page_size").fetchone()[0]
    free = conn.execute("PRAGMA freelist_count").fetchone()[0] * page
    vectors = conn.execute("SELECT COALESCE(SUM(LENGTH(vector)), 0) FROM chunk_vectors").fetchone()[0]
    text = conn.execute("SELECT COALESCE(SUM(LENGTH(CAST(text AS BLOB))), 0) FROM source_contents").fetchone()[0]
    chunks = conn.execute(
        "SELECT COALESCE(SUM(LENGTH(CAST(content AS BLOB)) + LENGTH(CAST(search_text AS BLOB))), 0) FROM chunks"
    ).fetchone()[0]
    total = _db_bytes()
    vectors = min(int(vectors), max(total - free, 0))
    return {"file_bytes": total, "free_bytes": free, "vectors_bytes": vectors,
            "text_bytes": int(text), "chunks_bytes": int(chunks),
            "content_bytes": max(total - free - vectors, 0)}


def _notebooks(conn: sqlite3.Connection) -> list[dict]:
    """Dung lượng theo notebook: file gốc (đo thật) + phần trong database (ước tính theo độ dài dữ liệu)."""
    from .ingestion import upload_path

    nbs = {r["id"]: {"notebook_id": r["id"], "title": r["title"], "emoji": r["emoji"], "files": 0,
                     "original_bytes": 0, "freeable_count": 0, "freeable_bytes": 0, "data_bytes": 0,
                     "vectors_bytes": 0, "audio_bytes": 0}
           for r in conn.execute("SELECT id, title, emoji FROM notebooks")}
    for r in _file_rows(conn):
        nb = nbs.get(r["notebook_id"])
        size = _file_size(upload_path(r["file_path"]))
        if nb is None or size == 0:
            continue
        nb["files"] += 1
        nb["original_bytes"] += size
        if _freeable(r):
            nb["freeable_count"] += 1
            nb["freeable_bytes"] += size
    for nid, size in conn.execute(
        "SELECT c.notebook_id, SUM(LENGTH(CAST(c.content AS BLOB)) + LENGTH(CAST(c.search_text AS BLOB)))"
        " FROM chunks c GROUP BY c.notebook_id"
    ):
        if nid in nbs:
            nbs[nid]["data_bytes"] += int(size or 0)
    for nid, size in conn.execute(
        "SELECT s.notebook_id, SUM(LENGTH(CAST(sc.text AS BLOB))) FROM source_contents sc"
        " JOIN sources s ON s.id = sc.source_id GROUP BY s.notebook_id"
    ):
        if nid in nbs:
            nbs[nid]["data_bytes"] += int(size or 0)
    for nid, size in conn.execute(
        "SELECT c.notebook_id, SUM(LENGTH(v.vector)) FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id"
        " GROUP BY c.notebook_id"
    ):
        if nid in nbs:
            nbs[nid]["vectors_bytes"] += int(size or 0)
    for nid, nb in nbs.items():
        nb["audio_bytes"] = _dir_size(settings.uploads_dir / nid / "audio")
    out = [nb for nb in nbs.values()]
    for nb in out:
        nb["total_bytes"] = nb["original_bytes"] + nb["data_bytes"] + nb["vectors_bytes"] + nb["audio_bytes"]
    return sorted(out, key=lambda n: n["total_bytes"], reverse=True)


def _kept_vector_keys(conn: sqlite3.Connection) -> set[str]:
    """Bộ đọc hiểu KHÔNG được coi là "không dùng" dù lúc này không chạy được: bộ sổ tay đã chọn (kể cả khi tạm
    thiếu key / hãng đang tắt - gỡ key một lúc không được làm mất dữ liệu đã trả tiền), bộ mặc định, bộ cho sổ tay
    mới, và bộ đang được dùng tạm để tìm trong lúc bộ đã chọn đọc chưa xong."""
    from ..retrieval import choice
    from .ai_config import load_new_notebook_embedding

    specs = [r[0] for r in conn.execute("SELECT embedding FROM notebooks WHERE embedding IS NOT NULL AND embedding != ''")]
    specs += [s for s in (choice.default_spec(), load_new_notebook_embedding()) if s]
    kept = {k for k in (choice.vector_key(s) for s in specs) if k}
    for (nid,) in conn.execute("SELECT id FROM notebooks").fetchall():
        nb = choice.for_notebook(conn, nid)
        for emb in (nb.reader, nb.searcher):
            if emb is not None:
                kept.add(emb.key)
    return kept


def _embeddings(conn: sqlite3.Connection) -> list[dict]:
    from ..retrieval.choice import storage as vector_storage

    try:
        items = vector_storage(conn)
        kept = _kept_vector_keys(conn)
    except Exception:  # noqa: BLE001
        log.debug("Không đọc được dữ liệu đọc hiểu", exc_info=True)
        return []
    for e in items:
        e["kept"] = bool(e.get("in_use")) or e["key"] in kept
    return items


def overview(conn: sqlite3.Connection) -> dict:
    """Toàn cảnh dung lượng + phân tích + các mục dọn dẹp (kèm dung lượng ước tính lấy lại được)."""
    db = _database(conn)
    notebooks = _notebooks(conn)
    models = _models()
    embeddings = _embeddings(conn)
    audio_bytes = sum(n["audio_bytes"] for n in notebooks)
    originals = sum(n["original_bytes"] for n in notebooks)
    orphans = _orphans(conn)
    stray = _stray_backup_files()
    stale = _stale_dirs()
    orphan_bytes = sum(_file_size(p) for p in orphans)
    stray_bytes = sum(_file_size(p) for p in stray)
    stale_sizes = [(d, _dir_size(d) if d.is_dir() else _file_size(d)) for d in stale]
    temp_bytes = orphan_bytes + stray_bytes + sum(s for _, s in stale_sizes)
    backups_bytes = max(_dir_size(settings.data_dir / "backups") - stray_bytes, 0)
    # "Khác" = phần còn lại của thư mục dữ liệu (cấu hình bộ cài, chứng chỉ điện thoại...), không tính trùng.
    stale_inside = sum(s for d, s in stale_sizes if d.resolve().is_relative_to(settings.data_dir.resolve()))
    known = originals + audio_bytes + orphan_bytes + db["file_bytes"] + backups_bytes + stray_bytes + stale_inside
    other = max(_dir_size(settings.data_dir) - known, 0)

    categories = [
        {"key": "originals", "label": tr("Tài liệu gốc"), "bytes": originals,
         "hint": tr("{n} file PDF, Word, ảnh… đã tải lên", n=sum(n["files"] for n in notebooks))},
        {"key": "content", "label": tr("Nội dung & chỉ mục tìm kiếm"), "bytes": db["content_bytes"],
         "hint": tr("Chữ đã trích, các đoạn, chỉ mục tìm kiếm, chat, ghi chú")},
        {"key": "vectors", "label": tr("Dữ liệu đọc hiểu (embedding)"), "bytes": db["vectors_bytes"],
         "hint": tr("Để tìm theo ý nghĩa")},
        {"key": "models", "label": tr("Mô hình AI local"), "bytes": models["models_bytes"] + models["libraries_bytes"],
         "hint": tr("Bộ đọc hiểu chạy trên máy (Cài đặt → Bộ cài)")},
        {"key": "audio", "label": tr("Âm thanh Studio"), "bytes": audio_bytes, "hint": tr("Tóm tắt âm thanh (MP3)")},
        {"key": "backups", "label": tr("Bản sao lưu"), "bytes": backups_bytes, "hint": tr("Cài đặt → Chi phí & sao lưu")},
        {"key": "temp", "label": tr("Tệp tạm & chỗ trống"), "bytes": temp_bytes + db["free_bytes"],
         "hint": tr("Dọn được mà không mất gì")},
        {"key": "other", "label": tr("Khác"), "bytes": other, "hint": tr("Cấu hình, chứng chỉ kết nối điện thoại…")},
    ]
    unused = [e for e in embeddings if not e["kept"]]
    old_backups = _old_backups()
    cleanup = [
        {"key": "temp", "label": tr("Tệp tạm, file mồ côi"),
         "description": tr("Thư mục của bản cũ, file của nguồn / ghi chú đã xoá nhưng còn sót trên ổ đĩa."),
         "bytes": temp_bytes, "count": len(orphans) + len(stray) + len(stale), "recommended": True},
        {"key": "database", "label": tr("Nén database"),
         "description": tr("Lấy lại chỗ trống sau khi xoá dữ liệu và gộp chỉ mục tìm kiếm. Không mất gì; thường lấy "
                           "lại nhiều hơn con số ước tính."),
         "bytes": db["free_bytes"], "count": 0, "recommended": True},
        {"key": "unused_vectors", "label": tr("Dữ liệu đọc hiểu của bộ không còn dùng"),
         "description": tr("Vector của bộ đọc hiểu không sổ tay nào đang dùng. Sau này chọn lại bộ đó thì phải đọc "
                           "lại nguồn từ đầu (bộ chạy qua API có thể tốn phí)."),
         "bytes": sum(int(e["bytes"]) for e in unused), "count": len(unused), "recommended": False},
        {"key": "originals", "label": tr("File gốc của nguồn đã xử lý"),
         "description": tr("Nội dung, trích dẫn, số trang vẫn giữ nguyên, \"Xử lý lại\" vẫn dùng được. Bản sao lưu "
                           "sau này sẽ không kèm file PDF / Word gốc."),
         "bytes": sum(n["freeable_bytes"] for n in notebooks),
         "count": sum(n["freeable_count"] for n in notebooks), "recommended": False},
        {"key": "old_backups", "label": tr("Bản sao lưu cũ"),
         "description": tr("Chỉ giữ bản mới nhất (một bản bấm tay, một bản tự sao lưu trước cập nhật)."),
         "bytes": sum(_file_size(p) for p in old_backups), "count": len(old_backups), "recommended": False},
        {"key": "all_backups", "label": tr("Tất cả bản sao lưu"),
         "description": tr("Xoá hết, kể cả bản mới nhất. Lỡ hỏng dữ liệu hay cập nhật lỗi thì không còn bản để khôi "
                           "phục."),
         "bytes": backups_bytes, "count": len(_all_backups()), "recommended": False},
    ]
    try:
        disk = shutil.disk_usage(settings.data_dir)
        disk_info = {"total_bytes": disk.total, "free_bytes": disk.free}
    except OSError:
        disk_info = {"total_bytes": 0, "free_bytes": 0}
    half_bytes, full_bytes = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN half = 1 THEN LENGTH(vector) END), 0),"
        " COALESCE(SUM(CASE WHEN half = 0 THEN LENGTH(vector) END), 0) FROM chunk_vectors").fetchone()
    vectors_info = {"compact": compact_vectors(conn), "half_bytes": int(half_bytes), "full_bytes": int(full_bytes),
                    # bật: float32 -> float16 bớt một nửa; tắt: float16 -> float32 tốn gấp đôi
                    "saving_if_on": int(full_bytes) // 2, "cost_if_off": int(half_bytes)}
    return {
        "total_bytes": sum(c["bytes"] for c in categories),
        "vector_compaction": vectors_info,
        "categories": categories,
        "disk": disk_info,
        "data_dir": str(settings.data_dir),
        "keep_originals": keep_originals(conn),
        "database": db,
        "models": models,
        "notebooks": [n for n in notebooks if n["total_bytes"] > 0],
        "embeddings": embeddings,
        "cleanup": cleanup,
    }


# ------------------------------------------------------------------ bỏ file gốc

def _drop(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> tuple[int, int]:
    """Bỏ file gốc của các nguồn (đã lọc). Ghi DB trước rồi mới xoá file: lỡ xoá file lỗi thì chỉ còn file thừa."""
    from .ingestion import remove_file_quietly, upload_path

    picked = [(r["id"], upload_path(r["file_path"])) for r in rows if _freeable(r)]
    if not picked:
        return 0, 0
    sizes = {sid: _file_size(p) for sid, p in picked}
    ts = now_iso()
    with conn:
        conn.executemany(
            "UPDATE sources SET file_path = NULL, updated_at = ? WHERE id = ? AND status = 'ready'",
            [(ts, sid) for sid, _ in picked],
        )
    for _, path in picked:
        remove_file_quietly(path)
    return len(picked), sum(sizes.values())


def free_originals(conn: sqlite3.Connection, notebook_id: str | None = None) -> dict:
    """Bỏ file gốc của mọi nguồn đã xử lý xong (cả máy hoặc một notebook)."""
    count, freed = _drop(conn, _file_rows(conn, notebook_id))
    if count:
        log.info("Đã bỏ file gốc của %d nguồn (%.1f MB)", count, freed / 1024 / 1024)
    return {"freed_count": count, "freed_bytes": freed}


def free_source(conn: sqlite3.Connection, source_id: str) -> dict:
    count, freed = _drop(conn, _file_rows(conn, source_id=source_id))
    return {"freed_count": count, "freed_bytes": freed}


# ------------------------------------------------------------------ dọn dẹp

def compact(conn: sqlite3.Connection) -> int:
    """Gộp chỉ mục tìm kiếm (FTS5 optimize) rồi VACUUM. Trả về số byte tệp database nhỏ đi."""
    before = _db_bytes()
    if compact_vectors(conn) and _convert_lock.acquire(blocking=False):
        try:  # vector ghi bằng float32 lúc đang bật nén (lượt đọc hiểu bắt đầu trước khi gạt nút)
            _convert_vectors(conn, True)
        finally:
            _convert_lock.release()
    try:
        with conn:
            for table in FTS_TABLES:
                conn.execute(f"INSERT INTO {table}({table}) VALUES('optimize')")
        conn.execute("VACUUM")
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.OperationalError as exc:
        if "locked" in str(exc) or "busy" in str(exc):
            raise CleanupBusy(tr("Database đang bận (đang xử lý nguồn hoặc đọc hiểu). Đợi xong rồi thử lại.")) from exc
        raise
    freed = max(before - _db_bytes(), 0)
    log.info("Đã nén database, lấy lại %.1f MB", freed / 1024 / 1024)
    return freed


def _remove_paths(paths: list[Path]) -> int:
    freed = 0
    for p in paths:
        try:
            if p.is_dir():
                size = _dir_size(p)
                shutil.rmtree(p, ignore_errors=True)
                freed += size if not p.exists() else 0
            elif p.is_file():
                size = _file_size(p)
                p.unlink()
                freed += size
        except OSError:
            log.debug("Chưa xoá được %s", p, exc_info=True)
    return freed


def _drop_unused_vectors(conn: sqlite3.Connection) -> int:
    from ..retrieval.choice import ChoiceError, delete_vectors

    dropped = 0
    for e in _embeddings(conn):
        if e["kept"]:
            continue
        try:
            delete_vectors(conn, e["key"])
            dropped += int(e["bytes"])
        except ChoiceError:
            pass  # vừa có sổ tay chuyển sang dùng bộ này: giữ lại
    return dropped


def cleanup(conn: sqlite3.Connection, keys: list[str]) -> dict:
    """Chạy các mục dọn dẹp đã chọn. Xoá dữ liệu trong database xong thì luôn nén (không thì tệp không nhỏ đi)."""
    wanted = [k for k in CLEANUP_ORDER if k in set(keys)]
    results = []
    need_compact = "database" in wanted
    for key in wanted:
        if key == "database":
            continue
        try:
            if key == "temp":
                freed = _remove_paths(_orphans(conn) + _stray_backup_files() + _stale_dirs())
            elif key == "old_backups":
                if "all_backups" in wanted:
                    continue  # "tất cả" đã bao gồm
                freed = _remove_paths(_old_backups())
            elif key == "all_backups":
                freed = _remove_paths(_all_backups())
            elif key == "originals":
                freed = free_originals(conn)["freed_bytes"]
            elif key == "unused_vectors":
                freed = 0
                if _drop_unused_vectors(conn):
                    need_compact = True
            else:
                continue
            results.append({"key": key, "freed_bytes": freed, "error": None})
        except Exception as exc:  # noqa: BLE001 - một mục lỗi không chặn các mục khác
            log.exception("Dọn dẹp %s lỗi", key)
            results.append({"key": key, "freed_bytes": 0, "error": str(exc)})
    if need_compact:
        try:
            freed = compact(conn)
            # Vector đã xoá chỉ thật sự trả chỗ cho ổ đĩa sau khi nén: tính phần nén vào mục tương ứng.
            target = "database" if "database" in wanted else "unused_vectors"
            hit = next((r for r in results if r["key"] == target), None)
            if hit is None:
                results.append({"key": target, "freed_bytes": freed, "error": None})
            else:
                hit["freed_bytes"] += freed
        except CleanupBusy as exc:
            results.append({"key": "database", "freed_bytes": 0, "error": str(exc)})
    return {"freed_bytes": sum(r["freed_bytes"] for r in results), "results": results}
