import {
  ArrowLeft,
  BookOpenCheck,
  CalendarClock,
  CircleCheck,
  ClipboardCheck,
  Download,
  FileText,
  Layers,
  ListTree,
  Loader2,
  Network,
  Sparkles,
  Trash2,
} from "lucide-react";
import { N, t } from "../../../i18n";
import { Chip, Head, Line, Panel, Stage, vis, type Cur, type SceneProps } from "./Stage";
import { SIZE } from "./sizes";

/** Chương 3 "Studio": tạo ghi chú tóm tắt, làm bài kiểm tra, lật thẻ ghi nhớ. */

const TILES = [
  { key: "summary", icon: FileText, label: N("Tóm tắt nguồn"), hint: N("Ý chính của các nguồn") },
  { key: "review", icon: BookOpenCheck, label: N("Ôn tập & Câu hỏi"), hint: N("FAQ / hướng dẫn ôn theo chủ đề") },
  { key: "outline", icon: ListTree, label: N("Mục lục chủ đề"), hint: N("Nhóm nội dung theo chủ đề") },
  { key: "timeline", icon: CalendarClock, label: N("Dòng thời gian"), hint: N("Sự kiện theo trình tự") },
  { key: "mindmap", icon: Network, label: N("Sơ đồ tư duy"), hint: N("Vẽ nhánh ý theo chủ đề") },
  { key: "quiz", icon: ClipboardCheck, label: N("Bài kiểm tra"), hint: N("Trắc nghiệm A-B-C-D, 5-50 câu") },
] as const;

/** Bấm "Tóm tắt nguồn" → đang viết → ghi chú có trích dẫn mở ra, tải về .md được. */
const STUDIO_BEATS = [500, 700, 280, 1500, 1900, 700, 1800];
const STUDIO_REST = { x: 262, y: 290 };
const STUDIO_CURSOR: Cur[] = [
  STUDIO_REST,
  { at: "summary", ax: 0.4 },
  { at: "summary", ax: 0.4, press: true },
  STUDIO_REST,
  STUDIO_REST,
  { at: "dl" },
  { at: "dl" },
];

export function StudioScene({ paused }: SceneProps) {
  return (
    <Stage size={SIZE.studio} beats={STUDIO_BEATS} still={6} paused={paused} label={t("Ghi chú tóm tắt do Studio tạo")} cursor={(s) => STUDIO_CURSOR[s]}>
      {(s) => {
        const running = s === 3;
        const note = s >= 4;
        return (
          <Panel className="inset-[12px]">
            <Head icon={Sparkles} label={t("Studio")} />
            <div className="grid grid-cols-2 gap-1.5 px-2.5 pt-2.5">
              {TILES.map(({ key, icon: Icon, label, hint }) => {
                const on = key === "summary" && (s === 2 || running);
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
                <span className="min-w-0 flex-1 truncate">{t("Tóm tắt nguồn")}</span>
              </div>
              <div className="mt-0.5 truncate pl-[18px] text-[9px] text-fg-3">{t("Đang viết kết quả…")}</div>
              <span className="mt-1.5 block h-[3px] overflow-hidden rounded-full bg-muted">
                <span className="rb-indeterminate block h-full w-1/3 rounded-full bg-accent" />
              </span>
            </div>

            {/* Ghi chú vừa tạo mở ra trong cột Studio */}
            <div className={`absolute inset-0 flex flex-col bg-surface transition duration-300 ease-out ${note ? "" : "pointer-events-none translate-x-3 opacity-0"}`}>
              <div className="flex h-[30px] shrink-0 items-center gap-1.5 border-b border-line px-2">
                <ArrowLeft className="size-3 shrink-0 text-fg-2" />
                <span className="min-w-0 flex-1 truncate font-serif text-[11.5px] font-medium text-fg">{t("Tóm tắt nguồn")}</span>
                <span data-c="dl" className={`flex size-[18px] items-center justify-center rounded-[5px] text-fg-3 transition-colors ${s === 6 ? "bg-subtle text-fg" : ""}`}>
                  <Download className="size-3" />
                </span>
                <Trash2 className="size-3 shrink-0 text-fg-3" />
              </div>
              <div className="min-h-0 flex-1 px-3 pt-2.5">
                <Line w={30} tone="bg-fg-3/25" />
                <Line w={36} className="mt-3" tone="bg-fg/55" h={7} />
                <div className="mt-3 space-y-2.5">
                  {([[88, 1], [72, 2], [80, 1], [58, 3]] as const).map(([w, n], i) => (
                    <div key={i} className={`flex items-center gap-1.5 ${note ? "g-stream" : ""}`} style={{ animationDelay: `${250 + i * 300}ms` }}>
                      <span className="size-[4px] shrink-0 rounded-full bg-fg-3" />
                      <Line w={`${w}%`} tone="bg-fg-3/40" />
                      <Chip n={n} />
                    </div>
                  ))}
                </div>
              </div>
              <div className="flex justify-end border-t border-line px-2.5 py-1.5">
                <span className="rounded-[7px] border border-line-strong/80 bg-raised px-2 py-0.5 text-[9.5px] font-medium text-fg">{t("Sửa nội dung")}</span>
              </div>
              <div className={`absolute right-[6px] top-[32px] max-w-[200px] truncate rounded-[6px] bg-fg px-1.5 py-[3px] text-[9px] text-canvas ${vis(s === 6)}`}>
                {t("Tải về Markdown (.md)")}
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
