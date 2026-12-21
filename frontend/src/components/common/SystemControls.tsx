import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, Loader2, Power, RefreshCw } from "lucide-react";
import { api } from "../../api/client";
import type { SystemStatus } from "../../api/types";
import { askConfirm, toast } from "./ui";
import { t } from "../../i18n";

/**
 * Nút Tắt (chỉ ở thanh đầu trang danh sách notebook) và góc phiên bản + nút Cập nhật (góc dưới bên trái).
 *
 * - Tắt: dừng máy chủ và trình khởi chạy (start.bat), rồi đóng luôn tab (xem main.tsx: lịch sử của tab được
 *   giữ ở một mục để trình duyệt cho phép trang tự đóng tab).
 * - Cập nhật: chỉ bấm được khi mã nguồn trên máy mới hơn bản đang chạy (vd. vừa chép bản
 *   ResearchBook mới vào thư mục). Bấm -> tắt bản cũ, trình khởi chạy chạy lại bản mới, trang tự tải lại.
 *   useUpdateApp() dùng chung cho nút ở góc dưới trái và thẻ "Có bản ResearchBook mới" (AppGuards).
 *
 * Chữ hiện cho người dùng không nhắc tên tệp / lệnh (start.bat...): chỉ "tắt rồi mở lại ResearchBook".
 */

export const SYSTEM_KEY = ["system"] as const;

export function useSystemStatus() {
  return useQuery({
    queryKey: SYSTEM_KEY,
    queryFn: () => api.systemStatus(),
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
    retry: false,
    staleTime: 20_000,
  });
}

// ------------------------------------------------------------------ màn hình chờ (tắt / cập nhật)

type Phase = { kind: "restart"; from: string } | { kind: "failed"; message: string };

let setPhaseGlobal: ((p: Phase | null) => void) | null = null;

/** Đặt một lần ở gốc ứng dụng: màn hình phủ khi đang cập nhật (khởi động lại). */
export function SystemOverlay() {
  const [phase, setPhase] = useState<Phase | null>(null);
  useEffect(() => {
    setPhaseGlobal = setPhase;
    return () => {
      setPhaseGlobal = null;
    };
  }, []);

  // Đang cập nhật: chờ máy chủ MỚI (instance khác) trả lời rồi tải lại trang.
  useEffect(() => {
    if (phase?.kind !== "restart") return;
    let stopped = false;
    const startedAt = Date.now();
    const poll = async () => {
      while (!stopped) {
        await new Promise((r) => setTimeout(r, 1500));
        try {
          const st = await api.systemStatus();
          if (st.instance !== phase.from) {
            window.location.reload();
            return;
          }
        } catch {
          /* máy chủ đang khởi động lại */
        }
        if (Date.now() - startedAt > 5 * 60_000) {
          setPhase({
            kind: "failed",
            message: t("Bản mới chưa chạy lên sau 5 phút. Hãy tắt rồi mở lại ResearchBook."),
          });
          return;
        }
      }
    };
    void poll();
    return () => {
      stopped = true;
    };
  }, [phase]);

  if (!phase) return null;
  const busy = phase.kind === "restart";
  return (
    <div
      role="alertdialog"
      aria-modal="true"
      aria-live="polite"
      className="fixed inset-0 z-[100] flex items-center justify-center bg-canvas/92 p-6 backdrop-blur-sm"
    >
      <div className="rb-card w-full max-w-sm rounded-2xl border border-line bg-surface p-6 text-center">
        <span
          className={`mx-auto flex size-12 items-center justify-center rounded-2xl ${
            busy ? "bg-accent-soft text-accent-text" : "bg-danger-soft text-danger"
          }`}
        >
          {busy ? <Loader2 className="size-6 animate-spin" /> : <RefreshCw className="size-6" />}
        </span>
        <h2 className="mt-4 font-serif text-xl font-medium tracking-tight text-fg">
          {phase.kind === "restart" ? t("Đang cập nhật…") : t("Chưa khởi động lại được")}
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-fg-2">
          {phase.kind === "restart"
            ? t("Đang chạy bản mới (lần đầu có thể mất 1–2 phút). Trang sẽ tự tải lại.")
            : phase.message}
        </p>
        {phase.kind === "failed" && (
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-5 inline-flex h-9 cursor-pointer items-center gap-2 rounded-xl border border-line-strong/80 bg-raised px-3.5 text-sm font-medium text-fg transition hover:bg-subtle"
          >
            <RefreshCw className="size-4" /> {t("Tải lại trang")}
          </button>
        )}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ nút Tắt (chỉ ở trang danh sách notebook)

/**
 * Rời trang sau khi tắt: đóng tab. Trình duyệt chỉ cho trang tự đóng tab trong vài trường hợp (tab do
 * script mở, hoặc tab chưa đi qua trang nào khác); không đóng được thì thay trang bằng trang trống.
 */
function leavePage(): void {
  try {
    window.close();
  } catch {
    /* trình duyệt chặn */
  }
  window.setTimeout(() => window.location.replace("about:blank"), 150);
}

export function ShutdownButton() {
  const [busy, setBusy] = useState(false);
  const run = async () => {
    const ok = await askConfirm({
      title: t("Tắt ResearchBook?"),
      message: t("ResearchBook dừng hẳn và trang này đóng lại. Câu trả lời hoặc tác vụ Studio đang chạy dở sẽ bị dừng."),
      confirmLabel: t("Tắt||tắt ứng dụng"),
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    try {
      await api.shutdownApp();
      leavePage();
    } catch (e) {
      toast((e as Error).message, "error");
      setBusy(false);
    }
  };
  return (
    <button
      type="button"
      onClick={() => void run()}
      disabled={busy}
      aria-label={t("Tắt ResearchBook")}
      title={t("Tắt ResearchBook")}
      className="inline-flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-xl border border-danger-line bg-danger-soft text-danger transition hover:border-danger hover:bg-danger hover:text-white disabled:cursor-wait disabled:opacity-60"
    >
      {busy ? <Loader2 className="size-4 animate-spin" /> : <Power className="size-4" strokeWidth={2.4} />}
    </button>
  );
}

// ------------------------------------------------------------------ phiên bản + Cập nhật (góc dưới trái, chỉ ở trang danh sách notebook)

/** Trạng thái cập nhật + hành động "Cập nhật ngay" (hỏi xác nhận, tắt bản cũ, chờ bản mới rồi tải lại). */
export function useUpdateApp() {
  const qc = useQueryClient();
  const st = useSystemStatus();
  const [busy, setBusy] = useState(false);
  const checking = useRef(false);

  const data: SystemStatus | undefined = st.data;
  const available = !!data?.update_available;
  const canClick = available && !!data?.can_restart && !busy;

  const recheck = async () => {
    if (checking.current) return;
    checking.current = true;
    try {
      qc.setQueryData(SYSTEM_KEY, await api.systemStatus(true));
    } catch {
      /* bỏ qua */
    } finally {
      checking.current = false;
    }
  };

  const update = async () => {
    if (!data || !canClick) return;
    const ok = await askConfirm({
      title: t("Cập nhật ResearchBook?"),
      message:
        data.update_kind === "npm"
          ? data.latest_version
            ? t("ResearchBook sẽ tải bản {version} rồi tự khởi động lại (thường dưới 1 phút). Sổ tay và cài đặt được giữ nguyên, dữ liệu được tự sao lưu trước khi chạy bản mới. Câu trả lời đang chạy dở sẽ bị dừng.", { version: data.latest_version })
            : t("ResearchBook sẽ tải bản mới rồi tự khởi động lại (thường dưới 1 phút). Sổ tay và cài đặt được giữ nguyên, dữ liệu được tự sao lưu trước khi chạy bản mới. Câu trả lời đang chạy dở sẽ bị dừng.")
          : t("ResearchBook sẽ tự khởi động lại với bản mới (vài giây, lần đầu có thể 1–2 phút). Câu trả lời đang chạy dở sẽ bị dừng."),
      confirmLabel: t("Cập nhật ngay"),
    });
    if (!ok) return;
    setBusy(true);
    try {
      const r = await api.updateApp();
      setPhaseGlobal?.({ kind: "restart", from: r.instance });
    } catch (e) {
      toast((e as Error).message, "error");
      setBusy(false);
      void recheck();
    }
  };

  return { data, available, canClick, busy, update, recheck };
}

export function VersionBadge() {
  const { data, available, canClick, busy, update, recheck } = useUpdateApp();

  if (!data) return null;
  const title = available
    ? data.can_restart
      ? t("Có bản ResearchBook mới. Bấm để cập nhật.")
      : t("Có bản ResearchBook mới. Tắt rồi mở lại ResearchBook để dùng bản mới.")
    : t("Bạn đang dùng bản mới nhất");

  // Một viên thuốc gọn: [logo  ResearchBook  v 1.5 | trạng thái cập nhật].
  return (
    <div
      className="fixed bottom-3 left-3 z-40 max-sm:bottom-2 max-sm:left-2"
      onMouseEnter={() => void recheck()}
    >
      <div
        className={`flex h-9 items-center gap-1 rounded-full border bg-surface/90 py-1 pl-1 pr-1 shadow-[0_4px_16px_-6px_rgba(25,24,21,0.25)] backdrop-blur-md transition ${
          canClick ? "border-accent/45" : "border-line"
        }`}
      >
        <span className="flex items-center gap-1.5 pl-1 pr-1.5" title={t("ResearchBook phiên bản {version}", { version: data.version })}>
          <img
            src={`${import.meta.env.BASE_URL}favicon.svg`}
            alt=""
            aria-hidden
            draggable={false}
            className="size-6 shrink-0 select-none"
          />
          <span className="rounded-md bg-subtle px-1.5 py-px font-mono text-[11px] font-medium tabular-nums text-fg-2">
            v {data.version}
          </span>
        </span>
        <span className="h-4 w-px bg-line" aria-hidden />
        <button
          type="button"
          onClick={() => void update()}
          disabled={!canClick}
          aria-disabled={!canClick}
          title={title}
          className={`inline-flex h-7 items-center gap-1.5 rounded-full px-2.5 text-[12px] font-medium transition ${
            canClick
              ? "rb-update-glow cursor-pointer bg-accent text-accent-fg hover:bg-accent-hover"
              : available
                ? "cursor-not-allowed bg-warn-soft text-warn"
                : "cursor-default text-fg-3"
          }`}
        >
          {busy ? (
            <Loader2 className="size-3.5 animate-spin" />
          ) : available ? (
            <RefreshCw className="size-3.5" />
          ) : (
            <CircleCheck className="size-3.5 text-ok" />
          )}
          {available ? t("Cập nhật bản mới") : t("Đã là bản mới nhất")}
        </button>
      </div>
    </div>
  );
}
