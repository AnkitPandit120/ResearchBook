import type { ProviderSettings } from "../api/types";
import { t } from "../i18n";

// Phân theo API mà ResearchBook gọi. Perplexity dùng Orchestrator, MAI dùng riêng /mai/v1.
const multiVendor = new Set(["openrouter", "groq", "commandcode", "perplexity", "cerebras", "nvidia", "together"]);

export function providerGroups<T>(items: T[], identify: (item: T) => string, isCustom: (item: T) => boolean) {
  const direct: T[] = [];
  const platforms: T[] = [];
  const custom: T[] = [];
  for (const item of items) {
    if (isCustom(item)) custom.push(item);
    else if (multiVendor.has(identify(item))) platforms.push(item);
    else direct.push(item);
  }
  return [
    { id: "direct", title: t("Hãng phát triển AI"), items: direct },
    { id: "platforms", title: t("Nền tảng đa hãng"), items: platforms },
    { id: "custom", title: t("Nhà cung cấp tuỳ chỉnh"), items: custom },
  ].filter((group) => group.items.length);
}

// Chỉ những model có thể chọn trong notebook mới thuộc nhóm đang dùng.
export function settingsProviderGroups(providers: ProviderSettings[]) {
  const groups = providerGroups(providers, (p) => p.id, (p) => !!p.custom_kind);
  const active = (p: ProviderSettings) =>
    p.has_key && p.available && p.enabled !== false && !!(p.selected_models?.length || p.selected_model);
  return [
    ...groups.map((g) => ({ ...g, active: true, items: g.items.filter(active) })),
    ...groups.map((g) => ({
      ...g,
      active: false,
      items: g.items.filter((p) => !active(p)).sort((a, b) => Number(b.has_key) - Number(a.has_key)),
    })),
  ].filter((group) => group.items.length);
}
