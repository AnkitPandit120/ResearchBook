"""Trộn kết quả của nhiều retriever (vd. từ khoá + embedding) thành một danh sách.

Dùng Reciprocal Rank Fusion (RRF): điểm = tổng 1 / (k + thứ hạng). Không cần các
retriever có thang điểm giống nhau, nên ghép BM25 với cosine similarity vẫn ổn.
Với một retriever duy nhất, giữ nguyên thứ tự và điểm gốc của nó.
"""

from __future__ import annotations

from .base import Hit

RRF_K = 60


def fuse(results: dict[str, list[Hit]], weights: dict[str, float] | None = None) -> list[Hit]:
    """results: {tên retriever: danh sách Hit đã sắp xếp}. Trả về Hit với điểm 0..1."""
    non_empty = {name: hits for name, hits in results.items() if hits}
    if not non_empty:
        return []
    if len(non_empty) == 1:
        name, hits = next(iter(non_empty.items()))
        return [
            Hit(h.chunk_id, h.score, {f"{name}.{k}": v for k, v in h.details.items()} | {name: round(h.score, 4)})
            for h in hits
        ]

    weights = weights or {}
    fused: dict[int, float] = {}
    details: dict[int, dict[str, float]] = {}
    for name, hits in non_empty.items():
        w = weights.get(name, 1.0)
        for rank, hit in enumerate(hits, start=1):
            fused[hit.chunk_id] = fused.get(hit.chunk_id, 0.0) + w / (RRF_K + rank)
            d = details.setdefault(hit.chunk_id, {})
            d[name] = round(hit.score, 4)
            d.update({f"{name}.{k}": v for k, v in hit.details.items()})

    top = max(fused.values())
    out = [Hit(cid, score / top, details[cid]) for cid, score in fused.items()]
    out.sort(key=lambda h: (-h.score, h.chunk_id))
    return out
