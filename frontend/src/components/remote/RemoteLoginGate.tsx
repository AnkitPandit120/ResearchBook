import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff, Loader2, LockKeyhole } from "lucide-react";
import { ApiError, REMOTE_LOGIN_EVENT, api } from "../../api/client";
import type { RemoteSession } from "../../api/types";
import { t } from "../../i18n";
import { LanguagePicker } from "../common/LanguagePicker";
import { Button } from "../common/ui";

export const REMOTE_SESSION_KEY = ["remote-session"] as const;

/**
 * Trạng thái đăng nhập. Trên điện thoại hỏi lại máy chủ mỗi 30 giây và mỗi khi quay lại tab: bị đăng xuất từ máy tính
 * (hoặc đổi mật khẩu) thì điện thoại về màn hình đăng nhập ngay, không đợi tới lần bấm tiếp theo.
 */
function useRemoteSession() {
  return useQuery({
    queryKey: REMOTE_SESSION_KEY,
    queryFn: api.remoteSession,
    retry: false,
    staleTime: 20_000,
    refetchOnWindowFocus: (q) => !!q.state.data?.remote,
    refetchInterval: (q) => (q.state.data?.remote && q.state.data.authenticated ? 30_000 : false),
  });
}

/** Đang mở từ điện thoại (cổng HTTPS cho điện thoại) hay trên chính máy tính chạy ResearchBook. */
export function useRemoteView(): boolean {
  return !!useRemoteSession().data?.remote;
}

/**
 * Mở từ điện thoại mà chưa đăng nhập (hoặc phiên vừa hết hạn / bị thu hồi): chỉ hiện màn hình nhập mật khẩu, không
 * hiện gì của ứng dụng. Trên máy tính: không làm gì.
 */
export function RemoteLoginGate({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const q = useRemoteSession();

  useEffect(() => {
    const onLogin = () => qc.setQueryData<RemoteSession>(REMOTE_SESSION_KEY, { remote: true, authenticated: false });
    window.addEventListener(REMOTE_LOGIN_EVENT, onLogin);
    return () => window.removeEventListener(REMOTE_LOGIN_EVENT, onLogin);
  }, [qc]);

  if (q.isPending) return null;
  if (q.data?.remote && !q.data.authenticated) {
    return (
      <RemoteLoginScreen
        onDone={() => {
          qc.setQueryData<RemoteSession>(REMOTE_SESSION_KEY, { remote: true, authenticated: true });
          void qc.invalidateQueries({ predicate: (query) => query.queryKey[0] !== REMOTE_SESSION_KEY[0] });
        }}
      />
    );
  }
  return <>{children}</>;
}

function RemoteLoginScreen({ onDone }: { onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    document.title = t("Đăng nhập · ResearchBook");
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!password) return;
    setBusy(true);
    setError(null);
    try {
      await api.remoteLogin(password);
      setPassword("");
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("Không đăng nhập được. Hãy thử lại."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-full items-center justify-center bg-canvas p-5">
      <form onSubmit={submit} className="rb-card w-full max-w-sm rounded-2xl border border-line bg-surface p-6">
        <div className="flex items-center gap-2.5">
          <img src={`${import.meta.env.BASE_URL}favicon.svg`} alt="" aria-hidden className="size-9" />
          <span className="font-serif text-[20px] font-medium tracking-tight text-fg">ResearchBook</span>
          {/* Người nước ngoài mở từ điện thoại: đổi ngôn ngữ ngay ở màn hình đăng nhập. */}
          <span className="ml-auto">
            <LanguagePicker />
          </span>
        </div>
        <h1 className="mt-5 flex items-center gap-2 text-[15px] font-medium text-fg">
          <LockKeyhole className="size-4 text-accent-text" /> {t("Nhập mật khẩu để mở trên thiết bị này")}
        </h1>
        <p className="mt-1 text-[13px] leading-relaxed text-fg-3">
          {t("Mật khẩu do người dùng máy tính chạy ResearchBook đặt ở Cài đặt → Điện thoại.")}
        </p>
        <div className="relative mt-4">
          <input
            type={show ? "text" : "password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            autoFocus
            aria-label={t("Mật khẩu")}
            placeholder={t("Mật khẩu")}
            className="h-11 w-full rounded-xl border border-line-strong/80 bg-raised pl-3.5 pr-11 text-[15px] text-fg outline-none transition placeholder:text-fg-3 focus:border-accent focus:ring-3 focus:ring-accent-soft"
          />
          <button
            type="button"
            onClick={() => setShow((v) => !v)}
            aria-label={show ? t("Ẩn mật khẩu") : t("Hiện mật khẩu")}
            className="absolute right-1.5 top-1/2 -translate-y-1/2 cursor-pointer rounded-lg p-2 text-fg-3 transition hover:bg-subtle hover:text-fg"
          >
            {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
          </button>
        </div>
        {error && (
          <p role="alert" className="mt-2 text-[13px] text-danger">
            {error}
          </p>
        )}
        <Button type="submit" variant="primary" disabled={!password || busy} className="mt-4 h-11 w-full text-[15px]">
          {busy ? <Loader2 className="size-4 animate-spin" /> : null} {t("Mở ResearchBook")}
        </Button>
      </form>
    </div>
  );
}
