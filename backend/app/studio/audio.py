"""Studio → Tóm tắt âm thanh (kiểu podcast): AI viết kịch bản nói từ nguồn, Gemini đọc thành giọng, nén MP3.

1. Kịch bản: chạy như mọi tác vụ Studio (prompts.audio_instructions) - "Trò chuyện" giữa hai người dẫn Minh (nam) và
   Lan (nữ), hoặc "Một người đọc"; độ dài theo số phút (~150 từ / phút tiếng Việt). Trích dẫn [số] giữ trong kịch bản
   (bấm được khi đọc) nhưng bị bỏ khi đọc thành tiếng.
2. Đọc: Gemini 3.8 Flash TTS / Flash-Lite TTS qua Interactions API (POST /v1beta/interactions, tài liệu "Speech
   generation" của Google AI Studio, 12/2026): tối đa 2 giọng một lần gọi, 8.192 token vào, ~11 phút âm thanh ra; trả
   PCM 16-bit mono 24 kHz. Kịch bản chia thành các đợt ~2.500 ký tự (ngắt ở ranh giới lượt lời), gọi song song có giới
   hạn, ghép PCM theo đúng thứ tự.
3. Nén MP3 64 kbps mono (lameenc): 10 phút ≈ 4,8 MB.

Chi phí (USD / 1 triệu token, Standard): Flash TTS $0,50 vào / $9 ra, Flash-Lite TTS $0,50 / $6, tới hết 31/12/2026;
từ 1/1/2027 gấp đôi. 25 token mỗi giây âm thanh → 10 phút Flash ≈ $0,135 (2027: $0,27). Gói miễn phí của Gemini: miễn phí.
"""

from __future__ import annotations

import asyncio
import base64
import datetime as dt
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from ..config import settings

log = logging.getLogger("researchbook.studio.audio")

API_URL = "/v1beta/interactions"
SAMPLE_RATE = 24_000
BITRATE_KBPS = 64
AUDIO_TOKENS_PER_SECOND = 25
WORDS_PER_MINUTE = 150
LENGTHS = (2, 5, 10)
MAX_CHARS_PER_CALL = 2_500
CONCURRENCY = 3
RETRIES = 3
TIMEOUT = 240
HOSTS = ("Minh", "Lan")                      # Minh: nam, dẫn dắt; Lan: nữ, giải thích
PRICE_CHANGE = dt.date(2027, 1, 1)


@dataclass(frozen=True)
class TtsModel:
    id: str
    label: str
    hint: str
    price_2026: tuple[float, float]          # (vào, ra) USD / 1 triệu token
    price_2027: tuple[float, float]

    def price(self, today: dt.date | None = None) -> tuple[float, float]:
        return self.price_2027 if (today or dt.date.today()) >= PRICE_CHANGE else self.price_2026


TTS_MODELS: dict[str, TtsModel] = {
    "gemini-3.8-flash-tts": TtsModel("gemini-3.8-flash-tts", "Gemini 3.8 Flash TTS", "Tự nhiên, biểu cảm nhất",
                                     (0.50, 9.00), (1.00, 18.00)),
    "gemini-3.8-flash-lite-tts": TtsModel("gemini-3.8-flash-lite-tts", "Gemini 3.8 Flash-Lite TTS", "Nhanh, rẻ hơn",
                                          (0.50, 6.00), (1.00, 12.00)),
}
DEFAULT_MODEL = "gemini-3.8-flash-tts"

# Giọng dựng sẵn của Gemini (30 giọng); chọn vài giọng đọc tiếng Việt rõ.
VOICES: dict[str, str] = {
    "Kore": "nữ · chắc, rõ", "Aoede": "nữ · nhẹ nhàng", "Leda": "nữ · trẻ trung", "Zephyr": "nữ · tươi sáng",
    "Puck": "nam · vui, hoạt bát", "Charon": "nam · điềm đạm", "Orus": "nam · chắc giọng", "Fenrir": "nam · sôi nổi",
}
DEFAULT_VOICES = {"Minh": "Puck", "Lan": "Kore", "narrator": "Kore"}
STYLE_HINTS = {
    "dialogue": "trò chuyện tự nhiên, thân thiện, nhịp vừa phải như một chương trình podcast",
    "narration": "kể lại rõ ràng, ấm áp, nhịp vừa phải, nhấn nhá ở ý quan trọng",
}


class AudioError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ------------------------------------------------------------------ kịch bản → lời đọc

_TURN = re.compile(r"^\s*[*_]*\s*(Minh|Lan)\s*[*_]*\s*[:：]\s*[*_]*\s*(.*)$", re.IGNORECASE)
_CITE = re.compile(r"\s*\[\s*\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*\s*\]")
_MARKUP = re.compile(r"[*_`#>]+")


def spoken(text: str) -> str:
    """Chữ để đọc thành tiếng: bỏ trích dẫn [số], ký hiệu Markdown, đường link; gộp khoảng trắng."""
    text = _CITE.sub("", text)
    text = re.sub(r"https?://\S+", "", text)
    text = _MARKUP.sub("", text)
    return " ".join(text.split()).strip()


def parse_turns(script: str, style: str) -> list[tuple[str | None, str]]:
    """[(người nói, lời)] - "Một người đọc": mỗi đoạn văn một lượt, người nói None."""
    if style != "dialogue":
        paras = [spoken(p) for p in re.split(r"\n\s*\n", script)]
        return [(None, p) for p in paras if p]
    turns: list[tuple[str | None, str]] = []
    for line in script.splitlines():
        if not line.strip():
            continue
        m = _TURN.match(line)
        if m:
            name = HOSTS[0] if m.group(1).lower() == "minh" else HOSTS[1]
            text = spoken(m.group(2))
            if text:
                turns.append((name, text))
        elif turns:  # dòng tiếp của lượt trước
            extra = spoken(line)
            if extra:
                turns[-1] = (turns[-1][0], f"{turns[-1][1]} {extra}")
        else:
            text = spoken(line)
            if text:
                turns.append((HOSTS[0], text))
    return turns


def batches(turns: list[tuple[str | None, str]], limit: int = MAX_CHARS_PER_CALL) -> list[list[tuple[str | None, str]]]:
    """Chia lượt lời thành các đợt gọi <= limit ký tự (không cắt giữa một lượt, trừ lượt quá dài thì cắt theo câu)."""
    out: list[list[tuple[str | None, str]]] = []
    cur: list[tuple[str | None, str]] = []
    used = 0
    for who, text in turns:
        pieces = [text] if len(text) <= limit else _split_sentences(text, limit)
        for piece in pieces:
            if cur and used + len(piece) > limit:
                out.append(cur)
                cur, used = [], 0
            cur.append((who, piece))
            used += len(piece)
    if cur:
        out.append(cur)
    return out


def _split_sentences(text: str, limit: int) -> list[str]:
    parts, cur = [], ""
    for sent in re.split(r"(?<=[.!?…])\s+", text):
        if cur and len(cur) + len(sent) + 1 > limit:
            parts.append(cur)
            cur = ""
        cur = f"{cur} {sent}".strip()
    if cur:
        parts.append(cur)
    return parts


# ------------------------------------------------------------------ gọi Gemini TTS


def request_body(model: str, batch: list[tuple[str | None, str]], style: str, voices: dict[str, str]) -> dict:
    hint = STYLE_HINTS.get(style, STYLE_HINTS["narration"])
    if style == "dialogue":
        content = [{"type": "text", "text": text,
                    "annotations": [{"type": "speech_metadata", "speaker": who or HOSTS[0], "style": hint}]}
                   for who, text in batch]
        speech = {"speakers": [{"speaker": h, "voice": voices.get(h) or DEFAULT_VOICES[h]} for h in HOSTS]}
    else:
        content = [{"type": "text", "text": "\n\n".join(text for _, text in batch),
                    "annotations": [{"type": "speech_metadata", "style": hint}]}]
        speech = [{"voice": voices.get("narrator") or DEFAULT_VOICES["narrator"]}]
    return {
        "model": model,
        "input": [{"type": "user_input", "content": content}],
        "response_format": {"type": "audio", "mime_type": "audio/l16", "sample_rate": SAMPLE_RATE},
        "generation_config": {"speech_config": speech},
    }


def _pcm(raw: bytes) -> bytes:
    """Bỏ phần đầu WAV (RIFF) nếu hãng trả WAV thay vì PCM thô."""
    if raw[:4] == b"RIFF" and b"data" in raw[:128]:
        i = raw.index(b"data", 12)
        return raw[i + 8:]
    return raw


def audio_from_response(data: dict) -> bytes:
    """PCM trong steps[] (type "model_output") → content[] (type "audio") → data (base64).

    Tài liệu lấy mục audio CUỐI. Phòng khi hãng trả nhiều mục: mục cuối dài hơn tổng các mục trước = bản cộng dồn (lấy
    mục cuối); không thì ghép các mục theo thứ tự."""
    items = [c for s in data.get("steps") or [] if isinstance(s, dict) and s.get("type") == "model_output"
             for c in s.get("content") or [] if isinstance(c, dict) and c.get("type") == "audio" and c.get("data")]
    chunks = [_pcm(base64.b64decode(c["data"])) for c in items]
    if not chunks:
        raise AudioError("no_audio", "Gemini không trả về âm thanh. Hãy thử lại.")
    if len(chunks) == 1 or len(chunks[-1]) >= sum(len(c) for c in chunks[:-1]):
        return chunks[-1]
    return b"".join(chunks)


def _usage(data: dict) -> tuple[int, int]:
    u = data.get("usage") or data.get("usage_metadata") or {}
    if not isinstance(u, dict):
        return 0, 0
    def pick(*names: str) -> int:
        for n in names:
            v = u.get(n)
            if isinstance(v, (int, float)):
                return int(v)
        return 0
    return (pick("total_input_tokens", "input_tokens", "prompt_token_count", "promptTokenCount"),
            pick("total_output_tokens", "output_tokens", "candidates_token_count", "candidatesTokenCount"))


def _error(resp: httpx.Response) -> AudioError:
    try:
        detail = resp.json()
        detail = detail[0] if isinstance(detail, list) and detail else detail
        msg = str((detail.get("error") or {}).get("message") or "")
    except (ValueError, AttributeError):
        msg = ""
    if resp.status_code in (401, 403):
        return AudioError("auth", "Google Gemini từ chối API key. Kiểm tra lại key ở Cài đặt → AI & API key "
                                  "(key Gemini thường bắt đầu bằng AIza).")
    if resp.status_code == 429:
        return AudioError("rate_limit", "Gemini đang giới hạn số lần gọi (hết hạn mức tạm thời). Hãy thử lại sau ít phút.")
    if resp.status_code == 404:
        return AudioError("unknown_model", "Gemini chưa có model đọc giọng này cho key của bạn.")
    return AudioError("tts_failed", f"Gemini không đọc được thành giọng nói (HTTP {resp.status_code}). {msg[:200]}".strip())


async def synthesize(api_key: str, base_url: str, model: str, script_batches: list[list[tuple[str | None, str]]],
                     style: str, voices: dict[str, str],
                     on_progress: Callable[[int, int], Awaitable[None]] | None = None,
                     transport: httpx.AsyncBaseTransport | None = None) -> tuple[bytes, int, int]:
    """Đọc từng đợt (song song tối đa CONCURRENCY), ghép PCM theo thứ tự. Trả về (pcm, token vào, token ra)."""
    total = len(script_batches)
    results: list[bytes] = [b""] * total
    tokens = [0, 0]
    done = 0
    sem = asyncio.Semaphore(CONCURRENCY)
    url = base_url.rstrip("/") + API_URL

    async with httpx.AsyncClient(timeout=TIMEOUT, transport=transport) as client:
        async def one(i: int, batch: list[tuple[str | None, str]]) -> None:
            nonlocal done
            async with sem:
                body = request_body(model, batch, style, voices)
                for attempt in range(RETRIES + 1):
                    try:
                        resp = await client.post(url, headers={"x-goog-api-key": api_key}, json=body)
                    except httpx.HTTPError as exc:
                        if attempt == RETRIES:
                            raise AudioError("connection", "Không kết nối được tới Google Gemini. Kiểm tra mạng rồi thử lại.") from exc
                        await asyncio.sleep(2 ** attempt)
                        continue
                    if resp.status_code in (429, 500, 502, 503, 504) and attempt < RETRIES:
                        wait = resp.headers.get("retry-after")
                        await asyncio.sleep(min(30.0, float(wait)) if wait and wait.isdigit() else 2 ** (attempt + 1))
                        continue
                    if resp.status_code != 200:
                        raise _error(resp)
                    data = resp.json()
                    results[i] = audio_from_response(data)
                    t_in, t_out = _usage(data)
                    tokens[0] += t_in or sum(max(1, len(t) // 3) for _, t in batch)
                    tokens[1] += t_out or int(len(results[i]) / 2 / SAMPLE_RATE * AUDIO_TOKENS_PER_SECOND)
                    break
            done += 1
            if on_progress:
                await on_progress(done, total)

        try:
            async with asyncio.TaskGroup() as tg:
                for i, b in enumerate(script_batches):
                    tg.create_task(one(i, b))
        except* AudioError as group:
            raise group.exceptions[0] from None
    return b"".join(results), tokens[0], tokens[1]


def encode_mp3(pcm: bytes) -> bytes:
    import lameenc

    enc = lameenc.Encoder()
    enc.set_bit_rate(BITRATE_KBPS)
    enc.set_in_sample_rate(SAMPLE_RATE)
    enc.set_channels(1)
    enc.set_quality(2)
    return bytes(enc.encode(pcm)) + bytes(enc.flush())


def seconds(pcm: bytes) -> float:
    return len(pcm) / 2 / SAMPLE_RATE


def cost(model: str, input_tokens: int, output_tokens: int, today: dt.date | None = None) -> float:
    p_in, p_out = TTS_MODELS[model].price(today)
    return round((input_tokens * p_in + output_tokens * p_out) / 1_000_000, 6)


def estimate(model: str, minutes: int, today: dt.date | None = None) -> float:
    """Ước tính tiền đọc giọng cho `minutes` phút (chưa gồm bước AI viết kịch bản)."""
    words = minutes * WORDS_PER_MINUTE
    return cost(model, words * 2, minutes * 60 * AUDIO_TOKENS_PER_SECOND, today)


def audio_path(notebook_id: str, note_id: str) -> Path:
    return settings.uploads_dir / notebook_id / "audio" / f"{note_id}.mp3"
