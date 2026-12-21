/** Phím tắt: các trang / cột nghe những sự kiện này (GlobalShortcuts trong components/common/Shortcuts.tsx phát ra). */
export const EV_NEW_NOTEBOOK = "rb-new-notebook";
export const EV_ADD_SOURCE = "rb-add-source";
export const EV_FOCUS_CHAT = "rb-focus-chat";
export const EV_FOCUS_SOURCE_SEARCH = "rb-focus-source-search";
export const EV_TOGGLE_PANEL = "rb-toggle-panel"; // detail: "sources" | "studio"
export const EV_TEMPLATE_ON_SOURCE = "rb-template-on-source";

/** Đang gõ chữ (ô nhập, vùng soạn thảo): không bắt phím một chữ. */
export function isTyping(target: EventTarget | null): boolean {
  const t = target as HTMLElement | null;
  return !!t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
}

export function fire(name: string, detail?: unknown): void {
  window.dispatchEvent(new CustomEvent(name, { detail }));
}
