import {
  BrainCircuit,
  Check,
  ChevronDown,
  CircleCheck,
  CircleDashed,
  ClipboardPaste,
  Copy,
  ExternalLink,
  FileText,
  FileUp,
  Folder,
  HardDrive,
  KeyRound,
  Link2,
  Loader2,
  PiggyBank,
  Pin,
  Plus,
  Upload,
  X,
} from "lucide-react";
import { t } from "../../../i18n";
import { dur, Head, Line, Logo, Panel, Stage, Tick, typing, vis, type Cur, type SceneProps } from "./Stage";
import { SIZE } from "./sizes";

/** Chương 1 "Bắt đầu": kết nối hãng AI, tạo notebook, thêm tài liệu. */

const REST = { x: 304, y: 214 };
const KEY = "AIzaSy••••••••••7Qx0";
const KEY_HINT = "…7Qx0";

/** Lấy key ở trang của hãng → dán → Lưu key → "Đã có key". */
const KEY_BEATS = [500, 750, 260, 650, 320, 750, 320, 700, 300, 900, 2300];
const KEY_CURSOR: Cur[] = [
  REST,
  { at: "getkey" },
  { at: "getkey", press: true },
  { at: "copy" },
  { at: "copy", press: true },
  { at: "input", ax: 0.3 },
  { at: "input", ax: 0.3, press: true },
  { at: "save" },
  { at: "save", press: true },
  { at: "save" },
  REST,
];

export function KeysScene({ paused }: SceneProps) {
  return (
    <Stage size={SIZE.keys} beats={KEY_BEATS} still={10} paused={paused} label={t("Trang Cài đặt, mục AI & API key")} cursor={(s) => KEY_CURSOR[s]}>
      {(s) => {
        const site = s === 3 || s === 4;
        const pasted = s >= 6 && s < 10;
        const checking = s === 8 || s === 9;
        const saved = s >= 10;
        return (
          <div className="absolute inset-0 p-[14px]">
            {/* Thanh tab của Cài đặt (chữ dài thì mờ dần ở mép phải) */}
            <div className="flex overflow-hidden rounded-[9px] border border-line bg-subtle/75 p-[2px] text-[10.5px] [mask-image:linear-gradient(90deg,#000_78%,transparent)]">
              <span className="flex shrink-0 items-center gap-1 rounded-[7px] bg-raised px-2 py-[3px] font-medium text-fg shadow-[0_1px_2px_rgba(25,24,21,0.06)]">
                <KeyRound className="size-3 text-accent-text" /> {t("AI & API key||tab")}
              </span>
              <span className="flex shrink-0 items-center gap-1 px-2 py-[3px] text-fg-2">
                <BrainCircuit className="size-3" /> {t("Đọc hiểu nguồn||tab")}
              </span>
              <span className="flex shrink-0 items-center gap-1 px-2 py-[3px] text-fg-2">
                <PiggyBank className="size-3" /> {t("Chi phí & sao lưu||tab")}
              </span>
              <span className="flex shrink-0 items-center gap-1 px-2 py-[3px] text-fg-2">
                <HardDrive className="size-3" /> {t("Lưu trữ||tab")}
              </span>
            </div>

            {/* Thẻ Google Gemini đang mở */}
            <div className="rb-card mt-[10px] overflow-hidden rounded-[12px] border border-line-strong bg-surface">
              <div className="flex items-center gap-2.5 px-3 py-2.5">
                <Logo id="gemini" />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[12.5px] font-medium text-fg">Google Gemini</div>
                  <Line w={42} className="mt-1.5" />
                </div>
                <span className="grid shrink-0 justify-items-end text-[10px] font-medium [&>*]:[grid-area:1/1]">
                  <span className={`flex items-center gap-1 text-fg-3 transition duration-300 ${saved ? "opacity-0" : ""}`}>
                    <CircleDashed className="size-3" /> {t("Chưa có key")}
                  </span>
                  <span className={`flex items-center gap-1 whitespace-nowrap text-ok transition duration-300 ${saved ? "" : "scale-90 opacity-0"}`}>
                    <CircleCheck className="size-3" /> {t("Đã có key")}
                    <span className="font-mono text-[9px] font-normal text-fg-3">{KEY_HINT}</span>
                  </span>
                </span>
                <span className={`relative h-[15px] w-[26px] shrink-0 rounded-full bg-ok transition duration-300 ${saved ? "" : "opacity-0"}`}>
                  <span className="absolute left-[13px] top-[2px] size-[11px] rounded-full bg-raised shadow-[0_1px_2px_rgba(25,24,21,0.25)]" />
                </span>
                <ChevronDown className="size-3.5 shrink-0 rotate-180 text-fg-3" />
              </div>
              <div className="border-t border-line px-3 pb-3 pt-2.5">
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="text-[10.5px] font-medium text-fg-2">{t("API key")}</span>
                  <span data-c="getkey" className="inline-flex items-center gap-0.5 text-[10.5px] font-medium text-accent-text">
                    {t("Lấy key")} <ExternalLink className="size-2.5" />
                  </span>
                </div>
                <div className="flex gap-2">
                  <div
                    data-c="input"
                    className={`flex h-[30px] min-w-0 flex-1 items-center rounded-[9px] border bg-raised px-2.5 transition duration-200 ${
                      pasted && !checking ? "border-accent ring-3 ring-accent-soft" : "border-line-strong/80"
                    }`}
                  >
                    {pasted ? (
                      <span className="g-in truncate font-mono text-[10.5px] text-fg">{KEY}</span>
                    ) : (
                      <span className="truncate text-[10.5px] text-fg-3">
                        {saved ? t("Đã lưu {hint} · dán key mới để thay", { hint: KEY_HINT }) : t("Dán API key vào đây")}
                      </span>
                    )}
                  </div>
                  <span
                    data-c="save"
                    className={`inline-flex h-[30px] shrink-0 items-center gap-1 rounded-[9px] bg-accent px-3 text-[11px] font-medium text-accent-fg transition duration-200 ${
                      pasted ? "" : "opacity-50"
                    }`}
                  >
                    {checking && <Loader2 className="size-3 animate-spin" />}
                    {checking ? t("Đang kiểm tra…") : t("Lưu key")}
                  </span>
                </div>
              </div>
            </div>

            {/* Hãng khác, chưa có key */}
            <div className="rb-card mt-2 flex items-center gap-2.5 rounded-[12px] border border-line bg-surface px-3 py-2">
              <Logo id="openai" box={22} />
              <span className="min-w-0 flex-1 truncate text-[12px] font-medium text-fg">OpenAI</span>
              <span className="flex shrink-0 items-center gap-1 text-[10px] font-medium text-fg-3">
                <CircleDashed className="size-3" /> {t("Chưa có key")}
              </span>
              <ChevronDown className="size-3.5 shrink-0 text-fg-3" />
            </div>

            {/* Trang lấy key của hãng (mở ở tab mới) */}
            <div className={`rb-float absolute right-[18px] top-[46px] w-[196px] overflow-hidden rounded-[10px] border border-line-strong/70 bg-raised ${vis(site)}`}>
              <div className="flex items-center gap-1 border-b border-line bg-subtle/80 px-2 py-1.5">
                <span className="size-[6px] rounded-full bg-[#ec6a5e]" />
                <span className="size-[6px] rounded-full bg-[#f4bf4f]" />
                <span className="size-[6px] rounded-full bg-[#61c554]" />
                <span className="ml-1.5 min-w-0 flex-1 truncate rounded-[5px] bg-surface px-1.5 py-[2px] text-[8.5px] text-fg-3">
                  aistudio.google.com
                </span>
              </div>
              <div className="p-2.5">
                <Line w={52} />
                <Line w={84} className="mt-1.5" />
                <div className="mt-2.5 flex items-center gap-1.5 rounded-[7px] border border-line bg-surface py-1.5 pl-2 pr-1">
                  <span className="min-w-0 flex-1 truncate font-mono text-[9.5px] text-fg">{KEY}</span>
                  <span data-c="copy" className="flex size-[18px] items-center justify-center rounded-[5px] bg-subtle">
                    {s >= 4 ? <Check className="size-3 text-ok" /> : <Copy className="size-3 text-fg-2" />}
                  </span>
                </div>
              </div>
            </div>
          </div>
        );
      }}
    </Stage>
  );
}

/** Tạo notebook (đặt tên) → thẻ mới hiện ra → bấm ghim: thẻ lên đầu danh sách. */
const NEW_BEATS = [500, 700, 260, 1350, 650, 260, 900, 700, 260, 2300];
const NEW_CURSOR: Cur[] = [
  { x: 300, y: 232 },
  { at: "new" },
  { at: "new", press: true },
  { at: "new" },
  { at: "create" },
  { at: "create", press: true },
  { at: "create" },
  { at: "pin" },
  { at: "pin", press: true },
  { x: 300, y: 232 },
];
const SLOT = 126;

function NbCard({ slot, emoji, title, n, pinned, pin, isNew }: {
  slot: number;
  emoji: string;
  title: string;
  n: number;
  pinned?: boolean;
  pin?: string;
  isNew?: boolean;
}) {
  return (
    // Đổi chỗ bằng `left` (không dùng transform) để con trỏ đo đúng vị trí nút ghim của thẻ.
    <div
      className="absolute top-[76px] h-[150px] w-[118px] transition-[left] duration-700 ease-[cubic-bezier(0.65,0,0.35,1)]"
      style={{ left: 16 + slot * SLOT }}
    >
      <div className={`rb-card flex size-full flex-col rounded-[12px] border bg-surface p-2.5 ${isNew ? "g-pop" : ""} ${pinned ? "border-line-strong" : "border-line"}`}>
        <div className="flex items-start justify-between">
          <span className="font-emoji flex size-[28px] items-center justify-center rounded-[8px] border border-line/80 bg-subtle/70 text-[15px] leading-none">
            {emoji}
          </span>
          <span data-c={pin} className={`flex size-[18px] items-center justify-center rounded-[5px] transition-colors duration-200 ${pinned ? "text-accent-text" : "text-fg-3/60"}`}>
            <Pin className="size-3" fill={pinned ? "currentColor" : "none"} />
          </span>
        </div>
        <div className="mt-auto">
          <div className="line-clamp-2 font-serif text-[12.5px] font-medium leading-snug text-fg">{title}</div>
          <div className="mt-1.5 flex items-center justify-between gap-1 border-t border-line/65 pt-1.5">
            <Line w={34} />
            <span className="shrink-0 rounded-[4px] bg-subtle px-1 py-px text-[8.5px] font-medium text-fg-2">{t("{n} nguồn", { n })}</span>
          </div>
        </div>
      </div>
    </div>
  );
}

export function CreateScene({ paused }: SceneProps) {
  return (
    <Stage size={SIZE.create} beats={NEW_BEATS} still={9} paused={paused} label={t("Danh sách notebook")} cursor={(s) => NEW_CURSOR[s]}>
      {(s) => {
        const dialog = s >= 3 && s <= 5;
        const moved = s >= 9;
        const name = t("Báo cáo thị trường 2026");
        return (
          <div className="absolute inset-0">
            <div className="flex items-start justify-between gap-3 px-[16px] pt-[16px]">
              <div className="min-w-0">
                <div className="truncate font-serif text-[19px] font-medium leading-tight tracking-tight text-fg">{t("Notebook của bạn")}</div>
                <Line w="150px" className="mt-2" />
              </div>
              <span data-c="new" className="inline-flex h-[28px] shrink-0 items-center gap-1 rounded-[9px] bg-accent px-2.5 text-[11px] font-medium text-accent-fg shadow-[0_1px_2px_rgba(25,24,21,0.12)]">
                <Plus className="size-3" /> {t("Tạo notebook")}
              </span>
            </div>

            <NbCard slot={moved ? 1 : 0} emoji="📒" title={t("Kinh tế vĩ mô - ôn thi")} n={3} />
            <NbCard slot={moved ? 2 : 1} emoji="📘" title={t("Luận văn - chương 2")} n={1} />
            {s >= 6 && <NbCard slot={moved ? 0 : 2} emoji="📗" title={name} n={0} pin="pin" pinned={s >= 8} isNew />}

            {/* Hộp thoại "Tạo notebook mới" */}
            <div className={`absolute inset-0 bg-[#191815]/20 transition-opacity duration-300 dark:bg-black/45 ${dialog ? "" : "opacity-0"}`} />
            <div className={`rb-float absolute left-[70px] top-[50px] w-[260px] rounded-[14px] border border-line-strong/70 bg-surface p-3.5 ${vis(dialog)}`}>
              <div className="font-serif text-[14px] font-medium tracking-tight text-fg">{t("Tạo notebook mới")}</div>
              <div className="mt-3 text-[10px] font-medium text-fg-2">{t("Tên notebook")}</div>
              <div className="mt-1 flex h-[28px] items-center overflow-hidden rounded-[8px] border border-accent bg-raised px-2 ring-3 ring-accent-soft">
                {s >= 3 && (
                  <span className="g-type text-[11px] text-fg" style={typing(950, 16, 250)}>
                    {name}
                  </span>
                )}
              </div>
              <div className="mt-3.5 flex items-center justify-end gap-1.5">
                <span className="rounded-[8px] px-2.5 py-1 text-[10.5px] font-medium text-fg-2">{t("Huỷ")}</span>
                <span data-c="create" className="rounded-[8px] bg-accent px-2.5 py-1 text-[10.5px] font-medium text-accent-fg">
                  {t("Tạo notebook")}
                </span>
              </div>
            </div>
          </div>
        );
      }}
    </Stage>
  );
}

/** Thêm nguồn: kéo tệp vào hộp thoại → nguồn mới đang xử lý → AI đọc hiểu xong. */
const ADD_BEATS = [500, 700, 260, 650, 900, 420, 1300, 1400, 2300];
const ADD_REST = { x: 262, y: 282 };

function FileChip() {
  return (
    <span className="rb-float flex items-center gap-1 whitespace-nowrap rounded-[7px] border border-line-strong/70 bg-raised px-1.5 py-1 text-[9.5px] font-medium text-fg">
      <FileText className="size-3 text-danger" /> {t("Giáo trình chương 1.pdf")}
    </span>
  );
}

export function AddScene({ paused }: SceneProps) {
  const cursor = (s: number): Cur =>
    [
      ADD_REST,
      { at: "add" },
      { at: "add", press: true },
      { x: 236, y: 280, carry: <FileChip /> },
      { at: "drop", ay: 0.62, carry: <FileChip /> },
      { at: "drop", ay: 0.62, press: true, carry: <FileChip /> },
      ADD_REST,
      ADD_REST,
      ADD_REST,
    ][s];
  return (
    <Stage size={SIZE.add} beats={ADD_BEATS} still={8} paused={paused} label={t("Hộp thoại Thêm nguồn tài liệu")} cursor={cursor}>
      {(s) => {
        const dialog = s >= 3 && s <= 5;
        const added = s >= 6;
        const reading = s === 7;
        return (
          <>
            <Panel className="inset-[12px]">
              <Head icon={FileText} label={t("Nguồn")}>
                <span className="rounded-[4px] bg-subtle px-1 py-px text-[9px] font-medium tabular-nums text-fg-3">{added ? "3/3" : "2/2"}</span>
              </Head>
              <div className="px-2.5 pt-2.5">
                <span data-c="add" className="flex h-[27px] items-center justify-center gap-1 rounded-[9px] border border-line-strong/80 bg-raised text-[11px] font-medium text-fg">
                  <Plus className="size-3 text-accent-text" /> {t("Thêm nguồn")}
                </span>
                <div className="mt-2 flex items-center justify-between border-b border-line/70 px-1.5 pb-1.5 text-[9.5px] text-fg-3">
                  <span className="truncate">{t("Chọn tất cả nguồn")}</span>
                  <Tick />
                </div>
              </div>
              <div className="space-y-0.5 px-2.5 pt-1.5">
                {added && (
                  <div className="g-pop rounded-[8px] bg-accent-soft/40 px-1.5 py-1.5">
                    <div className="flex items-center gap-1.5">
                      <FileText className="size-3 shrink-0 text-fg-3" />
                      <span className="min-w-0 flex-1 truncate text-[10.5px] text-fg">{t("Giáo trình chương 1.pdf")}</span>
                      {s === 6 ? <Loader2 className="size-3 shrink-0 animate-spin text-accent-text" /> : <Tick className="g-in" />}
                    </div>
                    <div className="pl-[18px] text-[9px] text-fg-3">{s === 6 ? t("Đang xử lý…") : t("{n} trang", { n: 24 })}</div>
                    {s === 6 && (
                      <span className="ml-[18px] mt-1 block h-[3px] overflow-hidden rounded-full bg-muted">
                        <span className="g-fill block h-full rounded-full bg-accent" style={dur(1150)} />
                      </span>
                    )}
                  </div>
                )}
                <div className="flex items-center gap-1.5 px-1.5 py-1.5">
                  <Folder className="size-3 shrink-0 text-accent-text" />
                  <span className="min-w-0 flex-1 truncate text-[10.5px] font-medium text-fg">{t("Bài giảng")}</span>
                  <Tick />
                </div>
                {[58, 46].map((w) => (
                  <div key={w} className="flex items-center gap-1.5 py-1.5 pl-5 pr-1.5">
                    <FileText className="size-3 shrink-0 text-fg-3" />
                    <span className="min-w-0 flex-1">
                      <Line w={w} />
                    </span>
                    <Tick />
                  </div>
                ))}
              </div>
              <IndexLine reading={reading} sub={t("E5 Small (chạy trên máy)")} />
            </Panel>

            {/* Hộp thoại "Thêm nguồn tài liệu" */}
            <div className={`absolute inset-0 rounded-[13px] bg-[#191815]/20 transition-opacity duration-300 dark:bg-black/45 ${dialog ? "" : "opacity-0"}`} />
            <div className={`rb-float absolute left-[20px] top-[34px] w-[300px] rounded-[14px] border border-line-strong/70 bg-surface p-3 ${vis(dialog)}`}>
              <div className="flex items-center justify-between">
                <span className="font-serif text-[13.5px] font-medium tracking-tight text-fg">{t("Thêm nguồn tài liệu")}</span>
                <X className="size-3.5 text-fg-3" />
              </div>
              <div className="mt-2.5 grid grid-cols-3 gap-0.5 rounded-[9px] border border-line bg-subtle/70 p-[2px] text-[9.5px]">
                {[
                  { icon: FileUp, label: t("Tải tệp") },
                  { icon: ClipboardPaste, label: t("Dán văn bản") },
                  { icon: Link2, label: t("Trang web") },
                ].map(({ icon: Icon, label }, i) => (
                  <span
                    key={label}
                    className={`flex min-w-0 items-center justify-center gap-1 rounded-[7px] py-[4px] ${i === 0 ? "bg-raised font-medium text-fg shadow-[0_1px_2px_rgba(25,24,21,0.06)]" : "text-fg-2"}`}
                  >
                    <Icon className={`size-3 shrink-0 ${i === 0 ? "text-accent-text" : ""}`} />
                    <span className="truncate">{label}</span>
                  </span>
                ))}
              </div>
              <div
                data-c="drop"
                className={`mt-2.5 flex flex-col items-center rounded-[11px] border border-dashed px-3 pb-3.5 pt-3 text-center transition duration-200 ${
                  s === 5 ? "border-accent bg-accent-soft/55" : "border-line-strong bg-subtle/30"
                }`}
              >
                <span className="flex size-[28px] items-center justify-center rounded-[8px] border border-accent/25 bg-accent-soft text-accent-text">
                  <Upload className="size-3.5" />
                </span>
                <span className="mt-2 text-[10.5px] font-medium leading-snug text-fg">{t("Kéo thả tệp vào đây hoặc bấm để chọn")}</span>
                <span className="mt-1 line-clamp-2 text-[8.5px] leading-snug text-fg-3">
                  {t("PDF, Word, PowerPoint, Excel, EPUB, HTML, ODT/ODS/ODP, TXT, MD, ảnh (PNG/JPG/WebP) · tối đa 50 MB mỗi tệp")}
                </span>
              </div>
            </div>
          </>
        );
      }}
    </Stage>
  );
}

/** Dòng trạng thái cuối cột Nguồn: AI đang / đã đọc hiểu nguồn (bấm để đổi bộ đọc hiểu). */
export function IndexLine({ reading, sub, c }: { reading: boolean; sub: string; c?: string }) {
  return (
    <div data-c={c} className="mt-auto border-t border-line px-2.5 py-1.5">
      <div className={`flex items-center gap-1.5 text-[10px] ${reading ? "text-accent-text" : "text-ok"}`}>
        {reading ? <Loader2 className="size-3 shrink-0 animate-spin" /> : <BrainCircuit className="size-3 shrink-0" />}
        <span className="min-w-0 flex-1 truncate">{reading ? t("AI đang đọc hiểu nguồn…") : t("AI đã đọc hiểu xong nguồn")}</span>
        <ChevronDown className="size-3 shrink-0 text-fg-3" />
      </div>
      <div className="mt-0.5 truncate pl-[18px] text-[9px] text-fg-3">{sub}</div>
      {reading && (
        <span className="mt-1 block h-[3px] overflow-hidden rounded-full bg-muted">
          <span className="g-fill block h-full rounded-full bg-accent" style={dur(1250)} />
        </span>
      )}
    </div>
  );
}
