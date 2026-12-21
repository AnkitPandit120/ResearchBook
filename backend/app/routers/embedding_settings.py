"""Cài đặt → Đọc hiểu nguồn: các hãng embedding, model, và key của hãng CHỈ dùng để đọc hiểu.

- Voyage AI, Jina AI: key riêng, nhập ở đây, lưu vào backend/.env (VOYAGE_API_KEY...).
- Gemini, OpenAI, OpenRouter, Cohere: dùng chung key với phần trò chuyện -> nhập ở mục AI & API key.
- KHÔNG BAO GIỜ trả key về trình duyệt (chỉ 4 ký tự cuối).
- Kiểm tra key trước khi lưu: Cohere có API kiểm tra miễn phí; Voyage / Jina không có nên gửi thử một
  chữ "ping" (~1 token, không đáng kể). Key bị hãng từ chối thì không lưu.
- Xếp hạng lại (rerank.py): bật một bộ cho mọi sổ tay; trước khi bật gửi thử một câu rất ngắn để chắc key và
  model dùng được.
"""

from __future__ import annotations

import asyncio

import httpx
from fastapi import APIRouter, Depends, HTTPException

from ..retrieval import onnx_models
from ..retrieval import rerank as rerank_mod
from ..retrieval.catalog import CATALOG, LOCAL, PROVIDERS, EmbedProvider
from ..retrieval.choice import (ChoiceError, base_url, catalog_choices, default_spec, delete_vectors, local_ready, parse,
                                storage)
from ..retrieval.embedding import Embedder, EmbeddingError, clear_errors, embed_in_background
from ..db import connect
from ..i18n import tr
from ..schemas import (
    EmbeddingChoice,
    EmbeddingChoiceOut,
    EmbeddingKeyResult,
    EmbeddingModelOut,
    EmbeddingProviderOut,
    EmbeddingSettingsOut,
    EmbeddingStorageItem,
    KeyUpdate,
    RerankChoice,
    RerankChoiceOut,
    RerankResult,
)
from ..providers.registry import ModelRegistry, get_registry
from ..services import ai_config, keystore

router = APIRouter(prefix="/settings/embedding", tags=["settings"])

VERIFY_TIMEOUT = 20
TRANSPORT: httpx.BaseTransport | None = None   # test thay bằng server giả
# Model rẻ nhất của hãng để gửi thử khi kiểm tra key.
_PROBE_MODELS = {"voyage": "voyage-4-lite", "jina": "jina-embeddings-v5-text-small"}


def _disabled() -> set[str]:
    try:
        from ..services.ai_config import load_disabled

        return load_disabled()
    except Exception:  # noqa: BLE001
        return set()


def _provider_out(p: EmbedProvider, off: set[str]) -> EmbeddingProviderOut:
    key = keystore.current(p.key_env)
    return EmbeddingProviderOut(
        id=p.id,
        label=p.label,
        key_env=p.key_env,
        shared=p.shared,
        has_key=bool(key),
        key_hint=keystore.hint(key),
        from_system=keystore.is_system(p.key_env),
        enabled=p.id not in off,
        key_url=p.key_url,
        note=tr(p.note) if p.note else None,
        models=[EmbeddingModelOut(id=m.spec, model=m.model, label=tr(m.label), dim=m.dim, price_per_m=m.price_per_m,
                                  max_tokens=m.max_tokens, note=tr(m.note) if m.note else None)
                for m in CATALOG if m.provider == p.id],
    )


def _settings_out() -> EmbeddingSettingsOut:
    off = _disabled()
    local = next(m for m in CATALOG if m.provider == LOCAL)
    return EmbeddingSettingsOut(
        local=EmbeddingModelOut(id=LOCAL, model=local.model, label=tr(local.label), dim=local.dim, price_per_m=None,
                                max_tokens=local.max_tokens),
        local_available=local_ready(),
        default=default_spec(off=off),
        new_notebooks=ai_config.load_new_notebook_embedding(),
        choices=[EmbeddingChoiceOut(**c) for c in catalog_choices()],
        providers=[_provider_out(p, off) for p in PROVIDERS.values()],
        rerank=ai_config.load_rerank(),
        rerank_choices=[RerankChoiceOut(**c) for c in rerank_mod.choices()],
    )


def _own_provider(provider_id: str) -> EmbedProvider:
    p = PROVIDERS.get(provider_id)
    if p is None:
        raise HTTPException(404, tr("Không có hãng đọc hiểu này"))
    # Giữ tương thích cho phiên bản cũ đã lưu key Cohere tại màn hình đọc hiểu.
    if p.shared and p.id != "cohere":
        raise HTTPException(409, tr("Key của {provider} dùng chung với phần trò chuyện: hãy nhập ở Cài đặt → "
                                    "AI & API key.", provider=p.label))
    if keystore.is_system(p.key_env):
        raise HTTPException(409, tr("Key của {provider} được đặt sẵn trong cài đặt của Windows nên không sửa "
                                    "ở đây được.", provider=p.label))
    return p


def _verify(p: EmbedProvider, key: str) -> bool | None:
    """True = key hợp lệ, False = hãng từ chối key, None = chưa kiểm tra được (mất mạng, hãng bận...)."""
    base = base_url(p.id)
    with httpx.Client(timeout=VERIFY_TIMEOUT, transport=TRANSPORT) as client:
        if p.id == "cohere":
            try:
                resp = client.post(f"{base}/v1/check-api-key", headers={"Authorization": f"Bearer {key}"})
            except httpx.HTTPError:
                return None
            if resp.status_code in (401, 403):
                return False
            if resp.status_code >= 400:
                return None
            try:
                return bool(resp.json().get("valid"))
            except ValueError:
                return None
        model = _PROBE_MODELS.get(p.id)
        if model is None:
            return None
        info = next(m for m in CATALOG if m.provider == p.id and m.model == model)
        try:
            Embedder(p.id, model, key, base, info.dim).embed(["ping"], query=True, client=client)
        except EmbeddingError as exc:
            return False if exc.status in (401, 403) else None
        return True


@router.get("", response_model=EmbeddingSettingsOut)
def get_embedding_settings():
    return _settings_out()


@router.put("/{provider_id}/key", response_model=EmbeddingKeyResult)
async def set_embedding_key(provider_id: str, body: KeyUpdate, registry: ModelRegistry = Depends(get_registry)):
    p = _own_provider(provider_id)
    try:
        key = keystore.validate(body.key)
    except keystore.KeyError_ as exc:
        raise HTTPException(422, str(exc)) from exc
    verified = False
    if body.verify:
        try:
            ok = await asyncio.wait_for(asyncio.to_thread(_verify, p, key), VERIFY_TIMEOUT + 5)
        except asyncio.TimeoutError:
            ok = None
        if ok is False:
            return EmbeddingKeyResult(ok=False, verified=True,
                                      message=tr("{provider} từ chối key này (key sai, đã bị thu hồi hoặc bị "
                                                 "khoá). Key chưa được lưu.", provider=p.label))
        verified = ok is True
    try:
        keystore.write(p.key_env, key)
    except (keystore.KeyError_, OSError) as exc:
        raise HTTPException(500, tr("Không lưu được key trên máy này. Hãy thử lại.")) from exc
    if p.shared:
        await registry.set_key(p.id, key)
    clear_errors()          # lỗi "key bị từ chối" cũ không còn đúng
    embed_in_background()   # sổ tay đang chọn hãng này đọc tiếp ngay
    if verified:
        message = tr("Đã lưu key của {provider} (đã kiểm tra: key hợp lệ).", provider=p.label)
    elif not body.verify:
        message = tr("Đã lưu key của {provider} (chưa kiểm tra).", provider=p.label)
    else:
        message = tr("Đã lưu key của {provider}, nhưng chưa kiểm tra được với {provider} (mất mạng hoặc hãng đang "
                     "bận). Nếu key sai, phần đọc hiểu sẽ báo lỗi.", provider=p.label)
    return EmbeddingKeyResult(ok=True, verified=verified, message=message, provider=_provider_out(p, _disabled()))


@router.delete("/{provider_id}/key", response_model=EmbeddingKeyResult)
async def delete_embedding_key(provider_id: str, registry: ModelRegistry = Depends(get_registry)):
    p = _own_provider(provider_id)
    try:
        keystore.write(p.key_env, None)
    except (keystore.KeyError_, OSError) as exc:
        raise HTTPException(500, tr("Không lưu được key trên máy này. Hãy thử lại.")) from exc
    if p.shared:
        await registry.set_key(p.id, None)
    clear_errors()
    return EmbeddingKeyResult(ok=True, verified=False,
                              message=tr("Đã xoá key của {provider}. Sổ tay đang dùng {provider} sẽ tạm dùng bộ "
                                         "mặc định; phần đã đọc vẫn được giữ.", provider=p.label),
                              provider=_provider_out(p, _disabled()))


# ------------------------------------------------------------------ bộ cho sổ tay mới


@router.put("/new-notebooks", response_model=EmbeddingSettingsOut)
def set_new_notebook_embedding(body: EmbeddingChoice):
    """Bộ đọc hiểu gán sẵn cho sổ tay tạo SAU NÀY (null = bộ mặc định). Sổ tay đã có không đổi theo."""
    spec = (body.embedding or "").strip() or None
    if spec is not None:
        choice = next((c for c in catalog_choices() if c["id"] == spec), None)
        if choice is None or parse(spec) is None:
            raise HTTPException(422, tr("Không có bộ đọc hiểu này."))
        if not choice["available"]:
            raise HTTPException(422, choice["reason"] or tr("Bộ đọc hiểu này chưa dùng được."))
    ai_config.set_new_notebook_embedding(spec)
    return _settings_out()


# ------------------------------------------------------------------ dữ liệu đọc hiểu đã lưu


@router.get("/storage", response_model=list[EmbeddingStorageItem])
def get_storage():
    conn = connect()
    try:
        return [EmbeddingStorageItem(**x) for x in storage(conn)]
    finally:
        conn.close()


@router.delete("/storage", response_model=list[EmbeddingStorageItem])
def delete_storage(key: str):
    """Xoá dữ liệu đọc hiểu của một bộ không còn dùng (giải phóng chỗ trên máy)."""
    conn = connect()
    try:
        try:
            delete_vectors(conn, key)
        except ChoiceError as exc:
            raise HTTPException(409, str(exc)) from exc
        return [EmbeddingStorageItem(**x) for x in storage(conn)]
    finally:
        conn.close()


# ------------------------------------------------------------------ xếp hạng lại


def _probe_rerank(ranker: rerank_mod.Reranker) -> str | None:
    """None = dùng được; còn lại là lý do (tiếng Việt). Mất mạng / hãng bận -> "" (chưa kiểm tra được)."""
    with httpx.Client(timeout=VERIFY_TIMEOUT, transport=TRANSPORT) as client:
        try:
            ranker.rank("ping", ["ping", "pong"], client=client)
        except EmbeddingError as exc:
            return "" if exc.retryable else exc.message
    return None


@router.put("/rerank", response_model=RerankResult)
async def set_rerank(body: RerankChoice):
    """Bật / tắt xếp hạng lại cho mọi sổ tay. Bật thì gửi thử trước (vài token): key hoặc model không dùng được
    thì không bật."""
    spec = (body.rerank or "").strip() or None
    if spec is None:
        ai_config.set_rerank(None)
        return RerankResult(ok=True, message=tr("Đã tắt xếp hạng lại."), settings=_settings_out())
    ranker, why = rerank_mod.availability(spec)
    if ranker is None:
        return RerankResult(ok=False, message=why or tr("Bộ xếp hạng lại này chưa dùng được."),
                            settings=_settings_out())
    if ranker.provider == onnx_models.ONNX:
        # Bộ chạy trên máy đã cài (chưa cài thì availability đã báo "Chưa cài", không tự tải): không cần key nên không
        # gửi thử - nạp mô hình ~560 MB chỉ để thử thì tốn bộ nhớ, câu hỏi đầu tiên sẽ nạp.
        ai_config.set_rerank(spec)
        return RerankResult(ok=True, message=tr("Đã bật xếp hạng lại bằng {name}.", name=tr(ranker.label)),
                            settings=_settings_out())
    try:
        problem = await asyncio.wait_for(asyncio.to_thread(_probe_rerank, ranker), VERIFY_TIMEOUT + 5)
    except asyncio.TimeoutError:
        problem = ""
    if problem:
        return RerankResult(ok=False, message=tr("Chưa bật được: {error}", error=problem), settings=_settings_out())
    ai_config.set_rerank(spec)
    if problem is None:
        message = tr("Đã bật xếp hạng lại bằng {name}.", name=tr(ranker.label))
    else:
        message = tr("Đã bật xếp hạng lại bằng {name} (chưa kiểm tra được vì mất mạng hoặc hãng đang bận).",
                     name=tr(ranker.label))
    return RerankResult(ok=True, message=message, settings=_settings_out())
