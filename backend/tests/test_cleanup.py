"""Dọn rác của phiên bản cũ sau khi cập nhật (services/cleanup.py). KHÔNG gỡ / xoá thật trên môi trường thật."""

from __future__ import annotations

import sqlite3

import pytest

from app import __version__
from app.services import addons, cleanup


def test_orphan_packages_are_only_unneeded_ones(monkeypatch):
    installed = {"fastapi", "pydantic", "httpx", "numpy", "onnxruntime", "tokenizers", "huggingface-hub", "hf-xet",
                 "protobuf", "pip", "uv"}
    monkeypatch.setattr(addons, "_installed_names", lambda: set(installed))
    monkeypatch.setattr(addons, "_closure", lambda roots: {r for r in roots if r in installed} | {"pydantic"})
    monkeypatch.setattr(addons, "_packages_ready", lambda a: a.id == "local-embed")
    # Thư viện phụ của bộ đọc hiểu bản cũ: mồ côi. Thư viện lõi, của bộ cài đang cài, pip / uv: giữ.
    assert cleanup.orphan_packages() == ["hf-xet", "huggingface-hub", "protobuf"]
    # Bỏ bộ đọc hiểu: thư viện của nó cũng thành mồ côi.
    monkeypatch.setattr(addons, "_packages_ready", lambda a: False)
    assert "onnxruntime" in cleanup.orphan_packages() and "fastapi" not in cleanup.orphan_packages()


class _Dist:
    def __init__(self, requires):
        self.requires = requires


def test_closure_follows_requested_extras(monkeypatch, tmp_path):
    """Thư viện kéo vào qua extra (pypdf[crypto] -> cryptography -> cffi) là thư viện cần dùng: trước đây bị coi là
    mồ côi và bị gỡ sau cập nhật, làm hỏng "Mở từ điện thoại" (No module named 'cryptography')."""
    dists = {
        "pypdf": ['cryptography>=43 ; extra == "crypto"', 'pycryptodome ; extra == "cryptodome"',
                  'typing-extensions ; python_version < "3.11"'],
        "cryptography": ["cffi>=1.14 ; platform_python_implementation != 'PyPy'", 'pytest ; extra == "test"'],
        "cffi": ["pycparser"],
        "pycparser": [],
        "pycryptodome": [],
        "typing-extensions": [],
        "pytest": [],
        "justext": ["lxml[html-clean]>=4.4.2"],
        "lxml": ['lxml-html-clean ; extra == "html_clean"', 'cssselect ; extra == "cssselect"'],
        "lxml-html-clean": [],
        "cssselect": [],
    }

    def distribution(name):
        if name not in dists:
            raise addons.metadata.PackageNotFoundError(name)
        return _Dist(dists[name])

    monkeypatch.setattr(addons.metadata, "distribution", distribution)
    req = tmp_path / "requirements.txt"
    req.write_text("pypdf[crypto]>=5.0,<8.0  # comment\njustext\n-r other.txt\n", encoding="utf-8")
    assert addons._requirement_specs(req) == ["pypdf[crypto]", "justext"]
    assert addons._requirement_names(req) == ["pypdf", "justext"]
    # extra được yêu cầu: tính cả phụ thuộc của nó; extra không yêu cầu (cryptodome, test, cssselect): bỏ.
    assert addons._closure(addons._requirement_specs(req)) == {
        "pypdf", "cryptography", "cffi", "pycparser", "typing-extensions", "justext", "lxml", "lxml-html-clean"}
    # Không có extra: như cũ.
    assert addons._closure(["pypdf"]) == {"pypdf", "typing-extensions"}
    # Gặp lại cùng thư viện với extra mới: vẫn duyệt phần của extra đó.
    assert addons._closure(["lxml", "lxml[cssselect]"]) == {"lxml", "cssselect"}


def test_core_requirements_keep_cryptography():
    """Trên môi trường thật: cryptography (HTTPS cho điện thoại) thuộc thư viện lõi, không bao giờ là mồ côi."""
    pytest.importorskip("cryptography")
    core = addons._closure(addons._requirement_specs(addons.BACKEND_DIR / "requirements.txt"))
    assert {"cryptography", "cffi", "pypdf"} <= core


def test_compact_database_only_when_much_free_space(tmp_path, monkeypatch):
    db = tmp_path / "x.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE t (b BLOB)")
    with conn:
        conn.executemany("INSERT INTO t VALUES (?)", [(b"x" * 100_000,) for _ in range(40)])
    with conn:
        conn.execute("DELETE FROM t")
    monkeypatch.setattr(cleanup, "VACUUM_MIN_FREE", 1024 * 1024)
    size_before = db.stat().st_size
    assert cleanup.compact_database(conn) > 3 * 1024 * 1024
    assert db.stat().st_size < size_before / 4
    assert cleanup.compact_database(conn) == 0  # không còn chỗ trống
    conn.close()


@pytest.fixture()
def fake(monkeypatch, tmp_path):
    calls: dict = {"pip": [], "prune": 0}
    monkeypatch.delenv("RESEARCHBOOK_NO_CLEANUP", raising=False)
    monkeypatch.setattr(cleanup, "_marker", lambda: tmp_path / "cleaned.txt")
    monkeypatch.setattr(cleanup, "HOME_DIR", tmp_path)
    monkeypatch.setattr(cleanup, "orphan_packages", lambda: ["huggingface-hub"])
    monkeypatch.setattr(cleanup, "compact_database", lambda conn=None: 0)
    monkeypatch.setattr(addons, "_pip", lambda args: calls["pip"].append(args))
    monkeypatch.setattr(addons, "_dist_size", lambda n: 1)
    monkeypatch.setattr(addons, "_packages_ready", lambda a: True)
    monkeypatch.setattr(addons, "_prune", lambda a: calls.__setitem__("prune", calls["prune"] + 1) or 0)
    stale = tmp_path / "copilot-runtime"
    stale.mkdir()
    (stale / "big.bin").write_bytes(b"0" * 10)
    tmp = tmp_path / "tmp-abc"
    tmp.mkdir()
    return calls, stale, tmp


def test_run_once_per_version(fake, tmp_path):
    calls, stale, tmp = fake
    cleanup.run_after_update()
    assert calls["pip"] == [["uninstall", "huggingface-hub"]] and calls["prune"] == 1
    assert not stale.exists() and not tmp.exists()
    assert (tmp_path / "cleaned.txt").read_text(encoding="utf-8") == __version__
    # Cùng phiên bản: không dọn lại.
    cleanup.run_after_update()
    assert len(calls["pip"]) == 1


def test_disabled_by_env(fake, monkeypatch):
    calls, stale, _ = fake
    monkeypatch.setenv("RESEARCHBOOK_NO_CLEANUP", "1")
    cleanup.run_after_update()
    assert calls["pip"] == [] and stale.exists()


def test_unused_auto_downloaded_models_are_dropped_once(client, monkeypatch, tmp_path):
    """Lên từ 1.9.10 (tự tải BGE-M3 + Granite lúc khởi động): xoá MỘT LẦN mô hình không ai dùng; giữ mô hình sổ tay đã
    chọn và bộ xếp hạng lại đang bật. Lần cập nhật sau không xoá mô hình người dùng tự cài."""
    from app.db import connect
    from app.retrieval import onnx_models
    from app.services import ai_config

    root = tmp_path / "models"
    monkeypatch.setattr(cleanup, "_marker", lambda: tmp_path / "cleaned.txt")
    monkeypatch.setattr(onnx_models, "env_root", lambda: None)
    monkeypatch.setattr(onnx_models, "root", lambda: root)
    monkeypatch.setattr(ai_config, "load_rerank", lambda: "onnx:bge-reranker-v2-m3")
    dirs = {}
    for m in onnx_models.MODELS:
        dirs[m.id] = onnx_models.model_dir(m)
        dirs[m.id].mkdir(parents=True)
        (dirs[m.id] / "model.onnx").write_bytes(b"x" * 1000)
    nid = client.post("/api/notebooks", json={"title": "Chọn Granite"}).json()["id"]
    conn = connect()
    try:
        with conn:
            conn.execute("UPDATE notebooks SET embedding = 'onnx:granite-97m-r2' WHERE id = ?", (nid,))
        assert cleanup.drop_unused_onnx_models() == 1000
        assert not dirs["bge-m3"].exists() and dirs["granite-97m-r2"].exists()
        assert dirs["bge-reranker-v2-m3"].exists()
        assert (tmp_path / "onnx-cleaned.txt").exists()
        # Một lần duy nhất: sau đó người dùng tự cài BGE-M3 mà chưa chọn cho sổ tay nào thì vẫn giữ.
        dirs["bge-m3"].mkdir(parents=True)
        assert cleanup.drop_unused_onnx_models() == 0 and dirs["bge-m3"].exists()
        # Thư mục mô hình do bên ngoài chỉ định (bộ kiểm thử, công cụ đo): không đụng tới.
        (tmp_path / "onnx-cleaned.txt").unlink()
        monkeypatch.setattr(onnx_models, "env_root", lambda: root)
        assert cleanup.drop_unused_onnx_models() == 0 and dirs["bge-m3"].exists()
    finally:
        conn.close()
        client.delete(f"/api/notebooks/{nid}")


def test_addon_install_skips_unused_dependencies(client, monkeypatch, tmp_path):
    """Cài bộ đọc hiểu: chỉ đúng các thư viện trong tệp requirements (--no-deps), rồi cắt phần thừa."""
    seen: list = []
    monkeypatch.setattr(addons, "_state_dir", lambda: tmp_path)
    state = {"ready": False}
    monkeypatch.setattr(addons, "_packages_ready", lambda a: state["ready"])
    monkeypatch.setattr(addons, "_data_ready", lambda a: True)
    monkeypatch.setattr(addons, "_after_change", lambda a, **kw: None)

    def pip(args):
        seen.append(args)
        state["ready"] = True

    monkeypatch.setattr(addons, "_pip", pip)
    pruned: list = []
    monkeypatch.setattr(addons, "_prune", lambda a: pruned.append(a.id) or 0)
    addons._jobs.clear()
    client.post("/api/addons/local-embed/install")
    import time

    for _ in range(100):
        if pruned:
            break
        time.sleep(0.02)
    assert seen and seen[0][:2] == ["install", "--no-deps"] and pruned == ["local-embed"]
    addons._jobs.clear()
