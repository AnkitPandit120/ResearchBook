import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRightLeft, BrainCircuit, CircleCheck, Clock, Download, Languages, Lightbulb, Loader2, PackagePlus, Terminal, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import type { AddonStatus } from "../../api/types";
import { t } from "../../i18n";
import { useSystemStatus } from "../common/SystemControls";
import { ErrorState, Spinner } from "../common/Status";
import { Button, askConfirm, toast } from "../common/ui";

export const ADDONS_KEY = ["addons"] as const;

/**
 * Tab "Bộ cài": các phần nặng, tuỳ chọn (hiện có: bộ đọc hiểu chạy trên máy). Bản cài lõi nhẹ; ai cần thì
 * tải về, không dùng nữa thì gỡ để lấy lại chỗ trống. Đang cài thì hỏi tiến độ mỗi giây.
 */
export function AddonsPanel() {
  const system = useSystemStatus();
  const list = useQuery({
    queryKey: ADDONS_KEY,
    queryFn: api.addons,
    refetchInterval: (q) => (q.state.data?.some((a) => a.busy) ? 1000 : false),
  });

  if (list.isPending) return <Spinner />;
  if (list.isError) return <ErrorState message={list.error.message} onRetry={() => list.refetch()} />;

  return (
    <div className="space-y-6">
      <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
        <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
          <PackagePlus className="size-5 text-accent-text" /> {t("Bộ cài")}
        </h2>
        <p className="mt-1.5 text-sm leading-relaxed text-fg-2">
          {t(
            "ResearchBook chỉ cài sẵn phần cần thiết cho nhẹ. Các phần dưới đây là tuỳ chọn: cần thì tải về, không dùng nữa thì gỡ để lấy lại chỗ trống. Bộ đọc hiểu chỉ cần một trong hai: Cơ bản (nhẹ) hoặc Đa ngôn ngữ.",
          )}
        </p>
      </section>

      <section className="space-y-3">
        {list.data.map((a) => (
          <AddonCard key={a.id} addon={a} />
        ))}
      </section>

      {system.data?.mode === "npm" && (
        <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
          <h3 className="flex items-center gap-2 text-[14px] font-medium text-fg">
            <Terminal className="size-4 text-fg-3" aria-hidden /> {t("Gỡ ResearchBook khỏi máy")}
          </h3>
          <p className="mt-1.5 text-[13px] leading-relaxed text-fg-2">
            {t(
              "Tắt ResearchBook, rồi gõ lệnh dưới đây trong Command Prompt (cmd). Lệnh xoá toàn bộ sổ tay, ghi chú, API key và bộ cài thêm, sau đó gỡ luôn chương trình. Muốn giữ sổ tay, hãy sao lưu trước ở tab Chi phí & sao lưu.",
            )}
          </p>
          <code className="mt-3 block w-fit rounded-lg border border-line bg-subtle px-3 py-1.5 font-mono text-[13px] text-fg">
            rsbook uninstall
          </code>
        </section>
      )}
    </div>
  );
}

function AddonIcon({ id }: { id: string }) {
  const Icon = id === "local-embed-multi" ? Languages : BrainCircuit;
  return (
    <span aria-hidden className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-accent-soft text-accent-text">
      <Icon className="size-[18px]" />
    </span>
  );
}

export function AddonCard({ addon: a }: { addon: AddonStatus }) {
  const qc = useQueryClient();
  const refresh = () => void qc.invalidateQueries({ queryKey: ADDONS_KEY });

  const install = async () => {
    if (a.switch_from) {
      const ok = await askConfirm({
        title: t("Chuyển sang {name}?", { name: a.title }),
        message: t(
          "Tải bộ này về rồi gỡ {old} để lấy lại chỗ trống. Phần AI đã đọc được giữ nguyên; chỉ những đoạn cần đọc lại mới được đọc lại ở nền.",
          { old: a.switch_from },
        ),
        confirmLabel: t("Chuyển"),
      });
      if (!ok) return;
    }
    try {
      await api.installAddon(a.id);
      refresh();
    } catch (err) {
      toast((err as Error).message, "error");
    }
  };

  const remove = async () => {
    const ok = await askConfirm({
      title: t("Gỡ {name}?", { name: a.title }),
      message: t(
        "Lấy lại khoảng {size} MB. Sổ tay đang dùng bộ này sẽ tạm tìm theo từ khoá; phần AI đã đọc vẫn được giữ, cài lại là dùng tiếp ngay.",
        { size: a.size_mb ?? a.disk_mb },
      ),
      confirmLabel: t("Gỡ"),
      danger: true,
    });
    if (!ok) return;
    try {
      const r = await api.uninstallAddon(a.id);
      toast(r.message);
      refresh();
    } catch (err) {
      toast((err as Error).message, "error");
    }
  };

  const busy = a.busy !== null;
  const pct = a.progress != null ? Math.round(a.progress * 100) : null;

  return (
    <div className="rb-card rounded-2xl border border-line bg-surface p-4 sm:p-5">
      <div className="flex items-start gap-3.5">
        <AddonIcon id={a.id} />
        <div className="min-w-0 flex-1">
          <h3 className="text-[14.5px] font-medium text-fg">{a.title}</h3>
          <p className="mt-0.5 text-[13px] leading-relaxed text-fg-2">{a.summary}</p>
          <p className="mt-1.5 text-[12px] text-fg-3">
            {a.installed
              ? t("Đang chiếm {size} MB trên máy", { size: a.size_mb ?? a.disk_mb })
              : t("Tải về khoảng {download} MB · chiếm khoảng {disk} MB trên máy", { download: a.download_mb, disk: a.disk_mb })}
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1.5">
          {busy ? (
            <span className="inline-flex h-8 items-center gap-1.5 text-[13px] font-medium text-fg-2">
              <Loader2 className="size-4 animate-spin text-accent-text" aria-hidden />
              {a.busy === "install" ? t("Đang cài") : t("Đang gỡ")}
            </span>
          ) : a.pending_removal ? (
            <>
              <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-warn">
                <Clock className="size-3.5" aria-hidden /> {t("Gỡ khi khởi động lại")}
              </span>
              <Button size="sm" variant="ghost" onClick={() => void install()}>
                {t("Giữ lại")}
              </Button>
            </>
          ) : a.installed ? (
            <>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-ok-soft px-2.5 py-1 text-[12px] font-medium text-ok">
                <CircleCheck className="size-3.5" aria-hidden /> {t("Đã cài")}
              </span>
              <Button size="sm" variant="ghost" onClick={() => void remove()}>
                <Trash2 className="size-3.5" aria-hidden /> {t("Gỡ")}
              </Button>
            </>
          ) : (
            <Button size="sm" variant={a.switch_from ? "secondary" : "primary"} onClick={() => void install()}>
              {a.switch_from ? (
                <>
                  <ArrowRightLeft className="size-3.5" aria-hidden /> {t("Chuyển sang bộ này")}
                </>
              ) : (
                <>
                  <Download className="size-3.5" aria-hidden /> {t("Tải về")}
                </>
              )}
            </Button>
          )}
        </div>
      </div>

      {busy && (
        <div className="mt-3.5">
          <div className="flex items-center justify-between text-[12px] text-fg-3">
            <span>{a.step ?? t("Đang chuẩn bị")}</span>
            {pct != null && <span className="tabular-nums">{pct}%</span>}
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-subtle" role="progressbar" aria-valuenow={pct ?? undefined}>
            <div
              className={`h-full rounded-full bg-accent transition-[width] duration-500 ${pct == null ? "w-1/3 animate-pulse" : ""}`}
              style={pct != null ? { width: `${Math.max(3, pct)}%` } : undefined}
            />
          </div>
        </div>
      )}

      {!busy && a.hint && (
        <p className="mt-3 flex items-start gap-2 rounded-lg bg-accent-soft/60 px-3 py-2 text-[12.5px] leading-relaxed text-fg-2">
          <Lightbulb className="mt-0.5 size-3.5 shrink-0 text-accent-text" aria-hidden />
          {a.hint}
        </p>
      )}

      {!busy && a.error && (
        <p role="alert" className="mt-3 rounded-lg border border-warn-line bg-warn-soft px-3 py-2 text-[12.5px] text-warn">
          {a.error}
        </p>
      )}
    </div>
  );
}
