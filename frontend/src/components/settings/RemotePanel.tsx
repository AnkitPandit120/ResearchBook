import { useMemo, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { encode } from "uqr";
import { Copy, Eye, EyeOff, Loader2, LogOut, ShieldCheck, Smartphone, TriangleAlert, Wifi } from "lucide-react";
import { api } from "../../api/client";
import type { RemoteStatus } from "../../api/types";
import { fmtDate, t, tr } from "../../i18n";
import { ErrorState, Spinner } from "../common/Status";
import { Button, askConfirm, toast } from "../common/ui";
import { REMOTE_SESSION_KEY, useRemoteView } from "../remote/RemoteLoginGate";

const REMOTE_KEY = ["remote"] as const;

/**
 * Tab "Điện thoại": cho điện thoại / máy tính bảng trong cùng WiFi mở ResearchBook, có mật khẩu. Chỉ chỉnh được trên
 * máy tính chạy ResearchBook; mở từ điện thoại thì tab chỉ có nút đăng xuất.
 */
export function RemotePanel() {
  const remoteView = useRemoteView();
  return remoteView ? <OnPhone /> : <OnHost />;
}

function OnPhone() {
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const logout = async () => {
    setBusy(true);
    try {
      await api.remoteLogout();
    } catch (e) {
      toast(t("Chưa đăng xuất được: {error}", { error: (e as Error).message }), "error");
    }
    // Hỏi lại máy chủ: chỉ về màn hình đăng nhập khi phiên thật sự đã hết (không "giả vờ" đăng xuất).
    try {
      const s = await api.remoteSession();
      qc.setQueryData(REMOTE_SESSION_KEY, s);
      if (s.authenticated) toast(t("Chưa đăng xuất được. Hãy thử lại, hoặc đăng xuất thiết bị này trên máy tính."), "error");
    } catch {
      toast(t("Không kết nối được tới máy tính chạy ResearchBook."), "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
      <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
        <Smartphone className="size-5 text-accent-text" /> {t("Đang mở từ thiết bị khác")}
      </h2>
      <p className="mt-1.5 text-sm leading-relaxed text-fg-2">
        {t("Cài đặt này chỉ đổi được trên máy tính đang chạy ResearchBook. Dùng xong trên máy lạ thì nên đăng xuất.")}
      </p>
      <Button className="mt-4" onClick={() => void logout()} disabled={busy}>
        {busy ? <Loader2 className="size-4 animate-spin" /> : <LogOut className="size-4" />} {t("Đăng xuất trên thiết bị này")}
      </Button>
    </section>
  );
}

function OnHost() {
  const qc = useQueryClient();
  // Danh sách thiết bị cập nhật nhanh (điện thoại vừa đăng xuất / đăng nhập là thấy ngay), cả khi quay lại tab.
  const q = useQuery({
    queryKey: REMOTE_KEY,
    queryFn: api.remoteStatus,
    refetchInterval: 4_000,
    refetchOnWindowFocus: true,
    staleTime: 0,
  });
  const [busy, setBusy] = useState<string | null>(null);
  const [changing, setChanging] = useState(false);

  const run = async (key: string, call: () => Promise<RemoteStatus>, done?: string) => {
    setBusy(key);
    try {
      qc.setQueryData(REMOTE_KEY, await call());
      if (done) toast(done);
      return true;
    } catch (e) {
      toast((e as Error).message, "error");
      return false;
    } finally {
      setBusy(null);
    }
  };

  if (q.isPending) return <Spinner />;
  if (q.isError) return <ErrorState message={q.error.message} onRetry={() => q.refetch()} />;
  const st = q.data;

  const toggle = async () => {
    if (st.enabled) {
      const ok = await askConfirm({
        title: t("Tắt truy cập từ điện thoại?"),
        message: t("Cổng cho điện thoại đóng lại ngay và mọi thiết bị đã đăng nhập bị đăng xuất."),
        confirmLabel: t("Tắt"),
        danger: true,
      });
      if (ok) await run("toggle", () => api.updateRemote({ enabled: false }), t("Đã tắt truy cập từ điện thoại"));
    } else {
      await run("toggle", () => api.updateRemote({ enabled: true }), t("Đã bật truy cập từ điện thoại"));
    }
  };

  return (
    // Màn rộng: phần bật / mật khẩu / kết nối bên trái, khung "An toàn" bên phải (màn hẹp xếp chồng).
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem] lg:items-start">
      <div className="min-w-0 space-y-6">
        <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
                <Smartphone className="size-5 text-accent-text" /> {t("Mở từ điện thoại")}
              </h2>
              <p className="mt-1.5 text-sm leading-relaxed text-fg-2">
                {tr(
                  "Điện thoại, máy tính bảng trong <b>cùng mạng WiFi</b> mở được ResearchBook của máy này bằng trình duyệt, sau khi nhập mật khẩu. Máy tính này phải đang bật và đang chạy ResearchBook.",
                  { b: (c) => <b className="font-medium text-fg">{c}</b> },
                )}
              </p>
            </div>
            {st.has_password && (
              <button
                type="button"
                role="switch"
                aria-checked={st.enabled}
                aria-label={st.enabled ? t("Tắt truy cập từ điện thoại") : t("Bật truy cập từ điện thoại")}
                disabled={busy !== null}
                onClick={() => void toggle()}
                className={`relative mt-1 inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-wait disabled:opacity-60 ${
                  st.enabled ? "bg-ok" : "bg-muted"
                }`}
              >
                <span
                  aria-hidden
                  className={`inline-block size-5 rounded-full bg-raised shadow transition-transform ${st.enabled ? "translate-x-[22px]" : "translate-x-0.5"}`}
                />
              </button>
            )}
          </div>

          {(!st.has_password || changing) && (
            <PasswordForm
              first={!st.has_password}
              busy={busy === "password"}
              onCancel={st.has_password ? () => setChanging(false) : undefined}
              onSubmit={async (password) => {
                const ok = await run(
                  "password",
                  () => api.updateRemote(st.has_password ? { password } : { password, enabled: true }),
                  st.has_password ? t("Đã đổi mật khẩu; các thiết bị phải đăng nhập lại") : t("Đã bật truy cập từ điện thoại"),
                );
                if (ok) setChanging(false);
              }}
            />
          )}
          {st.has_password && !changing && (
            <button
              type="button"
              onClick={() => setChanging(true)}
              className="mt-3 cursor-pointer text-xs font-medium text-accent-text hover:underline"
            >
              {t("Đổi mật khẩu")}
            </button>
          )}
          {st.error && (
            <p className="mt-3 flex items-start gap-2 rounded-xl border border-danger/30 bg-danger-soft px-3 py-2 text-xs text-danger">
              <TriangleAlert className="mt-px size-3.5 shrink-0" /> {st.error}
            </p>
          )}
        </section>

        {st.enabled && st.running && <ConnectCard st={st} />}
        {st.enabled && !st.running && !st.error && (
          <p className="flex items-center gap-2 text-sm text-fg-3">
            <Loader2 className="size-4 animate-spin" /> {t("Đang mở cổng cho điện thoại…")}
          </p>
        )}
        {st.has_password && <Devices st={st} busy={busy} run={run} />}
      </div>

      <section className="rounded-2xl border border-line bg-subtle/40 p-5 text-[13px] leading-relaxed text-fg-2 lg:sticky lg:top-20">
        <h3 className="flex items-center gap-2 text-[14px] font-medium text-fg">
          <ShieldCheck className="size-4 text-ok" /> {t("An toàn")}
        </h3>
        <ul className="mt-2 list-disc space-y-1.5 pl-5">
          <li>{t("Chỉ máy trong cùng mạng nội bộ vào được; mọi trang cần mật khẩu. Đoán sai nhiều lần thì bị khoá tạm.")}</li>
          <li>{t("Kết nối được mã hoá (HTTPS) nên người cùng WiFi không đọc được mật khẩu hay nội dung.")}</li>
          <li>
            {t(
              "Trên điện thoại không xem hay đổi được API key, sao lưu, Bộ cài, cập nhật hay tắt ResearchBook: những việc đó chỉ làm trên máy này.",
            )}
          </li>
          <li>{t("Không mở cổng này ra Internet (không đặt chuyển cổng trên modem / router). Dùng WiFi công cộng thì nên tắt.")}</li>
        </ul>
      </section>
    </div>
  );
}

function PasswordForm({
  first,
  busy,
  onSubmit,
  onCancel,
}: {
  first: boolean;
  busy: boolean;
  onSubmit: (password: string) => Promise<void>;
  onCancel?: () => void;
}) {
  const [pw, setPw] = useState("");
  const [again, setAgain] = useState("");
  const [show, setShow] = useState(false);
  const mismatch = again.length > 0 && pw !== again;
  const weak = pw.length > 0 && pw.length < 12;
  const field =
    "h-9 w-full rounded-xl border border-line-strong/80 bg-raised px-3 text-[13px] text-fg outline-none transition placeholder:text-fg-3 focus:border-accent focus:ring-3 focus:ring-accent-soft";
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (pw.length >= 8 && pw === again) void onSubmit(pw);
  };
  return (
    <form onSubmit={submit} className="mt-4 rounded-xl border border-line bg-surface p-4">
      <p className="text-xs font-medium text-fg-2">
        {first ? t("Đặt mật khẩu để bật (điện thoại phải nhập mật khẩu này)") : t("Mật khẩu mới")}
      </p>
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        <div className="relative">
          <input
            type={show ? "text" : "password"}
            value={pw}
            onChange={(e) => setPw(e.target.value)}
            autoComplete="new-password"
            placeholder={t("Mật khẩu (ít nhất 8 ký tự)")}
            aria-label={t("Mật khẩu")}
            className={`${field} pr-9`}
          />
          <button
            type="button"
            onClick={() => setShow((v) => !v)}
            aria-label={show ? t("Ẩn mật khẩu") : t("Hiện mật khẩu")}
            className="absolute right-1.5 top-1/2 -translate-y-1/2 cursor-pointer rounded-md p-1 text-fg-3 hover:bg-subtle hover:text-fg"
          >
            {show ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
          </button>
        </div>
        <input
          type={show ? "text" : "password"}
          value={again}
          onChange={(e) => setAgain(e.target.value)}
          autoComplete="new-password"
          placeholder={t("Nhập lại mật khẩu")}
          aria-label={t("Nhập lại mật khẩu")}
          className={field}
        />
      </div>
      <p className={`mt-2 text-xs ${mismatch ? "text-danger" : "text-fg-3"}`}>
        {mismatch
          ? t("Hai lần nhập chưa khớp.")
          : weak
            ? t("Dùng được, nhưng nên dài 12 ký tự trở lên (vd. một câu ngắn dễ nhớ).")
            : t("Không dùng lại mật khẩu email / ngân hàng. Đổi mật khẩu thì mọi thiết bị phải đăng nhập lại.")}
      </p>
      <div className="mt-3 flex gap-2">
        <Button type="submit" variant="primary" disabled={busy || pw.length < 8 || pw !== again}>
          {busy && <Loader2 className="size-4 animate-spin" />} {first ? t("Đặt mật khẩu và bật") : t("Đổi mật khẩu")}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel}>
            {t("Huỷ")}
          </Button>
        )}
      </div>
    </form>
  );
}

function QrCode({ text }: { text: string }) {
  const qr = useMemo(() => encode(text, { ecc: "M", border: 2 }), [text]);
  const n = qr.size;
  const path = useMemo(() => {
    let d = "";
    qr.data.forEach((row, y) => row.forEach((on, x) => (d += on ? `M${x} ${y}h1v1h-1z` : "")));
    return d;
  }, [qr]);
  return (
    <svg viewBox={`0 0 ${n} ${n}`} role="img" aria-label={t("Mã QR: {url}", { url: text })} className="size-44 rounded-xl bg-white p-1" shapeRendering="crispEdges">
      <path d={path} fill="#000" />
    </svg>
  );
}

function ConnectCard({ st }: { st: RemoteStatus }) {
  const url = st.urls[0];
  if (!url) {
    return (
      <p className="flex items-start gap-2 rounded-xl border border-warn-line bg-warn-soft px-3 py-2 text-sm text-warn">
        <Wifi className="mt-0.5 size-4 shrink-0" /> {t("Máy này chưa kết nối mạng WiFi / mạng nội bộ nào.")}
      </p>
    );
  }
  const copy = (u: string) =>
    navigator.clipboard.writeText(u).then(
      () => toast(t("Đã sao chép địa chỉ")),
      () => toast(t("Không sao chép được"), "error"),
    );
  return (
    <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
      <div className="flex flex-col gap-5 sm:flex-row">
        <QrCode text={url} />
        <div className="min-w-0 flex-1 text-sm leading-relaxed text-fg-2">
          <ol className="list-decimal space-y-1.5 pl-5">
            <li>
              {tr("Điện thoại kết nối <b>cùng WiFi</b> với máy tính này.", {
                b: (c) => <b className="font-medium text-fg">{c}</b>,
              })}
            </li>
            <li>{t("Mở camera quét mã QR, hoặc gõ địa chỉ dưới đây vào trình duyệt.")}</li>
            <li>
              {tr(
                "Lần đầu, trình duyệt báo <i>“Kết nối không riêng tư”</i> vì chứng chỉ do ResearchBook tự tạo: bấm <b>Nâng cao → Tiếp tục</b> (Safari: <i>Hiển thị chi tiết → truy cập trang web</i>). Kết nối vẫn được mã hoá.",
                { b: (c) => <b className="font-medium text-fg">{c}</b>, i: (c) => <i>{c}</i> },
              )}
            </li>
            <li>{t("Nhập mật khẩu đã đặt.")}</li>
          </ol>
          <div className="mt-3 space-y-1.5">
            {st.urls.map((u) => (
              <div key={u} className="flex items-center gap-2">
                <code className="min-w-0 truncate rounded-lg border border-line bg-subtle px-2 py-1 font-mono text-[12.5px] text-fg">{u}</code>
                <button
                  type="button"
                  onClick={() => void copy(u)}
                  aria-label={t("Sao chép {url}", { url: u })}
                  title={t("Sao chép")}
                  className="cursor-pointer rounded-lg p-1.5 text-fg-3 transition hover:bg-subtle hover:text-fg"
                >
                  <Copy className="size-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>
      <p className="mt-4 text-xs leading-relaxed text-fg-3">
        {tr(
          "Không mở được? Windows có thể hỏi cho phép truy cập mạng lần đầu: bấm <b>Cho phép</b>, và đặt WiFi nhà là mạng <i>Riêng tư</i>. Mac: bấm <i>Cho phép</i> khi được hỏi về kết nối đến.",
          { b: (c) => <b className="font-medium">{c}</b>, i: (c) => <i>{c}</i> },
        )}
        {st.fingerprint && (
          <>
            {" "}
            {tr("Dấu vân tay chứng chỉ (để đối chiếu trên điện thoại): {fingerprint}", {
              fingerprint: <span className="break-all font-mono text-[11px]">{st.fingerprint}</span>,
            })}
          </>
        )}
      </p>
    </section>
  );
}

function Devices({
  st,
  busy,
  run,
}: {
  st: RemoteStatus;
  busy: string | null;
  run: (key: string, call: () => Promise<RemoteStatus>, done?: string) => Promise<boolean>;
}) {
  return (
    <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[14.5px] font-medium text-fg">{t("Thiết bị đã đăng nhập")}</h3>
        {st.sessions.length > 0 && (
          <Button
            size="sm"
            variant="ghost"
            disabled={busy !== null}
            onClick={() => void run("all", api.logoutAllRemoteDevices, t("Đã đăng xuất mọi thiết bị"))}
          >
            <LogOut className="size-3.5" /> {t("Đăng xuất tất cả")}
          </Button>
        )}
      </div>
      {st.sessions.length === 0 ? (
        <p className="mt-2 text-sm text-fg-3">{t("Chưa có thiết bị nào.")}</p>
      ) : (
        <ul className="mt-3 divide-y divide-line rounded-xl border border-line text-sm">
          {st.sessions.map((s) => (
            <li key={s.id} className="flex items-center gap-3 px-3.5 py-2.5">
              <Smartphone className="size-4 shrink-0 text-fg-3" />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-fg">{s.device}</span>
                <span className="block text-xs text-fg-3">
                  {s.ip ?? "?"} ·{" "}
                  {t("dùng lần cuối {time}", { time: fmtDate(s.last_seen, { dateStyle: "short", timeStyle: "short" }) })}
                </span>
              </span>
              <Button
                size="sm"
                variant="ghost"
                disabled={busy !== null}
                onClick={() => void run(`s:${s.id}`, () => api.logoutRemoteDevice(s.id), t("Đã đăng xuất thiết bị"))}
              >
                {t("Đăng xuất")}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
