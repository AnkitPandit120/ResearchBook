"""Bộ đọc hiểu (embedding) của TỪNG sổ tay: chọn bộ nào, bộ nào đang dùng để tìm, đã đọc tới đâu.

- Mã bộ ("spec"): "local" = chạy trên máy (miễn phí, không cần key); "<hãng>:<model>" = qua API,
  vd. "openai:text-embedding-3-large". Lưu ở notebooks.embedding; NULL = bộ mặc định của ứng dụng
  (EMBEDDING_PROVIDER / EMBEDDING_MODEL, mặc định là bộ chạy trên máy).
- Vector lưu theo (đoạn, định danh vector), nên mỗi bộ giữ phần mình đã đọc. Đổi A -> B -> A: nguồn
  không đổi thì KHÔNG phải đọc lại (không tốn phí). Xoá nguồn: vector của mọi bộ bị xoá theo. Thêm
  nguồn hay up lại nguồn: đó là đoạn mới, chỉ bộ ĐANG CHỌN đọc chúng (ở nền); bộ khác không tự chạy.
- Tìm kiếm dùng bộ đang chọn khi nó đã đọc xong. Đang đọc dở thì TẠM dùng bộ khác đã đọc được nhiều
  đoạn hơn (vd. A đã đọc xong) cho tới khi bộ mới đọc xong: chất lượng trả lời không hụt giữa chừng.
- Bộ đã chọn mà không dùng được nữa (xoá key, tắt hãng, máy chưa cài / vừa gỡ bộ chạy trên máy) thì sổ tay
  dùng bộ mặc định, và giao diện báo rõ lý do.
- Bộ chạy trên máy (E5 Small, BGE-M3, Granite) chỉ dùng được khi ĐÃ CÀI ở Cài đặt → Bộ cài: chưa cài thì báo "Chưa
  cài" kèm dung lượng và mã mục cần cài (addon), KHÔNG BAO GIỜ tự tải.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from ..config import settings
from ..i18n import tr
from . import local_embed, onnx_models
from .catalog import CATALOG, DEFAULT_MODELS, LOCAL, ONNX, PROVIDERS, EmbedModel, find, provider_label
from .embedding import DIM, KEY_ENV, PRICES, Embedder, is_current, split_key
from .local_embed import LocalEmbedder
from .onnx_models import OnnxEmbedder


AnyEmbedder = Embedder | LocalEmbedder | OnnxEmbedder


def parse(spec: str | None) -> tuple[str, str] | None:
    """(hãng, model) của một mã bộ, None nếu mã không hợp lệ."""
    if not spec:
        return None
    if spec == LOCAL:
        return LOCAL, local_embed.MODEL_NAME
    provider, sep, model = spec.partition(":")
    if provider == ONNX:
        m = onnx_models.find(model)
        return (ONNX, model) if m is not None and m.kind == "embed" else None
    if not sep or provider not in KEY_ENV or not model.strip():
        return None
    return provider, model


def label(spec: str) -> str:
    if spec == LOCAL:
        return local_embed.label()
    info = find(spec)
    if info is not None:
        return tr(info.label)
    parsed = parse(spec)
    return f"{parsed[1]} ({provider_label(parsed[0])})" if parsed else spec


def embedder_label(emb: AnyEmbedder) -> str:
    return local_embed.label() if isinstance(emb, LocalEmbedder) else label(f"{emb.provider}:{emb.model}")


def vector_key(spec: str) -> str | None:
    """Định danh vector của một bộ (không cần key) - để biết bộ đó đã đọc những đoạn nào."""
    if spec == LOCAL:
        return LocalEmbedder().key
    parsed = parse(spec)
    if parsed is None:
        return None
    info = find(spec)
    return f"{parsed[0]}:{parsed[1]}:{info.dim if info else DIM}"


def _env(env: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if env is None else env


def _disabled() -> set[str]:
    try:  # hãng người dùng đang tắt tạm thì không dùng để đọc hiểu
        from ..services.ai_config import load_disabled

        return load_disabled()
    except Exception:  # noqa: BLE001 - chưa có database (test / lúc khởi động)
        return set()


def base_url(provider: str, env: Mapping[str, str] | None = None) -> str:
    """Gốc API của hãng; đổi được bằng <HÃNG>_BASE_URL trong backend/.env (vd. key Voyage của MongoDB Atlas)."""
    env = os.environ if env is None else env
    return (env.get(f"{provider.upper()}_BASE_URL") or "").strip().rstrip("/") or PROVIDERS[provider].base_url


def availability(spec: str, env: Mapping[str, str] | None = None,
                 off: set[str] | None = None) -> tuple[AnyEmbedder | None, str | None]:
    """(bộ dùng được ngay, None) hoặc (None, lý do không dùng được - tiếng Việt)."""
    env = os.environ if env is None else env
    if spec == LOCAL:
        if local_ready():
            return LocalEmbedder(), None
        return None, tr("Chưa cài: tải về ở Cài đặt → Bộ cài.")
    parsed = parse(spec)
    if parsed is None:
        return None, tr("Không có bộ đọc hiểu này.")
    provider, model = parsed
    if provider == ONNX:
        m = onnx_models.BY_ID[model]
        if not onnx_models.ready(m):
            return None, onnx_models.unavailable_reason(m)
        return OnnxEmbedder(m), None
    name = provider_label(provider)
    if provider in (_disabled() if off is None else off):
        return None, tr("{provider} đang được tắt tạm trong Cài đặt.", provider=name)
    key = (env.get(KEY_ENV[provider]) or "").strip()
    if not key:
        return None, tr("Chưa có API key của {provider}.", provider=name)
    base = base_url(provider, env)
    info = find(spec)
    return Embedder(provider, model, key, base, info.dim if info else DIM), None


def make(spec: str, env: Mapping[str, str] | None = None, off: set[str] | None = None) -> AnyEmbedder | None:
    return availability(spec, env, off)[0]


def local_ready() -> bool:
    """E5 Small đã cài (thư viện + mô hình). Chỉ có thư viện (vd. mới cài BGE-M3) thì CHƯA: không tự tải E5."""
    return local_embed.packages_available() and local_embed.model_ready()


def local_specs() -> list[str]:
    """Bộ chạy trên máy ĐÃ CÀI, theo thứ tự ưu tiên làm bộ mặc định: E5 Small, rồi BGE-M3, Granite."""
    out = [LOCAL] if local_ready() else []
    return out + [f"{ONNX}:{m.id}" for m in onnx_models.MODELS if m.kind == "embed" and onnx_models.ready(m)]


def install_addon(spec: str) -> str | None:
    """Bộ chạy trên máy CHƯA CÀI: mã mục cần cài ở Cài đặt → Bộ cài (None = không phải bộ chạy trên máy / đã cài)."""
    if spec == LOCAL:
        return None if local_ready() else "local-embed"
    parsed = parse(spec)
    if parsed is None or parsed[0] != ONNX:
        return None
    m = onnx_models.BY_ID[parsed[1]]
    return None if onnx_models.ready(m) else m.addon


def default_spec(env: Mapping[str, str] | None = None, off: set[str] | None = None) -> str | None:
    """Bộ mặc định của ứng dụng (EMBEDDING_PROVIDER): "auto" = bộ chạy trên máy đã cài (local_specs), chưa cài bộ
    nào thì dùng API của hãng đầu tiên có key (Gemini rồi OpenAI)."""
    env = os.environ if env is None else env
    choice = settings.embedding_provider
    if choice == "off":
        return None
    if choice in ("auto", LOCAL):
        installed = local_specs()
        if installed:
            return installed[0]
        if choice == LOCAL:
            return None
    off = _disabled() if off is None else off
    for p in (["gemini", "openai"] if choice == "auto" else [choice]):
        if p not in off and (env.get(KEY_ENV[p]) or "").strip():
            return f"{p}:{settings.embedding_model or DEFAULT_MODELS[p]}"
    return None


def from_vector_key(vkey: str, env: Mapping[str, str] | None = None,
                    off: set[str] | None = None) -> AnyEmbedder | None:
    """Bộ tạo ra các vector có định danh này (để tìm bằng phần nó đã đọc), nếu còn dùng được. Vector bản mã hoá
    CŨ của cùng model vẫn tìm được (câu hỏi mã hoá như nhau) - dùng tạm trong lúc sổ tay đọc lại theo bản mới."""
    parts = split_key(vkey)
    if parts is None:
        return None
    provider, model, dim, tag = parts
    if provider == LOCAL:
        if model != local_embed.MODEL_NAME or dim != local_embed.DIM or not tag:
            return None
        return LocalEmbedder(tag=None if tag == local_embed.INDEX_VERSION else tag) if make(LOCAL, env, off) else None
    emb = make(f"{provider}:{model}", env, off)
    if emb is None or emb.key == vkey:
        return emb
    return replace(emb, dim=dim, tag=tag)  # type: ignore[type-var]


def queryable(emb: AnyEmbedder) -> bool:
    """Nhúng được câu hỏi ngay lúc này (bộ chạy trên máy phải tải model xong)."""
    return emb.ready() if isinstance(emb, (LocalEmbedder, OnnxEmbedder)) else True


@dataclass
class NotebookEmbedding:
    spec: str | None                   # bộ sổ tay đang dùng để đọc (đã quy về mặc định nếu cần)
    chosen: str | None                 # giá trị lưu trong notebooks.embedding (None = mặc định)
    reader: AnyEmbedder | None         # bộ đọc nền các đoạn còn thiếu (= bộ đang chọn)
    unavailable: str | None = None     # bộ đã chọn không dùng được (lý do) -> đang dùng bộ mặc định
    searcher: AnyEmbedder | None = None  # bộ dùng để tìm lúc này (có thể tạm là bộ khác đã đọc xong)
    total: int = 0                     # số đoạn của các nguồn đã xử lý xong
    tokens: int = 0                    # tổng token các đoạn đó
    covered: dict[str, tuple[int, int]] = field(default_factory=dict)  # định danh vector -> (đoạn, token)

    def embedded(self, emb: AnyEmbedder | None) -> int:
        return min(self.covered.get(emb.key, (0, 0))[0], self.total) if emb is not None else 0


def chosen_spec(conn: sqlite3.Connection, notebook_id: str) -> str | None:
    row = conn.execute("SELECT embedding FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    return (row["embedding"] or None) if row else None


def reader_for(conn: sqlite3.Connection, notebook_id: str, env: Mapping[str, str] | None = None,
               off: set[str] | None = None) -> NotebookEmbedding:
    """Bộ đang chọn của sổ tay (nhẹ: không đếm phần đã đọc)."""
    nb = NotebookEmbedding(None, chosen_spec(conn, notebook_id), None)
    if settings.embedding_provider == "off":
        return nb
    off = _disabled() if off is None else off
    if nb.chosen:
        emb, why = availability(nb.chosen, env, off)
        if emb is not None:
            nb.spec, nb.reader = nb.chosen, emb
            return nb
        nb.unavailable = why
    spec = default_spec(env, off)
    if spec:
        nb.spec, nb.reader = spec, make(spec, env, off)
    return nb


def coverage(conn: sqlite3.Connection, notebook_id: str) -> tuple[int, int, dict[str, tuple[int, int]]]:
    """(số đoạn, tổng token, {định danh vector: (số đoạn đã đọc, số token đã đọc)}) của sổ tay."""
    total, tokens = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(c.token_estimate), 0) FROM chunks c JOIN sources s ON s.id = c.source_id"
        " WHERE c.notebook_id = ? AND s.status = 'ready'", (notebook_id,)).fetchone()
    rows = conn.execute(
        "SELECT v.model, COUNT(*), COALESCE(SUM(c.token_estimate), 0) FROM chunks c"
        " JOIN sources s ON s.id = c.source_id JOIN chunk_vectors v ON v.chunk_id = c.id"
        " WHERE c.notebook_id = ? AND s.status = 'ready' GROUP BY v.model", (notebook_id,)).fetchall()
    return total, tokens, {r[0]: (r[1], r[2]) for r in rows}


def for_notebook(conn: sqlite3.Connection, notebook_id: str,
                 env: Mapping[str, str] | None = None) -> NotebookEmbedding:
    """Bộ đang chọn + bộ dùng để tìm lúc này + phần đã đọc của từng bộ."""
    off = _disabled()
    nb = reader_for(conn, notebook_id, env, off)
    if settings.embedding_provider == "off":
        return nb
    nb.total, nb.tokens, nb.covered = coverage(conn, notebook_id)
    best = -1
    if nb.reader is not None and queryable(nb.reader):
        nb.searcher, best = nb.reader, nb.embedded(nb.reader)
    if best < nb.total:
        # Bộ đang chọn chưa đọc xong: tạm tìm bằng bộ khác đã đọc được nhiều đoạn hơn (bằng nhau thì
        # giữ bộ đang chọn). Chỉ xét bộ còn dùng được (còn key, hãng không bị tắt).
        for vkey, (n, _) in sorted(nb.covered.items(), key=lambda kv: -kv[1][0]):
            if n <= best:
                break
            emb = from_vector_key(vkey, env, off)
            if emb is not None and queryable(emb):
                nb.searcher = emb
                break
    return nb


def option_specs(chosen: str | None, default: str | None) -> list[str]:
    specs = [m.spec for m in CATALOG]
    for extra in (chosen, default):  # model đặt riêng trong .env (EMBEDDING_MODEL) cũng hiện ra
        if extra and extra not in specs and parse(extra):
            specs.append(extra)
    return specs


def source_coverage(conn: sqlite3.Connection, notebook_id: str) -> tuple[dict[str, int], dict[str, dict[str, int]]]:
    """({nguồn: số đoạn}, {định danh vector: {nguồn: số đoạn đã đọc}}) - để hiện "đã đọc 5/7 nguồn"."""
    totals = {r[0]: r[1] for r in conn.execute(
        "SELECT c.source_id, COUNT(*) FROM chunks c JOIN sources s ON s.id = c.source_id"
        " WHERE c.notebook_id = ? AND s.status = 'ready' GROUP BY c.source_id", (notebook_id,))}
    done: dict[str, dict[str, int]] = {}
    for vkey, sid, n in conn.execute(
            "SELECT v.model, c.source_id, COUNT(*) FROM chunks c JOIN sources s ON s.id = c.source_id"
            " JOIN chunk_vectors v ON v.chunk_id = c.id WHERE c.notebook_id = ? AND s.status = 'ready'"
            " GROUP BY v.model, c.source_id", (notebook_id,)):
        done.setdefault(vkey, {})[sid] = n
    return totals, done


def options(conn: sqlite3.Connection, notebook_id: str, env: Mapping[str, str] | None = None) -> list[dict[str, Any]]:
    """Danh sách bộ đọc hiểu cho sổ tay: dùng được không (vì sao), đã đọc tới đâu (đoạn và nguồn), đọc nốt tốn
    bao nhiêu, bộ nào đang được TẠM dùng để tìm."""
    off = _disabled()
    if settings.embedding_provider == "off":
        nb = reader_for(conn, notebook_id, env, off)
        nb.total, nb.tokens, nb.covered = coverage(conn, notebook_id)
    else:
        nb = for_notebook(conn, notebook_id, env)
    total, tokens, covered = nb.total, nb.tokens, nb.covered
    src_totals, src_done = source_coverage(conn, notebook_id)
    search_key = nb.searcher.key if nb.searcher is not None else None
    default = default_spec(env, off)
    local_hint = None
    if local_embed.packages_available() and local_embed.active_variant() == "vien":
        from ..services.doclang import foreign_sources

        foreign = foreign_sources(conn, notebook_id)
        if foreign:  # bộ Việt–Anh–Pháp đọc loại tài liệu này kém hơn: gợi ý bộ Nâng cao
            local_hint = tr("Sổ tay có tài liệu {lang}: cài bộ đọc hiểu Nâng cao ở Cài đặt → Bộ cài "
                            "để AI hiểu tốt hơn.", lang=tr(foreign[0]["lang"]))
    out = []
    for spec in option_specs(nb.chosen, default):
        provider, model = parse(spec)  # type: ignore[misc]
        info = find(spec)
        if settings.embedding_provider == "off":
            emb, why = None, tr("Tìm theo ý nghĩa đang tắt trong cấu hình của ResearchBook.")
        else:
            emb, why = availability(spec, env, off)
        vkey = vector_key(spec) or ""
        done, done_tokens = covered.get(vkey, (0, 0))
        done = min(done, total)
        price = info.price_per_m if info else PRICES.get(model)
        pending = max(0, tokens - done_tokens) if done < total else 0
        free = spec == LOCAL or provider == ONNX
        if not free:  # số token hãng sẽ tính thật (tỉ lệ đã học / đo sẵn, services/tokencal.py)
            from ..services import tokencal

            pending = int(pending * tokencal.factor("embed", provider))
        per_source = src_done.get(vkey, {})
        out.append({
            "id": spec,
            "provider": provider,
            "label": label(spec),
            "price_per_m": price,
            "max_tokens": info.max_tokens if info else None,
            "available": emb is not None,
            "reason": why,
            # Thiếu key (khác với hãng đang tắt tạm): giao diện gợi ý "thêm key" đúng hãng.
            "needs_key": not free and not (_env(env).get(KEY_ENV[provider]) or "").strip(),
            # Bộ chạy trên máy chưa cài: giao diện dẫn tới Cài đặt → Bộ cài (không tự tải).
            "addon": install_addon(spec) if settings.embedding_provider != "off" else None,
            "hint": local_hint if spec == LOCAL else None,
            "selected": spec == nb.spec,
            "is_default": spec == default,
            "searching": bool(search_key) and vkey == search_key and spec != nb.spec,
            "embedded": done,
            "total": total,
            "sources_done": sum(1 for sid, n in src_totals.items() if per_source.get(sid, 0) >= n),
            "sources_total": len(src_totals),
            "pending_tokens": pending,
            "estimated_cost": 0.0 if free else (round(pending * price / 1e6, 6) if price is not None else None),
        })
    return out


def catalog_choices(env: Mapping[str, str] | None = None) -> list[dict[str, Any]]:
    """Mọi bộ trong danh sách, kèm dùng được không (vì sao) - cho ô "Bộ cho sổ tay mới" ở Cài đặt."""
    off = _disabled()
    out = []
    for m in CATALOG:
        if settings.embedding_provider == "off":
            emb, why = None, tr("Tìm theo ý nghĩa đang tắt trong cấu hình của ResearchBook.")
        else:
            emb, why = availability(m.spec, env, off)
        out.append({"id": m.spec, "provider": m.provider, "label": tr(m.label), "price_per_m": m.price_per_m,
                    "available": emb is not None, "reason": why,
                    "addon": install_addon(m.spec) if settings.embedding_provider != "off" else None})
    return out


def vector_label(vkey: str) -> tuple[str, str]:
    """(tên bộ, hãng) của một định danh vector - cho danh sách "dữ liệu đọc hiểu đã lưu"."""
    parts = split_key(vkey)
    if parts is None:
        return vkey, ""
    provider, model, _, _ = parts
    if provider == LOCAL:
        name = tr(local_embed.LABEL) if model == local_embed.MODEL_NAME else model
    else:
        name = label(f"{provider}:{model}")
    if not is_current(vkey):  # "Tên (chạy trên máy)" -> "Tên (chạy trên máy, bản mã hoá cũ)"
        name = (tr("{label}, bản mã hoá cũ)", label=name[:-1]) if name.endswith(")")
                else tr("{label} (bản mã hoá cũ)", label=name))
    return name, provider


def in_use(conn: sqlite3.Connection, env: Mapping[str, str] | None = None) -> dict[str, list[str]]:
    """Định danh vector -> các sổ tay đang đọc / tìm bằng bộ đó lúc này."""
    off = _disabled()
    out: dict[str, list[str]] = {}
    for (nid,) in conn.execute("SELECT id FROM notebooks").fetchall():
        reader = reader_for(conn, nid, env, off).reader
        if reader is not None:
            out.setdefault(reader.key, []).append(nid)
    return out


def storage(conn: sqlite3.Connection, env: Mapping[str, str] | None = None) -> list[dict[str, Any]]:
    """Dữ liệu đọc hiểu đã lưu theo từng bộ: số đoạn, dung lượng, số sổ tay có dữ liệu / đang dùng."""
    using = in_use(conn, env)
    rows = conn.execute(
        "SELECT v.model, COUNT(*), COALESCE(SUM(LENGTH(v.vector)), 0), COUNT(DISTINCT c.notebook_id)"
        " FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id GROUP BY v.model ORDER BY 3 DESC").fetchall()
    out = []
    for vkey, chunks, size, notebooks in rows:
        name, provider = vector_label(vkey)
        out.append({"key": vkey, "label": name, "provider": provider, "chunks": chunks, "bytes": size,
                    "notebooks": notebooks, "in_use": len(using.get(vkey, []))})
    return out


def delete_vectors(conn: sqlite3.Connection, vkey: str, env: Mapping[str, str] | None = None) -> int:
    """Xoá dữ liệu đọc hiểu của một bộ (giải phóng chỗ). Bộ đang được sổ tay nào dùng thì không xoá: xoá
    rồi sổ tay đó phải đọc lại từ đầu (có thể tốn phí) - hãy đổi bộ ở sổ tay đó trước."""
    users = in_use(conn, env).get(vkey, [])
    if users:
        raise ChoiceError(tr("Bộ này đang được {n} sổ tay dùng. Hãy đổi bộ đọc hiểu ở sổ tay đó trước "
                             "(xoá bây giờ sẽ phải đọc lại từ đầu).", n=len(users)))
    with conn:
        return conn.execute("DELETE FROM chunk_vectors WHERE model = ?", (vkey,)).rowcount


class ChoiceError(ValueError):
    """Không chọn được bộ đọc hiểu (thông báo tiếng Việt)."""


def set_choice(conn: sqlite3.Connection, notebook_id: str, spec: str | None,
               env: Mapping[str, str] | None = None) -> None:
    """Đổi bộ đọc hiểu của sổ tay (None = dùng bộ mặc định). Vector của bộ cũ được GIỮ LẠI."""
    spec = (spec or "").strip() or None
    if spec is not None:
        if settings.embedding_provider == "off":
            raise ChoiceError(tr("Tìm theo ý nghĩa đang tắt trong cấu hình của ResearchBook."))
        off = _disabled()
        if spec not in option_specs(chosen_spec(conn, notebook_id), default_spec(env, off)):
            raise ChoiceError(tr("Không có bộ đọc hiểu này."))
        emb, why = availability(spec, env, off)
        if emb is None:
            raise ChoiceError(why or tr("Bộ đọc hiểu này chưa dùng được."))
    with conn:
        conn.execute("UPDATE notebooks SET embedding = ? WHERE id = ?", (spec, notebook_id))
    from .embedding import clear_errors

    clear_errors(notebook_id)  # lỗi của bộ cũ không còn liên quan


__all__ = ["CATALOG", "LOCAL", "ChoiceError", "EmbedModel", "NotebookEmbedding", "availability", "base_url",
           "catalog_choices", "coverage", "default_spec", "delete_vectors", "embedder_label", "for_notebook",
           "from_vector_key", "in_use", "install_addon", "local_ready", "local_specs", "make", "options", "reader_for",
           "set_choice", "source_coverage", "storage", "vector_key", "vector_label"]
