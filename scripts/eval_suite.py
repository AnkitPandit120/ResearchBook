"""Bộ đánh giá chất lượng tìm đoạn trên NHIỀU LOẠI tài liệu (giáo trình, luật, báo cáo, truyện, tiếng Anh...) với câu
hỏi DIỄN ĐẠT LẠI - đo trước / sau mỗi lần chỉnh cách tìm để chắc thay đổi không chỉ tốt cho một loại tài liệu.

Chạy (trong thư mục ResearchBook):
    backend\\.venv\\Scripts\\python scripts\\eval_suite.py --suite scripts\\eval_suite.json --work D:\\rb-eval
        [--db-notebook "Căn nhà hoang=Truyện"] [--gen-model deepseek:deepseek-v4-flash] [--per-doc 15]
        [--embedder local]

- --suite: tệp JSON, mỗi mục {"type": "Luật", "title": "...", "files": ["đường/dẫn.pdf", ...]} hoặc
  {"type": ..., "title": ..., "urls": ["https://..."]}. Mỗi mục thành một notebook riêng; tài liệu được thêm bằng đúng
  đường xử lý của app (đọc file / tải trang, chia đoạn, đọc hiểu). Xem scripts/eval_suite.json.
- --db-notebook "tên=loại": đánh giá thêm notebook có sẵn (trên BẢN SAO database, không ghi vào dữ liệu thật).
- --work: thư mục làm việc (database tạm + câu hỏi đã sinh). Giữ lại để chạy lại không tốn phí; không có thì dùng
  thư mục tạm và xoá khi xong.

Câu hỏi mỗi notebook (--per-doc đoạn ngẫu nhiên, cố định theo --seed):
- "diễn đạt lại": AI (model rẻ, --gen-model) đọc một đoạn rồi viết câu hỏi tự nhiên mà đoạn đó trả lời, cố ý dùng từ
  khác tài liệu. Tài liệu tiếng nước ngoài vẫn hỏi bằng tiếng Việt (hỏi chéo ngôn ngữ);
- "gõ vội": câu hỏi 3-6 từ như người dùng gõ nhanh;
- "câu trích", "theo mục": tự sinh, không tốn phí (như eval_retrieval.py).
Đoạn đúng = các đoạn chứa câu bằng chứng AI chép nguyên văn (đoạn gối đầu nhau thì tính cả hai). Câu hỏi AI viết
được lưu ở <work>/questions.json: chạy lại không gọi AI nữa.

Đo bằng ĐÚNG đường tìm của app (retrieval.service.retrieve, chế độ tìm kiếm, không rerank) so với chỉ tìm theo từ
khoá: Hit@1 / Hit@5 / Hit@10 / MRR theo loại tài liệu × loại câu hỏi. Cuối cùng in chi phí đã tốn.

An toàn: key chỉ ĐỌC từ backend\\.env (--env); không ghi gì vào database / thư mục dữ liệu thật.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import random
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(Path(__file__).resolve().parent))
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

GEN_SYSTEM = "Bạn tạo câu hỏi kiểm thử cho một hệ thống tìm kiếm tài liệu. Chỉ trả về JSON, không giải thích."
GEN_PROMPT = """Loại tài liệu: {kind}
Đoạn tài liệu:
<<<
{text}
>>>

Viết 2 câu hỏi bằng TIẾNG VIỆT mà đoạn trên trả lời được (kể cả khi đoạn viết bằng tiếng khác):
1. "dien_dat_lai": câu hỏi tự nhiên như người đọc thật hỏi, DIỄN ĐẠT BẰNG TỪ KHÁC (đồng nghĩa, nói vòng), tránh lặp lại
   cụm từ đặc trưng hay tên riêng hiếm của đoạn; không nhắc "đoạn này", "tài liệu", "tác giả".
2. "go_voi": câu hỏi rất ngắn 3-6 từ như người dùng gõ vội.
Kèm "bang_chung": MỘT câu chép NGUYÊN VĂN từ đoạn, chứa câu trả lời.
Trả về đúng một đối tượng JSON: {{"dien_dat_lai": "...", "go_voi": "...", "bang_chung": "..."}}"""


def norm(s: str) -> str:
    return " ".join(s.split())


def pick_gen_model(registry, wanted: str | None):
    if wanted:
        return registry.resolve(wanted)
    models = [m for m in registry.available_models() if m.price is not None]
    if not models:
        raise SystemExit("Không có model nào dùng được để sinh câu hỏi (cần ít nhất một API key trong .env).")
    m = min(models, key=lambda x: (x.price.input + x.price.output) if x.price else 1e9)
    return registry.resolve(m.id)


async def ask(provider, info, prompt: str) -> tuple[str, dict]:
    from app.providers.base import ChatMessage  # noqa: PLC0415

    text, usage = [], {}
    async for ev in provider.stream_chat([ChatMessage("user", prompt)], GEN_SYSTEM, info, "off"):
        if ev.type == "token":
            text.append(ev.text)
        elif ev.type == "usage" and ev.usage is not None:
            usage = ev.usage.as_dict()
        elif ev.type == "error" and ev.error is not None:
            raise RuntimeError(ev.error.message)
    return "".join(text), usage


def parse_json(raw: str) -> dict | None:
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def wait_ready(client, nid: str, timeout: float = 900) -> list[dict]:
    t0 = time.time()
    while time.time() - t0 < timeout:
        srcs = client.get(f"/api/notebooks/{nid}/sources").json()
        if srcs and all(s["status"] in ("ready", "error") for s in srcs):
            for s in srcs:
                if s["status"] == "error":
                    print(f"   ! Lỗi nguồn {s['title']}: {s['error']}")
            return srcs
        time.sleep(1.5)
    raise SystemExit("Xử lý nguồn quá lâu.")


def wait_embedded(conn, nid: str, timeout: float = 3600) -> None:
    from app.retrieval import choice  # noqa: PLC0415
    from app.retrieval.embedding import embed_pending  # noqa: PLC0415

    t0 = time.time()
    while time.time() - t0 < timeout:
        nb = choice.for_notebook(conn, nid)
        if nb.reader is None or nb.embedded(nb.reader) >= nb.total:
            return
        embed_pending(nid)   # bộ của notebook; đang có lượt nền chạy thì lượt này về ngay
        time.sleep(1)
    raise SystemExit("Đọc hiểu (nhúng vector) quá lâu.")


def main() -> int:
    ap = argparse.ArgumentParser(description="Đánh giá tìm đoạn trên nhiều loại tài liệu (câu hỏi diễn đạt lại)")
    ap.add_argument("--suite", help="tệp JSON mô tả bộ tài liệu (xem scripts/eval_suite.json)")
    ap.add_argument("--db-notebook", action="append", default=[], metavar="TÊN=LOẠI",
                    help="đánh giá thêm notebook có sẵn (trên bản sao database)")
    ap.add_argument("--db", default=str(ROOT / "data" / "researchbook.db"))
    ap.add_argument("--env", default=str(BACKEND / ".env"), help="file .env để đọc key (chỉ đọc)")
    ap.add_argument("--work", help="thư mục làm việc (giữ lại để chạy lại không tốn phí)")
    ap.add_argument("--gen-model", help="model sinh câu hỏi (mặc định: model rẻ nhất có key)")
    ap.add_argument("--per-doc", type=int, default=15, help="số đoạn lấy câu hỏi mỗi notebook")
    ap.add_argument("--auto", type=int, default=30, help="số câu trích tự sinh mỗi notebook (miễn phí)")
    ap.add_argument("--embedder", help="bộ đọc hiểu cho notebook của bộ tài liệu (mặc định: local)")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--json", help="ghi kết quả ra file JSON")
    args = ap.parse_args()
    if not args.suite and not args.db_notebook:
        ap.error("cần --suite và/hoặc --db-notebook")

    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="rb-suite-"))
    (work / "data").mkdir(parents=True, exist_ok=True)
    db_file = work / "data" / "researchbook.db"
    if args.db_notebook and not db_file.exists():
        from eval_retrieval import copy_db  # noqa: PLC0415

        copy_db(Path(args.db), work / "data")
    os.environ["DATA_DIR"] = str(work / "data")
    os.environ["ENV_FILE"] = str(Path(args.env))
    os.environ["RESEARCHBOOK_NO_CLEANUP"] = "1"
    os.environ.setdefault("EMBEDDING_PROVIDER", "auto")
    dev_model = BACKEND / ".models" / "multilingual-e5-small"
    if dev_model.is_dir():
        os.environ.setdefault("LOCAL_EMBED_DIR", str(dev_model))
    sys.path.insert(0, str(BACKEND))

    from fastapi.testclient import TestClient  # noqa: PLC0415

    from app.db import connect  # noqa: PLC0415
    from app.main import app  # noqa: PLC0415
    from app.providers.pricing import usage_cost  # noqa: PLC0415
    from app.providers.registry import get_registry  # noqa: PLC0415
    from app.retrieval.lexical import LexicalRetriever  # noqa: PLC0415
    from app.retrieval.service import retrieve  # noqa: PLC0415
    from app.services.vi_text import STOPWORDS  # noqa: PLC0415
    from eval_retrieval import build_queries, metrics  # noqa: PLC0415

    qfile = work / "questions.json"
    qcache: dict[str, dict] = json.loads(qfile.read_text(encoding="utf-8")) if qfile.exists() else {}
    spent = {"usd": 0.0, "in": 0, "out": 0, "calls": 0}
    results: dict[str, dict[str, dict[str, dict[str, float]]]] = {}

    with TestClient(app, base_url="http://127.0.0.1:8000") as client:   # middleware chỉ nhận Host cục bộ
        conn = connect()
        targets: list[tuple[str, str, str]] = []   # (notebook_id, loại, tên)
        for spec in args.db_notebook:
            name, _, kind = spec.partition("=")
            row = conn.execute("SELECT id, title FROM notebooks WHERE id = ? OR title LIKE ?",
                               (name, f"%{name}%")).fetchone()
            if row is None:
                print(f"Không thấy notebook {name!r} trong database.")
                continue
            targets.append((row["id"], kind or "Có sẵn", row["title"]))
        if args.suite:
            suite = json.loads(Path(args.suite).read_text(encoding="utf-8"))
            base = Path(args.suite).resolve().parent
            for doc in suite:
                title = f"Đánh giá · {doc['type']} · {doc['title']}"
                row = conn.execute("SELECT id FROM notebooks WHERE title = ?", (title,)).fetchone()
                if row is None:
                    nid = client.post("/api/notebooks", json={"title": title}).json()["id"]
                    with conn:
                        conn.execute("UPDATE notebooks SET embedding = ? WHERE id = ?", (args.embedder or "local", nid))
                    for f in doc.get("files", []):
                        p = (base / f).resolve() if not Path(f).is_absolute() else Path(f)
                        with p.open("rb") as fh:
                            r = client.post(f"/api/notebooks/{nid}/sources/upload", files=[("files", (p.name, fh))])
                        if r.status_code >= 300:
                            print(f"   ! Không thêm được {p.name}: {r.text[:200]}")
                    for u in doc.get("urls", []):
                        r = client.post(f"/api/notebooks/{nid}/sources/url", json={"url": u})
                        if r.status_code >= 300:
                            print(f"   ! Không thêm được {u}: {r.text[:200]}")
                else:
                    nid = row["id"]
                print(f"Chuẩn bị {title}...")
                wait_ready(client, nid)
                targets.append((nid, doc["type"], doc["title"]))

        registry = get_registry()
        info, provider = pick_gen_model(registry, args.gen_model)
        print(f"Model sinh câu hỏi: {info.label} ({info.id})")

        for nid, kind, name in targets:
            t0 = time.time()
            wait_embedded(conn, nid)
            rows = conn.execute(
                "SELECT c.id, c.content, c.source_id, c.position FROM chunks c JOIN sources s ON s.id = c.source_id"
                " WHERE c.notebook_id = ? AND s.status = 'ready' AND s.enabled = 1 ORDER BY c.id", (nid,)).fetchall()
            if not rows:
                print(f"{name}: không có đoạn nào, bỏ qua.")
                continue
            contents = {r["id"]: norm(r["content"]) for r in rows}
            rng = random.Random(f"{args.seed}:{name}")
            pool = [r for r in rows if len(r["content"]) >= 400]
            picked = rng.sample(pool, min(args.per_doc, len(pool)))
            queries: list[dict] = []
            for r in picked:
                key = hashlib.sha1(f"{kind}|{r['content']}".encode()).hexdigest()
                if key not in qcache:
                    raw, usage = asyncio.run(ask(provider, info, GEN_PROMPT.format(kind=kind, text=r["content"][:6000])))
                    spent["calls"] += 1
                    spent["in"] += int(usage.get("input_tokens") or 0)
                    spent["out"] += int(usage.get("output_tokens") or 0)
                    spent["usd"] += usage_cost(info.price, usage) or 0.0
                    data = parse_json(raw)
                    if not data:
                        continue
                    qcache[key] = data
                    qfile.write_text(json.dumps(qcache, ensure_ascii=False, indent=1), encoding="utf-8")
                data = qcache[key]
                ev = norm(str(data.get("bang_chung") or ""))
                rel = [cid for cid, text in contents.items() if ev and ev in text] or [r["id"]]
                for label, field in (("diễn đạt lại", "dien_dat_lai"), ("gõ vội", "go_voi")):
                    q = norm(str(data.get(field) or ""))
                    if q:
                        queries.append({"kind": label, "q": q, "rel": rel})
            queries += [q for q in build_queries(conn, nid, args.auto, args.seed, set(STOPWORDS))
                        if q["kind"] in ("câu trích", "theo mục")]

            per_method: dict[str, dict[str, dict[str, float]]] = {}
            for method, retrievers in (("app (đang dùng)", None), ("chỉ từ khoá", [LexicalRetriever()])):
                agg: dict[str, dict[str, float]] = {}
                for q in queries:
                    res = retrieve(conn, nid, q["q"], mode="search", top_k=10, reranker=False,
                                   retrievers=retrievers)
                    m = metrics([c.chunk_id for c in res.chunks], q["rel"])
                    a = agg.setdefault(q["kind"], {"n": 0})
                    a["n"] += 1
                    for k, v in m.items():
                        a[k] = a.get(k, 0.0) + v
                for a in agg.values():
                    for k in list(a):
                        if k != "n":
                            a[k] = round(a[k] / a["n"], 3)
                per_method[method] = agg
            results[f"{kind} · {name}"] = per_method
            print(f"Xong {kind} · {name}: {len(rows)} đoạn, {len(queries)} câu hỏi, {time.time() - t0:.0f}s")
        conn.close()

    print()
    head = f"{'tài liệu':40s} {'cách tìm':16s} {'loại câu hỏi':13s} {'n':>3s} {'Hit@1':>6s} {'Hit@5':>6s} {'Hit@10':>6s} {'MRR':>6s}"
    print(head)
    print("-" * len(head))
    for doc, per_method in results.items():
        for method, agg in per_method.items():
            for kind in ("diễn đạt lại", "gõ vội", "câu trích", "theo mục"):
                m = agg.get(kind)
                if m:
                    print(f"{doc[:40]:40s} {method:16s} {kind:13s} {int(m['n']):3d} {m['hit1']:6.3f} {m['hit5']:6.3f} "
                          f"{m['hit10']:6.3f} {m['mrr']:6.3f}")
        print()
    print(f"Chi phí sinh câu hỏi: {spent['calls']} lượt gọi, {spent['in']} token vào, {spent['out']} token ra, "
          f"~${spent['usd']:.4f} (câu hỏi đã có trong {qfile.name} không tốn thêm).")
    if args.json:
        Path(args.json).write_text(json.dumps({"results": results, "cost": spent}, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
    if not args.work:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
