"""Danh sách retriever được dùng mặc định.

- "lexical": từ khoá (FTS5/BM25, hiểu tiếng Việt có/không dấu) - luôn có.
- "semantic": theo ý nghĩa (embedding chạy trên máy, hoặc qua API) - khi EMBEDDING_PROVIDER khác
  "off". Có sổ tay thì dùng bộ đọc hiểu của sổ tay đó (choice.for_notebook: bộ đang chọn, hoặc TẠM
  dùng bộ khác đã đọc được nhiều hơn khi bộ đang chọn chưa đọc xong). Đoạn chưa được nhúng thì chỉ
  tìm được bằng từ khoá.
retrieve() trộn kết quả bằng RRF (fusion.py).
"""

from __future__ import annotations

import sqlite3

from .base import Retriever
from .embedding import EmbeddingRetriever, get_embedder
from .lexical import LexicalRetriever


def default_retrievers(conn: sqlite3.Connection | None = None, notebook_id: str | None = None) -> list[Retriever]:
    out: list[Retriever] = [LexicalRetriever()]
    if conn is not None and notebook_id:
        from .choice import for_notebook

        embedder = for_notebook(conn, notebook_id).searcher
    else:
        embedder = get_embedder()
        if embedder is not None and not getattr(embedder, "ready", lambda: True)():
            embedder = None
    if embedder is not None:
        out.append(EmbeddingRetriever(embedder))
    return out
