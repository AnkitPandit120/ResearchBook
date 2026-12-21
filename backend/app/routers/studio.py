"""API Studio: danh sách tác vụ và chạy một tác vụ (SSE)."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from ..db import get_db
from ..i18n import N_, tr
from ..providers.registry import ModelError, ModelRegistry, get_registry
from ..services import budget
from ..services.langdetect import detect, notebook_answer_lang, notebook_doc_lang
from ..providers.model_info import LEVELS, ModelInfo
from ..studio import audio as audio_mod
from ..i18n import use as use_lang
from ..studio.prompts import (DEFAULT_LANG, FLASH_DEFAULT, FLASH_MAX, FLASH_MIN, QUIZ_DEFAULT, QUIZ_MAX, QUIZ_MIN,
                              TASKS, TOPIC_MAX_CHARS, auto_reasoning, custom_task, out_lang, slide_count)
from ..studio import deck_design
from ..studio.templates import get_template
from ..studio.service import StudioRequest, run_studio

router = APIRouter(tags=["studio"])

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}

# Tác vụ bắt buộc nhập mô tả / yêu cầu -> thông báo khi bỏ trống (422).
TOPIC_REQUIRED = {
    "mindmap": N_("Hãy mô tả chủ đề để AI biết cần vẽ sơ đồ tư duy về điều gì."),
    "report": N_("Hãy nhập yêu cầu để AI biết cần viết báo cáo về điều gì."),
    "presentation": N_("Hãy nhập yêu cầu để AI biết cần làm bản trình bày về điều gì."),
}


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
    # Chủ đề / định hướng (Ôn tập & Câu hỏi, Bài kiểm tra...). Bắt buộc với Sơ đồ tư duy, Báo cáo, Bản trình bày
    # (với hai tác vụ sau đây là yêu cầu của người dùng).
    topic: str | None = Field(default=None, max_length=TOPIC_MAX_CHARS)
    # Số câu của Bài kiểm tra / số thẻ của Thẻ ghi nhớ (5-50) / số trang chiếu của Bản trình bày (5-20; lớn hơn thì
    # lấy 20).
    count: int | None = Field(default=None, ge=min(QUIZ_MIN, FLASH_MIN), le=max(QUIZ_MAX, FLASH_MAX))
    # Tóm tắt âm thanh: 2 / 5 / 10 phút, "dialogue" (2 người) | "narration" (1 người đọc), giọng, model đọc.
    minutes: int | None = Field(default=None, ge=1, le=10)
    audio_style: str | None = Field(default=None, pattern="^(dialogue|narration)$")
    voices: dict[str, str] | None = None
    tts_model: str | None = Field(default=None, max_length=80)
    template_id: str | None = Field(default=None, max_length=64)
    source_ids: list[Annotated[str, Field(max_length=64)]] | None = Field(default=None, min_length=1, max_length=50)
    # Báo cáo: Ngắn hơn / Mặc định / Dài hơn.
    length: str | None = Field(default=None, pattern="^(short|default|long)$")
    # Bản trình bày: giao diện có sẵn, hoặc "custom" + mô tả (AI thiết kế màu / phông theo mô tả).
    theme: str | None = Field(default=None, pattern="^(clean|midnight|editorial|vivid|custom)$")
    theme_prompt: str | None = Field(default=None, max_length=deck_design.PROMPT_MAX_CHARS)


def gemini_tts(registry: ModelRegistry):
    """Provider Gemini nếu đọc giọng được (có key, đang bật); None + lý do nếu không."""
    provider = registry.providers.get("gemini")
    if provider is None or not provider.available:
        return None, tr("Cần API key Google Gemini để đọc thành giọng nói. Thêm key ở Cài đặt → AI & API key.")
    if not registry.is_enabled("gemini"):
        return None, tr("Google Gemini đang tắt tạm. Bật lại ở Cài đặt → AI & API key để đọc thành giọng nói.")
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
        "models": [{"id": m.id, "label": tr(m.label), "hint": tr(m.hint) if m.hint else m.hint,
                    "estimates": {str(n): audio_mod.estimate(m.id, n) for n in audio_mod.LENGTHS}}
                   for m in audio_mod.TTS_MODELS.values()],
        "default_model": audio_mod.DEFAULT_MODEL,
        "voices": [{"id": k, "label": tr(v)} for k, v in audio_mod.VOICES.items()],
        "default_voices": audio_mod.DEFAULT_VOICES,
        "price_note": tr("Giá đọc giọng của Google tới hết 31/12/2026; từ 1/1/2027 gấp đôi. Gói miễn phí của "
                         "Gemini: không mất tiền."),
    }


def output_lang(db: sqlite3.Connection, notebook_id: str, topic: str | None = None) -> tuple[str, str, str | None]:
    """Ngôn ngữ kết quả Studio cho một lần chạy -> (ngôn ngữ, thiết lập của notebook, ngôn ngữ chính của tài liệu).

    Thiết lập "Ngôn ngữ trả lời" cố định (vi / en / fr / zh / es / de) -> ngôn ngữ đó. "Mặc định" (auto) -> ngôn ngữ của phần mô tả
    người dùng nhập (nếu có và đoán được), rồi ngôn ngữ chính của các nguồn đang bật, cuối cùng tiếng Việt."""
    setting = notebook_answer_lang(db, notebook_id)
    if setting != "auto":
        return out_lang(setting), setting, None
    asked = detect(topic) if topic else None
    doc = None if asked else notebook_doc_lang(db, notebook_id)
    return out_lang(asked or doc or DEFAULT_LANG), setting, doc

@router.get("/notebooks/{notebook_id}/studio/lang")
def studio_lang(notebook_id: str, db: sqlite3.Connection = Depends(get_db)):
    """Ngôn ngữ kết quả Studio khi KHÔNG nhập mô tả (hộp thoại Studio hiện cho người dùng biết) + tên hai người dẫn
    podcast theo ngôn ngữ đó. setting = "auto": nhập mô tả bằng tiếng khác thì kết quả theo tiếng đó."""
    if db.execute("SELECT 1 FROM notebooks WHERE id = ?", (notebook_id,)).fetchone() is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy notebook"))
    lang, setting, doc = output_lang(db, notebook_id)
    lead, expert = audio_mod.HOST_NAMES[lang]
    return {"lang": lang, "setting": setting, "doc_lang": doc,
            "hosts": {audio_mod.HOSTS[0]: lead, audio_mod.HOSTS[1]: expert}}

@router.get("/studio/deck-themes")
def deck_themes():
    """Các giao diện có sẵn của Bản trình bày (màu, phông) để giao diện vẽ bản xem trước giống tệp .pptx."""
    return {"presets": [t.as_dict() for t in deck_design.THEMES.values()], "default": deck_design.DEFAULT_THEME}


@router.get("/studio/tasks", response_model=list[StudioTaskOut])
def list_tasks():
    return [StudioTaskOut(key=t.key, title=tr(t.title), reasoning=auto_reasoning(t), topic_required=t.topic_required)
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


def studio_model(registry: ModelRegistry, requested: str | None, saved: str | None):
    if requested:
        return registry.resolve(requested)
    try:
        info, provider = registry.resolve(saved) if saved else (None, None)
    except ModelError:
        info, provider = None, None
    if info is not None:
        return info, provider
    default = registry.studio_default_model()
    if default is None:
        return registry.resolve(None)
    return default, registry.provider(default.provider)


def _picked_sources(db: sqlite3.Connection, notebook_id: str, ids: list[str] | None
                    ) -> tuple[tuple[str, ...] | None, str | None]:
    if ids is None:
        return None, None
    wanted = tuple(dict.fromkeys(ids))
    marks = ",".join("?" for _ in wanted)
    rows = db.execute(f"SELECT id, title, status FROM sources WHERE notebook_id = ? AND id IN ({marks})",
                      (notebook_id, *wanted)).fetchall()
    if len(rows) != len(wanted):
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy nguồn"))
    if any(r["status"] != "ready" for r in rows):
        raise HTTPException(status.HTTP_409_CONFLICT, tr("Nguồn này chưa xử lý xong. Hãy chờ một chút rồi thử lại."))
    return wanted, rows[0]["title"] if len(rows) == 1 else None


@router.post(
    "/notebooks/{notebook_id}/studio/{task_key}",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Luồng SSE"}},  # i18n-ignore (OpenAPI)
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
    Thấp; câu hỏi thường gặp, mục lục, hướng dẫn ôn tập, bài kiểm tra, bản trình bày Vừa; bài kiểm tra từ 25 câu,
    bản trình bày từ 15 trang chiếu, sơ đồ tư duy và báo cáo Cao. Nguồn dài: bước đọc từng phần luôn ở mức Thấp, chỉ
    bước viết kết quả dùng mức của tác vụ.
    Báo cáo / Bản trình bày: `topic` là yêu cầu của người dùng (bắt buộc); bản trình bày nhận `count` = số trang chiếu
    nội dung (5-20, mặc định 10, ngoài khoảng thì kéo về giới hạn gần nhất).
    Ngôn ngữ kết quả theo "Ngôn ngữ trả lời" của notebook: xem output_lang().
    """
    nb = db.execute(
        "SELECT studio_model FROM notebooks WHERE id = ?", (notebook_id,)
    ).fetchone()
    if nb is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy notebook"))
    topic = " ".join((body.topic or "").split()) or None
    template = None
    if task_key == "custom":
        template = get_template(db, body.template_id) if body.template_id else None
        if template is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy mẫu này"))
        with use_lang(output_lang(db, notebook_id, topic)[0]):
            task = custom_task(template.display_name(), template.prompt)
    else:
        task = TASKS.get(task_key)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không có tác vụ Studio này"))
    if task.topic_required and not topic:
        raise HTTPException(422, tr(TOPIC_REQUIRED.get(task.key, TOPIC_REQUIRED["mindmap"])))
    deck_theme = deck_theme_choice(body.theme, body.theme_prompt) if task.key == "presentation" else None
    try:
        info, provider = studio_model(registry, body.model, nb["studio_model"])
    except ModelError as exc:
        raise HTTPException(404 if exc.code == "unknown_model" else 409, exc.message) from exc
    source_ids, source_title = _picked_sources(db, notebook_id, body.source_ids)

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
    elif task.key == "presentation":
        count = slide_count(body.count)
    else:
        count = None
    lang, setting, _ = output_lang(db, notebook_id, topic)
    req = StudioRequest(
        notebook_id=notebook_id,
        task=task,
        lang=lang,
        lang_auto=setting == "auto",
        model=info,
        provider=provider,
        reasoning_level=_fit_level(info, auto_reasoning(task, count)),
        map_reasoning_level=_fit_level(info, "low"),
        alternatives=registry.picker_models(),
        topic=topic,
        count=count,
        template_id=template.id if template else None,
        source_ids=source_ids,
        source_title=source_title,
        length=body.length if task.key == "report" else None,
        deck_theme=deck_theme,
        **tts,
    )
    return StreamingResponse(run_studio(req), media_type="text/event-stream", headers=SSE_HEADERS)


def deck_theme_choice(theme: str | None, prompt: str | None) -> dict:
    """Lựa chọn giao diện của bản trình bày -> meta["deck_theme"]. Tuỳ chỉnh mà chưa mô tả -> 422."""
    theme = theme or deck_design.DEFAULT_THEME
    if theme != deck_design.CUSTOM:
        return {"id": theme}
    description = deck_design.clean_prompt(prompt)
    if not description:
        raise HTTPException(422, tr("Hãy mô tả giao diện bạn muốn (màu sắc, phong cách, người xem…)."))
    return {"id": deck_design.CUSTOM, "prompt": description}
