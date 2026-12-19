from __future__ import annotations

import pytest
from test_retrieval import insert_source

from app.db import connect
from app.retrieval import rerank as rerank_mod
from app.retrieval import registry as registry_mod
from app.retrieval import service as service_mod
from app.retrieval.base import Scope
from app.retrieval.embedding import Embedder, EmbeddingRetriever
from app.retrieval.lexical import LexicalRetriever

TEXT = ("Năm 1010 vua Lý Thái Tổ ban Chiếu dời đô từ Hoa Lư về Đại La, đổi tên là Thăng Long. "
        "Thăng Long trở thành trung tâm chính trị của đất nước. ") * 3


def _notebook(client) -> str:
    return client.post("/api/notebooks", json={"title": "Rà soát"}).json()["id"]


def _remote_embedder() -> Embedder:
    return Embedder(provider="openai", model="fake-embed", api_key="sk-fake")


class _CountingSemantic(EmbeddingRetriever):
    calls = 0

    def search(self, conn, query, scope, limit):
        type(self).calls += 1
        return []


class _CountingRanker:
    provider = "cohere"
    spec = "cohere:fake-rerank"
    label = "Fake rerank"
    price_per_m = 1.0
    calls = 0

    def rank(self, query, docs):
        type(self).calls += 1
        return [(i, 1.0 - i / 10) for i in range(len(docs))], 10


@pytest.fixture()
def remote_search(monkeypatch):
    _CountingSemantic.calls = 0
    _CountingRanker.calls = 0

    def retrievers(conn=None, notebook_id=None):
        return [LexicalRetriever(), _CountingSemantic(_remote_embedder())]

    monkeypatch.setattr(registry_mod, "default_retrievers", retrievers)
    monkeypatch.setattr(service_mod, "default_retrievers", retrievers)
    monkeypatch.setattr(rerank_mod, "current", lambda env=None: _CountingRanker())
    return _CountingSemantic, _CountingRanker


def test_local_only_search_makes_no_remote_calls(client, remote_search):
    semantic, ranker = remote_search
    nid = _notebook(client)
    try:
        conn = connect()
        try:
            insert_source(conn, nid, "Lịch sử 1", TEXT)
            insert_source(conn, nid, "Lịch sử 2", TEXT.replace("1010", "1011"))
        finally:
            conn.close()
        body = {"query": "Thăng Long năm 1010", "mode": "search"}
        r = client.post(f"/api/notebooks/{nid}/retrieve", json=body)
        assert r.status_code == 200 and r.json()["chunks"]
        assert semantic.calls > 0 and ranker.calls > 0
        semantic.calls = ranker.calls = 0
        r = client.post(f"/api/notebooks/{nid}/retrieve", json={**body, "local_only": True})
        assert r.status_code == 200 and r.json()["chunks"]
        assert semantic.calls == 0 and ranker.calls == 0
        assert r.json()["retrievers"] == ["fts"]
    finally:
        client.delete(f"/api/notebooks/{nid}")


def test_remote_query_embedding_respects_budget(monkeypatch):
    from app.services import budget

    calls = []
    emb = _remote_embedder()
    monkeypatch.setattr(Embedder, "embed",
                        lambda self, texts, query=False: calls.append(texts) or ([[1.0, 0.0]], 5))

    class Blocked:
        def blocked_for(self, provider):
            return provider == "openai"

    class FakeConn:
        def execute(self, *a, **k):
            class Rows:
                def fetchall(self):
                    return [(1, b"\x00" * 8, 0)]
            return Rows()

    monkeypatch.setattr(budget, "status", lambda conn=None: Blocked())
    assert EmbeddingRetriever(emb).search(FakeConn(), "câu hỏi", Scope("nb", ("s1",)), 5) == []
    assert calls == []


def test_unlock_ticket_redacted_from_report_and_access_log():
    import logging

    from app.services import report

    ticket = "oJB8xy-x4aA-E50D7BexZ7wTvbvhH0zSzzdESJ_qGgo"
    line = f'127.0.0.1:5000 - "GET /api/notes/n1/audio?download=true&unlock={ticket}%2Cabc HTTP/1.1" 403'
    out = report.redact(line)
    assert ticket not in out and "download=true" in out and "unlock=" in out
    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                               ("127.0.0.1:5000", "GET", f"/api/notebooks/x/export.zip?unlock={ticket}", "1.1", 200),
                               None)
    assert report._scrub_access(record) and ticket not in record.getMessage()
    assert "/api/notebooks/x/export.zip?unlock=" in record.getMessage()


def test_api_responses_not_cached_and_ui_keeps_csp(client):
    r = client.get("/api/health")
    assert r.headers["cache-control"] == "no-store"
    nb = client.post("/api/notebooks", json={"title": "Cache"}).json()["id"]
    try:
        assert client.get(f"/api/notebooks/{nb}").headers["cache-control"] == "no-store"
    finally:
        client.delete(f"/api/notebooks/{nb}")
    ui = client.get("/")
    assert "content-security-policy" in ui.headers and ui.headers.get("cache-control") != "no-store"


def test_vite_cors_only_in_dev_mode(client):
    r = client.options("/api/health", headers={"Origin": "http://127.0.0.1:5173", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in r.headers


def test_url_sources_block_private_network_unless_allowed(monkeypatch):
    from app.ingest import url as url_mod
    from app.ingest.base import IngestError

    ips = {"intranet.corp": ["10.1.2.3"], "nas.lan": ["192.168.1.50"], "cgnat.example": ["100.64.0.9"],
           "public.example": ["93.184.216.34"], "meta.example": ["169.254.169.254"], "v6.lan": ["fd00::5"]}
    monkeypatch.setattr(url_mod, "resolve_host", lambda host: ips[host])
    monkeypatch.delenv("URL_ALLOW_HOSTS", raising=False)
    url_mod.check_url_allowed("https://public.example/a")
    for host in ("intranet.corp", "nas.lan", "cgnat.example", "v6.lan"):
        with pytest.raises(IngestError, match="URL_ALLOW_HOSTS"):
            url_mod.check_url_allowed(f"http://{host}/doc")
    monkeypatch.setenv("URL_ALLOW_HOSTS", "intranet.corp, nas.lan:8080, meta.example")
    url_mod.check_url_allowed("http://intranet.corp/doc")
    url_mod.check_url_allowed("http://nas.lan:8080/doc")
    with pytest.raises(IngestError):
        url_mod.check_url_allowed("http://nas.lan/doc")
    with pytest.raises(IngestError, match="nội bộ của máy này"):
        url_mod.check_url_allowed("http://meta.example/latest")


def test_url_fetch_rechecks_connected_ip(monkeypatch):
    import httpx

    from app.ingest import url as url_mod
    from app.ingest.base import IngestError

    monkeypatch.delenv("URL_ALLOW_HOSTS", raising=False)
    monkeypatch.setattr(url_mod, "resolve_host", lambda host: ["93.184.216.34"])
    monkeypatch.setattr(url_mod.urllib.request, "getproxies", lambda: {})
    served = []

    def handler(request):
        served.append(request.url)
        return httpx.Response(200, html="<html><body><p>bí mật nội bộ</p></body></html>")

    monkeypatch.setattr(url_mod, "make_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(url_mod, "_connected_ip", lambda resp: "10.0.0.7")
    with pytest.raises(IngestError, match="địa chỉ nội bộ khi kết nối"):
        url_mod.fetch("https://rebind.example/page")
    monkeypatch.setattr(url_mod, "_connected_ip", lambda resp: "93.184.216.34")
    assert b"\xc3" in url_mod.fetch("https://rebind.example/page").body


def test_failed_fk_migration_leaves_schema_and_version_untouched(tmp_path, monkeypatch):
    import sqlite3

    from app import db as db_mod

    mig = tmp_path / "migrations"
    mig.mkdir()
    (mig / "001_init.sql").write_text(
        "CREATE TABLE parent (id INTEGER PRIMARY KEY);\n"
        "CREATE TABLE child (id INTEGER PRIMARY KEY, parent_id INTEGER NOT NULL REFERENCES parent(id));\n"
        "INSERT INTO parent (id) VALUES (1);\nINSERT INTO child (id, parent_id) VALUES (1, 1);\n", encoding="utf-8")
    (mig / "002_broken.sql").write_text(
        f"{db_mod.FK_OFF_MARK}\nDELETE FROM parent;\nALTER TABLE child ADD COLUMN note TEXT;\n", encoding="utf-8")
    monkeypatch.setattr(db_mod, "MIGRATIONS_DIR", mig)
    path = tmp_path / "t.db"
    assert db_mod.migrate(path, target=1) == 1
    with pytest.raises(RuntimeError, match="002_broken"):
        db_mod.migrate(path)
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM parent").fetchone()[0] == 1
        assert "note" not in [r[1] for r in conn.execute("PRAGMA table_info(child)")]
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] in (0, 1)
    finally:
        conn.close()


def test_backup_snapshot_drops_phone_sessions_and_access(client):
    import sqlite3
    import zipfile

    from app.services import backup, remote

    conn = connect()
    try:
        remote.set_password(conn, "Matkhau-dien-thoai-1")
        remote.set_enabled(conn, True)
        token = remote.create_session(conn, "Phone", "192.168.1.20")
        path = backup.create_full_backup()
        assert remote.session_for(conn, token) is not None and remote.load(conn)["enabled"]
    finally:
        remote.set_enabled(conn, False)
        conn.close()
    extract = path.parent / f"{path.stem}-check.db"
    try:
        with zipfile.ZipFile(path) as z:
            extract.write_bytes(z.read("researchbook.db"))
        snap = sqlite3.connect(extract)
        snap.row_factory = sqlite3.Row
        try:
            assert snap.execute("SELECT COUNT(*) FROM remote_sessions").fetchone()[0] == 0
            assert remote.load(snap)["enabled"] is False
            assert remote.session_for(snap, token) is None
        finally:
            snap.close()
    finally:
        extract.unlink(missing_ok=True)
        path.unlink(missing_ok=True)


def test_idle_phone_session_expires(client):
    import datetime as dt

    from app.services import remote

    conn = connect()
    try:
        token = remote.create_session(conn, "Phone", "192.168.1.20")
        assert remote.session_for(conn, token)
        old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=remote.IDLE_DAYS + 1)).isoformat()
        with conn:
            conn.execute("UPDATE remote_sessions SET last_seen = ?", (old,))
        assert remote.session_for(conn, token) is None
        assert conn.execute("SELECT COUNT(*) FROM remote_sessions").fetchone()[0] == 0
    finally:
        remote.revoke_all(conn)
        conn.close()


def test_concurrent_manual_backups_are_distinct_and_complete(client):
    import threading
    import zipfile

    from app.services import backup

    results, errors = [], []

    def run():
        try:
            results.append(backup.create_full_backup())
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    try:
        assert not errors and len({p.name for p in results}) == 2
        for p in results:
            with zipfile.ZipFile(p) as z:
                assert z.testzip() is None and "researchbook.db" in z.namelist()
        assert not list(backup.backups_dir().glob("*.part"))
        listed = {b["name"] for b in backup.list_backups()}
        assert {p.name for p in results} <= listed
    finally:
        for p in results:
            p.unlink(missing_ok=True)
