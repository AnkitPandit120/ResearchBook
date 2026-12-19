"""Đo chất lượng tìm theo từ khoá cho tiếng Anh / Pháp / Việt (không gọi AI, không cần key, vài giây).

Chạy (trong thư mục ResearchBook):
    backend\\.venv\\Scripts\\python -X utf8 scripts\\eval_search_en_fr.py [--show-misses]

Tài liệu + câu hỏi: backend/tests/corpus_multilang.py (giáo trình, luật, báo cáo, truyện cho mỗi thứ tiếng; câu hỏi gõ
như người dùng thật: không dấu, số ít / số nhiều lệch tài liệu, viết tắt, "chapitre deux", "3rd part"...).
- Từ khoá: Hit@1 / Hit@5 / MRR của LexicalRetriever, mỗi thứ tiếng một notebook ("đơn") và cả ba chung một notebook
  ("trộn" - nhiễu từ tài liệu tiếng khác). Đoạn nhỏ (~60 token) để mỗi ý một đoạn: đo khắt khe hơn đoạn ~650 token thật.
  "sai chính tả": câu gõ sai / dạng từ khác hẳn tài liệu ("inspecter", "protectionisme", "herite" / hérita).
- Đọc trọn chương / phần (focus.find_focus): tỉ lệ câu hỏi gọi tên phần ra đúng các mục, mỗi tài liệu một notebook;
  "chéo" = hỏi bằng tiếng này về tài liệu tiếng khác ("chapter 2" với "Chương 2").
Database tạm (DATA_DIR đặt trước khi import app), xoá khi xong.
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
    tmp = tempfile.mkdtemp(prefix="rb-eval-enfr-")
    os.environ["DATA_DIR"] = tmp
    os.environ["ENV_FILE"] = os.path.join(tmp, "eval.env")  # không đọc / ghi backend/.env thật
    os.environ["EMBEDDING_PROVIDER"] = "off"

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

    def notebook(title: str, docs: dict[str, str]) -> tuple[str, dict[str, str]]:
        nid, ts = db.new_id(), db.now_iso()
        with conn:
            conn.execute("INSERT INTO notebooks (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                         (nid, title, ts, ts))
        ids = {}
        for name, text in docs.items():
            sid = db.new_id()
            chunks = chunker.chunk_text(text, target_tokens=60, max_tokens=160, overlap_tokens=0)
            with conn:
                conn.execute(
                    "INSERT INTO sources (id, notebook_id, type, title, status, enabled, char_count, token_estimate,"
                    " created_at, updated_at) VALUES (?, ?, 'text', ?, 'ready', 1, ?, ?, ?, ?)",
                    (sid, nid, name, len(text), chunker.estimate_tokens(text), ts, ts))
                conn.execute("INSERT INTO source_contents (source_id, text) VALUES (?, ?)", (sid, text))
                conn.executemany(
                    "INSERT INTO chunks (source_id, notebook_id, position, content, search_text, page, page_end,"
                    " heading, char_start, char_end, token_estimate) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [(sid, nid, c.position, c.content, chunk_search_text(c.heading, c.content), c.page, c.page_end,
                      c.heading, c.char_start, c.char_end, c.token_estimate) for c in chunks])
            ids[name] = sid
        return nid, ids

    langs = {"en": (C.EN_DOCS, C.EN_KEYWORD, C.EN_FOCUS), "fr": (C.FR_DOCS, C.FR_KEYWORD, C.FR_FOCUS),
             "vi": (C.VI_DOCS, C.VI_KEYWORD, C.VI_FOCUS)}
    all_docs = {k: v for docs, _, _ in langs.values() for k, v in docs.items()}
    mixed_nid, mixed_ids = notebook("mixed", all_docs)
    retriever = LexicalRetriever()

    def keyword_eval(nid: str, sids: list[str], questions) -> tuple[float, float, float, list[str], float]:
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
        dt = (time.perf_counter() - t0) / max(len(questions), 1) * 1000
        n = max(len(questions), 1)
        return h1 / n, h5 / n, mrr / n, misses, dt

    print(f"{'':16}{'n':>4}{'Hit@1':>8}{'Hit@5':>8}{'MRR':>8}{'ms/q':>7}")
    typos = {"en": C.EN_TYPO, "fr": C.FR_TYPO, "vi": []}
    for lang, (docs, kw, _) in langs.items():
        nid, ids = notebook(lang, docs)
        for label, (n_id, sids, qs) in {"đơn": (nid, list(ids.values()), kw),
                                        "trộn": (mixed_nid, list(mixed_ids.values()), kw),
                                        "sai chính tả": (nid, list(ids.values()), typos[lang])}.items():
            if not qs:
                continue
            h1, h5, mrr, misses, dt = keyword_eval(n_id, sids, qs)
            print(f"{lang + ' ' + label:16}{len(qs):>4}{h1:>8.3f}{h5:>8.3f}{mrr:>8.3f}{dt:>7.1f}")
            if args.show_misses and label != "trộn":
                print("\n".join(misses))

    # đọc trọn chương / phần: mỗi tài liệu một notebook
    single: dict[str, tuple[str, str]] = {}
    for name, text in all_docs.items():
        nid, ids = notebook(name, {name: text})
        single[name] = (nid, ids[name])
    print()
    for label, questions in [("focus en", C.EN_FOCUS), ("focus fr", C.FR_FOCUS), ("focus vi", C.VI_FOCUS),
                             ("focus chéo", C.CROSS_FOCUS)]:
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
    # Notebook trộn Việt + Anh: câu hỏi tiếng Việt "chương 2" chỉ đọc chương của tài liệu Việt.
    nid, ids = notebook("vi+en", {"Sinh học 10": C.VI_DOCS["Sinh học 10"],
                                  "Introduction to Ecology": C.EN_DOCS["Introduction to Ecology"]})
    got = [h for _, h in focus.find_focus(conn, Scope(nid, tuple(ids.values())), "chương 2 nói gì").sections]
    print(f"vi+en 'chương 2 nói gì' -> {got}")
    conn.close()
    shutil.rmtree(tmp, ignore_errors=True)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
