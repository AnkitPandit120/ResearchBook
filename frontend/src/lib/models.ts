import type { ModelOption, ModelsResponse, ReasoningLevel } from "../api/types";
import { N } from "../i18n";

export const LEVELS: ReasoningLevel[] = ["off", "low", "medium", "high"];

/** Tên từng mức suy luận (dịch lúc hiển thị bằng t()). */
export const LEVEL_LABEL: Record<ReasoningLevel, string> = {
  off: N("Tức thì"),
  low: N("Thấp"),
  medium: N("Vừa||mức suy luận"),
  high: N("Cao"),
};

/** Mô tả ngắn từng mức suy luận (dịch lúc hiển thị bằng t()). */
export const LEVEL_HINT: Record<ReasoningLevel, string> = {
  off: N("Trả lời ngay, rẻ nhất"),
  low: N("Suy nghĩ ngắn"),
  medium: N("Cân bằng"),
  high: N("Suy nghĩ kỹ, chậm và tốn token hơn"),
};

/** Mức gần nhất trong số mức model cho phép (hoà -> mức thấp hơn), giống backend. */
export function nearestLevel(
  requested: ReasoningLevel | null | undefined,
  allowed: ReasoningLevel[],
): ReasoningLevel | null {
  if (!allowed.length) return null;
  if (!requested) return null;
  if (allowed.includes(requested)) return requested;
  const r = LEVELS.indexOf(requested);
  return [...allowed].sort((a, b) => {
    const da = Math.abs(LEVELS.indexOf(a) - r);
    const db = Math.abs(LEVELS.indexOf(b) - r);
    return da - db || LEVELS.indexOf(a) - LEVELS.indexOf(b);
  })[0];
}

/** Các mức suy luận model cho phép, theo thứ tự Tức thì -> Cao (rỗng nếu không hỗ trợ). */
export function allowedLevels(model: ModelOption | undefined): ReasoningLevel[] {
  if (!model?.supports_reasoning) return [];
  return LEVELS.filter((lv) => model.reasoning_levels.includes(lv));
}

/** Mức suy luận sẽ dùng cho model (null nếu model không hỗ trợ). */
export function effectiveLevel(
  model: ModelOption | undefined,
  requested: ReasoningLevel | null | undefined,
): ReasoningLevel | null {
  if (!model || !model.supports_reasoning || !model.reasoning_levels.length) return null;
  return nearestLevel(requested, model.reasoning_levels) ?? model.default_reasoning ?? model.reasoning_levels[0];
}

/** Model theo id, hoặc model mặc định nếu id không còn dùng được. */
export function resolveModel(
  data: ModelsResponse | undefined,
  id: string | null | undefined,
  fallback: "chat" | "studio" = "chat",
): ModelOption | undefined {
  if (!data) return undefined;
  const byId = id ? data.models.find((m) => m.id === id) : undefined;
  if (byId) return byId;
  const def = fallback === "studio" ? data.studio_default_model : data.default_model;
  return data.models.find((m) => m.id === def) ?? data.models[0];
}

export function formatTokens(n: number | null | undefined): string {
  if (n == null) return "?";
  if (n >= 1_000_000) return `${+(n / 1_000_000).toFixed(n % 1_000_000 ? 2 : 0)}M`;
  if (n >= 1_000) return `${Math.round(n / 1_000)}K`;
  return String(n);
}

/** Giá USD mỗi 1M token: $0.30, $1.32, $0.075. */
export function formatPrice(v: number): string {
  const s = v.toFixed(3);
  return `$${s.endsWith("0") ? v.toFixed(2) : s}`;
}
