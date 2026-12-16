"""Ghim notebook và thư mục nguồn (1.9.2)."""

from __future__ import annotations

import io
import zipfile

import pytest

from app.db import connect


@pytest.fixture()
def nb(client):
    nid = client.post("/api/notebooks", json={"title": "Thư mục"}).json()["id"]
    ids = [client.post(f"/api/notebooks/{nid}/sources/text", json={"title": f"Nguồn {i}", "text": f"Nội dung {i} " * 30})
           .json()["id"] for i in range(4)]
    yield nid, ids
    client.delete(f"/api/notebooks/{nid}")


def test_pinned_notebooks_come_first_without_touching_updated_at(client):
    a = client.post("/api/notebooks", json={"title": "A"}).json()
    b = client.post("/api/notebooks", json={"title": "B"}).json()
    try:
        order = [n["id"] for n in client.get("/api/notebooks").json() if n["id"] in (a["id"], b["id"])]
        assert order == [b["id"], a["id"]]                                   # mới nhất trước
        pinned = client.put(f"/api/notebooks/{a['id']}/pin", json={"pinned": True}).json()
        assert pinned["pinned"] and pinned["updated_at"] == a["updated_at"]
        listed = client.get("/api/notebooks").json()
        assert listed[0]["id"] == a["id"] and listed[0]["pinned"]
        assert client.put(f"/api/notebooks/{a['id']}/pin", json={"pinned": False}).json()["pinned"] is False
        assert client.put("/api/notebooks/khong-co/pin", json={"pinned": True}).status_code == 404
    finally:
        client.delete(f"/api/notebooks/{a['id']}")
        client.delete(f"/api/notebooks/{b['id']}")


def test_locked_notebook_can_still_be_pinned(client):
    nb = client.post("/api/notebooks", json={"title": "Khoá", "password": "matkhau123"}).json()
    try:
        r = client.put(f"/api/notebooks/{nb['id']}/pin", json={"pinned": True})   # không kèm vé mở khoá
        assert r.status_code == 200 and r.json()["pinned"] and r.json()["locked"]
        assert client.get(f"/api/notebooks/{nb['id']}/folders").status_code == 423  # thư mục: vẫn cần mở khoá
    finally:
        client.post(f"/api/notebooks/{nb['id']}/unlock", json={"password": "matkhau123"})
        conn = connect()
        with conn:
            conn.execute("DELETE FROM notebooks WHERE id = ?", (nb["id"],))
        conn.close()


def test_folder_crud_and_multi_membership(client, nb):
    nid, ids = nb
    ch1 = client.post(f"/api/notebooks/{nid}/folders", json={"name": "  Chương   1 "}).json()
    ch2 = client.post(f"/api/notebooks/{nid}/folders", json={"name": "Chương 2"}).json()
    assert ch1["name"] == "Chương 1" and ch1["source_ids"] == [] and ch2["position"] == ch1["position"] + 1
    assert client.post(f"/api/notebooks/{nid}/folders", json={"name": "chương 1"}).status_code == 409   # trùng tên
    assert client.post(f"/api/notebooks/{nid}/folders", json={"name": "   "}).status_code == 422

    # Một nguồn nằm ở hai thư mục.
    folders = client.put(f"/api/notebooks/{nid}/sources/{ids[0]}/folders", json={"folder_ids": [ch1["id"], ch2["id"]]}).json()
    client.put(f"/api/notebooks/{nid}/sources/{ids[1]}/folders", json={"folder_ids": [ch1["id"]]})
    folders = {f["name"]: f["source_ids"] for f in client.get(f"/api/notebooks/{nid}/folders").json()}
    assert folders == {"Chương 1": [ids[0], ids[1]], "Chương 2": [ids[0]]}

    # Kéo thả = đặt lại thư mục của nguồn.
    client.put(f"/api/notebooks/{nid}/sources/{ids[0]}/folders", json={"folder_ids": [ch2["id"]]})
    folders = {f["name"]: f["source_ids"] for f in client.get(f"/api/notebooks/{nid}/folders").json()}
    assert folders == {"Chương 1": [ids[1]], "Chương 2": [ids[0]]}

    # Đổi tên, chuyển vị trí.
    listed = client.patch(f"/api/notebooks/{nid}/folders/{ch2['id']}", json={"name": "Tham khảo", "position": 0}).json()
    assert [f["name"] for f in listed] == ["Tham khảo", "Chương 1"]

    # Bật / tắt cả thư mục: dùng API bật / tắt nhiều nguồn sẵn có.
    srcs = client.patch(f"/api/notebooks/{nid}/sources/enabled", json={"enabled": False, "source_ids": [ids[1]]}).json()
    assert {s["id"]: s["enabled"] for s in srcs}[ids[1]] is False

    # Xoá thư mục: nguồn vẫn còn. Xoá nguồn: tự ra khỏi thư mục.
    assert client.delete(f"/api/notebooks/{nid}/folders/{ch1['id']}").status_code == 204
    assert len(client.get(f"/api/notebooks/{nid}/sources").json()) == 4
    client.delete(f"/api/sources/{ids[0]}")
    assert client.get(f"/api/notebooks/{nid}/folders").json()[0]["source_ids"] == []


def test_folders_reject_foreign_ids(client, nb):
    nid, ids = nb
    other = client.post("/api/notebooks", json={"title": "Khác"}).json()["id"]
    try:
        f_other = client.post(f"/api/notebooks/{other}/folders", json={"name": "X"}).json()
        assert client.put(f"/api/notebooks/{nid}/sources/{ids[0]}/folders",
                          json={"folder_ids": [f_other["id"]]}).status_code == 404
        assert client.patch(f"/api/notebooks/{nid}/folders/{f_other['id']}", json={"name": "Y"}).status_code == 404
        assert client.delete(f"/api/notebooks/{nid}/folders/{f_other['id']}").status_code == 404
    finally:
        client.delete(f"/api/notebooks/{other}")


def test_export_import_keeps_folders(client, nb):
    nid, ids = nb
    f = client.post(f"/api/notebooks/{nid}/folders", json={"name": "Chương 1"}).json()
    client.put(f"/api/notebooks/{nid}/sources/{ids[2]}/folders", json={"folder_ids": [f["id"]]})
    data = client.get(f"/api/notebooks/{nid}/export.zip").content
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert '"folders"' in z.read("notebook.json").decode()
    new_id = client.post("/api/notebooks/import", files={"file": ("nb.zip", data, "application/zip")}).json()["notebook_id"]
    try:
        folders = client.get(f"/api/notebooks/{new_id}/folders").json()
        titles = {s["id"]: s["title"] for s in client.get(f"/api/notebooks/{new_id}/sources").json()}
        assert [x["name"] for x in folders] == ["Chương 1"]
        assert [titles[s] for s in folders[0]["source_ids"]] == ["Nguồn 2"]
    finally:
        client.delete(f"/api/notebooks/{new_id}")
