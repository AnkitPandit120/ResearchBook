"""Danh sách nhà cung cấp (theo API key) và danh sách model (models.json + model tuỳ chỉnh).

- Mỗi hãng một key (GEMINI_API_KEY, OPENAI_API_KEY...), nhập ở trang Cài đặt hoặc backend/.env.
  Hãng không có key vẫn được tạo nhưng `available = False`: model của nó bị ẩn khỏi /api/models
  và chọn nó thì nhận thông báo tiếng Việt (app không crash). Đổi key không cần khởi động lại.
- models.json: tối đa MAX_MODELS_PER_PROVIDER model mỗi hãng, xếp theo mức nên dùng; model đầu
  tiên của mỗi hãng là model ĐẠI DIỆN mặc định. Được đọc lại tự động khi file thay đổi; file lỗi
  cú pháp: giữ cấu hình hợp lệ gần nhất và báo lỗi qua /api/models.
- Cấu hình người dùng (trang Cài đặt, lưu trong database): model đại diện của từng hãng và model
  tuỳ chỉnh. Bộ chọn model trong notebook chỉ hiện model đại diện (mỗi hãng một model).
"""

from __future__ import annotations

import dataclasses
import json
import logging
import os
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Protocol

from .. import i18n
from ..config import settings
from ..i18n import N_, tr
from .anthropic import AnthropicProvider
from .base import LLMProvider
from .errors import Msg, friendly_message, render
from .gemini import GeminiProvider
from .model_info import LEVELS, ModelInfo, nearest_level
from .openai import OpenAIProvider
from .openai_compat import (CerebrasProvider, CohereProvider, CommandCodeProvider, DeepSeekProvider, GroqProvider,
                            KimiProvider, MAIProvider, MetaProvider, NvidiaProvider, TogetherProvider,
                            MiniMaxProvider, MistralProvider, OpenRouterProvider, PerplexityProvider, QwenProvider,
                            XAIProvider, ZaiProvider)
from .pricing import parse_price
from .reasoning import validate_native

log = logging.getLogger("researchbook.providers")

PROVIDER_CLASSES: dict[str, type[LLMProvider]] = {
    "gemini": GeminiProvider,
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "deepseek": DeepSeekProvider,
    "xai": XAIProvider,
    "openrouter": OpenRouterProvider,
    "groq": GroqProvider,
    "kimi": KimiProvider,
    "qwen": QwenProvider,
    "zai": ZaiProvider,
    "minimax": MiniMaxProvider,
    "meta": MetaProvider,
    "commandcode": CommandCodeProvider,
    "mai": MAIProvider,
    "perplexity": PerplexityProvider,
    "mistral": MistralProvider,
    "cohere": CohereProvider,
    "cerebras": CerebrasProvider,
    "nvidia": NvidiaProvider,
    "together": TogetherProvider,
}
MAX_MODELS_PER_PROVIDER = 20
SETTINGS_HINT = N_("Cài đặt (biểu tượng bánh răng) → AI & API key")  # dịch lúc dùng: tr(SETTINGS_HINT)


class ConfigStore(Protocol):
    """Cấu hình model của người dùng (xem services/ai_config.py).

    load_hidden / load_providers là tuỳ chọn (bản giả trong test có thể không có)."""

    def version(self) -> int: ...

    def load(self) -> tuple[dict[str, str], list[dict[str, Any]]]: ...

# Biến cũ (một provider/model cố định) đã bỏ - thay bằng models.json + chọn trong giao diện.
LEGACY_ENV = ("AI_PROVIDER", "MODEL_NAME")

__all__ = ["ModelError", "ModelInfo", "ModelRegistry", "build_providers", "get_registry"]


class ModelError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def build_providers(env: Mapping[str, str] | None = None) -> dict[str, LLMProvider]:
    env = os.environ if env is None else env
    for name in LEGACY_ENV:
        if env.get(name, "").strip():
            log.warning("%s trong .env không còn được dùng - chọn model trong giao diện "
                        "(danh sách ở backend/models.json).", name)
    providers: dict[str, LLMProvider] = {}
    for pid, cls in PROVIDER_CLASSES.items():
        key = env.get(cls.key_env, "")
        base_url = env.get(f"{pid.upper()}_BASE_URL", "").strip() or None
        providers[pid] = cls(key, timeout=settings.ai_timeout, base_url=base_url)  # type: ignore[call-arg]
    return providers


# ------------------------------------------------------------------ đọc models.json


def _pos_int(v: Any) -> int | None:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def _parse_model(item: dict, where: str, providers: set[str], errors: list[str]) -> ModelInfo | None:
    provider = str(item.get("provider", "")).strip().lower()
    model = str(item.get("model", "")).strip()
    if provider not in providers:
        errors.append(Msg(N_('{where}: provider "{provider}" không hợp lệ ({allowed}).'), where=where,
                          provider=provider, allowed=", ".join(sorted(providers))))
        return None
    if not model:
        errors.append(Msg(N_('{where}: thiếu "model" (tên model của nhà cung cấp).'), where=where))
        return None
    mid = str(item.get("id") or f"{provider}:{model}").strip()

    supports = item.get("supports_reasoning")
    raw_levels = item.get("reasoning_levels")
    if supports is None:  # không ghi -> suy ra từ reasoning_levels
        supports = bool(raw_levels)
    supports = bool(supports)

    levels: list[str] = []
    if supports:
        if raw_levels is None:
            raw_levels = list(LEVELS)
        if not isinstance(raw_levels, list):
            errors.append(Msg(N_('{where}: "reasoning_levels" phải là một mảng.'), where=where))
            raw_levels = []
        bad = [lv for lv in raw_levels if lv not in LEVELS]
        if bad:
            errors.append(Msg(N_("{where}: mức suy luận không hợp lệ {bad} (chỉ off, low, medium, high)."),
                              where=where, bad=bad))
        levels = [lv for lv in LEVELS if lv in raw_levels]  # chuẩn hoá thứ tự
        if not levels:
            supports = False

    reasoning_map: dict[str, Any] = {}
    raw_map = item.get("reasoning_map") or {}
    if not isinstance(raw_map, dict):
        errors.append(Msg(N_('{where}: "reasoning_map" phải là một object.'), where=where))
        raw_map = {}
    for lv, native in raw_map.items():
        if lv not in LEVELS:
            errors.append(Msg(N_('{where}: reasoning_map có mức "{level}" không hợp lệ.'), where=where, level=lv))
            continue
        problem = validate_native(provider, native)
        if problem:
            errors.append(Msg(N_('{where}: reasoning_map["{level}"] = {value}: {problem}.'), where=where, level=lv,
                              value=repr(native), problem=problem))
            continue
        reasoning_map[lv] = native

    default = item.get("default_reasoning")
    if supports:
        if default not in LEVELS:
            default = None
        default = nearest_level(default, levels) if default else levels[min(1, len(levels) - 1)]
    else:
        default = None

    options = item.get("options") if isinstance(item.get("options"), dict) else {}
    context_window = _pos_int(item.get("context_window"))
    max_output = _pos_int(item.get("max_output_tokens"))
    # Giới hạn token MỖI REQUEST của gói đang dùng (vd. Groq miễn phí: 8.000 token/phút - một
    # request lớn hơn luôn bị từ chối). Coi như context window nhỏ lại để app tự gửi ít nguồn hơn.
    limit = _pos_int(options.get("max_request_tokens"))
    if limit:
        context_window = min(context_window or limit, limit)
        max_output = min(max_output or limit // 4, max(limit // 4, 512))
    price = item.get("price_note")
    price_obj, price_err = parse_price(item.get("price"))
    if price_err:
        errors.append(Msg(N_("{where}: {problem}."), where=where, problem=price_err))
    return ModelInfo(
        id=mid,
        provider=provider,
        model=model,
        label=str(item.get("label") or model),
        context_window=context_window,
        max_output_tokens=max_output,
        supports_reasoning=supports,
        reasoning_levels=tuple(levels),
        default_reasoning=default,
        reasoning_map=reasoning_map,
        streaming=item.get("streaming", True) is not False,
        price_note=str(price) if price else None,
        price=price_obj,
        cheap=bool(item.get("cheap", False)),
        vision=bool(item.get("vision", False)),
        options=options,
    )


def parse_models(raw: Any, providers: set[str]) -> tuple[list[ModelInfo], dict[str, str | None], list[str]]:
    """Trả về (danh sách model, {"chat": id mặc định, "studio": id mặc định}, lỗi)."""
    if not isinstance(raw, dict) or not isinstance(raw.get("models"), list):
        return [], {}, [Msg(N_('models.json phải là một object có mảng "models".'))]
    errors: list[str] = []
    models: list[ModelInfo] = []
    seen: set[str] = set()
    per_provider: dict[str, int] = {}
    for i, item in enumerate(raw["models"], start=1):
        where = Msg(N_("models.json, model thứ {index}"), index=i)
        if not isinstance(item, dict):
            errors.append(Msg(N_("{where}: phải là một object."), where=where))
            continue
        info = _parse_model(item, where, providers, errors)
        if info is None:
            continue
        if info.id in seen:
            errors.append(Msg(N_('{where}: trùng id "{id}", bỏ qua.'), where=where, id=info.id))
            continue
        if not info.streaming:
            errors.append(Msg(N_('{where}: ResearchBook cần model hỗ trợ streaming, bỏ qua "{id}".'), where=where,
                              id=info.id))
            continue
        if per_provider.get(info.provider, 0) >= MAX_MODELS_PER_PROVIDER:
            errors.append(Msg(N_('{where}: mỗi nhà cung cấp tối đa {max} model, bỏ qua "{id}" '
                                 "(thêm bằng \"model tuỳ chỉnh\" trong Cài đặt nếu cần)."),
                              where=where, max=MAX_MODELS_PER_PROVIDER, id=info.id))
            continue
        per_provider[info.provider] = per_provider.get(info.provider, 0) + 1
        seen.add(info.id)
        models.append(info)
    defaults = {
        "chat": str(raw["default"]) if raw.get("default") else None,
        "studio": str(raw["studio_default"]) if raw.get("studio_default") else None,
        "ocr": str(raw["ocr_default"]) if raw.get("ocr_default") else None,
    }
    return models, defaults, errors


# ------------------------------------------------------------------ registry


class ModelRegistry:
    def __init__(self, providers: dict[str, LLMProvider], models_file: Path, config: ConfigStore | None = None):
        self.providers = providers
        self.models_file = models_file
        # None = không có cấu hình người dùng: mọi model dùng được đều hiện trong bộ chọn.
        self.config = config
        self._lock = threading.Lock()
        self._mtime: int | None = None
        self._config_version: int | None = None
        self._models: list[ModelInfo] = []
        self._custom: list[ModelInfo] = []
        self._hidden: set[str] = set()
        self._disabled: set[str] = set()   # nhà cung cấp người dùng tắt tạm (vẫn giữ key)
        self._custom_provider_ids: set[str] = set()
        self._selected: dict[str, list[str]] = {}   # hãng -> các model đã tick (bộ chọn của notebook)
        self._defaults: dict[str, str | None] = {}
        self._file_errors: list[str] = []
        self._custom_errors: list[str] = []
        # ngôn ngữ -> (danh sách gốc, bản có tên / ghi chú giá đã dịch)
        self._translated: dict[str, tuple[list[ModelInfo], list[ModelInfo]]] = {}

    @property
    def errors(self) -> list[str]:
        """Lỗi models.json / model tuỳ chỉnh, dịch theo ngôn ngữ của request đang đọc."""
        return [render(e) for e in self._file_errors + self._custom_errors]

    def _reload_if_changed(self) -> None:
        try:
            mtime = self.models_file.stat().st_mtime_ns
        except OSError:
            mtime = -1
        with self._lock:
            if mtime != self._mtime:
                self._mtime = mtime
                self._load_file(mtime)
            if self.config is not None:
                version = self.config.version()
                if version != self._config_version:
                    self._config_version = version
                    self._load_config()

    def _load_file(self, mtime: int) -> None:
        if mtime == -1:
            self._models, self._defaults = [], {}
            self._file_errors = [Msg(N_("Không tìm thấy file {name}."), name=self.models_file.name)]
            return
        try:
            raw = json.loads(self.models_file.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            line = getattr(exc, "lineno", None)
            error = exc.__class__.__name__
            self._file_errors = [Msg(N_("models.json bị lỗi cú pháp (dòng {line}): {error}."), line=line, error=error)
                                 if line else Msg(N_("models.json bị lỗi cú pháp: {error}."), error=error)]
            log.warning("Không đọc được %s: %s", self.models_file, exc)
            return
        self._models, self._defaults, self._file_errors = parse_models(raw, set(self.providers))
        for e in self._file_errors:
            log.warning(e)

    def _load_config(self) -> None:
        assert self.config is not None
        try:
            selected, raw_custom = self.config.load()
            hidden = set(getattr(self.config, "load_hidden", lambda: set())())
            raw_providers = list(getattr(self.config, "load_providers", lambda: [])())
            disabled = set(getattr(self.config, "load_disabled", lambda: set())())
        except Exception:  # noqa: BLE001 - database lỗi: vẫn chạy với models.json
            log.warning("Không đọc được cấu hình model của người dùng", exc_info=True)
            selected, raw_custom, hidden, raw_providers, disabled = {}, [], set(), [], set()
        self._sync_custom_providers(raw_providers)
        errors: list[str] = []
        custom: list[ModelInfo] = []
        for i, item in enumerate(raw_custom, start=1):
            info = _parse_model(item, Msg(N_("Model tuỳ chỉnh thứ {index}"), index=i), set(self.providers), errors)
            if info is not None:
                if info.provider in self._custom_provider_ids:
                    # Nhà cung cấp tuỳ chỉnh: không có mức suy luận (không gửi tham số suy luận).
                    info = dataclasses.replace(info, supports_reasoning=False, reasoning_levels=(),
                                               default_reasoning=None, reasoning_map={})
                custom.append(dataclasses.replace(info, custom=True, unchecked=bool(item.get("unchecked"))))
        # Bản cũ / bản giả trong test có thể đưa một chuỗi thay vì danh sách.
        self._selected = {k: ([v] if isinstance(v, str) else [x for x in v if isinstance(x, str)])
                          for k, v in dict(selected).items()}
        self._custom, self._custom_errors = custom, errors
        self._hidden = hidden
        self._disabled = disabled

    def _sync_custom_providers(self, items: list[dict[str, Any]]) -> None:
        """Tạo / cập nhật / gỡ provider của nhà cung cấp tuỳ chỉnh theo cấu hình đã lưu.

        Đổi cả dict một lần (không sửa tại chỗ) để request khác đang duyệt providers không lỗi."""
        from .custom import build_custom_provider, is_custom_id, key_env_for

        wanted = {str(p["id"]): p for p in items if is_custom_id(str(p.get("id", "")))}
        providers = {k: v for k, v in self.providers.items()
                     if k not in self._custom_provider_ids or k in wanted}
        for pid, item in wanted.items():
            current = providers.get(pid)
            same = (current is not None and getattr(current, "kind", None) == item.get("kind")
                    and getattr(current, "base_url", None) == _normalized(item))
            if same:
                current.label = str(item.get("label") or current.label)  # type: ignore[union-attr]
                current.api_key = os.environ.get(key_env_for(pid), "").strip()  # type: ignore[union-attr]
            else:
                providers[pid] = build_custom_provider(item, settings.ai_timeout)
        self.providers = providers
        self._custom_provider_ids = set(wanted)

    def is_custom_provider(self, provider_id: str) -> bool:
        self._reload_if_changed()
        return provider_id in self._custom_provider_ids

    # ---- truy vấn -----------------------------------------------------------------

    def all_models(self, include_hidden: bool = False) -> list[ModelInfo]:
        """Model trong models.json (trừ model người dùng đã xoá) + model tuỳ chỉnh."""
        self._reload_if_changed()
        ids = {m.id for m in self._models}
        base = [m for m in self._localized() if include_hidden or m.id not in self._hidden]
        return base + [m for m in self._custom if m.id not in ids and m.provider in self.providers]

    def _localized(self) -> list[ModelInfo]:
        """Model của models.json với tên / ghi chú giá theo ngôn ngữ của request (dịch một lần mỗi ngôn ngữ)."""
        models, lang = self._models, i18n.current()
        if lang == i18n.DEFAULT:
            return models
        hit = self._translated.get(lang)
        if hit is None or hit[0] is not models:
            hit = (models, [dataclasses.replace(m, label=tr(m.label),
                                                price_note=tr(m.price_note) if m.price_note else None)
                            for m in models])
            self._translated[lang] = hit
        return hit[1]

    def hidden_count(self, provider_id: str) -> int:
        """Số model có sẵn của hãng đã bị người dùng xoá (để hiện nút "Khôi phục")."""
        self._reload_if_changed()
        return sum(1 for m in self._models if m.provider == provider_id and m.id in self._hidden)

    def provider_models(self, provider_id: str) -> list[ModelInfo]:
        return [m for m in self.all_models() if m.provider == provider_id]

    def is_enabled(self, provider_id: str) -> bool:
        """False = người dùng đã gạt tắt tạm nhà cung cấp này (key vẫn còn)."""
        self._reload_if_changed()
        return provider_id not in self._disabled

    def is_available(self, info: ModelInfo) -> bool:
        provider = self.providers.get(info.provider)
        return provider is not None and provider.available and info.provider not in self._disabled

    def available_models(self) -> list[ModelInfo]:
        return [m for m in self.all_models() if self.is_available(m)]

    def selected_model_id(self, provider_id: str) -> str | None:
        """Model đầu tiên người dùng đã tick cho hãng (None = chưa chọn: dùng model đầu tiên của danh mục)."""
        self._reload_if_changed()
        ids = self._selected.get(provider_id)
        return ids[0] if ids else None

    def picked(self, provider_id: str, models: list[ModelInfo] | None = None) -> list[ModelInfo]:
        """Các model đã tick của hãng, theo thứ tự danh mục. Chưa tick gì (hoặc model đã tick bị xoá) thì là
        model đầu tiên của danh mục."""
        self._reload_if_changed()
        group = [m for m in (models if models is not None else self.all_models()) if m.provider == provider_id]
        chosen = set(self._selected.get(provider_id, []))
        return [m for m in group if m.id in chosen] or group[:1]

    def representative(self, provider_id: str, models: list[ModelInfo] | None = None) -> ModelInfo | None:
        """Model đại diện của hãng = model đầu tiên trong các model đã tick."""
        picked = self.picked(provider_id, models)
        return picked[0] if picked else None

    def picker_models(self) -> list[ModelInfo]:
        """Model hiện trong bộ chọn của notebook: các model người dùng đã tick của mỗi hãng có key."""
        available = self.available_models()
        if self.config is None:
            return available
        out: list[ModelInfo] = []
        done: set[str] = set()
        for m in available:
            if m.provider not in done:
                done.add(m.provider)
                out.extend(self.picked(m.provider, available))
        return out

    def _find(self, key: str | None, models: list[ModelInfo]) -> ModelInfo | None:
        if not key:
            return None
        for m in models:
            if m.id == key:
                return m
        same_name = [m for m in models if m.model == key]
        return same_name[0] if len(same_name) == 1 else None

    def default_model(self) -> ModelInfo | None:
        picker = self.picker_models()
        return self._find(self._defaults.get("chat"), picker) or (picker[0] if picker else None)

    def studio_default_model(self) -> ModelInfo | None:
        """Model gợi ý cho Studio: studio_default, hoặc model "cheap" đầu tiên, hoặc mặc định."""
        picker = self.picker_models()
        return (
            self._find(self._defaults.get("studio"), picker)
            or next((m for m in picker if m.cheap), None)
            or self.default_model()
        )

    def provider(self, provider_id: str) -> LLMProvider:
        if provider_id not in self.providers:
            self._reload_if_changed()  # nhà cung cấp tuỳ chỉnh vừa được thêm
        return self.providers[provider_id]

    async def set_key(self, provider_id: str, key: str | None) -> None:
        """Đổi API key lúc đang chạy (trang Cài đặt) - không cần khởi động lại."""
        provider = self.providers[provider_id]
        await provider.aclose()  # đóng kết nối đang dùng key cũ
        provider.api_key = (key or "").strip()

    def vision_models(self) -> list[ModelInfo]:
        """Model dùng được để OCR (đọc PDF scan / ảnh): có "vision": true và hãng nhận tệp."""
        out = []
        for m in self.available_models():
            p = self.providers[m.provider]
            if m.vision and p.attachment_types:
                out.append(m)
        return out

    def ocr_model(self) -> ModelInfo | None:
        """Model cho OCR: "ocr_default" trong models.json, hoặc model vision rẻ nhất."""
        models = self.vision_models()
        chosen = self._find(self._defaults.get("ocr"), models)
        if chosen:
            return chosen
        # Ưu tiên model nhận PDF trực tiếp (không phải đổi trang sang ảnh), rồi model rẻ.
        def rank(m: ModelInfo):
            pdf = "application/pdf" in self.providers[m.provider].attachment_types
            return (not pdf, not m.cheap, m.price.input if m.price else 99)
        return min(models, key=rank) if models else None

    async def aclose(self) -> None:
        for p in self.providers.values():
            try:
                await p.aclose()
            except Exception:  # noqa: BLE001
                log.debug("Không đóng được provider %s", p.id, exc_info=True)

    def resolve(self, model_id: str | None) -> tuple[ModelInfo, LLMProvider]:
        """Model được chọn (hoặc mặc định) + provider. Lỗi -> ModelError (tiếng Việt)."""
        if not model_id:
            info = self.default_model()
            if info is None:
                raise ModelError(
                    "no_models",
                    tr("Chưa có model nào dùng được. Hãy thêm ít nhất một API key trong {place}.",
                       place=tr(SETTINGS_HINT)),
                )
            return info, self.providers[info.provider]
        # Model đã bị ẩn trong Cài đặt vẫn dùng được nếu gọi thẳng (tin nhắn cũ, notebook đã lưu).
        info = self._find(model_id, self.all_models(include_hidden=True))
        if info is None:
            raise ModelError(
                "unknown_model",
                tr('Không tìm thấy model "{model}". Hãy chọn model khác.', model=model_id),
            )
        provider = self.providers[info.provider]
        if not provider.available:
            code = "missing_endpoint" if provider.api_key else "missing_key"
            raise ModelError(code, friendly_message(code, provider=provider.label, key_env=provider.key_env))
        if info.provider in self._disabled:
            raise ModelError(
                "provider_disabled",
                tr("{provider} đang tạm tắt. Hãy bật lại trong {place} hoặc chọn model khác.",
                   provider=provider.label, place=tr(SETTINGS_HINT)),
            )
        return info, provider

    def resolve_or_default(self, model_id: str | None) -> tuple[ModelInfo, LLMProvider]:
        """Như resolve, nhưng model đã lưu không còn dùng được thì lặng lẽ về mặc định."""
        try:
            return self.resolve(model_id)
        except ModelError:
            if model_id:
                return self.resolve(None)
            raise


def _normalized(item: dict[str, Any]) -> str:
    from .custom import normalize_base_url

    return normalize_base_url(str(item.get("base_url") or ""), str(item.get("kind") or "openai"))


_registry: ModelRegistry | None = None
_registry_lock = threading.Lock()


def get_registry() -> ModelRegistry:
    """Dependency FastAPI. Tạo một lần (key đọc lúc khởi động, đổi được qua trang Cài đặt)."""
    global _registry
    with _registry_lock:
        if _registry is None:
            from ..services.ai_config import DbConfigStore

            _registry = ModelRegistry(build_providers(), settings.models_file, DbConfigStore())
        return _registry
