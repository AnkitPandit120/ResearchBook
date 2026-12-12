"""Ước tính chi phí từ giá trong models.json."""

from __future__ import annotations

import json

import pytest
from test_chat import FakeProvider, chat  # noqa: F401

from app.main import app
from app.providers.base import StreamEvent, Usage
from app.providers.pricing import Price, estimate_cost, parse_price, usage_cost
from app.providers.registry import ModelRegistry, build_providers, get_registry


def test_estimate_cost_basic_cached_and_long_context():
    p = Price(input=2.0, output=10.0, cached_input=0.2)
    assert estimate_cost(p, 1_000_000, 0) == 2.0
    assert estimate_cost(p, 0, 1_000_000) == 10.0
    # 600K vào, trong đó 400K đọc từ cache: 200K*2 + 400K*0.2 = 0.4 + 0.08
    assert estimate_cost(p, 600_000, 0, cached_input_tokens=400_000) == pytest.approx(0.48)
    long = Price(input=0.1, output=0.5, long_context_threshold=100_000, long_input=0.5, long_output=2.5)
    assert estimate_cost(long, 100_000, 1_000) == pytest.approx(0.01 + 0.0005)
    assert estimate_cost(long, 100_001, 1_000) == pytest.approx(0.0500005 + 0.0025, abs=1e-6)  # làm tròn 6 số
    assert estimate_cost(None, 10, 10) is None
    assert usage_cost(p, {"input_tokens": 1000, "output_tokens": 200, "thinking_tokens": 150}) == pytest.approx(0.004)


@pytest.mark.parametrize("raw, ok", [
    ({"input": 1, "output": 2}, True),
    ({"input": 1}, False),
    ({"input": -1, "output": 2}, False),
    ({"input": "1", "output": 2}, False),
    ({"input": 1, "output": 2, "long_context_threshold": 0}, False),
    ("1/2", False),
])
def test_parse_price(raw, ok):
    price, err = parse_price(raw)
    assert (price is not None) == ok and (err is None) == ok


def test_bundled_models_have_prices():
    from app.config import settings

    reg = ModelRegistry(build_providers({}), settings.models_file)
    assert reg.errors == []
    # Mọi model trả bằng USD đều có giá; GitHub Copilot tính bằng AI credits nên không có giá USD.
    for m in reg.all_models():
        if m.provider == "copilot":
            assert m.price is None
        elif m.model.endswith(":free"):  # biến thể miễn phí của OpenRouter
            assert m.price is not None and m.price.input == 0 and m.price.output == 0, m.id
        else:
            assert m.price is not None and m.price.input > 0, m.id


@pytest.fixture()
def priced(client, tmp_path):
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"models": [
        {"provider": "fake", "model": "p", "label": "Có giá", "context_window": 1000000, "max_output_tokens": 8000,
         "price": {"input": 3.0, "output": 15.0}},
        {"provider": "fake", "model": "n", "label": "Không giá"},
    ]}), encoding="utf-8")
    provider = FakeProvider(script=[StreamEvent.token("Ok."), StreamEvent.make_usage(Usage(input_tokens=2000, output_tokens=500))])
    app.dependency_overrides[get_registry] = lambda: ModelRegistry({"fake": provider}, models)
    yield provider
    app.dependency_overrides.pop(get_registry, None)


def test_cost_in_models_estimate_and_chat(client, priced):
    nid = client.post("/api/notebooks", json={"title": "Giá"}).json()["id"]
    try:
        models = {m["id"]: m for m in client.get("/api/models").json()["models"]}
        assert models["fake:p"]["price"] == {"input": 3.0, "output": 15.0}
        assert models["fake:n"]["price"] is None

        est = client.post(f"/api/notebooks/{nid}/context-estimate", json={"model": "fake:p"}).json()
        assert est["estimated_cost_min"] < est["estimated_cost"]
        assert est["estimated_cost"] == pytest.approx((est["estimated_input_tokens"] * 3 + 8000 * 15) / 1e6, rel=1e-3)
        assert client.post(f"/api/notebooks/{nid}/context-estimate", json={"model": "fake:n"}).json()["estimated_cost"] is None

        _, events = chat(client, nid, model="fake:p")
        usage = dict(events)["usage"]
        assert usage["cost_usd"] == pytest.approx(2000 * 3 / 1e6 + 500 * 15 / 1e6)
        saved = client.get(f"/api/notebooks/{nid}/messages").json()[-1]["usage"]
        assert saved["cost_usd"] == usage["cost_usd"]

        _, events = chat(client, nid, model="fake:n")
        assert "cost_usd" not in dict(events)["usage"]
    finally:
        client.delete(f"/api/notebooks/{nid}")
