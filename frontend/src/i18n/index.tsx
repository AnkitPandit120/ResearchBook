/**
 * Đa ngôn ngữ cho giao diện (Tiếng Việt là ngôn ngữ gốc + English, Français, 中文, Español, Deutsch).
 * Chưa chọn thì theo ngôn ngữ của trình duyệt, không hỗ trợ thì tiếng Anh.
 *
 * Cách dùng (kiểu gettext: CÂU TIẾNG VIỆT chính là khoá, thiếu bản dịch thì hiện tiếng Việt):
 *   t("Tạo notebook")                          -> chuỗi đã dịch
 *   t("{n} nguồn", { n: 3 })                   -> thay {n}; bản dịch có thể chia số ít / số nhiều
 *   tr("Bấm <b>Lưu</b> để giữ {name}", { name: <i>x</i>, b: (c) => <b className="...">{c}</b> })
 *                                              -> ReactNode (thẻ <b>, <i>, <code>, <kbd>, <br/> hoặc thẻ tự đặt)
 *   N("Sáng")                                  -> đánh dấu chuỗi đặt ngoài component (hằng số); dịch lúc hiển thị
 *                                                 bằng t(item.label). N() không dịch, chỉ để công cụ kiểm tra thấy.
 *
 * Bản dịch nằm ở i18n/locales/<mã>.json (chỉ tải ngôn ngữ đang chọn). Kiểm tra thiếu / thừa bản dịch:
 *   py -X utf8 scripts/i18n_check.py
 */
import { Fragment, createElement, useEffect, useRef, useSyncExternalStore, type ReactNode } from "react";
import { matchLang } from "./detect";

export type Lang = "vi" | "en" | "fr" | "zh" | "es" | "de";

export interface LangInfo {
  code: Lang;
  /** Tên ngôn ngữ viết bằng chính ngôn ngữ đó (hiện trong menu chọn). */
  name: string;
  /** Mã vùng cho định dạng ngày, số (Intl). */
  locale: string;
}

// Tên ngôn ngữ luôn viết bằng chính ngôn ngữ đó, không dịch. i18n-ignore (cả khối dưới)
export const LANGS: LangInfo[] = [
  { code: "vi", name: "Tiếng Việt", locale: "vi-VN" }, // i18n-ignore
  { code: "en", name: "English", locale: "en-GB" },
  { code: "fr", name: "Français", locale: "fr-FR" }, // i18n-ignore
  { code: "zh", name: "简体中文", locale: "zh-CN" },
  { code: "es", name: "Español", locale: "es-ES" }, // i18n-ignore
  { code: "de", name: "Deutsch", locale: "de-DE" },
];

const SOURCE_LANG: Lang = "vi";
export const DEFAULT_LANG: Lang = "en";
/** Header gửi kèm mọi request để máy chủ trả thông báo đúng ngôn ngữ (backend/app/i18n.py). */
export const LANG_HEADER = "X-RB-Lang";
const KEY = "rb-lang";

type PluralEntry = Partial<Record<Intl.LDMLPluralRule, string>> & { other: string };
type Catalog = Record<string, string | PluralEntry>;

const loaders: Record<Exclude<Lang, "vi">, () => Promise<{ default: Catalog }>> = {
  en: () => import("./locales/en.json"),
  fr: () => import("./locales/fr.json"),
  zh: () => import("./locales/zh.json"),
  es: () => import("./locales/es.json"),
  de: () => import("./locales/de.json"),
};

function isLang(v: unknown): v is Lang {
  return typeof v === "string" && LANGS.some((l) => l.code === v);
}

function browserLang(): Lang {
  const preferred = navigator.languages?.length ? navigator.languages : [navigator.language ?? ""];
  return matchLang(preferred, LANGS.map((l) => l.code), DEFAULT_LANG);
}

function savedLang(): Lang | null {
  try {
    const v = localStorage.getItem(KEY);
    return isLang(v) ? v : null;
  } catch {
    return null;
  }
}

let current: Lang = SOURCE_LANG;
let catalog: Catalog | null = null;
const listeners = new Set<() => void>();

async function loadCatalog(lang: Lang): Promise<Catalog | null> {
  if (lang === "vi") return null;
  return (await loaders[lang]()).default;
}

function apply(lang: Lang, cat: Catalog | null): void {
  current = lang;
  catalog = cat;
  numCache.clear();
  plural = null;
  if (typeof document !== "undefined") document.documentElement.lang = lang;
}

/** Link có ?lang=en (gửi cho người nước ngoài, chụp màn hình kiểm tra): chọn luôn ngôn ngữ đó rồi bỏ tham số khỏi URL. */
function langFromUrl(): Lang | null {
  try {
    const url = new URL(window.location.href);
    const v = url.searchParams.get("lang");
    if (!v) return null;
    url.searchParams.delete("lang");
    window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash);
    if (!isLang(v)) return null;
    localStorage.setItem(KEY, v);
    return v;
  } catch {
    return null;
  }
}

/** Gọi một lần trước khi render: nạp bản dịch của ngôn ngữ đã chọn hoặc của trình duyệt (tiếng Việt không cần tải gì). */
export async function initLang(): Promise<void> {
  const lang = langFromUrl() ?? savedLang() ?? browserLang();
  try {
    apply(lang, await loadCatalog(lang));
  } catch {
    apply(SOURCE_LANG, null); // không tải được bản dịch: dùng tiếng Việt
  }
}

/** Đổi ngôn ngữ: tải bản dịch rồi vẽ lại toàn bộ giao diện (LangRoot). */
export async function setLang(lang: Lang): Promise<void> {
  if (lang === current) return;
  const cat = await loadCatalog(lang);
  try {
    localStorage.setItem(KEY, lang);
  } catch {
    /* trình duyệt chặn lưu trữ: vẫn đổi được trong phiên */
  }
  apply(lang, cat);
  listeners.forEach((l) => l());
}

export function getLang(): Lang {
  return current;
}

function subscribe(l: () => void): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}

export function useLang(): Lang {
  return useSyncExternalStore(subscribe, () => current, () => current);
}

export function langInfo(lang: Lang = current): LangInfo {
  return LANGS.find((l) => l.code === lang) ?? LANGS[0];
}

/** Mã vùng cho Intl (vd. "fr-FR"). Luôn gọi lúc render, không lưu vào hằng số ngoài component. */
export function locale(): string {
  return langInfo().locale;
}

// ------------------------------------------------------------------ dịch

export type Vars = Record<string, string | number | null | undefined>;

let plural: Intl.PluralRules | null = null;

/**
 * Cùng một chữ tiếng Việt nhưng khác nghĩa (vd. "Tắt" = nút tắt ứng dụng / lựa chọn "không dùng"): thêm ngữ cảnh
 * sau "||" để mỗi nghĩa có bản dịch riêng — t("Tắt||tắt ứng dụng"). Tiếng Việt hiện phần trước "||".
 */
const CONTEXT = "||";

function bare(key: string): string {
  const i = key.indexOf(CONTEXT);
  return i < 0 ? key : key.slice(0, i);
}

function pick(key: string, vars?: Record<string, unknown>): string {
  const entry = catalog?.[key];
  if (entry === undefined || entry === "") return bare(key);
  if (typeof entry === "string") return entry;
  const raw = vars?.n ?? vars?.count;
  const num = typeof raw === "number" ? raw : Number(raw);
  if (!Number.isFinite(num)) return entry.other;
  plural ??= new Intl.PluralRules(locale());
  return entry[plural.select(num)] ?? entry.other;
}

function fill(text: string, vars?: Vars): string {
  if (!vars) return text;
  return text.replace(/\{([A-Za-z0-9_]+)\}/g, (m, name: string) => {
    const v = vars[name];
    return v === undefined || v === null ? m : String(v);
  });
}

/** Dịch một câu tiếng Việt sang ngôn ngữ đang chọn và thay các {biến}. */
export function t(key: string, vars?: Vars): string {
  return fill(pick(key, vars), vars);
}

/** Đánh dấu chuỗi đặt ngoài component để công cụ kiểm tra bản dịch thấy; dịch lúc hiển thị bằng t(). */
export function N<T extends string>(key: T): T {
  return key;
}

export type RichVars = Record<string, ReactNode | ((children: ReactNode) => ReactNode)>;

const DEFAULT_TAGS: Record<string, string> = {
  b: "strong",
  strong: "strong",
  i: "em",
  em: "em",
  code: "code",
  kbd: "kbd",
  u: "u",
};

/**
 * Như t() nhưng trả ReactNode: {biến} có thể là phần tử React, và câu có thể chứa thẻ
 * <b>…</b>, <i>…</i>, <code>…</code>, <kbd>…</kbd>, <br/> hoặc thẻ tự đặt <link>…</link> với
 * vars.link = (children) => <a …>{children}</a>.
 */
export function tr(key: string, vars: RichVars = {}): ReactNode {
  const text = pick(key, vars);
  const tokens = text.split(/(<\/?[A-Za-z0-9]+\s*\/?>|\{[A-Za-z0-9_]+\})/);
  let k = 0;
  const root: { tag: string | null; kids: ReactNode[] } = { tag: null, kids: [] };
  const stack = [root];
  for (const tok of tokens) {
    if (!tok) continue;
    const top = stack[stack.length - 1];
    const ph = /^\{([A-Za-z0-9_]+)\}$/.exec(tok);
    if (ph) {
      const v = vars[ph[1]];
      if (v === undefined || v === null || typeof v === "function") top.kids.push(tok);
      else top.kids.push(createElement(Fragment, { key: k++ }, v as ReactNode));
      continue;
    }
    const tag = /^<(\/?)([A-Za-z0-9]+)\s*(\/?)>$/.exec(tok);
    if (!tag) {
      top.kids.push(tok);
      continue;
    }
    const [, closing, name, selfClosing] = tag;
    if (selfClosing) {
      const render = vars[name];
      if (typeof render === "function") top.kids.push(createElement(Fragment, { key: k++ }, render(null)));
      else if (name === "br") top.kids.push(createElement("br", { key: k++ }));
      continue;
    }
    if (!closing) {
      stack.push({ tag: name, kids: [] });
      continue;
    }
    // Thẻ đóng: gộp phần con vào phần tử của thẻ (thẻ không khớp thì bỏ qua thẻ, giữ chữ).
    if (stack.length > 1 && top.tag === name) {
      stack.pop();
      const parent = stack[stack.length - 1];
      const children = createElement(Fragment, null, ...top.kids);
      const render = vars[name];
      if (typeof render === "function") parent.kids.push(createElement(Fragment, { key: k++ }, render(children)));
      else if (DEFAULT_TAGS[name]) parent.kids.push(createElement(DEFAULT_TAGS[name], { key: k++ }, children));
      else parent.kids.push(createElement(Fragment, { key: k++ }, children));
    }
  }
  // Thẻ mở không có thẻ đóng: trả phần con về cấp cha.
  while (stack.length > 1) {
    const top = stack.pop()!;
    stack[stack.length - 1].kids.push(...top.kids);
  }
  return createElement(Fragment, null, ...root.kids);
}

// ------------------------------------------------------------------ định dạng số, ngày

const numCache = new Map<string, Intl.NumberFormat>();

/** Định dạng số theo ngôn ngữ đang chọn (1.234 / 1,234 / 1 234). */
export function fmtNum(n: number, opts?: Intl.NumberFormatOptions): string {
  const key = opts ? JSON.stringify(opts) : "";
  let f = numCache.get(key);
  if (!f) {
    f = new Intl.NumberFormat(locale(), opts);
    numCache.set(key, f);
  }
  return f.format(n);
}

/** Định dạng ngày giờ theo ngôn ngữ đang chọn. */
export function fmtDate(d: Date | string | number, opts: Intl.DateTimeFormatOptions = { dateStyle: "medium" }): string {
  const date = d instanceof Date ? d : new Date(d);
  return new Intl.DateTimeFormat(locale(), opts).format(date);
}

/**
 * Bọc toàn bộ giao diện: đổi ngôn ngữ thì vẽ lại từ đầu (key = mã ngôn ngữ) và báo các query tải lại để
 * chữ do máy chủ gửi (nhãn, thông báo) cũng đổi theo. Dữ liệu đã tải vẫn giữ trong cache nên không nháy trắng.
 */
export function LangRoot({ children, onChange }: { children: ReactNode; onChange?: () => void }) {
  const lang = useLang();
  const shown = useRef(lang);
  useEffect(() => {
    if (shown.current === lang) return;
    shown.current = lang;
    onChange?.();
  }, [lang, onChange]);
  return createElement(Fragment, { key: lang }, children);
}
