/**
 * Logo theo dịp lễ trên thiết bị này: công tắc, quốc gia, và hình của hôm nay (quy tắc ở holidays.ts). Lưu trong trình
 * duyệt như giao diện sáng / tối và ngôn ngữ. Có hình để hiện hay không còn tuỳ bộ logo đã cài chưa (AppLogo.tsx).
 */
import { useSyncExternalStore } from "react";
import { useLang } from "../i18n";
import { COUNTRIES, countryOfZone } from "./country.ts";
import { festiveIcon } from "./holidays.ts";

const ENABLED_KEY = "rb-festive-logo"; // "off" = tắt; không có = bật (cài bộ logo là muốn dùng)
const COUNTRY_KEY = "rb-country"; // mã nước đã chọn tay; không có = theo múi giờ của máy

interface Settings {
  enabled: boolean;
  /** Nước người dùng chọn tay; null = theo múi giờ của máy. */
  country: string | null;
}

function load(): Settings {
  try {
    const country = localStorage.getItem(COUNTRY_KEY);
    return {
      enabled: localStorage.getItem(ENABLED_KEY) !== "off",
      country: country && COUNTRIES.includes(country) ? country : null,
    };
  } catch {
    return { enabled: true, country: null };
  }
}

let current: Settings = load();
const listeners = new Set<() => void>();

function update(next: Settings): void {
  current = next;
  try {
    if (next.enabled) localStorage.removeItem(ENABLED_KEY);
    else localStorage.setItem(ENABLED_KEY, "off");
    if (next.country) localStorage.setItem(COUNTRY_KEY, next.country);
    else localStorage.removeItem(COUNTRY_KEY);
  } catch {
    /* trình duyệt chặn lưu trữ: vẫn đổi được trong phiên */
  }
  listeners.forEach((l) => l());
}

export const setFestiveEnabled = (enabled: boolean) => update({ ...current, enabled });
export const setFestiveCountry = (country: string | null) => update({ ...current, country });

function subscribe(l: () => void): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}

// ----- Hôm nay (ngày và múi giờ trên máy người dùng) -----
// App mở qua đêm: hẹn giờ tới nửa đêm. Hẹn giờ có thể trễ khi máy ngủ nên xem lại ít nhất mỗi 5 phút và mỗi lần quay lại
// cửa sổ; ngày chưa đổi thì không vẽ lại gì.
const RECHECK_MS = 5 * 60_000;
const WAKE_EVENTS = ["focus", "pageshow"] as const;

function readClock(): string {
  const now = new Date();
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone ?? "";
  return [now.getFullYear(), now.getMonth() + 1, now.getDate(), zone].join("|");
}

let clock = readClock();
let timer: number | undefined;
const clockListeners = new Set<() => void>();

function tick(): void {
  window.clearTimeout(timer);
  const now = new Date();
  const midnight = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1).getTime();
  timer = window.setTimeout(tick, Math.min(midnight - now.getTime() + 500, RECHECK_MS));
  const next = readClock();
  if (next === clock) return;
  clock = next;
  clockListeners.forEach((l) => l());
}

function subscribeClock(l: () => void): () => void {
  if (clockListeners.size === 0) {
    WAKE_EVENTS.forEach((e) => window.addEventListener(e, tick));
    document.addEventListener("visibilitychange", tick);
  }
  clockListeners.add(l);
  tick();
  return () => {
    clockListeners.delete(l);
    if (clockListeners.size > 0) return;
    window.clearTimeout(timer);
    WAKE_EVENTS.forEach((e) => window.removeEventListener(e, tick));
    document.removeEventListener("visibilitychange", tick);
  };
}

export interface FestiveLogo extends Settings {
  /** Nước đoán từ múi giờ của máy; null = không nhận ra. */
  detected: string | null;
  /** Hình của hôm nay ("00" = ngày thường). */
  icon: string;
}

export function useFestiveLogo(): FestiveLogo {
  const settings = useSyncExternalStore(subscribe, () => current, () => current);
  const now = useSyncExternalStore(subscribeClock, () => clock, () => clock);
  const [y, m, d, zone] = now.split("|");
  const detected = countryOfZone(zone, useLang());
  const icon = festiveIcon({ y: Number(y), m: Number(m), d: Number(d) }, settings.country ?? detected);
  return { ...settings, detected, icon };
}
