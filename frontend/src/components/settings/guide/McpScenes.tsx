import type { ReactNode } from "react";
import { ArrowUp, Check, CircleCheck, Copy, FileJson, FileText, Loader2, Plus, Wrench, X } from "lucide-react";
import { AppLogo } from "../../common/AppLogo";
import { t } from "../../../i18n";
import { installCommand, manualConfig, type McpApp, type McpOs } from "../mcpApps";
import { Line, Stage, typing, vis, type Cur, type SceneProps } from "./Stage";
import { MCP_SIZE } from "./sizes";

/**
 * Ảnh minh hoạ động của Cài đặt → MCP: mở cửa sổ lệnh, dán lệnh nối, mở lại ứng dụng, hỏi thử (và tự dán cấu hình cho
 * ứng dụng khác). Vẽ theo ứng dụng và hệ điều hành đang chọn. Chữ trong cửa sổ lệnh giữ nguyên như lệnh thật.
 */

export interface McpSceneProps extends SceneProps {
  app: McpApp;
  /** Tên hiển thị trong cảnh. */
  name: string;
  os: McpOs;
}

const PROMPT: Record<McpOs, string> = { win: "C:\\Users\\you>", mac: "you@mac ~ %", linux: "you@pc:~$" };

// ------------------------------------------------------------------ mảnh vẽ chung

/** Logo ứng dụng trong ô viền; ứng dụng khác dùng biểu tượng chung. */
function AppTile({ app, box }: { app: McpApp; box: number }) {
  return (
    <span className="flex shrink-0 items-center justify-center rounded-[6px] border border-line bg-raised" style={{ width: box, height: box }}>
      {app.logo ? (
        <img
          src={`${import.meta.env.BASE_URL}logos/${app.logo}`}
          alt=""
          draggable={false}
          className={`size-[68%] object-contain ${app.mono ? "dark:invert" : ""}`}
        />
      ) : (
        <Wrench className="size-[56%] text-accent-text" />
      )}
    </span>
  );
}

/** Nút của cửa sổ: chấm tròn bên trái (macOS) hoặc dấu X bên phải. */
function WindowBar({ os, title, icon, dark, close }: { os: McpOs; title: string; icon?: ReactNode; dark?: boolean; close?: string }) {
  const mac = os === "mac";
  return (
    <div className={`flex h-[20px] shrink-0 items-center gap-1.5 border-b px-2 ${dark ? "border-white/10 bg-white/8" : "border-line bg-subtle/80"}`}>
      {mac && (
        <span className="flex gap-1">
          <span data-c={close} className="size-[7px] rounded-full bg-[#ec6a5e]" />
          <span className="size-[7px] rounded-full bg-[#f4bf4f]" />
          <span className="size-[7px] rounded-full bg-[#61c554]" />
        </span>
      )}
      {icon}
      <span className={`min-w-0 flex-1 truncate text-[9px] font-medium ${dark ? "text-white/70" : "text-fg-2"}`}>{title}</span>
      {!mac && (
        <span data-c={close} className="flex size-[14px] items-center justify-center rounded-[4px]">
          <X className={`size-[10px] ${dark ? "text-white/60" : "text-fg-3"}`} />
        </span>
      )}
    </div>
  );
}

/** Cửa sổ lệnh (luôn nền tối như cửa sổ thật). */
function Term({ os, title, c, className, children }: { os: McpOs; title: string; c?: string; className: string; children: ReactNode }) {
  return (
    <div data-c={c} className={`absolute flex flex-col overflow-hidden rounded-[9px] border border-black/30 bg-[#1d1c19] shadow-[0_8px_22px_rgba(25,24,21,0.22)] dark:border-white/15 ${className}`}>
      <WindowBar os={os} title={title} dark />
      <div className="min-h-0 flex-1 px-2.5 py-2 font-mono text-[9.5px] leading-[1.55] text-[#ece8dd]">{children}</div>
    </div>
  );
}

const Caret = () => <span className="ml-[2px] inline-block h-[10px] w-[5px] translate-y-[1.5px] bg-[#ece8dd]/80" />;

/** Một phím trên bàn phím; `on`: đang nhấn. */
function Key({ on, children }: { on: boolean; children: ReactNode }) {
  return (
    <span
      className={`inline-flex h-[21px] items-center gap-1 rounded-[6px] border px-2 text-[10px] font-medium transition duration-200 ${
        on
          ? "translate-y-px border-accent bg-accent text-accent-fg"
          : "border-line-strong bg-raised text-fg-2 shadow-[0_1.5px_0_var(--rb-line-strong)]"
      }`}
    >
      {children}
    </span>
  );
}

const WinIcon = () => (
  <svg viewBox="0 0 10 10" className="size-[9px]" fill="currentColor">
    <path d="M0 0h4.6v4.6H0zM5.4 0H10v4.6H5.4zM0 5.4h4.6V10H0zM5.4 5.4H10V10H5.4z" />
  </svg>
);

/** Dải bàn phím dưới cảnh: các phím theo thứ tự, phím đang nhấn sáng lên. */
function KeyStrip({ children }: { children: ReactNode }) {
  return (
    <div className="absolute inset-x-0 bottom-0 flex h-[38px] items-center justify-center gap-2 border-t border-line bg-surface">{children}</div>
  );
}

const Then = () => <span className="text-[10px] text-fg-3">→</span>;

// ------------------------------------------------------------------ 1. mở cửa sổ lệnh

const OPEN_BEATS = [900, 750, 1200, 850, 2900];
const OPEN_LINUX_BEATS = [1000, 900, 3000];

export function OpenTerminalScene({ paused, os }: McpSceneProps) {
  const linux = os === "linux";
  const word = os === "win" ? "cmd" : "terminal";
  const appName = os === "win" ? "Command Prompt" : "Terminal";
  return (
    <Stage
      size={MCP_SIZE.terminal}
      beats={linux ? OPEN_LINUX_BEATS : OPEN_BEATS}
      still={linux ? 2 : 4}
      paused={paused}
      label={t("Mở cửa sổ lệnh bằng bàn phím")}
    >
      {(s) => {
        const search = !linux && s >= 1 && s <= 3;
        const opened = linux ? s >= 2 : s >= 4;
        return (
          <div className="absolute inset-0">
            {/* Cửa sổ đang chạy ResearchBook: để nguyên */}
            <Term os={os} title="ResearchBook" className={`left-[18px] top-[16px] h-[104px] w-[204px] transition-opacity duration-300 ${opened ? "opacity-60" : ""}`}>
              <div className="flex items-center gap-1.5">
                <AppLogo size={13} /> <span className="font-semibold">ResearchBook</span>
              </div>
              <div className="mt-1 text-[8.5px] text-[#ece8dd]/65">Server: http://127.0.0.1:8000</div>
              <div className="mt-2 w-fit rounded-[5px] bg-[#61c554]/20 px-1.5 py-[2px] font-sans text-[8.5px] font-medium text-[#8fdc84]">
                {t("Cứ để cửa sổ này mở")}
              </div>
            </Term>

            {/* Ô tìm kiếm của máy */}
            {!linux && (
              <div className={`rb-float absolute left-[74px] top-[107px] w-[252px] rounded-[12px] border border-line-strong/70 bg-surface p-2.5 ${vis(search)}`}>
                <div className="flex h-[26px] items-center rounded-[8px] border border-accent bg-raised px-2.5 text-[11px] text-fg">
                  {s >= 2 && s <= 3 && (
                    <span className="g-type" style={typing(520, word.length, 200)}>
                      {word}
                    </span>
                  )}
                </div>
                <div className={`mt-2 flex items-center gap-2 rounded-[8px] px-2 py-1.5 transition duration-200 ${s >= 3 ? "bg-accent-soft" : ""} ${s >= 2 ? "opacity-100 delay-500" : "opacity-0"}`}>
                  <span className="flex size-[22px] items-center justify-center rounded-[6px] bg-[#1d1c19] font-mono text-[9px] text-[#ece8dd]">&gt;_</span>
                  <span className="text-[11px] font-medium text-fg">{appName}</span>
                </div>
              </div>
            )}

            {/* Cửa sổ lệnh mới */}
            {opened && (
              <Term os={os} title={appName} className="g-pop left-[128px] top-[64px] h-[122px] w-[254px]">
                {PROMPT[os]}
                <Caret />
              </Term>
            )}

            <KeyStrip>
              {os === "win" && (
                <Key on={s === 1}>
                  <WinIcon /> Windows
                </Key>
              )}
              {os === "mac" && <Key on={s === 1}>⌘ + Space</Key>}
              {linux ? (
                <Key on={s === 1}>Ctrl + Alt + T</Key>
              ) : (
                <>
                  <Then />
                  <Key on={s === 2}>
                    <span className="font-mono">{word}</span>
                  </Key>
                  <Then />
                  <Key on={s === 3}>Enter</Key>
                </>
              )}
            </KeyStrip>
          </div>
        );
      }}
    </Stage>
  );
}

// ------------------------------------------------------------------ 2. sao chép và dán

const PASTE_KEY: Record<McpOs, string> = { win: "Ctrl + V", mac: "⌘ + V", linux: "Ctrl + Shift + V" };
const RUN_BEATS = [700, 750, 260, 850, 260, 1000, 700, 3000];
const RUN_REST = { x: 356, y: 188 };
const RUN_CURSOR: Cur[] = [
  { x: 200, y: 120 },
  { at: "copy" },
  { at: "copy", press: true },
  { at: "term", ax: 0.62, ay: 0.7 },
  { at: "term", ax: 0.62, ay: 0.7, press: true },
  RUN_REST,
  RUN_REST,
  RUN_REST,
];

/** Hộp lệnh như trên trang: bấm là sao chép. */
function CopyCard({ copied, children, className = "" }: { copied: boolean; children: ReactNode; className?: string }) {
  return (
    <div className={`absolute left-[18px] right-[18px] flex items-start gap-2 rounded-[10px] border bg-raised px-2.5 py-2 shadow-[0_1px_2px_rgba(25,24,21,0.06)] transition-colors duration-200 ${copied ? "border-ok/60" : "border-line-strong/80"} ${className}`}>
      <span className="min-w-0 flex-1 font-mono text-[10px] leading-[1.5] text-fg">{children}</span>
      <span data-c="copy" className={`flex h-[20px] shrink-0 items-center gap-1 rounded-[6px] px-1.5 text-[9px] font-medium ${copied ? "bg-ok-soft text-ok" : "bg-subtle text-fg-2"}`}>
        {copied ? <Check className="size-[10px]" /> : <Copy className="size-[10px]" />}
        {copied ? t("Đã chép") : t("Sao chép")}
      </span>
    </div>
  );
}

export function RunCommandScene({ paused, app, name, os }: McpSceneProps) {
  const cmd = installCommand(app.id);
  const file = manualConfig(app.id, os, false).file?.split(/[\\/]/).pop();
  return (
    <Stage size={MCP_SIZE.run} beats={RUN_BEATS} still={7} paused={paused} label={t("Dán lệnh nối vào cửa sổ lệnh rồi nhấn Enter")} cursor={(s) => RUN_CURSOR[s]}>
      {(s) => (
        <div className="absolute inset-0">
          <CopyCard copied={s >= 3} className="top-[14px]">
            {cmd}
          </CopyCard>
          <Term os={os} title={os === "win" ? "Command Prompt" : "Terminal"} c="term" className="left-[18px] right-[18px] top-[62px] h-[132px]">
            <div className="break-all">
              {PROMPT[os]} {s >= 5 && <span className="g-in text-[#f0b59c]">{cmd}</span>}
              {s < 7 && <Caret />}
            </div>
            {s >= 7 && (
              <div className="g-in mt-1.5">
                <div className="flex items-start gap-1.5 text-[#8fdc84]">
                  <Check className="mt-[2px] size-[11px] shrink-0" strokeWidth={3} />
                  <span>{file ? t("Đã thêm ResearchBook vào {file}", { file }) : t("Đã thêm ResearchBook vào Claude Code. Mở phiên Claude Code mới để dùng.")}</span>
                </div>
                {file && <div className="pl-[17px] text-[#ece8dd]/75">{t("Khởi động lại {app} để dùng.", { app: name })}</div>}
              </div>
            )}
          </Term>
          <KeyStrip>
            <Key on={s === 5}>{PASTE_KEY[os]}</Key>
            <Then />
            <Key on={s === 6}>Enter</Key>
          </KeyStrip>
        </div>
      )}
    </Stage>
  );
}

/** Ứng dụng khác: sao chép cấu hình → dán vào tệp MCP của ứng dụng → lưu. */
export function PasteConfigScene({ paused, app, os }: McpSceneProps) {
  const lines = manualConfig(app.id, os, false).text.split("\n");
  return (
    <Stage size={MCP_SIZE.paste} beats={RUN_BEATS} still={7} paused={paused} label={t("Dán cấu hình vào tệp MCP của ứng dụng rồi lưu")} cursor={(s) => RUN_CURSOR[s]}>
      {(s) => (
        <div className="absolute inset-0">
          <CopyCard copied={s >= 3} className="top-[12px]">
            {'{ "mcpServers": { "researchbook": … } }'}
          </CopyCard>
          <div data-c="term" className="rb-card absolute left-[18px] right-[18px] top-[54px] flex h-[144px] flex-col overflow-hidden rounded-[9px] border border-line-strong/70 bg-surface">
            <WindowBar os={os} title="mcp.json" icon={<FileJson className="size-[11px] shrink-0 text-accent-text" />} />
            <div className="flex min-h-0 flex-1 gap-2 px-2.5 py-1.5 font-mono text-[8.5px] leading-[1.6] text-fg">
              <div className="text-right text-fg-3/70">{(s >= 5 ? lines : [""]).map((_, i) => <div key={i}>{i + 1}</div>)}</div>
              {s >= 5 && <pre className="g-in m-0 font-mono">{lines.join("\n")}</pre>}
            </div>
            <div className={`absolute bottom-2 right-2 flex items-center gap-1 rounded-[6px] bg-ok-soft px-1.5 py-[3px] text-[9px] font-medium text-ok ${vis(s >= 7)}`}>
              <CircleCheck className="size-[10px]" /> {t("Đã lưu")}
            </div>
          </div>
          <KeyStrip>
            <Key on={s === 5}>{os === "mac" ? "⌘ + V" : "Ctrl + V"}</Key>
            <Then />
            <Key on={s === 6}>{os === "mac" ? "⌘ + S" : "Ctrl + S"}</Key>
          </KeyStrip>
        </div>
      )}
    </Stage>
  );
}

// ------------------------------------------------------------------ 3. mở lại ứng dụng

const CLOSE_BEATS = [800, 750, 260, 900, 260, 1100, 3000];
const CLOSE_CURSOR: Cur[] = [
  { x: 210, y: 130 },
  { at: "close" },
  { at: "close", press: true },
  { at: "dock" },
  { at: "dock", press: true },
  { x: 330, y: 168 },
  { x: 330, y: 168 },
];
/** Claude Desktop: đóng cửa sổ thì vẫn chạy ẩn, phải Quit từ biểu tượng cạnh đồng hồ (macOS: thanh menu). */
const QUIT_BEATS = [800, 750, 260, 700, 260, 900, 260, 1100, 3000];
const QUIT_CURSOR: Cur[] = [
  { x: 210, y: 130 },
  { at: "tray" },
  { at: "tray", press: true },
  { at: "quit", ax: 0.4 },
  { at: "quit", ax: 0.4, press: true },
  { at: "dock" },
  { at: "dock", press: true },
  { x: 330, y: 168 },
  { x: 330, y: 168 },
];

const CLI_BEATS = [700, 1300, 900, 1200, 3200];

export function ReopenScene(props: McpSceneProps) {
  return props.app.run ? <ReopenCli {...props} /> : <ReopenGui {...props} />;
}

function Connected({ className = "" }: { className?: string }) {
  return (
    <span className={`flex items-center gap-1.5 ${className}`}>
      <span className="size-[7px] shrink-0 rounded-full bg-ok" />
      <span className="font-mono text-[10px] font-medium">researchbook</span>
    </span>
  );
}

function ReopenGui({ paused, app, name, os }: McpSceneProps) {
  const quit = app.id === "claude-desktop";
  const mac = os === "mac";
  const beats = quit ? QUIT_BEATS : CLOSE_BEATS;
  const last = beats.length - 1;
  const menuAt = [2, 3, 4];
  return (
    <Stage
      size={MCP_SIZE.reopen}
      beats={beats}
      still={last}
      paused={paused}
      label={t("Đóng rồi mở lại {app}, researchbook hiện trong danh sách MCP", { app: name })}
      cursor={(s) => (quit ? QUIT_CURSOR : CLOSE_CURSOR)[s]}
    >
      {(s) => {
        const closedFrom = quit ? 5 : 3;
        const openFrom = last - 1;
        const shown = s < closedFrom || s >= openFrom;
        const done = s === last;
        const menu = quit && menuAt.includes(s);
        return (
          <div className="absolute inset-0">
            {mac && (
              <div className="absolute inset-x-0 top-0 flex h-[18px] items-center gap-3 border-b border-line bg-surface/90 px-2.5 text-[9px] text-fg-2">
                <span data-c="tray" className={`rounded-[4px] px-1 font-semibold text-fg ${menu ? "bg-accent-soft" : ""}`}>
                  {quit ? "Claude" : name}
                </span>
                <Line w="24px" h={4} />
                <Line w="18px" h={4} />
              </div>
            )}

            {/* Cửa sổ ứng dụng */}
            <div className={`rb-float absolute left-[56px] top-[28px] flex h-[158px] w-[288px] flex-col overflow-hidden rounded-[11px] border border-line-strong/70 bg-surface ${vis(shown)}`}>
              <WindowBar os={os} title={name} icon={<AppTile app={app} box={13} />} close="close" />
              <div className="flex min-h-0 flex-1">
                <div className="w-[70px] space-y-2 border-r border-line bg-subtle/40 p-2.5">
                  <Line w={80} />
                  <Line w={58} />
                  <Line w={70} />
                </div>
                <div className="relative flex-1 p-3">
                  {done ? (
                    <div className="g-pop rounded-[9px] border border-line bg-raised p-2.5">
                      <div className="text-[9px] font-semibold uppercase tracking-wide text-fg-3">MCP</div>
                      <div className="mt-1.5 flex items-center justify-between gap-2 rounded-[7px] bg-ok-soft/70 px-2 py-1.5 text-fg">
                        <Connected />
                        <span className="truncate text-[9px] font-medium text-ok">{t("Đã kết nối")}</span>
                      </div>
                    </div>
                  ) : s === openFrom ? (
                    <Loader2 className="mx-auto mt-7 size-4 animate-spin text-accent-text" />
                  ) : (
                    <div className="space-y-2 pt-1">
                      <Line w={88} />
                      <Line w={64} />
                      <Line w={76} />
                    </div>
                  )}
                  <div className="absolute inset-x-3 bottom-2.5 flex h-[24px] items-center rounded-[8px] border border-line bg-raised px-2">
                    <Plus className="size-[11px] text-fg-3" />
                  </div>
                </div>
              </div>
            </div>

            {/* Thanh tác vụ / Dock */}
            <div className={mac ? "absolute bottom-[8px] left-1/2 flex h-[32px] -translate-x-1/2 items-center gap-2 rounded-[10px] border border-line bg-surface/90 px-2" : "absolute inset-x-0 bottom-0 flex h-[32px] items-center justify-center gap-2 border-t border-line bg-surface"}>
              {os === "win" && (
                <span className="text-[#2f7de1]">
                  <WinIcon />
                </span>
              )}
              <span className="size-[22px] rounded-[6px] bg-muted" />
              <span data-c="dock" className="relative flex">
                <AppTile app={app} box={24} />
                {shown && <span className="absolute -bottom-[4px] left-1/2 h-[2px] w-[8px] -translate-x-1/2 rounded-full bg-accent" />}
              </span>
              <span className="size-[22px] rounded-[6px] bg-muted" />
              {!mac && (
                <span className="absolute right-2.5 flex items-center gap-2 text-[9px] tabular-nums text-fg-2">
                  {quit && (
                    <span data-c="tray" className={`flex transition-opacity duration-200 ${s >= closedFrom && s < openFrom ? "opacity-0" : ""}`}>
                      <AppTile app={app} box={17} />
                    </span>
                  )}
                  09:41
                </span>
              )}
            </div>

            {quit && (
              <div className={`rb-float absolute w-[104px] rounded-[8px] border border-line-strong/70 bg-surface p-1 text-[10px] text-fg ${mac ? "left-[8px] top-[20px]" : "bottom-[36px] right-[10px]"} ${vis(menu)}`}>
                <div className="px-2 py-1">
                  <Line w={62} />
                </div>
                <div data-c="quit" className={`rounded-[5px] px-2 py-1 font-medium ${s === 3 || s === 4 ? "bg-accent-soft text-accent-text" : ""}`}>
                  {mac ? "Quit Claude" : "Quit"}
                </div>
              </div>
            )}
          </div>
        );
      }}
    </Stage>
  );
}

function ReopenCli({ paused, app, name, os }: McpSceneProps) {
  const run = app.run ?? "";
  return (
    <Stage
      size={MCP_SIZE.reopen}
      beats={CLI_BEATS}
      still={4}
      paused={paused}
      label={t("Mở {app} mới rồi gõ /mcp, researchbook hiện trong danh sách", { app: name })}
    >
      {(s) => (
        <div className="absolute inset-0">
          <Term os={os} title={name} className="inset-x-[18px] top-[16px] h-[176px]">
            <div>
              {PROMPT[os]}{" "}
              {s >= 1 && (
                <span className="g-type align-bottom text-[#f0b59c]" style={typing(600, run.length, 200)}>
                  {run}
                </span>
              )}
              {s < 2 && <Caret />}
            </div>
            {s >= 2 && (
              <div className="g-in mt-2 rounded-[7px] border border-white/20 px-2.5 py-2">
                <div className="flex items-center gap-1.5 font-semibold">
                  <img src={`${import.meta.env.BASE_URL}logos/${app.logo}`} alt="" className="size-[13px]" /> {name}
                </div>
                <div className="mt-1.5">
                  &gt;{" "}
                  {s >= 3 && (
                    <span className="g-type align-bottom text-[#f0b59c]" style={typing(500, 4, 250)}>
                      /mcp
                    </span>
                  )}
                  {s < 4 && <Caret />}
                </div>
              </div>
            )}
            {s >= 4 && (
              <div className="g-in mt-2 flex items-center gap-2">
                <Connected />
                <span className="text-[#8fdc84]">✔ connected</span>
              </div>
            )}
          </Term>
          <KeyStrip>
            <Key on={s === 1}>
              <span className="font-mono">{run}</span>
            </Key>
            <Then />
            <Key on={s === 3}>
              <span className="font-mono">/mcp</span>
            </Key>
          </KeyStrip>
        </div>
      )}
    </Stage>
  );
}

// ------------------------------------------------------------------ 4. hỏi thử

const ASK_BEATS = [700, 1900, 600, 1500, 700, 900, 3200];

export function AskAssistantScene({ paused, app, name, os }: McpSceneProps) {
  const question = t("Tìm trong ResearchBook: doanh thu năm 2026 tăng bao nhiêu?");
  return (
    <Stage size={MCP_SIZE.ask} beats={ASK_BEATS} still={6} paused={paused} label={t("Hỏi trong {app}, câu trả lời lấy từ notebook kèm tên tài liệu và số trang", { app: name })}>
      {(s) => (
        <div className="absolute inset-0 p-[14px]">
          <div className="rb-card flex size-full flex-col overflow-hidden rounded-[11px] border border-line-strong/70 bg-surface">
            <WindowBar os={os} title={name} icon={<AppTile app={app} box={13} />} />
            <div className="flex min-h-0 flex-1 flex-col gap-2 px-3 py-2.5">
              {s >= 2 && (
                <div className="g-pop ml-auto w-fit max-w-[82%] rounded-[10px] border border-line bg-subtle px-2.5 py-1.5 text-[10px] leading-snug text-fg">
                  {question}
                </div>
              )}
              {s >= 3 && (
                <div className="g-in flex w-fit max-w-full items-center gap-1.5 rounded-[7px] border border-line bg-raised px-2 py-1 text-[9px] text-fg-2">
                  {s === 3 ? <Loader2 className="size-[11px] shrink-0 animate-spin text-accent-text" /> : <Check className="size-[11px] shrink-0 text-ok" strokeWidth={3} />}
                  <span className="font-mono">researchbook</span>
                  <span className="truncate text-fg-3">{s === 3 ? t("Đang tìm trong notebook…") : t("Đã tìm trong notebook")}</span>
                </div>
              )}
              {s >= 5 && (
                <div className="g-stream text-[10.5px] leading-relaxed text-fg">
                  {t("Doanh thu năm 2026 tăng 18% so với năm trước.")}
                </div>
              )}
              {s >= 6 && (
                <div className="g-pop flex w-fit max-w-full items-center gap-1.5 rounded-[7px] bg-accent-soft px-2 py-1 text-[9.5px] font-medium text-accent-text">
                  <FileText className="size-[11px] shrink-0" />
                  <span className="truncate">{t("Báo cáo thị trường 2026.pdf, trang 12")}</span>
                </div>
              )}
            </div>
            <div className="mx-3 mb-2.5 flex h-[28px] shrink-0 items-center gap-2 overflow-hidden rounded-[9px] border border-line-strong/80 bg-raised pl-2.5 pr-1">
              <span className="min-w-0 flex-1 overflow-hidden text-[10px] text-fg">
                {s === 1 && (
                  <span className="g-type" style={typing(1450, 30, 150)}>
                    {question}
                  </span>
                )}
              </span>
              <span className={`flex size-[20px] items-center justify-center rounded-[6px] transition-colors duration-200 ${s === 1 ? "bg-accent text-accent-fg" : "bg-muted text-fg-3"}`}>
                <ArrowUp className="size-[11px]" />
              </span>
            </div>
          </div>
        </div>
      )}
    </Stage>
  );
}
