"""Luồng chat: truy xuất nguồn -> gọi AI (stream) -> SSE về trình duyệt -> lưu DB.

Thứ tự event SSE gửi về client:
    start     {message_id, user_message_id, model_id, model_label, provider, reasoning_level,
               supports_reasoning, retrieval: {mode, reason, source_count, chunk_count, translated_query?},
               context: {...ước lượng token, cảnh báo context window...}}
    thinking  {text}                        (0..n lần - tóm tắt suy luận, nếu model trả về)
    token     {text}                        (0..n lần)
    citations {citations: [...], invalid: [...]}   (sau khi trả lời xong)
    suggestions {questions: ["...", "...", "..."]}   (3 câu hỏi gợi ý, có thể rỗng)
    usage     {input_tokens, output_tokens, thinking_tokens?, cached_input_tokens?}
    done      {message_id, status: "done", finish_reason}
hoặc khi lỗi:
    error     {code, message, message_id, retry_with_other_model, alternatives: [...]}

Phần suy luận được lưu riêng (messages.thinking) để xem lại, KHÔNG được gửi lại cho AI ở
các lượt sau và KHÔNG được dùng để tìm trích dẫn (trích dẫn chỉ lấy từ câu trả lời).

Ngôn ngữ trả lời (notebooks.answer_lang, chat/language.py): cố định thì nằm cuối system prompt (giống nhau mọi câu
hỏi -> vẫn được cache) và nhắc lại ngay trước câu hỏi; "auto" thì dòng nhắc trước câu hỏi nói ngôn ngữ đoán được của
câu hỏi. Câu hỏi khác ngôn ngữ chính của tài liệu và lượt này phải tìm kiếm: dịch câu hỏi sang ngôn ngữ tài liệu rồi
tìm bằng cả hai câu (chat/translate.py); bản dịch hiện ở retrieval.translated_query và lưu trong usage.

Huỷ giữa chừng: khi client ngắt kết nối, Starlette huỷ việc gửi luồng -> CancelledError
lan vào generator của provider (đóng kết nối HTTP tới nhà cung cấp: dừng sinh token,
dừng tính phí), rồi khối finally lưu phần đã nhận với status "stopped".
"""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import time
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field, replace

import anyio

from ..config import settings
from ..db import connect, new_id, now_iso
from ..i18n import tr
from ..providers.base import ChatMessage, LLMProvider, StreamEvent
from ..providers.model_info import ModelInfo
from ..providers.pricing import usage_cost
from ..retrieval import RetrievalResult, retrieve
from ..retrieval.focus import focus_budget
from ..retrieval.service import wide_top_k, will_search
from ..services import budget
from ..services.langdetect import detect, notebook_doc_lang
from .citation_check import load_page_labels
from .citations import map_citations
from .followups import FollowupSplitter
from .language import language_block, language_reminder
from .sessions import latest_session_id, session_title
from .translate import needs_translation, translate_query
from ..services import tokencal
from ..services.chunker import estimate_tokens
from .prompts import SYSTEM_PROMPT, build_user_turn, format_sources, number_chunks, question_block, system_outline
from .styles import output_tokens_for, retrieval_factor, style_block, style_reminder

log = logging.getLogger("researchbook.chat")

# Giới hạn độ dài lịch sử gửi kèm (ký tự) để câu hỏi tiếp nối không làm phình prompt.
HISTORY_MAX_CHARS_PER_MESSAGE = 8000
# Lỗi mà đổi sang model (thường là hãng) khác có thể giải quyết.
RETRY_OTHER_MODEL_CODES = frozenset({
    "quota", "rate_limit", "overloaded", "server", "timeout", "model_not_found",
    "permission", "auth", "missing_key", "missing_endpoint", "context_too_long", "refused", "interrupted", "connection",
    "too_large_for_plan",
})
MAX_THINKING_CHARS = 200_000


@dataclass
class ChatRequest:
    notebook_id: str
    question: str
    model: ModelInfo
    provider: LLMProvider
    reasoning_level: str | None
    history_turns: int
    retrieval_mode: str = "auto"
    retry_of: str | None = None             # id câu hỏi đã có (thử lại bằng model khác)
    alternatives: Sequence[ModelInfo] = field(default_factory=tuple)  # để gợi ý khi lỗi
    context: dict | None = None             # ước lượng context (chat/context.py)
    # Cấu hình cuộc trò chuyện của notebook (nút "Tuỳ chỉnh"): phong cách, độ dài, chỉ dẫn riêng.
    style: str = "default"
    length: str = "default"
    custom_prompt: str | None = None
    # "Ngôn ngữ trả lời" của notebook: auto | vi | en | fr (chat/language.py).
    answer_lang: str = "auto"
    # Model + provider để dịch câu hỏi khi khác ngôn ngữ tài liệu (None = không dịch). Xem chat/translate.py.
    translator: tuple[ModelInfo, LLMProvider] | None = None
    session_id: str | None = None

    @property
    def system_prompt(self) -> str:
        return (SYSTEM_PROMPT + style_block(self.style, self.length, self.custom_prompt, self.answer_lang)
                + language_block(self.answer_lang))

    def reminder(self, question_lang: str | None = None) -> str:
        """Nhắc lại cách trả lời đã thiết lập + ngôn ngữ trả lời, đặt ngay trước câu hỏi.

        question_lang: ngôn ngữ đoán được của câu hỏi (dùng khi "Ngôn ngữ trả lời" là Mặc định)."""
        custom = self.style == "custom" and bool((self.custom_prompt or "").strip())
        return (style_reminder(self.style, self.length, self.custom_prompt)
                + language_reminder(self.answer_lang, question_lang, custom_style=custom))


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def load_history(conn: sqlite3.Connection, notebook_id: str, turns: int,
                 before_rowid: int | None = None, session_id: str | None = None) -> list[ChatMessage]:
    """Các lượt hỏi-đáp hoàn chỉnh gần nhất (bỏ lượt lỗi/bị dừng), cũ -> mới.

    Chỉ dùng câu hỏi và câu trả lời - KHÔNG gửi kèm phần suy luận (messages.thinking).
    before_rowid: chỉ lấy các tin nhắn trước câu hỏi này (khi thử lại một câu hỏi cũ).
    """
    if turns <= 0:
        return []
    session_id = session_id or latest_session_id(conn, notebook_id)
    if session_id is None:
        return []
    sql = ("SELECT rowid, id, role, content, status, reply_to FROM messages"
           " WHERE notebook_id = ? AND session_id = ?")
    params: list = [notebook_id, session_id]
    if before_rowid is not None:
        sql += " AND rowid < ?"
        params.append(before_rowid)
    rows = conn.execute(sql + " ORDER BY created_at, rowid", params).fetchall()
    # Ghép câu trả lời thành công với câu hỏi của nó (kể cả khi đã thử lại nhiều lần).
    questions = {r["id"]: r for r in rows if r["role"] == "user"}
    answered: dict[str, str] = {}
    order: list[str] = []
    last_q: str | None = None
    for r in rows:
        if r["role"] == "user":
            last_q = r["id"]
            continue
        qid = r["reply_to"] or last_q
        if qid in questions and r["status"] == "done" and r["content"].strip():
            if qid not in answered:
                order.append(qid)
            answered[qid] = r["content"]  # lần trả lời thành công gần nhất
    out: list[ChatMessage] = []
    for qid in order[-turns:]:
        out.append(ChatMessage("user", _clip(questions[qid]["content"])))
        out.append(ChatMessage("assistant", _clip(answered[qid])))
    return out


def _clip(text: str) -> str:
    if len(text) <= HISTORY_MAX_CHARS_PER_MESSAGE:
        return text
    return text[:HISTORY_MAX_CHARS_PER_MESSAGE] + "…"


def _insert_messages(conn: sqlite3.Connection, req: ChatRequest) -> tuple[str, str]:
    ts = now_iso()
    assistant_id = new_id()
    with conn:
        if req.retry_of:
            user_id = req.retry_of
        else:
            user_id = new_id()
            conn.execute(
                "INSERT INTO messages (id, notebook_id, session_id, role, content, model_id, reasoning, status,"
                " created_at) VALUES (?, ?, ?, 'user', ?, ?, ?, 'done', ?)",
                (user_id, req.notebook_id, req.session_id, req.question, req.model.id, req.reasoning_level, ts),
            )
        conn.execute(
            "INSERT INTO messages (id, notebook_id, session_id, role, content, model_id, reasoning, status,"
            " reply_to, created_at) VALUES (?, ?, ?, 'assistant', '', ?, ?, 'streaming', ?, ?)",
            (assistant_id, req.notebook_id, req.session_id, req.model.id, req.reasoning_level, user_id, ts),
        )
        conn.execute("UPDATE notebooks SET updated_at = ? WHERE id = ?", (ts, req.notebook_id))
        if req.session_id:
            conn.execute(
                "UPDATE chat_sessions SET updated_at = ?, title = COALESCE(title, ?) WHERE id = ?",
                (ts, session_title(req.question), req.session_id),
            )
    return user_id, assistant_id


def _finish(conn: sqlite3.Connection, message_id: str, *, content: str, thinking: str, status: str,
            citations: list[dict] | None, usage: dict | None, meta: dict,
            suggestions: list[str] | None = None, req: ChatRequest | None = None) -> None:
    if req is not None and usage:
        # Ghi nhật ký chi phí (cả khi lỗi/bị dừng: phần đã sinh vẫn tính tiền).
        try:
            budget.record("chat", notebook_id=req.notebook_id, model_id=req.model.id,
                          provider=req.model.provider, usage=usage, conn=conn)
        except Exception:  # noqa: BLE001
            log.exception("Không ghi được nhật ký chi phí")
    with conn:
        conn.execute(
            "UPDATE messages SET content = ?, thinking = ?, status = ?, citations = ?, usage = ?,"
            " suggestions = ? WHERE id = ?",
            (
                content,
                thinking[:MAX_THINKING_CHARS] or None,
                status,
                json.dumps(citations, ensure_ascii=False) if citations is not None else None,
                json.dumps({**(usage or {}), **meta}, ensure_ascii=False),
                json.dumps(suggestions, ensure_ascii=False) if suggestions else None,
                message_id,
            ),
        )


def _alternatives(req: ChatRequest) -> list[dict]:
    """Model khác để gợi ý khi lỗi: ưu tiên hãng khác (lỗi hạn mức/quá tải thường theo hãng)."""
    others = [m for m in req.alternatives if m.id != req.model.id]
    others.sort(key=lambda m: (m.provider == req.model.provider, not m.cheap))
    return [{"id": m.id, "label": m.label, "provider": m.provider} for m in others[:4]]


async def run_chat(req: ChatRequest) -> AsyncIterator[str]:
    """Generator SSE. Mọi thao tác DB dùng kết nối riêng (không phụ thuộc request)."""
    conn = connect()
    message_id: str | None = None
    answer: list[str] = []
    thinking: list[str] = []
    splitter = FollowupSplitter()
    refs: list = []
    page_labels: dict[str, list[str]] = {}
    usage: dict | None = None
    finished = False
    started = time.monotonic()
    stream: AsyncIterator[StreamEvent] | None = None
    retrieval: RetrievalResult | None = None
    try:
        before = None
        if req.retry_of:
            row = conn.execute("SELECT rowid FROM messages WHERE id = ?", (req.retry_of,)).fetchone()
            before = row["rowid"] if row else None
        history = load_history(conn, req.notebook_id, req.history_turns, before_rowid=before,
                               session_id=req.session_id)
        question_lang = question_language(req.question, history)
        # Câu hỏi tiếp nối ngắn ("tại sao vậy?") tra cứu kèm câu hỏi trước để đúng chủ đề đang nói.
        query = contextual_query(req.question, history)
        # Hỏi khác ngôn ngữ tài liệu (vd. hỏi tiếng Pháp về tài liệu tiếng Việt): tìm kèm bản dịch câu hỏi.
        translated = await cross_language_query(conn, req, query, question_lang)
        retrieval = await asyncio.to_thread(
            _retrieve, req.notebook_id, query, req.retrieval_mode,
            req.model.context_window, retrieval_factor(req.length, req.question),
            extra_queries=(translated,) if translated else (),
        )
        refs = number_chunks(retrieval.chunks)
        page_labels = load_page_labels(conn, (r.chunk.source_id for r in refs))
        # Chế độ tìm kiếm chỉ thấy một phần tài liệu: kèm bản đồ chương / mục để AI hiểu cấu trúc.
        outline = _outline(conn, req.notebook_id) if retrieval.mode == "search" else None
        user_id, message_id = _insert_messages(conn, req)

        yield sse("start", {
            "message_id": message_id,
            "user_message_id": user_id,
            "session_id": req.session_id,
            "model_id": req.model.id,
            "model_label": req.model.label,
            "provider": req.model.provider,
            "reasoning_level": req.reasoning_level,
            "supports_reasoning": req.model.supports_reasoning,
            "retry_of": req.retry_of,
            "retrieval": {
                "mode": retrieval.mode,
                "reason": retrieval.reason,
                "source_count": retrieval.source_count,
                "chunk_count": len(retrieval.chunks),
                "sources_used": len({c.source_id for c in retrieval.chunks}),
                "retrievers": retrieval.retrievers,
                "translated_query": translated if retrieval.mode == "search" else None,
            },
            "context": req.context,
        })

        # Bản đồ chương / mục nằm cuối system prompt (cố định qua các câu hỏi -> được cache, xem system_outline);
        # lịch sử dài thì đánh dấu điểm cache cuối lịch sử (lượt sau đọc lại từ cache, xem mark_history_cache).
        system = req.system_prompt + system_outline(outline)
        messages = [*mark_history_cache(history), user_turn(req.question, refs, page_labels, retrieval.mode,
                                                             reminder=req.reminder(question_lang))]
        stream = req.provider.stream_chat(
            messages,
            system,
            req.model,
            req.reasoning_level,  # type: ignore[arg-type]
            max_output_tokens=output_tokens_for(req.length, req.model.max_output_tokens, 16_000),
        )
        finish_reason = "stop"
        async for event in stream:
            if event.type == "token":
                visible = splitter.feed(event.text)
                if visible:
                    answer.append(visible)
                    yield sse("token", {"text": visible})
            elif event.type == "thinking":
                thinking.append(event.text)
                yield sse("thinking", {"text": event.text})
            elif event.type == "usage" and event.usage:
                usage = event.usage.as_dict()
                # Học tỉ lệ token thật / ước tính của hãng này (ước tính chi phí lần sau sát hơn).
                tokencal.record("chat", req.model.provider,
                                estimate_tokens(system) + sum(estimate_tokens(m.text) for m in messages),
                                usage.get("input_tokens"))
                cost = usage_cost(req.model.price, usage)
                if cost is not None:
                    usage["cost_usd"] = cost
                finish_reason = event.finish_reason or finish_reason
            elif event.type == "error" and event.error:
                _finish(conn, message_id, content="".join(answer), thinking="".join(thinking),
                        status="error", citations=None, usage=usage,
                        meta={"error": event.error.code, "error_message": event.error.message}, req=req)
                finished = True
                retry = event.error.code in RETRY_OTHER_MODEL_CODES
                yield sse("error", {
                    "code": event.error.code,
                    "message": event.error.message,
                    "message_id": message_id,
                    "user_message_id": user_id,
                    "retry_with_other_model": retry,
                    "alternatives": _alternatives(req) if retry else [],
                })
                return

        tail = splitter.flush()
        if tail:
            answer.append(tail)
            yield sse("token", {"text": tail})
        content = "".join(answer).rstrip()
        if not content.strip():
            message = tr("AI không trả lời gì (câu trả lời trống). Hãy thử lại hoặc chọn model khác.")
            _finish(conn, message_id, content="", thinking="".join(thinking), status="error", citations=None,
                    usage=usage, meta={"error": "empty", "error_message": message,
                                       "finish_reason": finish_reason}, req=req)
            finished = True
            yield sse("error", {
                "code": "empty",
                "message": message,
                "message_id": message_id,
                "user_message_id": user_id,
                "retry_with_other_model": True,
                "alternatives": _alternatives(req),
            })
            return
        suggestions = splitter.suggestions()
        # Trích dẫn CHỈ lấy từ câu trả lời, không từ phần suy luận hay câu hỏi gợi ý.
        citations, invalid = map_citations(content, refs, page_labels)
        meta = {
            "finish_reason": finish_reason,
            "retrieval_mode": retrieval.mode,
            "retrieval_chunks": len(retrieval.chunks),
            "retrieval_sources": len({c.source_id for c in retrieval.chunks}),
            "retrieval_retrievers": retrieval.retrievers,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
        }
        if translated and retrieval.mode == "search":
            meta["translated_query"] = translated
        if invalid:
            meta["invalid_citations"] = invalid
        _finish(conn, message_id, content=content, thinking="".join(thinking), status="done",
                citations=citations, usage=usage, meta=meta, suggestions=suggestions, req=req)
        finished = True
        yield sse("citations", {"citations": citations, "invalid": invalid})
        yield sse("suggestions", {"questions": suggestions})
        yield sse("usage", usage or {"input_tokens": 0, "output_tokens": 0})
        yield sse("done", {"message_id": message_id, "status": "done", "finish_reason": finish_reason})
    except Exception:
        log.exception("Lỗi khi xử lý chat")
        if message_id and not finished:
            _finish(conn, message_id, content="".join(answer), thinking="".join(thinking),
                    status="error", citations=None, usage=usage, meta={"error": "internal"}, req=req)
            finished = True
        yield sse("error", {"code": "internal", "message": tr("Đã xảy ra lỗi trong ResearchBook. Hãy thử lại."),
                            "message_id": message_id, "retry_with_other_model": False,
                            "alternatives": []})
    finally:
        # Đóng luồng tới nhà cung cấp (nếu đang dở) - ngắt kết nối HTTP, dừng sinh token.
        # Phải "shield": khi client ngắt, anyio huỷ cả scope, await thường sẽ bị huỷ
        # ngay và kết nối tới nhà cung cấp chỉ được đóng khi GC dọn.
        if stream is not None:
            aclose = getattr(stream, "aclose", None)
            if aclose is not None:
                with anyio.move_on_after(5, shield=True):
                    try:
                        await aclose()
                    except Exception:  # noqa: BLE001 - đang dọn dẹp, bỏ qua lỗi
                        pass
        if message_id and not finished:
            # Client ngắt kết nối giữa chừng (bấm "Dừng", đóng tab...): lưu phần đã nhận,
            # kèm trích dẫn của phần đó để vẫn bấm được [n].
            try:
                partial = "".join(answer)
                cites = map_citations(partial, refs, page_labels)[0] if partial and refs else None
                _finish(conn, message_id, content=partial, thinking="".join(thinking),
                        status="stopped", citations=cites, usage=usage, meta={"stopped": True}, req=req)
            except Exception:  # noqa: BLE001
                log.exception("Không lưu được tin nhắn bị dừng %s", message_id)
            log.info("Chat %s bị huỷ bởi client sau %.1fs", message_id, time.monotonic() - started)
        conn.close()


def _outline(conn: sqlite3.Connection, notebook_id: str) -> str | None:
    try:
        from ..retrieval import resolve_scope
        from ..retrieval.service import build_outline

        scope, _ = resolve_scope(conn, notebook_id)
        return build_outline(conn, scope) or None
    except Exception:  # noqa: BLE001 - bản đồ chỉ là phần thêm, không làm hỏng chat
        log.warning("Không tạo được bản đồ nguồn", exc_info=True)
        return None

def user_turn(question: str, refs, page_labels, mode: str, outline: str | None = None,
              reminder: str = "") -> ChatMessage:
    """Tin nhắn cuối gửi cho AI.

    Chế độ "full": khối nguồn giống hệt nhau giữa các câu hỏi -> đặt làm cache_prefix để hãng
    cache lại (Anthropic, OpenAI GPT-5.6+ đánh dấu tường minh; Gemini/DeepSeek/Groq tự cache
    theo tiền tố). Chế độ "search": đoạn khác nhau mỗi câu hỏi -> không đánh dấu (ghi cache
    mà không đọc lại chỉ tốn thêm tiền)."""
    if mode == "full" and settings.prompt_cache:
        return ChatMessage("user", question_block(question, reminder), cache_prefix=format_sources(refs, page_labels))
    return ChatMessage("user", build_user_turn(question, refs, page_labels, outline, reminder))


HISTORY_CACHE_MIN_TOKENS = 2_048  # lịch sử ngắn hơn: hãng không cache (mức tối thiểu) hoặc tiết kiệm không đáng

def mark_history_cache(history: list[ChatMessage]) -> list[ChatMessage]:
    """Trò chuyện nhiều lượt: lượt sau gửi lại nguyên lịch sử. Đánh dấu điểm cache ở tin nhắn cuối của lịch sử để hãng
    cần đánh dấu tường minh (Anthropic) đọc lại phần này từ cache (~10% giá) ở lượt kế tiếp. Hãng tự cache theo tiền tố
    (OpenAI, Gemini, DeepSeek...) không cần đánh dấu. Lịch sử ngắn thì thôi: ghi cache tốn thêm ~25% mà ít lợi."""
    if not settings.prompt_cache or not history:
        return history
    if sum(estimate_tokens(m.text) for m in history) < HISTORY_CACHE_MIN_TOKENS:
        return history
    return [*history[:-1], replace(history[-1], cache_point=True)]

FOLLOWUP_MAX_TERMS = 4  # câu hỏi có ít từ có nghĩa hơn mức này được coi là câu hỏi tiếp nối

def contextual_query(question: str, history: Sequence[ChatMessage]) -> str:
    """Câu tra cứu cho câu hỏi: câu hỏi tiếp nối ngắn ("còn chương sau?", "tại sao vậy?") thường thiếu
    từ khoá -> ghép thêm câu hỏi trước đó của người dùng để tìm đúng chủ đề đang nói."""
    from ..services.vi_text import term_count

    prev = next((m.content for m in reversed(history) if m.role == "user" and m.content.strip()), None)
    if not prev or term_count(question) >= FOLLOWUP_MAX_TERMS:
        return question
    return f"{prev}\n{question}"

def question_language(question: str, history: Sequence[ChatMessage]) -> str | None:
    """Ngôn ngữ của câu hỏi (vi / en / fr / zh / es / de); câu quá ngắn ("ok", "và?") thì theo câu hỏi trước của người dùng."""
    lang = detect(question)
    if lang:
        return lang
    prev = next((m.content for m in reversed(history) if m.role == "user" and m.content.strip()), None)
    return detect(prev) if prev else None


async def cross_language_query(conn: sqlite3.Connection, req: ChatRequest, query: str,
                               question_lang: str | None) -> str | None:
    """Bản dịch câu tra cứu sang ngôn ngữ chính của tài liệu, khi cần (xem chat/translate.py); None = tìm bằng câu
    gốc. Không bao giờ ném lỗi."""
    if req.translator is None or question_lang is None:
        return None
    try:
        doc_lang = notebook_doc_lang(conn, req.notebook_id)
        if not needs_translation(question_lang, doc_lang):
            return None
        if not will_search(conn, req.notebook_id, req.retrieval_mode, req.model.context_window):  # type: ignore[arg-type]
            return None
        model, provider = req.translator
        return await translate_query(req.notebook_id, query, doc_lang, model, provider)  # type: ignore[arg-type]
    except Exception:  # noqa: BLE001 - dịch chỉ là phần thêm, không làm hỏng chat
        log.warning("Không dịch được câu hỏi để tìm kiếm", exc_info=True)
        return None


def _retrieve(notebook_id: str, question: str, mode: str, context_window: int | None,
              factor: float = 1.0, extra_queries: Sequence[str] = ()) -> RetrievalResult:
    """factor > 1 (độ dài "Dài hơn"): tìm nhiều đoạn hơn để đủ chất liệu cho câu trả lời chi tiết.
    extra_queries: câu tra cứu thêm (câu hỏi đã dịch sang ngôn ngữ của tài liệu)."""
    conn = connect()
    try:
        # Model có context nhỏ (vd. giới hạn token/phút của gói miễn phí): chế độ tìm kiếm cũng
        # không được gửi quá ~40% context cho nguồn.
        max_tokens = None
        if context_window and context_window < 40_000:
            max_tokens = max(int(context_window * 0.4), 1_000)
        top_k = wide_top_k(context_window, factor) if factor != 1.0 else None
        # Câu hỏi gọi đúng tên một phần / chương: đọc trọn phần / chương ấy ("Dài hơn" được nhiều hơn).
        focus_tokens = focus_budget(context_window, factor)
        if max_tokens is not None:
            focus_tokens = min(focus_tokens, max_tokens)
        return retrieve(conn, notebook_id, question, mode=mode,  # type: ignore[arg-type]
                        context_window=context_window, top_k=top_k, max_tokens=max_tokens, neighbors=1,
                        focus_tokens=focus_tokens, extra_queries=extra_queries)
    finally:
        conn.close()
