"""Dung lượng file gốc: bỏ file gốc sau khi xử lý mà vẫn giữ nội dung, trích dẫn, số trang và "Xử lý lại"."""

from __future__ import annotations

import os
import time

from conftest import FIXTURES, wait_for_source

from app.config import settings
from app.db import connect
from app.remote_gate import host_only
from app.services import backup


def _upload_pdf(client, notebook_id: str, name: str = "a.pdf") -> dict:
    pdf = (FIXTURES / "sample.pdf").read_bytes()
    r = client.post(f"/api/notebooks/{notebook_id}/sources/upload",
                    files=[("files", (name, pdf, "application/pdf"))])
    assert r.status_code == 201, r.text
    return wait_for_source(client, r.json()["created"][0]["id"])


def _files(notebook_id: str) -> list:
    folder = settings.uploads_dir / notebook_id
    return [p for p in folder.iterdir() if p.is_file()] if folder.is_dir() else []


def _set_keep(client, keep: bool) -> dict:
    r = client.put("/api/storage/settings", json={"keep_originals": keep})
    assert r.status_code == 200, r.text
    return r.json()


def test_free_one_source_keeps_content_and_reprocess(client, notebook):
    src = _upload_pdf(client, notebook["id"])
    assert src["status"] == "ready" and src["has_file"] is True
    before = client.get(f"/api/sources/{src['id']}/content").json()
    info = client.get("/api/storage").json()
    nb = next(n for n in info["notebooks"] if n["notebook_id"] == notebook["id"])
    assert nb["files"] == 1 and nb["freeable_count"] == 1 and nb["freeable_bytes"] > 0

    r = client.post(f"/api/sources/{src['id']}/free-original")
    assert r.status_code == 200 and r.json()["has_file"] is False
    assert _files(notebook["id"]) == []
    after = client.get(f"/api/sources/{src['id']}/content").json()
    assert after["text"] == before["text"] and after["pages"] == before["pages"]
    assert len(after["chunks"]) == len(before["chunks"])
    nb = next(n for n in client.get("/api/storage").json()["notebooks"] if n["notebook_id"] == notebook["id"])
    assert nb["original_bytes"] == 0 and nb["freeable_count"] == 0 and nb["data_bytes"] > 0

    # "Xử lý lại" khi không còn file gốc: chia đoạn lại từ phần chữ đã lưu, giữ số trang.
    r = client.post(f"/api/sources/{src['id']}/reprocess")
    assert r.status_code == 200, r.text
    again = wait_for_source(client, src["id"])
    assert again["status"] == "ready" and again["page_count"] == src["page_count"]
    redo = client.get(f"/api/sources/{src['id']}/content").json()
    assert redo["text"] == before["text"] and redo["pages"] == before["pages"]
    assert [c["page"] for c in redo["chunks"]] == [c["page"] for c in before["chunks"]]

    # Gọi lại lần nữa: không lỗi, không đổi gì.
    assert client.post(f"/api/sources/{src['id']}/free-original").json()["has_file"] is False


def test_keep_originals_off_drops_file_after_processing(client, notebook):
    assert client.get("/api/storage").json()["keep_originals"] is True  # mặc định giữ file gốc
    _set_keep(client, False)
    try:
        src = _upload_pdf(client, notebook["id"])
        assert src["status"] == "ready" and src["has_file"] is False and src["chunk_count"] > 0
        assert _files(notebook["id"]) == []
        assert client.get(f"/api/sources/{src['id']}/content").status_code == 200

        # Nguồn lỗi vẫn giữ file để người dùng bấm "Xử lý lại".
        bad = client.post(f"/api/notebooks/{notebook['id']}/sources/upload",
                          files=[("files", ("hong.pdf", b"%PDF-1.4 not really a pdf", "application/pdf"))])
        bad_src = wait_for_source(client, bad.json()["created"][0]["id"])
        assert bad_src["status"] == "error" and bad_src["has_file"] is True
        assert client.post(f"/api/sources/{bad_src['id']}/free-original").status_code == 409
        assert len(_files(notebook["id"])) == 1
    finally:
        assert _set_keep(client, True)["keep_originals"] is True


def test_free_all_in_one_notebook_only(client, notebook):
    other = client.post("/api/notebooks", json={"title": "Khác"}).json()
    try:
        a = _upload_pdf(client, notebook["id"])
        b = _upload_pdf(client, other["id"], "b.pdf")
        r = client.post("/api/storage/free", json={"notebook_id": notebook["id"]})
        assert r.status_code == 200 and r.json()["freed_count"] == 1 and r.json()["freed_bytes"] > 0
        assert client.get(f"/api/sources/{a['id']}").json()["has_file"] is False
        assert client.get(f"/api/sources/{b['id']}").json()["has_file"] is True
        assert len(_files(other["id"])) == 1
        assert client.post("/api/storage/free", json={"notebook_id": "khong-co"}).status_code == 404
    finally:
        client.delete(f"/api/notebooks/{other['id']}")


def test_export_import_without_originals(client, notebook):
    src = _upload_pdf(client, notebook["id"])
    client.post(f"/api/sources/{src['id']}/free-original")
    r = client.get(f"/api/notebooks/{notebook['id']}/export.zip")
    assert r.status_code == 200
    imp = client.post("/api/notebooks/import", files={"file": ("nb.zip", r.content, "application/zip")})
    assert imp.status_code in (200, 201), imp.text
    nid = imp.json()["notebook_id"]
    try:
        [copy] = client.get(f"/api/notebooks/{nid}/sources").json()
        assert copy["status"] == "ready" and copy["has_file"] is False
        assert client.post(f"/api/sources/{copy['id']}/reprocess").status_code == 200
        assert wait_for_source(client, copy["id"])["status"] == "ready"
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_storage_writes_are_host_only():
    assert host_only("/api/storage/free", "POST")
    assert host_only("/api/storage/settings", "PUT")
    assert not host_only("/api/storage", "GET")


def _old(path, hours: float = 2) -> None:
    t = time.time() - hours * 3600
    os.utime(path, (t, t))


def _item(info: dict, key: str) -> dict:
    return next(i for i in info["cleanup"] if i["key"] == key)


def test_overview_categories_add_up(client, notebook):
    _upload_pdf(client, notebook["id"])
    info = client.get("/api/storage").json()
    keys = [c["key"] for c in info["categories"]]
    assert keys[:3] == ["originals", "content", "vectors"] and "temp" in keys and "models" in keys
    assert info["total_bytes"] == sum(c["bytes"] for c in info["categories"])
    cat = {c["key"]: c["bytes"] for c in info["categories"]}
    assert cat["originals"] > 0 and cat["content"] > 0
    assert info["database"]["file_bytes"] >= info["database"]["content_bytes"]
    assert {i["key"] for i in info["cleanup"]} == {"temp", "database", "unused_vectors", "originals", "old_backups",
                                                    "all_backups"}
    assert _item(info, "temp")["recommended"] and not _item(info, "originals")["recommended"]
    assert info["disk"]["total_bytes"] > 0


def test_cleanup_temp_removes_only_old_orphans(client, notebook):
    src = _upload_pdf(client, notebook["id"])
    folder = settings.uploads_dir / notebook["id"]
    old_orphan = folder / "mo-coi.pdf"
    old_orphan.write_bytes(b"x" * 5000)
    _old(old_orphan)
    fresh = folder / "dang-tai.pdf"          # file vừa ghi (có thể đang tải lên): không đụng
    fresh.write_bytes(b"y" * 100)
    gone_nb = settings.uploads_dir / "notebook-da-xoa"
    gone_nb.mkdir(exist_ok=True)
    (gone_nb / "a.docx").write_bytes(b"z" * 3000)
    _old(gone_nb / "a.docx")
    audio = folder / "audio"
    audio.mkdir(exist_ok=True)
    (audio / "ghi-chu-da-xoa.mp3").write_bytes(b"m" * 2000)
    _old(audio / "ghi-chu-da-xoa.mp3")
    real = settings.uploads_dir / client.get(f"/api/sources/{src['id']}").json()["notebook_id"]
    _old(next(p for p in real.iterdir() if p.is_file() and p.name.startswith(src["id"])))

    item = _item(client.get("/api/storage").json(), "temp")
    assert item["count"] >= 3 and item["bytes"] >= 10000
    r = client.post("/api/storage/cleanup", json={"keys": ["temp"]})
    assert r.status_code == 200, r.text
    assert r.json()["results"][0]["freed_bytes"] >= 10000
    assert not old_orphan.exists() and not (gone_nb / "a.docx").exists()
    assert not (audio / "ghi-chu-da-xoa.mp3").exists()
    assert fresh.exists()                      # còn mới: giữ
    assert client.get(f"/api/sources/{src['id']}").json()["has_file"] is True   # file của nguồn: giữ
    assert len([p for p in folder.iterdir() if p.is_file() and p.name.startswith(src["id"])]) == 1
    fresh.unlink()


def test_cleanup_database_compacts_and_search_still_works(client, notebook):
    text = "Lịch sử hình thành vùng đất Nam Bộ gắn với quá trình khai hoang lập ấp. " * 4000
    sid = client.post(f"/api/notebooks/{notebook['id']}/sources/text", json={"text": text}).json()["id"]
    wait_for_source(client, sid)
    keep = client.post(f"/api/notebooks/{notebook['id']}/sources/text",
                       json={"text": "Phù sa sông Hậu bồi đắp ruộng đồng."}).json()["id"]
    wait_for_source(client, keep)
    client.delete(f"/api/sources/{sid}")
    conn = connect()
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    assert _item(client.get("/api/storage").json(), "database")["bytes"] > 0
    r = client.post("/api/storage/cleanup", json={"keys": ["database"]})
    assert r.status_code == 200 and r.json()["results"][0]["error"] is None, r.text
    assert r.json()["freed_bytes"] > 0
    info = client.get("/api/storage").json()
    assert info["database"]["free_bytes"] == 0
    conn = connect()
    try:
        hits = conn.execute("SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH 'phu sa'").fetchall()
        exact = conn.execute("SELECT rowid FROM chunks_fts_exact WHERE chunks_fts_exact MATCH '\"phù sa\"'").fetchall()
    finally:
        conn.close()
    assert hits and exact


def test_cleanup_unused_vectors(client, notebook):
    sid = client.post(f"/api/notebooks/{notebook['id']}/sources/text", json={"text": "Một đoạn ngắn."}).json()["id"]
    wait_for_source(client, sid)
    conn = connect()
    try:
        chunk = conn.execute("SELECT id FROM chunks WHERE source_id = ?", (sid,)).fetchone()[0]
        with conn:
            conn.execute("INSERT INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, ?)",
                         (chunk, "voyage:bo-cu-khong-dung:4", b"\0" * 16))
    finally:
        conn.close()
    info = client.get("/api/storage").json()
    assert any(e["key"] == "voyage:bo-cu-khong-dung:4" and e["in_use"] == 0 for e in info["embeddings"])
    assert _item(info, "unused_vectors")["count"] >= 1
    r = client.post("/api/storage/cleanup", json={"keys": ["unused_vectors"]})
    assert r.status_code == 200, r.text
    assert all(e["key"] != "voyage:bo-cu-khong-dung:4" for e in client.get("/api/storage").json()["embeddings"])


def test_cleanup_old_backups_keeps_newest_of_each_kind(client, tmp_path):
    d = backup.backups_dir()
    parked = tmp_path / "parked"   # bản sao lưu thật do test khác tạo: cất tạm để test chỉ thấy bản giả của nó
    parked.mkdir()
    for f in list(d.iterdir()):
        f.replace(parked / f.name)
    names = ["researchbook-backup-2026-01-01_000000.zip", "researchbook-backup-2026-01-02_000000.zip",
             "researchbook-auto-2026-01-01_000000-to-v1.9.zip", "researchbook-auto-2026-01-02_000000-to-v1.9.1.zip"]
    for i, n in enumerate(names):
        (d / n).write_bytes(b"b" * 1000)
        t = time.time() - (10 - i) * 3600
        os.utime(d / n, (t, t))
    try:
        r = client.post("/api/storage/cleanup", json={"keys": ["old_backups"]})
        assert r.status_code == 200 and r.json()["freed_bytes"] >= 2000
        left = {p.name for p in d.iterdir()}
        assert names[1] in left and names[3] in left and names[0] not in left and names[2] not in left
    finally:
        for n in names:
            (d / n).unlink(missing_ok=True)
        for f in parked.iterdir():
            f.replace(d / f.name)


def test_cleanup_rejects_unknown_keys(client):
    assert client.post("/api/storage/cleanup", json={"keys": ["xoa-het"]}).status_code == 422
    assert client.post("/api/storage/cleanup", json={"keys": []}).status_code == 422
    assert host_only("/api/storage/cleanup", "POST")


def test_chosen_embedder_is_kept_even_without_key(client, notebook):
    """Sổ tay đã chọn Voyage nhưng tạm gỡ key: dọn dẹp KHÔNG được xoá vector đã trả tiền."""
    from app.retrieval.choice import vector_key

    sid = client.post(f"/api/notebooks/{notebook['id']}/sources/text", json={"text": "Đoạn có vector."}).json()["id"]
    wait_for_source(client, sid)
    vkey = vector_key("voyage:voyage-4")
    conn = connect()
    try:
        chunk = conn.execute("SELECT id FROM chunks WHERE source_id = ?", (sid,)).fetchone()[0]
        with conn:
            conn.execute("UPDATE notebooks SET embedding = 'voyage:voyage-4' WHERE id = ?", (notebook["id"],))
            conn.execute("INSERT INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, ?)",
                         (chunk, vkey, b"\0" * 16))
    finally:
        conn.close()
    item = next(e for e in client.get("/api/storage").json()["embeddings"] if e["key"] == vkey)
    assert item["kept"] is True
    client.post("/api/storage/cleanup", json={"keys": ["unused_vectors"]})
    assert any(e["key"] == vkey for e in client.get("/api/storage").json()["embeddings"])


def test_delete_backups_one_and_all(client, tmp_path):
    d = backup.backups_dir()
    parked = tmp_path / "parked"
    parked.mkdir()
    for f in list(d.iterdir()):
        f.replace(parked / f.name)
    names = ["researchbook-backup-2026-02-01_000000.zip", "researchbook-backup-2026-02-02_000000.zip",
             "researchbook-auto-2026-02-01_000000-to-v1.9.zip"]
    try:
        for n in names:
            (d / n).write_bytes(b"b" * 1000)
        r = client.delete(f"/api/backups/{names[0]}")
        assert r.status_code == 200 and r.json()["freed_bytes"] == 1000
        assert not (d / names[0]).exists() and (d / names[1]).exists()
        assert client.delete("/api/backups/khong-phai-ban-sao-luu.zip").status_code == 404
        assert client.delete("/api/backups/..%2Fresearchbook.db").status_code in (404, 405)
        assert settings.db_path.is_file()
        r = client.post("/api/storage/cleanup", json={"keys": ["old_backups", "all_backups"]})
        assert r.status_code == 200 and r.json()["freed_bytes"] == 2000
        assert client.get("/api/backups").json()["backups"] == []
        (d / names[0]).write_bytes(b"b" * 500)
        assert client.delete("/api/backups").json() == {"freed_bytes": 500, "backups": []}
    finally:
        for n in names:
            (d / n).unlink(missing_ok=True)
        for f in parked.iterdir():
            f.replace(d / f.name)
    assert host_only("/api/backups/x.zip", "DELETE")


def _vec(seed: int, dim: int = 8) -> list[float]:
    import math
    import random

    rnd = random.Random(seed)
    v = [rnd.uniform(-1, 1) for _ in range(dim)]
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


def test_compact_vectors_toggle_halves_and_restores(client, notebook):
    from app.retrieval.embedding import _cosine_scores, pack, unpack

    sid = client.post(f"/api/notebooks/{notebook['id']}/sources/text",
                      json={"text": "Đoạn một.\n\n" * 3}).json()["id"]
    wait_for_source(client, sid)
    conn = connect()
    try:
        chunk = conn.execute("SELECT id FROM chunks WHERE source_id = ?", (sid,)).fetchone()[0]
        original = _vec(1) + _vec(2)          # một ô hai vector (kiểu bộ chạy trên máy)
        with conn:
            conn.execute("INSERT INTO chunk_vectors (chunk_id, model, vector) VALUES (?, ?, ?)",
                         (chunk, "test:nen:8", pack(original)))
    finally:
        conn.close()
    info = client.get("/api/storage").json()["vector_compaction"]
    assert info["compact"] is False and info["saving_if_on"] >= 32

    r = client.put("/api/storage/settings", json={"compact_vectors": True})
    assert r.status_code == 200, r.text
    assert r.json()["vector_compaction"]["compact"] is True and r.json()["vector_compaction"]["full_bytes"] == 0
    conn = connect()
    try:
        row = conn.execute("SELECT vector, half FROM chunk_vectors WHERE model = 'test:nen:8'").fetchone()
        assert row["half"] == 1 and len(row["vector"]) == 16 * 2
        got = unpack(row["vector"], True)
        assert max(abs(a - b) for a, b in zip(got, original)) < 1e-3
        # Tìm kiếm: float16 cho cùng điểm (gần đúng) với float32, kể cả khi hai dạng nằm lẫn nhau.
        q = _vec(2)
        full = {"chunk_id": 1, "vector": pack(original), "half": 0}
        half = {"chunk_id": 2, "vector": row["vector"], "half": 1}
        scores = dict((cid, s) for s, cid in _cosine_scores(q, [full, half]))
        assert abs(scores[1] - scores[2]) < 1e-3 and scores[1] > 0.99
    finally:
        conn.close()

    r = client.put("/api/storage/settings", json={"compact_vectors": False})
    assert r.status_code == 200 and r.json()["vector_compaction"]["compact"] is False
    conn = connect()
    try:
        row = conn.execute("SELECT vector, half FROM chunk_vectors WHERE model = 'test:nen:8'").fetchone()
        assert row["half"] == 0 and len(row["vector"]) == 16 * 4
        assert max(abs(a - b) for a, b in zip(unpack(row["vector"]), original)) < 1e-3
        with conn:
            conn.execute("DELETE FROM chunk_vectors WHERE model = 'test:nen:8'")
    finally:
        conn.close()


def test_cosine_pure_python_reads_half(monkeypatch):
    import builtins

    from app.retrieval.embedding import _cosine_scores, pack

    real = builtins.__import__

    def no_numpy(name, *a, **k):
        if name == "numpy":
            raise ImportError
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_numpy)
    v = _vec(5)
    rows = [{"chunk_id": 1, "vector": pack(v), "half": 0}, {"chunk_id": 2, "vector": pack(v, True), "half": 1}]
    s = dict((cid, sc) for sc, cid in _cosine_scores(v, rows))
    assert abs(s[1] - 1) < 1e-5 and abs(s[2] - 1) < 1e-3


def test_usage_groups_retired_models_into_unknown(client):
    from app.services import budget as budget_mod

    conn = connect()
    try:
        for mid in ("openai:gpt-da-khai-tu-1", "anthropic:claude-cu-0"):
            budget_mod.record("chat", notebook_id=None, model_id=mid, provider=mid.split(":")[0],
                              usage={"input_tokens": 10, "output_tokens": 5, "cost_usd": 0.01}, conn=conn)
        conn.commit()
    finally:
        conn.close()
    rows = client.get("/api/usage?days=1").json()["by_model"]
    unknown = [r for r in rows if r.get("unknown")]
    assert len(unknown) == 1 and rows[-1]["unknown"] is True
    assert unknown[0]["label"] == "Không rõ/Đã xóa" and unknown[0]["calls"] >= 2
    assert all("khai-tu" not in (r.get("model_id") or "") for r in rows)

def test_models_are_listed_per_engine(client):
    """Mô hình AI local: tổng đúng, kèm dung lượng từng bộ chạy trên máy đã có trên máy (Cài đặt → Bộ cài)."""
    import shutil

    from app.retrieval import onnx_models

    d = onnx_models.model_dir(onnx_models.BY_ID["granite-97m-r2"])
    d.mkdir(parents=True, exist_ok=True)
    (d / "model.onnx").write_bytes(b"x" * 300_000)
    try:
        info = client.get("/api/storage").json()
        items = {i["id"]: i for i in info["models"]["items"]}
        assert items["onnx-granite-97m-r2"]["label"] == "Granite 97M · Nhẹ"
        assert items["onnx-granite-97m-r2"]["bytes"] == 300_000 <= info["models"]["models_bytes"]
        cat = {c["key"]: c["bytes"] for c in info["categories"]}
        assert cat["models"] >= 300_000
    finally:
        shutil.rmtree(d, ignore_errors=True)
