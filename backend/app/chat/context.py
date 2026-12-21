"""Ước lượng số token sẽ gửi đi và cảnh báo khi vượt context window của model.

Ước lượng (không gọi API, nhanh): token của nguồn (đã lưu khi xử lý nguồn) + system prompt
+ lịch sử thật (các lượt gần nhất) + câu hỏi + phần chừa cho câu trả lời. Số token thật do
nhà cung cấp tính có thể lệch ±20-30% (mỗi hãng một tokenizer) nên ngưỡng cảnh báo để rộng tay.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence

from ..config import settings
from ..i18n import fmt_num, N_, tr
from ..providers.model_info import ModelInfo
from ..providers.pricing import estimate_cost
from ..services import tokencal
from ..retrieval import full_budget, resolve_scope
from ..retrieval import focus as focus_mod
from ..retrieval.service import NEIGHBOR_BUDGET_SHARE, TOKENS_PER_RESULT, wide_top_k
from ..services.chunker import estimate_tokens
from .prompts import SYSTEM_PROMPT

WARN_RATIO = 0.8          # >= 80% context window: cảnh báo
SEARCH_SOURCE_TOKENS = settings.retrieval_top_k * 900  # chế độ tìm kiếm: ~top-k đoạn (model ngữ cảnh nhỏ)
OUTLINE_TOKENS = 1_500  # bản đồ chương / mục kèm theo ở chế độ tìm kiếm (ước lượng)
DEFAULT_OUTPUT_RESERVE = 16_000
TYPICAL_ANSWER_TOKENS = 1_000      # câu trả lời chat thường gặp
_SYSTEM_TOKENS = estimate_tokens(SYSTEM_PROMPT) + 200
SEARCH_LABEL = N_("Dùng chế độ truy xuất (chỉ gửi đoạn liên quan)")  # dịch lúc dùng: tr(SEARCH_LABEL)


_fmt = fmt_num  # số có dấu tách hàng nghìn theo ngôn ngữ


def _cache_hint(model: ModelInfo, mode: str, source_tokens: int) -> str | None:
    """Giải thích ngắn về prompt cache khi gửi toàn bộ nguồn (để người dùng hiểu chi phí)."""
    if mode != "full" or source_tokens < 1024 or not settings.prompt_cache:
        return None
    price = model.price
    if price and price.cached_input is not None and price.input > 0:
        save = 1 - price.cached_input / price.input
        return tr("Nguồn được gửi giống nhau mỗi câu hỏi nên hãng cache lại: từ câu thứ 2 (trong vài "
                  "phút), phần nguồn rẻ hơn khoảng {percent}. Ước tính ở đây chưa trừ phần giảm này.",
                  percent=f"{save:.0%}")
    return tr("Nguồn được gửi giống nhau mỗi câu hỏi; hãng có thể giảm giá phần nguồn từ câu thứ 2.")


def _history_tokens(conn: sqlite3.Connection, notebook_id: str, session_id: str | None = None) -> int:
    from .service import load_history  # tránh import vòng

    history = load_history(conn, notebook_id, settings.chat_history_turns, session_id=session_id)
    return sum(estimate_tokens(m.content) for m in history)


def estimate(
    conn: sqlite3.Connection,
    notebook_id: str,
    model: ModelInfo,
    question: str,
    retrieval_mode: str,
    alternatives: Sequence[ModelInfo] = (),
    style_extra: str = "",
    length: str = "default",
    session_id: str | None = None,
) -> dict:
    """style_extra: phần chỉ dẫn phong cách thêm vào system prompt (Hướng dẫn học tập / Tuỳ chỉnh).
    length: độ dài câu trả lời ("Dài hơn" tìm nhiều đoạn hơn -> ước lượng nhiều token hơn)."""
    from .styles import retrieval_factor  # tránh import vòng
    scope, source_tokens = resolve_scope(conn, notebook_id)
    window = model.context_window
    output_reserve = model.max_output_tokens or DEFAULT_OUTPUT_RESERVE

    # Chế độ chat sẽ dùng (giống retrieve()): auto -> full nếu nguồn đủ nhỏ.
    if not scope.source_ids:
        mode = "none"
    elif retrieval_mode == "search":
        mode = "search"
    elif retrieval_mode == "full":
        mode = "full"
    else:
        mode = "full" if source_tokens <= full_budget(window) else "search"
    factor = retrieval_factor(length, question)
    search_cap = (int(wide_top_k(window, factor) * TOKENS_PER_RESULT * (1 + NEIGHBOR_BUDGET_SHARE))
                  + OUTLINE_TOKENS)
    # Câu hỏi gọi đúng tên một phần / chương: phần / chương ấy được đọc trọn (giống retrieve()).
    if mode == "search" and question:
        target = focus_mod.find_focus(conn, scope, question)
        if target:
            read = min(focus_mod.focus_tokens(conn, target), focus_mod.focus_budget(window, factor))
            search_cap = search_cap // 2 + read
    if window and window < 40_000:  # giống chat/service._retrieve
        search_cap = min(search_cap, max(int(window * 0.4), 1_000))
    search_sources = min(source_tokens, search_cap)
    sources_in_prompt = {"full": source_tokens, "search": search_sources}.get(mode, 0)
    fixed = (_SYSTEM_TOKENS + estimate_tokens(style_extra) + _history_tokens(conn, notebook_id, session_id)
             + estimate_tokens(question or ""))
    # Nhân tỉ lệ token thật / ước tính đã học được của hãng này (services/tokencal.py).
    estimated = int((sources_in_prompt + fixed) * tokencal.factor("chat", model.provider))
    total = estimated + output_reserve

    result = {
        "estimated_cost": estimate_cost(model.price, estimated, output_reserve),
        "estimated_cost_min": estimate_cost(model.price, estimated, TYPICAL_ANSWER_TOKENS),
        "exact": False,
        "cache_hint": _cache_hint(model, mode, sources_in_prompt),
        "model_id": model.id,
        "context_window": window,
        "source_tokens": source_tokens,
        "estimated_input_tokens": estimated,
        "reserved_output_tokens": output_reserve,
        "mode": mode,
        "status": "ok",
        "message": None,
        "suggestions": [],
    }
    if not window or total < window * WARN_RATIO:
        return result

    over = total > window
    result["status"] = "over" if over else "warn"
    # Chế độ truy xuất chỉ giúp được nếu nguồn là phần lớn và bỏ bớt nguồn thì vừa.
    search_helps = mode == "full" and (search_sources + fixed + output_reserve) < window * WARN_RATIO
    if search_helps:
        kw = {"sources": _fmt(source_tokens), "window": _fmt(window), "model": model.label}
        result["message"] = (
            tr("Toàn bộ nguồn đang bật (~{sources} token) cùng câu hỏi và phần trả lời vượt quá giới hạn "
               "{window} token của {model}.", **kw) if over else
            tr("Toàn bộ nguồn đang bật (~{sources} token) cùng câu hỏi và phần trả lời gần chạm giới hạn "
               "{window} token của {model}.", **kw))
        result["suggestions"].append({"action": "search", "label": tr(SEARCH_LABEL)})
    else:
        kw = {"input": _fmt(estimated), "output": _fmt(output_reserve), "window": _fmt(window), "model": model.label}
        result["message"] = (
            tr("Nội dung gửi đi (~{input} token) cùng phần trả lời (tối đa {output} token) vượt quá giới hạn "
               "{window} token của {model}.", **kw) if over else
            tr("Nội dung gửi đi (~{input} token) cùng phần trả lời (tối đa {output} token) gần chạm giới hạn "
               "{window} token của {model}.", **kw))
    _suggest_bigger(result, model, alternatives, total)
    return result


def _suggest_bigger(result: dict, model: ModelInfo, alternatives: Sequence[ModelInfo], total: int) -> None:
    bigger = sorted(
        (m for m in alternatives if m.id != model.id and (m.context_window or 0) * WARN_RATIO > total),
        key=lambda m: m.context_window or 0,
    )
    for m in bigger[:2]:
        result["suggestions"].append({
            "action": "model", "model_id": m.id,
            "label": tr("Chuyển sang {model} ({tokens} token)", model=m.label, tokens=_fmt(m.context_window or 0)),
        })


def _apply_status(result: dict, model: ModelInfo, alternatives: Sequence[ModelInfo]) -> None:
    """Tính lại cảnh báo context window sau khi có số token chính xác."""
    window = model.context_window
    total = result["estimated_input_tokens"] + result["reserved_output_tokens"]
    result["status"], result["message"] = "ok", None
    result["suggestions"] = [s for s in result["suggestions"] if s.get("action") == "search"]
    if not window or total < window * WARN_RATIO:
        result["suggestions"] = []
        return
    over = total > window
    result["status"] = "over" if over else "warn"
    kw = {"input": _fmt(result["estimated_input_tokens"]), "output": _fmt(result["reserved_output_tokens"]),
          "window": _fmt(window), "model": model.label}
    result["message"] = (
        tr("Nội dung gửi đi ({input} token, đếm chính xác) cùng phần trả lời (tối đa {output} token) vượt quá "
           "giới hạn {window} token của {model}.", **kw) if over else
        tr("Nội dung gửi đi ({input} token, đếm chính xác) cùng phần trả lời (tối đa {output} token) gần chạm "
           "giới hạn {window} token của {model}.", **kw))
    if result["suggestions"] == [] and result["mode"] == "full":
        result["suggestions"].append({"action": "search", "label": tr(SEARCH_LABEL)})
    _suggest_bigger(result, model, alternatives, total)


async def refine_with_exact_count(
    conn: sqlite3.Connection,
    notebook_id: str,
    model: ModelInfo,
    provider,
    question: str,
    retrieval_mode: str,
    result: dict,
    alternatives: Sequence[ModelInfo] = (),
    reasoning_level: str | None = None,
    system_prompt: str = SYSTEM_PROMPT,
    session_id: str | None = None,
) -> None:
    """Đếm chính xác (API miễn phí của hãng) đúng nội dung chat sẽ gửi; sửa `result` tại chỗ.

    Lỗi (mạng, key...) -> giữ nguyên ước lượng, không báo lỗi cho người dùng."""
    import asyncio
    import logging

    from ..providers.base import _Abort
    from ..providers.pricing import estimate_cost
    from .citation_check import load_page_labels
    from .prompts import number_chunks, system_outline
    from .service import _outline, _retrieve, load_history, user_turn

    try:
        retrieval = await asyncio.to_thread(
            _retrieve, notebook_id, question or "tổng quan", retrieval_mode, model.context_window)  # i18n-ignore
        refs = number_chunks(retrieval.chunks)
        labels = load_page_labels(conn, (r.chunk.source_id for r in refs))
        history = load_history(conn, notebook_id, settings.chat_history_turns, session_id=session_id)
        messages = [*history, user_turn(question or "?", refs, labels, retrieval.mode)]
        if retrieval.mode == "search":   # giống lúc gửi thật: bản đồ chương / mục nằm cuối system prompt
            system_prompt += system_outline(_outline(conn, notebook_id))
        exact = await asyncio.wait_for(
            provider.count_tokens(messages, system_prompt, model, reasoning_level), timeout=15)
    except (_Abort, TimeoutError, OSError) as exc:
        logging.getLogger("researchbook.chat").info("Không đếm được token chính xác: %s", exc)  # i18n-ignore: log
        return
    except Exception:  # noqa: BLE001
        logging.getLogger("researchbook.chat").exception("Lỗi khi đếm token chính xác")  # i18n-ignore: log
        return
    if not exact:
        return
    result["estimated_input_tokens"] = exact
    result["exact"] = True
    result["estimated_cost"] = estimate_cost(model.price, exact, result["reserved_output_tokens"])
    result["estimated_cost_min"] = estimate_cost(model.price, exact, TYPICAL_ANSWER_TOKENS)
    _apply_status(result, model, alternatives)
