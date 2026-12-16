"""Đo chất lượng tìm đoạn (RAG) của một notebook - dùng để so sánh trước / sau khi chỉnh cách tìm.

Chạy trên BẢN SAO database (không bao giờ ghi vào dữ liệu thật):
    backend\\.venv\\Scripts\\python scripts\\eval_retrieval.py --notebook "tên hoặc id" [--n 200] [--embed-local]
                                                              [--rerank voyage:rerank-2.5 --rerank-n 30]

Bộ câu hỏi tự sinh từ chính tài liệu (dùng được cho mọi loại tài liệu, không cần AI viết câu hỏi):
- "câu trích":     một câu nguyên văn lấy ngẫu nhiên trong tài liệu -> đúng = đoạn chứa câu đó;
- "từ khoá thưa":  câu đó bỏ hư từ và bỏ ngẫu nhiên ~40% từ còn lại (khó hơn cho tìm theo từ khoá);
- "theo mục":      tên một chương / mục (>= 3 âm tiết) -> đúng = các đoạn của mục đó.
Chỉ số: Hit@k (đoạn đúng có trong k kết quả đầu), MRR@10, P@10 (tỉ lệ đoạn đúng trong 10 kết quả đầu, cho
"theo mục"). So sánh nhiều cách trộn: chỉ từ khoá, chỉ ý nghĩa, trộn với các ngưỡng / trọng số khác nhau,
và (tuỳ chọn) xếp hạng lại bằng rerank.

Chi phí: câu hỏi được nhúng THEO LÔ bằng bộ đọc hiểu của notebook (bộ qua API: vài nghìn token cho vài trăm
câu); --embed-local nhúng thêm cả notebook bằng bộ chạy trên máy (miễn phí); --rerank gọi API rerank cho
--rerank-n đoạn đầu của mỗi câu hỏi "câu trích" (tốn phí nhỏ, giới hạn bằng --rerank-q).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+|\n+")


def copy_db(src: Path, dst_dir: Path) -> Path:
    """Sao chép an toàn (API backup của SQLite, đọc ở chế độ chỉ đọc) - kể cả khi app đang chạy."""
    dst = dst_dir / "researchbook.db"
    s = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True)
    d = sqlite3.connect(dst)
    s.backup(d)
    s.close()
    d.close()
    return dst


def build_queries(conn, nid: str, n: int, seed: int, stopwords: set[str]) -> list[dict]:
    from app.retrieval.focus import _heading_phrases, tokens  # noqa: PLC0415

    rng = random.Random(seed)
    rows = conn.execute(
        "SELECT c.id, c.content, c.source_id, c.heading FROM chunks c JOIN sources s ON s.id = c.source_id"
        " WHERE c.notebook_id = ? AND s.status = 'ready' AND s.enabled = 1 ORDER BY c.id", (nid,)).fetchall()
    contents = {r["id"]: " ".join(r["content"].split()) for r in rows}
    queries: list[dict] = []
    order = list(rows)
    rng.shuffle(order)
    for r in order:
        if len([q for q in queries if q["kind"] == "câu trích"]) >= n:
            break
        sents = [" ".join(s.split()) for s in _SENT_SPLIT.split(r["content"])]
        sents = [s for s in sents if 10 <= len(s.split()) <= 35 and not s.startswith(("#", "|", "*", "-"))
                 and sum(ch.isalpha() for ch in s) > 0.6 * len(s)]
        if not sents:
            continue
        sent = rng.choice(sents)
        relevant = [cid for cid, text in contents.items() if sent in text]
        if not relevant:
            continue
        queries.append({"kind": "câu trích", "q": sent, "rel": relevant})
        words = [w for w in sent.split() if w.lower().strip(".,;:!?\"'()“”") not in stopwords]
        keep = [w for w in words if rng.random() > 0.4]
        if len(keep) >= 4:
            queries.append({"kind": "từ khoá thưa", "q": " ".join(keep), "rel": relevant})
    # Theo mục: tên chương / mục đủ đặc trưng (>= 3 âm tiết, không tính nhãn số).
    sections: dict[tuple[str, str], list[int]] = {}
    for r in rows:
        if r["heading"]:
            sections.setdefault((r["source_id"], r["heading"]), []).append(r["id"])
    names = []
    for (sid, heading), ids in sections.items():
        phrases = _heading_phrases(heading)
        name = None
        for p in phrases[1:]:
            if not any(t.isdigit() for t in p) and len(p) >= 3:
                name = p
        if name and len(ids) >= 2:
            # lấy lại chữ có dấu của phần tên từ tiêu đề gốc
            parts = re.split(r"\s+[–—-]\s+|:\s+|(?<=\d)\.\s+", heading, maxsplit=1)
            text = parts[-1] if len(parts) == 2 else heading
            if tokens(text) == name:
                names.append({"kind": "theo mục", "q": text, "rel": ids})
    rng.shuffle(names)
    queries += names[: max(10, n // 4)]
    return queries


class SemanticIndex:
    """Toàn bộ vector của một bộ đọc hiểu trong notebook (mỗi đoạn có thể nhiều vector: lấy khúc khớp nhất)."""

    def __init__(self, conn, nid: str, vkey: str, dim: int):
        import numpy as np  # noqa: PLC0415

        rows = [r for r in conn.execute(
            "SELECT v.chunk_id, v.vector FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id"
            " JOIN sources s ON s.id = c.source_id WHERE c.notebook_id = ? AND v.model = ? AND s.status = 'ready'"
            " AND s.enabled = 1", (nid, vkey)) if r[1] and len(r[1]) % (dim * 4) == 0]
        self.np = np
        self.ids = [r[0] for r in rows]
        counts = np.array([len(r[1]) // (dim * 4) for r in rows])
        self.mat = np.frombuffer(b"".join(r[1] for r in rows), dtype=np.float32).reshape(-1, dim)
        self.starts = np.concatenate(([0], np.cumsum(counts)[:-1])) if len(rows) else np.array([], dtype=int)

    def scores(self, qv) -> dict[int, float]:
        np = self.np
        sims = self.mat @ np.asarray(qv, dtype=np.float32)
        best = np.maximum.reduceat(sims, self.starts)
        return {cid: float(v) for cid, v in zip(self.ids, best)}


def metrics(ranked: list[int], rel: list[int], k: int = 10) -> dict[str, float]:
    rel_set = set(rel)
    first = next((i for i, cid in enumerate(ranked[:k]) if cid in rel_set), None)
    return {
        "hit1": float(first == 0),
        "hit5": float(first is not None and first < 5),
        "hit10": float(first is not None),
        "mrr": 1.0 / (first + 1) if first is not None else 0.0,
        "p10": sum(1 for cid in ranked[:10] if cid in rel_set) / min(10, max(1, len(rel_set))),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Đo chất lượng tìm đoạn của một notebook (trên bản sao dữ liệu)")
    ap.add_argument("--notebook", required=True, help="id hoặc một phần tên notebook")
    ap.add_argument("--db", default=str(ROOT / "data" / "researchbook.db"))
    ap.add_argument("--env", default=str(BACKEND / ".env"), help="file .env để đọc key (chỉ đọc)")
    ap.add_argument("--n", type=int, default=150, help="số câu trích")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--embed-local", action="store_true", help="nhúng notebook bằng bộ chạy trên máy (miễn phí)")
    ap.add_argument("--embedder", help="chỉ đo bộ có định danh vector này (mặc định: mọi bộ đã đọc xong)")
    ap.add_argument("--reembed", action="append", default=[],
                    help="định danh vector (vd. voyage:voyage-context-4:1024): đọc lại notebook theo cách mã hoá "
                         "hiện tại (TỐN PHÍ nếu là API) - vector cũ được xoá sau khi đọc xong")
    ap.add_argument("--compare-titles", metavar="SPEC",
                    help="vd. openai:text-embedding-3-small: đọc notebook HAI lần (tiêu đề ngắn / đường dẫn đầy đủ) "
                         "để so (TỐN PHÍ nếu là API)")
    ap.add_argument("--rerank", help="vd. voyage:rerank-2.5 - xếp hạng lại (tốn phí nhỏ)")
    ap.add_argument("--rerank-n", type=int, default=30, help="số đoạn đầu đưa vào rerank")
    ap.add_argument("--rerank-q", type=int, default=40, help="số câu hỏi được rerank (giới hạn chi phí)")
    ap.add_argument("--keep", help="giữ thư mục bản sao ở đây (để đo tiếp sau khi chỉnh)")
    ap.add_argument("--json", help="ghi kết quả ra file JSON")
    args = ap.parse_args()

    work = Path(args.keep) if args.keep else Path(tempfile.mkdtemp(prefix="rb-eval-"))
    work.mkdir(parents=True, exist_ok=True)
    if not (work / "researchbook.db").exists():
        copy_db(Path(args.db), work)
    os.environ["DATA_DIR"] = str(work)
    os.environ["ENV_FILE"] = str(Path(args.env))
    os.environ.setdefault("EMBEDDING_PROVIDER", "auto")
    sys.path.insert(0, str(BACKEND))

    from app.db import connect, migrate  # noqa: PLC0415
    from app.retrieval import choice  # noqa: PLC0415
    from app.retrieval.base import Hit, Scope  # noqa: PLC0415
    from app.retrieval.embedding import embed_pending, split_key  # noqa: PLC0415
    from app.retrieval.fusion import fuse  # noqa: PLC0415
    from app.retrieval.lexical import LexicalRetriever  # noqa: PLC0415
    from app.retrieval.local_embed import LocalEmbedder  # noqa: PLC0415
    from app.retrieval.service import SEMANTIC_FUSE_TOP  # noqa: PLC0415
    from app.services.vi_text import STOPWORDS  # noqa: PLC0415

    migrate()
    conn = connect()
    nb = conn.execute("SELECT id, title FROM notebooks WHERE id = ? OR title LIKE ?",
                      (args.notebook, f"%{args.notebook}%")).fetchone()
    if nb is None:
        print("Không tìm thấy notebook.")
        return 1
    nid = nb["id"]
    if args.embed_local:
        n = embed_pending(nid, LocalEmbedder())
        print(f"Đã nhúng {n} đoạn bằng bộ chạy trên máy.")
    if args.compare_titles:
        from app.retrieval import embedding as emb_mod  # noqa: PLC0415

        emb = choice.make(args.compare_titles)
        if emb is None:
            print(f"Không dùng được {args.compare_titles} (thiếu key?)")
        else:
            emb_mod._purge_old_versions = lambda *a, **k: None  # giữ cả hai bản để so
            real_titles = emb_mod.chunk_titles
            for style, tag in (("short", "ts"), ("none", "tn"), ("full", None)):
                emb_mod.CHUNK_TITLE_STYLE = "full" if style == "full" else "short"
                emb_mod.chunk_titles = ((lambda c, rows, cache=None: [None] * len(rows)) if style == "none"
                                        else real_titles)
                key = emb.key + (f":{tag}" if tag else "")
                if conn.execute("SELECT 1 FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id"
                                " WHERE v.model = ? AND c.notebook_id = ? LIMIT 1", (key, nid)).fetchone():
                    continue  # đã đọc ở lần chạy trước
                def rename(old: str, new: str) -> None:
                    with conn:
                        conn.execute("UPDATE chunk_vectors SET model = ? WHERE model = ? AND chunk_id IN"
                                     " (SELECT id FROM chunks WHERE notebook_id = ?)", (new, old, nid))

                park = emb.key + ":park"
                if tag:  # cất tạm vector đang mang định danh hiện tại (kiểu khác) để đọc lại từ đầu
                    rename(emb.key, park)
                t0 = time.time()
                n = embed_pending(nid, emb)
                if tag:
                    rename(emb.key, key)
                    rename(park, emb.key)
                print(f"Đọc {n} đoạn bằng {emb.key} (tiêu đề {style}): {time.time() - t0:.0f}s")
            emb_mod.CHUNK_TITLE_STYLE = "short"
            emb_mod.chunk_titles = real_titles
    for vkey in args.reembed:
        emb = choice.from_vector_key(vkey)
        if emb is None:
            print(f"Không dùng được {vkey} (thiếu key?)")
            continue
        with conn:  # vector hiện có -> bản cũ (":r1"), rồi đọc lại theo cách mã hoá hiện tại
            conn.execute("UPDATE chunk_vectors SET model = ? WHERE model = ? AND chunk_id IN"
                         " (SELECT id FROM chunks WHERE notebook_id = ?)", (vkey + ":r1", vkey, nid))
        t0 = time.time()
        before = conn.execute("SELECT COALESCE(SUM(input_tokens), 0) FROM usage_log WHERE model_id = ?",
                              (vkey,)).fetchone()[0]
        n = embed_pending(nid, emb)
        spent = conn.execute("SELECT COALESCE(SUM(input_tokens), 0) FROM usage_log WHERE model_id = ?",
                             (vkey,)).fetchone()[0] - before
        print(f"Đọc lại {n} đoạn bằng {vkey}: {time.time() - t0:.0f}s, {spent} token")
    src_ids = tuple(r[0] for r in conn.execute(
        "SELECT id FROM sources WHERE notebook_id = ? AND status = 'ready' AND enabled = 1", (nid,)))
    scope = Scope(nid, src_ids)
    total = conn.execute("SELECT COUNT(*) FROM chunks WHERE notebook_id = ?", (nid,)).fetchone()[0]

    queries = build_queries(conn, nid, args.n, args.seed, set(STOPWORDS))
    kinds = sorted({q["kind"] for q in queries})
    counts = ", ".join(f"{k}: {sum(1 for q in queries if q['kind'] == k)}" for k in kinds)
    print(f"Notebook: {nb['title']} | {total} đoạn | {len(queries)} câu hỏi ({counts})")

    # Các bộ đọc hiểu đã đọc xong notebook này (và còn dùng được để nhúng câu hỏi).
    have = dict(conn.execute(
        "SELECT v.model, COUNT(*) FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id WHERE c.notebook_id = ?"
        " GROUP BY v.model", (nid,)).fetchall())
    embedders = []
    for vkey, cnt in have.items():
        if args.embedder and vkey != args.embedder:
            continue
        if cnt < total * 0.95:
            continue
        emb = choice.from_vector_key(vkey)
        if emb is not None:
            embedders.append((vkey, emb))
    lex = LexicalRetriever()
    t0 = time.time()
    lex_results = [lex.search(conn, q["q"], scope, 100) for q in queries]
    print(f"Tìm theo từ khoá: {time.time() - t0:.1f}s")

    results: dict[str, dict] = {}

    def score(name: str, ranked_lists: list[list[int]]) -> None:
        by_kind: dict[str, dict[str, float]] = {}
        for q, ranked in zip(queries, ranked_lists):
            m = metrics(ranked, q["rel"])
            agg = by_kind.setdefault(q["kind"], {"n": 0})
            agg["n"] += 1
            for k, v in m.items():
                agg[k] = agg.get(k, 0.0) + v
        for agg in by_kind.values():
            for k in list(agg):
                if k != "n":
                    agg[k] = round(agg[k] / agg["n"], 3)
        results[name] = by_kind

    score("chỉ từ khoá", [[h.chunk_id for h in hits] for hits in lex_results])

    sem_cache: dict[str, list[dict[int, float]]] = {}
    for vkey, emb in embedders:
        index = SemanticIndex(conn, nid, vkey, emb.dim)
        texts = [q["q"] for q in queries]
        t0 = time.time()
        cache_file = work / "query_vectors.json"
        cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}
        # Câu hỏi mã hoá như nhau ở mọi phiên bản của cùng model: dùng chung bộ nhớ đệm (bỏ nhãn phiên bản).
        parts = split_key(vkey)
        ckey = f"{parts[0]}:{parts[1]}:{parts[2]}" if parts and parts[0] != "local" else vkey.rsplit(":", 1)[0]
        missing = [t for t in texts if f"{ckey}|{t}" not in cache and f"{vkey}|{t}" not in cache]
        batch = 256 if isinstance(emb, LocalEmbedder) else 128
        tokens_used = 0
        for i in range(0, len(missing), batch):  # chỉ nhúng câu chưa có trong bộ nhớ đệm (không gọi API lại)
            v, tk = emb.embed(missing[i:i + batch], query=True)
            cache.update({f"{ckey}|{t}": x for t, x in zip(missing[i:i + batch], v)})
            tokens_used += tk
        if missing:
            cache_file.write_text(json.dumps(cache), encoding="utf-8")
        vecs = [cache.get(f"{ckey}|{t}") or cache[f"{vkey}|{t}"] for t in texts]
        print(f"[{vkey}] nhúng {len(missing)}/{len(texts)} câu hỏi mới: {time.time() - t0:.1f}s, {tokens_used} token")
        sims = [index.scores(v) for v in vecs]
        sem_cache[vkey] = sims
        ranked_sem = [sorted(s, key=lambda c: -s[c])[:100] for s in sims]
        def med(rank: int) -> float:
            vals = sorted(s[r[rank]] for s, r in zip(sims, ranked_sem) if len(r) > rank)
            return vals[len(vals) // 2]
        print(f"   điểm cosine (trung vị) ở hạng 1: {med(0):.3f}, hạng 10: {med(9):.3f}, hạng 30: {med(29):.3f}, "
              f"hạng 100: {med(99):.3f}")
        score(f"{vkey} | chỉ ý nghĩa", ranked_sem)

        def fused(floor_fn, w_sem: float, cap: int = 100) -> list[list[int]]:
            out = []
            for hits, s, ranked in zip(lex_results, sims, ranked_sem):
                top = s[ranked[0]] if ranked else 0.0
                floor = floor_fn(top)
                sem_hits = [Hit(c, s[c]) for c in ranked[:cap] if s[c] > floor]
                f = fuse({"fts": hits, "semantic": sem_hits}, {"semantic": w_sem})
                out.append([h.chunk_id for h in f][:100])
            return out

        score(f"{vkey} | trộn, không giới hạn", fused(lambda top: 0.0, 1.0))
        score(f"{vkey} | trộn, ý nghĩa lấy {SEMANTIC_FUSE_TOP} đầu (đang dùng)",
              fused(lambda top: 0.0, 1.0, SEMANTIC_FUSE_TOP))

        if args.rerank:
            from app.retrieval import rerank as rr  # noqa: PLC0415

            ranker = rr.make(args.rerank)
            if ranker is None:
                print(f"Không dùng được rerank {args.rerank} (thiếu key?)")
            else:
                base = fused(lambda top: 0.0, 1.0, SEMANTIC_FUSE_TOP)
                # Câu hỏi cân bằng giữa các loại (trừ "từ khoá thưa": không giống câu người dùng hỏi thật).
                half = max(1, args.rerank_q // 2)
                picked = []
                for kind in ("câu trích", "theo mục"):
                    picked += [i for i, q in enumerate(queries) if q["kind"] == kind][:half]
                # Nhớ kết quả rerank (chạy lại không tốn phí lần nữa).
                rcache_file = work / "rerank_cache.json"
                rcache = json.loads(rcache_file.read_text(encoding="utf-8")) if rcache_file.exists() else {}
                reranked, spent = [], 0
                for i in picked:
                    cand = base[i][: args.rerank_n]
                    ck = f"{args.rerank}|{queries[i]['q']}|{','.join(map(str, cand))}"
                    if ck not in rcache:
                        docs = rr.documents(conn, cand)  # giống lúc chạy thật: kèm đường dẫn tiêu đề
                        pairs, tk = ranker.rank(queries[i]["q"], [docs[c] for c in cand])
                        spent += tk
                        rcache[ck] = [j for j, _ in pairs]
                    reranked.append([cand[j] for j in rcache[ck]] + base[i][args.rerank_n:])
                rcache_file.write_text(json.dumps(rcache), encoding="utf-8")
                sub = [queries[i] for i in picked]
                saved = queries
                queries = sub  # noqa: PLW2901 - đo trên tập con đã rerank
                score(f"{vkey} | trộn (tập con {len(sub)} câu, trước rerank)", [base[i] for i in picked])
                score(f"{vkey} | trộn + rerank {args.rerank}", reranked)
                queries = saved
                print(f"   rerank: {len(picked)} câu × {args.rerank_n} đoạn, {spent} token")

    print()
    head = f"{'cách tìm':62s} {'loại':13s} {'n':>4s} {'Hit@1':>6s} {'Hit@5':>6s} {'Hit@10':>6s} {'MRR':>6s} {'P@10':>6s}"
    print(head)
    print("-" * len(head))
    for name, by_kind in results.items():
        for kind, m in sorted(by_kind.items()):
            if kind.startswith("_"):
                continue
            print(f"{name[:62]:62s} {kind:13s} {m['n']:4d} {m['hit1']:6.3f} {m['hit5']:6.3f} {m['hit10']:6.3f} "
                  f"{m['mrr']:6.3f} {m['p10']:6.3f}")
    if args.json:
        Path(args.json).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    conn.close()
    if not args.keep:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
