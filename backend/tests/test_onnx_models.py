from __future__ import annotations

import hashlib
import os
from pathlib import Path

import httpx
import pytest
from test_retrieval import insert_source

from app.config import settings
from app.db import connect
from app.retrieval import choice, embedding, onnx_models, rerank, retrieve
from app.retrieval.embedding import EmbeddingError, embed_pending
from app.retrieval.onnx_models import OnnxEmbedder, OnnxModel, RemoteFile

GRANITE = "onnx:granite-97m-r2"
BGE = "onnx:bge-m3"
REAL_DIR = os.getenv("RB_REAL_ONNX_DIR", "")


def _no_download(*args, **kwargs):
    raise AssertionError("không được tự tải mô hình (chỉ tải khi bấm cài ở Cài đặt → Bộ cài)")


@pytest.fixture()
def db():
    conn = connect()
    yield conn
    conn.close()


@pytest.fixture()
def nid(client, db):
    nb = client.post("/api/notebooks", json={"title": "Trên máy"}).json()["id"]
    yield nb
    client.delete(f"/api/notebooks/{nb}")


@pytest.fixture()
def fake_onnx(monkeypatch):
    monkeypatch.setattr(settings, "embedding_provider", "auto")
    monkeypatch.setattr(onnx_models, "packages_available", lambda: True)
    monkeypatch.setattr(onnx_models, "downloaded", lambda m: True)
    monkeypatch.setattr(embedding, "embed_in_background", lambda notebook_id=None: None)
    seen: list[tuple[str, int]] = []

    def fake_embed(m, texts):
        seen.append((m.id, len(texts)))
        out = []
        for t in texts:
            v = [0.0] * m.dim
            v[0 if ("thăng long" in t.lower() or "kinh đô" in t.lower()) else 1] = 1.0
            out.append(v)
        return out, 7 * len(texts)

    monkeypatch.setattr(onnx_models, "embed_texts", fake_embed)
    return seen


def test_catalog_and_choice_parse():
    assert {GRANITE, BGE} <= {m.spec for m in choice.CATALOG}
    assert choice.parse(GRANITE) == ("onnx", "granite-97m-r2")
    assert choice.parse("onnx:bge-reranker-v2-m3") is None and choice.parse("onnx:nope") is None
    assert choice.vector_key(BGE) == "onnx:bge-m3:1024"
    assert OnnxEmbedder(onnx_models.BY_ID["bge-m3"]).key == "onnx:bge-m3:1024"
    for m in onnx_models.MODELS:
        assert m.license in ("MIT", "Apache-2.0") and len(m.revision) == 40
        assert all(len(f.sha256) == 64 and f.size > 0 for f in m.files.values())
    # Mỗi mô hình là một mục riêng ở Cài đặt → Bộ cài; không còn cờ / hàm tự tải.
    from app.services import addons

    assert all(addons.find(m.addon) is not None for m in onnx_models.MODELS)
    assert not hasattr(onnx_models, "auto_download") and not hasattr(onnx_models, "ensure_in_background")


def test_local_model_options_are_free_and_selectable(client, db, nid, fake_onnx, monkeypatch):
    sid = insert_source(db, nid, "Sử", "Chương 1. Lúa nước.\n\nChương 2. Kinh đô dời về Thăng Long năm 1010.")
    monkeypatch.setattr(onnx_models, "downloaded", lambda m: m.id != "bge-m3")
    monkeypatch.setattr(onnx_models, "ensure", _no_download)
    opts = {o["id"]: o for o in client.get(f"/api/notebooks/{nid}/embeddings").json()}
    g, b = opts[GRANITE], opts[BGE]
    assert g["available"] and not g["needs_key"] and g["estimated_cost"] == 0 and g["price_per_m"] is None
    assert g["label"].startswith("Granite 97M") and g["hint"] is None and g["addon"] is None
    # Chưa cài: không chọn được, báo rõ dung lượng và mục cần cài (không tự tải).
    assert not b["available"] and b["addon"] == "onnx-bge-m3"
    assert "Chưa cài" in b["reason"] and "MB" in b["reason"] and "Bộ cài" in b["reason"]
    r = client.put(f"/api/notebooks/{nid}/embedding", json={"embedding": BGE})
    assert r.status_code == 422 and "Chưa cài" in r.json()["detail"]
    choices = {c["id"]: c for c in client.get("/api/settings/embedding").json()["choices"]}
    assert not choices[BGE]["available"] and choices[BGE]["addon"] == "onnx-bge-m3"
    assert choices[GRANITE]["available"] and choices[GRANITE]["addon"] is None
    assert client.put("/api/settings/embedding/new-notebooks", json={"embedding": BGE}).status_code == 422

    r = client.put(f"/api/notebooks/{nid}/embedding", json={"embedding": GRANITE})
    assert r.status_code == 200
    embed_pending(nid)
    keys = {r[0] for r in db.execute("SELECT v.model FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id"
                                     " WHERE c.source_id = ?", (sid,))}
    assert keys == {"onnx:granite-97m-r2:384"}
    assert any(m == "granite-97m-r2" for m, _ in fake_onnx)
    assert db.execute("SELECT COUNT(*) FROM usage_log WHERE provider = 'onnx'").fetchone()[0] == 0

    result = retrieve(db, nid, "thủ đô Thăng Long", mode="search", top_k=3)
    assert "semantic" in result.retrievers
    assert "Thăng Long" in result.chunks[0].content
    local = client.post(f"/api/notebooks/{nid}/retrieve",
                        json={"query": "thủ đô Thăng Long", "mode": "search", "local_only": True}).json()
    assert "semantic" in local["retrievers"]
    found = client.post("/api/search", json={"query": "thủ đô Thăng Long"}).json()
    assert "semantic" in found["retrievers"]


def test_local_model_needs_packages(monkeypatch):
    monkeypatch.setattr(onnx_models, "packages_available", lambda: False)
    emb, why = choice.availability(GRANITE)
    assert emb is None and "Bộ cài" in why
    ranker, why = rerank.availability("onnx:bge-reranker-v2-m3")
    assert ranker is None and "Bộ cài" in why


def _fake_model(tmp_path, payloads: dict[str, bytes], sha_override: dict[str, str] | None = None) -> OnnxModel:
    files = {name: RemoteFile(f"x/{name}", (sha_override or {}).get(name) or hashlib.sha256(data).hexdigest(),
                              len(data)) for name, data in payloads.items()}
    return OnnxModel("fake", "embed", "Fake", "", "org/fake", "a" * 40, files, "MIT", dim=4)


def _transport(payloads: dict[str, bytes], calls: list[str]):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        name = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, content=payloads[name]) if name in payloads else httpx.Response(404)
    return httpx.MockTransport(handler)


def test_download_checks_hash_and_resumes(tmp_path, monkeypatch):
    monkeypatch.setenv("ONNX_MODELS_DIR", str(tmp_path))
    # Máy CI không cài thư viện chạy mô hình (onnxruntime...): câu báo lỗi tải phải giống nhau ở mọi máy.
    monkeypatch.setattr(onnx_models, "packages_available", lambda: True)
    payloads = {"model.onnx": b"onnx-bytes" * 100, "tokenizer.json": b'{"x": 1}'}
    m = _fake_model(tmp_path, payloads)
    calls: list[str] = []
    assert onnx_models.ensure(m, transport=_transport(payloads, calls)) is True
    assert onnx_models.downloaded(m) and onnx_models.state("fake")["phase"] == "ready"
    assert all(p.startswith(f"/org/fake/resolve/{'a' * 40}/x/") for p in calls)
    assert (tmp_path / m.dirname / "model.onnx").read_bytes() == payloads["model.onnx"]

    (tmp_path / m.dirname / "tokenizer.json").unlink()
    calls.clear()
    assert onnx_models.ensure(m, transport=_transport(payloads, calls)) is True
    assert calls == [f"/org/fake/resolve/{'a' * 40}/x/tokenizer.json"]

    bad = _fake_model(tmp_path, payloads, {"model.onnx": "0" * 64})
    bad = OnnxModel("bad", "embed", "Bad", "", "org/bad", "b" * 40, bad.files, "MIT", dim=4)
    assert onnx_models.ensure(bad, transport=_transport(payloads, [])) is False
    assert onnx_models.state("bad")["phase"] == "error" and not onnx_models.state("bad")["no_space"]
    assert not (tmp_path / bad.dirname / "model.onnx").exists()
    assert not list((tmp_path / bad.dirname).glob("*.part"))
    assert "Chưa cài" in onnx_models.unavailable_reason(bad)

    # Ổ đĩa đầy: báo riêng (Bộ cài hiện "không đủ chỗ trống"), không tải gì.
    full = OnnxModel("full", "embed", "Full", "", "org/full", "c" * 40, m.files, "MIT", dim=4)
    monkeypatch.setattr(onnx_models.shutil, "disk_usage", lambda p: type("U", (), {"free": 0})())
    calls.clear()
    assert onnx_models.ensure(full, transport=_transport(payloads, calls)) is False
    assert onnx_models.state("full")["no_space"] and calls == []


def test_local_reranker_never_downloads(monkeypatch):
    """Bộ xếp hạng lại chạy trên máy chưa cài: không dùng được, báo "Chưa cài" + mục cần cài, KHÔNG tự tải."""
    monkeypatch.setattr(onnx_models, "packages_available", lambda: True)
    monkeypatch.setattr(onnx_models, "ensure", _no_download)
    monkeypatch.setattr(onnx_models, "downloaded", lambda m: False)
    ranker, why = rerank.availability("onnx:bge-reranker-v2-m3")
    assert ranker is None and "Chưa cài" in why and "Bộ cài" in why
    ids = {c["id"]: c for c in rerank.choices()}
    assert not ids["onnx:bge-reranker-v2-m3"]["available"]
    assert ids["onnx:bge-reranker-v2-m3"]["addon"] == "onnx-bge-reranker-v2-m3"
    assert ids["voyage:rerank-3"]["addon"] is None
    # Đang bật mà vừa bị gỡ: giữ thứ tự cũ (lỗi), không tải lại.
    with pytest.raises(EmbeddingError):
        rerank.Reranker("onnx", "bge-reranker-v2-m3", "").rank("câu hỏi", ["a", "b"])

    monkeypatch.setattr(onnx_models, "downloaded", lambda m: True)
    ranker, why = rerank.availability("onnx:bge-reranker-v2-m3")
    assert ranker is not None and why is None and ranker.price_per_m == 0.0
    monkeypatch.setattr(onnx_models, "rerank_scores", lambda m, q, docs: ([0.1, 0.9, 0.5], 30))
    ranked, tokens = ranker.rank("câu hỏi", ["a", "b", "c"])
    assert [i for i, _ in ranked] == [1, 2, 0] and tokens == 30
    ids = {c["id"]: c for c in rerank.choices()}
    assert ids["onnx:bge-reranker-v2-m3"]["available"] and ids["onnx:bge-reranker-v2-m3"]["price_per_m"] == 0.0
    assert ids["onnx:bge-reranker-v2-m3"]["addon"] is None


def test_enabling_local_reranker_needs_install(client, monkeypatch):
    monkeypatch.setattr(onnx_models, "packages_available", lambda: True)
    monkeypatch.setattr(onnx_models, "downloaded", lambda m: False)
    monkeypatch.setattr(onnx_models, "ensure", _no_download)
    try:
        r = client.put("/api/settings/embedding/rerank", json={"rerank": "onnx:bge-reranker-v2-m3"}).json()
        assert not r["ok"] and "Chưa cài" in r["message"] and r["settings"]["rerank"] is None
        # Đã cài: bật luôn, không nạp mô hình chỉ để gửi thử.
        monkeypatch.setattr(onnx_models, "downloaded", lambda m: True)
        monkeypatch.setattr(onnx_models, "rerank_scores", _no_download)
        r = client.put("/api/settings/embedding/rerank", json={"rerank": "onnx:bge-reranker-v2-m3"}).json()
        assert r["ok"] and r["settings"]["rerank"] == "onnx:bge-reranker-v2-m3"
    finally:
        client.put("/api/settings/embedding/rerank", json={"rerank": None})


def test_nothing_downloads_without_install(client, db, nid, fake_onnx, monkeypatch):
    """Khởi động, đọc nguồn, chọn bộ: không bao giờ tự tải. Sổ tay chọn bộ đã bị gỡ thì dùng bộ mặc định."""
    monkeypatch.setattr(onnx_models, "ensure", _no_download)
    monkeypatch.setattr(onnx_models, "downloaded", lambda m: m.id == "granite-97m-r2")
    insert_source(db, nid, "Sử", "Chương 2. Kinh đô dời về Thăng Long năm 1010.")
    assert client.put(f"/api/notebooks/{nid}/embedding", json={"embedding": GRANITE}).status_code == 200
    monkeypatch.setattr(onnx_models, "downloaded", lambda m: False)   # vừa gỡ Granite ở Bộ cài
    monkeypatch.setattr(choice, "local_ready", lambda: False)
    nb = choice.reader_for(db, nid)
    assert nb.chosen == GRANITE and nb.reader is None and "Chưa cài" in nb.unavailable
    assert OnnxEmbedder(onnx_models.BY_ID["granite-97m-r2"]).prepare() is False
    assert embed_pending(nid) == 0
    st = client.get(f"/api/notebooks/{nid}/index-status").json()
    assert "Chưa cài" in st["message"]
    assert choice.default_spec() is None   # không bộ chạy trên máy nào đã cài, không key


def test_startup_never_downloads(monkeypatch):
    """Bản 1.9.10 tự tải BGE-M3 + Granite (~700 MB) lúc khởi động khi máy có thư viện: không còn nữa."""
    from fastapi.testclient import TestClient

    from app.main import app

    from app.retrieval import local_embed

    calls: list[str] = []
    monkeypatch.setattr(onnx_models, "packages_available", lambda: True)
    monkeypatch.setattr(onnx_models, "ensure", lambda m, transport=None: calls.append(m.id) or False)
    # Máy chỉ có thư viện (vd. mới cài BGE-M3) mà chưa cài E5 Small: E5 cũng không được tự tải.
    monkeypatch.setattr(local_embed, "_packages", True)
    monkeypatch.setattr(local_embed, "model_ready", lambda: False)
    monkeypatch.setattr(local_embed, "ensure_model", lambda variant=None: calls.append(f"e5-{variant}") or False)
    monkeypatch.setattr(settings, "embedding_provider", "auto")
    with TestClient(app, base_url="http://127.0.0.1:8000") as c:
        assert c.get("/api/health").status_code == 200
        import time

        time.sleep(0.3)   # việc nền lúc khởi động (đọc nguồn...) đã chạy
    assert calls == []


@pytest.mark.skipif(not REAL_DIR, reason="đặt RB_REAL_ONNX_DIR tới thư mục đã tải mô hình thật")
def test_real_models_rank_vietnamese(monkeypatch):
    monkeypatch.setenv("ONNX_MODELS_DIR", REAL_DIR)
    q = "Ngô Quyền đánh thắng quân Nam Hán ở đâu?"
    docs = ["Năm 938, Ngô Quyền dùng cọc gỗ trên sông Bạch Đằng để đánh tan quân Nam Hán.",
            "Quang hợp là quá trình cây xanh dùng ánh sáng để tạo chất hữu cơ.",
            "Lý Thái Tổ dời đô từ Hoa Lư về Thăng Long năm 1010."]
    for model_id in ("granite-97m-r2", "bge-m3"):
        m = onnx_models.BY_ID[model_id]
        if not Path(onnx_models.model_dir(m)).exists():
            pytest.skip(f"chưa tải {model_id}")
        [qv], _ = onnx_models.embed_texts(m, [q])
        dv, _ = onnx_models.embed_texts(m, docs)
        sims = [sum(a * b for a, b in zip(qv, d)) for d in dv]
        assert len(qv) == m.dim and sims.index(max(sims)) == 0
        assert abs(sum(x * x for x in qv) - 1) < 1e-3
    scores, _ = onnx_models.rerank_scores(onnx_models.BY_ID["bge-reranker-v2-m3"], q, docs)
    assert scores.index(max(scores)) == 0 and scores[0] > 0.9 and max(scores[1:]) < 0.1
