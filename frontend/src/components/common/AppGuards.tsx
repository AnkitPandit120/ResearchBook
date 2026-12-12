import { Component, useEffect, useState, type ErrorInfo, type ReactNode } from "react";
import { RefreshCw, RotateCw, WifiOff } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "./ui";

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
    console.error("Lỗi giao diện:", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="flex min-h-full items-center justify-center p-6">
        <div className="rb-card max-w-md rounded-2xl border border-line bg-surface p-6 text-center" role="alert">
          <h1 className="font-serif text-xl font-medium tracking-tight">Giao diện gặp lỗi</h1>
          <p className="mt-2 text-sm leading-relaxed text-fg-2">
            Dữ liệu của bạn vẫn an toàn trên máy. Hãy tải lại trang; nếu lỗi lặp lại, hãy xem mục "Lỗi đã biết"
            trong README.
          </p>
          <pre className="mt-3 max-h-32 overflow-auto rounded-xl border border-line bg-subtle p-2.5 text-left font-mono text-[11px] text-fg-3">
            {this.state.error.message}
          </pre>
          <div className="mt-5 flex justify-center gap-2">
            <Button variant="primary" onClick={() => window.location.reload()}>
              <RefreshCw className="size-4" /> Tải lại trang
            </Button>
            <a
              href="/"
              className="inline-flex h-9 items-center justify-center rounded-xl border border-line-strong/80 bg-raised px-3.5 text-sm font-medium text-fg transition hover:bg-subtle"
            >
              Về danh sách notebook
            </a>
          </div>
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
 * Banner khi mất kết nối tới backend (cửa sổ start.bat bị đóng, máy ngủ...). Tự kiểm tra lại
 * mỗi 4 giây; kết nối lại thì tải lại dữ liệu.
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
    const check = async () => {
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
      }
      if (!stopped) timer = window.setTimeout(check, down ? 4000 : 20000);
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

  if (!down && !stale && uiStale) {
    return (
      <div
        role="status"
        className="fixed inset-x-0 top-0 z-[80] flex flex-wrap items-center justify-center gap-x-3 gap-y-1 border-b border-accent/30 bg-accent-soft px-4 py-2 text-sm font-medium text-accent-text shadow-sm"
      >
        <span className="inline-flex items-center gap-2">
          <RotateCw className="size-4 shrink-0" />
          Giao diện ResearchBook vừa được cập nhật. Tải lại trang để dùng bản mới.
        </span>
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-lg bg-accent px-2.5 text-xs font-semibold text-white transition hover:brightness-110"
        >
          <RefreshCw className="size-3.5" /> Tải lại trang
        </button>
      </div>
    );
  }
  if (!down && stale) {
    return (
      <div
        role="status"
        className="fixed inset-x-0 top-0 z-[80] flex items-center justify-center gap-2 border-b border-warn-line bg-warn-soft px-4 py-2 text-sm font-medium text-warn shadow-sm"
      >
        <RotateCw className="size-4 shrink-0" />
        Có bản ResearchBook mới. Về trang danh sách notebook, bấm <b className="mx-1 font-semibold">Cập nhật bản mới</b>
        ở góc dưới bên trái (hoặc chạy lại start.bat) để dùng tính năng mới.
      </div>
    );
  }
  if (!down) return null;
  return (
    <div
      role="alert"
      className="fixed inset-x-0 top-0 z-[80] flex items-center justify-center gap-2 border-b border-danger-line bg-danger-soft px-4 py-2 text-sm font-medium text-danger shadow-sm"
    >
      <WifiOff className="size-4 shrink-0" />
      Mất kết nối tới máy chủ ResearchBook. Cửa sổ start.bat còn mở không? Đang thử kết nối lại…
    </div>
  );
}
