"""Studio → Tóm tắt âm thanh (kiểu podcast): AI viết kịch bản nói từ nguồn, Gemini đọc thành giọng, nén MP3.

1. Kịch bản: chạy như mọi tác vụ Studio (prompts.audio_instructions) - "Trò chuyện" giữa hai người dẫn (nam dẫn dắt,
   nữ giải thích; tên theo ngôn ngữ đầu ra: Minh / Lan, James / Emma, Hugo / Léa, 小明 / 小雅, Carlos / Lucía,
   Jonas / Lena), hoặc
   "Một người đọc"; độ dài theo số phút (~150 từ / phút; tiếng Trung tính theo chữ Hán: ~250 chữ / phút). Trích dẫn [số] giữ trong kịch bản (bấm được khi đọc) nhưng bị bỏ khi đọc thành tiếng.
   Giọng chọn theo VAI ("Minh" = người dẫn nam, "Lan" = người giải thích nữ, "narrator" = một người đọc - giữ tên khoá
   cũ để ghi chú / tuỳ chọn đã lưu vẫn đúng), nên đổi ngôn ngữ không phải chọn lại giọng. Giọng dựng sẵn của Gemini
   đọc được nhiều thứ tiếng (Việt, Anh, Pháp, Trung, Tây Ban Nha, Đức... - tự nhận ngôn ngữ của chữ): chỉ dẫn giọng đọc
   (STYLE_HINTS) viết bằng chính ngôn ngữ đó. Tên người nói gửi cho Gemini luôn là chữ Latin không dấu (SPEAKER_IDS:
   "Xiaoming" thay cho "小明") cho chắc khớp cấu hình nhiều giọng.
2. Đọc: Gemini 3.8 Flash TTS / Flash-Lite TTS qua Interactions API (POST /v1beta/interactions, tài liệu "Speech
   generation" của Google AI Studio, 12/2026): tối đa 2 giọng một lần gọi, 8.192 token vào, ~11 phút âm thanh ra; trả
   PCM 16-bit mono 24 kHz. Kịch bản chia thành các đợt ~2.500 ký tự (ngắt ở ranh giới lượt lời), gọi song song có giới
   hạn, ghép PCM theo đúng thứ tự. Tiếng Trung: mỗi chữ Hán ~ một âm tiết (đọc lâu hơn một chữ cái nhiều) nên mỗi
   đợt chỉ ~1.000 chữ (CHARS_PER_CALL), để không vượt giới hạn ~11 phút âm thanh của một lần gọi.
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
import unicodedata
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from ..config import settings
from ..i18n import N_, tr

log = logging.getLogger("researchbook.studio.audio")

API_URL = "/v1beta/interactions"
SAMPLE_RATE = 24_000
BITRATE_KBPS = 64
AUDIO_TOKENS_PER_SECOND = 25
WORDS_PER_MINUTE = 150
# Tiếng Trung không cách từ: độ dài kịch bản tính theo chữ Hán (giọng đọc podcast ~220-260 chữ / phút).
ZH_CHARS_PER_MINUTE = 250
LENGTHS = (2, 5, 10)
MAX_CHARS_PER_CALL = 2_500
# Số ký tự mỗi đợt theo ngôn ngữ (mặc định MAX_CHARS_PER_CALL ~ 2-3 phút âm thanh với chữ Latin).
CHARS_PER_CALL: dict[str, int] = {"zh": 1_000}
CONCURRENCY = 3
RETRIES = 3
TIMEOUT = 240
# Vai người dẫn (khoá giọng trong tuỳ chọn / meta ghi chú): vai 0 = nam, dẫn dắt; vai 1 = nữ, giải thích.
HOSTS = ("Minh", "Lan")
# Tên người dẫn theo ngôn ngữ đầu ra (thứ tự như HOSTS).
HOST_NAMES: dict[str, tuple[str, str]] = {
    "vi": ("Minh", "Lan"),
    "en": ("James", "Emma"),
    "fr": ("Hugo", "Léa"),  # i18n-ignore: tên người trong kịch bản
    "zh": ("小明", "小雅"),
    "es": ("Carlos", "Lucía"),  # i18n-ignore: tên người trong kịch bản
    "de": ("Jonas", "Lena"),
}
# Tên người nói gửi cho Gemini khi tên trong kịch bản không viết bằng chữ Latin (mặc định: tên bỏ dấu, "Lea").
SPEAKER_IDS: dict[str, tuple[str, str]] = {"zh": ("Xiaoming", "Xiaoya")}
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


TTS_MODELS: dict[str, TtsModel] = {  # hint: dịch lúc trả về bằng tr()
    "gemini-3.8-flash-tts": TtsModel("gemini-3.8-flash-tts", "Gemini 3.8 Flash TTS", N_("Tự nhiên, biểu cảm nhất"),
                                     (0.50, 9.00), (1.00, 18.00)),
    "gemini-3.8-flash-lite-tts": TtsModel("gemini-3.8-flash-lite-tts", "Gemini 3.8 Flash-Lite TTS", N_("Nhanh, rẻ hơn"),
                                          (0.50, 6.00), (1.00, 12.00)),
}
DEFAULT_MODEL = "gemini-3.8-flash-tts"

# Giọng dựng sẵn của Gemini (30 giọng); chọn vài giọng đọc tiếng Việt rõ. Mô tả: dịch lúc trả về bằng tr().
VOICES: dict[str, str] = {
    "Kore": N_("nữ · chắc, rõ"), "Aoede": N_("nữ · nhẹ nhàng"), "Leda": N_("nữ · trẻ trung"),
    "Zephyr": N_("nữ · tươi sáng"), "Puck": N_("nam · vui, hoạt bát"), "Charon": N_("nam · điềm đạm"),
    "Orus": N_("nam · chắc giọng"), "Fenrir": N_("nam · sôi nổi"),
}
DEFAULT_VOICES = {"Minh": "Puck", "Lan": "Kore", "narrator": "Kore"}
# Chỉ dẫn giọng đọc gửi cho Gemini TTS (prompt, không phải chữ giao diện), viết bằng chính ngôn ngữ của kịch bản.
STYLE_HINTS: dict[str, dict[str, str]] = {  # i18n-ignore
    "vi": {
        "dialogue": "trò chuyện tự nhiên, thân thiện, nhịp vừa phải như một chương trình podcast",  # i18n-ignore
        "narration": "kể lại rõ ràng, ấm áp, nhịp vừa phải, nhấn nhá ở ý quan trọng",  # i18n-ignore
    },
    "en": {
        "dialogue": "a natural, friendly podcast conversation in clear English, relaxed and at a moderate pace",
        "narration": "clear, warm storytelling in clear English at a moderate pace, stressing the key points",
    },
    "fr": {
        "dialogue": "une conversation de podcast naturelle et chaleureuse, en français standard, au rythme posé",  # i18n-ignore
        # i18n-ignore
        "narration": "un récit clair et chaleureux, en français standard, au rythme posé, en appuyant sur les idées "
                     "importantes",
    },
    "zh": {
        "dialogue": "用标准普通话进行自然、亲切的播客对话，语气轻松，语速适中",
        "narration": "用标准普通话清晰、温暖地讲述，语速适中，重点处稍作强调",
    },
    "es": {
        # i18n-ignore
        "dialogue": "una conversación de pódcast natural y cercana, en español neutro, relajada y a un ritmo moderado",
        # i18n-ignore
        "narration": "un relato claro y cálido, en español neutro, a un ritmo moderado, destacando las ideas clave",
    },
    "de": {
        # i18n-ignore
        "dialogue": "ein natürliches, freundliches Podcast-Gespräch auf Hochdeutsch, locker und in ruhigem Tempo",
        # i18n-ignore
        "narration": "eine klare, warme Erzählung auf Hochdeutsch, in ruhigem Tempo, wichtige Gedanken leicht betont",
    },
}


class AudioError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ------------------------------------------------------------------ kịch bản → lời đọc

def _fold(name: str) -> str:
    """"Léa" -> "lea": so khớp tên người nói không phân biệt dấu / hoa thường (AI có thể viết "Lea", "LÉA")."""
    return "".join(ch for ch in unicodedata.normalize("NFD", name) if not unicodedata.combining(ch)).lower()

# Tên người nói (mọi ngôn ngữ, có dấu hoặc không) -> vai (0 / 1).
_ROLE_OF = {_fold(n): i for names in HOST_NAMES.values() for i, n in enumerate(names)}
_NAMES = "|".join(sorted({re.escape(n) for names in HOST_NAMES.values() for n in names}
                         | {re.escape(_fold(n)) for names in HOST_NAMES.values() for n in names}, key=len, reverse=True))
_TURN = re.compile(rf"^\s*[*_]*\s*({_NAMES})\s*[*_]*\s*[:：]\s*[*_]*\s*(.*)$", re.IGNORECASE)
_CITE = re.compile(r"\s*\[\s*\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*\s*\]")
_MARKUP = re.compile(r"[*_`#>]+")


def spoken(text: str) -> str:
    """Chữ để đọc thành tiếng: bỏ trích dẫn [số], ký hiệu Markdown, đường link; gộp khoảng trắng."""
    text = _CITE.sub("", text)
    text = re.sub(r"https?://\S+", "", text)
    text = _MARKUP.sub("", text)
    return " ".join(text.split()).strip()


def parse_turns(script: str, style: str) -> list[tuple[str | None, str]]:
    """[(vai người nói, lời)] - vai là khoá trong HOSTS ("Minh" / "Lan") dù kịch bản viết bằng tiếng nào ("James:",
    "Léa:"...). "Một người đọc": mỗi đoạn văn một lượt, người nói None."""
    if style != "dialogue":
        paras = [spoken(p) for p in re.split(r"\n\s*\n", script)]
        return [(None, p) for p in paras if p]
    turns: list[tuple[str | None, str]] = []
    for line in script.splitlines():
        if not line.strip():
            continue
        m = _TURN.match(line)
        if m:
            name = HOSTS[_ROLE_OF.get(_fold(m.group(1)), 0)]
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


def call_limit(lang: str | None) -> int:
    """Số ký tự tối đa mỗi đợt gọi TTS cho kịch bản viết bằng tiếng lang."""
    return CHARS_PER_CALL.get(lang or "", MAX_CHARS_PER_CALL)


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
    # Câu tiếng Trung kết thúc bằng dấu toàn khổ (。！？), không có dấu cách sau.
    for sent in re.split(r"(?<=[.!?…])\s+|(?<=[。！？；])", text):
        if not sent:
            continue
        if cur and len(cur) + len(sent) + 1 > limit:
            parts.append(cur)
            cur = ""
        # Câu tiếng Trung nối liền, không thêm dấu cách.
        cur = f"{cur}{sent}" if cur.endswith(("。", "！", "？", "；")) else f"{cur} {sent}".strip()
    if cur:
        parts.append(cur)
    return parts


# ------------------------------------------------------------------ gọi Gemini TTS


def script_lang(script: str) -> str:
    """Ngôn ngữ của kịch bản đã lưu (ghi chú cũ chưa ghi meta "lang"), đoán theo tên người dẫn; bài "Một người đọc"
    (không có tên) thì đoán theo chữ. Mặc định tiếng Việt."""
    from ..services.langdetect import detect  # noqa: PLC0415

    counts = {lang: 0 for lang in HOST_NAMES}
    for line in script.splitlines():
        m = _TURN.match(line)
        if m:
            for lang, names in HOST_NAMES.items():
                if _fold(m.group(1)) in {_fold(n) for n in names}:
                    counts[lang] += 1
    best = max(counts, key=counts.get)
    if counts[best]:
        return best
    found = detect(script[:4_000])
    return found if found in HOST_NAMES else "vi"

def speaker_id(role: str, lang: str | None) -> str:
    """Tên người nói gửi cho Gemini (theo ngôn ngữ, không dấu cho chắc: "Lea"). Tên gợi đúng giọng / quốc tịch hơn
    là dùng tên vai tiếng Việt cho kịch bản tiếng Anh, tiếng Pháp."""
    i = HOSTS.index(role) if role in HOSTS else 0
    if lang in SPEAKER_IDS:
        return SPEAKER_IDS[lang][i]
    names = HOST_NAMES.get(lang or "vi", HOST_NAMES["vi"])
    return _fold(names[i]).capitalize()

def request_body(model: str, batch: list[tuple[str | None, str]], style: str, voices: dict[str, str],
                 lang: str | None = None) -> dict:
    hints = STYLE_HINTS.get(lang or "vi", STYLE_HINTS["vi"])
    hint = hints.get(style, hints["narration"])
    if style == "dialogue":
        content = [{"type": "text", "text": text,
                    "annotations": [{"type": "speech_metadata", "speaker": speaker_id(who or HOSTS[0], lang),
                                     "style": hint}]}
                   for who, text in batch]
        speech = {"speakers": [{"speaker": speaker_id(h, lang), "voice": voices.get(h) or DEFAULT_VOICES[h]}
                               for h in HOSTS]}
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
        raise AudioError("no_audio", tr("Gemini không trả về âm thanh. Hãy thử lại."))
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
        return AudioError("auth", tr("Google Gemini từ chối API key. Kiểm tra lại key ở Cài đặt → AI & API key "
                                     "(key Gemini thường bắt đầu bằng AIza)."))
    if resp.status_code == 429:
        return AudioError("rate_limit",
                          tr("Gemini đang giới hạn số lần gọi (hết hạn mức tạm thời). Hãy thử lại sau ít phút."))
    if resp.status_code == 404:
        return AudioError("unknown_model", tr("Gemini chưa có model đọc giọng này cho key của bạn."))
    return AudioError("tts_failed", (tr("Gemini không đọc được thành giọng nói (HTTP {code}).", code=resp.status_code)
                                     + f" {msg[:200]}").strip())


async def synthesize(api_key: str, base_url: str, model: str, script_batches: list[list[tuple[str | None, str]]],
                     style: str, voices: dict[str, str],
                     on_progress: Callable[[int, int], Awaitable[None]] | None = None,
                     transport: httpx.AsyncBaseTransport | None = None,
                     lang: str | None = None) -> tuple[bytes, int, int]:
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
                body = request_body(model, batch, style, voices, lang)
                for attempt in range(RETRIES + 1):
                    try:
                        resp = await client.post(url, headers={"x-goog-api-key": api_key}, json=body)
                    except httpx.HTTPError as exc:
                        if attempt == RETRIES:
                            raise AudioError("connection", tr("Không kết nối được tới Google Gemini. Kiểm tra mạng "
                                                              "rồi thử lại.")) from exc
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
