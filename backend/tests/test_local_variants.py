"""Hai bản mô hình đọc hiểu chạy trên máy (Việt–Anh / Đa ngôn ngữ) và việc nhận ra tài liệu có chữ nước ngoài.

Không tải gì thật: gói npm giả (tệp .tgz nhỏ) qua máy chủ giả; thư mục mô hình là thư mục tạm.
"""

from __future__ import annotations

import hashlib
import shutil
import io
import tarfile

import httpx
import pytest
from test_retrieval import insert_source

from app.db import connect
from app.retrieval import local_embed
from app.retrieval.local_embed import LocalEmbedder, Variant
from app.retrieval.vien import foreign_script, is_vien


def test_detects_foreign_scripts():
    assert foreign_script("Kiểm thử hộp đen kiểm tra chức năng dựa trên đặc tả. Black-box testing." * 20) is None
    assert foreign_script("ぼくらの旅は、ここから始まる。夏の終わりに海へ。" * 10) == "tiếng Nhật"
    assert foreign_script("我们的旅程从这里开始。" * 20).startswith("chữ Hán")
    assert foreign_script("Привет, это документ на русском языке." * 10).startswith("chữ Kirin")
    # Vài ký tự lạ trong tài liệu tiếng Việt (tên riêng, trích dẫn): không tính.
    assert foreign_script("Bài viết của Müller về café. " + "Nội dung tiếng Việt dài. " * 200) is None
    assert is_vien("Hội nghị Bretton Woods năm 1944 — e = mc², ∑x ≥ 0")
    assert not is_vien("Ông Müller") and not is_vien("砂糖")


@pytest.fixture()
def models(monkeypatch, tmp_path):
    """Thư mục mô hình tạm + hai bản mô hình giả (tệp nhỏ)."""
    monkeypatch.delenv("LOCAL_EMBED_DIR", raising=False)
    monkeypatch.setattr(local_embed, "MODELS_DIR", tmp_path)
    blobs = {"model_quantized.onnx": b"onnx-nho" * 100, "tokenizer.json": b'{"model": {}}'}

    def files(prefix):
        return {n: (f"{prefix}{n}", hashlib.sha256(b).hexdigest(), len(b)) for n, b in blobs.items()}

    monkeypatch.setattr(local_embed, "VARIANTS", {
        "vien": Variant("vien", "e5-vien", files(""), ("researchbook-e5-vien", "1.0.0")),
        "multi": Variant("multi", "e5-multi", files("onnx/"), ("researchbook-e5-multi", "1.0.0"), hf_fallback=True),
    })
    local_embed._set(failed_at=0.0, phase="idle")
    return tmp_path, blobs


def _tgz(blobs: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in blobs.items():
            info = tarfile.TarInfo(f"package/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _serve(monkeypatch, payload: bytes, seen: list):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, content=payload, headers={"content-length": str(len(payload))})

    real = httpx.Client
    monkeypatch.setattr(local_embed.httpx, "Client", lambda *a, **kw: real(transport=httpx.MockTransport(handler)))


def test_vien_model_comes_from_npm_package(models, monkeypatch):
    tmp, blobs = models
    seen: list = []
    monkeypatch.setenv("RESEARCHBOOK_REGISTRY", "https://reg.test")
    _serve(monkeypatch, _tgz(blobs), seen)
    assert local_embed.active_variant() is None and not local_embed.model_ready()
    assert local_embed.ensure_model("vien")
    assert seen == ["https://reg.test/researchbook-e5-vien/-/researchbook-e5-vien-1.0.0.tgz"]
    assert local_embed.active_variant() == "vien" and (tmp / "e5-vien" / "tokenizer.json").read_bytes() == blobs["tokenizer.json"]
    assert not list((tmp / "e5-vien").glob("*.part")) and not list((tmp / "e5-vien").glob("*.tgz*"))
    assert local_embed.label() == "E5 Small · Việt–Anh (chạy trên máy)"


def test_multilingual_model_from_npm_then_hugging_face(models, monkeypatch):
    """Bộ Đa ngôn ngữ: tải từ npm (ổn định hơn ở Việt Nam); npm lỗi thì tải từng tệp từ Hugging Face."""
    tmp, blobs = models
    seen: list = []
    real = httpx.Client
    monkeypatch.setenv("RESEARCHBOOK_REGISTRY", "https://reg.test")
    _serve(monkeypatch, _tgz(blobs), seen)
    assert local_embed.ensure_model("multi")
    assert seen == ["https://reg.test/researchbook-e5-multi/-/researchbook-e5-multi-1.0.0.tgz"]
    shutil.rmtree(tmp / "e5-multi")

    seen.clear()

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if "reg.test" in str(request.url):
            return httpx.Response(503)
        name = str(request.url).rsplit("/", 1)[-1]
        return httpx.Response(200, content=blobs[name])

    monkeypatch.setattr(local_embed.httpx, "Client", lambda *a, **kw: real(transport=httpx.MockTransport(handler)))
    assert local_embed.ensure_model("multi")
    assert seen[0].startswith("https://reg.test/") and len(seen) == 3
    assert all("huggingface.co" in u for u in seen[1:])
    assert (tmp / "e5-multi" / "model_quantized.onnx").read_bytes() == blobs["model_quantized.onnx"]


def test_vien_has_no_hugging_face_fallback(models, monkeypatch):
    tmp, _ = models
    seen: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(503)

    real = httpx.Client
    monkeypatch.setattr(local_embed.httpx, "Client", lambda *a, **kw: real(transport=httpx.MockTransport(handler)))
    assert not local_embed.ensure_model("vien") and len(seen) == 1
    local_embed._set(failed_at=0.0, phase="idle", message=None)


def test_broken_package_is_rejected(models, monkeypatch):
    tmp, blobs = models
    _serve(monkeypatch, _tgz({**blobs, "tokenizer.json": b'{"sai": 1}' + b" " * 3}), [])
    assert not local_embed.ensure_model("vien")
    assert local_embed.state()["phase"] == "error" and not local_embed.variant_ready("vien")
    assert not list((tmp / "e5-vien").glob("*.part"))
    local_embed._set(failed_at=0.0, phase="idle", message=None)


def test_preferred_variant_and_superseded_copy(models):
    tmp, blobs = models
    for v in ("e5-vien", "e5-multi"):
        (tmp / v).mkdir()
        for name, data in blobs.items():
            (tmp / v / name).write_bytes(data)
    assert local_embed.active_variant() == "multi"       # chưa chọn: bản đọc được mọi thứ
    local_embed.set_preferred("vien")                    # người dùng vừa chuyển sang Việt–Anh
    assert local_embed.active_variant() == "vien"
    local_embed.drop_superseded()                        # lúc khởi động: chỉ giữ một bản
    assert (tmp / "e5-vien").exists() and not (tmp / "e5-multi").exists()


def test_switch_to_multilingual_rereads_only_foreign_chunks(client):
    nid = client.post("/api/notebooks", json={"title": "Song ngữ"}).json()["id"]
    conn = connect()
    try:
        insert_source(conn, nid, "Tiếng Việt", "Kiểm thử hộp đen dựa trên đặc tả.\n\n" * 5)
        insert_source(conn, nid, "Tiếng Nhật", "ぼくらの旅は、ここから始まる。\n\n" * 5)
        key = LocalEmbedder().key
        ids = [r[0] for r in conn.execute("SELECT id FROM chunks WHERE notebook_id = ?", (nid,))]
        with conn:
            conn.executemany("INSERT INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, x'00')",
                             [(i, key) for i in ids])
        assert local_embed.purge_foreign_vectors() == 1
        left = {r[0] for r in conn.execute(
            "SELECT s.title FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id JOIN sources s ON s.id = c.source_id"
            " WHERE c.notebook_id = ? AND v.model = ?", (nid, key))}
        assert left == {"Tiếng Việt"}   # đoạn tiếng Việt giữ vector (hai bản cho kết quả giống hệt)
    finally:
        conn.close()
        client.delete(f"/api/notebooks/{nid}")
