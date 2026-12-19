import {
  ArrowLeft,
  ArrowUp,
  ArrowUpRight,
  BookmarkCheck,
  BookmarkPlus,
  BookOpen,
  BookOpenCheck,
  Check,
  ChevronDown,
  CircleCheck,
  Copy,
  FileText,
  Laptop,
  ListTree,
  MessageSquare,
  MessageSquareQuote,
  MessageSquareText,
  Network,
  PenLine,
  Plus,
  Settings2,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import type { ReactNode } from "react";
import { N, t } from "../../../i18n";
import { IndexLine } from "./StartScenes";
import { Chip, Head, Line, Logo, Panel, Stage, Tick, typing, vis, type Cur, type SceneProps } from "./Stage";
import { SIZE } from "./sizes";

/** Chương 2 "Hỏi đáp có trích dẫn": đặt câu hỏi, kiểm tra trích dẫn, cách AI trả lời, bộ đọc hiểu. */

/** Câu trả lời giả: dòng chữ + số trích dẫn, hiện dần như đang viết (delay ms mỗi dòng). */
function Answer({ rows, stream, chipOn, c1 }: { rows: [number, number?][]; stream?: boolean; chipOn?: boolean; c1?: string }) {
  return (
    <div className="space-y-[7px]">
      {rows.map(([w, n], i) => (
        <div key={i} className={`flex items-center gap-1 ${stream ? "g-stream" : ""}`} style={stream ? { animationDelay: `${150 + i * 330}ms` } : undefined}>
          <Line w={`${w}%`} tone="bg-fg-3/40" />
          {n && <Chip n={n} on={chipOn && i === 0} c={i === 0 ? c1 : undefined} />}
        </div>
      ))}
    </div>
  );
}

function Bubble({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`ml-auto w-fit max-w-[78%] rounded-[10px] border border-line bg-subtle px-2 py-1 text-[10px] leading-snug text-fg ${className}`}>
      {children}
    </div>
  );
}

const QUESTION = N("Chương 3 nói gì?");

/** Đặt câu hỏi: gõ → Enter → câu trả lời có [1] [2] → Lưu vào ghi chú → ghi chú hiện ở Studio. */
const ASK_BEATS = [600, 1300, 500, 2100, 650, 280, 2300];
const ASK_CURSOR: Cur[] = [
  { x: 268, y: 168 },
  { at: "ask", ax: 0.72, ay: 0.9 },
  { at: "ask", ax: 0.72, ay: 0.9 },
  { x: 282, y: 160 },
  { at: "savenote" },
  { at: "savenote", press: true },
  { x: 282, y: 160 },
];

export function AskScene({ paused }: SceneProps) {
  return (
    <Stage size={SIZE.ask}
      beats={ASK_BEATS}
      still={6}
      paused={paused}
      label={t("Notebook với nguồn, câu trả lời có trích dẫn và Studio")}
      cursor={(s) => ASK_CURSOR[s]}
    >
      {(s) => {
        const typed = s === 1 || s === 2;
        const asked = s >= 3;
        const saved = s >= 5;
        return (
          <>
            <Panel className="left-[10px] top-[10px] h-[240px] w-[92px]">
              <Head icon={FileText} label={t("Nguồn")} />
              <div className="space-y-2.5 px-2 pt-2.5">
                {[70, 54, 62].map((w) => (
                  <div key={w} className="flex items-center gap-1.5">
                    <FileText className="size-2.5 shrink-0 text-fg-3" />
                    <span className="min-w-0 flex-1">
                      <Line w={w} />
                    </span>
                    <Tick />
                  </div>
                ))}
              </div>
            </Panel>

            <Panel className="left-[108px] top-[10px] h-[240px] w-[196px]">
              <Head icon={MessageSquare} label={t("Trò chuyện")}>
                <SlidersHorizontal className="size-3 text-fg-3" />
                <Trash2 className="ml-1 size-3 text-fg-3" />
              </Head>
              <div className="min-h-0 flex-1 px-2.5 pt-2.5">
                {asked && (
                  <>
                    <Bubble className="g-pop">{t(QUESTION)}</Bubble>
                    <div className="mt-2.5">
                      <Answer stream rows={[[82, 1], [64], [88, 2], [50, 1]]} />
                    </div>
                    <div className="g-in mt-2 flex items-center gap-0.5 text-[9px] text-fg-3" style={{ animationDelay: "1500ms" }}>
                      <span className="flex items-center gap-1 rounded-[6px] px-1 py-0.5">
                        <Copy className="size-2.5" /> {t("Sao chép")}
                      </span>
                      <span
                        data-c="savenote"
                        className={`flex min-w-0 items-center gap-1 rounded-[6px] px-1 py-0.5 transition-colors duration-200 ${saved ? "text-ok" : ""}`}
                      >
                        {saved ? <BookmarkCheck className="size-2.5 shrink-0" /> : <BookmarkPlus className="size-2.5 shrink-0" />}
                        <span className="truncate">{saved ? t("Đã lưu ghi chú") : t("Lưu vào ghi chú")}</span>
                      </span>
                    </div>
                  </>
                )}
              </div>
              <div className="relative mx-2 mb-2 rounded-[11px] border border-line bg-surface p-[7px] shadow-[var(--rb-shadow-composer)]">
                <div data-c="ask" className="h-[14px] overflow-hidden text-[10px] leading-[14px]">
                  {typed ? (
                    <span className="g-type text-fg" style={typing(1050, 14)}>
                      {t(QUESTION)}
                    </span>
                  ) : (
                    <span className="block truncate text-fg-3">{t("Hỏi về các nguồn của bạn…")}</span>
                  )}
                </div>
                <div className="mt-2 flex items-center gap-1">
                  <Logo id="gemini" box={15} />
                  <span className="text-[9px] text-fg-2">Gemini</span>
                  <ChevronDown className="size-2.5 text-fg-3" />
                  <span
                    className={`ml-auto flex size-[18px] items-center justify-center rounded-full transition-colors duration-200 ${
                      typed ? "bg-accent text-accent-fg" : "bg-subtle text-fg-3"
                    }`}
                  >
                    <ArrowUp className="size-2.5" />
                  </span>
                </div>
                {s === 2 && (
                  <span className="g-pop absolute -top-[22px] right-1 rounded-[5px] border border-line-strong border-b-[2px] bg-raised px-1.5 py-[1px] font-mono text-[9px] text-fg-2">
                    Enter ↵
                  </span>
                )}
              </div>
            </Panel>

            <Panel className="left-[310px] top-[10px] h-[240px] w-[80px]">
              <Head icon={Sparkles} label={t("Studio")} />
              <div className="grid grid-cols-2 gap-1.5 p-2">
                {[FileText, BookOpenCheck, ListTree, Network].map((Icon, i) => (
                  <span key={i} className="flex h-[26px] items-center justify-center rounded-[7px] border border-line/85 bg-raised/60">
                    <span className="flex size-[16px] items-center justify-center rounded-[4px] bg-accent-soft text-accent-text">
                      <Icon className="size-2.5" />
                    </span>
                  </span>
                ))}
              </div>
              <div className="truncate border-t border-line px-2 pt-2 text-[7.5px] font-semibold uppercase tracking-wide text-fg-3">
                {t("Ghi chú đã lưu")}
              </div>
              {saved && (
                <div className="g-pop mx-2 mt-1.5 rounded-[7px] border border-accent/40 bg-accent-soft/40 p-1.5">
                  <MessageSquareQuote className="size-2.5 text-accent-text" />
                  <Line w={86} className="mt-1" />
                  <Line w={52} className="mt-1" />
                </div>
              )}
            </Panel>
          </>
        );
      }}
    </Stage>
  );
}

/** Kiểm tra trích dẫn: rê chuột lên [1] xem nhanh → bấm → đoạn gốc tô sáng ở cột trái → ← quay lại. */
const CITE_BEATS = [500, 700, 1600, 280, 2200, 650, 280, 1200];
const CITE_REST = { x: 330, y: 200 };
const CITE_CURSOR: Cur[] = [
  CITE_REST,
  { at: "c1" },
  { at: "c1" },
  { at: "c1", press: true },
  { at: "c1" },
  { at: "back" },
  { at: "back", press: true },
  CITE_REST,
];

export function CiteScene({ paused }: SceneProps) {
  const source = t("Giáo trình chương 1");
  return (
    <Stage size={SIZE.cite} beats={CITE_BEATS} still={4} paused={paused} label={t("Đoạn gốc được tô sáng trong nguồn")} cursor={(s) => CITE_CURSOR[s]}>
      {(s) => {
        const hover = s === 2;
        const open = s >= 3 && s <= 6;
        return (
          <>
            <Panel className="left-[10px] top-[10px] h-[212px] w-[140px]">
              {/* Danh sách nguồn ⇄ trình đọc nguồn (đoạn gốc được tô sáng) */}
              <div className="relative h-[30px] shrink-0 border-b border-line">
                <div className={`absolute inset-0 ${vis(!open)}`}>
                  <Head icon={FileText} label={t("Nguồn")} />
                </div>
                <div className={`absolute inset-0 flex items-center gap-1.5 px-2 ${vis(open)}`}>
                  <span data-c="back" className="flex size-[18px] shrink-0 items-center justify-center rounded-[5px] text-fg-2">
                    <ArrowLeft className="size-3" />
                  </span>
                  <FileText className="size-3 shrink-0 text-fg-3" />
                  <span className="min-w-0 flex-1 truncate text-[10px] font-medium text-fg">{source}</span>
                </div>
              </div>
              <div className="relative min-h-0 flex-1">
                <div className={`absolute inset-0 space-y-2.5 px-2 pt-2.5 ${vis(!open)}`}>
                  <div className="flex items-center gap-1.5">
                    <FileText className="size-2.5 shrink-0 text-fg-3" />
                    <span className="min-w-0 flex-1 truncate text-[9.5px] text-fg">{source}</span>
                    <Tick />
                  </div>
                  {[64, 50].map((w) => (
                    <div key={w} className="flex items-center gap-1.5">
                      <FileText className="size-2.5 shrink-0 text-fg-3" />
                      <span className="min-w-0 flex-1">
                        <Line w={w} />
                      </span>
                      <Tick />
                    </div>
                  ))}
                </div>
                <div className={`absolute inset-0 space-y-[7px] px-2.5 pt-3 ${vis(open)}`}>
                  {[92, 86, 60].map((w, i) => (
                    <Line key={i} w={w} />
                  ))}
                  <div className={`-mx-1 space-y-[7px] rounded-[4px] border-b-[1.5px] border-accent/45 bg-accent-soft px-1 py-[5px] ${open ? "g-flash" : ""}`}>
                    {[96, 90, 72].map((w, i) => (
                      <Line key={i} w={w} tone="bg-fg-2/45" />
                    ))}
                  </div>
                  {[88, 94, 40].map((w, i) => (
                    <Line key={i} w={w} />
                  ))}
                </div>
              </div>
            </Panel>

            <Panel className="left-[156px] top-[10px] h-[212px] w-[234px]">
              <Head icon={MessageSquare} label={t("Trò chuyện")} />
              <div className="px-3 pt-2.5">
                <Bubble>{t(QUESTION)}</Bubble>
                <div className="mt-3">
                  <Answer rows={[[80, 1], [62], [86, 2], [46, 1]]} chipOn={open} c1="c1" />
                </div>
                <div className="mt-3 flex items-center gap-1.5 rounded-[8px] border border-line bg-subtle/45 px-2 py-1 text-[9px]">
                  <BookOpen className="size-2.5 shrink-0 text-accent-text" />
                  <span className="shrink-0 font-medium text-fg">{t("Nguồn")}</span>
                  <span className="h-2.5 w-px shrink-0 bg-line-strong/70" />
                  <span className="min-w-0 flex-1 truncate text-fg-2">{source}</span>
                  <span className="shrink-0 rounded-[4px] bg-raised/90 px-1 text-[8.5px] tabular-nums text-fg-3">3</span>
                </div>
              </div>
              {/* Thẻ xem nhanh khi rê chuột lên [1] */}
              <div className={`rb-float absolute left-[34px] top-[100px] w-[190px] rounded-[10px] border border-line-strong/70 bg-raised p-2.5 ${vis(hover)}`}>
                <div className="flex items-center gap-1.5 text-[9.5px]">
                  <span className="flex size-[14px] shrink-0 items-center justify-center rounded-[4px] bg-accent text-[8.5px] font-semibold text-accent-fg">1</span>
                  <FileText className="size-2.5 shrink-0 text-fg-3" />
                  <span className="min-w-0 flex-1 truncate font-medium text-fg">{source}</span>
                  <span className="shrink-0 rounded-[4px] bg-subtle px-1 py-px text-[8px] font-medium text-fg-2">{t("tr. {page}", { page: 12 })}</span>
                </div>
                <div className="mt-2 space-y-[6px] border-l-2 border-accent/45 pl-2">
                  <Line w={96} />
                  <Line w={88} />
                  <Line w={64} />
                </div>
                <div className="mt-2 flex items-center gap-0.5 text-[9px] font-medium text-accent-text">
                  {t("Mở trong nguồn")} <ArrowUpRight className="size-2.5" />
                </div>
              </div>
            </Panel>
          </>
        );
      }}
    </Stage>
  );
}

/** Chọn cách AI trả lời: mở hộp thoại → Hướng dẫn học tập → Dài hơn → Lưu. */
const STYLE_BEATS = [500, 700, 260, 600, 700, 280, 650, 280, 650, 280, 2100];
const STYLE_REST = { x: 250, y: 262 };
const STYLE_CURSOR: Cur[] = [
  STYLE_REST,
  { at: "sliders" },
  { at: "sliders", press: true },
  { at: "sliders" },
  { at: "learning", ay: 0.4 },
  { at: "learning", ay: 0.4, press: true },
  { at: "long" },
  { at: "long", press: true },
  { at: "save" },
  { at: "save", press: true },
  STYLE_REST,
];

const STYLES = [
  { key: "default", icon: MessageSquareText, label: N("Mặc định"), hint: N("Trả lời chính xác, có dẫn chứng từ tài liệu") },
  { key: "learning", icon: BookOpenCheck, label: N("Hướng dẫn học tập"), hint: N("Giảng giải dễ hiểu, kèm câu hỏi ôn tập") },
  { key: "custom", icon: PenLine, label: N("Tuỳ chỉnh"), hint: N("Bạn tự đặt vai trò và giọng văn cho AI") },
] as const;
const LENGTHS = [
  { key: "short", label: N("Ngắn hơn"), hint: N("Khoảng 80–150 từ, vào thẳng ý chính.") },
  { key: "default", label: N("Vừa"), hint: N("Hỏi nhanh thì vài câu, cần giải thích thì khoảng 250–600 từ.") },
  { key: "long", label: N("Dài hơn"), hint: N("Khoảng 700–1.500 từ, viết kỹ từng ý.") },
  { key: "adaptive", label: N("Linh hoạt"), hint: N("AI tự chọn độ dài: hỏi nhanh thì trả lời gọn, cần phân tích thì viết đầy đủ.") },
] as const;

export function StyleScene({ paused }: SceneProps) {
  return (
    <Stage size={SIZE.style} beats={STYLE_BEATS} still={8} paused={paused} label={t("Hộp thoại Tuỳ chỉnh cuộc trò chuyện")} cursor={(s) => STYLE_CURSOR[s]}>
      {(s) => {
        const dialog = s >= 3 && s <= 9;
        const style = s >= 5 ? "learning" : "default";
        const length = s >= 7 ? "long" : "default";
        return (
          <>
            <Panel className="inset-[12px]">
              <Head icon={MessageSquare} label={t("Trò chuyện")}>
                <span data-c="sliders" className={`flex size-[20px] items-center justify-center rounded-[6px] text-fg-3 ${s >= 2 && s <= 9 ? "bg-subtle text-fg" : ""}`}>
                  <SlidersHorizontal className="size-3" />
                </span>
                <Trash2 className="size-3 text-fg-3" />
              </Head>
              <div className="px-3 pt-3">
                <Bubble>
                  <Line w="110px" className="my-[3px]" tone="bg-fg-3/45" />
                </Bubble>
                <div className="mt-3">
                  <Answer rows={[[88, 1], [72], [92, 2], [80], [44, 1]]} />
                </div>
              </div>
            </Panel>

            <div className={`absolute inset-0 bg-[#191815]/20 transition-opacity duration-300 dark:bg-black/45 ${dialog ? "" : "opacity-0"}`} />
            <div className={`rb-float absolute left-[14px] top-[24px] w-[312px] rounded-[14px] border border-line-strong/70 bg-surface px-3 pb-2.5 pt-3 ${vis(dialog)}`}>
              <div className="flex items-center justify-between gap-2">
                <span className="truncate font-serif text-[13px] font-medium tracking-tight text-fg">{t("Tuỳ chỉnh cuộc trò chuyện")}</span>
                <X className="size-3.5 shrink-0 text-fg-3" />
              </div>
              <div className="mt-2.5 text-[10px] font-medium text-fg">{t("Kiểu trả lời")}</div>
              <div className="mt-1.5 grid grid-cols-3 gap-1.5">
                {STYLES.map(({ key, icon: Icon, label, hint }) => {
                  const on = style === key;
                  return (
                    <div
                      key={key}
                      data-c={key}
                      className={`h-[74px] rounded-[9px] border px-1.5 py-1.5 transition-colors duration-200 ${on ? "border-accent bg-accent-soft/60" : "border-line"}`}
                    >
                      {/* Biểu tượng một dòng riêng: tên kiểu dài (vd. tiếng Tây Ban Nha) vẫn đủ chỗ, không bị cắt chữ. */}
                      <div className={`text-[9.5px] font-medium leading-tight ${on ? "text-accent-text" : "text-fg"}`}>
                        <Icon className="mb-0.5 size-2.5" />
                        <span className="line-clamp-2 [overflow-wrap:anywhere]">{t(label)}</span>
                      </div>
                      <div className="mt-0.5 line-clamp-2 text-[8px] leading-snug text-fg-3">{t(hint)}</div>
                    </div>
                  );
                })}
              </div>
              <div className="mt-3 text-[10px] font-medium text-fg">{t("Độ dài câu trả lời")}</div>
              <div className="mt-1.5 flex rounded-[9px] border border-line bg-subtle/70 p-[2px]">
                {LENGTHS.map(({ key, label }) => {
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
              <div className="mt-1.5 line-clamp-2 h-[22px] text-[8.5px] leading-snug text-fg-3">{t(LENGTHS.find((l) => l.key === length)!.hint)}</div>
              <div className="mt-1.5 flex items-center justify-end gap-1.5 border-t border-line pt-2">
                <span className="rounded-[8px] px-2.5 py-1 text-[10px] font-medium text-fg-2">{t("Huỷ")}</span>
                <span data-c="save" className="rounded-[8px] bg-accent px-3 py-1 text-[10px] font-medium text-accent-fg">
                  {t("Lưu")}
                </span>
              </div>
            </div>

            <div className={`rb-float absolute bottom-[24px] left-1/2 flex max-w-[280px] -translate-x-1/2 items-center gap-1.5 rounded-[10px] border border-line-strong/70 bg-raised px-2.5 py-1.5 text-[10px] text-fg ${vis(s === 10)}`}>
              <CircleCheck className="size-3 shrink-0 text-ok" />
              <span className="truncate">{t("Đã lưu cấu hình cuộc trò chuyện")}</span>
            </div>
          </>
        );
      }}
    </Stage>
  );
}

/** Bộ đọc hiểu: bấm dòng cuối cột Nguồn → chọn bộ đọc theo ngữ cảnh → AI đọc lại nguồn ở nền. */
const EMBED_BEATS = [500, 700, 260, 1500, 700, 280, 450, 1500, 2300];
const EMBED_REST = { x: 268, y: 150 };
const EMBED_CURSOR: Cur[] = [
  EMBED_REST,
  { at: "badge", ax: 0.4, ay: 0.35 },
  { at: "badge", ax: 0.4, ay: 0.35, press: true },
  { at: "badge", ax: 0.4, ay: 0.35 },
  { at: "voyage", ax: 0.45 },
  { at: "voyage", ax: 0.45, press: true },
  { at: "voyage", ax: 0.45 },
  EMBED_REST,
  EMBED_REST,
];

export function EmbedScene({ paused }: SceneProps) {
  const local = t("E5 Small (chạy trên máy)");
  const voyage = t("Voyage Context 4 (đọc theo ngữ cảnh)");
  return (
    <Stage size={SIZE.embed} beats={EMBED_BEATS} still={3} paused={paused} label={t("Bảng chọn bộ đọc hiểu của notebook")} cursor={(s) => EMBED_CURSOR[s]}>
      {(s) => {
        const menu = s >= 3 && s <= 5;
        const picked = s >= 5;
        const options = [
          {
            key: "local",
            icon: (
              <span className="flex size-[18px] shrink-0 items-center justify-center rounded-[5px] border border-line bg-accent-soft text-accent-text">
                <Laptop className="size-2.5" />
              </span>
            ),
            label: local,
            on: !picked,
            isDefault: true,
            status: picked ? t("Đã đọc xong · đổi qua không tốn gì") : t("Đang dùng · đã đọc xong"),
            tone: "text-ok",
          },
          {
            key: "gemini",
            icon: <Logo id="gemini" box={18} />,
            label: "Gemini Embedding 2",
            on: false,
            status: t("Đã đọc xong · đổi qua không tốn gì"),
            tone: "text-ok",
          },
          {
            key: "voyage",
            icon: <Logo id="voyage" box={18} />,
            label: voyage,
            on: picked,
            status: picked ? t("Đang dùng · đang đọc {pct}%", { pct: 0 }) : t("Chưa đọc · {cost}", { cost: "≈ $0.02" }),
            tone: picked ? "text-accent-text" : "text-fg-3",
          },
        ];
        return (
          <>
            <Panel className="inset-[12px]">
              <Head icon={FileText} label={t("Nguồn")}>
                <span className="rounded-[4px] bg-subtle px-1 py-px text-[9px] font-medium tabular-nums text-fg-3">3/3</span>
              </Head>
              <div className="px-2.5 pt-2.5">
                <span className="flex h-[27px] items-center justify-center gap-1 rounded-[9px] border border-line-strong/80 bg-raised text-[11px] font-medium text-fg">
                  <Plus className="size-3 text-accent-text" /> {t("Thêm nguồn")}
                </span>
              </div>
              <div className="space-y-2.5 px-3 pt-3">
                {[66, 52, 60].map((w) => (
                  <div key={w} className="flex items-center gap-1.5">
                    <FileText className="size-3 shrink-0 text-fg-3" />
                    <span className="min-w-0 flex-1">
                      <Line w={w} />
                    </span>
                    <Tick />
                  </div>
                ))}
              </div>
              <IndexLine c="badge" reading={s === 7} sub={s >= 6 ? voyage : local} />
            </Panel>

            {/* Bảng "Bộ đọc hiểu của sổ tay" mở lên từ dòng trạng thái */}
            <div className={`rb-float absolute bottom-[58px] left-[20px] w-[300px] rounded-[12px] border border-line-strong/70 bg-raised p-1.5 ${vis(menu)}`}>
              <div className="px-2 pb-1.5 pt-1">
                <div className="text-[10.5px] font-semibold text-fg">{t("Bộ đọc hiểu của sổ tay")}</div>
                <div className="mt-0.5 line-clamp-2 text-[8.5px] leading-snug text-fg-3">
                  {t("Mỗi bộ giữ phần đã đọc: đổi qua lại không phải đọc lại, chỉ nguồn mới thêm mới phải đọc.")}
                </div>
              </div>
              <div className="space-y-0.5">
                {options.map((o) => (
                  <div
                    key={o.key}
                    data-c={o.key}
                    className={`flex items-start gap-1.5 rounded-[8px] px-2 py-1.5 transition-colors duration-200 ${o.on ? "bg-accent-soft/70" : ""}`}
                  >
                    <span className="mt-px">{o.icon}</span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-1">
                        <span className={`truncate text-[10.5px] text-fg ${o.on ? "font-semibold" : "font-medium"}`}>{o.label}</span>
                        {o.on && <Check className="size-2.5 shrink-0 text-accent-text" />}
                        {o.isDefault && (
                          <span className="shrink-0 rounded-[3px] bg-muted/80 px-1 text-[7.5px] font-semibold uppercase tracking-wide text-fg-3">
                            {t("Mặc định")}
                          </span>
                        )}
                      </span>
                      <span className={`block truncate text-[9px] leading-snug tabular-nums ${o.tone}`}>{o.status}</span>
                    </span>
                  </div>
                ))}
              </div>
              <div className="mt-1 flex items-center gap-1.5 border-t border-line px-2 pb-0.5 pt-1.5 text-[10px] text-fg-2">
                <Settings2 className="size-3 text-fg-3" /> {t("Quản lý bộ đọc hiểu")}
              </div>
            </div>
          </>
        );
      }}
    </Stage>
  );
}
