"""Xử lý nguồn trong nền: trích văn bản -> chia đoạn -> ghi DB + chỉ mục FTS.

- Request tạo nguồn chỉ lưu file/URL, đặt status = 'processing' rồi trả về ngay;
  việc nặng chạy trong ThreadPoolExecutor (số luồng = INGEST_WORKERS).
- Mỗi job dùng kết nối SQLite riêng. Kết quả được ghi trong MỘT transaction,
  nên nguồn không bao giờ ở trạng thái "ready" mà thiếu chunk.
- Nếu server tắt giữa chừng, lần khởi động sau các nguồn còn 'pending'/'processing'
  được xếp hàng xử lý lại.
"""

from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from .doclang import lang_note
from .langdetect import detect_doc
from ..config import settings
from ..db import connect, now_iso
from ..i18n import current, fmt_num, tr, use
from ..ingest import ExtractedDoc, IngestError, extract_file
from ..ingest.pdf import NeedsOCR
from .chunker import chunk_text, estimate_tokens
from .vi_text import chunk_search_text

log = logging.getLogger(__name__)

FILE_SOURCE_TYPES = {"pdf", "docx", "txt", "md", "pptx", "xlsx", "image", "audio", "video", "epub", "html", "odt", "ods",
                     "odp"}

_executor: ThreadPoolExecutor | None = None
_active: set[str] = set()  # nguồn đang xếp hàng hoặc đang xử lý
_lock = threading.Lock()


# ------------------------------------------------------------- vòng đời


def start() -> None:
    global _executor
    with _lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(
                max_workers=settings.ingest_workers, thread_name_prefix="ingest"
            )
    conn = connect()
    try:
        stuck = conn.execute(
            "SELECT id FROM sources WHERE status IN ('pending', 'processing') ORDER BY created_at"
        ).fetchall()
    finally:
        conn.close()
    for row in stuck:
        submit(row["id"])
    if stuck:
        log.info("Xử lý lại %d nguồn còn dang dở", len(stuck))


def stop() -> None:
    global _executor
    with _lock:
        executor, _executor = _executor, None
        _active.clear()
    if executor is not None:
        executor.shutdown(wait=False, cancel_futures=True)


def is_active(source_id: str) -> bool:
    with _lock:
        return source_id in _active


def submit(source_id: str) -> bool:
    """Đưa nguồn vào hàng đợi. Trả về False nếu nguồn đã đang trong hàng đợi."""
    with _lock:
        if source_id in _active:
            return False
        if _executor is None:
            raise RuntimeError("Bộ xử lý nguồn chưa khởi động")  # i18n-ignore: lỗi nội bộ (500), không hiện chữ
        _active.add(source_id)
        # Luồng xử lý không thừa hưởng ngôn ngữ của request: mang theo để lỗi lưu vào sources.error là ngôn ngữ
        # của người thêm nguồn (lúc khởi động máy chủ: tiếng Việt).
        future = _executor.submit(_run, source_id, current())
    future.add_done_callback(lambda f, sid=source_id: _done(sid, f))
    return True


def _done(source_id: str, future: Future) -> None:
    with _lock:
        _active.discard(source_id)
    if not future.cancelled() and future.exception() is not None:
        log.error("Job xử lý nguồn %s lỗi ngoài dự kiến", source_id, exc_info=future.exception())


# ------------------------------------------------------------- tiện ích file


def upload_path(rel_path: str) -> Path:
    return settings.uploads_dir / rel_path


def remove_file_quietly(path: Path | None) -> None:
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        # Windows: file có thể đang được job khác mở. Job đó sẽ tự dọn.
        log.debug("Chưa xoá được %s", path, exc_info=True)


# ------------------------------------------------------------- xử lý


def _extract(row, conn) -> ExtractedDoc:
    source_type = row["type"]
    if source_type in FILE_SOURCE_TYPES:
        path = upload_path(row["file_path"]) if row["file_path"] else None
        if path is None or not path.is_file():
            # Đã bỏ file gốc (tiết kiệm dung lượng): chia đoạn lại từ phần chữ đã trích, giữ số trang.
            stored = _stored_doc(row, conn)
            if stored is not None:
                return stored
            raise IngestError(tr("File gốc của nguồn đã bị xoá khỏi ổ đĩa. Hãy tải lên lại."))
        if source_type == "image":
            # Ảnh chụp tài liệu: AI đọc chữ (OCR) qua API.
            from ..ingest import IMAGE_MIME
            from ..ingest.ocr import run_ocr_sync

            mime = IMAGE_MIME.get(path.suffix.lower(), "image/png")
            return run_ocr_sync(path.read_bytes(), mime, notebook_id=row["notebook_id"],
                                filename=row["original_name"] or path.name)
        if source_type in ("audio", "video"):
            from ..ingest import MEDIA_MIME
            from ..ingest.media import run_transcribe_sync

            mime = MEDIA_MIME.get(path.suffix.lower(), "audio/mpeg" if source_type == "audio" else "video/mp4")
            return run_transcribe_sync(path, mime, notebook_id=row["notebook_id"],
                                       filename=row["original_name"] or path.name)
        try:
            return extract_file(path, source_type)
        except NeedsOCR as exc:
            # PDF scan: thử đọc chữ bằng AI; không được thì báo lỗi gốc (kèm hướng dẫn).
            from ..ingest.ocr import ocr_enabled, run_ocr_sync

            if not ocr_enabled():
                raise
            doc = run_ocr_sync(path.read_bytes(), "application/pdf", notebook_id=row["notebook_id"],
                               page_count=exc.page_count, filename=row["original_name"] or path.name)
            doc.page_labels = exc.page_labels
            return doc
    if source_type == "url":
        from ..ingest.url import extract_url

        return extract_url(row["url"] or "")
    if source_type == "text":
        content = conn.execute(
            "SELECT text FROM source_contents WHERE source_id = ?", (row["id"],)
        ).fetchone()
        if content is None or not content["text"].strip():
            raise IngestError(tr("Văn bản trống."))
        return ExtractedDoc(text=content["text"])
    raise IngestError(tr("Loại nguồn không hỗ trợ: {type}", type=source_type))


def _stored_doc(row, conn) -> ExtractedDoc | None:
    """Phần chữ đã trích lần trước (khi file gốc không còn). None nếu chưa từng xử lý xong."""
    content = conn.execute(
        "SELECT text, page_map, page_labels FROM source_contents WHERE source_id = ?", (row["id"],)
    ).fetchone()
    if content is None or not (content["text"] or "").strip():
        return None

    def _list(value):
        try:
            data = json.loads(value) if value else None
        except ValueError:
            return None
        return data if isinstance(data, list) and data else None

    page_map = _list(content["page_map"])
    return ExtractedDoc(
        text=content["text"],
        page_map=[(int(o), int(p)) for o, p in page_map] if page_map else None,
        page_count=row["page_count"],
        page_labels=_list(content["page_labels"]),
        meta={"ocr_model": row["ocr_model"]} if row["ocr_model"] else {},
    )


def has_stored_text(conn, source_id: str) -> bool:
    row = conn.execute("SELECT text FROM source_contents WHERE source_id = ?", (source_id,)).fetchone()
    return row is not None and bool((row["text"] or "").strip())


def _run(source_id: str, lang: str | None = None) -> None:
    conn = connect()
    try:
        with use(lang):
            _process(conn, source_id)
    finally:
        conn.close()


_num = fmt_num  # số có dấu tách hàng nghìn theo ngôn ngữ


def _process(conn, source_id: str) -> None:
    row = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    if row is None:
        return
    with conn:
        conn.execute(
            "UPDATE sources SET status = 'processing', error = NULL, updated_at = ? WHERE id = ?",
            (now_iso(), source_id),
        )

    try:
        doc = _extract(row, conn)
        if len(doc.text) > settings.max_source_chars:
            raise IngestError(tr("Tài liệu quá dài ({n} ký tự, tối đa {max}). Hãy tách thành nhiều phần nhỏ hơn.",
                                 n=_num(len(doc.text)), max=_num(settings.max_source_chars)))
        chunks = chunk_text(doc.text, doc.page_map)
        if not chunks:
            raise IngestError(tr("Không tìm thấy nội dung chữ trong nguồn."))
    except IngestError as exc:
        _fail(conn, row, exc.message)
        return
    except Exception as exc:  # lỗi lạ trong thư viện trích xuất
        log.exception("Lỗi khi xử lý nguồn %s", source_id)
        _fail(conn, row, tr("Lỗi không xác định khi xử lý nguồn ({name}).", name=exc.__class__.__name__))
        return

    # Nguồn URL: thay tiêu đề tạm (= URL) bằng tiêu đề trang, nhưng chỉ khi
    # người dùng chưa đổi tên (kiểm tra ngay trong câu UPDATE để tránh tranh chấp).
    title_update = doc.title if row["type"] == "url" else None
    from .storage import keep_originals

    drop_file = bool(row["file_path"]) and not keep_originals(conn)
    doc_lang = detect_doc(doc.text)

    with conn:
        if conn.execute("SELECT 1 FROM sources WHERE id = ?", (source_id,)).fetchone() is None:
            # Nguồn bị xoá trong lúc đang xử lý.
            if row["file_path"]:
                remove_file_quietly(upload_path(row["file_path"]))
            return
        conn.execute("DELETE FROM chunks WHERE source_id = ?", (source_id,))
        conn.execute(
            "INSERT OR REPLACE INTO source_contents (source_id, text, page_map, page_labels)"
            " VALUES (?, ?, ?, ?)",
            (
                source_id, doc.text,
                json.dumps(doc.page_map) if doc.page_map else None,
                json.dumps(doc.page_labels, ensure_ascii=False) if doc.page_labels else None,
            ),
        )
        conn.executemany(
            "INSERT INTO chunks (source_id, notebook_id, position, content, search_text, page,"
            " page_end, heading, char_start, char_end, token_estimate)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    source_id, row["notebook_id"], c.position, c.content,
                    chunk_search_text(c.heading, c.content), c.page, c.page_end, c.heading,
                    c.char_start, c.char_end, c.token_estimate,
                )
                for c in chunks
            ],
        )
        conn.execute(
            "UPDATE sources SET status = 'ready', error = NULL, char_count = ?, token_estimate = ?,"
            " page_count = ?, ocr_model = ?, lang_note = ?, doc_lang = ?,"
            " title = CASE WHEN title = url THEN COALESCE(?, title) ELSE title END,"
            " url = COALESCE(?, url), updated_at = ?,"
            " file_path = CASE WHEN ? AND file_path = ? THEN NULL ELSE file_path END"
            " WHERE id = ?",
            (
                len(doc.text), estimate_tokens(doc.text), doc.page_count, doc.meta.get("ocr_model"),
                lang_note(doc.text, doc_lang), doc_lang,
                title_update,
                doc.meta.get("final_url") if row["type"] == "url" else None,
                now_iso(), int(drop_file), row["file_path"], source_id,
            ),
        )
    log.info("Nguồn %s: %d ký tự, %d đoạn", source_id, len(doc.text), len(chunks))
    if drop_file:
        # Cài đặt "không giữ file gốc": chữ đã nằm trong database, bỏ file để đỡ tốn ổ đĩa.
        remove_file_quietly(upload_path(row["file_path"]))
    # Tự đặt tên sổ tay 1 lần duy nhất nếu đây là nguồn đầu tiên và người dùng chưa đổi tên.
    from .autotitle import maybe_autotitle_in_background

    maybe_autotitle_in_background(row["notebook_id"], title_update or row["title"], doc.text)
    # Tìm kiếm theo ý nghĩa: nhúng vector các đoạn mới (nền, qua API; không có key thì bỏ qua).
    from ..retrieval.embedding import embed_in_background

    embed_in_background(row["notebook_id"])
    from ..studio.auto import schedule

    try:
        schedule(row["notebook_id"], source_id)
    except Exception:  # noqa: BLE001
        log.exception("Không xếp được lượt tự chạy mẫu prompt cho nguồn %s", source_id)


def _fail(conn, row, message: str) -> None:
    with conn:
        conn.execute(
            "UPDATE sources SET status = 'error', error = ?, updated_at = ? WHERE id = ?",
            (message, now_iso(), row["id"]),
        )
