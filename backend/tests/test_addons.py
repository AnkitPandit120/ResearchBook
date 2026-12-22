"""Cài đặt → Bộ cài (services/addons.py): ba bộ đọc hiểu chạy trên máy cài riêng - E5 Small (một thẻ, hai bản
Cơ bản / Nâng cao, chỉ giữ một), BGE-M3, Granite - và bộ xếp hạng lại; dùng chung thư viện; cài nền; gỡ (hẹn gỡ khi thư
viện đang được dùng; hỏi lại khi sổ tay đang dùng); gợi ý theo tài liệu.

KHÔNG cài / gỡ / xoá thật: thay hàm gọi pip, hàm tải mô hình và thư mục mô hình bằng bản giả.
"""

from __future__ import annotations

import time

import pytest
from test_retrieval import insert_source

from app.config import settings
from app.db import connect
from app.services import addons

VIEN, MULTI = "local-embed", "local-embed-multi"
LOGOS = "festive-logos"   # bộ logo theo dịp lễ: test_festive_logos.py
BGE, GRANITE, RERANK = "onnx-bge-m3", "onnx-granite-97m-r2", "onnx-bge-reranker-v2-m3"


def _wait(pred, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture()
def fake(monkeypatch, tmp_path):
    """libs: đã cài thư viện dùng chung chưa; data: add-on nào đã có mô hình; mỗi add-on một thư mục giả."""
    state = {"libs": False, "data": set(), "pip": [], "loaded": False}
    dirs = {a.id: tmp_path / a.id for a in addons.ADDONS}
    monkeypatch.setattr(addons, "_state_dir", lambda: tmp_path)
    monkeypatch.setattr(addons, "_packages_ready", lambda a: state["libs"])
    monkeypatch.setattr(addons, "_data_ready", lambda a: a.id in state["data"])
    monkeypatch.setattr(addons, "_loaded", lambda a: state["loaded"])
    monkeypatch.setattr(addons, "_after_change", lambda a, **kw: None)
    monkeypatch.setattr(addons, "_data_dirs", lambda a: [dirs[a.id]])
    monkeypatch.setattr(addons, "_prune", lambda a: 0)

    def pip(args):
        state["pip"].append(args)
        if args[0] == "install":
            state["libs"] = True
        elif args[0] == "uninstall":
            state["libs"] = False

    def fetch(a, report):
        report("Đang tải mô hình (1/2 MB)", 0.5)
        dirs[a.id].mkdir(exist_ok=True)
        state["data"].add(a.id)

    real_rmtree = addons.shutil.rmtree

    def rmtree(path, ignore_errors=False):
        for aid, d in dirs.items():
            if path == d:
                state["data"].discard(aid)
        real_rmtree(path, ignore_errors=True)

    monkeypatch.setattr(addons, "_pip", pip)
    monkeypatch.setattr(addons, "_fetch_data", fetch)
    monkeypatch.setattr(addons.shutil, "rmtree", rmtree)
    monkeypatch.setattr(addons, "_removable", lambda a: [] if any(
        o.id != a.id and o.id in state["data"] for o in addons.ADDONS) else ["onnxruntime"])
    addons._jobs.clear()
    yield state
    addons._jobs.clear()


def _status(client):
    return {a["id"]: a for a in client.get("/api/addons").json()}


def test_three_engines_and_reranker_with_sizes(client, fake):
    st = _status(client)
    assert list(st) == [VIEN, MULTI, BGE, GRANITE, RERANK, LOGOS]
    # E5 Small: một thẻ, hai bản chọn một.
    assert st[VIEN]["group"] == st[MULTI]["group"] == "e5" and st[VIEN]["group_title"] == "E5 Small"
    assert (st[VIEN]["option"], st[MULTI]["option"]) == ("Cơ bản", "Nâng cao") and st[VIEN]["group_summary"]
    assert all(st[a]["group"] is None for a in (BGE, GRANITE, RERANK))
    assert [st[a]["kind"] for a in st] == ["embed"] * 4 + ["rerank", "look"]
    assert st[BGE]["title"] == "BGE-M3 · Tốt nhất" and "100 ngôn ngữ" in st[BGE]["summary"]
    assert st[VIEN]["download_mb"] < st[MULTI]["download_mb"] and st[VIEN]["disk_mb"] < st[MULTI]["disk_mb"]
    assert st[GRANITE]["download_mb"] < st[VIEN]["download_mb"] * 3 < st[BGE]["download_mb"]
    assert not st[VIEN]["installed"] and st[VIEN]["switch_from"] is None and st[VIEN]["busy"] is None
    # Chưa có thư viện: dung lượng tải gồm cả thư viện dùng chung; có rồi thì chỉ còn mô hình.
    with_libs = st[BGE]["download_mb"]
    fake["libs"] = True
    st = _status(client)
    assert st[BGE]["download_mb"] == with_libs - addons.LIBS_DOWNLOAD_MB
    assert st[BGE]["download_mb"] == addons.download_mb(BGE) and addons.download_mb("khong-co") == 0


def test_install_then_switch_keeps_only_one(client, fake):
    r = client.post(f"/api/addons/{VIEN}/install")
    assert r.status_code == 202 and r.json()["message"].startswith("Đang cài E5 Small · Cơ bản")
    assert _wait(lambda: addons.status(addons.find(VIEN))["installed"])
    assert fake["pip"][0][:2] == ["install", "--no-deps"]
    st = _status(client)
    assert st[MULTI]["switch_from"] == addons.find(VIEN).title  # cài bộ kia = chuyển sang
    # Chuyển sang Đa ngôn ngữ: không cài lại thư viện, mô hình Việt–Anh–Pháp bị gỡ.
    client.post(f"/api/addons/{MULTI}/install")
    assert _wait(lambda: not addons._jobs.get(MULTI, {}).get("running") and MULTI in fake["data"])
    assert len(fake["pip"]) == 1 and fake["data"] == {MULTI}
    st = _status(client)
    assert st[MULTI]["installed"] and not st[VIEN]["installed"] and st[VIEN]["switch_from"]


def test_uninstall_keeps_shared_libraries_while_other_installed(client, fake):
    fake["libs"] = True
    fake["data"] |= {VIEN}
    # Gỡ bộ duy nhất đang cài -> gỡ cả thư viện.
    assert client.post(f"/api/addons/{VIEN}/uninstall").json()["message"].startswith("Đang gỡ")
    assert _wait(lambda: VIEN not in fake["data"])
    assert ["uninstall", "onnxruntime"] in fake["pip"]


def test_uninstall_is_scheduled_when_libraries_are_loaded(client, fake):
    fake["libs"] = True
    fake["data"] |= {MULTI}
    fake["loaded"] = True
    r = client.post(f"/api/addons/{MULTI}/uninstall").json()
    assert "sẽ gỡ khi ResearchBook khởi động lại" in r["message"] and r["addon"]["pending_removal"]
    client.post(f"/api/addons/{MULTI}/install")  # đổi ý: "Giữ lại"
    assert not _status(client)[MULTI]["pending_removal"]


def test_install_error_is_reported(client, fake, monkeypatch):
    def broken(args):
        raise addons.AddonError("Không cài được thư viện. Kiểm tra kết nối mạng rồi thử lại.")

    monkeypatch.setattr(addons, "_pip", broken)
    client.post(f"/api/addons/{VIEN}/install")
    assert _wait(lambda: addons.status(addons.find(VIEN))["error"])
    st = _status(client)[VIEN]
    assert not st["installed"] and st["error"].startswith("Không cài được thư viện")


def test_hints_follow_the_documents(client, fake):
    """Có tài liệu chữ nước ngoài -> gợi ý bộ Đa ngôn ngữ; chỉ tiếng Việt / Anh / Pháp mà đang dùng Đa ngôn ngữ -> gợi
    ý bộ Việt–Anh–Pháp nhẹ hơn."""
    fake["libs"] = True
    fake["data"] |= {MULTI}
    st = _status(client)
    assert st[MULTI]["hint"] and "Cơ bản là đủ" in st[MULTI]["hint"] and "63 MB" in st[MULTI]["hint"]
    fr = client.post("/api/notebooks", json={"title": "Littérature"}).json()["id"]
    nid = client.post("/api/notebooks", json={"title": "Truyện Nhật"}).json()["id"]
    conn = connect()
    try:
        insert_source(conn, fr, "Chapitre 1", "Mon cœur, ma sœur : l'œuvre de Noël, ça coûte cher à L'Haÿ. " * 40)
        st = _status(client)
        assert "Cơ bản là đủ" in st[MULTI]["hint"]   # tiếng Pháp không phải "chữ nước ngoài"
        insert_source(conn, nid, "Chương 1", "ぼくらの旅は、ここから始まる。夏の終わりに、僕たちは海へ向かった。" * 20)
    finally:
        conn.close()
    try:
        st = _status(client)
        assert st[MULTI]["hint"] is None  # đang dùng đúng bộ
        fake["data"] = {VIEN}
        st = _status(client)
        assert "Nên cài" in st[MULTI]["hint"] and "Truyện Nhật" in st[MULTI]["hint"] and "tiếng Nhật" in st[MULTI]["hint"]
        assert "Littérature" not in st[MULTI]["hint"]
    finally:
        client.delete(f"/api/notebooks/{nid}")
        client.delete(f"/api/notebooks/{fr}")


def test_old_language_notes_are_recomputed(client, fake):
    """Nguồn tiếng Pháp từng được ghi là "chữ Latin có dấu khác tiếng Việt (Đức, Pháp...)" (trước khi bộ Việt–Anh đọc
    được tiếng Pháp): tính lại, không còn gợi ý bộ Đa ngôn ngữ vì nó."""
    nid = client.post("/api/notebooks", json={"title": "Droit"}).json()["id"]
    conn = connect()
    try:
        sid = insert_source(conn, nid, "Code civil", "Être reçu à l'oral, ça dépend du jury ; Noël, cœur, maïs. " * 40)
        with conn:
            conn.execute("UPDATE sources SET lang_note = ? WHERE id = ?",
                         ("chữ Latin có dấu khác tiếng Việt (Đức, Pháp...)", sid))  # i18n-ignore: nhãn cũ đã lưu
        from app.services.doclang import foreign_sources

        assert foreign_sources(conn, nid) == []
        assert conn.execute("SELECT lang_note FROM sources WHERE id = ?", (sid,)).fetchone()[0] == ""
    finally:
        conn.close()
        client.delete(f"/api/notebooks/{nid}")


def test_old_vien_package_shows_update_hint(client, fake, monkeypatch):
    """Bộ Việt–Anh–Pháp còn gói cũ (Việt–Anh 1.0.0): vẫn là "Đã cài", kèm lời báo tự cập nhật (và tiến độ khi tải)."""
    from app.retrieval import local_embed

    fake["libs"] = True
    fake["data"] |= {VIEN}
    monkeypatch.setattr(local_embed, "variant_outdated", lambda v: v == "vien")
    st = _status(client)[VIEN]
    assert st["installed"] and "tiếng Pháp" in st["hint"] and "tự tải về" in st["hint"]
    monkeypatch.setattr(local_embed, "state", lambda: {"phase": "downloading", "variant": "vien",
                                                       "downloaded": 20 * addons.MB, "total": 44 * addons.MB})
    assert "(20/44 MB)" in _status(client)[VIEN]["hint"]
    monkeypatch.setattr(local_embed, "variant_outdated", lambda v: False)
    assert _status(client)[VIEN]["hint"] is None


def test_switch_from_old_vien_rereads_french_too(client, fake, monkeypatch):
    """Chuyển từ gói Việt–Anh cũ sang Đa ngôn ngữ: đoạn tiếng Pháp (gói cũ đọc chưa giống hệt) cũng được đọc lại."""
    from app.retrieval import local_embed

    seen: list = []
    monkeypatch.setattr(addons, "_after_change", lambda a, **kw: seen.append((a.id, kw)))
    monkeypatch.setattr(local_embed, "variant_ready", lambda v: v == "vien")
    monkeypatch.setattr(local_embed, "variant_gen", lambda v: 1 if v == "vien" else None)
    fake["libs"] = True
    fake["data"] |= {VIEN}
    client.post(f"/api/addons/{MULTI}/install")
    assert _wait(lambda: not addons._jobs.get(MULTI, {}).get("running") and seen)
    assert seen == [(MULTI, {"exact_gen": 1})]


def test_engines_install_separately_and_share_libraries(client, fake):
    """BGE-M3 cài thêm cạnh E5 (không thay thế nhau, thư viện chỉ cài một lần); gỡ một bộ thì thư viện ở lại cho bộ
    còn lại, gỡ bộ cuối cùng thì gỡ luôn thư viện."""
    client.post(f"/api/addons/{VIEN}/install")
    assert _wait(lambda: VIEN in fake["data"] and not addons._jobs[VIEN].get("running"))
    client.post(f"/api/addons/{BGE}/install")
    assert _wait(lambda: BGE in fake["data"] and not addons._jobs[BGE].get("running"))
    assert len(fake["pip"]) == 1 and fake["data"] == {VIEN, BGE}
    st = _status(client)
    assert st[VIEN]["installed"] and st[BGE]["installed"] and st[BGE]["switch_from"] is None
    client.post(f"/api/addons/{BGE}/uninstall")
    assert _wait(lambda: BGE not in fake["data"] and not addons._jobs[BGE].get("running"))
    assert fake["libs"] and not any(p[0] == "uninstall" for p in fake["pip"])
    client.post(f"/api/addons/{VIEN}/uninstall")
    assert _wait(lambda: not fake["libs"])
    assert ["uninstall", "onnxruntime"] in fake["pip"]


def test_used_by_lists_notebooks_and_reranker(client, fake, monkeypatch):
    """Gỡ bộ đang có sổ tay dùng: giao diện hỏi lại kèm tên sổ tay; bộ xếp hạng lại đang bật cũng được báo."""
    from app.retrieval import onnx_models

    monkeypatch.setattr(settings, "embedding_provider", "auto")
    monkeypatch.setattr(onnx_models, "packages_available", lambda: True)
    monkeypatch.setattr(onnx_models, "downloaded", lambda m: m.id in ("granite-97m-r2", "bge-reranker-v2-m3"))
    monkeypatch.setattr("app.retrieval.embedding.embed_pending", lambda *a, **kw: 0)   # không đọc nguồn thật ở nền
    fake["libs"] = True
    fake["data"] |= {GRANITE, RERANK}
    nid = client.post("/api/notebooks", json={"title": "Luận văn"}).json()["id"]
    try:
        assert client.put(f"/api/notebooks/{nid}/embedding", json={"embedding": "onnx:granite-97m-r2"}).status_code == 200
        assert client.put("/api/settings/embedding/rerank", json={"rerank": "onnx:bge-reranker-v2-m3"}).json()["ok"]
        st = _status(client)
        assert "Luận văn" in st[GRANITE]["used_by"] and st[BGE]["used_by"] == []
        assert st[RERANK]["rerank_on"] and not st[GRANITE]["rerank_on"]
    finally:
        client.put("/api/settings/embedding/rerank", json={"rerank": None})
        client.delete(f"/api/notebooks/{nid}")


def test_onnx_download_reports_progress_and_errors(monkeypatch, tmp_path):
    """Tải mô hình ONNX khi cài: báo tiến độ; lỗi mạng / ổ đĩa đầy thành câu dễ hiểu."""
    from app.retrieval import onnx_models

    addon = addons.find(GRANITE)
    m = onnx_models.BY_ID["granite-97m-r2"]
    steps: list = []

    def ensure(model, transport=None):
        onnx_models._set(model.id, downloaded=model.size // 2)
        time.sleep(0.7)
        return True

    monkeypatch.setattr(onnx_models, "ensure", ensure)
    addons._fetch_data(addon, lambda step, progress, **kw: steps.append((step, progress, kw)))
    assert steps and steps[-1][0].startswith("Đang tải mô hình") and 0.4 < steps[-1][1] < 0.6
    assert steps[-1][2]["total"] == m.size // addons.MB

    monkeypatch.setattr(onnx_models, "ensure", lambda model, transport=None: onnx_models._set(
        model.id, phase="error", no_space=True) or False)
    with pytest.raises(addons.AddonError, match="không đủ chỗ trống"):
        addons._fetch_data(addon, lambda *a, **kw: None)
    monkeypatch.setattr(onnx_models, "ensure", lambda model, transport=None: onnx_models._set(
        model.id, phase="error", no_space=False) or False)
    with pytest.raises(addons.AddonError, match="kết nối mạng"):
        addons._fetch_data(addon, lambda *a, **kw: None)
    onnx_models.forget(m)


def test_onnx_model_dir_is_removed_on_uninstall(monkeypatch, tmp_path):
    """Gỡ bộ ONNX: xoá thư mục mô hình (lấy lại chỗ), bỏ phiên chạy trong bộ nhớ."""
    from app.retrieval import onnx_models

    monkeypatch.setenv("ONNX_MODELS_DIR", str(tmp_path))
    addon = addons.find(BGE)
    m = onnx_models.BY_ID["bge-m3"]
    d = onnx_models.model_dir(m)
    d.mkdir(parents=True)
    (d / "model.onnx").write_bytes(b"x" * 10)
    assert addons._data_dirs(addon) == [d]
    onnx_models._runtime[m.id] = ("session", "tok", ())
    monkeypatch.setattr(addons, "_removable", lambda a: [])
    addons._remove(addon)
    assert not d.exists() and m.id not in onnx_models._runtime


def test_unknown_addon(client, fake):
    assert client.post("/api/addons/khong-co/install").status_code == 404


def test_removable_keeps_core_and_dev_libraries():
    """Gỡ bộ đọc hiểu không được kéo theo thư viện lõi / bộ kiểm thử (tính trên môi trường thật, không gỡ gì)."""
    names = addons._removable(addons.find(VIEN))
    for keep in ("fastapi", "pydantic", "httpx", "httpx2", "lxml", "packaging", "pytest"):
        assert keep not in names


def test_model_dirs_from_outside_are_never_deleted():
    """Thư mục mô hình do bên ngoài chỉ định (LOCAL_EMBED_DIR - như khi chạy test) không thuộc add-on nào."""
    assert addons._data_dirs(addons.find(VIEN)) == [] and addons._data_dirs(addons.find(MULTI)) == []
