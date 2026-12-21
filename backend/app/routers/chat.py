"""API chat (SSE), lịch sử tin nhắn, danh sách model, cài đặt AI theo notebook."""

from __future__ import annotations

import json
import re
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse

from ..chat import context as context_estimator
from ..chat.citation_check import refresh_citations
from ..chat.prompts import SYSTEM_PROMPT
from ..chat.ask import AskRequest, run_ask
from ..chat.service import ChatRequest, run_chat
from ..chat.sessions import create_session, latest_session_id, resolve_session, session_belongs
from ..chat.language import language_block, language_reminder
from ..chat.styles import style_block, style_reminder
from ..config import settings
from ..db import connect, get_db
from ..i18n import tr
from ..services import budget
from ..services.langdetect import ANSWER_LANGS
from ..providers.base import _Abort
from ..providers.model_info import ModelInfo
from ..providers.registry import ModelError, ModelRegistry, get_registry
from ..retrieval import rerank as rerank_mod
from ..retrieval.catalog import PROVIDERS as EMBED_PROVIDERS
from ..schemas import (
    AISettings,
    AISettingsUpdate,
    AskRequestBody,
    BudgetUpdate,
    ChatConfig,
    ChatRequestBody,
    ChatSessionCreate,
    ChatSessionOut,
    ChatSessionUpdate,
    ContextEstimate,
    ContextEstimateRequest,
    MessageOut,
    ModelOut,
    ModelsResponse,
    ProviderOut,
    RemoteModel,
    RemoteModelsResponse,
)

router = APIRouter(tags=["chat"])

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",  # tắt buffer nếu chạy sau nginx
}


def _ensure_notebook(db: sqlite3.Connection, notebook_id: str) -> sqlite3.Row:
    row = db.execute(
        "SELECT id, chat_model, chat_reasoning, studio_model, studio_reasoning,"
        " chat_style, chat_length, chat_custom_prompt, answer_lang FROM notebooks WHERE id = ?",
        (notebook_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy notebook"))
    return row


def model_out(m: ModelInfo, registry: ModelRegistry) -> ModelOut:
    provider = registry.provider(m.provider)
    return ModelOut(
        id=m.id,
        provider=m.provider,
        provider_label=provider.label,
        model=m.model,
        label=tr(m.label),
        context_window=m.context_window,
        max_output_tokens=m.max_output_tokens,
        supports_reasoning=m.supports_reasoning,
        reasoning_levels=list(m.reasoning_levels),
        default_reasoning=m.default_reasoning,
        streaming=m.streaming,
        price_note=tr(m.price_note) if m.price_note else None,
        price=m.price.as_dict() if m.price else None,
        cheap=m.cheap,
        vision=m.vision,
        exact_count=provider.can_count_tokens,
        custom=m.custom,
        unchecked=m.unchecked,
        provider_kind=getattr(provider, "kind", None) if getattr(provider, "custom", False) else None,
    )


# ------------------------------------------------------------------ model


@router.get("/models", response_model=ModelsResponse)
def list_models(registry: ModelRegistry = Depends(get_registry)):
    """Model cho bộ chọn của notebook: mỗi nhà cung cấp đã có key đúng một model đại diện
    (chọn trong trang Cài đặt). KHÔNG bao giờ trả về key."""
    default = registry.default_model()
    studio = registry.studio_default_model()
    return ModelsResponse(
        default_model=default.id if default else None,
        studio_default_model=studio.id if studio else None,
        models=[model_out(m, registry) for m in registry.picker_models()],
        providers=[
            ProviderOut(id=p.id, label=p.label, available=p.available, key_env=p.key_env)
            for p in registry.providers.values()
        ],
        errors=registry.errors,
    )


@router.get("/models/remote/{provider_id}", response_model=RemoteModelsResponse)
async def list_remote_models(provider_id: str, registry: ModelRegistry = Depends(get_registry)):
    """Nút "Làm mới": hỏi API của hãng xem có model nào (để gợi ý thêm vào models.json)."""
    provider = registry.providers.get(provider_id)
    if provider is None:
        raise HTTPException(404, tr("Không có nhà cung cấp này"))
    if not provider.available:
        return RemoteModelsResponse(
            provider=provider_id, ok=False, models=[],
            error=tr("Chưa có API key của {provider} (Cài đặt → AI & API key).", provider=provider.label),
        )
    try:
        items = await provider.list_remote_models()
    except _Abort as exc:
        return RemoteModelsResponse(provider=provider_id, ok=False, models=[], error=exc.err.message)
    except Exception:  # noqa: BLE001 - lỗi mạng v.v.: báo gọn, không lộ chi tiết
        return RemoteModelsResponse(
            provider=provider_id, ok=False, models=[],
            error=tr("Không lấy được danh sách model từ {provider}. Hãy thử lại sau.", provider=provider.label),
        )
    known = {m.model for m in registry.all_models() if m.provider == provider_id}
    return RemoteModelsResponse(
        provider=provider_id,
        ok=True,
        models=[
            RemoteModel(
                model=str(i["model"]),
                label=str(i.get("label") or i["model"]),
                context_window=i.get("context_window"),
                max_output_tokens=i.get("max_output_tokens"),
                supports_reasoning=i.get("supports_reasoning"),
                in_registry=i["model"] in known,
            )
            for i in items if i.get("model")
        ],
    )


# ------------------------------------------------------------------ cài đặt AI của notebook


@router.get("/notebooks/{notebook_id}/ai-settings", response_model=AISettings)
def get_ai_settings(notebook_id: str, db: sqlite3.Connection = Depends(get_db)):
    row = _ensure_notebook(db, notebook_id)
    return AISettings(**{k: row[k] for k in AISettings.model_fields})


@router.patch("/notebooks/{notebook_id}/ai-settings", response_model=AISettings)
def update_ai_settings(
    notebook_id: str,
    body: AISettingsUpdate,
    db: sqlite3.Connection = Depends(get_db),
    registry: ModelRegistry = Depends(get_registry),
):
    """Lưu model / mức suy luận mặc định của notebook (null = về mặc định chung)."""
    _ensure_notebook(db, notebook_id)
    changes = body.model_dump(exclude_unset=True)
    for key in ("chat_model", "studio_model"):
        value = changes.get(key)
        if value:
            try:
                registry.resolve(value)
            except ModelError as exc:
                raise HTTPException(422, exc.message) from exc
    if changes:
        cols = ", ".join(f"{k} = ?" for k in changes)  # chỉ các trường của AISettingsUpdate
        with db:
            db.execute(f"UPDATE notebooks SET {cols} WHERE id = ?", (*changes.values(), notebook_id))
    return get_ai_settings(notebook_id, db)


# ------------------------------------------------------------------ chat


def _pick_model(registry: ModelRegistry, requested: str | None, saved: str | None):
    """Model của tin nhắn: được chọn > đã lưu cho notebook (nếu còn dùng được) > mặc định."""
    try:
        if requested:
            return registry.resolve(requested)
        return registry.resolve_or_default(saved)
    except ModelError as exc:
        code = 404 if exc.code == "unknown_model" else 409
        raise HTTPException(code, exc.message) from exc


@router.post("/notebooks/{notebook_id}/context-estimate", response_model=ContextEstimate)
async def context_estimate(
    notebook_id: str,
    body: ContextEstimateRequest,
    registry: ModelRegistry = Depends(get_registry),
):
    """Ước lượng token sẽ gửi đi; cảnh báo nếu gần/vượt context window của model.

    exact=true (hoặc lượng gửi đi >= EXACT_COUNT_MIN_TOKENS): đếm chính xác bằng API đếm token
    miễn phí của hãng (Anthropic, OpenAI, Gemini). Hãng không có API này hoặc lỗi: giữ ước lượng.
    """
    conn = connect()
    try:
        nb = _ensure_notebook(conn, notebook_id)
        info, provider = _pick_model(registry, body.model, nb["chat_model"])
        extra = _style_extra(nb)
        session_id = resolve_session(conn, notebook_id, body.session_id)
        result = context_estimator.estimate(
            conn, notebook_id, info, body.question, body.retrieval_mode, registry.picker_models(), extra,
            nb["chat_length"] or "default", session_id=session_id)
        want_exact = body.exact or (
            settings.exact_count_min_tokens > 0
            and result["estimated_input_tokens"] >= settings.exact_count_min_tokens
        )
        if want_exact and provider.can_count_tokens and result["mode"] != "none":
            await context_estimator.refine_with_exact_count(
                conn, notebook_id, info, provider, body.question, body.retrieval_mode, result,
                registry.picker_models(), nb["chat_reasoning"], SYSTEM_PROMPT + extra, session_id=session_id)
        result["budget"] = budget.status(conn).as_dict(info.provider)
        return ContextEstimate(**result)
    finally:
        conn.close()


# "gemini:gemini-embedding-2:768" (model nhúng vector); có thể kèm phiên bản mã hoá cũ ":r1"
_EMBED_ID = re.compile(r"^[^:]+:(.+?):\d+(?::[a-z]\w*)?$")


def _describe_usage_models(rows: list[dict], registry: ModelRegistry) -> None:
    """Thêm tên dễ đọc cho bảng "Theo model": label, provider_label, provider_kind (để hiện logo)."""
    from ..studio.audio import TTS_MODELS

    models = {m.id: m for m in registry.all_models(include_hidden=True)}
    for r in rows:
        mid, pid = r.get("model_id") or "", r.get("provider") or ""
        if not pid and ":" in mid:
            pid = mid.split(":", 1)[0]
        provider = registry.providers.get(pid)
        info = models.get(mid)
        embed = _EMBED_ID.match(mid)
        ranker = rerank_mod.find(mid) if info is None else None   # "voyage:rerank-3" (xếp hạng lại)
        tts = TTS_MODELS.get(mid.split(":", 1)[1]) if info is None and ":" in mid else None  # Tóm tắt âm thanh
        if info is not None:
            label = tr(info.label)
        elif tts is not None:
            label = tr(tts.label)
        elif ranker is not None:
            label = tr(ranker.label)
        elif embed:
            label = embed.group(1)
        else:
            label = mid.split(":", 1)[1] if ":" in mid else (mid or tr("Không rõ"))
        if provider is not None:
            plabel = provider.label
        elif pid.startswith("custom-"):
            plabel = tr("Nhà cung cấp tuỳ chỉnh (đã xoá)")
        elif (embed or ranker) and pid in EMBED_PROVIDERS:  # hãng chỉ dùng để đọc hiểu (Voyage AI, Cohere, Jina AI)
            plabel = EMBED_PROVIDERS[pid].label
        else:
            plabel = pid or tr("Không rõ")
        r["provider"] = pid or None
        r["label"] = label
        r["provider_label"] = (tr("{provider} · xếp hạng lại", provider=plabel) if ranker else
                               tr("{provider} · tìm theo ý nghĩa", provider=plabel) if embed else plabel)
        r["provider_kind"] = getattr(provider, "kind", None) if getattr(provider, "custom", False) else None
        # Model đã ngừng (không còn trong danh mục) hoặc của nhà cung cấp tuỳ chỉnh đã xoá: gộp ở dưới.
        r["unknown"] = info is None and ranker is None and tts is None and not embed
    _merge_unknown(rows)


def _merge_unknown(rows: list[dict]) -> None:
    """Gộp mọi model không còn trong danh mục thành MỘT dòng "Không rõ/Đã xóa", luôn ở cuối."""
    gone = [r for r in rows if r.get("unknown")]
    if not gone:
        return
    keep = [r for r in rows if not r.get("unknown")]

    def total(key: str) -> int | float | None:
        vals = [r.get(key) for r in gone if r.get(key) is not None]
        return sum(vals) if vals else None

    merged = {"model_id": None, "provider": None, "label": tr("Không rõ/Đã xóa"),
              "provider_label": tr("{n} model đã ngừng hoặc đã xoá", n=len(gone)) if len(gone) > 1 else
              tr("Model đã ngừng hoặc đã xoá"), "provider_kind": None, "unknown": True,
              "calls": sum(r.get("calls") or 0 for r in gone)}
    for key in ("input_tokens", "output_tokens", "cached_tokens", "cost_usd", "credits", "unpriced_calls"):
        merged[key] = total(key)
    rows[:] = keep + [merged]

@router.get("/usage")
def usage_summary(days: int = 30, hours: int | None = None, db: sqlite3.Connection = Depends(get_db),
                  registry: ModelRegistry = Depends(get_registry)):
    """Thống kê chi phí ước tính (theo ngày, model, notebook) + trạng thái ngân sách.

    hours=24: 24 giờ gần nhất, biểu đồ chia theo từng giờ."""
    if hours is not None:
        data = budget.summary(db, 1, max(1, min(hours, 168)))
    else:
        data = budget.summary(db, max(1, min(days, 366)))
    _describe_usage_models(data["by_model"], registry)
    return data


@router.get("/budget")
def budget_status(db: sqlite3.Connection = Depends(get_db)):
    return budget.status(db).as_dict()


@router.put("/budget")
def update_budget(body: BudgetUpdate, db: sqlite3.Connection = Depends(get_db)):
    """Đặt hạn mức chi tiêu trên web (Cài đặt → Chi phí & sao lưu). null = không giới hạn."""
    budget.save_config(body.daily_limit, body.monthly_limit, body.action,
                       body.token_daily_limit, body.token_monthly_limit)
    return budget.status(db).as_dict()


def _check_budget(db: sqlite3.Connection, provider_id: str) -> None:
    """Hãng chính chủ: hạn mức USD. Custom Provider: hạn mức token."""
    st = budget.status(db)
    if st.blocked_for(provider_id):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, st.message_for(provider_id))


@router.post(
    "/notebooks/{notebook_id}/chat",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Luồng SSE"}},  # i18n-ignore (OpenAPI)
)
def chat(
    notebook_id: str,
    body: ChatRequestBody,
    db: sqlite3.Connection = Depends(get_db),
    registry: ModelRegistry = Depends(get_registry),
):
    """Hỏi đáp dựa trên nguồn. Trả về luồng SSE: start, thinking*, token*, citations,
    usage, done (hoặc error). Lỗi trước khi bắt đầu (notebook/model) trả HTTP 4xx."""
    nb = _ensure_notebook(db, notebook_id)
    info, provider = _pick_model(registry, body.model, nb["chat_model"])
    _check_budget(db, info.provider)
    requested_level = body.reasoning_level
    if requested_level is None and not body.model:
        requested_level = nb["chat_reasoning"]

    question = body.question
    session_id = _chat_session(db, notebook_id, body.session_id)
    if body.retry_of:
        row = db.execute(
            "SELECT content, session_id FROM messages WHERE id = ? AND notebook_id = ? AND role = 'user'",
            (body.retry_of, notebook_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, tr("Không tìm thấy câu hỏi cần thử lại"))
        question = row["content"]
        session_id = row["session_id"] or session_id

    estimate = context_estimator.estimate(
        db, notebook_id, info, question, body.retrieval_mode, registry.picker_models(), _style_extra(nb),
        nb["chat_length"] or "default", session_id=session_id)
    req = ChatRequest(
        notebook_id=notebook_id,
        question=question,
        model=info,
        provider=provider,
        reasoning_level=info.pick_reasoning(requested_level),
        history_turns=settings.chat_history_turns,
        retrieval_mode=body.retrieval_mode,
        retry_of=body.retry_of,
        alternatives=registry.picker_models(),
        context=estimate,
        style=nb["chat_style"] or "default",
        length=nb["chat_length"] or "default",
        custom_prompt=nb["chat_custom_prompt"],
        answer_lang=_answer_lang(nb),
        translator=_translator(registry, info, provider),
        session_id=session_id,
    )
    return StreamingResponse(run_chat(req), media_type="text/event-stream", headers=SSE_HEADERS)


@router.post(
    "/ask",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "SSE"}},  # i18n-ignore (OpenAPI)
)
def ask_everywhere(
    body: AskRequestBody,
    db: sqlite3.Connection = Depends(get_db),
    registry: ModelRegistry = Depends(get_registry),
):
    info, provider = _pick_model(registry, body.model, None)
    _check_budget(db, info.provider)
    planner, planner_provider = _translator(registry, info, provider)
    req = AskRequest(
        question=body.question,
        model=info,
        provider=provider,
        reasoning_level=info.pick_reasoning(body.reasoning_level),
        planner=planner,
        planner_provider=planner_provider,
        alternatives=registry.picker_models(),
    )
    return StreamingResponse(run_ask(req), media_type="text/event-stream", headers=SSE_HEADERS)


def _chat_session(db: sqlite3.Connection, notebook_id: str, requested: str | None) -> str:
    if requested:
        if not session_belongs(db, notebook_id, requested):
            raise HTTPException(404, tr("Không tìm thấy cuộc trò chuyện này"))
        return requested
    return latest_session_id(db, notebook_id) or create_session(db, notebook_id)


def _translator(registry: ModelRegistry, info: ModelInfo, provider):
    """Model dịch câu hỏi khi khác ngôn ngữ tài liệu (chat/translate.py): model rẻ nhất CÙNG HÃNG với model đang
    chat (câu hỏi không bị gửi sang hãng khác), không có thì chính model đang chat."""
    from ..services.quick_ai import pick_low_cost_model

    try:
        cheap = pick_low_cost_model(registry, provider=info.provider)
        if cheap is not None and cheap.id != info.id:
            return cheap, registry.provider(cheap.provider)
    except Exception:  # noqa: BLE001 - không chọn được thì dùng chính model đang chat
        pass
    return info, provider


# ------------------------------------------------------------------ cấu hình cuộc trò chuyện


def _answer_lang(nb: sqlite3.Row) -> str:
    value = nb["answer_lang"] if "answer_lang" in nb.keys() else None
    return value if value in ANSWER_LANGS else "auto"


def _style_extra(nb: sqlite3.Row) -> str:
    """Phần chỉ dẫn phong cách / độ dài / ngôn ngữ thêm vào prompt của notebook này (cuối system prompt + lời nhắc
    trước câu hỏi) - để ước lượng token cho đúng."""
    lang = _answer_lang(nb)
    custom = nb["chat_style"] == "custom" and bool((nb["chat_custom_prompt"] or "").strip())
    return (style_block(nb["chat_style"], nb["chat_length"], nb["chat_custom_prompt"], lang) + language_block(lang)
            + style_reminder(nb["chat_style"], nb["chat_length"], nb["chat_custom_prompt"])
            + language_reminder(lang, None, custom_style=custom))


def _chat_config(row: sqlite3.Row) -> ChatConfig:
    return ChatConfig(
        style=row["chat_style"] or "default",
        length=row["chat_length"] or "default",
        custom_prompt=row["chat_custom_prompt"] or "",
    )


@router.get("/notebooks/{notebook_id}/chat-config", response_model=ChatConfig)
def get_chat_config(notebook_id: str, db: sqlite3.Connection = Depends(get_db)):
    """Phong cách / độ dài câu trả lời / chỉ dẫn riêng của notebook (nút "Tuỳ chỉnh")."""
    return _chat_config(_ensure_notebook(db, notebook_id))


@router.put("/notebooks/{notebook_id}/chat-config", response_model=ChatConfig)
def update_chat_config(notebook_id: str, body: ChatConfig, db: sqlite3.Connection = Depends(get_db)):
    _ensure_notebook(db, notebook_id)
    custom = body.custom_prompt.strip()
    if body.style == "custom" and not custom:
        raise HTTPException(422, tr("Hãy viết chỉ dẫn cho chế độ Tuỳ chỉnh (hoặc chọn Mặc định)."))
    with db:
        db.execute(
            "UPDATE notebooks SET chat_style = ?, chat_length = ?, chat_custom_prompt = ? WHERE id = ?",
            # Giữ lại chỉ dẫn riêng kể cả khi chuyển sang phong cách khác (bật lại không phải viết lại).
            (body.style, body.length, custom or None, notebook_id),
        )
    return _chat_config(_ensure_notebook(db, notebook_id))


@router.get("/chat-styles/learning")
def learning_style_guide():
    """Nội dung file hướng dẫn của chế độ Hướng dẫn học tập (để xem trên giao diện)."""
    from ..chat.styles import learning_guide

    return {"markdown": learning_guide()}


@router.get("/notebooks/{notebook_id}/chat-sessions", response_model=list[ChatSessionOut])
def list_chat_sessions(notebook_id: str, db: sqlite3.Connection = Depends(get_db)):
    _ensure_notebook(db, notebook_id)
    rows = db.execute(
        "SELECT s.id, s.notebook_id, s.title, s.created_at, s.updated_at,"
        " (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS message_count"
        " FROM chat_sessions s WHERE s.notebook_id = ? ORDER BY s.updated_at DESC, s.rowid DESC",
        (notebook_id,),
    ).fetchall()
    return [ChatSessionOut(**dict(r)) for r in rows]


def _session_out(db: sqlite3.Connection, session_id: str) -> ChatSessionOut:
    row = db.execute(
        "SELECT s.id, s.notebook_id, s.title, s.created_at, s.updated_at,"
        " (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS message_count"
        " FROM chat_sessions s WHERE s.id = ?",
        (session_id,),
    ).fetchone()
    return ChatSessionOut(**dict(row))


def _ensure_session(db: sqlite3.Connection, notebook_id: str, session_id: str) -> None:
    _ensure_notebook(db, notebook_id)
    if not session_belongs(db, notebook_id, session_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy cuộc trò chuyện này"))


@router.post("/notebooks/{notebook_id}/chat-sessions", response_model=ChatSessionOut, status_code=201)
def create_chat_session(notebook_id: str, body: ChatSessionCreate | None = None,
                        db: sqlite3.Connection = Depends(get_db)):
    _ensure_notebook(db, notebook_id)
    return _session_out(db, create_session(db, notebook_id, body.title if body else None))


@router.patch("/notebooks/{notebook_id}/chat-sessions/{session_id}", response_model=ChatSessionOut)
def rename_chat_session(notebook_id: str, session_id: str, body: ChatSessionUpdate,
                        db: sqlite3.Connection = Depends(get_db)):
    _ensure_session(db, notebook_id, session_id)
    with db:
        db.execute("UPDATE chat_sessions SET title = ? WHERE id = ?", (body.title, session_id))
    return _session_out(db, session_id)


@router.delete("/notebooks/{notebook_id}/chat-sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat_session(notebook_id: str, session_id: str, db: sqlite3.Connection = Depends(get_db)):
    _ensure_session(db, notebook_id, session_id)
    with db:
        db.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        db.execute("DELETE FROM chat_sessions WHERE id = ?", (session_id,))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/notebooks/{notebook_id}/messages", response_model=list[MessageOut])
def list_messages(
    notebook_id: str,
    session_id: str | None = None,
    db: sqlite3.Connection = Depends(get_db),
    registry: ModelRegistry = Depends(get_registry),
):
    _ensure_notebook(db, notebook_id)
    sid = resolve_session(db, notebook_id, session_id)
    if sid is None:
        if session_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy cuộc trò chuyện này"))
        return []
    labels = {m.id: tr(m.label) for m in registry.all_models()}
    rows = db.execute(
        "SELECT m.id, m.notebook_id, m.session_id, m.role, m.content, m.citations, m.model_id, m.reasoning,"
        " m.thinking, m.suggestions, m.reply_to, m.status, m.usage, m.created_at,"
        " (SELECT n.id FROM notes n WHERE n.message_id = m.id LIMIT 1) AS note_id"
        " FROM messages m WHERE m.notebook_id = ? AND m.session_id = ? ORDER BY m.created_at, m.rowid",
        (notebook_id, sid),
    ).fetchall()
    return [_message_out(r, labels, db) for r in rows]


@router.delete("/notebooks/{notebook_id}/messages", status_code=status.HTTP_204_NO_CONTENT)
def clear_messages(notebook_id: str, session_id: str | None = None, db: sqlite3.Connection = Depends(get_db)):
    _ensure_notebook(db, notebook_id)
    with db:
        if session_id:
            if not session_belongs(db, notebook_id, session_id):
                raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy cuộc trò chuyện này"))
            db.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        else:
            db.execute("DELETE FROM messages WHERE notebook_id = ?", (notebook_id,))
            db.execute("DELETE FROM chat_sessions WHERE notebook_id = ?", (notebook_id,))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _message_out(row: sqlite3.Row, labels: dict[str, str], db: sqlite3.Connection) -> MessageOut:
    model_id = row["model_id"]
    return MessageOut(
        id=row["id"],
        notebook_id=row["notebook_id"],
        role=row["role"],
        content=row["content"],
        citations=refresh_citations(db, _json(row["citations"])),
        model_id=model_id,
        model_label=labels.get(model_id or "", model_id.split(":", 1)[-1] if model_id else None),
        reasoning_level=row["reasoning"],
        thinking=row["thinking"],
        suggestions=_json(row["suggestions"]),
        note_id=row["note_id"],
        reply_to=row["reply_to"],
        session_id=row["session_id"],
        status=row["status"],
        usage=_json(row["usage"]),
        created_at=row["created_at"],
    )


def _json(value: str | None):
    if not value:
        return None
    try:
        return json.loads(value)
    except ValueError:
        return None
