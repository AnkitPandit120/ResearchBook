"""Kiểm tra các kết nối bằng HTTP giả lập, không cần API key thật."""
import asyncio
import json

import httpx
import pytest
from test_providers import collect, sse_body, text_of

from app.config import settings
from app.providers.registry import ModelRegistry, build_providers


@pytest.mark.parametrize("pid, url, field", [
    ("cohere", "https://api.cohere.ai/compatibility/v1", "max_tokens"),
    ("cerebras", "https://api.cerebras.ai/v1", "max_completion_tokens"),
    ("nvidia", "https://integrate.api.nvidia.com/v1", "max_tokens"),
    ("together", "https://api.together.ai/v1", "max_tokens"),
])
def test_catalog_stream(pid, url, field):
    registry = ModelRegistry(build_providers({pid.upper() + "_API_KEY": "test-key"}), settings.models_file)
    provider = registry.provider(pid)
    model = registry.provider_models(pid)[0]
    seen = []

    def respond(req):
        seen.append(req)
        return httpx.Response(200, content=sse_body([
            (None, {"choices": [{"delta": {"content": "OK"}, "finish_reason": "stop"}]}),
            (None, {"usage": {"prompt_tokens": 42, "completion_tokens": 3}}),
            (None, "[DONE]"),
        ]))

    provider.transport = httpx.MockTransport(respond)
    events = collect(provider, model=model, level="high")
    assert text_of(events) == "OK" and events[-1].usage.input_tokens == 42
    req, = seen
    assert req.url == url + "/chat/completions"
    assert req.headers["Authorization"] == "Bearer test-key"
    body = json.loads(req.content)
    assert body[field] == model.max_output_tokens and body["model"] == model.model and body["stream"]
    assert body.get("reasoning_effort") == ("high" if pid == "cerebras" else None)


@pytest.mark.parametrize("pid, payload", [
    ("cohere", {"models": [{"name": "ok"}, {"name": "old", "is_deprecated": True}]}),
    ("cerebras", {"data": [{"id": "ok"}, {"id": "old", "active": False}]}),
    ("nvidia", {"data": [{"id": "ok"}, {"id": "nvidia/nv-embed"}]}),
    ("together", [{"id": "ok", "type": "chat"}, {"id": "other", "type": "image"}]),
])
def test_remote_models(pid, payload):
    provider = build_providers({pid.upper() + "_API_KEY": "test-key"})[pid]

    def respond(req):
        assert req.url.path.endswith("/v1/models")
        assert req.headers["Authorization"] == "Bearer test-key"
        if pid == "cohere":
            assert req.url.params["endpoint"] == "chat"
        return httpx.Response(200, json=payload)

    provider.transport = httpx.MockTransport(respond)
    assert (provider.key_check_request() is None) == (pid == "nvidia")
    models = asyncio.run(provider.list_remote_models())
    assert [m["model"] for m in models] == ["ok"]
