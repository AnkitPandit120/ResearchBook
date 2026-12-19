import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Check, CheckCheck, Loader2, RotateCcw, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import type { ReleaseNote, WhatsNew as WhatsNewData } from "../../api/types";
import { Button, Dialog, toast } from "./ui";
import { t } from "../../i18n";

/**
 * Nút chuông "Có gì mới" ở đầu trang danh sách notebook: mỗi phiên bản là một thông báo, đánh dấu đã đọc hoặc
 * xoá từng cái. Cài mới thì thấy đủ nhật ký phiên bản; cập nhật thì bản mới hiện thêm. Hộp thoại tự mở MỘT lần
 * mỗi phiên bản khi còn thông báo chưa đọc (trừ khi đang hiện hướng dẫn lần đầu: holdAutoOpen).
 */

export const WHATSNEW_KEY = ["whatsnew"] as const;

export function WhatsNewButton({ holdAutoOpen }: { holdAutoOpen: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: WHATSNEW_KEY, queryFn: api.whatsNew, staleTime: 60_000, retry: false });
  const [open, setOpen] = useState(false);
  const autoOpened = useRef(false);
  const data = q.data;

  useEffect(() => {
    if (!data?.auto_open || holdAutoOpen || autoOpened.current) return;
    autoOpened.current = true;
    setOpen(true);
    api.notesOpened().then((d) => qc.setQueryData(WHATSNEW_KEY, d)).catch(() => {});
  }, [data?.auto_open, holdAutoOpen, qc]);

  if (!data) return null;
  const unread = data.unread;
  const label = unread ? t("Có gì mới: {n} thông báo chưa đọc", { n: unread }) : t("Có gì mới");
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={label}
        title={label}
        className="relative inline-flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-xl border border-line bg-surface/80 text-fg-2 transition hover:border-line-strong hover:bg-subtle hover:text-fg"
      >
        <Bell className="size-4" />
        {unread > 0 && (
          <span
            aria-hidden
            className="absolute -right-1.5 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-accent px-1 text-[10px] font-semibold tabular-nums leading-none text-accent-fg ring-2 ring-canvas"
          >
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>
      <WhatsNewDialog open={open} onClose={() => setOpen(false)} data={data} />
    </>
  );
}

function WhatsNewDialog({ open, onClose, data }: { open: boolean; onClose: () => void; data: WhatsNewData }) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState<string | null>(null);

  const run = async (key: string, call: () => Promise<WhatsNewData>) => {
    setBusy(key);
    try {
      qc.setQueryData(WHATSNEW_KEY, await call());
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(null);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={t("Có gì mới")}
      footer={
        <>
          {data.hidden > 0 && (
            <Button variant="ghost" onClick={() => void run("restore", api.restoreNotes)} disabled={busy !== null}>
              {busy === "restore" ? <Loader2 className="size-4 animate-spin" /> : <RotateCcw className="size-4" />}
              {t("Hiện lại {n} thông báo đã xoá", { n: data.hidden })}
            </Button>
          )}
          <Button variant="primary" onClick={onClose}>
            {t("Đóng")}
          </Button>
        </>
      }
    >
      {data.entries.length === 0 ? (
        <p className="py-6 text-center text-sm text-fg-3">{t("Không còn thông báo nào.")}</p>
      ) : (
        <>
          <div className="mb-3 flex items-center justify-between gap-2">
            <p className="text-xs text-fg-3">
              {data.unread ? t("{n} thông báo chưa đọc", { n: data.unread }) : t("Đã đọc hết")}
            </p>
            {data.unread > 0 && (
              <button
                type="button"
                onClick={() => void run("all", () => api.readNotes(null))}
                disabled={busy !== null}
                className="inline-flex cursor-pointer items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium text-accent-text transition hover:bg-accent-soft disabled:opacity-60"
              >
                {busy === "all" ? <Loader2 className="size-3.5 animate-spin" /> : <CheckCheck className="size-3.5" />}
                {t("Đánh dấu tất cả đã đọc")}
              </button>
            )}
          </div>
          <ul className="space-y-2.5">
            {data.entries.map((e) => (
              <Entry key={e.version} e={e} busy={busy} run={run} />
            ))}
          </ul>
        </>
      )}
    </Dialog>
  );
}

function Entry({
  e,
  busy,
  run,
}: {
  e: ReleaseNote;
  busy: string | null;
  run: (key: string, call: () => Promise<WhatsNewData>) => Promise<void>;
}) {
  const readKey = `read:${e.version}`;
  const hideKey = `hide:${e.version}`;
  return (
    <li
      className={`rounded-xl border px-4 py-3 transition ${
        e.read ? "border-line bg-surface" : "border-accent/35 bg-accent-soft/35"
      }`}
    >
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            {!e.read && <span aria-label={t("Chưa đọc")} className="size-2 shrink-0 rounded-full bg-accent" />}
            <span className="rounded-md bg-subtle px-1.5 py-px font-mono text-[11px] font-medium tabular-nums text-fg-2">
              v {e.version}
            </span>
            {e.current && <span className="text-[11px] font-medium text-ok">{t("Bản đang dùng")}</span>}
          </div>
          <h3 className={`mt-1.5 text-[14px] leading-snug text-fg ${e.read ? "font-medium" : "font-semibold"}`}>{e.title}</h3>
        </div>
        <div className="flex shrink-0 items-center gap-0.5">
          {!e.read && (
            <button
              type="button"
              onClick={() => void run(readKey, () => api.readNotes([e.version]))}
              disabled={busy !== null}
              title={t("Đánh dấu đã đọc")}
              aria-label={t("Đánh dấu bản {version} đã đọc", { version: e.version })}
              className="inline-flex cursor-pointer items-center gap-1 rounded-lg px-1.5 py-1 text-xs font-medium text-accent-text transition hover:bg-accent-soft disabled:opacity-60"
            >
              {busy === readKey ? <Loader2 className="size-3.5 animate-spin" /> : <Check className="size-3.5" />}
              <span className="max-sm:hidden">{t("Đánh dấu đã đọc")}</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => void run(hideKey, () => api.hideNotes([e.version]))}
            disabled={busy !== null}
            title={t("Xoá thông báo")}
            aria-label={t("Xoá thông báo bản {version}", { version: e.version })}
            className="inline-flex size-7 cursor-pointer items-center justify-center rounded-lg text-fg-3 transition hover:bg-danger-soft hover:text-danger disabled:opacity-60"
          >
            {busy === hideKey ? <Loader2 className="size-3.5 animate-spin" /> : <Trash2 className="size-3.5" />}
          </button>
        </div>
      </div>
      <ul className="mt-2 space-y-1 text-[13px] leading-relaxed text-fg-2">
        {e.items.map((item) => (
          <li key={item} className="flex gap-2">
            <span aria-hidden className="mt-[0.6em] size-1 shrink-0 rounded-full bg-fg-3" />
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </li>
  );
}
