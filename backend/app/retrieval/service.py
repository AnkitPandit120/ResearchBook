"""retrieve(): chọn ngữ cảnh gửi cho AI khi chat.

Hai chế độ:
- "full"  : gửi TOÀN BỘ các nguồn đang bật (khi đủ nhỏ so với context window).
            AI thấy hết tài liệu -> trả lời tốt các câu hỏi tổng quát ("tóm tắt",
            "so sánh các chương"...). Các đoạn được cắt bỏ phần chồng lấn để ghép
            lại đúng bằng văn bản gốc, mỗi đoạn vẫn trích dẫn được.
- "search": lấy top-k đoạn liên quan nhất (FTS5/BM25, sau này + embedding).

mode="auto" (mặc định) chọn "full" nếu tổng token các nguồn đang bật <= ngưỡng:
    ngưỡng = min(FULL_CONTEXT_MAX_TOKENS, 50% context window của model)
50% còn lại dành cho lịch sử hội thoại, câu trả lời và phần suy luận của model.

Chế độ "search" được làm "rộng" để AI có ngữ cảnh đa dạng (không chỉ vài đoạn trùng từ khoá):
- Số đoạn tăng theo context window của model (model ngữ cảnh lớn -> nhiều đoạn hơn).
- Chọn đoạn theo kiểu MMR đơn giản: ưu tiên đoạn liên quan nhưng hạn chế lấy quá nhiều đoạn
  cùng một chương / cùng một nguồn, để ngữ cảnh phủ được nhiều phần của tài liệu.
- Kèm "bản đồ nguồn" (outline): danh sách chương / mục của các nguồn đang bật, để AI trả lời
  được câu hỏi về cấu trúc ("có bao nhiêu chương?") dù không thấy hết nội dung.
- neighbors > 0 (chat): kèm đoạn liền trước / liền sau của các đoạn liên quan nhất để AI đọc được
  mạch văn (một cảnh truyện, một lập luận thường kéo dài qua nhiều đoạn); khi đó các đoạn được
  xếp theo thứ tự đọc (nguồn rồi vị trí) thay vì theo điểm.
- Câu hỏi gọi đúng TÊN một phần / chương / mục ("Chương 3", "Điều 5", "tóm tắt Phần II", hay tên riêng của
  phần ấy): đọc TRỌN phần / mục ấy trong ngân sách focus_tokens (focus.py), rồi mới thêm các đoạn liên quan
  từ chỗ khác. Bản đồ nguồn ghi cả khối tiêu đề ở đầu mỗi tài liệu (tên riêng của từng phần).
- Bật "xếp hạng lại" ở Cài đặt (rerank.py): các đoạn đứng đầu sau khi trộn được một model rerank đọc cùng câu
  hỏi rồi xếp lại, trước khi chọn đoạn. Lỗi thì giữ thứ tự cũ.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Sequence

from ..config import settings
from . import focus as focus_mod
from . import rerank as rerank_mod
from .base import Hit, RetrievalMode, RetrievalResult, RetrievedChunk, Retriever, Scope
from .fusion import fuse
from .registry import default_retrievers

# Phần context window được phép dùng cho nguồn ở chế độ "full".
FULL_CONTEXT_WINDOW_SHARE = 0.5
# Bỏ các kết quả có điểm < 5% điểm cao nhất (chỉ khớp một từ rất phổ biến).
MIN_RELATIVE_SCORE = 0.05
# Ngân sách token mặc định ở chế độ tìm kiếm, tính theo mỗi đoạn.
TOKENS_PER_RESULT = 900
# Chế độ tìm kiếm "rộng": số đoạn theo context window (không vượt quá 8% context window).
WIDE_TOP_K = 24
WIDE_WINDOW_SHARE = 0.08
# Tối đa số đoạn từ cùng một chương / mục (đa dạng ngữ cảnh).
MAX_PER_SECTION = 3
# Mở rộng đoạn kề: số đoạn liên quan nhất được kèm đoạn liền trước / sau, và ngân sách thêm.
NEIGHBOR_SEEDS = 8
NEIGHBOR_BUDGET_SHARE = 0.4
# Bản đồ nguồn: tối đa số dòng (chương / mục) và ký tự.
OUTLINE_MAX_ITEMS = 400
OUTLINE_MAX_CHARS = 16_000
# Khi đọc trọn phần / chương: số kết quả tìm kiếm dùng để xếp hạng các chương của phần đó.
FOCUS_CANDIDATES = 200
# Trộn từ khoá + ý nghĩa (RRF): chỉ SEMANTIC_FUSE_TOP kết quả ý nghĩa đứng đầu được trộn. Đo trên notebook thật
# (scripts/eval_retrieval.py, 12/2026, 1.008 đoạn, 327 câu hỏi): trộn toàn bộ kết quả ý nghĩa làm đoạn đúng bị đẩy
# xuống (các đoạn "hơi liên quan" ở cả hai danh sách cộng điểm vượt lên). Lấy 10-12 đầu: Hit@10 câu trích
# 0,86 -> 0,99 (E5) và 0,77 -> 0,97 (Voyage Context 4); câu hỏi theo tên mục P@10 0,73 -> 0,83 (E5). Chọn 12 (nghiêng
# về câu hỏi diễn đạt lại, vốn cần phần ý nghĩa hơn câu trích nguyên văn).
SEMANTIC_FUSE_TOP = 12

_CHUNK_COLUMNS = (
    "c.id, c.source_id, c.position, c.content, c.char_start, c.char_end, c.page,"
    " c.page_end, c.heading, c.token_estimate, s.title AS source_title, s.type AS source_type"
)


# ------------------------------------------------------------------ phạm vi


def resolve_scope(
    conn: sqlite3.Connection, notebook_id: str, source_ids: Sequence[str] | None = None
) -> tuple[Scope, int]:
    """Các nguồn đang bật và đã xử lý xong; trả về (scope, tổng token)."""
    sql = (
        "SELECT id, COALESCE(token_estimate, 0) AS tokens FROM sources"
        " WHERE notebook_id = ? AND enabled = 1 AND status = 'ready'"
    )
    params: list = [notebook_id]
    if source_ids is not None:
        if not source_ids:
            return Scope(notebook_id, ()), 0
        sql += f" AND id IN ({','.join('?' for _ in source_ids)})"
        params.extend(source_ids)
    rows = conn.execute(sql + " ORDER BY created_at, rowid", params).fetchall()
    return Scope(notebook_id, tuple(r["id"] for r in rows)), sum(r["tokens"] for r in rows)


def full_budget(context_window: int | None) -> int:
    budget = settings.full_context_max_tokens
    if context_window:
        budget = min(budget, int(context_window * FULL_CONTEXT_WINDOW_SHARE))
    return max(budget, 0)


# ------------------------------------------------------------------ tiện ích


def _to_chunk(row: sqlite3.Row, score: float = 0.0, scores: dict | None = None) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=row["id"],
        source_id=row["source_id"],
        source_title=row["source_title"],
        source_type=row["source_type"],
        position=row["position"],
        content=row["content"],
        char_start=row["char_start"],
        char_end=row["char_end"],
        page=row["page"],
        page_end=row["page_end"],
        heading=row["heading"],
        token_estimate=row["token_estimate"] or 0,
        score=round(score, 4),
        scores=scores or {},
    )


def _trim_overlaps(chunks: list[RetrievedChunk]) -> None:
    """Hai đoạn liền nhau của cùng nguồn: cắt phần chồng lấn khỏi đoạn sau."""
    from ..services.chunker import estimate_tokens

    by_source: dict[str, list[RetrievedChunk]] = {}
    for c in chunks:
        by_source.setdefault(c.source_id, []).append(c)
    for items in by_source.values():
        items.sort(key=lambda c: c.position)
        for prev, cur in zip(items, items[1:]):
            if cur.position != prev.position + 1 or cur.char_start >= prev.char_end:
                continue
            cut = prev.char_end - cur.char_start
            rest = cur.content[cut:]
            stripped = rest.lstrip()
            if not stripped:
                continue  # đoạn sau nằm gọn trong đoạn trước (hiếm) - giữ nguyên
            cur.char_start = prev.char_end + (len(rest) - len(stripped))
            cur.content = stripped
            cur.token_estimate = estimate_tokens(stripped)


def _load_chunks(conn: sqlite3.Connection, ids: list[int]) -> dict[int, sqlite3.Row]:
    out: dict[int, sqlite3.Row] = {}
    for i in range(0, len(ids), 500):  # giới hạn số tham số của SQLite
        part = ids[i:i + 500]
        rows = conn.execute(
            f"SELECT {_CHUNK_COLUMNS} FROM chunks c JOIN sources s ON s.id = c.source_id"
            f" WHERE c.id IN ({','.join('?' for _ in part)})",
            part,
        ).fetchall()
        out.update({r["id"]: r for r in rows})
    return out


# ------------------------------------------------------------------ hai chế độ


def _full(conn: sqlite3.Connection, scope: Scope) -> list[RetrievedChunk]:
    marks = ",".join("?" for _ in scope.source_ids)
    rows = conn.execute(
        f"SELECT {_CHUNK_COLUMNS} FROM chunks c JOIN sources s ON s.id = c.source_id"
        f" WHERE c.source_id IN ({marks}) ORDER BY s.created_at, s.rowid, c.position",
        scope.source_ids,
    ).fetchall()
    chunks = [_to_chunk(r) for r in rows]
    _trim_overlaps(chunks)
    return chunks


def _search(
    conn: sqlite3.Connection,
    query: str,
    scope: Scope,
    top_k: int,
    max_tokens: int,
    retrievers: Sequence[Retriever],
    neighbors: int = 0,
    hits: list[Hit] | None = None,
    exclude: frozenset[int] | set[int] = frozenset(),
) -> tuple[list[RetrievedChunk], bool]:
    """Trả về (các đoạn, có_khớp). Không khớp gì -> dùng phần đầu của các nguồn.

    hits: kết quả đã tìm & trộn sẵn (_fused_hits); exclude: đoạn đã có trong ngữ cảnh (đọc trọn chương)."""
    if hits is None:
        hits = _fused_hits(conn, query, scope, top_k * 3, retrievers)
    if exclude:
        hits = [h for h in hits if h.chunk_id not in exclude]

    if not hits:
        return _leading_chunks(conn, scope, top_k, max_tokens), False

    rows = _load_chunks(conn, [h.chunk_id for h in hits])
    chosen: list[RetrievedChunk] = []
    skipped: list[tuple[Hit, sqlite3.Row]] = []
    per_section: dict[tuple[str, str | None], int] = {}
    used = 0
    for hit in hits:
        row = rows.get(hit.chunk_id)
        if row is None or row["source_id"] not in scope.source_ids:
            continue  # retriever trả về đoạn ngoài phạm vi - bỏ qua cho chắc
        tokens = row["token_estimate"] or 0
        if chosen and used + tokens > max_tokens:
            continue  # thử đoạn ngắn hơn phía sau
        key = (row["source_id"], row["heading"])
        if row["heading"] and per_section.get(key, 0) >= MAX_PER_SECTION:
            skipped.append((hit, row))  # đã đủ đoạn từ chương này: để dành, ưu tiên chương khác
            continue
        chosen.append(_to_chunk(row, hit.score, hit.details))
        per_section[key] = per_section.get(key, 0) + 1
        used += tokens
        if len(chosen) >= top_k:
            break
    # Còn chỗ thì lấy lại các đoạn đã để dành (vẫn theo thứ tự liên quan).
    for hit, row in skipped:
        if len(chosen) >= top_k:
            break
        tokens = row["token_estimate"] or 0
        if used + tokens > max_tokens:
            continue
        chosen.append(_to_chunk(row, hit.score, hit.details))
        used += tokens
    chosen.sort(key=lambda c: -c.score)
    if neighbors > 0 and chosen:
        _add_neighbors(conn, chosen, neighbors, int(max_tokens * NEIGHBOR_BUDGET_SHARE))
        order = {sid: i for i, sid in enumerate(scope.source_ids)}
        chosen.sort(key=lambda c: (order.get(c.source_id, 0), c.position))
    _trim_overlaps(chosen)
    return chosen, True

def _run_retrievers(conn: sqlite3.Connection, query: str, scope: Scope, candidates: int,
                    retrievers: Sequence[Retriever]) -> dict[str, list[Hit]]:
    return {r.name: r.search(conn, query, scope, candidates) for r in retrievers}


def _fuse(results: dict[str, list[Hit]], *, capped: bool = True) -> list[Hit]:
    """Trộn bằng RRF; capped: chỉ SEMANTIC_FUSE_TOP kết quả ý nghĩa đầu được trộn. Bỏ kết quả quá yếu."""
    if capped:
        results = {n: (h[:SEMANTIC_FUSE_TOP] if n == "semantic" else h) for n, h in results.items()}
    hits = fuse(results)
    if hits:
        floor = hits[0].score * MIN_RELATIVE_SCORE
        hits = [h for h in hits if h.score >= floor]
    return hits


def _fused_hits(conn: sqlite3.Connection, query: str, scope: Scope, candidates: int,
                retrievers: Sequence[Retriever]) -> list[Hit]:
    """Chạy từng retriever rồi trộn (xem _fuse); đoạn chứa nguyên văn câu người dùng dán vào lên đầu."""
    results = _run_retrievers(conn, query, scope, candidates, retrievers)
    return _verbatim_first(conn, query, results, _fuse(results))

# Người dùng dán nguyên một câu trong tài liệu (cả câu hỏi, hoặc phần trong ngoặc kép) để hỏi về nó. Trộn RRF chia
# đều cho hai cách tìm nên đoạn chứa đúng câu đó (từ khoá xếp số 1) có thể bị đoạn "na ná ý" đẩy xuống: đo trên 3 bộ
# tài liệu, đoạn đúng đứng đầu chỉ 60-67% so với 97-100% khi chỉ tìm theo từ khoá (scripts/eval_suite.py).
VERBATIM_MIN_WORDS = 7
VERBATIM_CHECK = 5      # chỉ xét vài kết quả từ khoá đầu: rẻ, và đoạn chứa nguyên câu luôn đứng rất cao ở đó
_QUOTED = re.compile(r"[\"“”„«»]([^\"“”„«»]{20,})[\"“”„«»]")

def _plain(text: str) -> str:
    """Chữ thường, bỏ dấu câu, gộp khoảng trắng (giữ dấu tiếng Việt) - so nguyên văn không vướng xuống dòng."""
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())

def _verbatim_first(conn: sqlite3.Connection, query: str, results: dict[str, list[Hit]],
                    hits: list[Hit]) -> list[Hit]:
    needles = [n for n in (_plain(x) for x in [*(m.group(1) for m in _QUOTED.finditer(query)), query])
               if len(n.split()) >= VERBATIM_MIN_WORDS]
    lexical = [h.chunk_id for h in (results.get("fts") or [])[:VERBATIM_CHECK]]
    if not needles or not lexical or not hits:
        return hits
    marks = ",".join("?" for _ in lexical)
    texts = {r[0]: _plain(r[1]) for r in conn.execute(f"SELECT id, content FROM chunks WHERE id IN ({marks})", lexical)}
    found = [cid for cid in lexical if any(n in texts.get(cid, "") for n in needles)]
    if not found:
        return hits
    by_id = {h.chunk_id: h for h in hits}
    top = max(1.0, hits[0].score)
    front = [Hit(cid, top, {**(by_id[cid].details if cid in by_id else {}), "verbatim": 1.0}) for cid in found]
    return front + [h for h in hits if h.chunk_id not in set(found)]


def _add_neighbors(conn: sqlite3.Connection, chosen: list[RetrievedChunk], span: int, budget: int) -> None:
    """Thêm đoạn liền trước / liền sau (trong cùng nguồn) của các đoạn liên quan nhất, trong ngân sách."""
    have = {(c.source_id, c.position) for c in chosen}
    used = 0
    for seed in sorted(chosen, key=lambda c: -c.score)[:NEIGHBOR_SEEDS]:
        wanted = [seed.position + d for d in range(-span, span + 1)
                  if d and seed.position + d >= 0 and (seed.source_id, seed.position + d) not in have]
        if not wanted:
            continue
        rows = conn.execute(
            f"SELECT {_CHUNK_COLUMNS} FROM chunks c JOIN sources s ON s.id = c.source_id"
            f" WHERE c.source_id = ? AND c.position IN ({','.join('?' for _ in wanted)}) ORDER BY c.position",
            (seed.source_id, *wanted),
        ).fetchall()
        for row in rows:
            tokens = row["token_estimate"] or 0
            if used + tokens > budget:
                return
            chosen.append(_to_chunk(row, seed.score * 0.5, {"neighbor_of": float(seed.chunk_id)}))
            have.add((row["source_id"], row["position"]))
            used += tokens


def _leading_chunks(
    conn: sqlite3.Connection, scope: Scope, top_k: int, max_tokens: int
) -> list[RetrievedChunk]:
    """Lấy lần lượt đoạn đầu của mỗi nguồn (vòng tròn) - dùng khi không có từ khoá khớp,
    vd. câu hỏi chung chung như "tài liệu này nói về gì?"."""
    if not scope.source_ids:
        return []
    marks = ",".join("?" for _ in scope.source_ids)
    rows = conn.execute(
        f"SELECT {_CHUNK_COLUMNS} FROM chunks c JOIN sources s ON s.id = c.source_id"
        f" WHERE c.source_id IN ({marks}) AND c.position < ?"
        f" ORDER BY c.position, s.created_at, s.rowid",
        (*scope.source_ids, top_k),
    ).fetchall()
    chosen: list[RetrievedChunk] = []
    used = 0
    for row in rows:
        tokens = row["token_estimate"] or 0
        if chosen and used + tokens > max_tokens:
            break
        chosen.append(_to_chunk(row))
        used += tokens
        if len(chosen) >= top_k:
            break
    _trim_overlaps(chosen)
    chosen.sort(key=lambda c: (scope.source_ids.index(c.source_id), c.position))
    return chosen


def wide_top_k(context_window: int | None, factor: float = 1.0) -> int:
    """Số đoạn ở chế độ tìm kiếm theo context window: model ngữ cảnh lớn được nhiều đoạn hơn
    (ngữ cảnh đa dạng hơn), model ngữ cảnh nhỏ giữ mức mặc định RETRIEVAL_TOP_K.
    factor > 1 (câu trả lời "Dài hơn"): lấy nhiều đoạn hơn, nhưng vẫn không vượt phần context cho phép."""
    base = max(1, settings.retrieval_top_k)
    if not context_window:
        return max(base, round(base * factor))
    fit = int(context_window * WIDE_WINDOW_SHARE * max(1.0, factor)) // TOKENS_PER_RESULT
    return max(base, min(round(WIDE_TOP_K * factor), fit))

def build_outline(conn: sqlite3.Connection, scope: Scope) -> str:
    """Bản đồ các nguồn đang bật: mỗi nguồn kèm danh sách chương / mục (tiêu đề) theo thứ tự.

    Giúp AI trả lời câu hỏi về cấu trúc / số lượng khi chỉ thấy một phần nội dung. Rất rẻ
    (chỉ tiêu đề), có giới hạn số dòng và ký tự."""
    if not scope.source_ids:
        return ""
    marks = ",".join("?" for _ in scope.source_ids)
    sources = conn.execute(
        f"SELECT id, title FROM sources WHERE id IN ({marks}) ORDER BY created_at, rowid", scope.source_ids
    ).fetchall()
    rows = conn.execute(
        f"SELECT source_id, heading, MIN(position) AS first FROM chunks"
        f" WHERE source_id IN ({marks}) AND heading IS NOT NULL AND heading <> ''"
        f" GROUP BY source_id, heading ORDER BY source_id, first",
        scope.source_ids,
    ).fetchall()
    by_source: dict[str, list[str]] = {}
    for r in rows:
        by_source.setdefault(r["source_id"], []).append(" ".join(str(r["heading"]).split()))
    # Khối tiêu đề đầu tài liệu (tên riêng, phạm vi chương...): AI biết mỗi nguồn là phần nào của tài liệu.
    blocks = focus_mod.title_blocks(conn, scope.source_ids)
    lines: list[str] = []
    items = 0
    for s in sources:
        heads = by_source.get(s["id"], [])
        sub = " · ".join(blocks.get(s["id"], []))
        lines.append(f"- {s['title']}" + (f" — {sub}" if sub else "") + (f" ({len(heads)} mục)" if heads else ""))
        for h in heads:
            if items >= OUTLINE_MAX_ITEMS:
                break
            lines.append(f"  - {h}")
            items += 1
    if not any(by_source.values()):
        return ""  # nguồn không có tiêu đề mục: bản đồ không thêm thông tin gì
    text = "\n".join(lines)
    if len(text) > OUTLINE_MAX_CHARS:
        text = text[:OUTLINE_MAX_CHARS].rsplit("\n", 1)[0] + "\n  - …"
    return text

# ------------------------------------------------------------------ API chính


def retrieve(
    conn: sqlite3.Connection,
    notebook_id: str,
    query: str,
    *,
    mode: RetrievalMode = "auto",
    top_k: int | None = None,
    context_window: int | None = None,
    max_tokens: int | None = None,
    source_ids: Sequence[str] | None = None,
    retrievers: Sequence[Retriever] | None = None,
    neighbors: int = 0,
    focus_tokens: int | None = None,
    reranker: rerank_mod.Reranker | bool | None = None,
) -> RetrievalResult:
    """Chọn các đoạn nguồn để gửi cho AI.

    conn:           kết nối SQLite.
    notebook_id:    notebook đang chat.
    query:          câu hỏi của người dùng.
    mode:           "auto" | "full" | "search".
    top_k:          số đoạn tối đa ở chế độ tìm kiếm (mặc định RETRIEVAL_TOP_K).
    context_window: context window (token) của model đang chọn, nếu biết.
    max_tokens:     trần token cho các đoạn ở chế độ tìm kiếm.
    source_ids:     giới hạn thêm trong các nguồn này (vẫn chỉ lấy nguồn đang bật).
    retrievers:     thay danh sách retriever mặc định (dùng cho test / embedding).
    focus_tokens:   ngân sách token để đọc TRỌN phần / chương mà câu hỏi gọi đúng tên (None = theo context
                    window, 0 = tắt).
    reranker:       bộ xếp hạng lại (None = theo Cài đặt, False = không dùng).

    Kết quả: chế độ "search" sắp theo điểm giảm dần; chế độ "full" theo thứ tự
    nguồn rồi vị trí trong nguồn. Mỗi đoạn có source_id, page/page_end và score.
    """
    query = (query or "").strip()
    top_k = max(1, top_k or wide_top_k(context_window))
    max_tokens = max_tokens or top_k * TOKENS_PER_RESULT
    # Retriever mặc định chỉ dựng khi thật sự tìm kiếm (chọn bộ đọc hiểu của sổ tay cần đọc database).
    retrievers = list(retrievers) if retrievers is not None else None
    scope, total_tokens = resolve_scope(conn, notebook_id, source_ids)
    budget = full_budget(context_window)

    def result(mode_: str, chunks: list[RetrievedChunk], reason: str) -> RetrievalResult:
        return RetrievalResult(
            mode=mode_,  # type: ignore[arg-type]
            chunks=chunks,
            query=query,
            source_count=len(scope.source_ids),
            total_source_tokens=total_tokens,
            used_tokens=sum(c.token_estimate for c in chunks),
            full_budget_tokens=budget,
            reason=reason,
            retrievers=[] if mode_ == "full" else [r.name for r in retrievers or []] + (["rerank"] if reranked else []),
        )

    reranked = False
    if not scope.source_ids:
        return result("none", [], "Không có nguồn nào đang bật và đã xử lý xong.")

    # Người dùng chủ động chọn "full": chỉ bị chặn bởi context window của model
    # (nếu biết), không bị chặn bởi FULL_CONTEXT_MAX_TOKENS.
    window_cap = int(context_window * FULL_CONTEXT_WINDOW_SHARE) if context_window else None
    if mode == "full":
        fits = window_cap is None or total_tokens <= window_cap
    else:
        fits = total_tokens <= budget

    if mode in ("full", "auto") and fits:
        return result(
            "full",
            _full(conn, scope),
            f"Gửi toàn bộ {len(scope.source_ids)} nguồn (~{total_tokens:,} token).".replace(",", "."),
        )
    if mode == "full":
        reason_prefix = (
            f"Nguồn quá lớn để gửi toàn bộ (~{total_tokens:,} token), chuyển sang tìm kiếm. "
        ).replace(",", ".")
    elif mode == "auto":
        reason_prefix = (
            f"Nguồn lớn (~{total_tokens:,} token > ngưỡng {budget:,}), dùng tìm kiếm. "
        ).replace(",", ".")
    else:
        reason_prefix = ""

    if retrievers is None:
        retrievers = default_retrievers(conn, notebook_id)
    ranker = rerank_mod.current() if reranker is None else (reranker or None)

    def rerank(hits: list[Hit]) -> list[Hit]:
        nonlocal reranked
        if ranker is None or not query:
            return hits
        out = rerank_mod.apply(conn, ranker, query, hits, notebook_id)  # type: ignore[arg-type]
        if out is None:
            return hits
        reranked = True
        return out

    def ranked_note() -> str:
        return f" Đã xếp hạng lại bằng {ranker.label}." if reranked and ranker is not None else ""

    # Câu hỏi gọi đúng tên một phần / chương: đọc trọn phần / chương ấy, rồi thêm đoạn liên quan khác.
    focus_budget = focus_mod.focus_budget(context_window) if focus_tokens is None else focus_tokens
    target = focus_mod.find_focus(conn, scope, query) if focus_budget > 0 and query else None
    if target:
        results = _run_retrievers(conn, query, scope, max(top_k * 3, FOCUS_CANDIDATES), retrievers)
        hits = _fuse(results)
        # Xếp hạng các chương của phần được đọc trọn: dùng TOÀN BỘ kết quả (không giới hạn phần ý nghĩa).
        relevance = {h.chunk_id: h.score for h in _fuse(results, capped=False)}
        rows = focus_mod.select_focus_chunks(conn, target, focus_budget, relevance, _CHUNK_COLUMNS)
        if rows:
            focused = [_to_chunk(r, relevance.get(r["id"], 0.0)) for r in rows]
            have = {c.chunk_id for c in focused}
            hits = rerank([h for h in hits if h.chunk_id not in have])  # chỉ xếp lại các đoạn NGOÀI phần đã đọc
            rest, matched = _search(conn, query, scope, top_k, max(max_tokens // 2, TOKENS_PER_RESULT),
                                    retrievers, neighbors, hits=hits, exclude=have)
            rest = [c for c in rest if c.chunk_id not in have] if matched else []
            merged = focused + rest
            order = {sid: i for i, sid in enumerate(scope.source_ids)}
            merged.sort(key=lambda c: (order.get(c.source_id, 0), c.position))
            _trim_overlaps(merged)
            read = sum(c.token_estimate for c in focused)
            names = ", ".join(target.labels[:3]) + ("…" if len(target.labels) > 3 else "")
            read_txt = f"{read:,}".replace(",", ".")
            more = f" và thêm {len(rest)} đoạn liên quan khác" if rest else ""
            return result("search", merged, f"{reason_prefix}Đọc trọn {names} ({len(focused)} đoạn, ~{read_txt} token)"
                                            f"{more}.{ranked_note()}")

    hits = rerank(_fused_hits(conn, query, scope, top_k * 3, retrievers)) if query else None
    chunks, matched = _search(conn, query, scope, top_k, max_tokens, retrievers, neighbors, hits=hits)
    if matched:
        reason = f"{reason_prefix}Lấy {len(chunks)} đoạn liên quan nhất.{ranked_note()}"
    else:
        reason = (
            f"{reason_prefix}Không tìm thấy đoạn khớp từ khoá; dùng phần đầu của các nguồn."
        )
    return result("search", chunks, reason)
