"""Đo chất lượng tìm theo từ khoá cho tiếng Tây Ban Nha / tiếng Trung (không gọi AI, không cần key, vài giây).

Chạy (trong thư mục ResearchBook):
    backend\\.venv\\Scripts\\python -X utf8 scripts\\eval_search_es_zh.py [--show-misses]

Tài liệu + câu hỏi: backend/tests/corpus_es_zh.py (và corpus_multilang.py cho Việt / Anh / Pháp).
- Từ khoá: Hit@1 / Hit@5 / MRR của LexicalRetriever, mỗi thứ tiếng một notebook ("đơn") và cả năm thứ tiếng chung một
  notebook ("trộn 5": nhiễu từ tài liệu tiếng khác - cũng là phép thử Việt / Anh / Pháp không bị hỏng khi notebook có
  tài liệu Tây Ban Nha / Trung). Đoạn nhỏ (~60 token, tiếng Trung ~35) để mỗi ý một đoạn.
- Đọc trọn chương / phần (focus.find_focus): tỉ lệ câu hỏi gọi tên phần ra đúng các mục, mỗi tài liệu một notebook;
  "chéo" = hỏi bằng tiếng này về tài liệu tiếng khác ("chapter 2" với "第二章", "第二章" với "Capítulo 2").
- Dung lượng: số byte search_text và chỉ mục FTS (bảng *_data) của mỗi thứ tiếng, mỗi thứ tiếng một database riêng.

AN TOÀN: DATA_DIR và ENV_FILE được đặt về thư mục tạm TRƯỚC khi import app; script tự kiểm tra lại đường dẫn database
và từ chối chạy nếu app đã được import trước đó (database thật data/researchbook.db không bao giờ bị đụng tới).
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "tests"))
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--show-misses", action="store_true")
    args = ap.parse_args()

    if any(m == "app" or m.startswith("app.") for m in sys.modules):
        # app đã đọc DATA_DIR thật: chạy tiếp sẽ ghi notebook thử vào database thật.
        raise SystemExit("app đã được import trước khi đặt DATA_DIR tạm - không chạy.")
    tmp = tempfile.mkdtemp(prefix="rb-eval-eszh-")
    os.environ["DATA_DIR"] = tmp
    os.environ["ENV_FILE"] = os.path.join(tmp, "eval.env")
    os.environ["EMBEDDING_PROVIDER"] = "off"

    import corpus_es_zh as Z  # noqa: PLC0415
    import corpus_multilang as C  # noqa: PLC0415

    from app import db  # noqa: PLC0415
    from app.config import settings  # noqa: PLC0415

    if Path(tmp).resolve() not in Path(settings.db_path).resolve().parents:
        raise SystemExit(f"database không nằm trong thư mục tạm ({settings.db_path}) - không chạy.")

    from app.retrieval import focus  # noqa: PLC0415
    from app.retrieval.base import Scope  # noqa: PLC0415
    from app.retrieval.lexical import LexicalRetriever  # noqa: PLC0415
    from app.services import chunker  # noqa: PLC0415
    from app.services.vi_text import chunk_search_text  # noqa: PLC0415

    db.migrate()
    conn = db.connect()
    chunker.HEADING_FLUSH_TOKENS = 1  # mỗi tiêu đề mở đoạn mới (đoạn nhỏ)
    zh_names = set(Z.ZH_DOCS)

    def add_docs(c, nid: str, docs: dict[str, str]) -> dict[str, str]:
        ids, ts = {}, db.now_iso()
        for name, text in docs.items():
            sid = db.new_id()
            # tiếng Trung: chunker ước lượng ~4 ký tự / token -> đoạn nhỏ hơn để mỗi ý vẫn một đoạn
            target = 35 if name in zh_names else 60
            chunks = chunker.chunk_text(text, target_tokens=target, max_tokens=160, overlap_tokens=0)
            with c:
                c.execute(
                    "INSERT INTO sources (id, notebook_id, type, title, status, enabled, char_count, token_estimate,"
                    " created_at, updated_at) VALUES (?, ?, 'text', ?, 'ready', 1, ?, ?, ?, ?)",
                    (sid, nid, name, len(text), chunker.estimate_tokens(text), ts, ts))
                c.execute("INSERT INTO source_contents (source_id, text) VALUES (?, ?)", (sid, text))
                c.executemany(
                    "INSERT INTO chunks (source_id, notebook_id, position, content, search_text, page, page_end,"
                    " heading, char_start, char_end, token_estimate) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [(sid, nid, ch.position, ch.content, chunk_search_text(ch.heading, ch.content), ch.page,
                      ch.page_end, ch.heading, ch.char_start, ch.char_end, ch.token_estimate) for ch in chunks])
            ids[name] = sid
        return ids

    def notebook(title: str, docs: dict[str, str], c=None) -> tuple[str, dict[str, str]]:
        c = c or conn
        nid, ts = db.new_id(), db.now_iso()
        with c:
            c.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                      (nid, title, ts, ts))
        return nid, add_docs(c, nid, docs)

    langs = {
        "es": (Z.ES_DOCS, Z.ES_KEYWORD, Z.ES_TYPO), "zh": (Z.ZH_DOCS, Z.ZH_KEYWORD, []),
        "en": (C.EN_DOCS, C.EN_KEYWORD, C.EN_TYPO), "fr": (C.FR_DOCS, C.FR_KEYWORD, C.FR_TYPO),
        "vi": (C.VI_DOCS, C.VI_KEYWORD, []),
    }
    all_docs = {k: v for docs, _, _ in langs.values() for k, v in docs.items()}
    mixed_nid, mixed_ids = notebook("mixed5", all_docs)
    retriever = LexicalRetriever()

    def keyword_eval(nid: str, sids: list[str], questions):
        scope = Scope(nid, tuple(sids))
        h1 = h5 = mrr = 0.0
        misses: list[str] = []
        t0 = time.perf_counter()
        for q, markers in questions:
            hits = retriever.search(conn, q, scope, 10)
            rank = None
            for i, h in enumerate(hits, start=1):
                content = conn.execute("SELECT content FROM chunks WHERE id = ?", (h.chunk_id,)).fetchone()[0]
                if any(m in content for m in markers):
                    rank = i
                    break
            h1 += rank == 1
            h5 += rank is not None and rank <= 5
            mrr += 1 / rank if rank else 0
            if rank != 1:
                misses.append(f"    [{rank or '-'}] {q}")
        n = max(len(questions), 1)
        dt = (time.perf_counter() - t0) / n * 1000
        return h1 / n, h5 / n, mrr / n, misses, dt

    print(f"{'':18}{'n':>4}{'Hit@1':>8}{'Hit@5':>8}{'MRR':>8}{'ms/q':>7}")
    for lang, (docs, kw, typo) in langs.items():
        nid, ids = notebook(lang, docs)
        runs = {"đơn": (nid, list(ids.values()), kw), "trộn 5": (mixed_nid, list(mixed_ids.values()), kw),
                "sai chính tả": (nid, list(ids.values()), typo)}
        for label, (n_id, sids, qs) in runs.items():
            if not qs or (lang in ("en", "fr", "vi") and label != "trộn 5"):
                continue  # Việt / Anh / Pháp "đơn": scripts/eval_search_en_fr.py
            h1, h5, mrr, misses, dt = keyword_eval(n_id, sids, qs)
            print(f"{lang + ' ' + label:18}{len(qs):>4}{h1:>8.3f}{h5:>8.3f}{mrr:>8.3f}{dt:>7.1f}")
            if args.show_misses:
                print("\n".join(misses))

    # đọc trọn chương / phần: mỗi tài liệu một notebook
    single: dict[str, tuple[str, str]] = {}
    for name, text in all_docs.items():
        nid, ids = notebook(name, {name: text})
        single[name] = (nid, ids[name])
    print()
    for label, questions in [("focus es", Z.ES_FOCUS), ("focus zh", Z.ZH_FOCUS), ("focus chéo", Z.CROSS_ES_ZH_FOCUS)]:
        ok = 0
        wrong: list[str] = []
        for q, doc, expected in questions:
            nid, sid = single[doc]
            got = [h for _, h in focus.find_focus(conn, Scope(nid, (sid,)), q).sections]
            if got == expected:
                ok += 1
            else:
                wrong.append(f"    {q!r} -> {got} (cần {expected})")
        print(f"{label:12}{len(questions):>4}  đúng {ok}/{len(questions)} = {ok / len(questions):.3f}")
        if args.show_misses:
            print("\n".join(wrong))
    conn.close()

    # dung lượng: mỗi thứ tiếng một database riêng (chỉ mục đã optimize)
    print()
    print(f"{'dung lượng':12}{'search_text':>13}{'fts (không dấu)':>17}{'fts (giữ dấu)':>15}")
    for lang, (docs, _, _) in langs.items():
        path = Path(tmp) / f"size-{lang}.db"
        db.migrate(path)
        c = db.connect(path)
        notebook(lang, docs, c)
        with c:
            c.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('optimize')")
            c.execute("INSERT INTO chunks_fts_exact(chunks_fts_exact) VALUES ('optimize')")
        st = c.execute("SELECT SUM(LENGTH(CAST(search_text AS BLOB))) FROM chunks").fetchone()[0]
        folded = c.execute("SELECT SUM(LENGTH(block)) FROM chunks_fts_data").fetchone()[0]
        exact = c.execute("SELECT SUM(LENGTH(block)) FROM chunks_fts_exact_data").fetchone()[0]
        print(f"{lang:12}{st:>13}{folded:>17}{exact:>15}")
        c.close()
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
