"""API Studio: danh sách tác vụ và chạy một tác vụ (SSE)."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from ..db import get_db
from ..providers.registry import ModelError, ModelRegistry, get_registry
from ..services import budget
from ..providers.model_info import LEVELS, ModelInfo
from ..studio import audio as audio_mod
from ..studio.prompts import (FLASH_DEFAULT, FLASH_MAX, FLASH_MIN, QUIZ_DEFAULT, QUIZ_MAX, QUIZ_MIN, TASKS,
                              TOPIC_MAX_CHARS, auto_reasoning)
from ..studio.service import StudioRequest, run_studio

router = APIRouter(tags=["studio"])

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


class StudioTaskOut(BaseModel):
    key: str
    title: str
    reasoning: str            # mức suy luận AI tự chọn cho tác vụ (low / medium / high)
    topic_required: bool = False


class StudioRunBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str | None = Field(default=None, max_length=200)
    # Bỏ qua: Studio tự chọn mức suy luận theo tác vụ (giữ trường để bản giao diện cũ không lỗi).
    reasoning_level: str | None = Field(default=None, pattern="^(off|low|medium|high)$")
    # Chủ đề / định hướng (Ôn tập & Câu hỏi, Bài kiểm tra, Sơ đồ tư duy). Không bắt buộc, trừ Sơ đồ tư duy.
    topic: str | None = Field(default=None, max_length=TOPIC_MAX_CHARS)
    # Số câu của Bài kiểm tra / số thẻ của Thẻ ghi nhớ (5-50).
    count: int | None = Field(default=None, ge=min(QUIZ_MIN, FLASH_MIN), le=max(QUIZ_MAX, FLASH_MAX))
    # Tóm tắt âm thanh: 2 / 5 / 10 phút, "dialogue" (2 người) | "narration" (1 người đọc), giọng, model đọc.
    minutes: int | None = Field(default=None, ge=1, le=10)
    audio_style: str | None = Field(default=None, pattern="^(dialogue|narration)$")
    voices: dict[str, str] | None = None
    tts_model: str | None = Field(default=None, max_length=80)


def gemini_tts(registry: ModelRegistry):
    """Provider Gemini nếu đọc giọng được (có key, đang bật); None + lý do nếu không."""
    provider = registry.providers.get("gemini")
    if provider is None or not provider.available:
        return None, "Cần API key Google Gemini để đọc thành giọng nói. Thêm key ở Cài đặt → AI & API key."
    if not registry.is_enabled("gemini"):
        return None, "Google Gemini đang tắt tạm. Bật lại ở Cài đặt → AI & API key để đọc thành giọng nói."
    return provider, None


def _clean_voices(raw: dict[str, str] | None) -> dict[str, str]:
    out = {}
    for role in ("Minh", "Lan", "narrator"):
        v = (raw or {}).get(role)
        if v in audio_mod.VOICES:
            out[role] = v
    return out


@router.get("/studio/audio")
def audio_options(registry: ModelRegistry = Depends(get_registry)):
    """Tuỳ chọn cho hộp thoại Tóm tắt âm thanh: có đọc được không, model đọc, giọng, ước tính tiền đọc giọng."""
    provider, reason = gemini_tts(registry)
    return {
        "available": provider is not None,
        "reason": reason,
        "lengths": list(audio_mod.LENGTHS),
        "models": [{"id": m.id, "label": m.label, "hint": m.hint,
                    "estimates": {str(n): audio_mod.estimate(m.id, n) for n in audio_mod.LENGTHS}}
                   for m in audio_mod.TTS_MODELS.values()],
        "default_model": audio_mod.DEFAULT_MODEL,
        "voices": [{"id": k, "label": v} for k, v in audio_mod.VOICES.items()],
        "default_voices": audio_mod.DEFAULT_VOICES,
        "price_note": "Giá đọc giọng của Google tới hết 31/12/2026; từ 1/1/2027 gấp đôi. Gói miễn phí của Gemini: "
                      "không mất tiền.",
    }


@router.get("/studio/tasks", response_model=list[StudioTaskOut])
def list_tasks():
    return [StudioTaskOut(key=t.key, title=t.title, reasoning=auto_reasoning(t), topic_required=t.topic_required)
            for t in TASKS.values()]


def _fit_level(model: ModelInfo, wanted: str) -> str | None:
    """Mức gần nhất model có, nhưng KHÔNG xuống "off" (Tức thì) khi model còn mức khác.
    Model không hỗ trợ suy luận -> None."""
    picked = model.pick_reasoning(wanted)
    if picked == "off":
        higher = [lv for lv in model.reasoning_levels if lv != "off"]
        if higher:
            picked = min(higher, key=lambda lv: abs(LEVELS.index(lv) - LEVELS.index(wanted)))
    return picked


@router.post(
    "/notebooks/{notebook_id}/studio/{task_key}",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Luồng SSE"}},
)
def run_task(
    notebook_id: str,
    task_key: str,
    body: StudioRunBody,
    db: sqlite3.Connection = Depends(get_db),
    registry: ModelRegistry = Depends(get_registry),
):
    """Chạy tác vụ Studio trên các nguồn đang bật; kết quả được lưu thành ghi chú.

    Không gửi model -> dùng model Studio đã lưu của notebook, rồi tới model gợi ý cho Studio (model rẻ).
    Mức suy luận do Studio TỰ CHỌN theo tác vụ (Thấp / Vừa / Cao, không có Tức thì): tóm tắt, dòng thời gian
    Thấp; câu hỏi thường gặp, mục lục, hướng dẫn ôn tập, bài kiểm tra Vừa; bài kiểm tra từ 25 câu và sơ đồ
    tư duy Cao. Nguồn dài: bước đọc từng phần luôn ở mức Thấp, chỉ bước viết kết quả dùng mức của tác vụ.
    """
    nb = db.execute(
        "SELECT studio_model FROM notebooks WHERE id = ?", (notebook_id,)
    ).fetchone()
    if nb is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy notebook")
    task = TASKS.get(task_key)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có tác vụ Studio này")
    topic = " ".join((body.topic or "").split()) or None
    if task.topic_required and not topic:
        raise HTTPException(422, "Hãy mô tả chủ đề để AI biết cần vẽ sơ đồ tư duy về điều gì.")
    try:
        if body.model:
            info, provider = registry.resolve(body.model)
        else:
            saved = nb["studio_model"]
            try:
                info, provider = registry.resolve(saved) if saved else (None, None)
            except ModelError:
                info, provider = None, None
            if info is None:
                default = registry.studio_default_model()
                if default is None:
                    info, provider = registry.resolve(None)  # ném ModelError "no_models"
                else:
                    info, provider = default, registry.provider(default.provider)
    except ModelError as exc:
        raise HTTPException(404 if exc.code == "unknown_model" else 409, exc.message) from exc

    st = budget.status(db)
    if st.blocked_for(info.provider):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, st.message_for(info.provider))

    tts = {}
    if task.key == "audio":
        tts_provider, reason = gemini_tts(registry)
        if tts_provider is None:
            raise HTTPException(409, reason)
        if st.blocked_for("gemini"):
            raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, st.message_for("gemini"))
        tts_model = body.tts_model if body.tts_model in audio_mod.TTS_MODELS else audio_mod.DEFAULT_MODEL
        tts = {"minutes": body.minutes if body.minutes in audio_mod.LENGTHS else 5,
               "audio_style": body.audio_style or "dialogue", "voices": _clean_voices(body.voices),
               "tts_model": tts_model, "tts_key": tts_provider.api_key,
               "tts_base_url": getattr(tts_provider, "base_url", None) or "https://generativelanguage.googleapis.com"}
    if task.key == "quiz":
        count = body.count or QUIZ_DEFAULT
    elif task.key == "flashcards":
        count = body.count or FLASH_DEFAULT
    else:
        count = None
    req = StudioRequest(
        notebook_id=notebook_id,
        task=task,
        model=info,
        provider=provider,
        reasoning_level=_fit_level(info, auto_reasoning(task, count)),
        map_reasoning_level=_fit_level(info, "low"),
        alternatives=registry.picker_models(),
        topic=topic,
        count=count,
        **tts,
    )
    return StreamingResponse(run_studio(req), media_type="text/event-stream", headers=SSE_HEADERS)
