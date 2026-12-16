"""Tìm kiếm theo ý nghĩa (embedding) - bước "mã hoá" của kiến trúc RAG.

- Mỗi sổ tay chọn bộ đọc hiểu riêng (choice.py): chạy trên máy hoặc API của một hãng. Bộ mặc định
  (EMBEDDING_PROVIDER=auto): model chạy NGAY TRÊN MÁY (local_embed.py, multilingual-e5-small,
  384 chiều) - không cần API key, không tốn tiền, tài liệu không rời khỏi máy. Chưa cài được thành
  phần chạy trên máy thì mới dùng API: Gemini (gemini-embedding-2, 768 chiều) hoặc OpenAI
  (text-embedding-3-small, 768 chiều), hãng đầu tiên có key. EMBEDDING_PROVIDER=local | gemini |
  openai để chọn cố định, off để tắt hẳn.
- Mỗi bộ giữ vector riêng của mình (khoá (đoạn, định danh vector)): đổi bộ qua lại không phải đọc lại
  các nguồn không đổi. Chỉ bộ đang chọn của sổ tay đọc nền; đổi bộ giữa chừng thì lượt đang chạy dừng
  sau lô hiện tại (không trả tiền cho bộ vừa bỏ) và bộ mới đọc tiếp.
- Vector lưu trong SQLite (bảng chunk_vectors, float32, đã chuẩn hoá độ dài 1). Tìm kiếm =
  tích vô hướng với từng vector của các nguồn đang bật: với vài chục nghìn đoạn vẫn nhanh
  (thuần Python + array, không cần numpy).
- Model chạy trên máy chỉ đọc 512 token nên đoạn dài được mã hoá thành VÀI vector (mỗi khúc một
  vector, local_embed.embed_passages), nối liền nhau trong cùng một ô `vector`. Điểm của đoạn =
  khúc khớp câu hỏi nhất. Vector của API (một vector / đoạn) vẫn đọc như cũ.
- Đoạn mới được nhúng NỀN sau khi xử lý nguồn xong; câu hỏi được nhúng lúc hỏi (1 request nhỏ).
  Chưa nhúng xong thì chỉ dùng tìm theo từ khoá - không bao giờ làm chat lỗi.
- Kết quả trộn với BM25 bằng RRF (fusion.py).

Hãng và model: catalog.py (Gemini, OpenAI, OpenRouter, Voyage AI, Cohere, Jina AI). Giá tham khảo
(12/2026): $0.01-0.20 / 1 triệu token. Một cuốn sách 300 trang ≈ 150.000 token ≈ $0.002-0.03.
"""

from __future__ import annotations

import array
import asyncio
import logging
import math
import operator
import sqlite3
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field

import httpx

from ..config import settings
from ..db import connect
from . import local_embed
from .base import Hit, Scope
from .catalog import (CATALOG, DEFAULT_DIM, DEFAULT_MODELS, LOCAL, PROVIDERS, QUERY_INSTRUCTIONS, find_model,
                      provider_label)
from .local_embed import LocalEmbedder, LocalEmbedError

log = logging.getLogger("researchbook.embedding")

DIM = DEFAULT_DIM
BATCH = 64                 # số đoạn mỗi request (Gemini tối đa 100, Cohere 96, OpenAI 2048, Voyage 1000)
MAX_CHARS = 8000           # cắt bớt đoạn quá dài (giới hạn model ~8K token)
MIN_SCORE = 0.25           # bỏ kết quả cosine quá thấp (không liên quan)
RETRIES = 4                # bị giới hạn tốc độ / hãng quá tải: thử lại tối đa chừng này lần cho mỗi lô
# Đọc theo ngữ cảnh: mỗi request là một nhóm đoạn LIỀN NHAU của một nguồn, tối đa chừng này token (ước tính của
# app). Hãng cho tối đa 32K token mỗi request; để dư gấp đôi vì tokenizer của hãng đếm tiếng Việt khác app.
CONTEXT_TOKENS = 16_000
MAX_WAIT = 60              # giây chờ tối đa giữa hai lần thử

PRICES = {m.model: m.price_per_m for m in CATALOG if m.provider != LOCAL}
PRICES.setdefault("gemini-embedding-001", 0.15)
KEY_ENV = {p.id: p.key_env for p in PROVIDERS.values()}


class EmbeddingError(Exception):
    """Lỗi khi gọi API embedding. message = câu tiếng Việt hiện được lên giao diện (không chứa key)."""

    def __init__(self, message: str, status: int | None = None, retry_after: float | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.retry_after = retry_after

    @property
    def retryable(self) -> bool:
        """Đợi một lúc rồi thử lại là có thể được (giới hạn tốc độ, hãng quá tải, mất mạng)."""
        return self.status is None or self.status == 429 or self.status >= 500

    @property
    def auth(self) -> bool:
        return self.status in (401, 402, 403)


@dataclass(frozen=True)
class Embedder:
    provider: str
    model: str
    api_key: str = field(repr=False)  # không bao giờ in key ra log
    base_url: str = ""
    dim: int = DIM

    @property
    def key(self) -> str:
        """Định danh lưu cùng vector: đổi model/số chiều thì vector cũ không được dùng lẫn."""
        return f"{self.provider}:{self.model}:{self.dim}"

    @property
    def price_per_m(self) -> float | None:
        info = find_model(self.provider, self.model)
        return info.price_per_m if info else PRICES.get(self.model)

    @property
    def truncate(self) -> bool:
        info = find_model(self.provider, self.model)
        return bool(info and info.truncate)

    @property
    def who(self) -> str:
        return provider_label(self.provider)

    @property
    def contextual(self) -> bool:
        """Đọc theo ngữ cảnh: đoạn tài liệu phải gửi theo nhóm đoạn liền nhau (embed_groups)."""
        info = find_model(self.provider, self.model)
        return bool(info and info.contextual)

    # ---- gọi API (đồng bộ: chạy trong luồng nền) -----------------------------------

    def embed(self, texts: Sequence[str], *, query: bool, titles: Sequence[str | None] | None = None,
              client: httpx.Client | None = None) -> tuple[list[list[float]], int]:
        """Trả về (vector đã chuẩn hoá, số token tính phí)."""
        texts = [t[:MAX_CHARS] or " " for t in texts]
        call = {"gemini": self._gemini, "openai": self._openai, "openrouter": self._openrouter,
                "voyage": self._voyage, "cohere": self._cohere, "jina": self._jina}.get(self.provider)
        if call is None:
            raise EmbeddingError(f"Chưa hỗ trợ đọc hiểu bằng {self.who}.")
        own = client is None
        client = client or httpx.Client(timeout=60)
        try:
            vectors, tokens = call(client, texts, query, titles)
        except httpx.HTTPError as exc:
            raise EmbeddingError(f"Không kết nối được {self.who} ({type(exc).__name__}).") from exc
        finally:
            if own:
                client.close()
        if not tokens:
            tokens = sum(len(t) // 4 + 1 for t in texts)
        return self._check(vectors, len(texts)), tokens

    def embed_groups(self, groups: Sequence[Sequence[str]], *,
                     client: httpx.Client | None = None) -> tuple[list[list[list[float]]], int]:
        """Đọc theo ngữ cảnh: mỗi nhóm = các đoạn LIỀN NHAU của một tài liệu; vector của mỗi đoạn được tạo cùng
        ngữ cảnh cả nhóm. Trả về (vector của từng đoạn theo từng nhóm, số token tính phí)."""
        groups = [[t[:MAX_CHARS] or " " for t in g] for g in groups]
        call = {"voyage": self._voyage_context, "openrouter": self._openrouter_context}.get(self.provider)
        if call is None or not self.contextual:
            raise EmbeddingError(f"{self.who} không hỗ trợ đọc theo ngữ cảnh với model này.")
        own = client is None
        client = client or httpx.Client(timeout=120)
        try:
            out, tokens = call(client, groups)
        except httpx.HTTPError as exc:
            raise EmbeddingError(f"Không kết nối được {self.who} ({type(exc).__name__}).") from exc
        finally:
            if own:
                client.close()
        if len(out) != len(groups):
            raise EmbeddingError(f"{self.who} trả về {len(out)} nhóm vector cho {len(groups)} nhóm đoạn.")
        if not tokens:
            tokens = sum(len(t) // 4 + 1 for g in groups for t in g)
        return [self._check(vs, len(g)) for vs, g in zip(out, groups)], tokens

    def _check(self, vectors: list[list[float]], expected: int) -> list[list[float]]:
        if len(vectors) != expected:
            raise EmbeddingError(f"{self.who} trả về {len(vectors)} vector cho {expected} đoạn.")
        for v in vectors:  # sai số chiều thì không lưu (tìm kiếm sẽ hỏng âm thầm)
            if len(v) != self.dim and not (self.truncate and len(v) > self.dim):
                raise EmbeddingError(f"{self.who} trả về vector {len(v)} chiều, cần {self.dim} chiều.")
        return [_normalize(v, self.dim) for v in vectors]

    def _bearer(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}

    @staticmethod
    def _documents(texts: Sequence[str], titles: Sequence[str | None] | None) -> list[str]:
        """Kèm tên nguồn + chương / mục ở đầu đoạn: đoạn "trong chương Bà Năm kể..." tìm được bằng ý
        nghĩa của chương (giống bộ chạy trên máy)."""
        return [f"{titles[i]}\n\n{t}" if titles and titles[i] else t for i, t in enumerate(texts)]

    def _post(self, client: httpx.Client, url: str, body: dict, headers: dict[str, str]) -> dict:
        resp = client.post(url, headers=headers, json=body)
        _raise(resp, self.who)
        try:
            return resp.json()
        except ValueError as exc:
            raise EmbeddingError(f"{self.who} trả về dữ liệu không đọc được.") from exc

    def _gemini(self, client, texts, query, titles):
        name = f"models/{self.model}"
        v2 = self.model.startswith("gemini-embedding-2")
        reqs = []
        for i, t in enumerate(texts):
            cfg: dict = {"outputDimensionality": self.dim}
            if v2:
                # gemini-embedding-2 không nhận taskType: ghi nhiệm vụ ngay trong văn bản.
                title = (titles[i] if titles else None) or "none"
                text = f"task: search result | query: {t}" if query else f"title: {title} | text: {t}"
            else:
                cfg["taskType"] = "RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT"
                text = t
            reqs.append({"model": name, "content": {"parts": [{"text": text}]}, "embedContentConfig": cfg})
        data = self._post(client, f"{self.base_url}/v1beta/{name}:batchEmbedContents", {"requests": reqs},
                          {"x-goog-api-key": self.api_key})
        vectors = [e.get("values") or [] for e in data.get("embeddings") or []]
        return vectors, int((data.get("usageMetadata") or {}).get("promptTokenCount") or 0)

    def _openai(self, client, texts, query, titles):
        data = self._post(client, f"{self.base_url}/v1/embeddings",
                          {"model": self.model, "input": list(texts), "dimensions": self.dim}, self._bearer())
        return _data_vectors(data), _usage(data, "prompt_tokens", "total_tokens")

    def _openrouter(self, client, texts, query, titles):
        if query:
            prefix = QUERY_INSTRUCTIONS.get(self.model, "")
            inputs = [prefix + t for t in texts]
        else:
            inputs = self._documents(texts, titles)
        body: dict = {"model": self.model, "input": inputs, "input_type": "query" if query else "document",
                      "encoding_format": "float"}
        if not self.truncate:
            body["dimensions"] = self.dim
        data = self._post(client, f"{self.base_url}/embeddings", body, self._bearer())
        return _data_vectors(data), _usage(data, "prompt_tokens", "total_tokens")

    def _voyage(self, client, texts, query, titles):
        if self.contextual:  # câu hỏi: mỗi câu một "tài liệu" riêng; đoạn: cả lô là một tài liệu liền mạch
            if query:
                out, tokens = self._voyage_context(client, [[t] for t in texts], "query")
                return [g[0] if g else [] for g in out], tokens
            out, tokens = self._voyage_context(client, [self._documents(texts, titles)])
            return out[0] if out else [], tokens
        body = {"model": self.model, "input": list(texts) if query else self._documents(texts, titles),
                "input_type": "query" if query else "document", "output_dimension": self.dim}
        data = self._post(client, f"{self.base_url}/embeddings", body, self._bearer())
        return _data_vectors(data), _usage(data, "total_tokens")

    def _voyage_context(self, client, groups, input_type: str = "document"):
        body = {"model": self.model, "inputs": [list(g) for g in groups], "input_type": input_type,
                "output_dimension": self.dim}
        data = self._post(client, f"{self.base_url}/contextualizedembeddings", body, self._bearer())
        docs = sorted(data.get("data") or [], key=lambda d: d.get("index", 0))
        out = [[c.get("embedding") or [] for c in sorted(d.get("data") or [], key=lambda c: c.get("index", 0))]
               for d in docs]
        return out, _usage(data, "total_tokens")

    def _openrouter_context(self, client, groups):
        body = {"model": self.model, "input": [list(g) for g in groups], "input_type": "document",
                "encoding_format": "float"}
        data = self._post(client, f"{self.base_url}/embeddings", body, self._bearer())
        # OpenRouter trả một danh sách phẳng: "index" đếm qua mọi đoạn, "document_index" = nhóm của đoạn.
        items = sorted(data.get("data") or [], key=lambda d: d.get("index", 0))
        if items and all("document_index" in d for d in items):
            out: list[list[list[float]]] = [[] for _ in groups]
            for d in items:
                k = d.get("document_index")
                if not isinstance(k, int) or not 0 <= k < len(groups):
                    raise EmbeddingError(f"{self.who} trả về vector của nhóm không tồn tại.")
                out[k].append(d.get("embedding") or [])
        else:
            flat = [d.get("embedding") or [] for d in items]
            out, start = [], 0
            for g in groups:
                out.append(flat[start:start + len(g)])
                start += len(g)
        return out, _usage(data, "prompt_tokens", "total_tokens")

    def _cohere(self, client, texts, query, titles):
        body = {"model": self.model, "texts": list(texts) if query else self._documents(texts, titles),
                "input_type": "search_query" if query else "search_document", "embedding_types": ["float"],
                "output_dimension": self.dim}
        data = self._post(client, f"{self.base_url}/v2/embed", body, self._bearer())
        vectors = (data.get("embeddings") or {}).get("float") or []
        billed = ((data.get("meta") or {}).get("billed_units") or {}).get("input_tokens")
        return vectors, int(billed or 0)

    def _jina(self, client, texts, query, titles):
        body = {"model": self.model, "input": list(texts) if query else self._documents(texts, titles),
                "task": "retrieval.query" if query else "retrieval.passage", "dimensions": self.dim}
        data = self._post(client, f"{self.base_url}/embeddings", body, self._bearer())
        return _data_vectors(data), _usage(data, "total_tokens", "prompt_tokens")


def _data_vectors(data: dict) -> list[list[float]]:
    """{"data": [{"index": 0, "embedding": [...]}, ...]} (kiểu OpenAI) -> vector theo đúng thứ tự gửi."""
    items = sorted(data.get("data") or [], key=lambda d: d.get("index", 0))
    return [d.get("embedding") or [] for d in items]


def _usage(data: dict, *names: str) -> int:
    usage = data.get("usage") or {}
    return int(next((usage[n] for n in names if usage.get(n)), 0) or 0)


_STATUS_TEXT = {
    400: "không nhận yêu cầu (HTTP 400) - có thể model đã đổi tên hoặc ngừng",
    401: "từ chối API key (key sai hoặc đã bị thu hồi)",
    402: "báo tài khoản hết tiền hoặc cần thêm phương thức thanh toán",
    403: "không cho key này dùng model đọc hiểu (HTTP 403)",
    404: "không tìm thấy model đọc hiểu này (HTTP 404)",
    429: "báo vượt giới hạn tốc độ hoặc hạn mức (HTTP 429)",
}


def _raise(resp: httpx.Response, who: str) -> None:
    if resp.status_code < 400:
        return
    # Không đưa nội dung lỗi gốc (có thể lộ một phần key) lên giao diện; chỉ mã HTTP.
    code = resp.status_code
    text = _STATUS_TEXT.get(code) or (f"đang lỗi máy chủ (HTTP {code})" if code >= 500 else f"báo lỗi HTTP {code}")
    retry_after = None
    raw = resp.headers.get("retry-after")
    if raw:
        try:
            retry_after = max(0.0, float(raw))
        except ValueError:
            retry_after = None
    raise EmbeddingError(f"{who} {text}.", status=code, retry_after=retry_after)


def _normalize(v: Sequence[float], dim: int = DIM) -> list[float]:
    v = list(v[:dim])
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def pack(v: Sequence[float]) -> bytes:
    return array.array("f", v).tobytes()


def unpack(b: bytes) -> array.array:
    a = array.array("f")
    a.frombytes(b)
    return a


def get_embedder(env: dict[str, str] | None = None) -> Embedder | LocalEmbedder | None:
    """Bộ đọc hiểu MẶC ĐỊNH của ứng dụng (EMBEDDING_PROVIDER). Sổ tay có thể chọn bộ khác: xem
    choice.reader_for() / choice.for_notebook()."""
    from . import choice

    spec = choice.default_spec(env)
    return choice.make(spec, env) if spec else None


# ------------------------------------------------------------------ nhúng nền các đoạn


_lock = threading.Lock()
_running: set[str] = set()   # sổ tay đang được đọc nền
_again: set[str] = set()     # có yêu cầu đọc trong lúc đang chạy (vd. vừa đổi bộ) -> chạy thêm một lượt
# Bộ chạy trên máy dùng hết nhân CPU: hai sổ tay cùng đọc thì xen kẽ từng lô thay vì chạy chồng lên nhau.
_local_compute = threading.Lock()
# Lỗi gần nhất của từng sổ tay (hiện lên giao diện) và thời gian chờ trước khi tự thử lại: key bị từ chối /
# hết tiền thì chờ lâu, lỗi tạm thời thì chờ ngắn - không gọi API liên tục theo nhịp giao diện hỏi trạng thái.
_failures: dict[str, tuple[float, str, float]] = {}   # sổ tay -> (lúc lỗi, thông báo, số giây chờ)
FAIL_COOLDOWN = 60
AUTH_COOLDOWN = 600
_sleep = time.sleep   # test thay bằng hàm không chờ


def last_error(notebook_id: str) -> str | None:
    with _lock:
        item = _failures.get(notebook_id)
    return item[1] if item else None


def clear_errors(notebook_id: str | None = None) -> None:
    """Quên lỗi cũ (vừa đổi key / đổi bộ đọc hiểu): lượt sau thử lại ngay."""
    with _lock:
        if notebook_id is None:
            _failures.clear()
        else:
            _failures.pop(notebook_id, None)


def _cooling_down(notebook_id: str) -> bool:
    with _lock:
        item = _failures.get(notebook_id)
    return item is not None and time.monotonic() - item[0] < item[2]


def pending_count(conn: sqlite3.Connection, embedder: Embedder, notebook_id: str | None = None) -> int:
    sql = ("SELECT COUNT(*) FROM chunks c JOIN sources s ON s.id = c.source_id"
           " LEFT JOIN chunk_vectors v ON v.chunk_id = c.id AND v.model = ?"
           " WHERE s.status = 'ready' AND v.chunk_id IS NULL")
    params: list = [embedder.key]
    if notebook_id:
        sql += " AND c.notebook_id = ?"
        params.append(notebook_id)
    return conn.execute(sql, params).fetchone()[0]


def embed_pending(notebook_id: str | None = None, embedder: Embedder | LocalEmbedder | None = None,
                  max_chunks: int = 100_000) -> int:
    """Nhúng các đoạn chưa có vector của bộ đang chọn (chạy trong luồng nền). Trả về số đoạn đã nhúng.

    notebook_id=None: lần lượt mọi sổ tay, mỗi sổ tay dùng bộ của mình. `embedder` truyền sẵn (test /
    công cụ) thì dùng đúng bộ đó. Lỗi (mạng, hết hạn mức...) chỉ ghi log: lần sau thử tiếp, chat vẫn
    dùng từ khoá."""
    if notebook_id:
        ids = [notebook_id]
    else:
        conn = connect()
        try:
            ids = [r[0] for r in conn.execute(
                "SELECT notebook_id FROM sources WHERE status = 'ready'"
                " GROUP BY notebook_id ORDER BY MAX(created_at) DESC").fetchall()]
        finally:
            conn.close()
    done = 0
    for nid in ids:
        if done >= max_chunks:
            break
        done += _embed_notebook(nid, embedder, max_chunks - done)
    return done


def _embed_notebook(notebook_id: str, given: Embedder | LocalEmbedder | None, max_chunks: int) -> int:
    if given is None and _cooling_down(notebook_id):
        return 0
    with _lock:
        if notebook_id in _running:  # đang có lượt chạy: nhờ lượt đó chạy thêm một vòng khi xong
            _again.add(notebook_id)
            return 0
        _running.add(notebook_id)
    done = 0
    try:
        while True:
            n, switched = _embed_once(notebook_id, given, max_chunks - done)
            done += n
            with _lock:
                rerun = (switched or notebook_id in _again) and given is None and done < max_chunks
                _again.discard(notebook_id)
                if not rerun:
                    _running.discard(notebook_id)
                    return done
    except BaseException:
        with _lock:
            _running.discard(notebook_id)
            _again.discard(notebook_id)
        raise


def _embed_once(notebook_id: str, given: Embedder | LocalEmbedder | None, max_chunks: int) -> tuple[int, bool]:
    """Một lượt đọc của bộ đang chọn. Trả về (số đoạn đã nhúng, True nếu dừng vì sổ tay vừa đổi bộ)."""
    from . import choice
    from ..services import budget

    done = 0
    conn = connect()
    embedder = given
    try:
        if embedder is None:
            embedder = choice.reader_for(conn, notebook_id).reader
            if embedder is None:
                return 0, False
        local = isinstance(embedder, LocalEmbedder)
        batch = embedder.batch if local else BATCH
        attempt = 0
        if local:
            if not embedder.prepare():  # tải model lần đầu (~130 MB), lỗi thì thử lại sau
                return 0, False
            _purge_stale_local(conn, embedder.key)
        with httpx.Client(timeout=60) as client:
            while done < max_chunks:
                if given is None:
                    now = choice.reader_for(conn, notebook_id).reader
                    if now is None or now.key != embedder.key:
                        log.info("Sổ tay vừa đổi bộ đọc hiểu: dừng %s sau %d đoạn", embedder.key, done)
                        return done, True
                if not local and budget.status(conn).blocked:
                    log.info("Bỏ qua nhúng vector: đã vượt ngân sách")
                    break
                contextual = not local and embedder.contextual
                if contextual:  # đọc theo ngữ cảnh: một nhóm đoạn liền nhau của một nguồn
                    rows, texts = _next_context_group(conn, notebook_id, embedder.key)
                    titles = None
                else:
                    rows = conn.execute(
                        "SELECT c.id, c.content, c.heading, s.title FROM chunks c"
                        " JOIN sources s ON s.id = c.source_id"
                        " LEFT JOIN chunk_vectors v ON v.chunk_id = c.id AND v.model = ?"
                        " WHERE s.status = 'ready' AND v.chunk_id IS NULL AND c.notebook_id = ?"
                        " ORDER BY s.created_at DESC, c.source_id, c.position LIMIT ?",
                        (embedder.key, notebook_id, min(batch, max_chunks - done))).fetchall()
                    texts = [r["content"] for r in rows]
                    # Kèm tiêu đề chương / mục: đoạn "trong chương Bà Năm kể..." tìm được bằng ý nghĩa của chương.
                    titles = [" - ".join(x for x in (r["title"], r["heading"]) if x) for r in rows]
                if not rows:
                    break
                if local:  # mỗi đoạn có thể nhiều vector (mỗi khúc <= 512 token một vector)
                    with _local_compute:
                        groups, tokens = embedder.embed_passages(texts, titles)
                    blobs = [b"".join(pack(v) for v in g) for g in groups]
                else:
                    try:
                        if contextual:
                            [vectors], tokens = embedder.embed_groups([texts], client=client)
                        else:
                            vectors, tokens = embedder.embed(texts, query=False, titles=titles, client=client)
                    except EmbeddingError as exc:
                        if not exc.retryable or attempt >= RETRIES:
                            raise
                        # Giới hạn tốc độ / hãng quá tải / rớt mạng: chờ rồi thử lại; bị 429 thì gửi lô nhỏ
                        # hơn (tài khoản miễn phí thường bị giới hạn số token mỗi phút).
                        attempt += 1
                        if exc.status == 429 and not contextual:
                            batch = max(1, len(rows) // 2)
                        wait = exc.retry_after if exc.retry_after is not None else 5 * 2 ** (attempt - 1)
                        log.info("%s Chờ %.0f giây rồi thử lại (lần %d)", exc.message, min(wait, MAX_WAIT), attempt)
                        _sleep(min(wait, MAX_WAIT))
                        continue
                    attempt = 0
                    blobs = [pack(v) for v in vectors]
                if len(blobs) != len(rows) or not all(blobs):
                    raise EmbeddingError("số vector trả về không khớp")
                with conn:
                    conn.executemany(
                        "INSERT OR REPLACE INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, ?)",
                        [(r["id"], embedder.key, b) for r, b in zip(rows, blobs)],
                    )
                if not local:  # chạy trên máy: miễn phí, không ghi vào nhật ký chi phí
                    price = embedder.price_per_m
                    cost = round(tokens * price / 1e6, 6) if price is not None else None
                    budget.record("embedding", notebook_id=notebook_id, model_id=embedder.key,
                                  provider=embedder.provider,
                                  usage={"input_tokens": tokens, "output_tokens": 0, "cost_usd": cost}, conn=conn)
                done += len(rows)
                clear_errors(notebook_id)
    except EmbeddingError as exc:
        log.warning("Nhúng vector chưa xong (%d đoạn đã nhúng): %s", done, exc.message)
        with _lock:
            _failures[notebook_id] = (time.monotonic(), exc.message, AUTH_COOLDOWN if exc.auth else FAIL_COOLDOWN)
    except (LocalEmbedError, httpx.HTTPError) as exc:
        log.warning("Nhúng vector chưa xong (%d đoạn đã nhúng): %s", done, exc)
    except Exception:  # noqa: BLE001
        log.exception("Lỗi khi nhúng vector")
    finally:
        conn.close()
    if done and embedder is not None:
        log.info("Đã nhúng %d đoạn (%s)", done, embedder.key)
    return done, False


def _next_context_group(conn: sqlite3.Connection, notebook_id: str, vkey: str) -> tuple[list[sqlite3.Row], list[str]]:
    """Nhóm đoạn kế tiếp cần đọc theo ngữ cảnh: các đoạn LIỀN NHAU của một nguồn, tối đa CONTEXT_TOKENS.

    Nguồn được chia thành các nhóm cố định (cùng cách chia ở mọi lượt), nhóm đầu tiên còn đoạn chưa đọc được gửi
    đi trọn vẹn - kể cả đoạn đã đọc trong nhóm (đọc dở vì lỗi) để mọi đoạn có cùng ngữ cảnh. Phần chồng lấn
    giữa hai đoạn liền nhau được cắt khỏi đoạn sau (không lặp chữ trong ngữ cảnh); tên nguồn đứng đầu nhóm."""
    first = conn.execute(
        "SELECT c.source_id FROM chunks c JOIN sources s ON s.id = c.source_id"
        " LEFT JOIN chunk_vectors v ON v.chunk_id = c.id AND v.model = ?"
        " WHERE s.status = 'ready' AND v.chunk_id IS NULL AND c.notebook_id = ?"
        " ORDER BY s.created_at DESC, c.source_id, c.position LIMIT 1", (vkey, notebook_id)).fetchone()
    if first is None:
        return [], []
    rows = conn.execute(
        "SELECT c.id, c.content, c.position, c.char_start, c.char_end, c.token_estimate, s.title,"
        " v.chunk_id IS NOT NULL AS done FROM chunks c JOIN sources s ON s.id = c.source_id"
        " LEFT JOIN chunk_vectors v ON v.chunk_id = c.id AND v.model = ?"
        " WHERE c.source_id = ? ORDER BY c.position", (vkey, first["source_id"])).fetchall()
    groups: list[list[sqlite3.Row]] = []
    size = 0
    for r in rows:
        t = r["token_estimate"] or len(r["content"]) // 4 + 1
        if not groups or (size + t > CONTEXT_TOKENS and groups[-1]):
            groups.append([])
            size = 0
        groups[-1].append(r)
        size += t
    group = next((g for g in groups if any(not r["done"] for r in g)), [])
    texts = []
    for i, r in enumerate(group):
        text = r["content"]
        prev = group[i - 1] if i else None
        if prev is not None and r["position"] == prev["position"] + 1 and r["char_start"] < prev["char_end"]:
            rest = text[prev["char_end"] - r["char_start"]:].lstrip()
            text = rest or text  # đoạn nằm gọn trong đoạn trước (hiếm): giữ nguyên
        if i == 0 and r["title"]:
            text = f"{r['title']}\n\n{text}"
        texts.append(text)
    return group, texts


_purged: set[str] = set()


def _purge_stale_local(conn: sqlite3.Connection, key: str) -> None:
    """Xoá vector của các phiên bản mã hoá trên máy CŨ (vd. bản cắt ở 512 token): không bao giờ được dùng
    lại, chỉ tốn chỗ. Vector của API (gemini:/openai:...) giữ nguyên để đổi qua lại không phải trả tiền lại.
    Mỗi lần chạy app chỉ làm một lần."""
    if key in _purged:
        return
    with conn:
        n = conn.execute("DELETE FROM chunk_vectors WHERE model LIKE 'local:%' AND model != ?", (key,)).rowcount
    _purged.add(key)
    if n:
        log.info("Đã xoá %d vector của phiên bản mã hoá cũ; các đoạn sẽ được mã hoá lại ở nền", n)


def embed_in_background(notebook_id: str | None = None) -> None:
    """Đọc nền các đoạn còn thiếu bằng bộ đang chọn của sổ tay (None = mọi sổ tay)."""
    if settings.embedding_provider == "off":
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
    """Trạng thái "đọc hiểu" (chỉ mục theo ý nghĩa) của các nguồn đang có trong sổ tay - cho giao diện.

    embedding = bộ sổ tay đang dùng; search_label = bộ đang TẠM dùng để tìm khi bộ đang chọn chưa đọc xong."""
    from . import choice

    nb = choice.for_notebook(conn, notebook_id)
    embedder = nb.reader
    total = choice.coverage(conn, notebook_id)[0] if settings.embedding_provider == "off" else nb.total
    out: dict = {"enabled": embedder is not None, "provider": None, "label": None, "total": total,
                 "embedded": 0, "phase": "off", "downloaded": 0, "download_total": 0, "message": None,
                 "embedding": nb.spec, "search_label": None}
    if nb.searcher is not None and (embedder is None or nb.searcher.key != embedder.key):
        out["search_label"] = choice.embedder_label(nb.searcher)
    if embedder is None:
        if nb.unavailable:
            out["message"] = f"{nb.unavailable} AI đang tìm theo từ khoá."
        elif settings.embedding_provider in ("auto", "local") and not local_embed.packages_available():
            out["message"] = ("AI đang tìm theo từ khoá vì chưa cài bộ đọc hiểu chạy trên máy. Hãy bấm \"Cập nhật "
                              "bản mới\" hoặc chạy lại start.bat để tự cài.")
        return out
    local = isinstance(embedder, LocalEmbedder)
    out["provider"] = embedder.provider
    out["label"] = choice.embedder_label(embedder)
    if nb.unavailable:
        out["message"] = f"{nb.unavailable} Sổ tay đang dùng {out['label']} thay."
    if local and not local_embed.model_ready():
        st = local_embed.state()
        out.update(phase="error" if st["phase"] == "error" else "downloading", downloaded=st["downloaded"],
                   download_total=local_embed.DOWNLOAD_SIZE, message=st["message"] or out["message"])
        return out
    out["embedded"] = nb.embedded(embedder)
    out["phase"] = "ready" if out["embedded"] >= total else "indexing"
    err = last_error(notebook_id) if out["phase"] == "indexing" else None
    if err:
        out["message"] = f"Chưa đọc tiếp được: {err} Sẽ tự thử lại sau."
    return out


async def embed_query_async(embedder: Embedder, text: str) -> list[float]:
    vectors, _ = await asyncio.to_thread(embedder.embed, [text], query=True)
    return vectors[0]


__all__ = ["DIM", "Embedder", "EmbeddingError", "EmbeddingRetriever", "clear_errors", "embed_in_background",
           "embed_pending", "get_embedder", "index_status", "last_error", "pending_count"]
