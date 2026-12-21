import {
  ArrowLeft,
  BookOpenCheck,
  Check,
  ChevronDown,
  CircleCheck,
  ClipboardCheck,
  Download,
  FileChartColumn,
  Files,
  FileText,
  Layers,
  Loader2,
  Network,
  Presentation,
  Sparkles,
  Trash2,
  Wand2,
  X,
} from "lucide-react";
import type { CSSProperties, ReactNode } from "react";
import { N, t } from "../../../i18n";
import { Chip, Head, Line, Panel, Stage, typing, vis, type Cur, type SceneProps } from "./Stage";
import { SIZE } from "./sizes";

/** Chương 3 "Studio": tạo báo cáo rồi tải về, chọn giao diện bản trình bày, làm bài kiểm tra, lật thẻ ghi nhớ. */

/** Sáu ô đầu của lưới tác vụ Studio (nhãn, gợi ý, biểu tượng giống hệt components/studio/StudioPanel.tsx). */
const TILES = [
  { key: "summary", icon: FileText, label: N("Tóm tắt nguồn"), hint: N("Ý chính của các nguồn") },
  { key: "review", icon: BookOpenCheck, label: N("Ôn tập & Câu hỏi"), hint: N("FAQ / hướng dẫn ôn theo chủ đề") },
  { key: "report", icon: FileChartColumn, label: N("Báo cáo"), hint: N("Báo cáo chi tiết theo yêu cầu") },
  { key: "presentation", icon: Presentation, label: N("Bản trình bày"), hint: N("Slide PowerPoint theo yêu cầu") },
  { key: "quiz", icon: ClipboardCheck, label: N("Bài kiểm tra"), hint: N("Trắc nghiệm A-B-C-D") },
  { key: "mindmap", icon: Network, label: N("Sơ đồ tư duy"), hint: N("Vẽ nhánh ý theo chủ đề") },
] as const;

const REPORT_LENGTHS = [
  { key: "short", label: N("Ngắn hơn") },
  { key: "default", label: N("Mặc định") },
  { key: "long", label: N("Dài hơn") },
] as const;

/** Menu "Tải về" của ghi chú văn bản (như NoteDownload trong StudioPanel.tsx). */
const DOWNLOADS = [
  { key: "md", label: "Markdown (.md)", hint: N("Giữ định dạng, mở bằng Obsidian, Notion, VS Code") },
  { key: "txt", label: N("Văn bản thuần (.txt)"), hint: N("Chữ không định dạng, mở được ở mọi nơi") },
  { key: "docx", label: "Word (.docx)", hint: N("Mở bằng Word, Google Docs, LibreOffice") },
] as const;

/** Chủ đề ví dụ: gõ vào ô Yêu cầu của Báo cáo, làm tiêu đề trang bìa của bản trình bày. */
const SAMPLE_TOPIC = N("Lạm phát và hộ gia đình");

/**
 * Bấm "Báo cáo" → hộp thoại hỏi yêu cầu (gõ chủ đề, chọn Dài hơn) → Tạo → đang viết → ghi chú có trích dẫn mở ra
 * → bấm Tải về: menu .md / .txt / .docx.
 */
const STUDIO_BEATS = [500, 700, 280, 1300, 280, 650, 280, 1500, 1700, 700, 280, 1900];
const STUDIO_REST = { x: 262, y: 290 };
/** Lúc đang viết / mở ghi chú: con trỏ đứng ở chỗ trống, không che thẻ tiến trình hay nút "Sửa nội dung". */
const STUDIO_WAIT = { x: 300, y: 306 };
const STUDIO_READ = { x: 214, y: 262 };
const STUDIO_CURSOR: Cur[] = [
  STUDIO_REST,
  { at: "report", ax: 0.4 },
  { at: "report", ax: 0.4, press: true },
  { at: "long" },
  { at: "long", press: true },
  { at: "create" },
  { at: "create", press: true },
  STUDIO_WAIT,
  STUDIO_READ,
  { at: "dl" },
  { at: "dl", press: true },
  { at: "docx", ax: 0.35 },
];

export function StudioScene({ paused }: SceneProps) {
  return (
    <Stage size={SIZE.studio} beats={STUDIO_BEATS} still={11} paused={paused} label={t("Tạo báo cáo trong Studio rồi tải về")} cursor={(s) => STUDIO_CURSOR[s]}>
      {(s) => {
        const dialog = s >= 3 && s <= 6;
        const length = s >= 4 ? "long" : "default";
        const running = s === 7;
        const note = s >= 8;
        const menu = s >= 10;
        return (
          <>
            <Panel className="inset-[12px]">
              <Head icon={Sparkles} label={t("Studio")} />
              <div className="grid grid-cols-2 gap-1.5 px-2.5 pt-2.5">
                {TILES.map(({ key, icon: Icon, label, hint }) => {
                  const on = key === "report" && s >= 2 && s <= 7;
                  return (
                    <div
                      key={key}
                      data-c={key}
                      className={`flex min-w-0 flex-col gap-1 rounded-[9px] border p-1.5 transition-colors duration-200 ${
                        on ? "border-accent/55 bg-accent-soft/45" : "border-line/85 bg-raised/60"
                      }`}
                    >
                      <span className={`flex size-[18px] items-center justify-center rounded-[5px] border border-accent/20 transition-colors duration-200 ${on ? "bg-accent text-accent-fg" : "bg-accent-soft/85 text-accent-text"}`}>
                        <Icon className="size-2.5" />
                      </span>
                      <span className="min-w-0">
                        <span className="block truncate text-[9.5px] font-medium text-fg">{t(label)}</span>
                        <span className="block truncate text-[8px] leading-snug text-fg-3">{t(hint)}</span>
                      </span>
                    </div>
                  );
                })}
              </div>
              <div className={`mx-2.5 mt-2 rounded-[9px] border border-line bg-subtle/50 p-2 ${vis(running)}`}>
                <div className="flex items-center gap-1.5 text-[10px] font-medium text-fg">
                  <Loader2 className="size-3 shrink-0 animate-spin text-accent-text" />
                  <span className="min-w-0 flex-1 truncate">{t("Báo cáo")}</span>
                </div>
                <div className="mt-0.5 truncate pl-[18px] text-[9px] text-fg-3">{t("Đang viết báo cáo…")}</div>
                <span className="mt-1.5 block h-[3px] overflow-hidden rounded-full bg-muted">
                  <span className="rb-indeterminate block h-full w-1/3 rounded-full bg-accent" />
                </span>
              </div>

              {/* Ghi chú vừa tạo mở ra trong cột Studio */}
              <div className={`absolute inset-0 flex flex-col bg-surface transition duration-300 ease-out ${note ? "" : "pointer-events-none translate-x-3 opacity-0"}`}>
                <div className="flex h-[30px] shrink-0 items-center gap-1.5 border-b border-line px-2">
                  <ArrowLeft className="size-3 shrink-0 text-fg-2" />
                  <span className="min-w-0 flex-1 truncate font-serif text-[11.5px] font-medium text-fg">{t("Báo cáo")}</span>
                  <span data-c="dl" className={`flex size-[18px] items-center justify-center rounded-[5px] text-fg-3 transition-colors ${menu ? "bg-subtle text-fg" : ""}`}>
                    <Download className="size-3" />
                  </span>
                  <Trash2 className="size-3 shrink-0 text-fg-3" />
                </div>
                <div className="min-h-0 flex-1 px-3 pt-2.5">
                  <Line w={30} tone="bg-fg-3/25" />
                  <Line w={46} className="mt-3" tone="bg-fg/55" h={7} />
                  <div className="mt-3 space-y-2.5">
                    {([[88, 1], [72, 2], [80, 1], [58, 3]] as const).map(([w, n], i) => (
                      <div key={i} className={`flex items-center gap-1.5 ${note ? "g-stream" : ""}`} style={{ animationDelay: `${250 + i * 300}ms` }}>
                        {/* Dòng thứ hai mở đầu bằng cụm in đậm (đậm / nghiêng... giữ nguyên khi tải .md, .docx). */}
                        {i === 1 && <Line w="18%" tone="bg-fg/60" h={6} className="shrink-0" />}
                        <Line w={`${i === 1 ? w - 18 : w}%`} tone="bg-fg-3/40" />
                        <Chip n={n} />
                      </div>
                    ))}
                  </div>
                  <Line w={34} className="mt-4" tone="bg-fg/50" h={6} />
                  <div className="mt-2.5 space-y-2.5">
                    {([[84, 2], [66, 1]] as const).map(([w, n], i) => (
                      <div key={i} className={`flex items-center gap-1.5 ${note ? "g-stream" : ""}`} style={{ animationDelay: `${1450 + i * 300}ms` }}>
                        <Line w={`${w}%`} tone="bg-fg-3/40" />
                        <Chip n={n} />
                      </div>
                    ))}
                  </div>
                </div>
                <div className="flex justify-end border-t border-line px-2.5 py-1.5">
                  <span className="rounded-[7px] border border-line-strong/80 bg-raised px-2 py-0.5 text-[9.5px] font-medium text-fg">{t("Sửa nội dung")}</span>
                </div>

                {/* Menu "Tải về" */}
                <div className={`rb-float absolute right-[8px] top-[32px] w-[190px] rounded-[10px] border border-line-strong/70 bg-surface p-1 ${vis(menu)}`}>
                  <div className="truncate px-1.5 pb-0.5 pt-0.5 text-[7.5px] font-semibold uppercase tracking-wider text-fg-3">{t("Tải về dạng")}</div>
                  {DOWNLOADS.map(({ key, label, hint }) => (
                    <div
                      key={key}
                      data-c={key}
                      className={`rounded-[7px] px-1.5 py-[3px] transition-colors duration-200 ${key === "docx" && s === 11 ? "bg-subtle" : ""}`}
                    >
                      <div className="truncate text-[9.5px] font-medium text-fg">{t(label)}</div>
                      <div className="truncate text-[7.5px] leading-snug text-fg-3">{t(hint)}</div>
                    </div>
                  ))}
                </div>
              </div>
            </Panel>

            {/* Hộp thoại "Báo cáo": mọi tác vụ đều hỏi yêu cầu trước khi tạo */}
            <div className={`absolute inset-0 bg-[#191815]/20 transition-opacity duration-300 dark:bg-black/45 ${dialog ? "" : "opacity-0"}`} />
            <div className={`rb-float absolute left-[22px] top-[38px] w-[296px] rounded-[14px] border border-line-strong/70 bg-surface px-3 pb-2.5 pt-3 ${vis(dialog)}`}>
              <div className="flex items-center justify-between gap-2">
                <span className="truncate font-serif text-[13px] font-medium tracking-tight text-fg">{t("Báo cáo")}</span>
                <X className="size-3.5 shrink-0 text-fg-3" />
              </div>
              <div className="mt-2.5 flex items-center justify-between gap-2">
                <span className="text-[10px] font-medium text-fg">{t("Nguồn")}</span>
                <span className="flex min-w-0 items-center gap-1 rounded-[7px] border border-line-strong/70 bg-raised px-1.5 py-[2px] text-[9px] text-fg-2">
                  <Files className="size-2.5 shrink-0 text-accent-text" />
                  <span className="truncate tabular-nums">{t("{n} nguồn", { n: 3 })}</span>
                  <ChevronDown className="size-2.5 shrink-0 text-fg-3" />
                </span>
              </div>
              <div className="mt-2.5 text-[10px] font-medium text-fg">{t("Độ dài")}</div>
              <div className="mt-1.5 flex rounded-[9px] border border-line bg-subtle/70 p-[2px]">
                {REPORT_LENGTHS.map(({ key, label }) => {
                  const on = length === key;
                  return (
                    <span
                      key={key}
                      data-c={key}
                      className={`flex min-w-0 flex-1 items-center justify-center gap-0.5 rounded-[7px] py-[4px] text-[9px] transition-colors duration-200 ${
                        on ? "bg-raised font-medium text-fg shadow-[0_1px_2px_rgba(25,24,21,0.08)]" : "text-fg-2"
                      }`}
                    >
                      {on && <Check className="size-2.5 shrink-0 text-accent-text" />}
                      <span className="truncate">{t(label)}</span>
                    </span>
                  );
                })}
              </div>
              <div className="mt-2.5 text-[10px] font-medium text-fg">{t("Yêu cầu")}</div>
              <div className="mt-1 h-[38px] overflow-hidden rounded-[8px] border border-accent bg-raised px-2 py-1.5 ring-3 ring-accent-soft">
                {s >= 3 && (
                  <span className="g-type text-[10px] text-fg" style={typing(900, 16, 150)}>
                    {t(SAMPLE_TOPIC)}
                  </span>
                )}
              </div>
              <div className="mt-2.5 flex items-center justify-end gap-1.5 border-t border-line pt-2">
                <span className="rounded-[8px] px-2.5 py-1 text-[10px] font-medium text-fg-2">{t("Huỷ")}</span>
                <span data-c="create" className="rounded-[8px] bg-accent px-3 py-1 text-[10px] font-medium text-accent-fg">
                  {t("Tạo")}
                </span>
              </div>
            </div>
          </>
        );
      }}
    </Stage>
  );
}

// ------------------------------------------------------------------ bản trình bày: giao diện slide

type DeckTheme = "clean" | "night" | "magazine" | "vivid";

/**
 * Bốn giao diện slide có sẵn. Màu ở đây là màu của chính slide (bản .pptx), không phải màu giao diện app, nên
 * viết thẳng mã màu và giữ nguyên ở chế độ sáng / tối.
 */
const DECK_THEMES: Record<
  DeckTheme,
  { label: string; bg: string; fg: string; accent: string; coverBg: string; coverFg: string; coverAccent: string; serif?: boolean }
> = {
  clean: { label: N("Tinh gọn"), bg: "#FFFFFF", fg: "#0F172A", accent: "#2563EB", coverBg: "#FFFFFF", coverFg: "#0F172A", coverAccent: "#2563EB" },
  night: { label: N("Đêm"), bg: "#0B1220", fg: "#F8FAFC", accent: "#22D3EE", coverBg: "#0B1220", coverFg: "#F8FAFC", coverAccent: "#22D3EE" },
  magazine: {
    label: N("Tạp chí"),
    bg: "#F6F1E7",
    fg: "#1C1917",
    accent: "#B4532A",
    coverBg: "#F6F1E7",
    coverFg: "#1C1917",
    coverAccent: "#B4532A",
    serif: true,
  },
  vivid: { label: N("Rực rỡ"), bg: "#FFFFFF", fg: "#1E1B4B", accent: "#7C3AED", coverBg: "#6D28D9", coverFg: "#FFFFFF", coverAccent: "#FFFFFF" },
};
const DECK_ORDER: DeckTheme[] = ["clean", "night", "magazine", "vivid"];
const VIVID_COVER = "linear-gradient(135deg, #6D28D9, #DB2777)";
const SERIF = 'Georgia, Cambria, "Times New Roman", serif';
const SANS = '"Inter Variable", "Segoe UI", Arial, sans-serif';

/** Pha màu chữ / nhấn với nền slide (đường kẻ nhạt, nền thẻ). */
const mix = (color: string, pct: number, base = "transparent") => `color-mix(in srgb, ${color} ${pct}%, ${base})`;

/** Một vạch chữ giả tô bằng màu của giao diện slide (đổi màu mượt khi đổi giao diện). */
function Bar({ w, color, h = 3, className = "" }: { w: string; color: string; h?: number; className?: string }) {
  return <span className={`block rounded-full transition-colors duration-500 ${className}`} style={{ width: w, height: h, backgroundColor: color }} />;
}

/** Khung slide 16:9 thu nhỏ. Trang bìa "Rực rỡ" là dải màu chuyển tím → hồng (lớp phủ hiện / ẩn mượt). */
function SlideThumb({ theme, cover, children }: { theme: DeckTheme; cover?: boolean; children: ReactNode }) {
  const th = DECK_THEMES[theme];
  return (
    <div className="relative aspect-video overflow-hidden rounded-[5px] border border-line shadow-[0_1px_2px_rgba(25,24,21,0.08)]">
      <div className="absolute inset-0 transition-colors duration-500" style={{ backgroundColor: cover ? th.coverBg : th.bg }} />
      {cover && (
        <div className="absolute inset-0 transition-opacity duration-500" style={{ background: VIVID_COVER, opacity: theme === "vivid" ? 1 : 0 }} />
      )}
      <div className="relative flex size-full flex-col p-[7px]">{children}</div>
    </div>
  );
}

/** Ô chọn giao diện: hình thu nhỏ trang bìa + tên. */
function ThemeTile({ id, on, children, label }: { id: string; on: boolean; children: ReactNode; label: string }) {
  return (
    <div
      data-c={`th-${id}`}
      className={`min-w-0 flex-1 rounded-[8px] border p-[3px] transition-colors duration-200 ${on ? "border-accent bg-accent-soft/60" : "border-line bg-raised/60"}`}
    >
      {children}
      <div className={`mt-[3px] truncate text-center text-[8.5px] leading-tight ${on ? "font-medium text-accent-text" : "text-fg-2"}`}>{label}</div>
    </div>
  );
}

/**
 * Bản trình bày: chọn "Giao diện slide" (Đêm → Tạp chí → Rực rỡ), cả bộ slide (bìa, thẻ, số liệu lớn) đổi màu / font
 * theo, rồi rê tới nút "Tải về PowerPoint (.pptx)".
 */
const DECK_BEATS = [600, 700, 280, 1300, 650, 280, 1300, 650, 280, 1300, 800, 1500];
const DECK_REST = { x: 110, y: 222 };
const DECK_CURSOR: Cur[] = [
  DECK_REST,
  { at: "th-night", ax: 0.35, ay: 0.28 },
  { at: "th-night", ax: 0.35, ay: 0.28, press: true },
  { at: "th-night", ax: 0.35, ay: 0.28 },
  { at: "th-magazine", ax: 0.35, ay: 0.28 },
  { at: "th-magazine", ax: 0.35, ay: 0.28, press: true },
  { at: "th-magazine", ax: 0.35, ay: 0.28 },
  { at: "th-vivid", ax: 0.35, ay: 0.28 },
  { at: "th-vivid", ax: 0.35, ay: 0.28, press: true },
  { at: "th-vivid", ax: 0.35, ay: 0.28 },
  { at: "pptx", ax: 0.12 },
  { at: "pptx", ax: 0.12 },
];

export function DeckScene({ paused }: SceneProps) {
  return (
    <Stage size={SIZE.deck} beats={DECK_BEATS} still={11} paused={paused} label={t("Chọn giao diện cho bản trình bày")} cursor={(s) => DECK_CURSOR[s]}>
      {(s) => {
        const theme: DeckTheme = s >= 8 ? "vivid" : s >= 5 ? "magazine" : s >= 2 ? "night" : "clean";
        const th = DECK_THEMES[theme];
        const font: CSSProperties = { fontFamily: th.serif ? SERIF : SANS };
        const muted = mix(th.fg, 32);
        const hover = s >= 10;
        return (
          <Panel className="inset-[10px]">
            <Head icon={Presentation} label={t(SAMPLE_TOPIC)}>
              <span className="shrink-0 text-[8.5px] tabular-nums text-fg-3">{t("Bản trình bày · {n} slide", { n: 10 })}</span>
            </Head>
            <div className="flex min-h-0 flex-1 flex-col px-2.5 pt-2">
              <div className="text-[9.5px] font-medium text-fg-2">{t("Giao diện slide")}</div>
              <div className="mt-1.5 flex gap-1.5">
                {DECK_ORDER.map((key) => {
                  const d = DECK_THEMES[key];
                  return (
                    <ThemeTile key={key} id={key} on={theme === key} label={t(d.label)}>
                      <div
                        className="flex h-[26px] flex-col justify-center gap-[3px] overflow-hidden rounded-[5px] border border-line/70 px-[6px]"
                        style={{ background: key === "vivid" ? VIVID_COVER : d.coverBg }}
                      >
                        <span className="block h-[2px] w-[10px] rounded-full" style={{ backgroundColor: d.coverAccent }} />
                        <span className="block h-[3px] w-[70%] rounded-full" style={{ backgroundColor: d.coverFg }} />
                        <span className="block h-[2px] w-[45%] rounded-full" style={{ backgroundColor: mix(d.coverFg, 40) }} />
                      </div>
                    </ThemeTile>
                  );
                })}
                <ThemeTile id="custom" on={false} label={t("Tuỳ chỉnh")}>
                  <div className="flex h-[26px] items-center justify-center rounded-[5px] border border-dashed border-line-strong text-accent-text">
                    <Wand2 className="size-3" />
                  </div>
                </ThemeTile>
              </div>

              {/* Ba slide: trang bìa, thẻ ý chính, số liệu lớn - đổi màu và font theo giao diện đang chọn. */}
              <div className="mt-2.5 grid grid-cols-3 gap-2">
                <SlideThumb theme={theme} cover>
                  <Bar w="14px" h={2} color={th.coverAccent} />
                  <div
                    className="mt-auto line-clamp-2 text-[10px] font-semibold leading-[1.15] transition-colors duration-500"
                    style={{ ...font, color: th.coverFg }}
                  >
                    {t(SAMPLE_TOPIC)}
                  </div>
                  <Bar w="55%" color={mix(th.coverFg, 45)} className="mb-[2px] mt-[5px]" />
                </SlideThumb>

                <SlideThumb theme={theme}>
                  <Bar w="58%" h={4} color={th.fg} />
                  <div className="mt-auto grid grid-cols-3 gap-[4px]">
                    {[0, 1, 2].map((i) => (
                      <div
                        key={i}
                        className="flex h-[30px] flex-col gap-[3px] rounded-[3px] p-[3px] transition-colors duration-500"
                        style={{ backgroundColor: mix(th.accent, 13, th.bg) }}
                      >
                        <span className="block size-[5px] rounded-full transition-colors duration-500" style={{ backgroundColor: th.accent }} />
                        <Bar w="90%" h={2} color={muted} />
                        <Bar w="65%" h={2} color={muted} />
                      </div>
                    ))}
                  </div>
                </SlideThumb>

                <SlideThumb theme={theme}>
                  <Bar w="48%" h={4} color={th.fg} />
                  <div className="mt-auto grid grid-cols-3 gap-[4px]">
                    {["68%", "2×", "15"].map((num) => (
                      <div key={num} className="min-w-0">
                        <div className="text-[12px] font-bold leading-none tabular-nums transition-colors duration-500" style={{ ...font, color: th.accent }}>
                          {num}
                        </div>
                        <Bar w="85%" h={2} color={muted} className="mt-[4px]" />
                        <Bar w="60%" h={2} color={muted} className="mt-[3px]" />
                      </div>
                    ))}
                  </div>
                </SlideThumb>
              </div>

              <div className="mt-auto flex items-center justify-end border-t border-line py-2">
                <span
                  data-c="pptx"
                  className={`flex min-w-0 items-center gap-1 rounded-[8px] px-2.5 py-1 text-[9.5px] font-medium text-accent-fg transition-colors duration-200 ${
                    hover ? "bg-accent-hover" : "bg-accent"
                  }`}
                >
                  <Download className="size-3 shrink-0" />
                  <span className="truncate">{t("Tải về PowerPoint (.pptx)")}</span>
                </span>
              </div>
            </div>
          </Panel>
        );
      }}
    </Stage>
  );
}

/** Bài kiểm tra: chọn đáp án là biết ngay đúng / sai. Thẻ ghi nhớ: bấm để lật mặt Hỏi → Đáp. */
const CARDS_BEATS = [500, 700, 280, 1300, 700, 280, 1800, 1200];
const CARDS_REST = { x: 200, y: 214 };
const CARDS_CURSOR: Cur[] = [
  CARDS_REST,
  { at: "optB", ax: 0.35 },
  { at: "optB", ax: 0.35, press: true },
  { at: "optB", ax: 0.35 },
  { at: "card", ay: 0.6 },
  { at: "card", ay: 0.6, press: true },
  { at: "card", ay: 0.6 },
  CARDS_REST,
];

export function CardsScene({ paused }: SceneProps) {
  return (
    <Stage size={SIZE.cards} beats={CARDS_BEATS} still={6} paused={paused} label={t("Làm bài kiểm tra và lật thẻ ghi nhớ")} cursor={(s) => CARDS_CURSOR[s]}>
      {(s) => {
        const answered = s >= 3;
        const flipped = s >= 6;
        return (
          <>
            <Panel className="left-[10px] top-[10px] h-[210px] w-[186px]">
              <Head icon={ClipboardCheck} label={t("Bài kiểm tra")} />
              <div className="px-2.5 pt-2">
                <div className="text-[9.5px] font-semibold text-fg">{t("Câu {num}.", { num: 1 })}</div>
                <Line w={92} className="mt-1.5" tone="bg-fg-3/45" />
                <Line w={60} className="mt-1.5" tone="bg-fg-3/45" />
                <div className="mt-2.5 space-y-1">
                  {(["A", "B", "C", "D"] as const).map((letter, i) => {
                    const right = answered && letter === "B";
                    return (
                      <div
                        key={letter}
                        data-c={`opt${letter}`}
                        className={`flex items-center gap-1.5 rounded-[7px] border px-1.5 py-[4px] transition-colors duration-300 ${
                          right ? "border-ok/60 bg-ok-soft" : "border-line"
                        }`}
                      >
                        <span
                          className={`flex size-[13px] shrink-0 items-center justify-center rounded-full text-[7.5px] font-semibold transition-colors duration-300 ${
                            right ? "bg-ok text-surface" : "bg-subtle text-fg-2"
                          }`}
                        >
                          {letter}
                        </span>
                        <span className="min-w-0 flex-1">
                          <Line w={[62, 74, 54, 68][i]} />
                        </span>
                        {right && <CircleCheck className="g-in size-3 shrink-0 text-ok" />}
                      </div>
                    );
                  })}
                </div>
                <div className={`mt-1.5 truncate text-[9px] font-medium text-ok ${vis(answered)}`}>{t("Đáp án {answer}.", { answer: "B" })}</div>
              </div>
            </Panel>

            <Panel className="left-[204px] top-[10px] h-[210px] w-[186px]">
              <Head icon={Layers} label={t("Thẻ ghi nhớ")}>
                <span className="shrink-0 text-[8.5px] tabular-nums text-fg-3">{t("Thẻ {num}/{total}", { num: 1, total: 10 })}</span>
              </Head>
              <div className="px-3 pt-3 [perspective:700px]">
                <div
                  data-c="card"
                  className="relative h-[118px] transition-transform duration-700 ease-[cubic-bezier(0.45,0.05,0.25,1)] [transform-style:preserve-3d]"
                  style={{ transform: flipped ? "rotateY(180deg)" : undefined }}
                >
                  <div className="rb-card absolute inset-0 flex flex-col items-center justify-center rounded-[11px] border border-line-strong/70 bg-raised px-3 [backface-visibility:hidden]">
                    <span className="text-[8px] font-semibold uppercase tracking-wide text-fg-3">{t("Hỏi")}</span>
                    <Line w={84} className="mt-2.5" tone="bg-fg-3/45" />
                    <Line w={56} className="mt-1.5" tone="bg-fg-3/45" />
                  </div>
                  <div className="rb-card absolute inset-0 flex flex-col items-center justify-center rounded-[11px] border border-accent/40 bg-accent-soft/60 px-3 [backface-visibility:hidden] [transform:rotateY(180deg)]">
                    <span className="text-[8px] font-semibold uppercase tracking-wide text-accent-text">{t("Đáp")}</span>
                    <Line w={90} className="mt-2.5" tone="bg-fg-3/45" />
                    <Line w={76} className="mt-1.5" tone="bg-fg-3/45" />
                    <Line w={48} className="mt-1.5" tone="bg-fg-3/45" />
                  </div>
                </div>
                <div className="mt-2 line-clamp-2 text-center text-[8.5px] leading-snug text-fg-3">{t("Bấm thẻ hoặc phím cách để lật")}</div>
              </div>
            </Panel>
          </>
        );
      }}
    </Stage>
  );
}
