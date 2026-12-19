"""Hai bản mô hình đọc hiểu chạy trên máy (Việt–Anh–Pháp / Đa ngôn ngữ), tự cập nhật từ gói Việt–Anh cũ, và việc
nhận ra tài liệu có chữ nước ngoài.

Không tải gì thật: gói npm giả (tệp .tgz nhỏ) qua máy chủ giả; thư mục mô hình là thư mục tạm.
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import tarfile
import unicodedata
from pathlib import Path

import httpx
import pytest
from test_retrieval import insert_source

from app.db import connect
from app.retrieval import local_embed
from app.retrieval.local_embed import Legacy, LocalEmbedder, Variant
from app.retrieval.vien import GEN, allowed_chars, changed_since, foreign_script, is_vien, labels

FRENCH = ("« Mon cœur, ma sœur » : l'œuvre de Noël, le garçon naïf et l'aîné à L'Haÿ-les-Roses ; ça coûte ½ litre."
          "\u00a0Où\u202f? Là-bas, déjà vu.")


def test_detects_foreign_scripts():
    assert foreign_script("Kiểm thử hộp đen kiểm tra chức năng dựa trên đặc tả. Black-box testing." * 20) is None
    assert foreign_script("ぼくらの旅は、ここから始まる。夏の終わりに海へ。" * 10) == "tiếng Nhật"
    assert foreign_script("我们的旅程从这里开始。" * 20).startswith("chữ Hán")
    assert foreign_script("Привет, это документ на русском языке." * 10).startswith("chữ Kirin")
    # Vài ký tự lạ trong tài liệu tiếng Việt (tên riêng, trích dẫn): không tính.
    assert foreign_script("Bài viết của Gößling về café. " + "Nội dung tiếng Việt dài. " * 200) is None
    assert is_vien("Hội nghị Bretton Woods năm 1944 — e = mc², ∑x ≥ 0")
    assert not is_vien("Ông Gößling") and not is_vien("砂糖")


def test_french_is_read_exactly():
    """Tiếng Pháp thuộc bộ Việt–Anh–Pháp (vector giống hệt bản đầy đủ): không bị coi là chữ nước ngoài. Chữ Latin có
    dấu của tiếng khác (ß ä ö của tiếng Đức, ř ž ů của tiếng Séc, ł ą ę của tiếng Ba Lan) thì vẫn là."""
    assert is_vien(FRENCH) and is_vien(FRENCH.upper()) and is_vien("ŒUVRES COMPLÈTES — ÇA, NOËL, ÎLE, ÆSOPE")
    assert foreign_script(FRENCH * 20) is None
    assert not is_vien(FRENCH, gen=1)                      # gói Việt–Anh cũ (1.0.0) chưa có chữ tiếng Pháp
    latin = "chữ Latin có dấu khác (Đức, Ba Lan, Séc...)"
    assert latin in labels()
    assert foreign_script("Die Straße ist schön, die Mädchen hören Bären." * 20) == latin
    assert foreign_script("Příliš žluťoučký kůň úpěl ďábelské ódy." * 20) == latin
    assert foreign_script("Zażółć gęślą jaźń, łódź płynie." * 20) == latin
    # Văn bản được xét như tokenizer thấy (chuẩn hoá NFKC): chữ ghép "ﬁ", chữ toàn khổ, khoảng trắng đặc biệt.
    assert is_vien("ﬁn de l'œuvre ＡＢＣ\u2009!") and not is_vien("½", gen=1) and is_vien("½")


def test_allowed_chars_are_closed_under_normalization():
    """Mọi ký tự được phép, sau khi chuẩn hoá (như tokenizer), vẫn chỉ gồm ký tự được phép: nếu không, văn bản có ký tự
    đó tách từ khác bản đầy đủ (như ½ -> "1⁄2" ở gói 1.0.0)."""
    for gen in (GEN,):
        ok = allowed_chars(gen)
        bad = [c for c in ok if not all(x in ok or x.isspace() for x in unicodedata.normalize("NFKC", c))]
        assert bad == []
    assert allowed_chars(1) < allowed_chars()


def test_only_text_with_new_characters_changes_between_generations():
    assert changed_since("Mon cœur", 1) and changed_since("garçon", 1) and changed_since("« citation »", 1)
    assert changed_since("½ litre", 1)                     # "1⁄2": mảnh từ có "⁄" chỉ bản mới giữ
    assert not changed_since("Kiểm thử hộp đen — black-box", 1)
    assert not changed_since("砂糖と塩", 1)                 # chữ lạ: hai bản tách từ như nhau
    assert not changed_since("Mon cœur", GEN)


def test_pruned_package_matches_pins():
    """Gói npm researchbook-e5-vien trong mã nguồn: phiên bản + SHA-256 + kích thước khớp với chỗ ghim."""
    pkg = Path(__file__).resolve().parents[2] / "packages" / "researchbook-e5-vien"
    v = local_embed.VARIANTS["vien"]
    assert json.loads((pkg / "package.json").read_text(encoding="utf-8"))["version"] == v.npm[1] == local_embed.NPM_VERSION
    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    assert {n: (f["sha256"], f["size"]) for n, f in manifest["files"].items()} == {
        n: (sha, size) for n, (_, sha, size) in v.files.items()}
    assert v.gen == GEN and v.dirname.endswith(v.npm[1])
    # Phiên bản cũ nhận ra được bằng kích thước, không trùng phiên bản hiện tại.
    assert all(old.sizes != {n: s for n, (_, _, s) in v.files.items()} and old.gen < GEN for old in v.legacy)


@pytest.fixture()
def models(monkeypatch, tmp_path):
    """Thư mục mô hình tạm + hai bản mô hình giả (tệp nhỏ)."""
    monkeypatch.delenv("LOCAL_EMBED_DIR", raising=False)
    monkeypatch.setattr(local_embed, "MODELS_DIR", tmp_path)
    blobs = {"model_quantized.onnx": b"onnx-nho" * 100, "tokenizer.json": b'{"model": {}}'}

    def files(prefix):
        return {n: (f"{prefix}{n}", hashlib.sha256(b).hexdigest(), len(b)) for n, b in blobs.items()}

    monkeypatch.setattr(local_embed, "VARIANTS", {
        "vien": Variant("vien", "e5-vien", files(""), ("researchbook-e5-vien", "1.0.0"), gen=GEN),
        "multi": Variant("multi", "e5-multi", files("onnx/"), ("researchbook-e5-multi", "1.0.0"), hf_fallback=True),
    })
    local_embed._set(failed_at=0.0, phase="idle", variant=None)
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
    assert local_embed.label() == "E5 Small · Cơ bản (chạy trên máy)"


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


def _legacy_models(models, monkeypatch):
    """Máy còn gói Việt–Anh cũ (thế hệ 1, thư mục riêng, tệp khác kích thước); gói mới là `blobs`."""
    tmp, blobs = models
    old_blobs = {"model_quantized.onnx": b"onnx-cu" * 90, "tokenizer.json": b'{"cu": 1}'}
    v = local_embed.VARIANTS["vien"]
    legacy = Legacy("e5-vien-cu", {n: len(b) for n, b in old_blobs.items()}, 1)
    monkeypatch.setitem(local_embed.VARIANTS, "vien", Variant(v.id, v.dirname, v.files, v.npm, gen=GEN,
                                                              legacy=(legacy,)))
    (tmp / "e5-vien-cu").mkdir()
    for name, data in old_blobs.items():
        (tmp / "e5-vien-cu" / name).write_bytes(data)
    return tmp, blobs


def test_old_vien_package_is_upgraded_when_needed(models, monkeypatch):
    """Máy đã cài gói Việt–Anh 1.0.0: vẫn dùng nó để tìm; lần cần đọc tài liệu thì tải gói mới vào thư mục riêng, đọc
    lại đúng các đoạn hai gói tách từ khác nhau (có chữ tiếng Pháp), rồi xoá gói cũ. Tải lỗi (mất mạng, gói chưa phát
    hành): tạm đọc tiếp bằng gói cũ, 10 phút sau mới thử lại."""
    tmp, blobs = _legacy_models(models, monkeypatch)
    assert local_embed.active_variant() == "vien" and local_embed.model_ready()     # tìm được ngay bằng gói cũ
    assert local_embed.variant_outdated("vien") and local_embed.variant_gen("vien") == 1
    assert local_embed.model_dir() == tmp / "e5-vien-cu"
    assert tmp / "e5-vien-cu" in local_embed.variant_dirs("vien")                   # gỡ bộ cài thì xoá cả gói cũ

    purged: list = []
    monkeypatch.setattr(local_embed, "purge_vectors", lambda changed, note: purged.append(changed) or 0)
    seen: list = []

    def down(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(503)

    real = httpx.Client
    monkeypatch.setattr(local_embed.httpx, "Client", lambda *a, **kw: real(transport=httpx.MockTransport(down)))
    assert local_embed.ensure_model() and len(seen) == 1                           # tạm dùng gói cũ
    assert local_embed.state()["variant"] == "vien" and local_embed.state()["phase"] == "error"
    assert local_embed.model_ready() and local_embed.model_dir() == tmp / "e5-vien-cu" and not purged
    assert local_embed.ensure_model() and len(seen) == 1                           # chờ RETRY_AFTER rồi mới thử lại
    assert local_embed.variant_outdated("vien")

    local_embed._set(failed_at=0.0, phase="idle", message=None)
    monkeypatch.setattr(local_embed.httpx, "Client", real)
    _serve(monkeypatch, _tgz(blobs), seen)
    assert local_embed.ensure_model() and len(seen) == 2
    assert seen[-1].endswith("/researchbook-e5-vien/-/researchbook-e5-vien-1.0.0.tgz")
    assert local_embed.variant_current("vien") and not local_embed.variant_outdated("vien")
    assert local_embed.model_dir() == tmp / "e5-vien" and not (tmp / "e5-vien-cu").exists()
    [changed] = purged                                                              # đọc lại một lần, đúng các đoạn:
    assert changed("Titre\nMon cœur, ma sœur") and changed("Œuvres\nThe complete works")
    assert not changed("Kiểm thử\nKiểm thử hộp đen") and not changed("Japanese\n砂糖と塩")
    assert local_embed.ensure_model() and len(purged) == 1                          # đã là bản mới: không làm lại

    # Gói cũ không xoá được lúc cập nhật (tệp đang mở trên Windows): xoá ở lần khởi động sau.
    (tmp / "e5-vien-cu").mkdir()
    (tmp / "e5-vien-cu" / "tokenizer.json").write_bytes(b"{}")
    local_embed.drop_superseded()
    assert not (tmp / "e5-vien-cu").exists() and local_embed.variant_current("vien")


def test_drop_superseded_keeps_old_package_until_upgraded(models, monkeypatch):
    tmp, _ = _legacy_models(models, monkeypatch)
    (tmp / "e5-vien").mkdir()
    (tmp / "e5-vien" / "model_quantized.onnx.part").write_bytes(b"dang-tai")       # lần tải trước bị ngắt
    local_embed.drop_superseded()
    assert (tmp / "e5-vien-cu").exists() and not (tmp / "e5-vien").exists()
    assert local_embed.active_variant() == "vien"


def _vector_titles(conn, nid, key):
    return {r[0] for r in conn.execute(
        "SELECT s.title FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id JOIN sources s ON s.id = c.source_id"
        " WHERE c.notebook_id = ? AND v.model = ?", (nid, key))}


def _fill_vectors(conn, nid, key):
    ids = [r[0] for r in conn.execute("SELECT id FROM chunks WHERE notebook_id = ?", (nid,))]
    with conn:
        conn.executemany("INSERT OR REPLACE INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, x'00')",
                         [(i, key) for i in ids])


def test_switch_to_multilingual_rereads_only_foreign_chunks(client):
    nid = client.post("/api/notebooks", json={"title": "Song ngữ"}).json()["id"]
    conn = connect()
    try:
        insert_source(conn, nid, "Tiếng Việt", "Kiểm thử hộp đen dựa trên đặc tả.\n\n" * 5)
        insert_source(conn, nid, "Tiếng Nhật", "ぼくらの旅は、ここから始まる。\n\n" * 5)
        insert_source(conn, nid, "Tiếng Pháp", (FRENCH + "\n\n") * 3)
        key = LocalEmbedder().key
        _fill_vectors(conn, nid, key)
        assert local_embed.purge_foreign_vectors() == 1
        # Đoạn tiếng Việt / Pháp giữ vector (hai bản cho kết quả giống hệt).
        assert _vector_titles(conn, nid, key) == {"Tiếng Việt", "Tiếng Pháp"}
        # Vừa dùng gói Việt–Anh cũ (chưa có chữ tiếng Pháp): đoạn tiếng Pháp cũng được đọc lại.
        _fill_vectors(conn, nid, key)
        assert local_embed.purge_foreign_vectors(1) == 2
        assert _vector_titles(conn, nid, key) == {"Tiếng Việt"}
    finally:
        conn.close()
        client.delete(f"/api/notebooks/{nid}")


def test_upgrade_rereads_chunks_with_new_characters_in_text_or_title(client):
    """Cập nhật từ gói Việt–Anh cũ: chỉ đọc lại đoạn có chữ tiếng Pháp - trong nội dung HOẶC tiêu đề kèm đoạn (tên
    nguồn, cũng được mã hoá cùng đoạn). Đoạn tiếng Việt / Anh, kể cả đoạn chữ Nhật (hai gói đọc như nhau), giữ nguyên."""
    nid = client.post("/api/notebooks", json={"title": "Cập nhật"}).json()["id"]
    conn = connect()
    try:
        insert_source(conn, nid, "Tiếng Việt", "Kiểm thử hộp đen dựa trên đặc tả.\n\n" * 5)
        insert_source(conn, nid, "Tiếng Nhật", "ぼくらの旅は、ここから始まる。\n\n" * 5)
        insert_source(conn, nid, "Tiếng Pháp", (FRENCH + "\n\n") * 3)
        insert_source(conn, nid, "Œuvres choisies", "The complete works, in English.\n\n" * 5)
        key = LocalEmbedder().key
        _fill_vectors(conn, nid, key)
        n = local_embed.purge_vectors(lambda text: changed_since(text, 1), "đọc lại %d đoạn")  # i18n-ignore
        assert n == 2 and _vector_titles(conn, nid, key) == {"Tiếng Việt", "Tiếng Nhật"}
    finally:
        conn.close()
        client.delete(f"/api/notebooks/{nid}")
