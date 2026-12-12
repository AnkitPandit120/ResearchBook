"""Truy xuất ngữ cảnh cho chat. Điểm vào duy nhất: retrieve()."""

from .base import Hit, RetrievalMode, RetrievalResult, RetrievedChunk, Retriever, Scope
from .service import full_budget, resolve_scope, retrieve

__all__ = [
    "Hit",
    "RetrievalMode",
    "RetrievalResult",
    "RetrievedChunk",
    "Retriever",
    "Scope",
    "full_budget",
    "resolve_scope",
    "retrieve",
]
