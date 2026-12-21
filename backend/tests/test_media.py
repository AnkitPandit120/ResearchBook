from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from conftest import wait_for_source
from test_chat import FakeProvider

from app.db import connect
from app.ingest import FILE_TYPES, IngestError
from app.ingest import media
from app.providers.base import Attachment, ChatMessage, StreamEvent, Usage
from app.providers.gemini import GeminiProvider
from app.providers.model_info import ModelInfo
from app.providers.registry import ModelRegistry

BASE = "https://gemini.test"


class FakeGemini(FakeProvider):
    id = "gemini"
    label = "Google Gemini"
    key_env = "GEMINI_API_KEY"
    base_url = BASE

    def __init__(self, scripts):
        super().__init__(script=[])
        self.scripts = list(scripts)

    def stream_chat(self, messages, system, model, reasoning_level=None, *, max_output_tokens=None):
        self.script = self.scripts.pop(0)
        return super().stream_chat(messages, system, model, reasoning_level, max_output_tokens=max_output_tokens)


def _reply(text, finish="stop"):
    return [StreamEvent.token(text), StreamEvent.make_usage(Usage(input_tokens=1000, output_tokens=200), finish)]


@pytest.fixture()
def registry(tmp_path):
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"models": [
        {"provider": "gemini", "model": "gemini-flash-lite", "label": "Flash Lite", "cheap": True,
         "max_output_tokens": 65536, "reasoning_levels": ["off", "low"]},
    ]}), encoding="utf-8")

    def make(scripts):
        provider = FakeGemini(scripts)
        return ModelRegistry({"gemini": provider}, models), provider
    return make


class Files:
    def __init__(self, states=("PROCESSING", "ACTIVE")):
        self.states = list(states)
        self.calls: list[tuple[str, str]] = []
        self.uploaded = b""

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.method, str(request.url)))
        if request.method == "POST" and request.url.path == "/upload/v1beta/files":
            assert request.headers["x-goog-upload-protocol"] == "resumable"
            assert request.headers["x-goog-api-key"] == "fake-key"
            return httpx.Response(200, headers={"x-goog-upload-url": "https://upload.test/session/1"})
        if request.method == "POST" and request.url.host == "upload.test":
            self.uploaded = request.content
            return httpx.Response(200, json={"file": {"name": "files/abc", "uri": f"{BASE}/v1beta/files/abc",
                                                      "state": self.states.pop(0)}})
        if request.method == "GET" and request.url.path == "/v1beta/files/abc":
            return httpx.Response(200, json={"name": "files/abc", "uri": f"{BASE}/v1beta/files/abc",
                                             "state": self.states.pop(0)})
        if request.method == "DELETE":
            return httpx.Response(200, json={})
        return httpx.Response(404)


async def _no_sleep(_):
    return None


def _run(path, registry, files, mime="audio/mpeg"):
    return asyncio.run(media.transcribe(path, mime, notebook_id=None, filename="bai-giang.mp3", registry=registry,
                                        transport=httpx.MockTransport(files.handler), sleep=_no_sleep))


def test_media_extensions_are_sources():
    assert FILE_TYPES[".mp3"] == "audio" and FILE_TYPES[".m4a"] == "audio" and FILE_TYPES[".wav"] == "audio"
    assert FILE_TYPES[".mp4"] == "video" and FILE_TYPES[".mov"] == "video" and FILE_TYPES[".webm"] == "video"


def test_transcribe_uploads_waits_continues_and_deletes(client, tmp_path, registry):
    path = tmp_path / "a.mp3"
    path.write_bytes(b"ID3fake-audio")
    reg, provider = registry([
        _reply("[00:00] Xin chào các bạn.\n\n[00:45] Hôm nay ta học về", "length"),
        _reply("[00:45] Hôm nay ta học về đạo hàm.\n\n[01:30] Hết buổi."),
    ])
    files = Files()
    doc = _run(path, reg, files)
    assert files.uploaded == b"ID3fake-audio"
    assert ("DELETE", f"{BASE}/v1beta/files/abc") in files.calls
    assert any(m == "GET" for m, _ in files.calls)
    assert doc.text.count("[00:45]") == 1
    assert "đạo hàm" in doc.text and doc.text.startswith("[00:00] Xin chào") and doc.text.endswith("Hết buổi.")
    first, second = provider.calls
    att = first["messages"][0].attachments[0]
    assert att.uri == f"{BASE}/v1beta/files/abc" and att.mime == "audio/mpeg"
    assert "[00:45]" in second["messages"][0].text
    assert doc.meta["ocr_model"] == "gemini:gemini-flash-lite"
    with connect() as conn:
        row = conn.execute("SELECT kind, input_tokens FROM usage_log ORDER BY id DESC LIMIT 1").fetchone()
    assert row["kind"] == "transcribe" and row["input_tokens"] == 2000


def test_transcribe_failures(client, tmp_path, registry):
    path = tmp_path / "a.mp3"
    path.write_bytes(b"x")
    reg, _ = registry([_reply("   ")])
    files = Files(states=("ACTIVE",))
    with pytest.raises(IngestError):
        _run(path, reg, files)
    assert ("DELETE", f"{BASE}/v1beta/files/abc") in files.calls

    reg, provider = registry([])
    files = Files(states=("FAILED",))
    with pytest.raises(IngestError):
        _run(path, reg, files)
    assert ("DELETE", f"{BASE}/v1beta/files/abc") in files.calls and not provider.calls

    empty = ModelRegistry({}, tmp_path / "models.json")
    with pytest.raises(IngestError) as exc:
        _run(path, empty, Files())
    assert "Gemini" in exc.value.message


def test_merge_drops_repeated_overlap():
    merged = media._merge(["[00:00] A\n\n[00:30] B dở", "[00:30] B đầy đủ\n\n[01:00] C"])
    assert merged == "[00:00] A\n\n[00:30] B đầy đủ\n\n[01:00] C"
    assert media._merge(["[00:00] A", "Không có mốc"]) == "[00:00] A\n\nKhông có mốc"
    assert media._last_stamp("x [1:02:03] y [1:05:00] z") == "[1:05:00]"


def test_gemini_sends_file_uri_with_low_video_resolution():
    provider = GeminiProvider("k")
    model = ModelInfo(id="gemini:m", provider="gemini", model="m", label="M")
    msg = ChatMessage("user", "chép", attachments=(Attachment("video/mp4", b"", "v.mp4", uri="https://f/1"),))
    _, _, body = provider.build_request([msg], "sys", model, 1000)
    parts = body["contents"][0]["parts"]
    assert parts[0] == {"file_data": {"mime_type": "video/mp4", "file_uri": "https://f/1"}}
    assert body["generationConfig"]["mediaResolution"] == "MEDIA_RESOLUTION_LOW"
    pdf = ChatMessage("user", "ocr", attachments=(Attachment("application/pdf", b"%PDF", "a.pdf"),))
    _, _, body = provider.build_request([pdf], "sys", model, 1000)
    assert body["generationConfig"]["mediaResolution"] == "MEDIA_RESOLUTION_MEDIUM"


def test_upload_audio_source_is_transcribed(client, monkeypatch):
    from app.ingest.base import ExtractedDoc

    seen = {}

    def fake(path, mime, **kw):
        seen.update(mime=mime, **kw)
        return ExtractedDoc(text="[00:00] Bài giảng về quang hợp ở thực vật.", meta={"ocr_model": "gemini:x"})

    monkeypatch.setattr(media, "run_transcribe_sync", fake)
    nid = client.post("/api/notebooks", json={"title": "Media"}).json()["id"]
    try:
        r = client.post(f"/api/notebooks/{nid}/sources/upload",
                        files={"files": ("Bài giảng.mp3", b"ID3" + b"\0" * 64, "audio/mpeg")})
        assert r.status_code == 201, r.text
        sid = r.json()["created"][0]["id"]
        assert r.json()["created"][0]["type"] == "audio"
        wait_for_source(client, sid)
        src = client.get(f"/api/sources/{sid}").json()
        assert src["status"] == "ready" and src["type"] == "audio"
        assert seen["mime"] == "audio/mpeg" and seen["filename"] == "Bài giảng.mp3"
        text = client.get(f"/api/sources/{sid}/content").json()["text"]
        assert "quang hợp" in text
    finally:
        client.delete(f"/api/notebooks/{nid}")
