"""Tìm kiếm theo ý nghĩa (embedding) - bước "mã hoá" của kiến trúc RAG.

- Mặc định (EMBEDDING_PROVIDER=auto): model chạy NGAY TRÊN MÁY (local_embed.py, multilingual-e5-small,
  384 chiều) - không cần API key, không tốn tiền, tài liệu không rời khỏi máy. Chưa cài được thành
  phần chạy trên máy thì mới dùng API: Gemini (gemini-embedding-2, 768 chiều) hoặc OpenAI
  (text-embedding-3-small, 768 chiều), hãng đầu tiên có key. EMBEDDING_PROVIDER=local | gemini |
  openai để chọn cố định, off để tắt.
- Vector lưu trong SQLite (bảng chunk_vectors, float32, đã chuẩn hoá độ dài 1). Tìm kiếm =
  tích vô hướng với từng vector của các nguồn đang bật: với vài chục nghìn đoạn vẫn nhanh
  (thuần Python + array, không cần numpy).
- Model chạy trên máy chỉ đọc 512 token nên đoạn dài được mã hoá thành VÀI vector (mỗi khúc một
  vector, local_embed.embed_passages), nối liền nhau trong cùng một ô `vector`. Điểm của đoạn =
  khúc khớp câu hỏi nhất. Vector của API (một vector / đoạn) vẫn đọc như cũ.
- Đoạn mới được nhúng NỀN sau khi xử lý nguồn xong; câu hỏi được nhúng lúc hỏi (1 request nhỏ).
  Chưa nhúng xong thì chỉ dùng tìm theo từ khoá - không bao giờ làm chat lỗi.
- Kết quả trộn với BM25 bằng RRF (fusion.py).

Giá tham khảo (11/2026): gemini-embedding-2 $0.20/1M token (miễn phí ở gói free),
text-embedding-3-small $0.02/1M token. Một cuốn sách 300 trang ≈ 150.000 token ≈ $0.003-0.03.
"""

from __future__ import annotations

import array
import asyncio
import logging
import math
import operator
import sqlite3
import threading
from collections.abc import Sequence
from dataclasses import dataclass

import httpx

from ..config import settings
from ..db import connect
from . import local_embed
from .base import Hit, Scope
from .local_embed import LocalEmbedder, LocalEmbedError

log = logging.getLogger("researchbook.embedding")

DIM = 768
BATCH = 64                 # số đoạn mỗi request (Gemini tối đa 100, OpenAI 2048)
MAX_CHARS = 8000           # cắt bớt đoạn quá dài (giới hạn model ~8K token)
MIN_SCORE = 0.25           # bỏ kết quả cosine quá thấp (không liên quan)

DEFAULT_MODELS = {"gemini": "gemini-embedding-2", "openai": "text-embedding-3-small"}
PRICES = {"gemini-embedding-2": 0.20, "gemini-embedding-001": 0.15,
          "text-embedding-3-small": 0.02, "text-embedding-3-large": 0.13}
KEY_ENV = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY"}


class EmbeddingError(Exception):
    pass


@dataclass(frozen=True)
class Embedder:
    provider: str
    model: str
    api_key: str
    base_url: str

    @property
    def key(self) -> str:
        """Định danh lưu cùng vector: đổi model/số chiều thì vector cũ không được dùng lẫn."""
        return f"{self.provider}:{self.model}:{DIM}"

    @property
    def price_per_m(self) -> float | None:
        return PRICES.get(self.model)

    # ---- gọi API (đồng bộ: chạy trong luồng nền) -----------------------------------

    def embed(self, texts: Sequence[str], *, query: bool, titles: Sequence[str | None] | None = None,
              client: httpx.Client | None = None) -> tuple[list[list[float]], int]:
        """Trả về (vector đã chuẩn hoá, số token tính phí)."""
        texts = [t[:MAX_CHARS] or " " for t in texts]
        own = client is None
        client = client or httpx.Client(timeout=60)
        try:
            if self.provider == "gemini":
                vectors, tokens = self._gemini(client, texts, query, titles)
            else:
                vectors, tokens = self._openai(client, texts)
        finally:
            if own:
                client.close()
        return [_normalize(v) for v in vectors], tokens

    def _gemini(self, client, texts, query, titles):
        name = f"models/{self.model}"
        v2 = self.model.startswith("gemini-embedding-2")
        reqs = []
        for i, t in enumerate(texts):
            cfg: dict = {"outputDimensionality": DIM}
            if v2:
                # gemini-embedding-2 không nhận taskType: ghi nhiệm vụ ngay trong văn bản.
                title = (titles[i] if titles else None) or "none"
                text = f"task: search result | query: {t}" if query else f"title: {title} | text: {t}"
            else:
                cfg["taskType"] = "RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT"
                text = t
            reqs.append({"model": name, "content": {"parts": [{"text": text}]}, "embedContentConfig": cfg})
        resp = client.post(f"{self.base_url}/v1beta/{name}:batchEmbedContents",
                           headers={"x-goog-api-key": self.api_key}, json={"requests": reqs})
        _raise(resp, "Gemini")
        data = resp.json()
        vectors = [e.get("values") or [] for e in data.get("embeddings") or []]
        tokens = int((data.get("usageMetadata") or {}).get("promptTokenCount") or 0)
        if not tokens:
            tokens = sum(len(t) // 4 + 1 for t in texts)
        return vectors, tokens

    def _openai(self, client, texts):
        resp = client.post(f"{self.base_url}/v1/embeddings",
                           headers={"Authorization": f"Bearer {self.api_key}"},
                           json={"model": self.model, "input": list(texts), "dimensions": DIM})
        _raise(resp, "OpenAI")
        data = resp.json()
        items = sorted(data.get("data") or [], key=lambda d: d.get("index", 0))
        return [d.get("embedding") or [] for d in items], int((data.get("usage") or {}).get("prompt_tokens") or 0)


def _raise(resp: httpx.Response, who: str) -> None:
    if resp.status_code < 400:
        return
    # Không đưa nội dung lỗi gốc (có thể lộ một phần key) lên giao diện; chỉ mã HTTP.
    raise EmbeddingError(f"{who} embedding lỗi HTTP {resp.status_code}")


def _normalize(v: Sequence[float]) -> list[float]:
    v = list(v[:DIM])
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def pack(v: Sequence[float]) -> bytes:
    return array.array("f", v).tobytes()


def unpack(b: bytes) -> array.array:
    a = array.array("f")
    a.frombytes(b)
    return a


def get_embedder(env: dict[str, str] | None = None) -> Embedder | LocalEmbedder | None:
    import os

    env = env if env is not None else dict(os.environ)
    choice = settings.embedding_provider
    if choice == "off":
        return None
    if choice in ("auto", "local"):
        # Chạy trên máy: miễn phí, riêng tư, không phụ thuộc hãng AI nào.
        if local_embed.packages_available():
            return LocalEmbedder()
        if choice == "local":
            return None
    order = ["gemini", "openai"] if choice == "auto" else [choice]
    try:  # hãng người dùng đang tắt tạm thì không dùng để nhúng vector
        from ..services.ai_config import load_disabled

        off = load_disabled()
    except Exception:  # noqa: BLE001 - chưa có database (test / lúc khởi động)
        off = set()
    order = [p for p in order if p not in off]
    for p in order:
        key = (env.get(KEY_ENV[p]) or "").strip()
        if not key:
            continue
        model = settings.embedding_model if choice != "auto" and settings.embedding_model else DEFAULT_MODELS[p]
        if choice == "auto" and settings.embedding_model:
            model = settings.embedding_model
        base = (env.get(f"{p.upper()}_BASE_URL") or "").strip().rstrip("/") or (
            "https://generativelanguage.googleapis.com" if p == "gemini" else "https://api.openai.com")
        return Embedder(p, model, key, base)
    return None


# ------------------------------------------------------------------ nhúng nền các đoạn


_lock = threading.Lock()
_running: set[str] = set()


def pending_count(conn: sqlite3.Connection, embedder: Embedder, notebook_id: str | None = None) -> int:
    sql = ("SELECT COUNT(*) FROM chunks c JOIN sources s ON s.id = c.source_id"
           " LEFT JOIN chunk_vectors v ON v.chunk_id = c.id AND v.model = ?"
           " WHERE s.status = 'ready' AND v.chunk_id IS NULL")
    params: list = [embedder.key]
    if notebook_id:
        sql += " AND c.notebook_id = ?"
        params.append(notebook_id)
    return conn.execute(sql, params).fetchone()[0]


def embed_pending(notebook_id: str | None = None, embedder: Embedder | None = None,
                  max_chunks: int = 100_000) -> int:
    """Nhúng các đoạn chưa có vector (chạy trong luồng nền). Trả về số đoạn đã nhúng.

    Lỗi (mạng, hết hạn mức...) chỉ ghi log: lần sau thử tiếp, chat vẫn dùng từ khoá."""
    embedder = embedder or get_embedder()
    if embedder is None:
        return 0
    tag = notebook_id or "*"
    with _lock:
        if tag in _running or "*" in _running:
            return 0
        _running.add(tag)
    done = 0
    local = isinstance(embedder, LocalEmbedder)
    batch = embedder.batch if local else BATCH
    conn = connect()
    try:
        from ..services import budget

        if local:
            if not embedder.prepare():  # tải model lần đầu (~130 MB), lỗi thì thử lại sau
                return 0
            _purge_stale_local(conn, embedder.key)
        elif budget.status(conn).blocked:
            log.info("Bỏ qua nhúng vector: đã vượt ngân sách")
            return 0
        with httpx.Client(timeout=60) as client:
            while done < max_chunks:
                sql = ("SELECT c.id, c.content, c.heading, s.title, c.notebook_id FROM chunks c"
                       " JOIN sources s ON s.id = c.source_id"
                       " LEFT JOIN chunk_vectors v ON v.chunk_id = c.id AND v.model = ?"
                       " WHERE s.status = 'ready' AND v.chunk_id IS NULL")
                params: list = [embedder.key]
                if notebook_id:
                    sql += " AND c.notebook_id = ?"
                    params.append(notebook_id)
                rows = conn.execute(sql + " ORDER BY s.created_at DESC, c.source_id, c.position LIMIT ?",
                                    (*params, batch)).fetchall()
                if not rows:
                    break
                texts = [r["content"] for r in rows]
                # Kèm tiêu đề chương / mục: đoạn "trong chương Bà Năm kể..." tìm được bằng ý nghĩa của chương.
                titles = [" - ".join(x for x in (r["title"], r["heading"]) if x) for r in rows]
                if local:  # mỗi đoạn có thể nhiều vector (mỗi khúc <= 512 token một vector)
                    groups, tokens = embedder.embed_passages(texts, titles)
                    blobs = [b"".join(pack(v) for v in g) for g in groups]
                else:
                    vectors, tokens = embedder.embed(texts, query=False, titles=titles, client=client)
                    blobs = [pack(v) for v in vectors]
                if len(blobs) != len(rows) or not all(blobs):
                    raise EmbeddingError("số vector trả về không khớp")
                with conn:
                    conn.executemany(
                        "INSERT OR REPLACE INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, ?)",
                        [(r["id"], embedder.key, b) for r, b in zip(rows, blobs)],
                    )
                if not local:  # chạy trên máy: miễn phí, không ghi vào nhật ký chi phí
                    cost = round(tokens * embedder.price_per_m / 1e6, 6) if embedder.price_per_m else None
                    budget.record("embedding", notebook_id=rows[0]["notebook_id"], model_id=embedder.key,
                                  provider=embedder.provider,
                                  usage={"input_tokens": tokens, "output_tokens": 0, "cost_usd": cost}, conn=conn)
                done += len(rows)
    except (EmbeddingError, LocalEmbedError, httpx.HTTPError) as exc:
        log.warning("Nhúng vector chưa xong (%d đoạn đã nhúng): %s", done, exc)
    except Exception:  # noqa: BLE001
        log.exception("Lỗi khi nhúng vector")
    finally:
        conn.close()
        with _lock:
            _running.discard(tag)
    if done:
        log.info("Đã nhúng %d đoạn (%s)", done, embedder.key)
    return done


_purged: set[str] = set()


def _purge_stale_local(conn: sqlite3.Connection, key: str) -> None:
    """Xoá vector của các phiên bản mã hoá trên máy CŨ (vd. bản cắt ở 512 token): không bao giờ được dùng
    lại, chỉ tốn chỗ. Vector của API (gemini:/openai:) giữ nguyên để đổi qua lại không phải trả tiền lại.
    Mỗi lần chạy app chỉ làm một lần."""
    if key in _purged:
        return
    with conn:
        n = conn.execute("DELETE FROM chunk_vectors WHERE model LIKE 'local:%' AND model != ?", (key,)).rowcount
    _purged.add(key)
    if n:
        log.info("Đã xoá %d vector của phiên bản mã hoá cũ; các đoạn sẽ được mã hoá lại ở nền", n)


def embed_in_background(notebook_id: str | None = None) -> None:
    if get_embedder() is None:
        return
    threading.Thread(target=embed_pending, args=(notebook_id,), daemon=True,
                     name="embedding").start()


# ------------------------------------------------------------------ retriever


class EmbeddingRetriever:
    """Retriever theo ý nghĩa. search() đồng bộ (gọi trong luồng nền như lexical)."""

    name = "semantic"

    def __init__(self, embedder: Embedder | LocalEmbedder):
        self.embedder = embedder
        self.last_tokens = 0

    def search(self, conn: sqlite3.Connection, query: str, scope: Scope, limit: int) -> list[Hit]:
        self.last_tokens = 0
        if not query.strip() or not scope.source_ids:
            return []
        marks = ",".join("?" for _ in scope.source_ids)
        rows = conn.execute(
            f"SELECT v.chunk_id, v.vector FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id"
            f" WHERE v.model = ? AND c.source_id IN ({marks})",
            (self.embedder.key, *scope.source_ids),
        ).fetchall()
        if not rows:
            return []
        local = isinstance(self.embedder, LocalEmbedder)
        if local and not self.embedder.ready():
            return []
        try:
            [qv], self.last_tokens = self.embedder.embed([query], query=True)
        except (EmbeddingError, LocalEmbedError, httpx.HTTPError) as exc:
            log.warning("Không nhúng được câu hỏi, chỉ dùng từ khoá: %s", exc)
            return []
        if not local:
            self._record(scope.notebook_id)
        scored = _cosine_scores(qv, rows)
        scored.sort(reverse=True)
        return [Hit(cid, round(s, 4), {"cosine": round(s, 4)}) for s, cid in scored[:limit]]

    def _record(self, notebook_id: str) -> None:
        from ..services import budget

        price = self.embedder.price_per_m
        cost = round(self.last_tokens * price / 1e6, 8) if price else None
        try:
            budget.record("embedding", notebook_id=notebook_id, model_id=self.embedder.key,
                          provider=self.embedder.provider,
                          usage={"input_tokens": self.last_tokens, "output_tokens": 0, "cost_usd": cost})
        except Exception:  # noqa: BLE001 - ghi nhật ký chi phí không được làm hỏng tìm kiếm
            log.debug("Không ghi được chi phí embedding", exc_info=True)


def _cosine_scores(qv: Sequence[float], rows: Sequence[sqlite3.Row]) -> list[tuple[float, int]]:
    """Tích vô hướng (= cosine vì đã chuẩn hoá) giữa câu hỏi và từng đoạn. Một ô có thể chứa nhiều vector
    nối liền (mỗi khúc của đoạn dài một vector): điểm của đoạn = khúc cao nhất. Có numpy thì tính cả mảng
    một lần (nhanh hơn nhiều với hàng chục nghìn đoạn), không thì thuần Python."""
    dim = len(qv)
    size = dim * 4
    if not dim:
        return []
    try:
        import numpy as np  # noqa: PLC0415
    except ImportError:
        np = None  # type: ignore[assignment]
    if np is not None:
        blobs = [r["vector"] for r in rows]
        ok = [i for i, b in enumerate(blobs) if b and len(b) % size == 0]
        if not ok:
            return []
        counts = np.fromiter((len(blobs[i]) // size for i in ok), dtype=np.int64, count=len(ok))
        mat = np.frombuffer(b"".join(blobs[i] for i in ok), dtype=np.float32).reshape(-1, dim)
        sims = mat @ np.asarray(qv, dtype=np.float32)
        starts = np.concatenate(([0], np.cumsum(counts)[:-1]))
        best = np.maximum.reduceat(sims, starts)
        return [(float(best[j]), rows[i]["chunk_id"]) for j, i in enumerate(ok) if best[j] >= MIN_SCORE]
    q = array.array("f", qv)
    mul = operator.mul
    scored = []
    for r in rows:
        b = r["vector"]
        if not b or len(b) % size:
            continue
        v = unpack(b)
        s = max(sum(map(mul, q, v[k:k + dim])) for k in range(0, len(v), dim))
        if s >= MIN_SCORE:
            scored.append((s, r["chunk_id"]))
    return scored

def index_status(conn: sqlite3.Connection, notebook_id: str) -> dict:
    """Trạng thái "mã hoá" (chỉ mục theo ý nghĩa) của các nguồn đang có trong notebook - cho giao diện."""
    embedder = get_embedder()
    total = conn.execute(
        "SELECT COUNT(*) FROM chunks c JOIN sources s ON s.id = c.source_id"
        " WHERE c.notebook_id = ? AND s.status = 'ready'", (notebook_id,)).fetchone()[0]
    out: dict = {"enabled": embedder is not None, "provider": None, "label": None, "total": total,
                 "embedded": 0, "phase": "off", "downloaded": 0, "download_total": 0, "message": None}
    if embedder is None:
        if settings.embedding_provider in ("auto", "local") and not local_embed.packages_available():
            out["message"] = ("AI đang tìm theo từ khoá vì chưa cài bộ đọc hiểu chạy trên máy. Hãy bấm \"Cập nhật "
                              "bản mới\" hoặc chạy lại start.bat để tự cài.")
        return out
    local = isinstance(embedder, LocalEmbedder)
    out["provider"] = embedder.provider
    out["label"] = local_embed.LABEL if local else f"{embedder.model} (API {embedder.provider})"
    if local and not local_embed.model_ready():
        st = local_embed.state()
        out.update(phase="error" if st["phase"] == "error" else "downloading", downloaded=st["downloaded"],
                   download_total=local_embed.DOWNLOAD_SIZE, message=st["message"])
        return out
    out["embedded"] = total - pending_count(conn, embedder, notebook_id) if total else 0
    out["phase"] = "ready" if out["embedded"] >= total else "indexing"
    return out

async def embed_query_async(embedder: Embedder, text: str) -> list[float]:
    vectors, _ = await asyncio.to_thread(embedder.embed, [text], query=True)
    return vectors[0]


__all__ = ["DIM", "Embedder", "EmbeddingRetriever", "embed_in_background", "embed_pending",
           "get_embedder", "index_status", "pending_count"]
