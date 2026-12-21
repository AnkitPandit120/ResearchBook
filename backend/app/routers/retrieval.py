"""API thử truy xuất (xem chat sẽ gửi những đoạn nào cho AI) và bộ đọc hiểu (embedding) của sổ tay."""

from __future__ import annotations

import sqlite3
from dataclasses import asdict, dataclass

from fastapi import APIRouter, Depends, HTTPException

from ..db import get_db
from ..i18n import tr
from ..retrieval import retrieve
from ..retrieval.base import RetrievedChunk
from ..schemas import (EmbeddingChoice, EmbeddingOption, GlobalSearchHit, GlobalSearchRequest, GlobalSearchResponse,
                       IndexStatus, RetrieveRequest, RetrieveResponse)

router = APIRouter(tags=["retrieval"])


def _notebook_or_404(db: sqlite3.Connection, notebook_id: str) -> None:
    if db.execute("SELECT 1 FROM notebooks WHERE id = ?", (notebook_id,)).fetchone() is None:
        raise HTTPException(404, tr("Không tìm thấy notebook"))


@router.post("/notebooks/{notebook_id}/retrieve", response_model=RetrieveResponse)
def retrieve_endpoint(
    notebook_id: str, body: RetrieveRequest, db: sqlite3.Connection = Depends(get_db)
):
    _notebook_or_404(db, notebook_id)
    result = retrieve(
        db,
        notebook_id,
        body.query,
        mode=body.mode,  # type: ignore[arg-type]
        top_k=body.top_k,
        context_window=body.context_window,
        source_ids=body.source_ids,
        **(_local_only(db, notebook_id) if body.local_only else {}),
    )
    return RetrieveResponse(**asdict(result))


PER_NOTEBOOK_TOP_K = 10


@dataclass
class GlobalHit:
    rank: int
    notebook: sqlite3.Row
    chunk: RetrievedChunk
    url: str | None
    page_label: str | None


@dataclass
class GlobalSearch:
    hits: list[GlobalHit]
    searched: int
    locked: int
    retrievers: list[str]


def global_search(db: sqlite3.Connection, query: str, per_notebook: int) -> GlobalSearch:
    from ..chat.citation_check import load_page_labels, page_range_label

    notebooks = db.execute(
        "SELECT id, title, emoji, password_hash IS NOT NULL AS locked FROM notebooks ORDER BY updated_at DESC"
    ).fetchall()
    hits: list[GlobalHit] = []
    retrievers: set[str] = set()
    searched = 0
    for nb in notebooks:
        if nb["locked"]:
            continue
        sources = {r["id"]: r for r in db.execute(
            "SELECT id, url FROM sources WHERE notebook_id = ? AND status = 'ready' AND enabled = 1", (nb["id"],))}
        if not sources:
            continue
        searched += 1
        result = retrieve(db, nb["id"], query, mode="search", top_k=per_notebook,  # type: ignore[arg-type]
                          **_local_only(db, nb["id"]))
        retrievers.update(result.retrievers)
        labels = load_page_labels(db, {c.source_id for c in result.chunks})
        for rank, c in enumerate(result.chunks[:per_notebook]):
            src = sources.get(c.source_id)
            hits.append(GlobalHit(rank, nb, c, src["url"] if src else None,
                                  page_range_label(c.page, c.page_end, labels.get(c.source_id))))
    hits.sort(key=lambda h: (h.rank, -h.chunk.score))
    return GlobalSearch(hits, searched, sum(1 for n in notebooks if n["locked"]), sorted(retrievers))


@router.post("/search", response_model=GlobalSearchResponse)
def search_all(body: GlobalSearchRequest, db: sqlite3.Connection = Depends(get_db)):
    found = global_search(db, body.query, min(body.top_k, PER_NOTEBOOK_TOP_K))
    results = [
        GlobalSearchHit(
            notebook_id=h.notebook["id"], notebook_title=h.notebook["title"], notebook_emoji=h.notebook["emoji"],
            chunk_id=h.chunk.chunk_id, source_id=h.chunk.source_id, source_title=h.chunk.source_title,
            source_type=h.chunk.source_type, source_url=h.url, page=h.chunk.page, page_end=h.chunk.page_end,
            page_label=h.page_label, heading=h.chunk.heading, content=h.chunk.content, score=h.chunk.score,
        )
        for h in found.hits[:body.top_k]
    ]
    return GlobalSearchResponse(query=body.query, notebooks_searched=found.searched, locked_skipped=found.locked,
                                retrievers=found.retrievers, results=results)


def _local_only(db: sqlite3.Connection, notebook_id: str) -> dict:
    from ..retrieval.embedding import EmbeddingRetriever
    from ..retrieval.local_embed import LocalEmbedder
    from ..retrieval.onnx_models import OnnxEmbedder
    from ..retrieval.registry import default_retrievers

    keep = [r for r in default_retrievers(db, notebook_id)
            if not isinstance(r, EmbeddingRetriever) or isinstance(r.embedder, (LocalEmbedder, OnnxEmbedder))]
    return {"retrievers": keep, "reranker": False}


@router.get("/notebooks/{notebook_id}/index-status", response_model=IndexStatus)
def index_status_endpoint(notebook_id: str, db: sqlite3.Connection = Depends(get_db)):
    """Tiến độ "mã hoá" (chỉ mục tìm theo ý nghĩa) của notebook. Còn đoạn chưa nhúng mà không có lượt
    nào đang chạy thì khởi động một lượt (tự phục hồi sau khi tải model / khởi động lại)."""
    from ..retrieval.embedding import embed_in_background, index_status

    _notebook_or_404(db, notebook_id)
    st = index_status(db, notebook_id)
    if st["enabled"] and st["phase"] in ("indexing", "downloading"):
        embed_in_background(notebook_id)
    return IndexStatus(**st)


@router.get("/notebooks/{notebook_id}/embeddings", response_model=list[EmbeddingOption])
def embedding_options(notebook_id: str, db: sqlite3.Connection = Depends(get_db)):
    """Các bộ đọc hiểu chọn được cho sổ tay: dùng được chưa, đã đọc bao nhiêu đoạn, đọc nốt tốn bao nhiêu."""
    from ..retrieval.choice import options

    _notebook_or_404(db, notebook_id)
    return [EmbeddingOption(**o) for o in options(db, notebook_id)]


@router.put("/notebooks/{notebook_id}/embedding", response_model=IndexStatus)
def set_embedding(notebook_id: str, body: EmbeddingChoice, db: sqlite3.Connection = Depends(get_db)):
    """Đổi bộ đọc hiểu của sổ tay (null = bộ mặc định). Phần bộ cũ đã đọc được giữ lại: đổi về sau
    không phải đọc lại các nguồn không đổi. Bộ mới đọc nền phần còn thiếu."""
    from ..retrieval.choice import ChoiceError, set_choice
    from ..retrieval.embedding import embed_in_background, index_status

    _notebook_or_404(db, notebook_id)
    try:
        set_choice(db, notebook_id, body.embedding)
    except ChoiceError as exc:
        raise HTTPException(422, str(exc)) from exc
    st = index_status(db, notebook_id)
    if st["enabled"] and st["phase"] in ("indexing", "downloading"):
        embed_in_background(notebook_id)
    return IndexStatus(**st)
