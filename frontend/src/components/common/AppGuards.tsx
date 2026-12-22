import { Component, useEffect, useState, type ErrorInfo, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { Loader2, RefreshCw, RotateCw, WifiOff, X } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { useUpdateApp } from "./SystemControls";
import { Button } from "./ui";
import { t, tr } from "../../i18n";

/**
 * Bắt lỗi giao diện (lỗi JavaScript khi vẽ trang) để không bị "trang trắng".
 * Hiện thông báo tiếng Việt và nút tải lại.
 */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Lỗi giao diện:", error, info.componentStack); // i18n-ignore (nhật ký console)
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="flex min-h-full items-center justify-center p-6">
        <div className="rb-card max-w-md rounded-2xl border border-line bg-surface p-6 text-center" role="alert">
          <h1 className="font-serif text-xl font-medium tracking-tight">{t("Giao diện gặp lỗi")}</h1>
          <p className="mt-2 text-sm leading-relaxed text-fg-2">
            {t("Dữ liệu của bạn vẫn an toàn trên máy. Hãy tải lại trang; nếu lỗi lặp lại, hãy tắt rồi mở lại ResearchBook.")}
          </p>
          <pre className="mt-3 max-h-32 overflow-auto rounded-xl border border-line bg-subtle p-2.5 text-left font-mono text-[11px] text-fg-3">
            {this.state.error.message}
          </pre>
          <div className="mt-5 flex justify-center gap-2">
            <Button variant="primary" onClick={() => window.location.reload()}>
              <RefreshCw className="size-4" /> {t("Tải lại trang")}
            </Button>
            <a
              href="/"
              className="inline-flex h-9 items-center justify-center rounded-xl border border-line-strong/80 bg-raised px-3.5 text-sm font-medium text-fg transition hover:bg-subtle"
            >
              {t("Về danh sách notebook")}
            </a>
          </div>
          <p className="mt-4 text-xs text-fg-3">
            {tr("Lỗi lặp lại? <link>Tải tệp báo lỗi</link> (không có tài liệu hay API key) rồi gửi cho người hỗ trợ bạn.", {
              link: (c) => (
                <a href="/api/system/report" download className="font-medium text-accent-text underline">
                  {c}
                </a>
              ),
            })}
          </p>
        </div>
      </div>
    );
  }
}

// ------------------------------------------------------------------ giao diện cũ trong tab đang mở

/** File JS chính của bản build, vd. "/assets/index-BiRbws5z.js" (đổi tên mỗi khi giao diện đổi). */
const ENTRY_RE = /<script\b[^>]*\bsrc="(\/assets\/index-[^"]+\.js)"/;
const RELOAD_KEY = "rb-ui-reload";

/** File JS chính mà tab này đang chạy. null = chế độ dev (Vite) - không cần kiểm tra. */
function loadedEntry(): string | null {
  for (const s of document.querySelectorAll<HTMLScriptElement>("script[type=module][src]")) {
    const src = s.getAttribute("src") ?? "";
    if (/^\/assets\/index-[^/]+\.js$/.test(src)) return src;
  }
  return null;
}

/** Bản giao diện mới nhất máy chủ đang phục vụ, khác bản tab đang chạy -> trả về tên file mới. */
async function newerEntry(): Promise<string | null> {
  const mine = loadedEntry();
  if (!mine) return null;
  try {
    const r = await fetch("/", { cache: "no-store", headers: { Accept: "text/html" } });
    if (!r.ok) return null;
    const latest = ENTRY_RE.exec(await r.text())?.[1] ?? null;
    return latest && latest !== mine ? latest : null;
  } catch {
    return null;
  }
}

/** Trên trang đang có chữ người dùng gõ dở (ghi chú, câu hỏi...) -> không tự tải lại kẻo mất. */
function hasDraft(): boolean {
  return [...document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("textarea, input:not([type]), input[type=text]")]
    .some((el) => !el.disabled && !el.readOnly && el.value.trim() !== "");
}

/** Tải lại để chạy bản mới (mỗi bản mới chỉ tự thử một lần, tránh tải lại liên tục). */
function reloadOnceFor(latest: string): boolean {
  try {
    if (sessionStorage.getItem(RELOAD_KEY) === latest) return false;
    sessionStorage.setItem(RELOAD_KEY, latest);
  } catch {
    /* trình duyệt chặn lưu trữ: vẫn tải lại một lần */
  }
  window.location.reload();
  return true;
}

/**
 * Thẻ thông báo ở GÓC DƯỚI BÊN PHẢI (không che thanh điều hướng ở đầu trang):
 * - mất kết nối tới máy chủ (ResearchBook đã tắt, máy ngủ...): tự kiểm tra lại mỗi 4 giây, kết nối lại thì
 *   tải lại dữ liệu;
 * - có bản ResearchBook mới (máy chủ chưa khởi động lại): nút "Cập nhật ngay" ngay trên thẻ - không phải về
 *   trang chính. Ở trang chính đã có nút cập nhật ở góc dưới bên trái nên không hiện thẻ này.
 *
 * Kèm kiểm tra GIAO DIỆN CŨ: tab mở từ trước khi cập nhật (hoặc trình duyệt lấy bản lưu sẵn) vẫn chạy
 * code cũ dù máy chủ đã có bản mới (vd. thiếu logo nhà cung cấp mới). Khi phát hiện: tab đang ẩn hoặc
 * vừa mở -> tự tải lại; tab đang xem -> hiện nút "Tải lại trang" (không tự tải kẻo mất chữ đang gõ).
 */
export function ConnectionBanner() {
  const qc = useQueryClient();
  const [down, setDown] = useState(false);
  // Mã nguồn đã cập nhật nhưng máy chủ chưa khởi động lại -> tính năng mới trên giao diện sẽ lỗi.
  const [stale, setStale] = useState(false);
  // Tab này đang chạy giao diện cũ hơn bản máy chủ đang phục vụ.
  const [uiStale, setUiStale] = useState<string | null>(null);

  useEffect(() => {
    let stopped = false;
    const checkUi = async (initial: boolean) => {
      const latest = await newerEntry();
      if (stopped) return;
      if (latest && (initial || document.visibilityState === "hidden") && !hasDraft() && reloadOnceFor(latest)) return;
      setUiStale(latest);
    };
    const first = window.setTimeout(() => void checkUi(true), 800);
    const onVisibility = () => {
      if (document.visibilityState === "hidden") void checkUi(false);
    };
    const onFocus = () => void checkUi(false);
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("focus", onFocus);
    const loop = window.setInterval(() => void checkUi(false), 30_000);
    return () => {
      stopped = true;
      window.clearTimeout(first);
      window.clearInterval(loop);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("focus", onFocus);
    };
  }, []);

  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;
    let running = false;
    const check = async () => {
      if (stopped || running) return;
      running = true;
      window.clearTimeout(timer);
      timer = undefined;
      try {
        const r = await fetch("/api/health", { cache: "no-store" });
        const ok = r.ok;
        if (ok) {
          const data = (await r.json().catch(() => null)) as { restart_needed?: boolean } | null;
          setStale(!!data?.restart_needed);
        }
        setDown((wasDown) => {
          if (wasDown && ok) void qc.invalidateQueries();
          return !ok;
        });
      } catch {
        setDown(true);
      } finally {
        running = false;
      }
      if (!stopped) {
        window.clearTimeout(timer);
        timer = window.setTimeout(check, down ? 4000 : 20000);
      }
    };
    timer = window.setTimeout(check, down ? 4000 : 1500);
    const onFocus = () => void check();
    window.addEventListener("focus", onFocus);
    window.addEventListener("online", onFocus);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      window.removeEventListener("focus", onFocus);
      window.removeEventListener("online", onFocus);
    };
  }, [down, qc]);

  if (down) {
    return (
      <Notice
        tone="danger"
        icon={<WifiOff className="size-4" />}
        title={t("Mất kết nối")}
        hint={t("Không kết nối được tới ResearchBook. Nếu bạn vừa tắt ResearchBook, hãy mở lại.")}
        alert
      >
        {t("đang thử lại…")}
      </Notice>
    );
  }
  if (stale) return <UpdateNotice />;
  if (uiStale) return <ReloadNotice key={uiStale} />;
  return null;
}

/** Máy chủ có bản mới: cập nhật ngay trên thẻ (trừ trang chính - ở đó đã có nút cập nhật góc dưới trái). */
function UpdateNotice() {
  const { pathname } = useLocation();
  const { canClick, busy, update } = useUpdateApp();
  const [hidden, setHidden] = useState(false);
  if (hidden || pathname === "/") return null;
  return (
    <Notice
      tone="accent"
      icon={<RotateCw className="size-4" />}
      title={t("Có bản mới")}
      hint={
        canClick || busy
          ? t("Có bản ResearchBook mới (thêm tính năng, sửa lỗi). Bấm Cập nhật ngay, chỉ mất vài giây.")
          : t("Có bản ResearchBook mới. Tắt rồi mở lại ResearchBook để dùng bản mới.")
      }
      onClose={() => setHidden(true)}
      action={
        canClick || busy ? (
          <Button variant="primary" size="sm" className="h-7 rounded-full" onClick={() => void update()} disabled={busy}>
            {busy && <Loader2 className="size-3.5 animate-spin" />} {t("Cập nhật ngay")}
          </Button>
        ) : null
      }
    >
      {canClick || busy ? null : t("mở lại để dùng")}
    </Notice>
  );
}

/** Tab này đang chạy giao diện cũ hơn bản máy chủ đang phục vụ. */
function ReloadNotice() {
  const [hidden, setHidden] = useState(false);
  if (hidden) return null;
  return (
    <Notice
      tone="accent"
      icon={<RefreshCw className="size-4" />}
      title={t("Giao diện có bản mới")}
      hint={t("Tải lại trang để dùng giao diện mới nhất.")}
      onClose={() => setHidden(true)}
      action={
        <Button variant="primary" size="sm" className="h-7 rounded-full" onClick={() => window.location.reload()}>
          {t("Tải lại")}
        </Button>
      }
    />
  );
}

const TONES = {
  accent: { box: "border-accent/40", icon: "bg-accent-soft text-accent-text" },
  danger: { box: "border-danger-line", icon: "bg-danger-soft text-danger" },
} as const;

/**
 * Viên thông báo nhỏ ở góc dưới bên phải (cùng kiểu viên phiên bản ở góc dưới bên trái): biểu tượng, một dòng
 * chữ ngắn, nút hành động, nút ẩn (×). Không che thanh điều hướng, ô chat hay nút gửi.
 */
function Notice({
  tone,
  icon,
  title,
  hint,
  children,
  action,
  onClose,
  alert,
}: {
  tone: keyof typeof TONES;
  icon: ReactNode;
  title: string;
  hint?: string;
  children?: ReactNode;
  action?: ReactNode;
  onClose?: () => void;
  alert?: boolean;
}) {
  const tone_ = TONES[tone];
  return (
    <div
      role={alert ? "alert" : "status"}
      title={hint}
      className={`rb-pop fixed bottom-3 right-3 z-[80] flex h-10 max-w-[calc(100vw-1.5rem)] items-center gap-2 rounded-full border bg-surface/95 py-1 pl-1.5 pr-1 shadow-[0_6px_20px_-8px_rgba(25,24,21,0.35)] backdrop-blur-md max-sm:bottom-2 max-sm:right-2 ${tone_.box}`}
    >
      <span className={`flex size-7 shrink-0 items-center justify-center rounded-full ${tone_.icon}`}>{icon}</span>
      <span className="min-w-0 truncate text-[12.5px] leading-none">
        <span className="font-semibold text-fg">{title}</span>
        {children && <span className="text-fg-3 max-md:hidden"> · {children}</span>}
      </span>
      {action}
      {onClose && (
        <button
          type="button"
          onClick={onClose}
          aria-label={t("Ẩn thông báo")}
          title={t("Ẩn thông báo")}
          className="inline-flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-full text-fg-3 transition hover:bg-subtle hover:text-fg"
        >
          <X className="size-3.5" />
        </button>
      )}
    </div>
  );
}
