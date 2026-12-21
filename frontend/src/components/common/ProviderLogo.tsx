import { useState } from "react";
import { Laptop, Plug } from "lucide-react";
import type { CustomKind } from "../../api/types";
import { t } from "../../i18n";

/**
 * Logo thương hiệu của nhà cung cấp AI (thẻ nhà cung cấp trong Cài đặt, ô chọn model của notebook).
 *
 * File SVG nằm sẵn trong public/logos nên chạy offline, không gọi CDN:
 * - Lobe Icons (@lobehub/icons-static-svg, MIT): bản màu gemini-color, claude-color, deepseek-color,
 *   muse-color, microsoft-color, perplexity-color, mistral-color, cerebras-color, nvidia-color, together-color (1.107.0); kimi-color, qwen-color, zai, minimax-color, voyage,
 *   cohere-color, jina (1.104.0); anthropic (chữ "A\", 1.103.0).
 * - Hãng chỉ có logo đơn sắc (OpenAI, xAI, Groq, OpenRouter, Command Code): "-color.svg" là hình logo
 *   của Lobe Icons đặt trên ô vuông màu thương hiệu, giống icon ứng dụng của hãng (OpenAI: hoa đen
 *   trên nền trắng; Groq: cam #F43E01; OpenRouter: xanh chanh #C8FF00 trên nền đen; xAI và Command
 *   Code: trắng trên đen - đúng màu chính thức của hai hãng).
 * Logo thuộc về hãng tương ứng. Ánh xạ theo mã nhà cung cấp (id cố định ở backend), không theo
 * tên model đại diện.
 *
 * - Anthropic chính chủ dùng logo Claude.
 * - Nhà cung cấp tuỳ chỉnh "Anthropic Compatible" dùng logo chữ "A\" của Anthropic (chuẩn API).
 * - "OpenAI Compatible" dùng hoa OpenAI đảo màu (trắng trên nền đen) để phân biệt với OpenAI chính chủ.
 *
 * Logo đơn sắc còn lại (Z.ai, Voyage, Jina; hiện màu đen khi dùng qua <img>): ở giao diện tối được đảo
 * sang trắng. Logo màu giữ nguyên màu; riêng phần đen của Kimi / Cohere đặt trên ô nền trắng.
 */
const LOGO_FILES: Record<string, string> = {
  gemini: "gemini-color.svg",
  deepseek: "deepseek-color.svg",
  openai: "openai-color.svg",
  anthropic: "claude-color.svg",
  xai: "grok-color.svg",
  openrouter: "openrouter-color.svg",
  groq: "groq-color.svg",
  kimi: "kimi-color.svg",
  qwen: "qwen-color.svg",
  zai: "zai.svg",
  minimax: "minimax-color.svg",
  meta: "muse-color.svg",
  commandcode: "commandcode-color.svg",
  mai: "microsoft-color.svg",
  perplexity: "perplexity-color.svg",
  mistral: "mistral-color.svg",
  cerebras: "cerebras-color.svg",
  nvidia: "nvidia-color.svg",
  together: "together-color.svg",
  voyage: "voyage.svg",
  cohere: "cohere-color.svg",
  jina: "jina.svg",
};

/** Logo đơn sắc (đen): đảo sang trắng ở giao diện tối. Mọi logo khác là logo màu, giữ nguyên màu. */
const MONO_LOGOS = new Set(["zai.svg", "voyage.svg", "jina.svg", "anthropic.svg"]);
/** Logo có phần màu đen: đặt trên ô nền trắng cố định để luôn đọc được ở giao diện tối. */
const LIGHT_TILE_LOGOS = new Set(["kimi-color.svg", "cohere-color.svg"]);
/** Logo dạng ô vuông màu (icon ứng dụng của hãng): phủ kín khung logo. */
const TILE_LOGOS = new Set([
  "openai-color.svg",
  "grok-color.svg",
  "groq-color.svg",
  "openrouter-color.svg",
  "commandcode-color.svg",
  "openai-compatible.svg",
]);

/** Logo theo loại API của nhà cung cấp tuỳ chỉnh. */
const CUSTOM_LOGO_FILES: Record<CustomKind, string> = {
  anthropic: "anthropic.svg",
  openai: "openai-compatible.svg",
};

/** Chữ viết tắt (dự phòng khi logo không tải được) và màu của nó. */
const FALLBACK_COLORS: Record<string, string> = {
  gemini: "bg-[#e8f0fe] text-[#1a56c4] dark:bg-[#1c2a44] dark:text-[#8fb4f5]",
  openai: "bg-[#e7f4ef] text-[#10735a] dark:bg-[#15302a] dark:text-[#6fd0b0]",
  anthropic: "bg-accent-soft text-accent-text",
  deepseek: "bg-[#e9edfb] text-[#3651c7] dark:bg-[#1e2546] dark:text-[#93a6f2]",
  xai: "bg-[#ececea] text-[#2b2b28] dark:bg-[#33322f] dark:text-[#e5e3dd]",
  openrouter: "bg-[#efeaf8] text-[#5b3fa8] dark:bg-[#2a2240] dark:text-[#b9a4ef]",
  groq: "bg-[#fdeee6] text-[#b4441a] dark:bg-[#3a2219] dark:text-[#f0a17e]",
  kimi: "bg-[#e8f2ff] text-[#1667c9] dark:bg-[#17283f] dark:text-[#7fb6ff]",
  qwen: "bg-[#e9ecff] text-[#1c33c9] dark:bg-[#1b2148] dark:text-[#93a3ff]",
  zai: "bg-[#ececea] text-[#2b2b28] dark:bg-[#33322f] dark:text-[#e5e3dd]",
  minimax: "bg-[#fdebf2] text-[#c4155f] dark:bg-[#3b1a28] dark:text-[#f58db3]",
  meta: "bg-[#e6f2ff] text-[#0065c4] dark:bg-[#15263b] dark:text-[#7cbcff]",
  commandcode: "bg-[#ececea] text-[#1a1a18] dark:bg-[#33322f] dark:text-[#e5e3dd]",
  mai: "bg-[#e6f4fc] text-[#0067b8] dark:bg-[#15263b] dark:text-[#7cc4f5]",
  perplexity: "bg-[#e3f6f8] text-[#127a88] dark:bg-[#132d31] dark:text-[#7fd6e2]",
  mistral: "bg-[#fff0e3] text-[#c2410c] dark:bg-[#3a2416] dark:text-[#ffb27a]",
  cerebras: "bg-[#fdeee8] text-[#983d19] dark:bg-[#3a2219] dark:text-[#f5a27a]",
  nvidia: "bg-[#eef7df] text-[#456800] dark:bg-[#243319] dark:text-[#a1d958]",
  together: "bg-[#eaeafb] text-[#3431c3] dark:bg-[#282644] dark:text-[#aaa9ff]",
  voyage: "bg-[#e6f1f1] text-[#0b4a52] dark:bg-[#142b2e] dark:text-[#8fd3da]",
  cohere: "bg-[#eaf1ec] text-[#39594d] dark:bg-[#1d2b25] dark:text-[#9fc9b4]",
  jina: "bg-[#fdeee8] text-[#c2410c] dark:bg-[#3a2219] dark:text-[#f5a27a]",
};

const SHORT: Record<string, string> = {
  xai: "xAI", openrouter: "OR", zai: "Z", minimax: "MM", meta: "Mu", commandcode: "⌘", mai: "MS", perplexity: "Px", mistral: "Mi",
};
const initials = (id: string, label: string) => SHORT[id] ?? label.replace(/[^A-Za-z0-9]/g, "").slice(0, 2);

export const isCustomProviderId = (id: string) => id.startsWith("custom-");

/** Kích thước: "md" cho thẻ nhà cung cấp (ô 36px, logo 28px), "sm" cho ô chọn model (ô 20px, logo 14px). */
const SIZES = {
  md: { box: "size-9 rounded-xl", img: "size-7", tile: "size-full", px: 28, tilePx: 36, text: "text-[12px]", plug: "size-4" },
  sm: { box: "size-5 rounded-md", img: "size-3.5", tile: "size-full", px: 14, tilePx: 20, text: "text-[8.5px]", plug: "size-3" },
} as const;

interface ProviderLogoProps {
  /** Mã nhà cung cấp: gemini, openai, anthropic, deepseek, xai, openrouter, groq, commandcode, mai, custom-... */
  id: string;
  /** Tên hiển thị (dùng cho alt và chữ viết tắt dự phòng). */
  label: string;
  /** Nhà cung cấp tuỳ chỉnh (cổng API bên thứ 3): loại API của nó. */
  kind?: CustomKind | null;
  size?: keyof typeof SIZES;
  /** Logo chỉ để trang trí (tên nhà cung cấp đã có chữ ngay bên cạnh). */
  decorative?: boolean;
}

export function ProviderLogo({ id, label, kind, size = "md", decorative }: ProviderLogoProps) {
  const sz = SIZES[size];
  const custom = !!kind || isCustomProviderId(id);
  const file = kind ? CUSTOM_LOGO_FILES[kind] : custom ? undefined : LOGO_FILES[id];
  const src = file ? `${import.meta.env.BASE_URL}logos/${file}` : null;
  // Nhớ theo src để không kẹt ở dự phòng nếu thẻ được dùng lại cho nhà cung cấp khác.
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const alt = custom ? t("Logo {name} (nhà cung cấp tuỳ chỉnh)", { name: label }) : t("Logo {name}", { name: label });
  const a11y = decorative ? { "aria-hidden": true } : { role: "img", "aria-label": alt };
  // Nhà cung cấp tuỳ chỉnh: viền đứt để phân biệt với hãng chính chủ dù dùng chung logo.
  const frame = custom ? "border border-dashed border-line-strong" : "border border-line";

  // Bộ đọc hiểu chạy ngay trên máy (không thuộc hãng nào): biểu tượng máy tính.
  if (id === "local" || id === "onnx") {
    return (
      <span {...a11y} className={`flex shrink-0 items-center justify-center border border-line bg-accent-soft text-accent-text ${sz.box}`}>
        <Laptop className={sz.plug} aria-hidden />
      </span>
    );
  }

  if (src && failedSrc !== src) {
    const mono = !!file && MONO_LOGOS.has(file);
    const lightTile = !!file && LIGHT_TILE_LOGOS.has(file);
    const tile = !!file && TILE_LOGOS.has(file);
    return (
      <span
        className={`flex shrink-0 items-center justify-center overflow-hidden ${lightTile ? "bg-white" : "bg-raised"} ${sz.box} ${frame}`}
      >
        <img
          src={src}
          alt={decorative ? "" : alt}
          width={tile ? sz.tilePx : sz.px}
          height={tile ? sz.tilePx : sz.px}
          draggable={false}
          decoding="async"
          onError={() => setFailedSrc(src)}
          className={`object-contain select-none ${mono ? "dark:invert" : ""} ${tile ? sz.tile : sz.img}`}
        />
      </span>
    );
  }

  if (custom) {
    return (
      <span {...a11y} className={`flex shrink-0 items-center justify-center bg-subtle text-fg-2 ${sz.box} ${frame}`}>
        <Plug className={sz.plug} aria-hidden />
      </span>
    );
  }

  return (
    <span
      {...a11y}
      className={`flex shrink-0 items-center justify-center font-semibold tracking-tight ${sz.box} ${sz.text} ${
        FALLBACK_COLORS[id] ?? "bg-subtle text-fg-2"
      }`}
    >
      <span aria-hidden>{initials(id, label)}</span>
    </span>
  );
}
