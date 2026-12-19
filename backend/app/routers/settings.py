"""Trang Cài đặt → AI & API key: nhập key trên web, chọn model đại diện, thêm model tuỳ chỉnh.

KHÔNG BAO GIỜ trả key về trình duyệt (chỉ 4 ký tự cuối). Key được lưu vào backend/.env (giống
khi sửa tay) và có hiệu lực ngay, không cần khởi động lại.
"""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException

from ..i18n import N_, tr
from ..providers.base import ChatMessage, _Abort
from ..providers.model_info import LEVELS
from ..providers.registry import ModelRegistry, get_registry
from ..schemas import (
    AIConfigResponse,
    CustomModelCreate,
    ProviderEnabledUpdate,
    CustomProviderIn,
    CustomProviderTest,
    CustomProviderTestResult,
    EndpointUpdate,
    ImportModelsIn,
    ImportModelsResult,
    KeyResult,
    KeyUpdate,
    ModelTestResult,
    ProviderSettingsOut,
    PickedModelUpdate,
    SelectedModelUpdate,
)
from ..services import ai_config, budget, keystore
from .chat import model_out

router = APIRouter(prefix="/settings", tags=["settings"])

KEY_URLS = {
    "gemini": "https://aistudio.google.com/apikey",
    "openai": "https://platform.openai.com/api-keys",
    "anthropic": "https://console.anthropic.com/settings/keys",
    "deepseek": "https://platform.deepseek.com/api_keys",
    "xai": "https://console.x.ai",
    "openrouter": "https://openrouter.ai/settings/keys",
    "groq": "https://console.groq.com/keys",
    "kimi": "https://platform.kimi.ai/console/api-keys",
    "qwen": "https://modelstudio.console.alibabacloud.com/ap-southeast-1/settings/api-key",
    "zai": "https://z.ai/manage-apikey/apikey-list",
    "minimax": "https://platform.minimax.io/user-center/basic-information/interface-key",
    "meta": "https://dev.meta.ai/",
    "commandcode": "https://commandcode.ai/studio",
    "mai": "https://ai.azure.com/",
    "perplexity": "https://www.perplexity.ai/account/api/keys",
    "mistral": "https://console.mistral.ai/api-keys",
}
# Lưu ý hiện dưới tên hãng (vùng / loại key dễ nhầm). Dịch lúc trả về (_provider_out).
PROVIDER_NOTES = {
    "kimi": N_("Dùng key tạo ở platform.kimi.ai (bản quốc tế). Key của bản Trung Quốc (platform.kimi.com) không "
               "dùng được ở đây. Dòng Kimi K3 cần nạp tối thiểu 1 USD."),
    "qwen": N_("Dùng key của vùng Singapore (Alibaba Cloud Model Studio quốc tế). Key vùng Bắc Kinh (Trung Quốc) "
               "không dùng được ở đây."),
    "zai": N_("Dùng \"Standard API Key\" của z.ai. Key gói GLM Coding Plan chỉ dành cho công cụ lập trình, không "
              "dùng được ở đây."),
    "minimax": N_("Dùng key trả theo lượng dùng (pay-as-you-go) của platform.minimax.io. Key gói M Plan và key bản "
                  "Trung Quốc không dùng được ở đây."),
    "meta": N_("Meta Model API (dev.meta.ai) cần thêm phương thức thanh toán và chưa mở ở một số nước. Muse luôn "
               "suy luận nhưng Meta không gửi nội dung phần suy luận về."),
    "commandcode": N_("Cổng API của Command Code: một key gọi model của nhiều hãng (GPT, Gemini, DeepSeek, Kimi...). "
                      "Cần gói Provider, Pro, GOAT trở lên hoặc nạp tín dụng; gói Go không dùng API được. Model "
                      "Claude của Command Code chỉ có ở API kiểu Anthropic nên không có trong danh sách này."),
    "mai": N_("Model MAI chạy trên Microsoft Foundry (cần tài khoản Azure): deploy model trong Foundry rồi dán API "
              "key và endpoint của resource. Tên model phải trùng tên deployment bạn đặt (mặc định là tên model, vd. "
              "MAI-Code-2-Flash); đặt tên khác thì thêm bằng \"Thêm model tuỳ chỉnh\"."),
    "perplexity": N_("Dùng Orchestrator API của Perplexity: một key gọi model của nhiều hãng, KHÔNG tìm web (AI chỉ "
                     "trả lời từ nguồn của bạn). Model OpenAI và Claude cần hạng Tier 1 (nạp tích luỹ từ 50 USD)."),
    "mistral": N_("Mistral 5 Flash và Nano đang ở bản xem trước, luôn suy luận."),
}
VERIFY_TIMEOUT = 20


def _provider_out(registry: ModelRegistry, pid: str) -> ProviderSettingsOut:
    p = registry.provider(pid)
    models = registry.provider_models(pid)
    rep = registry.representative(pid, models)
    note = PROVIDER_NOTES.get(pid)
    custom_kind = getattr(p, "kind", None) if getattr(p, "custom", False) else None
    endpoint_env = getattr(p, "endpoint_env", None)
    return ProviderSettingsOut(
        id=pid,
        label=p.label,
        key_env=p.key_env,
        custom_kind=custom_kind,
        base_url=p.base_url if custom_kind else None,  # type: ignore[attr-defined]
        hidden_models=registry.hidden_count(pid),
        has_key=bool(p.api_key),
        key_hint=keystore.hint(p.api_key),
        from_system=keystore.is_system(p.key_env),
        available=p.available,
        needs_endpoint=bool(endpoint_env),
        endpoint=(getattr(p, "endpoint", "") or None) if endpoint_env else None,
        endpoint_from_system=bool(endpoint_env) and keystore.is_system(endpoint_env),
        enabled=registry.is_enabled(pid),
        note=tr(note) if note else None,
        key_url=KEY_URLS.get(pid),
        selected_model=rep.id if rep else None,
        selected_models=[m.id for m in registry.picked(pid, models)],
        models=[model_out(m, registry) for m in models],
    )


def _all_provider_ids(registry: ModelRegistry) -> list[str]:
    registry.all_models()  # nạp lại models.json / cấu hình (kể cả nhà cung cấp tuỳ chỉnh)
    return list(registry.providers)


def _provider_or_404(registry: ModelRegistry, pid: str):
    registry.all_models()  # có thể là nhà cung cấp tuỳ chỉnh vừa thêm
    if pid not in registry.providers:
        raise HTTPException(404, tr("Không có nhà cung cấp này"))
    return registry.provider(pid)


@router.get("/ai", response_model=AIConfigResponse)
def get_ai_config(registry: ModelRegistry = Depends(get_registry)):
    return AIConfigResponse(
        providers=[_provider_out(registry, pid) for pid in _all_provider_ids(registry)],
        errors=registry.errors,
        env_file=str(keystore.env_path()),
        max_custom=ai_config.MAX_CUSTOM_PER_PROVIDER,
    )


# ------------------------------------------------------------------ API key


@router.put("/ai/{provider_id}/key", response_model=KeyResult)
async def set_key(provider_id: str, body: KeyUpdate, registry: ModelRegistry = Depends(get_registry)):
    provider = _provider_or_404(registry, provider_id)
    try:
        key = keystore.validate(body.key)
    except keystore.KeyError_ as exc:
        raise HTTPException(422, str(exc)) from exc
    if keystore.is_system(provider.key_env):
        raise HTTPException(409, tr("Key của {provider} được đặt sẵn trong cài đặt của Windows nên không sửa "
                                    "ở đây được.", provider=provider.label))

    verified = False
    check = getattr(provider, "key_check_request", None)
    checkable = check is not None and check() is not None  # hãng có API kiểm tra key miễn phí
    if body.verify and checkable:
        # Kiểm tra trên một bản sao provider với key mới (không tốn token), chưa đụng key đang dùng.
        probe = type(provider)(key, timeout=VERIFY_TIMEOUT, base_url=getattr(provider, "base_url", None))
        transport = getattr(provider, "transport", None)
        if transport is not None:
            probe.transport = transport  # type: ignore[attr-defined]
        try:
            await asyncio.wait_for(probe.verify_key(), VERIFY_TIMEOUT + 5)
            verified = True
        except _Abort as exc:
            if exc.err.code in ("auth", "permission"):
                return KeyResult(ok=False, verified=True,
                                 message=tr("{provider} từ chối key này (key sai, đã bị thu hồi hoặc bị khoá). "
                                            "Key chưa được lưu.", provider=provider.label))
            if exc.err.code not in ("connection", "timeout", "server", "overloaded", "rate_limit", "quota"):
                return KeyResult(ok=False, verified=True, message=exc.err.message + " " + tr("Key chưa được lưu."))
            # Mất mạng / hãng quá tải / hết tiền: key có thể vẫn đúng -> vẫn lưu, báo rõ.
        except asyncio.TimeoutError:
            pass

    try:
        keystore.write(provider.key_env, key)
    except (keystore.KeyError_, OSError) as exc:
        raise HTTPException(500, tr("Không lưu được key trên máy này. Hãy thử lại.")) from exc
    await registry.set_key(provider_id, key)
    if provider_id in _EMBED_SHARED:
        _restart_embedding()
    if verified:
        message = tr("Đã lưu key của {provider} (đã kiểm tra: key hợp lệ).", provider=provider.label)
    elif getattr(provider, "endpoint_env", None) and not provider.available:
        message = tr("Đã lưu key của {provider}. Hãy dán thêm endpoint bên dưới để dùng được model.",
                     provider=provider.label)
    elif not body.verify or not checkable:
        message = tr('Đã lưu key của {provider} (chưa kiểm tra). Bấm "Chạy thử" để kiểm tra.', provider=provider.label)
    else:
        message = tr('Đã lưu key của {provider}, nhưng chưa kiểm tra được với {provider} '
                     '(mất mạng hoặc hãng đang bận). Bấm "Chạy thử" để thử lại.', provider=provider.label)
    return KeyResult(ok=True, verified=verified, message=message, provider=_provider_out(registry, provider_id))


@router.delete("/ai/{provider_id}/key", response_model=KeyResult)
async def delete_key(provider_id: str, registry: ModelRegistry = Depends(get_registry)):
    provider = _provider_or_404(registry, provider_id)
    if keystore.is_system(provider.key_env):
        raise HTTPException(409, tr("Key của {provider} được đặt sẵn trong cài đặt của Windows nên không xoá "
                                    "ở đây được.", provider=provider.label))
    try:
        keystore.write(provider.key_env, None)
    except (keystore.KeyError_, OSError) as exc:
        raise HTTPException(500, tr("Không lưu được key trên máy này. Hãy thử lại.")) from exc
    await registry.set_key(provider_id, None)
    return KeyResult(ok=True, verified=False, message=tr("Đã xoá key của {provider}.", provider=provider.label),
                     provider=_provider_out(registry, provider_id))


# ------------------------------------------------------------------ endpoint riêng (Microsoft Foundry)


@router.put("/ai/{provider_id}/endpoint", response_model=KeyResult)
async def set_endpoint(provider_id: str, body: EndpointUpdate, registry: ModelRegistry = Depends(get_registry)):
    """Lưu endpoint của hãng cần địa chỉ riêng cho từng người (MAI: resource Microsoft Foundry).

    Endpoint không phải bí mật: lưu vào backend/.env (MAI_BASE_URL) và trả lại nguyên văn."""
    provider = _provider_or_404(registry, provider_id)
    env = getattr(provider, "endpoint_env", None)
    if not env:
        raise HTTPException(404, tr("{provider} không cần endpoint riêng.", provider=provider.label))
    if keystore.is_system(env):
        raise HTTPException(409, tr("Endpoint của {provider} được đặt sẵn trong cài đặt của Windows nên không "
                                    "sửa ở đây được.", provider=provider.label))
    from ..providers.openai_compat import mai_endpoint

    raw = body.endpoint.strip()
    clean = mai_endpoint(raw) if raw else ""
    if raw and not clean:
        raise HTTPException(422, tr("Endpoint phải là địa chỉ https, ví dụ https://ten-resource.services.ai.azure.com"))
    try:
        keystore.write(env, clean or None)
    except (keystore.KeyError_, OSError) as exc:
        raise HTTPException(500, tr("Không lưu được endpoint trên máy này. Hãy thử lại.")) from exc
    await provider.aclose()
    provider.set_endpoint(clean)  # type: ignore[attr-defined]
    if not clean:
        message = tr("Đã xoá endpoint của {provider}.", provider=provider.label)
    elif provider.api_key:
        message = tr('Đã lưu endpoint của {provider}. Bấm "Chạy thử" cạnh một model để kiểm tra key và tên '
                     'deployment.', provider=provider.label)
    else:
        message = tr("Đã lưu endpoint của {provider}. Hãy dán thêm API key ở trên.", provider=provider.label)
    return KeyResult(ok=True, verified=False, message=message, provider=_provider_out(registry, provider_id))


# Hãng chat dùng chung key với bộ đọc hiểu (embedding): đổi key / bật lại thì sổ tay đang dùng hãng đó đọc tiếp.
_EMBED_SHARED = ("gemini", "openai", "openrouter")


def _restart_embedding() -> None:
    """Có key Gemini/OpenAI/OpenRouter mới -> quên lỗi cũ, nhúng nền các đoạn còn thiếu (tìm theo ý nghĩa)."""
    try:
        from ..retrieval.embedding import clear_errors, embed_in_background

        clear_errors()
        embed_in_background()
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ bật / tắt tạm

@router.put("/ai/{provider_id}/enabled", response_model=ProviderSettingsOut)
def set_provider_enabled(provider_id: str, body: ProviderEnabledUpdate, registry: ModelRegistry = Depends(get_registry)):
    """Gạt tắt tạm một nhà cung cấp (key vẫn giữ nguyên): model của hãng ẩn khỏi notebook và không
    được gọi (chat, Studio, đọc chữ, nhúng vector) cho tới khi bật lại."""
    _provider_or_404(registry, provider_id)
    ai_config.set_enabled(provider_id, body.enabled)
    if body.enabled and provider_id in _EMBED_SHARED:
        _restart_embedding()
    return _provider_out(registry, provider_id)

# ------------------------------------------------------------------ model đại diện


@router.put("/ai/{provider_id}/model", response_model=ProviderSettingsOut)
def select_model(provider_id: str, body: SelectedModelUpdate, registry: ModelRegistry = Depends(get_registry)):
    _provider_or_404(registry, provider_id)
    if body.model_id and not any(m.id == body.model_id for m in registry.provider_models(provider_id)):
        raise HTTPException(404, tr("Không có model này trong danh sách của nhà cung cấp."))
    ai_config.set_selected(provider_id, body.model_id)
    return _provider_out(registry, provider_id)


@router.put("/ai/{provider_id}/picked", response_model=ProviderSettingsOut)
def pick_model(provider_id: str, body: PickedModelUpdate, registry: ModelRegistry = Depends(get_registry)):
    """Tick / bỏ tick một model: các model đã tick đều hiện trong bộ chọn model của notebook."""
    _provider_or_404(registry, provider_id)
    models = registry.provider_models(provider_id)
    if not any(m.id == body.model_id for m in models):
        raise HTTPException(404, tr("Không có model này trong danh sách của nhà cung cấp."))
    current = [m.id for m in registry.picked(provider_id, models)]
    if body.picked:
        new = current + [body.model_id]
    else:
        new = [x for x in current if x != body.model_id]
        if not new:
            raise HTTPException(409, tr("Cần giữ ít nhất một model cho nhà cung cấp này."))
    ai_config.set_picked(provider_id, new)
    return _provider_out(registry, provider_id)


# ------------------------------------------------------------------ model tuỳ chỉnh


@router.post("/ai/{provider_id}/custom-models", response_model=ProviderSettingsOut, status_code=201)
async def add_custom_model(provider_id: str, body: CustomModelCreate, registry: ModelRegistry = Depends(get_registry)):
    """Thêm model tuỳ chỉnh: tên phải đúng - được kiểm tra với nhà cung cấp trước khi lưu."""
    provider = _provider_or_404(registry, provider_id)
    name = body.model.strip()
    if not name or any(c.isspace() for c in name):
        raise HTTPException(422, tr("Tên model không được có dấu cách."))
    if any(m.model == name for m in registry.provider_models(provider_id)):
        raise HTTPException(409, tr('Model "{model}" đã có trong danh sách của {provider}.', model=name,
                                    provider=provider.label))
    if body.reasoning_levels is not None and any(lv not in LEVELS for lv in body.reasoning_levels):
        raise HTTPException(422, tr("Mức suy luận chỉ gồm off, low, medium, high."))
    custom_gateway = registry.is_custom_provider(provider_id)
    if not provider.available and custom_gateway:
        raise HTTPException(409, tr("Hãy nhập API key của {provider} trước để chạy thử model.",
                                    provider=provider.label))

    unchecked = False
    if not provider.available:
        # Hãng chính chủ chưa có key: chưa hỏi được hãng -> lưu đúng tên bạn gõ (chưa kiểm tra).
        # Có key rồi thì bấm "Chạy thử" để chắc chắn tên model đúng.
        unchecked = True
        info = {"model": name, "label": name, "supports_reasoning": None}
    elif custom_gateway:
        # Cổng bên thứ 3: không phải cổng nào cũng liệt kê model -> chạy thử thật một câu ngắn.
        ok, message = await _try_model(provider, name)
        if not ok:
            raise HTTPException(422, tr('Chạy thử model "{model}" không được: {error}', model=name, error=message))
        info = {"model": name, "label": name, "supports_reasoning": False}
    else:
        try:
            info = await asyncio.wait_for(provider.lookup_model(name), 30)
        except _Abort as exc:
            raise HTTPException(502, tr("Không kiểm tra được tên model: {error}", error=exc.err.message)) from exc
        except asyncio.TimeoutError as exc:
            raise HTTPException(504, tr("{provider} phản hồi quá lâu, chưa kiểm tra được tên model.",
                                       provider=provider.label)) from exc
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(502, tr("Không lấy được danh sách model từ {provider}. Hãy thử lại sau.",
                                       provider=provider.label)) from exc
        if info is None:
            raise HTTPException(404, tr('{provider} không có model "{model}". Hãy kiểm tra lại đúng tên '
                                        "(phân biệt chữ hoa/thường, gạch nối, dấu chấm).",
                                        provider=provider.label, model=name))

    item = _custom_item(provider_id, name, body, info)
    if unchecked:
        item["unchecked"] = True
    if custom_gateway:
        item.update(supports_reasoning=False, reasoning_levels=[], default_reasoning=None)
    try:
        ai_config.add_custom(item)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if body.select:  # thêm vào các model hiện trong notebook (giữ các model đã tick)
        current = [m.id for m in registry.picked(provider_id)]
        ai_config.set_picked(provider_id, current + [f"{provider_id}:{name}"])
    return _provider_out(registry, provider_id)


def _custom_item(provider_id: str, name: str, body: CustomModelCreate, info: dict) -> dict:
    levels = body.reasoning_levels
    if levels is None:
        supports = info.get("supports_reasoning")
        if supports is False:
            levels = []
        elif provider_id == "openrouter":
            efforts = set(info.get("supported_efforts") or ())
            levels = ["low", "medium", "high"]
            if not info.get("reasoning_mandatory") and (not efforts or "none" in efforts):
                levels.insert(0, "off")
            if supports is None or (not supports and not efforts):
                levels = []
        elif provider_id == "anthropic" and supports:
            levels = (["off"] if info.get("can_disable_thinking") else []) + ["low", "medium", "high"]
        else:
            # Không biết chắc: chỉ cho low/medium/high (an toàn hơn - nhiều model không tắt được).
            levels = ["low", "medium", "high"] if supports is not False else []
    item: dict = {
        "provider": provider_id,
        "model": name,
        "label": (body.label or "").strip() or str(info.get("label") or name),
        "supports_reasoning": bool(levels),
        "reasoning_levels": levels,
        "default_reasoning": "low" if "low" in levels else (levels[0] if levels else None),
    }
    ctx = body.context_window or info.get("context_window")
    if isinstance(ctx, int) and ctx > 0:
        item["context_window"] = ctx
    out = info.get("max_output_tokens")
    if isinstance(out, int) and out > 0:
        item["max_output_tokens"] = min(out, 64_000)
    if isinstance(info.get("price"), dict):
        item["price"] = info["price"]
    if info.get("vision"):
        item["vision"] = True
    return item


@router.delete("/ai/{provider_id}/custom-models/{model_name:path}", response_model=ProviderSettingsOut)
def delete_custom_model(provider_id: str, model_name: str, registry: ModelRegistry = Depends(get_registry)):
    _provider_or_404(registry, provider_id)
    if not ai_config.remove_custom(provider_id, model_name):
        raise HTTPException(404, tr("Không có model tuỳ chỉnh này."))
    return _provider_out(registry, provider_id)


@router.delete("/ai/{provider_id}/models/{model_id:path}", response_model=ProviderSettingsOut)
def delete_model(provider_id: str, model_id: str, registry: ModelRegistry = Depends(get_registry)):
    """Nút thùng rác cạnh model: xoá model tuỳ chỉnh, hoặc ẩn model có sẵn (khôi phục được)."""
    _provider_or_404(registry, provider_id)
    model = next((m for m in registry.provider_models(provider_id) if m.id == model_id), None)
    if model is None:
        raise HTTPException(404, tr("Không có model này trong danh sách của nhà cung cấp."))
    if model.custom:
        ai_config.remove_custom(provider_id, model.model)
    else:
        ai_config.set_hidden(model.id, True)
    return _provider_out(registry, provider_id)


@router.post("/ai/{provider_id}/models/restore", response_model=ProviderSettingsOut)
def restore_models(provider_id: str, registry: ModelRegistry = Depends(get_registry)):
    """Hiện lại các model có sẵn đã xoá của nhà cung cấp."""
    _provider_or_404(registry, provider_id)
    ai_config.unhide_provider(provider_id)
    return _provider_out(registry, provider_id)


# ------------------------------------------------------------------ nhà cung cấp tuỳ chỉnh (bên thứ 3)


def _is_loopback_host(host: str) -> bool:
    import ipaddress

    host = (host or "").strip("[]").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _check_base_url(url: str, kind: str) -> str:
    from urllib.parse import urlsplit

    from ..providers.custom import normalize_base_url

    clean = normalize_base_url(url, kind)
    parts = urlsplit(clean)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise HTTPException(422, tr("Base URL phải bắt đầu bằng http:// hoặc https://, ví dụ "
                                    "https://api.example.com/v1"))
    if "@" in parts.netloc:
        raise HTTPException(422, tr("Base URL không được chứa tên đăng nhập hay mật khẩu; nhập API key ở ô riêng."))
    if parts.scheme == "http" and not _is_loopback_host(parts.hostname):
        raise HTTPException(422, tr("Cổng API ngoài máy này phải dùng https:// để API key không bị lộ trên đường "
                                    "truyền. http:// chỉ dùng cho model chạy ngay trên máy (localhost, 127.0.0.1)."))
    return clean


def _saved_key_for(pid: str | None, kind: str, base: str, registry: ModelRegistry) -> str | None:
    from ..providers.custom import normalize_base_url

    if not pid or not registry.is_custom_provider(pid):
        return None
    saved = next((p for p in ai_config.load_providers() if p.get("id") == pid), None)
    if not saved or saved.get("kind") != kind:
        return None
    if normalize_base_url(str(saved.get("base_url") or ""), kind) != base:
        return None
    return registry.provider(pid).api_key or None


async def _try_model(provider, model_name: str) -> tuple[bool, str]:
    """Gửi một câu rất ngắn tới model; (True, câu trả lời) hoặc (False, lỗi tiếng Việt)."""
    from ..providers.model_info import ModelInfo

    info = ModelInfo(id=f"{provider.id}:{model_name}", provider=provider.id, model=model_name, label=model_name)
    reply: list[str] = []
    stream = provider.stream_chat([ChatMessage("user", "Trả lời đúng một từ: OK")],  # i18n-ignore (prompt gửi AI)
                                  "Chỉ trả lời 'OK'.", info, None, max_output_tokens=256)
    try:
        async with asyncio.timeout(60):
            async for ev in stream:
                if ev.type == "token":
                    reply.append(ev.text)
                elif ev.type == "error" and ev.error:
                    return False, ev.error.message
    except TimeoutError:
        return False, tr("cổng API phản hồi quá lâu (hơn 60 giây).")
    finally:
        aclose = getattr(stream, "aclose", None)
        if aclose:
            await aclose()
    return True, "".join(reply).strip()[:200]


async def _probe(provider, test_model: str | None) -> CustomProviderTestResult:
    """Kiểm tra cổng: lấy danh sách model (nếu có), rồi chạy thử một model."""
    models: list[str] = []
    list_error: str | None = None
    try:
        items = await asyncio.wait_for(provider.list_remote_models(), 25)
        models = [str(m["model"]) for m in items if m.get("model")]
    except _Abort as exc:
        list_error = exc.err.message
        if exc.err.code in ("auth", "permission"):
            return CustomProviderTestResult(ok=False, message=tr("Cổng API từ chối key này: key sai, đã hết hạn hoặc "
                                                                 "bị thu hồi. Hãy kiểm tra lại API key."))
    except Exception:  # noqa: BLE001 - cổng không có /models: vẫn thử gọi model
        list_error = tr("Cổng không cung cấp danh sách model.")
    target = (test_model or "").strip() or (models[0] if models else "")
    if not target:
        return CustomProviderTestResult(
            ok=False, models=models,
            message=(f"{list_error} " if list_error else "")
            + tr('Hãy nhập tên một model của cổng này (vd. gpt-4o-mini, claude-sonnet-5-5) vào ô "Model để thử".'),
        )
    ok, detail = await _try_model(provider, target)
    if not ok:
        return CustomProviderTestResult(ok=False, models=models, tested_model=target,
                                        message=tr('Gọi model "{model}" không được: {error}', model=target,
                                                   error=detail))
    found = " " + tr("Cổng có {n} model.", n=len(models)) if models else ""
    return CustomProviderTestResult(ok=True, models=models, tested_model=target,
                                    message=tr('Kết nối được! Model "{model}" trả lời bình thường.', model=target)
                                    + found)


def _temp_provider(body, registry: ModelRegistry):
    """Provider tạm để thử key / URL trước khi lưu (key trống khi sửa = dùng key đã lưu)."""
    from ..providers.custom import CustomAnthropicProvider, CustomOpenAIProvider

    base = _check_base_url(body.base_url, body.kind)
    key = body.api_key.strip()
    asked_pid = getattr(body, "provider_id", None)
    pid = asked_pid if asked_pid and registry.is_custom_provider(asked_pid) else "custom-probe00"
    if not key:
        key = _saved_key_for(asked_pid, body.kind, base, registry) or ""
        if not key and asked_pid and registry.is_custom_provider(asked_pid):
            raise HTTPException(422, tr("Địa chỉ hoặc loại cổng đã đổi: hãy nhập lại API key. Key đã lưu chỉ được gửi "
                                        "tới đúng địa chỉ cũ."))
    if not key:
        raise HTTPException(422, tr("Hãy nhập API key của cổng."))
    cls = CustomAnthropicProvider if body.kind == "anthropic" else CustomOpenAIProvider
    p = cls(pid, tr("Cổng API"), key, base, timeout=VERIFY_TIMEOUT + 40)
    transport = (getattr(registry.providers.get(pid), "transport", None) if pid != "custom-probe00" else None) \
        or _TEST_TRANSPORT.get("value")
    if transport is not None:
        p.transport = transport
    return p


# Test có thể đặt httpx.MockTransport cho provider tạm (không gọi mạng thật).
_TEST_TRANSPORT: dict = {}


@router.post("/ai/custom/test", response_model=CustomProviderTestResult)
async def test_custom_provider(body: CustomProviderTest, registry: ModelRegistry = Depends(get_registry)):
    """Nút "Kiểm tra kết nối" trong form: thử key + URL, KHÔNG lưu gì."""
    return await _probe(_temp_provider(body, registry), body.test_model)


@router.post("/ai/custom", response_model=ProviderSettingsOut, status_code=201)
async def create_custom_provider(body: CustomProviderIn, registry: ModelRegistry = Depends(get_registry)):
    """Thêm nhà cung cấp tuỳ chỉnh. Chỉ lưu khi kiểm tra kết nối thành công."""
    import secrets

    from ..providers.custom import key_env_for

    if not body.api_key.strip():
        raise HTTPException(422, tr("Hãy nhập API key của cổng."))
    try:
        keystore.validate(body.api_key)
    except keystore.KeyError_ as exc:
        raise HTTPException(422, str(exc)) from exc
    pid = f"custom-{secrets.token_hex(5)}"
    probe = _temp_provider(CustomProviderTest(kind=body.kind, base_url=body.base_url, api_key=body.api_key,
                                              test_model=body.test_model), registry)
    result = await _probe(probe, body.test_model)
    if not result.ok:
        raise HTTPException(422, result.message)

    keystore.write(key_env_for(pid), body.api_key)
    try:
        ai_config.save_provider({"id": pid, "kind": body.kind, "label": body.label.strip(),
                                 "base_url": _check_base_url(body.base_url, body.kind)})
    except ValueError as exc:
        keystore.write(key_env_for(pid), None)
        raise HTTPException(409, str(exc)) from exc
    # Model vừa chạy thử được -> thêm sẵn làm model đầu tiên (đại diện).
    if result.tested_model:
        ai_config.add_custom({"provider": pid, "model": result.tested_model, "label": result.tested_model,
                              "supports_reasoning": False, "reasoning_levels": []})
    return _provider_out(registry, pid)


@router.put("/ai/custom/{provider_id}", response_model=ProviderSettingsOut)
async def update_custom_provider(provider_id: str, body: CustomProviderIn,
                                 registry: ModelRegistry = Depends(get_registry)):
    """Sửa tên / Base URL / key (key trống = giữ key cũ). Kiểm tra lại kết nối trước khi lưu."""
    from ..providers.custom import key_env_for

    if not registry.is_custom_provider(provider_id):
        raise HTTPException(404, tr("Không có nhà cung cấp tuỳ chỉnh này."))
    if body.api_key.strip():
        try:
            keystore.validate(body.api_key)
        except keystore.KeyError_ as exc:
            raise HTTPException(422, str(exc)) from exc
    models = registry.provider_models(provider_id)
    test_model = body.test_model or (registry.representative(provider_id, models).model if models else None)
    probe = _temp_provider(CustomProviderTest(kind=body.kind, base_url=body.base_url, api_key=body.api_key,
                                              provider_id=provider_id, test_model=test_model), registry)
    result = await _probe(probe, test_model)
    if not result.ok:
        raise HTTPException(422, result.message)
    if body.api_key.strip():
        keystore.write(key_env_for(provider_id), body.api_key)
    ai_config.save_provider({"id": provider_id, "kind": body.kind, "label": body.label.strip(),
                             "base_url": _check_base_url(body.base_url, body.kind)})
    registry.is_custom_provider(provider_id)
    return _provider_out(registry, provider_id)


@router.delete("/ai/custom/{provider_id}", status_code=204)
def delete_custom_provider(provider_id: str, registry: ModelRegistry = Depends(get_registry)):
    from ..providers.custom import key_env_for

    if not registry.is_custom_provider(provider_id):
        raise HTTPException(404, tr("Không có nhà cung cấp tuỳ chỉnh này."))
    ai_config.delete_provider(provider_id)
    try:
        keystore.write(key_env_for(provider_id), None)
    except (keystore.KeyError_, OSError):
        pass


@router.post("/ai/{provider_id}/import-models", response_model=ImportModelsResult)
async def import_models(provider_id: str, body: ImportModelsIn, registry: ModelRegistry = Depends(get_registry)):
    """Nhập model từ danh sách của cổng: các model được chọn, hoặc tự chọn tối đa 10 model."""
    provider = _provider_or_404(registry, provider_id)
    if not registry.is_custom_provider(provider_id):
        raise HTTPException(400, tr("Chỉ nhập model tự động cho nhà cung cấp tuỳ chỉnh."))
    try:
        items = await asyncio.wait_for(provider.list_remote_models(), 30)
    except _Abort as exc:
        raise HTTPException(502, tr("Không lấy được danh sách model: {error}", error=exc.err.message)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, tr("Cổng này không cung cấp danh sách model. Hãy thêm model bằng tên.")) from exc
    remote = {str(m["model"]): m for m in items if m.get("model")}
    have = {m.model for m in registry.provider_models(provider_id)}
    room = ai_config.MAX_CUSTOM_PER_PROVIDER - len(have)
    wanted = [m for m in (body.models or _pick_models(list(remote))) if m not in have]
    added: list[str] = []
    skipped: list[str] = []
    for name in wanted:
        if name not in remote or room <= 0:
            skipped.append(name)
            continue
        info = remote[name]
        item = {"provider": provider_id, "model": name, "label": str(info.get("label") or name),
                "supports_reasoning": False, "reasoning_levels": []}
        ctx = info.get("context_window")
        if isinstance(ctx, int) and ctx > 0:
            item["context_window"] = ctx
        try:
            ai_config.add_custom(item)
        except ValueError:
            skipped.append(name)
            continue
        added.append(name)
        room -= 1
    return ImportModelsResult(added=added, skipped=skipped, provider=_provider_out(registry, provider_id))


_NON_CHAT_HINTS = ("embed", "embedding", "whisper", "tts", "audio", "image", "dall-e", "vision-preview",
                   "moderation", "rerank", "search", "transcribe", "realtime", "sora", "imagen", "veo")
# Ưu tiên model chat phổ biến của các hãng khi tự chọn 10 model.
_PREFERRED = ("gpt", "claude", "gemini", "deepseek", "grok", "qwen", "llama", "mistral", "glm", "kimi")


def _pick_models(names: list[str], limit: int = 10) -> list[str]:
    """Tự chọn tối đa `limit` model chat: bỏ model nhúng/ảnh/giọng nói, ưu tiên hãng phổ biến, đa dạng hãng."""
    chat = [n for n in names if not any(h in n.lower() for h in _NON_CHAT_HINTS)]
    ranked = sorted(chat, key=lambda n: next((i for i, p in enumerate(_PREFERRED) if p in n.lower()), len(_PREFERRED)))
    picked: list[str] = []
    per_family: dict[int, int] = {}
    for n in ranked:  # mỗi hãng tối đa 3 model để danh sách đa dạng
        fam = next((i for i, p in enumerate(_PREFERRED) if p in n.lower()), -1)
        if per_family.get(fam, 0) >= 3:
            continue
        per_family[fam] = per_family.get(fam, 0) + 1
        picked.append(n)
        if len(picked) >= limit:
            return picked
    for n in ranked:  # còn chỗ thì lấp bằng model còn lại
        if n not in picked:
            picked.append(n)
        if len(picked) >= limit:
            break
    return picked


# ------------------------------------------------------------------ chạy thử


@router.post("/ai/{provider_id}/test", response_model=ModelTestResult)
async def test_model(provider_id: str, body: SelectedModelUpdate, registry: ModelRegistry = Depends(get_registry)):
    """Gửi một câu rất ngắn để chắc chắn key + model chạy được (tốn vài chục token)."""
    provider = _provider_or_404(registry, provider_id)
    models = registry.provider_models(provider_id)
    model = next((m for m in models if m.id == body.model_id), None) if body.model_id else \
        registry.representative(provider_id, models)
    if model is None:
        raise HTTPException(404, tr("Không có model này."))
    if not provider.available:
        raise HTTPException(409, tr("Chưa có API key của {provider}.", provider=provider.label))
    st = budget.status()
    if st.blocked_for(provider.id):
        raise HTTPException(402, st.message_for(provider.id))

    started = time.monotonic()
    reply: list[str] = []
    usage: dict | None = None
    level = model.reasoning_levels[0] if model.reasoning_levels else None
    stream = provider.stream_chat([ChatMessage("user", "Trả lời đúng một từ: OK")],  # i18n-ignore (prompt gửi AI)
                                  "Bạn là trợ lý kiểm tra kết nối. Chỉ trả lời 'OK'.", model, level,  # type: ignore[arg-type]
                                  max_output_tokens=2048)
    try:
        async with asyncio.timeout(90):
            async for ev in stream:
                if ev.type == "token":
                    reply.append(ev.text)
                elif ev.type == "usage" and ev.usage:
                    usage = ev.usage.as_dict()
                elif ev.type == "error" and ev.error:
                    return ModelTestResult(ok=False, message=ev.error.message,
                                           elapsed_ms=int((time.monotonic() - started) * 1000))
    except TimeoutError:
        return ModelTestResult(ok=False, message=tr("{provider} phản hồi quá lâu (hơn 90 giây).",
                                                    provider=provider.label),
                               elapsed_ms=int((time.monotonic() - started) * 1000))
    finally:
        aclose = getattr(stream, "aclose", None)
        if aclose:
            await aclose()
    if usage:
        from ..providers.pricing import usage_cost

        cost = usage_cost(model.price, usage)
        if cost is not None:
            usage["cost_usd"] = cost
        try:  # vài chục token, vẫn ghi vào chi phí cho minh bạch
            budget.record("chat", notebook_id=None, model_id=model.id, provider=model.provider, usage=usage)
        except Exception:  # noqa: BLE001
            pass
    text = "".join(reply).strip()
    return ModelTestResult(ok=True, message=tr("{model} trả lời bình thường.", model=tr(model.label)),
                           reply=text[:200] or None,
                           elapsed_ms=int((time.monotonic() - started) * 1000), usage=usage)
