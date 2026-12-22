import { useEffect, useRef, useState, type ComponentType, type ReactNode } from "react";
import {
  Bot,
  Check,
  ChevronDown,
  Copy,
  FilePlus2,
  LifeBuoy,
  MessageSquareText,
  NotebookPen,
  Plug,
  Search,
  ShieldCheck,
  Sparkles,
  SquareTerminal,
  Terminal,
  Wrench,
} from "lucide-react";
import { t, tr } from "../../i18n";
import { copyText } from "../../lib/clipboard";
import { useSystemStatus } from "../common/SystemControls";
import { toast } from "../common/ui";
import { GuideFigure, Lightbox, ZoomScene } from "./guide/Figure";
import { AskAssistantScene, OpenTerminalScene, PasteConfigScene, ReopenScene, RunCommandScene, type McpSceneProps } from "./guide/McpScenes";
import { MCP_SIZE } from "./guide/sizes";
import { MCP_APPS, detectOs, installCommand, manualConfig, type McpApp, type McpOs } from "./mcpApps";
import { SettingsIntro } from "./SettingsIntro";

/**
 * Tab "MCP" trong Cài đặt: giới thiệu MCP cho người chưa biết, các bước nối ResearchBook vào từng ứng dụng AI (ảnh minh
 * hoạ động theo ứng dụng và hệ điều hành đang chọn), lệnh bấm là sao chép, cấu hình để tự dán, những việc trợ lý làm
 * được. Phần lệnh do bin/mcp.js xử lý; danh sách ứng dụng và cấu hình ở mcpApps.ts.
 */

const appName = (app: McpApp) => (app.id === "other" ? t("Ứng dụng khác") : app.name);

const OS_LIST: { id: McpOs; name: string }[] = [
  { id: "win", name: "Windows" },
  { id: "mac", name: "macOS" },
  { id: "linux", name: "Linux" },
];

/** Thẻ dùng trong câu dịch của trang này. */
const rich = {
  b: (c: ReactNode) => <b className="font-medium text-fg">{c}</b>,
  k: (c: ReactNode) => <kbd className="whitespace-nowrap rounded border border-line bg-subtle px-1.5 font-mono text-[11px] text-fg-2">{c}</kbd>,
};
const code = (text: string) => <code className="rounded bg-subtle px-1 py-0.5 font-mono text-[12px] text-fg">{text}</code>;

// ------------------------------------------------------------------ bấm là sao chép

/** Hộp lệnh / câu nhắn: bấm vào bất cứ đâu trong hộp là sao chép. */
function CopyBox({ text, label, mono = true, className = "" }: { text: string; label: string; mono?: boolean; className?: string }) {
  const [copied, setCopied] = useState(false);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const copy = async () => {
    if (!(await copyText(text))) {
      toast(t("Trình duyệt không cho sao chép. Hãy bôi đen rồi nhấn Ctrl + C."), "error");
      return;
    }
    setCopied(true);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setCopied(false), 1800);
  };
  return (
    <button
      type="button"
      onClick={() => {
        // Đang bôi đen chữ trong hộp: không chép đè lên phần vừa chọn.
        if (!window.getSelection()?.toString()) void copy();
      }}
      aria-label={t("Sao chép: {text}", { text: label })}
      className={`group flex w-full cursor-pointer select-text items-start gap-2 rounded-xl border bg-raised py-2 pl-3.5 pr-2 text-left transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
        copied ? "border-ok/55" : "border-line-strong/80 hover:border-accent/60"
      } ${className}`}
    >
      <span
        className={`min-w-0 flex-1 py-[3px] text-fg [overflow-wrap:anywhere] ${
          mono ? "whitespace-pre-wrap font-mono text-[12.5px] leading-relaxed" : "text-[13px] leading-relaxed"
        }`}
      >
        {text}
      </span>
      <span
        aria-live="polite"
        className={`inline-flex h-[26px] shrink-0 items-center gap-1 rounded-lg px-2 text-xs font-medium transition ${
          copied ? "bg-ok-soft text-ok" : "bg-subtle text-fg-2 group-hover:bg-accent-soft group-hover:text-accent-text"
        }`}
      >
        {copied ? <Check className="size-3.5" aria-hidden /> : <Copy className="size-3.5" aria-hidden />}
        {copied ? t("Đã chép") : t("Sao chép")}
      </span>
    </button>
  );
}

// ------------------------------------------------------------------ các bước

interface Step {
  icon: ComponentType<{ className?: string }>;
  title: string;
  body: ReactNode;
  /** Phần bên dưới câu hướng dẫn: hộp sao chép... */
  extra?: ReactNode;
  scene: keyof typeof MCP_SIZE;
  caption: string;
}

const SCENES: Record<keyof typeof MCP_SIZE, ComponentType<McpSceneProps>> = {
  terminal: OpenTerminalScene,
  run: RunCommandScene,
  paste: PasteConfigScene,
  reopen: ReopenScene,
  ask: AskAssistantScene,
};

function openTerminalText(os: McpOs): ReactNode {
  if (os === "win")
    return tr("Bấm phím <k>Windows</k>, gõ <b>cmd</b> rồi nhấn <k>Enter</k>. Cửa sổ đang chạy ResearchBook cứ để nguyên.", rich);
  if (os === "mac")
    return tr("Bấm <k>⌘ + Space</k>, gõ <b>terminal</b> rồi nhấn <k>Enter</k>. Cửa sổ đang chạy ResearchBook cứ để nguyên.", rich);
  return tr("Bấm <k>Ctrl + Alt + T</k>. Cửa sổ đang chạy ResearchBook cứ để nguyên.", rich);
}

function reopenText(app: McpApp, os: McpOs): ReactNode {
  const name = appName(app);
  if (app.id === "claude-desktop") {
    return os === "mac"
      ? tr("Đóng cửa sổ thôi chưa đủ: trên thanh menu, chọn <b>Claude → Quit Claude</b> rồi mở lại. Bấm nút <b>+</b> ở khung chat → <b>Connectors</b>, thấy researchbook là đã nối xong.", rich)
      : tr("Đóng cửa sổ thôi chưa đủ: bấm chuột phải vào biểu tượng Claude cạnh đồng hồ, chọn <b>Quit</b> rồi mở lại. Bấm nút <b>+</b> ở khung chat → <b>Connectors</b>, thấy researchbook là đã nối xong.", rich);
  }
  if (app.run) {
    return tr("Gõ {run} để mở phiên mới, rồi gõ {mcp}. Thấy researchbook trong danh sách là đã nối xong.", {
      run: code(app.run),
      mcp: code("/mcp"),
    });
  }
  if (app.id === "codex") {
    return tr("Đóng rồi mở lại Codex, gõ {mcp} ở ô chat. Thấy researchbook trong danh sách là đã nối xong. Nối một lần dùng được cho cả ứng dụng, cửa sổ lệnh và tiện ích trong trình soạn code.", {
      mcp: code("/mcp"),
    });
  }
  if (app.id === "vscode") {
    return tr("Đóng rồi mở lại VS Code, bấm {keys} và chọn {list}. Được hỏi có tin cậy researchbook không thì đồng ý.", {
      keys: rich.k(os === "mac" ? "⌘ + Shift + P" : "Ctrl + Shift + P"),
      list: rich.b("MCP: List Servers"),
    });
  }
  if (app.id === "other") return t("Đóng rồi mở lại ứng dụng để nó nhận researchbook.");
  return tr("Đóng rồi mở lại {app}, vào phần <b>MCP</b> trong cài đặt của ứng dụng. Thấy researchbook trong danh sách là đã nối xong.", {
    ...rich,
    app: name,
  });
}

function buildSteps(app: McpApp, os: McpOs, autostart: boolean): Step[] {
  const name = appName(app);
  const sample = t("Tìm trong ResearchBook: tài liệu của tôi nói gì về …?");
  const connect: Step[] =
    app.id === "other"
      ? [
          {
            icon: Wrench,
            title: t("Dán cấu hình vào ứng dụng"),
            body: tr(
              "Trong cài đặt của ứng dụng, tìm mục <b>MCP</b> rồi mở tệp cấu hình (thường tên là {file}). Sao chép đoạn dưới đây, dán vào và lưu lại. Tệp đã có {key} thì chỉ thêm phần {name} vào trong đó.",
              { ...rich, file: code("mcp.json"), key: code("mcpServers"), name: code("researchbook") },
            ),
            extra: <CopyBox text={manualConfig(app.id, os, false).text} label={t("cấu hình MCP")} />,
            scene: "paste",
            caption: t("Dán cấu hình vào tệp rồi lưu."),
          },
        ]
      : [
          {
            icon: Terminal,
            title: t("Mở một cửa sổ lệnh mới"),
            body: openTerminalText(os),
            scene: "terminal",
            caption: os === "win" ? t("Command Prompt là nơi dán lệnh.") : t("Terminal là nơi dán lệnh."),
          },
          {
            icon: SquareTerminal,
            title: t("Dán lệnh nối"),
            body: tr("Bấm vào lệnh dưới đây để sao chép, dán vào cửa sổ lệnh bằng {keys} rồi nhấn <k>Enter</k>.", {
              ...rich,
              keys: rich.k(os === "mac" ? "⌘ + V" : os === "win" ? "Ctrl + V" : "Ctrl + Shift + V"),
            }),
            extra: (
              <>
                <CopyBox text={installCommand(app.id)} label={installCommand(app.id)} />
                <p className="mt-2 text-[12.5px] leading-relaxed text-fg-3">
                  {t("Lệnh này chỉ thêm ResearchBook vào danh sách MCP của {app}; những gì bạn đã cài sẵn vẫn giữ nguyên.", { app: name })}
                </p>
              </>
            ),
            scene: "run",
            caption: t("Dán lệnh, nhấn Enter, thấy dòng báo đã thêm là được."),
          },
        ];
  return [
    ...connect,
    {
      icon: Plug,
      title: app.run ? t("Mở phiên {app} mới", { app: name }) : app.id === "other" ? t("Mở lại ứng dụng") : t("Mở lại {app}", { app: name }),
      body: reopenText(app, os),
      scene: "reopen",
      caption: t("Ứng dụng chỉ nhận kết nối mới khi được mở lại."),
    },
    {
      icon: MessageSquareText,
      title: t("Hỏi thử"),
      body: (
        <>
          {t("Hỏi như bình thường và nhắc tới ResearchBook. Lần đầu, ứng dụng hỏi có cho dùng công cụ không: bấm đồng ý.")}{" "}
          {autostart ? t("ResearchBook chưa mở thì tự chạy ngầm.") : t("Nhớ mở ResearchBook trước khi hỏi.")}
        </>
      ),
      extra: <CopyBox text={sample} label={sample} mono={false} />,
      scene: "ask",
      caption: t("Trợ lý tìm trong notebook rồi trả lời kèm tên tài liệu, số trang."),
    },
  ];
}

// ------------------------------------------------------------------ trang

export function McpPanel() {
  const [appId, setAppId] = useState<McpApp["id"]>("claude-desktop");
  const [os, setOs] = useState<McpOs>(detectOs);
  const [zoom, setZoom] = useState<{ scene: keyof typeof MCP_SIZE; label: string } | null>(null);
  const app = MCP_APPS.find((a) => a.id === appId)!;
  const name = appName(app);
  const sys = useSystemStatus();
  // Không chạy bằng lệnh rsbook (mở từ thư mục mã nguồn): máy có thể chưa có lệnh này.
  const needsCli = !!sys.data && sys.data.mode !== "npm";
  const steps = buildSteps(app, os, !needsCli);
  const props = { app, name: app.id === "other" ? t("Ứng dụng AI") : name, os };

  return (
    <div className="space-y-6">
      <SettingsIntro
        icon={Plug}
        title={t("Dùng ResearchBook trong Claude, Codex, Gemini…")}
        description={
          <>
            <p>
              {tr(
                "<b>MCP</b> là cầu nối giữa ứng dụng AI và phần mềm trên máy bạn. Nối một lần, rồi cứ hỏi ngay trong ứng dụng AI bạn quen dùng: trợ lý tự tìm trong các notebook ở đây và trả lời kèm tên tài liệu, số trang.",
                rich,
              )}
            </p>
            <p className="mt-2">{t("Không cần API key để nối và để tìm; bạn dùng luôn tài khoản của ứng dụng AI đó.")}</p>
          </>
        }
        points={[
          { icon: Search, text: t("Tìm trong mọi notebook cùng lúc, miễn phí và chạy ngay trên máy này.") },
          { icon: FilePlus2, text: t("Thêm tài liệu, viết ghi chú, tạo báo cáo hay thẻ ghi nhớ từ khung chat.") },
          { icon: ShieldCheck, text: t("Notebook có mật khẩu không bao giờ mở được qua MCP."), muted: true },
        ]}
      />

      {/* Nối với ứng dụng */}
      <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="font-serif text-[21px] font-medium tracking-tight text-fg">{t("Nối với ứng dụng của bạn")}</h2>
            <p className="mt-1 text-sm text-fg-3">{t("Chọn ứng dụng AI đang dùng rồi làm theo từng bước. Bấm vào ảnh để xem to.")}</p>
          </div>
          <div role="group" aria-label={t("Hệ điều hành")} className="flex shrink-0 gap-0.5 rounded-[10px] border border-line bg-subtle/70 p-0.5 text-[12.5px]">
            {OS_LIST.map((o) => (
              <button
                key={o.id}
                type="button"
                aria-pressed={os === o.id}
                onClick={() => setOs(o.id)}
                className={`cursor-pointer rounded-lg px-2.5 py-1 transition focus-visible:outline-2 focus-visible:outline-accent ${
                  os === o.id ? "bg-raised font-medium text-fg shadow-[0_1px_2px_rgba(25,24,21,0.06)]" : "text-fg-2 hover:text-fg"
                }`}
              >
                {o.name}
              </button>
            ))}
          </div>
        </div>

        <div role="group" aria-label={t("Ứng dụng AI")} className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
          {MCP_APPS.map((a) => {
            const on = a.id === appId;
            return (
              <button
                key={a.id}
                type="button"
                aria-pressed={on}
                onClick={() => setAppId(a.id)}
                className={`flex cursor-pointer flex-col items-center rounded-xl border px-2 pb-2.5 pt-3 text-center transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
                  on ? "border-accent/60 bg-accent-soft/60" : "border-line bg-subtle/35 hover:border-line-strong hover:bg-subtle"
                }`}
              >
                <span className="flex size-9 items-center justify-center rounded-[10px] border border-line bg-raised">
                  {a.logo ? (
                    <img src={`${import.meta.env.BASE_URL}logos/${a.logo}`} alt="" className={`size-[22px] object-contain ${a.mono ? "dark:invert" : ""}`} />
                  ) : (
                    <Wrench className="size-[18px] text-fg-3" aria-hidden />
                  )}
                </span>
                <span className={`mt-2 text-[13px] font-medium leading-tight ${on ? "text-accent-text" : "text-fg"}`}>{appName(a)}</span>
                <span className="mt-0.5 text-[11.5px] leading-tight text-fg-3">{a.id === "other" ? t("Có hỗ trợ MCP") : a.vendor || t("Trình soạn code")}</span>
              </button>
            );
          })}
        </div>

        {app.id === "gemini" && (
          <p className="mt-3 text-[13px] leading-relaxed text-fg-2">
            {t("Google đã chuyển người dùng miễn phí và Google One từ Gemini CLI sang Antigravity. Nếu bạn thuộc nhóm này, hãy chọn Antigravity.")}
          </p>
        )}

        {needsCli && (
          <div className="mt-5 rounded-xl border border-warn-line bg-warn-soft/60 p-4">
            <p className="text-[13.5px] leading-relaxed text-fg-2">
              {tr("Máy này có thể chưa có lệnh {cmd}. Dán lệnh dưới đây vào cửa sổ lệnh một lần trước khi nối.", {
                cmd: code("rsbook"),
              })}
            </p>
            <CopyBox text="npm i -g researchbook" label="npm i -g researchbook" className="mt-2.5 max-w-xl" />
          </div>
        )}

        {app.self && (
          <div className="mt-5 grid gap-x-6 gap-y-3 rounded-xl border border-line bg-subtle/45 p-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] md:items-center">
            <div className="flex gap-3">
              <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-text">
                <Sparkles className="size-4" aria-hidden />
              </span>
              <div className="min-w-0">
                <h3 className="text-[15px] font-medium text-fg">{t("Nhanh nhất: nhờ {app} tự nối", { app: name })}</h3>
                <p className="mt-0.5 text-[13px] leading-relaxed text-fg-2">{t("Sao chép câu này rồi gửi cho trợ lý. Hoặc tự làm theo các bước bên dưới.")}</p>
              </div>
            </div>
            <CopyBox
              mono={false}
              label={t("câu nhờ trợ lý tự nối")}
              text={t("Chạy lệnh “{cmd}” trong cửa sổ lệnh để nối bạn với ResearchBook trên máy này, rồi hướng dẫn tôi mở lại ứng dụng.", {
                cmd: installCommand(app.id),
              })}
            />
          </div>
        )}

        <ol className="mt-7 space-y-8">
          {steps.map((s, i) => {
            const Scene = SCENES[s.scene];
            return (
              <li key={`${app.id}-${s.scene}`} className="grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] md:gap-6">
                <div className="flex min-w-0 gap-3">
                  <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-accent-soft text-[14px] font-semibold tabular-nums text-accent-text">{i + 1}</span>
                  <div className="min-w-0 flex-1 pt-1">
                    <h3 className="flex items-center gap-2 text-[15px] font-medium text-fg">
                      <s.icon className="size-4 shrink-0 text-accent-text" /> {s.title}
                    </h3>
                    <p className="mt-1 text-[13.5px] leading-relaxed text-fg-2">{s.body}</p>
                    {s.extra && <div className="mt-3">{s.extra}</div>}
                  </div>
                </div>
                <GuideFigure alt={s.title} caption={s.caption} onZoom={() => setZoom({ scene: s.scene, label: s.title })}>
                  {/* key: đổi ứng dụng / hệ điều hành thì cảnh chạy lại từ đầu */}
                  <Scene key={`${app.id}-${os}`} {...props} paused={zoom !== null} />
                </GuideFigure>
              </li>
            );
          })}
        </ol>

        <div className="mt-8 rounded-xl border border-line bg-subtle/45 p-4 sm:p-5">
          <h3 className="flex items-center gap-2 text-[14px] font-medium text-fg">
            <LifeBuoy className="size-4 text-accent-text" aria-hidden /> {t("Chưa thấy researchbook?")}
          </h3>
          <ul className="mt-2 grid gap-x-8 gap-y-1.5 text-[13px] leading-relaxed text-fg-2 lg:grid-cols-2">
            {[
              t("Thoát hẳn ứng dụng AI rồi mở lại: nhiều ứng dụng vẫn chạy ngầm sau khi đóng cửa sổ."),
              tr("Cửa sổ lệnh báo không biết {cmd}: mở cửa sổ lệnh mới rồi thử lại. Trên Windows nên dùng Command Prompt, vì PowerShell có thể chặn lệnh.", {
                cmd: code("rsbook"),
              }),
              t("Trợ lý trả lời mà không tìm trong notebook: nhắc rõ “tìm trong ResearchBook” ở câu hỏi."),
              t("Vẫn chưa được: tự dán cấu hình ở phần dưới, hoặc gửi tệp báo lỗi ở tab Giới thiệu."),
            ].map((item, i) => (
              <li key={i} className="flex gap-2">
                <span className="mt-[7px] size-1.5 shrink-0 rounded-full bg-accent/70" aria-hidden />
                <span className="min-w-0">{item}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <Abilities />

      <Commands app={app} os={os} name={name} />

      {zoom && (
        <Lightbox label={zoom.label} onClose={() => setZoom(null)}>
          <ZoomScene ratio={MCP_SIZE[zoom.scene][0] / MCP_SIZE[zoom.scene][1]}>
            {(() => {
              const Scene = SCENES[zoom.scene];
              return <Scene {...props} />;
            })()}
          </ZoomScene>
        </Lightbox>
      )}
    </div>
  );
}

/** Những việc trợ lý làm được, việc nào tốn API key, và giới hạn an toàn. */
function Abilities() {
  const items = [
    {
      icon: Search,
      title: t("Tìm và đọc"),
      text: t("Tìm trong một hoặc mọi notebook, đọc tài liệu theo trang, đọc ghi chú và cuộc trò chuyện cũ."),
      ask: t("Trong ResearchBook, tài liệu nào nói về …? Ghi rõ số trang."),
    },
    {
      icon: FilePlus2,
      title: t("Thêm tài liệu"),
      text: t("Thêm tệp, trang web hay đoạn văn bản. Bản scan cần nhận dạng chữ thì dùng API key."),
      ask: t("Thêm trang web này vào notebook … trong ResearchBook: "),
    },
    {
      icon: NotebookPen,
      title: t("Ghi chép, sắp xếp"),
      text: t("Tạo và đổi tên notebook, viết và sửa ghi chú, bật tắt nguồn. Trước khi xoá luôn hỏi lại bạn."),
      ask: t("Lưu phần tóm tắt trên thành ghi chú trong ResearchBook."),
    },
    {
      icon: Bot,
      title: t("Nhờ AI của ResearchBook"),
      text: t("Hỏi đáp có trích dẫn, tạo báo cáo, bản trình bày, thẻ ghi nhớ. Trợ lý chỉ dùng khi bạn yêu cầu."),
      ask: t("Dùng Studio của ResearchBook tạo thẻ ghi nhớ cho notebook …"),
      paid: true,
    },
  ];
  return (
    <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-7">
      <h2 className="font-serif text-[21px] font-medium tracking-tight text-fg">{t("Trợ lý làm được gì?")}</h2>
      <p className="mt-1 text-sm text-fg-3">{t("Bấm vào câu mẫu để sao chép, rồi điền phần “…” theo ý bạn.")}</p>
      <ul className="mt-4 grid gap-3 md:grid-cols-2">
        {items.map(({ icon: Icon, title, text, ask, paid }) => (
          <li key={title} className="flex flex-col rounded-xl border border-line bg-subtle/35 p-4">
            <div className="flex items-start gap-2.5">
              <Icon className="mt-0.5 size-[18px] shrink-0 text-accent-text" aria-hidden />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <h3 className="text-[14px] font-medium text-fg">{title}</h3>
                  <span className={`rounded-full px-2 py-px text-[11px] font-medium ${paid ? "bg-warn-soft text-warn" : "bg-ok-soft text-ok"}`}>
                    {paid ? t("Dùng API key của bạn") : t("Miễn phí")}
                  </span>
                </div>
                <p className="mt-0.5 text-[13px] leading-relaxed text-fg-2">{text}</p>
              </div>
            </div>
            <CopyBox text={ask} label={ask} mono={false} className="mt-3" />
          </li>
        ))}
      </ul>
      <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-line bg-subtle/45 p-4 text-[13px] leading-relaxed text-fg-2">
        <ShieldCheck className="mt-[3px] size-4 shrink-0 text-ok" aria-hidden />
        <p className="min-w-0">
          {t(
            "Đoạn văn trợ lý tìm thấy được đưa vào cuộc trò chuyện, tức là gửi tới hãng AI của ứng dụng đó. Tài liệu không muốn gửi đi thì để trong notebook có mật khẩu. Trợ lý chỉ thêm được tệp nằm trong Documents, Downloads, Desktop hoặc OneDrive.",
          )}
        </p>
      </div>
    </section>
  );
}

/** Bảng lệnh và cấu hình để tự dán (cho người muốn tự làm). */
function Commands({ app, os, name }: { app: McpApp; os: McpOs; name: string }) {
  const [readonly, setReadonly] = useState(false);
  const manual = manualConfig(app.id, os, readonly);
  const target = app.id === "other" ? null : app.id;
  const rows = [
    ...(target ? [{ cmd: installCommand(target), text: t("Nối ResearchBook vào {app}.", { app: name }) }] : []),
    { cmd: "rsbook mcp config", text: t("Hiện cấu hình của mọi ứng dụng để tự dán.") },
    ...(target ? [{ cmd: `rsbook mcp config ${target}`, text: t("Chỉ hiện cấu hình của {app}.", { app: name }) }] : []),
    { cmd: "rsbook", text: t("Mở ResearchBook.") },
  ];
  return (
    <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-7">
      <h2 className="font-serif text-[21px] font-medium tracking-tight text-fg">{t("Các lệnh")}</h2>
      <p className="mt-1 text-sm text-fg-3">{t("Bấm vào lệnh để sao chép, dán vào cửa sổ lệnh rồi nhấn Enter.")}</p>
      <ul className="mt-4 grid gap-x-6 gap-y-4 md:grid-cols-2">
        {rows.map(({ cmd, text }) => (
          <li key={cmd} className="min-w-0">
            <CopyBox text={cmd} label={cmd} />
            <p className="mt-1 pl-0.5 text-[12.5px] leading-relaxed text-fg-3">{text}</p>
          </li>
        ))}
      </ul>

      <details className="group/manual mt-6 rounded-xl border border-line bg-subtle/35">
        <summary className="flex cursor-pointer list-none items-center gap-2 rounded-xl px-4 py-3 text-[14px] font-medium text-fg transition hover:bg-subtle/70 focus-visible:outline-2 focus-visible:outline-accent [&::-webkit-details-marker]:hidden">
          <Wrench className="size-4 shrink-0 text-accent-text" aria-hidden />
          <span className="min-w-0 flex-1">{app.id === "other" ? t("Tự dán cấu hình") : t("Tự dán cấu hình cho {app}", { app: name })}</span>
          <ChevronDown className="size-4 shrink-0 text-fg-3 transition group-open/manual:rotate-180" aria-hidden />
        </summary>
        <div className="border-t border-line px-4 pb-4 pt-3">
          <p className="text-[13px] leading-relaxed text-fg-2">
            {manual.file ? (
              <>
                {tr("Mở tệp {file}, dán đoạn dưới đây rồi mở lại ứng dụng.", { file: code(manual.file) })}{" "}
                {manual.key &&
                  tr("Tệp đã có {key} thì chỉ thêm phần {name} vào trong đó.", { key: code(manual.key), name: code("researchbook") })}
              </>
            ) : app.id === "claude-code" ? (
              t("Dán lệnh này vào cửa sổ lệnh rồi nhấn Enter.")
            ) : (
              tr("Dán vào tệp cấu hình MCP của ứng dụng. Tệp đã có {key} thì chỉ thêm phần {name} vào trong đó.", {
                key: code(manual.key ?? "mcpServers"),
                name: code("researchbook"),
              })
            )}
          </p>
          <CopyBox text={manual.text} label={t("cấu hình MCP")} className="mt-3" />
          <label className="mt-3 flex w-fit cursor-pointer items-start gap-2.5 text-[13px] leading-relaxed text-fg-2">
            <input type="checkbox" className="rb-checkbox mt-[3px]" checked={readonly} onChange={(e) => setReadonly(e.target.checked)} />
            <span>
              {tr("<b>Chỉ cho tìm và đọc</b>: trợ lý không thêm, sửa, xoá và không dùng API key của bạn.", rich)}
            </span>
          </label>
        </div>
      </details>
    </section>
  );
}
