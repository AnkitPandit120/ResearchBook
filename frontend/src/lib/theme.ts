import { useEffect, useSyncExternalStore } from "react";

/** light / dark: cố định; system: theo giao diện của thiết bị (đổi theo khi thiết bị đổi). */
export type ThemeChoice = "light" | "dark" | "system";
const KEY = "rb-theme";

function safeGet(): ThemeChoice {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

function prefersDark(): boolean {
  return typeof window !== "undefined" && !!window.matchMedia?.("(prefers-color-scheme: dark)").matches;
}

export function applyTheme(choice: ThemeChoice): void {
  const dark = choice === "dark" || (choice === "system" && prefersDark());
  document.documentElement.classList.toggle("dark", dark);
}

/** Gọi một lần trước khi render để tránh nháy màu. */
export function initTheme(): void {
  applyTheme(safeGet());
}

// Một nguồn trạng thái chung: mọi nút chọn giao diện (trang đầu, notebook, Cài đặt) luôn khớp nhau.
const listeners = new Set<() => void>();
let current: ThemeChoice = typeof window === "undefined" ? "system" : safeGet();

function setChoice(next: ThemeChoice): void {
  current = next;
  try {
    if (next === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, next);
  } catch {
    /* trình duyệt chặn lưu trữ: vẫn đổi được trong phiên */
  }
  applyTheme(next);
  listeners.forEach((l) => l());
}

function subscribe(l: () => void): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}

export function useTheme(): [ThemeChoice, (c: ThemeChoice) => void] {
  const choice = useSyncExternalStore(subscribe, () => current, () => current);

  // Chế độ "Thiết bị": đổi theo ngay khi thiết bị chuyển sáng/tối.
  useEffect(() => {
    if (choice !== "system" || !window.matchMedia) return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => applyTheme("system");
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [choice]);

  return [choice, setChoice];
}
