"""Danh sách retriever được dùng mặc định.

- "lexical": từ khoá (FTS5/BM25, hiểu tiếng Việt có/không dấu) - luôn có.
- "semantic": theo ý nghĩa (embedding chạy trên máy, hoặc qua API Gemini/OpenAI) - khi
  EMBEDDING_PROVIDER khác "off". Đoạn chưa được nhúng thì chỉ tìm được bằng từ khoá.
retrieve() trộn kết quả bằng RRF (fusion.py).
"""

from __future__ import annotations

from .base import Retriever
from .embedding import EmbeddingRetriever, get_embedder
from .lexical import LexicalRetriever


def default_retrievers() -> list[Retriever]:
    out: list[Retriever] = [LexicalRetriever()]
    embedder = get_embedder()
    if embedder is not None and getattr(embedder, "ready", lambda: True)():
        out.append(EmbeddingRetriever(embedder))
    return out
