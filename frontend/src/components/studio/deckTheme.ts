import type { DeckTheme, DeckThemeBase, DeckThemeChoice, DeckThemeId } from "../../api/types";
import { N } from "../../i18n";

/**
 * Giao diện Bản trình bày ở giao diện web: 4 mẫu có sẵn (CÙNG màu / phông với backend/app/studio/deck_design.py THEMES -
 * backend/tests/test_studio_deck_design.py kiểm tra hai nơi khớp nhau) + Tuỳ chỉnh (màu AI chọn, lưu trong meta của
 * ghi chú). Dùng để vẽ ô chọn giao diện và bản xem trước slide giống tệp .pptx.
 */

export const DECK_THEME_IDS: DeckThemeId[] = ["clean", "midnight", "editorial", "vivid", "custom"];

export const DECK_THEME_LABELS: Record<DeckThemeId, { label: string; hint: string }> = {
  clean: { label: N("Tinh gọn"), hint: N("Nền trắng, nhấn xanh dương, gọn gàng") },
  midnight: { label: N("Đêm"), hint: N("Nền xanh than, chữ sáng, nhấn xanh ngọc") },
  editorial: { label: N("Tạp chí"), hint: N("Giấy kem, tiêu đề chữ có chân, nhấn đất nung") },
  vivid: { label: N("Rực rỡ"), hint: N("Bìa dải tím hồng, nội dung nền trắng") },
  custom: { label: N("Tuỳ chỉnh"), hint: N("Mô tả giao diện, AI thiết kế theo ý bạn") },
};

export const DECK_PRESETS: Record<DeckThemeBase, DeckTheme> = {
  clean: {
    id: "clean", base: "clean", bg: "FFFFFF", surface: "F4F6FA", title: "0F172A", text: "334155", muted: "64748B",
    line: "E2E8F0", accent: "2563EB", accent2: "0EA5E9", on_accent: "FFFFFF", cover_bg: "FFFFFF", cover_bg2: null,
    cover_title: "0F172A", cover_text: "475569", title_font: "Segoe UI Semibold", body_font: "Segoe UI",
    title_bold: false, rounded: true, name: "",
  },
  midnight: {
    id: "midnight", base: "midnight", bg: "0B1220", surface: "131C2E", title: "F8FAFC", text: "CBD5E1", muted: "8291A8",
    line: "24314B", accent: "22D3EE", accent2: "818CF8", on_accent: "0B1220", cover_bg: "070C18", cover_bg2: "13234A",
    cover_title: "FFFFFF", cover_text: "A5B4CC", title_font: "Segoe UI Semibold", body_font: "Segoe UI",
    title_bold: false, rounded: true, name: "",
  },
  editorial: {
    id: "editorial", base: "editorial", bg: "F6F1E7", surface: "EFE7D8", title: "1C1917", text: "3F3A36",
    muted: "7D7268", line: "D6C9B4", accent: "B4532A", accent2: "1F4E5F", on_accent: "FFFFFF", cover_bg: "F6F1E7",
    cover_bg2: null, cover_title: "1C1917", cover_text: "5C534B", title_font: "Constantia", body_font: "Segoe UI",
    title_bold: true, rounded: false, name: "",
  },
  vivid: {
    id: "vivid", base: "vivid", bg: "FFFFFF", surface: "F5F3FF", title: "1E1B4B", text: "3F3D56", muted: "6B6987",
    line: "E9E5F5", accent: "7C3AED", accent2: "DB2777", on_accent: "FFFFFF", cover_bg: "6D28D9", cover_bg2: "DB2777",
    cover_title: "FFFFFF", cover_text: "F5E8FF", title_font: "Segoe UI Black", body_font: "Segoe UI",
    title_bold: false, rounded: true, name: "",
  },
};

const HEX = /^#?([0-9a-fA-F]{6})$/;
const hex = (v: unknown, fallback: string) => {
  const m = typeof v === "string" ? v.trim().match(HEX) : null;
  return m ? m[1].toUpperCase() : fallback;
};

/** Giao diện để vẽ từ lựa chọn lưu trong meta (Tuỳ chỉnh: spec máy chủ đã chuẩn hoá). Không có / lạ -> Tinh gọn. */
export function deckTheme(choice: DeckThemeChoice | null | undefined): DeckTheme {
  if (!choice || choice.id !== "custom") {
    return DECK_PRESETS[(choice?.id as DeckThemeBase) in DECK_PRESETS ? (choice!.id as DeckThemeBase) : "clean"];
  }
  const spec = choice.spec ?? {};
  const base = DECK_PRESETS[(spec.base as DeckThemeBase) in DECK_PRESETS ? (spec.base as DeckThemeBase) : "clean"];
  const titleFont = typeof spec.title_font === "string" ? spec.title_font : base.title_font;
  return {
    ...base,
    id: "custom",
    bg: hex(spec.background, base.bg),
    surface: hex(spec.surface, base.surface),
    title: hex(spec.title, base.title),
    text: hex(spec.text, base.text),
    muted: hex(spec.muted, base.muted),
    line: hex(spec.line, base.line),
    accent: hex(spec.accent, base.accent),
    accent2: hex(spec.accent2, base.accent2),
    on_accent: hex(spec.on_accent, onColor(hex(spec.accent, base.accent))),
    cover_bg: hex(spec.cover_background, base.cover_bg),
    cover_bg2: spec.cover_background2 ? hex(spec.cover_background2, "") || null : null,
    cover_title: hex(spec.cover_title, base.cover_title),
    cover_text: hex(spec.cover_text, base.cover_text),
    title_font: titleFont,
    body_font: typeof spec.body_font === "string" ? spec.body_font : base.body_font,
    title_bold: !["Segoe UI Semibold", "Segoe UI Black", "Segoe UI Light", "Calibri Light"].includes(titleFont),
    rounded: spec.corners === "rounded" ? true : spec.corners === "square" ? false : base.rounded,
    name: typeof spec.name === "string" ? spec.name : "",
  };
}

function luminance(c: string): number {
  const ch = (i: number) => {
    const v = parseInt(c.slice(i, i + 2), 16) / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * ch(0) + 0.7152 * ch(2) + 0.0722 * ch(4);
}

export function onColor(bg: string): string {
  const l = luminance(bg);
  return (1.05 / (l + 0.05) >= (l + 0.05) / (luminance("111111") + 0.05)) ? "FFFFFF" : "111111";
}

/** Tên phông của tệp PowerPoint -> CSS (Chrome trên Windows không nhận tên "Segoe UI Semibold": dùng độ đậm). */
export function cssFont(name: string, bold = false): { fontFamily: string; fontWeight: number } {
  const weights: Record<string, [string, number]> = {
    "Segoe UI Semibold": ["Segoe UI", 600],
    "Segoe UI Black": ["Segoe UI", 900],
    "Segoe UI Light": ["Segoe UI", 300],
    "Calibri Light": ["Calibri", 300],
  };
  const [family, weight] = weights[name] ?? [name, bold ? 700 : 400];
  const serif = ["Cambria", "Constantia", "Palatino Linotype", "Times New Roman", "Sitka Text"].includes(family);
  return {
    fontFamily: `"${family}", ${serif ? "Georgia, Cambria, \"Times New Roman\", serif" : "\"Segoe UI\", system-ui, Arial, sans-serif"}`,
    fontWeight: weight,
  };
}

export const css = (c: string, alpha?: number) => {
  if (alpha === undefined) return `#${c}`;
  const n = parseInt(c, 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
};

/** Nền bìa / trang chuyển phần: dải màu chéo khi có màu thứ hai. */
export const coverBackground = (th: DeckTheme) =>
  th.cover_bg2 ? `linear-gradient(125deg, ${css(th.cover_bg)}, ${css(th.cover_bg2)})` : css(th.cover_bg);

/** Nền trang chuyển phần: kiểu Tinh gọn dùng màu nhấn, các kiểu khác như bìa. */
export const sectionBackground = (th: DeckTheme) => (th.base === "clean" ? css(th.accent) : coverBackground(th));
