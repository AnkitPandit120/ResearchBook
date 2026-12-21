import { useSyncExternalStore } from "react";
import { N } from "../i18n";

/**
 * Font chữ của giao diện (menu "Tuỳ chỉnh → Font chữ"). Cả 6 lựa chọn đều hiển thị tốt tiếng Việt:
 *
 * - "default": Literata (đọc: câu trả lời, nguồn, ghi chú) + Inter (giao diện) - mặc định.
 * - "vietnam": Be Vietnam Pro - font thiết kế riêng cho tiếng Việt, dấu rõ, gọn gàng.
 * - "lora":    Lora (đọc, nét mềm kiểu sách) + Be Vietnam Pro (giao diện).
 * - "system":  font của hệ điều hành (Segoe UI trên Windows, San Francisco trên macOS...),
 *              không tải thêm gì.
 * - "times":   Times New Roman (chữ có chân quen thuộc của văn bản, báo cáo) cho cả giao diện lẫn chữ đọc.
 * - "arial":   Arial (không chân, gọn) cho cả giao diện lẫn chữ đọc.
 *   Hai font này có sẵn trên Windows / macOS nên không phải tải (bản quyền thuộc hệ điều hành, không đóng gói);
 *   Linux thiếu thì trình duyệt dùng font cùng kích thước Liberation Serif / Liberation Sans.
 *
 * Áp dụng bằng data-font trên <html> (index.css đổi --font-sans / --font-serif theo giá trị này).
 * Lưu trong trình duyệt (localStorage) và đặt trước khi trang hiển thị (public/theme-init.js).
 * label / hint là câu gốc (N): hiển thị bằng t(o.label), t(o.hint).
 */
export type FontChoice = "default" | "vietnam" | "lora" | "times" | "arial" | "system";
const KEY = "rb-font";

export const FONT_OPTIONS: { key: FontChoice; label: string; hint: string; sample: string }[] = [
  { key: "default", label: "Literata + Inter", hint: N("Mặc định: chữ đọc có chân, giao diện gọn"), sample: "var(--rb-font-literata)" },
  { key: "vietnam", label: "Be Vietnam Pro", hint: N("Thiết kế riêng cho tiếng Việt, dấu rõ"), sample: "var(--rb-font-bevietnam)" },
  { key: "lora", label: "Lora", hint: N("Nét mềm kiểu sách in, dễ đọc lâu"), sample: "var(--rb-font-lora)" },
  { key: "times", label: "Times New Roman", hint: N("Chữ có chân quen thuộc của văn bản, báo cáo"), sample: "var(--rb-font-times)" },
  { key: "arial", label: "Arial", hint: N("Chữ không chân, gọn và quen thuộc"), sample: "var(--rb-font-arial)" },
  { key: "system", label: N("Font hệ thống"), hint: N("Font của máy bạn (Segoe UI, San Francisco...)"), sample: "var(--rb-font-system)" },
];

const VALID = new Set<string>(FONT_OPTIONS.map((o) => o.key));

function safeGet(): FontChoice {
  try {
    const v = localStorage.getItem(KEY);
    return v && VALID.has(v) ? (v as FontChoice) : "default";
  } catch {
    return "default";
  }
}

export function applyFont(choice: FontChoice): void {
  if (choice === "default") document.documentElement.removeAttribute("data-font");
  else document.documentElement.setAttribute("data-font", choice);
}

const listeners = new Set<() => void>();
let current: FontChoice = typeof window === "undefined" ? "default" : safeGet();

function setChoice(next: FontChoice): void {
  current = next;
  try {
    if (next === "default") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, next);
  } catch {
    /* trình duyệt chặn lưu trữ: vẫn đổi được trong phiên */
  }
  applyFont(next);
  listeners.forEach((l) => l());
}

function subscribe(l: () => void): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}

/** Gọi một lần trước khi render (đồng bộ với theme-init.js nếu script đó chưa chạy). */
export function initFont(): void {
  applyFont(safeGet());
}

export function useFont(): [FontChoice, (c: FontChoice) => void] {
  const choice = useSyncExternalStore(subscribe, () => current, () => current);
  return [choice, setChoice];
}
