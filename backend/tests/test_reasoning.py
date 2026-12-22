"""Test map_reasoning (mức Tức thì/Thấp/Vừa/Cao -> tham số của từng hãng), registry models.json,
và trường hợp provider thiếu key."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.providers.anthropic import AnthropicProvider
from app.providers.base import ChatMessage
from app.providers.gemini import GeminiProvider
from app.providers.model_info import ModelInfo, nearest_level
from app.providers.openai import OpenAIProvider
from app.providers.reasoning import deep_merge, map_reasoning, validate_native
from app.providers.registry import ModelError, ModelRegistry, build_providers, parse_models

ALL = ("off", "low", "medium", "high")


def model(provider, name="m", levels=ALL, default="low", reasoning=True, rmap=None, options=None, max_out=None):
    return ModelInfo(
        id=f"{provider}:{name}", provider=provider, model=name, label=name,
        max_output_tokens=max_out, supports_reasoning=reasoning,
        reasoning_levels=tuple(levels) if reasoning else (), default_reasoning=default if reasoning else None,
        reasoning_map=rmap or {}, options=options or {},
    )


# ------------------------------------------------------------------ chọn mức


def test_nearest_level():
    assert nearest_level("medium", ("low", "high")) == "low"   # hoà -> mức thấp hơn (rẻ hơn)
    assert nearest_level("off", ("low", "medium", "high")) == "low"
    assert nearest_level("high", ("off", "low")) == "low"
    assert nearest_level("high", ("off", "medium")) == "medium"
    assert nearest_level("medium", ("medium",)) == "medium"
    assert nearest_level("xhigh", ALL) is None
    assert nearest_level("low", ()) is None


def test_pick_reasoning():
    m = model("openai", levels=("low", "medium", "high"), default="medium")
    assert m.pick_reasoning("off") == "low"
    assert m.pick_reasoning(None) == "medium"
    assert m.pick_reasoning("bogus") == "medium"
    assert model("openai", reasoning=False).pick_reasoning("high") is None


# ------------------------------------------------------------------ OpenAI


@pytest.mark.parametrize("level, effort", [("off", "none"), ("low", "low"), ("medium", "medium"), ("high", "high")])
def test_openai_mapping(level, effort):
    plan = map_reasoning("openai", model("openai"), level)
    assert plan.level == level and plan.native == effort
    expected = {"effort": effort} if effort == "none" else {"effort": effort, "summary": "auto"}
    assert plan.params == {"reasoning": expected}
    assert plan.thoughts is (effort != "none")


def test_openai_custom_map_and_unsupported_off():
    sol = model("openai", levels=("low", "medium", "high"), rmap={"high": "xhigh"})
    assert map_reasoning("openai", sol, "off").params == {"reasoning": {"effort": "low", "summary": "auto"}}
    assert map_reasoning("openai", sol, "high").params["reasoning"]["effort"] == "xhigh"


# ------------------------------------------------------------------ Anthropic


def test_anthropic_adaptive_effort_with_summaries():
    for level in ("low", "medium", "high"):
        plan = map_reasoning("anthropic", model("anthropic"), level)
        assert plan.params == {
            "thinking": {"type": "adaptive", "display": "summarized"},
            "output_config": {"effort": level},
        }
        assert plan.thoughts


def test_anthropic_off_variants():
    # Mặc định (vd. Claude Haiku 5.5): thinking disabled
    assert map_reasoning("anthropic", model("anthropic"), "off").params == {"thinking": {"type": "disabled"}}
    # Claude Sonnet 5.5: "disabled" bị 400 -> between_tools, không kèm trường nào khác
    sonnet = model("anthropic", rmap={"off": "between_tools"})
    assert map_reasoning("anthropic", sonnet, "off").params == {"thinking": {"type": "between_tools"}}
    # "omit": không gửi tham số suy luận
    omit = model("anthropic", rmap={"off": "omit"})
    plan = map_reasoning("anthropic", omit, "off")
    assert plan.params == {} and plan.level == "off" and not plan.applied
    # Claude Opus 5.5 không cho tắt -> models.json không có "off" -> dùng mức thấp nhất
    opus = model("anthropic", levels=("low", "medium", "high"), default="medium")
    assert map_reasoning("anthropic", opus, "off").params["output_config"] == {"effort": "low"}


def test_anthropic_budget_tokens_for_older_models():
    old = model("anthropic", rmap={"low": 2048, "medium": 8000, "high": 16000}, max_out=4000)
    plan = map_reasoning("anthropic", old, "medium")
    assert plan.params == {"thinking": {"type": "enabled", "budget_tokens": 8000}}
    assert plan.min_output_tokens == 8000 + 4096  # max_tokens phải lớn hơn budget_tokens


def test_show_thinking_false():
    m = model("anthropic", options={"show_thinking": False})
    assert map_reasoning("anthropic", m, "high").params == {"thinking": {"type": "adaptive"}, "output_config": {"effort": "high"}}
    o = model("openai", options={"show_thinking": False})
    assert map_reasoning("openai", o, "high").params == {"reasoning": {"effort": "high"}}
    g = model("gemini", options={"show_thinking": False})
    assert map_reasoning("gemini", g, "high").params == {"generationConfig": {"thinkingConfig": {"thinkingLevel": "high"}}}


# ------------------------------------------------------------------ Gemini


@pytest.mark.parametrize("level, native", [("off", "minimal"), ("low", "low"), ("medium", "medium"), ("high", "high")])
def test_gemini_thinking_level(level, native):
    plan = map_reasoning("gemini", model("gemini"), level)
    cfg = {"thinkingLevel": native}
    if native != "minimal":
        cfg["includeThoughts"] = True
    assert plan.params == {"generationConfig": {"thinkingConfig": cfg}}


def test_gemini_budget_for_2_5_models():
    flash25 = model("gemini", rmap={"off": 0, "low": 1024, "medium": 8192, "high": -1})
    assert map_reasoning("gemini", flash25, "off").params == {"generationConfig": {"thinkingConfig": {"thinkingBudget": 0}}}
    assert map_reasoning("gemini", flash25, "high").params == {
        "generationConfig": {"thinkingConfig": {"thinkingBudget": -1, "includeThoughts": True}}}


# ------------------------------------------------------------------ model không hỗ trợ suy luận


@pytest.mark.parametrize("provider", ["openai", "anthropic", "gemini"])
@pytest.mark.parametrize("level", [None, "off", "low", "medium", "high", "bogus"])
def test_unsupported_model_ignores_level(provider, level):
    plan = map_reasoning(provider, model(provider, reasoning=False), level)
    assert plan.level is None and plan.params == {} and not plan.thoughts


def test_unknown_provider_never_raises():
    plan = map_reasoning("fake", model("fake"), "high")
    assert plan.level == "high" and plan.params == {}


def test_validate_native():
    assert validate_native("openai", "xhigh") is None
    assert validate_native("openai", "turbo") is not None
    assert validate_native("anthropic", "between_tools") is None
    assert validate_native("anthropic", 512) is not None  # budget < 1024
    assert validate_native("anthropic", 2048) is None
    assert validate_native("gemini", -1) is None and validate_native("gemini", "minimal") is None
    assert validate_native("gemini", "ultra") is not None
    assert validate_native("openai", True) is not None


def test_deep_merge():
    body = {"generationConfig": {"maxOutputTokens": 10}, "a": 1}
    deep_merge(body, {"generationConfig": {"thinkingConfig": {"thinkingLevel": "low"}}, "b": {"c": 2}})
    assert body == {"generationConfig": {"maxOutputTokens": 10, "thinkingConfig": {"thinkingLevel": "low"}},
                    "a": 1, "b": {"c": 2}}


# ------------------------------------------------------------------ tham số đến đúng request HTTP


def _capture(cls, info, level):
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(500, json={})  # chỉ cần xem request

    key = {"openai": "sk-test-1234567890", "anthropic": "sk-ant-test-1234567890", "gemini": "AIzaTEST1234567890123456"}
    p = cls(key[cls.id], timeout=5)
    p.transport = httpx.MockTransport(handler)

    async def run():
        async for _ in p.stream_chat([ChatMessage("user", "hi")], "sys", info, level):
            pass

    import app.providers.base as base
    old = base.MAX_ATTEMPTS
    base.MAX_ATTEMPTS = 1
    try:
        asyncio.run(run())
    finally:
        base.MAX_ATTEMPTS = old
    return seen["body"]


def test_reasoning_params_reach_provider_request():
    b = _capture(OpenAIProvider, model("openai", "gpt-x", max_out=900), "high")
    assert b["reasoning"] == {"effort": "high", "summary": "auto"} and b["max_output_tokens"] == 900

    b = _capture(AnthropicProvider, model("anthropic", "claude-sonnet-5-5", rmap={"off": "between_tools"}), "off")
    assert b["thinking"] == {"type": "between_tools"} and "output_config" not in b

    b = _capture(AnthropicProvider, model("anthropic", "claude-opus-5-5", levels=("low", "medium", "high")), "medium")
    assert b["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert b["output_config"] == {"effort": "medium"}

    old = model("anthropic", "claude-haiku-4-5", rmap={"high": 16000}, max_out=2000)
    b = _capture(AnthropicProvider, old, "high")
    assert b["thinking"] == {"type": "enabled", "budget_tokens": 16000}
    assert b["max_tokens"] > 16000

    b = _capture(GeminiProvider, model("gemini", "gemini-3.8-flash", max_out=500), "low")
    assert b["generationConfig"] == {"maxOutputTokens": 500,
                                     "thinkingConfig": {"thinkingLevel": "low", "includeThoughts": True}}

    b = _capture(GeminiProvider, model("gemini", "g", reasoning=False), "high")
    assert "thinkingConfig" not in b["generationConfig"]


# ------------------------------------------------------------------ models.json


def test_parse_models_fields_and_validation():
    raw = {"default": "openai:o-2", "studio_default": None, "models": [
        {"provider": "openai", "model": "o-1", "supports_reasoning": False, "reasoning_levels": ALL},
        {"provider": "openai", "model": "o-2", "reasoning_levels": ["high", "low", "bogus"],
         "default_reasoning": "medium", "reasoning_map": {"high": "xhigh", "low": "turbo", "ultra": "x"},
         "price_note": "$1", "cheap": True, "context_window": 128000},
        {"provider": "gemini", "model": "g-1", "streaming": False},
        {"provider": "anthropic", "model": "a-1"},
    ]}
    models, defaults, errors = parse_models(raw, {"openai", "gemini", "anthropic"})
    by = {m.id: m for m in models}
    assert list(by) == ["openai:o-1", "openai:o-2", "anthropic:a-1"]  # g-1 không streaming -> bỏ
    o1, o2, a1 = by["openai:o-1"], by["openai:o-2"], by["anthropic:a-1"]
    assert o1.supports_reasoning is False and o1.reasoning_levels == () and o1.default_reasoning is None
    assert o2.reasoning_levels == ("low", "high")       # chuẩn hoá thứ tự, bỏ mức sai
    assert o2.default_reasoning == "low"                # "medium" không có -> gần nhất
    assert o2.reasoning_map == {"high": "xhigh"}        # bỏ giá trị không hợp lệ
    assert o2.price_note == "$1" and o2.cheap and o2.context_window == 128000
    assert a1.supports_reasoning is False               # không ghi gì -> không suy luận
    assert defaults == {"chat": "openai:o-2", "studio": None, "ocr": None}
    joined = " ".join(errors)
    assert "bogus" in joined and "turbo" in joined and "ultra" in joined and "streaming" in joined


def test_bundled_models_json_maps_every_level():
    from app.config import settings

    reg = ModelRegistry(build_providers({}), settings.models_file)
    models = reg.all_models()
    assert reg.errors == []
    for m in models:
        if ((m.provider, m.model) in (("xai", "grok-4.20-0309-non-reasoning"), ("mai", "MAI-Thinking-1"))
                or m.provider in ("commandcode", "cohere", "nvidia", "together")
                or (m.provider == "perplexity" and not m.supports_reasoning)):
            # Các kết nối này để model dùng mức mặc định của hãng.
            assert not m.supports_reasoning
            assert map_reasoning(m.provider, m, "high").params == {}
            continue
        assert m.supports_reasoning and m.reasoning_levels, m.id
        for level in ALL:
            plan = map_reasoning(m.provider, m, level)
            assert plan.level in m.reasoning_levels
    by = {m.model: m for m in models}
    # Theo tài liệu: Opus 5.6 / 5.5, Sonnet 5.6, GPT-6.1 Sol / Gemini 3.8 Flash không tắt suy luận được.
    for name in ("claude-opus-5-6", "claude-sonnet-5-6", "claude-opus-5-5", "gpt-6.1-sol", "gemini-3.8-flash"):
        assert "off" not in by[name].reasoning_levels
    assert map_reasoning("anthropic", by["claude-sonnet-5-5"], "off").params == {"thinking": {"type": "between_tools"}}
    assert any(m.cheap for m in models)


# ------------------------------------------------------------------ thiếu key


def _models_file(tmp_path, items):
    f = tmp_path / "models.json"
    f.write_text(json.dumps({"models": items}), encoding="utf-8")
    return f


def test_providers_without_key_are_hidden_not_crashing(tmp_path):
    f = _models_file(tmp_path, [
        {"provider": "gemini", "model": "g-1", "reasoning_levels": ["off", "low"]},
        {"provider": "openai", "model": "o-1", "cheap": True},
        {"provider": "anthropic", "model": "a-1"},
    ])
    reg = ModelRegistry(build_providers({"OPENAI_API_KEY": "sk-test-123456789", "GEMINI_API_KEY": "  "}), f)
    assert {p: reg.providers[p].available for p in reg.providers} == {
        "gemini": False, "openai": True, "anthropic": False, "deepseek": False, "xai": False,
        "openrouter": False, "groq": False, "kimi": False, "qwen": False, "zai": False, "minimax": False,
        "meta": False, "commandcode": False, "mai": False,
        "perplexity": False, "mistral": False, "cohere": False, "cerebras": False, "nvidia": False, "together": False}
    assert [m.id for m in reg.available_models()] == ["openai:o-1"]
    assert reg.default_model().id == "openai:o-1" and reg.studio_default_model().id == "openai:o-1"
    with pytest.raises(ModelError) as ei:
        reg.resolve("gemini:g-1")
    assert ei.value.code == "missing_key" and "Google Gemini" in ei.value.message
    # Model đã lưu cho notebook nhưng nay thiếu key -> lặng lẽ về mặc định
    assert reg.resolve_or_default("gemini:g-1")[0].id == "openai:o-1"


def test_no_keys_at_all(tmp_path):
    reg = ModelRegistry(build_providers({}), _models_file(tmp_path, [{"provider": "openai", "model": "o-1"}]))
    assert reg.available_models() == [] and reg.default_model() is None and reg.studio_default_model() is None
    with pytest.raises(ModelError) as ei:
        reg.resolve(None)
    assert ei.value.code == "no_models" and "Cài đặt" in ei.value.message and ".env" not in ei.value.message


@pytest.mark.parametrize("cls", [OpenAIProvider, AnthropicProvider, GeminiProvider])
def test_missing_key_provider_returns_error_event_without_network(cls):
    def handler(request):
        raise AssertionError("không được gọi mạng khi thiếu key")

    p = cls("", timeout=5)
    p.transport = httpx.MockTransport(handler)

    async def run():
        return [e async for e in p.stream_chat([ChatMessage("user", "x")], "", model(cls.id), "high")]

    events = asyncio.run(run())
    assert [e.type for e in events] == ["error"]
    assert events[0].error.code == "missing_key" and "Cài đặt" in events[0].text
    assert cls.key_env not in events[0].text  # không lộ tên biến cấu hình

    async def remote():
        return await p.list_remote_models()

    with pytest.raises(Exception):
        asyncio.run(remote())


def test_legacy_env_vars_are_ignored(caplog):
    with caplog.at_level("WARNING", logger="researchbook.providers"):
        providers = build_providers({"AI_PROVIDER": "openai", "MODEL_NAME": "gpt-4", "OPENAI_API_KEY": "sk-1234567890"})
    assert providers["openai"].available
    assert "AI_PROVIDER" in caplog.text and "MODEL_NAME" in caplog.text


def test_studio_default_prefers_explicit_then_cheap(tmp_path):
    items = [{"provider": "openai", "model": "big"}, {"provider": "openai", "model": "small", "cheap": True}]
    f = tmp_path / "models.json"
    f.write_text(json.dumps({"models": items}), encoding="utf-8")
    reg = ModelRegistry(build_providers({"OPENAI_API_KEY": "sk-1234567890"}), f)
    assert reg.default_model().model == "big" and reg.studio_default_model().model == "small"
    f.write_text(json.dumps({"studio_default": "openai:big", "models": items}), encoding="utf-8")
    import os
    import time
    os.utime(f, (time.time() + 5, time.time() + 5))
    assert reg.studio_default_model().model == "big"
