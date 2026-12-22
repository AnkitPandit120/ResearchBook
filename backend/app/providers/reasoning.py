"""map_reasoning(): đổi mức suy luận thống nhất (Tức thì/Thấp/Vừa/Cao) sang tham số riêng của
từng nhà cung cấp. Tra theo tài liệu chính thức tháng 11/2026:

OpenAI - Responses API: reasoning.effort  (none | minimal | low | medium | high | xhigh | max)
    + reasoning.summary = "auto" để nhận tóm tắt suy luận (event
    response.reasoning_summary_text.delta). Model nào hỗ trợ mức nào là khác nhau
    (vd. GPT-6.1 Sol không có "none") -> models.json khai báo reasoning_levels.

Anthropic - Messages API (anthropic-version 2026-10-21):
    thinking = {"type": "adaptive", "display": "summarized"} + output_config.effort
    (low | medium | high | xhigh | max). Tắt suy luận khác nhau theo model:
      - "disabled"      -> {"type": "disabled"}       (Claude Haiku 5.5, Opus 5, Opus 4.8...)
      - "between_tools" -> {"type": "between_tools"}  (Claude Sonnet 5.5 - "disabled" bị 400)
      - "omit"          -> không gửi thinking         (model mặc định không suy luận)
      - Claude Opus 5.6 / 5.5, Sonnet 5.6, Fable: không tắt được -> models.json không cho mức "off".
    Model cũ (Haiku 4.5...): số nguyên = {"type": "enabled", "budget_tokens": N}.

Gemini - generationConfig.thinkingConfig:
    thinkingLevel (minimal | low | medium | high | xhigh) cho Gemini 3.x / 4;
    "minimal" là mức thấp nhất ("gần như không suy nghĩ"); Gemini 4 và 3.8 Flash không có
    minimal -> không cho mức "off". Gemini 2.5: số nguyên = thinkingBudget (0 = tắt).
    includeThoughts = true để nhận tóm tắt suy luận (part.thought = true).

DeepSeek - Chat Completions: suy luận BẬT mặc định. Tắt: thinking = {"type": "disabled"};
    còn lại reasoning_effort (low | high | max; "medium" được DeepSeek coi là high).

Groq - Chat Completions: reasoning_effort (none | low | medium | high, tuỳ model: gpt-oss không
    có "none"). Muốn thấy phần suy luận: gpt-oss dùng include_reasoning = true, model khác dùng
    reasoning_format = "parsed" -> options.groq_reasoning_format trong models.json.

xAI (Grok) - Chat Completions: reasoning_effort (none | low | medium | high | xhigh). Chỉ grok-4.3
    nhận "none"; grok-4.5/4.6/4.7 không tắt được; grok-4.20-* không nhận tham số (models.json
    ghi supports_reasoning = false -> không gửi).

OpenRouter: reasoning = {"effort": none | minimal | low | medium | high | xhigh}; "none" tắt suy
    luận (model có reasoning bắt buộc thì models.json không cho mức "off").

Moonshot AI (Kimi) - dòng K3 luôn suy luận: reasoning_effort low | high | max (không có mức off).
Alibaba Cloud (Qwen) - reasoning_effort (none = tắt) cho qwen4-max / qwen3.8-*; qwen3.7-* dùng
    enable_thinking: models.json ghi native "disabled"/"enabled" -> enable_thinking false/true.
Z.ai (GLM) - thinking = {"type": "enabled"|"disabled"} + reasoning_effort (glm-5.3: low | high |
    max, không tắt được); native "disabled" = tắt.
MiniMax - M3.1-Flash: reasoning_effort low..max (không tắt được); M3: native "disabled" =
    thinking {"type": "disabled"}, "adaptive" = để model tự quyết (M3 bỏ qua reasoning_effort).
Meta (Muse) - luôn suy luận: reasoning_effort minimal | low | medium | high | xhigh | max.
Microsoft AI (MAI) - MAI-Code-2-Flash: reasoning_effort low | medium | high | xhigh | max (không
    tắt được). MAI-Thinking-1 không nhận mức (models.json: supports_reasoning = false).
Command Code (cổng bên thứ 3): models.json không bật mức suy luận (model dùng mặc định của hãng).
Perplexity (Orchestrator API): reasoning_effort none..max, mỗi model nhận một phần -> models.json ghi
    reasoning_map theo model; model không ghi thì không gửi.
Mistral AI: reasoning_effort. Mistral 5 Flash / Nano: low | high | max (luôn suy luận); Large 4: low |
    medium | high; Small 4: none | high.

Model không hỗ trợ suy luận (supports_reasoning = false) -> không gửi tham số nào.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from ..i18n import N_
from .errors import Msg
from .model_info import LEVELS, ModelInfo

# Giá trị mặc định khi models.json không có reasoning_map cho mức đó.
NATIVE_DEFAULTS: dict[str, dict[str, Any]] = {
    "openai": {"off": "none", "low": "low", "medium": "medium", "high": "high"},
    "anthropic": {"off": "disabled", "low": "low", "medium": "medium", "high": "high"},
    "gemini": {"off": "minimal", "low": "low", "medium": "medium", "high": "high"},
    "deepseek": {"off": "disabled", "low": "low", "medium": "high", "high": "max"},
    "cerebras": {"off": "none", "low": "low", "medium": "medium", "high": "high"},
    "groq": {"off": "none", "low": "low", "medium": "medium", "high": "high"},
    "xai": {"off": "none", "low": "low", "medium": "medium", "high": "high"},
    "openrouter": {"off": "none", "low": "low", "medium": "medium", "high": "high"},
    "kimi": {"low": "low", "medium": "high", "high": "max"},
    "qwen": {"off": "none", "low": "low", "medium": "medium", "high": "xhigh"},
    "zai": {"off": "disabled", "low": "low", "medium": "high", "high": "max"},
    "minimax": {"off": "disabled", "low": "low", "medium": "medium", "high": "high"},
    "meta": {"low": "low", "medium": "medium", "high": "high"},
    "mai": {"low": "low", "medium": "medium", "high": "high"},
    "perplexity": {"off": "none", "low": "low", "medium": "medium", "high": "high"},
    "mistral": {"off": "none", "low": "low", "medium": "medium", "high": "high"},
}
DEEPSEEK_EFFORTS = ("disabled", "none", "low", "high", "max")
GROQ_EFFORTS = ("none", "default", "low", "medium", "high")
XAI_EFFORTS = ("none", "low", "medium", "high", "xhigh")
OPENROUTER_EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
KIMI_EFFORTS = ("low", "high", "max")
QWEN_EFFORTS = ("none", "low", "medium", "high", "xhigh", "enabled", "disabled")
ZAI_EFFORTS = ("disabled", "none", "minimal", "low", "medium", "high", "xhigh", "max")
MINIMAX_EFFORTS = ("disabled", "adaptive", "low", "medium", "high", "xhigh", "max")
META_EFFORTS = ("minimal", "low", "medium", "high", "xhigh", "max")
MAI_EFFORTS = ("low", "medium", "high", "xhigh", "max")
PERPLEXITY_EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
MISTRAL_EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")

OPENAI_EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
ANTHROPIC_EFFORTS = ("low", "medium", "high", "xhigh", "max")
ANTHROPIC_MODES = ("disabled", "between_tools", "adaptive", "omit")
ANTHROPIC_MIN_BUDGET = 1024
GEMINI_LEVELS = ("minimal", "low", "medium", "high", "xhigh")
# Anthropic: budget_tokens phải nhỏ hơn max_tokens -> chừa thêm chỗ cho câu trả lời.
ANTHROPIC_BUDGET_ANSWER_ROOM = 4096


@dataclass(frozen=True)
class ReasoningPlan:
    level: str | None                 # mức thực sự dùng; None = model không suy luận
    native: str | int | None = None   # giá trị gửi cho nhà cung cấp
    params: Mapping[str, Any] = field(default_factory=dict)  # gộp (deep merge) vào body
    thoughts: bool = False            # có yêu cầu tóm tắt suy luận không
    min_output_tokens: int | None = None

    @property
    def applied(self) -> bool:
        return bool(self.params)


NO_REASONING = ReasoningPlan(level=None)


def validate_native(provider: str, value: Any) -> str | None:
    """Kiểm tra một giá trị trong reasoning_map. Trả về thông báo lỗi hoặc None nếu hợp lệ."""
    if isinstance(value, bool):
        return Msg(N_("phải là chuỗi hoặc số, không phải true/false"))
    if provider == "openai":
        if value in OPENAI_EFFORTS:
            return None
        return Msg(N_("{provider} chỉ nhận: {allowed}"), provider="OpenAI", allowed=", ".join(OPENAI_EFFORTS))
    if provider == "anthropic":
        if isinstance(value, int):
            return None if value >= ANTHROPIC_MIN_BUDGET else Msg(N_("{field} phải >= {min}"), field="budget_tokens",
                                                                  min=ANTHROPIC_MIN_BUDGET)
        if value in ANTHROPIC_EFFORTS or value in ANTHROPIC_MODES:
            return None
        return Msg(N_("{provider} chỉ nhận: {allowed} hoặc số {field}"), provider="Anthropic",
                   allowed=", ".join(ANTHROPIC_EFFORTS + ANTHROPIC_MODES), field="budget_tokens")
    if provider == "gemini":
        if isinstance(value, int):
            return None if value >= -1 else Msg(N_("{field} phải >= {min}"), field="thinkingBudget", min=-1)
        if value in GEMINI_LEVELS:
            return None
        return Msg(N_("{provider} chỉ nhận: {allowed} hoặc số {field}"), provider="Gemini",
                   allowed=", ".join(GEMINI_LEVELS), field="thinkingBudget")
    for name, allowed in (("deepseek", DEEPSEEK_EFFORTS), ("groq", GROQ_EFFORTS), ("cerebras", ("none", "low", "medium", "high")),
                          ("xai", XAI_EFFORTS), ("openrouter", OPENROUTER_EFFORTS), ("kimi", KIMI_EFFORTS),
                          ("qwen", QWEN_EFFORTS), ("zai", ZAI_EFFORTS), ("minimax", MINIMAX_EFFORTS),
                          ("meta", META_EFFORTS), ("mai", MAI_EFFORTS),
                          ("perplexity", PERPLEXITY_EFFORTS), ("mistral", MISTRAL_EFFORTS)):
        if provider == name:
            return None if value in allowed else Msg(N_("{provider} chỉ nhận: {allowed}"), provider=name,
                                                     allowed=", ".join(allowed))
    return None if isinstance(value, (str, int)) else Msg(N_("phải là chuỗi hoặc số"))


def map_reasoning(provider: str, model: ModelInfo, level: str | None) -> ReasoningPlan:
    """Mức thống nhất -> tham số của nhà cung cấp. Không bao giờ ném lỗi."""
    effective = model.pick_reasoning(level)
    if effective is None:
        return NO_REASONING
    native = model.reasoning_map.get(effective)
    if native is None:
        native = NATIVE_DEFAULTS.get(provider, {}).get(effective, effective)
    show = model.options.get("show_thinking", True) is not False
    builder = _BUILDERS.get(provider)
    if builder is None:
        return ReasoningPlan(level=effective, native=native)
    if provider == "groq":
        params, thoughts, min_out = _groq(native, show, model)
    else:
        params, thoughts, min_out = builder(native, show)
    return ReasoningPlan(effective, native, params, thoughts, min_out)


def _deepseek(native: Any, show: bool):
    if native in ("disabled", "none"):
        return {"thinking": {"type": "disabled"}}, False, None
    # Phần suy luận luôn được DeepSeek trả về (delta.reasoning_content) khi bật.
    return {"thinking": {"type": "enabled"}, "reasoning_effort": native}, True, None


def _groq(native: Any, show: bool, model: ModelInfo):
    params: dict[str, Any] = {"reasoning_effort": native}
    thinks = native != "none"
    fmt = model.options.get("groq_reasoning_format")  # "parsed" cho qwen; gpt-oss: không ghi
    if fmt:
        params["reasoning_format"] = "parsed" if (show and thinks) else "hidden"
    else:
        params["include_reasoning"] = bool(show and thinks)
    return params, show and thinks, None


def _xai(native: Any, show: bool):
    """xAI / Perplexity / Mistral: reasoning_effort, "none" = không suy luận."""
    thinks = native != "none"
    return {"reasoning_effort": native}, show and thinks, None


def _openrouter(native: Any, show: bool):
    if native == "none":
        return {"reasoning": {"effort": "none"}}, False, None
    reasoning: dict[str, Any] = {"effort": native}
    if not show:
        reasoning["exclude"] = True  # vẫn suy luận nhưng không gửi phần suy luận về
    return {"reasoning": reasoning}, show, None


def _effort_only(native: Any, show: bool):
    """Kimi / Meta / MAI: luôn suy luận, chỉ chọn mức (reasoning_effort)."""
    return {"reasoning_effort": native}, show, None

def _qwen(native: Any, show: bool):
    if native in ("enabled", "disabled"):  # qwen3.7-*: bật/tắt bằng enable_thinking
        on = native == "enabled"
        return {"enable_thinking": on}, show and on, None
    return {"reasoning_effort": native}, show and native != "none", None

def _zai(native: Any, show: bool):
    if native in ("disabled", "none"):
        return {"thinking": {"type": "disabled"}}, False, None
    return {"thinking": {"type": "enabled"}, "reasoning_effort": native}, show, None

def _minimax(native: Any, show: bool):
    if native == "disabled":
        return {"thinking": {"type": "disabled"}}, False, None
    if native == "adaptive":  # MiniMax-M3: model tự quyết có suy luận hay không
        return {"thinking": {"type": "adaptive"}}, show, None
    return {"reasoning_effort": native}, show, None


def _openai(native: Any, show: bool):
    reasoning: dict[str, Any] = {"effort": native}
    thoughts = show and native != "none"
    if thoughts:
        reasoning["summary"] = "auto"
    return {"reasoning": reasoning}, thoughts, None


def _anthropic(native: Any, show: bool):
    if isinstance(native, int) and not isinstance(native, bool):
        params = {"thinking": {"type": "enabled", "budget_tokens": native}}
        return params, show, native + ANTHROPIC_BUDGET_ANSWER_ROOM
    if native == "omit":
        return {}, False, None
    if native in ("disabled", "between_tools"):
        # between_tools: không được gửi kèm trường nào khác trong thinking.
        return {"thinking": {"type": native}}, False, None
    thinking: dict[str, Any] = {"type": "adaptive"}
    if show:
        thinking["display"] = "summarized"  # mặc định "omitted" = khối suy luận rỗng
    params: dict[str, Any] = {"thinking": thinking}
    if native != "adaptive":
        params["output_config"] = {"effort": native}
    return params, show, None


def _gemini(native: Any, show: bool):
    config: dict[str, Any] = {}
    if isinstance(native, int) and not isinstance(native, bool):
        config["thinkingBudget"] = native
        thinks = native != 0
    else:
        config["thinkingLevel"] = native
        thinks = native != "minimal"
    thoughts = show and thinks
    if thoughts:
        config["includeThoughts"] = True
    return {"generationConfig": {"thinkingConfig": config}}, thoughts, None


_BUILDERS = {
    "openai": _openai, "anthropic": _anthropic, "gemini": _gemini,
    "deepseek": _deepseek, "groq": _groq, "xai": _xai, "openrouter": _openrouter,
    "kimi": _effort_only, "qwen": _qwen, "zai": _zai, "minimax": _minimax, "meta": _effort_only,
    "mai": _effort_only, "perplexity": _xai, "mistral": _xai, "cerebras": _xai,
}


def deep_merge(target: dict, extra: Mapping[str, Any]) -> dict:
    """Gộp extra vào target (đệ quy với dict lồng nhau). Sửa và trả về target."""
    for key, value in extra.items():
        if isinstance(value, Mapping) and isinstance(target.get(key), dict):
            deep_merge(target[key], value)
        elif isinstance(value, Mapping):
            target[key] = deep_merge({}, value)
        else:
            target[key] = value
    return target


__all__ = ["LEVELS", "NO_REASONING", "ReasoningPlan", "deep_merge", "map_reasoning", "validate_native"]
