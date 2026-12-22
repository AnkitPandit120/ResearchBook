import { useEffect, useRef } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowRightLeft,
  BrainCircuit,
  CircleCheck,
  Clock,
  Download,
  Feather,
  Gem,
  Lightbulb,
  ListOrdered,
  Loader2,
  PackagePlus,
  PartyPopper,
  Terminal,
  Trash2,
} from "lucide-react";
import { api } from "../../api/client";
import type { AddonStatus } from "../../api/types";
import { t } from "../../i18n";
import { UNTITLED_NOTEBOOK, nbTitle } from "../../lib/notebookTitle";
import { AppLogo } from "../common/AppLogo";
import { useSystemStatus } from "../common/SystemControls";
import { ErrorState, Spinner } from "../common/Status";
import { Button, askConfirm, toast } from "../common/ui";
import { REMOTE_SESSION_KEY } from "../remote/session";
import { refreshEmbedding } from "./EmbeddingPanel";
import { FestiveLogoOptions } from "./FestiveLogoOptions";

export const ADDONS_KEY = ["addons"] as const;

/**
 * Danh sách bộ cài: đang cài / gỡ thì hỏi tiến độ mỗi giây. Cài / gỡ xong thì tải lại phần đọc hiểu (Cài đặt → Đọc
 * hiểu nguồn, bộ đọc hiểu của các sổ tay) vì bộ dùng được đã đổi.
 */
export function useAddons() {
  const qc = useQueryClient();
  const list = useQuery({
    queryKey: ADDONS_KEY,
    queryFn: api.addons,
    refetchInterval: (q) => (q.state.data?.some((a) => a.busy) ? 1000 : false),
  });
  const busy = list.data?.some((a) => a.busy) ?? false;
  const wasBusy = useRef(false);
  useEffect(() => {
    if (wasBusy.current && !busy) {
      refreshEmbedding(qc);
      void qc.invalidateQueries({ queryKey: ["storage"] });   // Cài đặt → Lưu trữ: dung lượng mô hình đã đổi
    }
    wasBusy.current = busy;
  }, [busy, qc]);
  // Bộ logo cài xong trong chưa tới một giây, có khi không kịp thấy trạng thái "đang cài": theo dõi thẳng đã cài hay chưa.
  const logos = list.data?.find((a) => a.kind === "look")?.installed;
  useEffect(() => {
    if (logos !== undefined) void qc.invalidateQueries({ queryKey: REMOTE_SESSION_KEY });
  }, [logos, qc]);
  return list;
}

/**
 * Tab "Bộ cài": các phần nặng, tuỳ chọn, KHÔNG BAO GIỜ tự tải. Ba bộ đọc hiểu chạy trên máy khác nhau (E5 Small - một
 * thẻ, chọn một trong hai bản; BGE-M3; Granite), bộ xếp hạng lại chạy trên máy và bộ logo theo dịp lễ. Bản cài lõi nhẹ;
 * ai cần thì tải về, không dùng nữa thì gỡ để lấy lại chỗ trống.
 */
export function AddonsPanel() {
  const system = useSystemStatus();
  const list = useAddons();

  if (list.isPending) return <Spinner />;
  if (list.isError) return <ErrorState message={list.error.message} onRetry={() => list.refetch()} />;

  const engines = list.data.filter((a) => (a.kind ?? "embed") === "embed");
  const rerankers = list.data.filter((a) => a.kind === "rerank");
  const looks = list.data.filter((a) => a.kind === "look");

  return (
    <div className="space-y-6">
      <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
        <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
          <PackagePlus className="size-5 text-accent-text" /> {t("Bộ cài")}
        </h2>
        <p className="mt-1.5 text-sm leading-relaxed text-fg-2">
          {t(
            "ResearchBook chỉ cài sẵn phần cần thiết cho nhẹ. Các phần dưới đây là tuỳ chọn và không bao giờ tự tải về: cần thì bấm tải, không dùng nữa thì gỡ để lấy lại chỗ trống.",
          )}
        </p>
      </section>

      <section>
        <div className="mb-2.5 px-1">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-3">{t("Bộ đọc hiểu chạy trên máy")}</h3>
          <p className="mt-0.5 text-[12px] leading-relaxed text-fg-3">
            {t(
              "Ba bộ khác nhau, cài bộ nào tuỳ bạn; mỗi sổ tay chọn bộ của mình ở dòng “AI đã đọc hiểu…” cuối khung Nguồn. Thư viện chạy mô hình (khoảng 85 MB) cài kèm bộ đầu tiên và chỉ được gỡ khi gỡ bộ cuối cùng.",
            )}
          </p>
        </div>
        <div className="space-y-3">
          <AddonList addons={engines} />
        </div>
      </section>

      {rerankers.length > 0 && (
        <section>
          <div className="mb-2.5 px-1">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-3">{t("Xếp hạng lại kết quả tìm")}</h3>
          </div>
          <div className="space-y-3">
            <AddonList addons={rerankers} />
          </div>
        </section>
      )}

      {looks.length > 0 && (
        <section>
          <div className="mb-2.5 px-1">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-3">{t("Giao diện")}</h3>
          </div>
          <div className="space-y-3">
            <AddonList addons={looks} />
          </div>
        </section>
      )}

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

/** Các mục chung một thẻ (`group`, vd. E5 Small: Cơ bản / Nâng cao) gộp thành một thẻ; mục khác mỗi mục một thẻ. */
export function AddonList({ addons }: { addons: AddonStatus[] }) {
  const cards: AddonStatus[][] = [];
  for (const a of addons) {
    const last = cards[cards.length - 1];
    if (a.group && last?.[0].group === a.group) last.push(a);
    else cards.push([a]);
  }
  return (
    <>
      {cards.map((c) =>
        c[0].group ? <AddonGroupCard key={c[0].group} options={c} /> : <AddonCard key={c[0].id} addon={c[0]} />,
      )}
    </>
  );
}

function AddonIcon({ id }: { id: string }) {
  const Icon = id.includes("reranker") ? ListOrdered
    : id.includes("bge-m3") ? Gem
    : id.includes("granite") ? Feather
    : id === "festive-logos" ? PartyPopper
    : BrainCircuit;
  return (
    <span aria-hidden className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-accent-soft text-accent-text">
      <Icon className="size-[18px]" />
    </span>
  );
}

/** Một bộ riêng (BGE-M3, Granite, bộ xếp hạng lại, bộ logo theo dịp lễ). */
export function AddonCard({ addon: a }: { addon: AddonStatus }) {
  const festive = a.kind === "look" && a.installed && a.busy === null;
  return (
    <div className="rb-card rounded-2xl border border-line bg-surface p-4 sm:p-5">
      <div className="flex items-start gap-3.5 max-sm:flex-wrap">
        {festive ? <AppLogo size={36} /> : <AddonIcon id={a.id} />}
        <div className="min-w-0 flex-1">
          <h3 className="text-[14.5px] font-medium text-fg">{a.title}</h3>
          <p className="mt-0.5 text-[13px] leading-relaxed text-fg-2">{a.summary}</p>
          <SizeLine a={a} />
          <RerankLink a={a} />
        </div>
        <AddonActions a={a} />
      </div>
      {festive && <FestiveLogoOptions />}
      <AddonNotes a={a} />
    </div>
  );
}

/** Thẻ chung, chọn một bản (E5 Small: Cơ bản / Nâng cao). Cài bản này thì bản kia được gỡ. */
function AddonGroupCard({ options }: { options: AddonStatus[] }) {
  const head = options[0];
  const title = head.group_title ?? head.title;
  return (
    <div className="rb-card rounded-2xl border border-line bg-surface p-4 sm:p-5">
      <div className="flex items-start gap-3.5">
        <AddonIcon id={head.group ?? head.id} />
        <div className="min-w-0 flex-1">
          <h3 className="text-[14.5px] font-medium text-fg">{title}</h3>
          {head.group_summary && <p className="mt-0.5 text-[13px] leading-relaxed text-fg-2">{head.group_summary}</p>}
        </div>
      </div>
      <div role="group" aria-label={title} className="mt-3.5 overflow-hidden rounded-xl border border-line">
        {options.map((o, i) => (
          <div
            key={o.id}
            className={`px-3.5 py-3 ${i > 0 ? "border-t border-line" : ""} ${o.installed ? "bg-accent-soft/40" : ""}`}
          >
            <div className="flex items-start gap-3 max-sm:flex-wrap">
              <div className="min-w-0 flex-1">
                <h4 className="text-[13.5px] font-medium text-fg">{o.option ?? o.title}</h4>
                <p className="mt-0.5 text-[12.5px] leading-relaxed text-fg-2">{o.summary}</p>
                <SizeLine a={o} />
              </div>
              <AddonActions a={o} />
            </div>
            <AddonNotes a={o} />
          </div>
        ))}
      </div>
    </div>
  );
}

function sizeText(a: AddonStatus): string {
  if (a.disk_kb != null) {
    return a.installed
      ? t("Đang chiếm {size} KB trên máy", { size: a.disk_kb })
      : t("Tải về khoảng {download} KB · chiếm khoảng {disk} KB trên máy", { download: a.download_kb ?? 0, disk: a.disk_kb });
  }
  return a.installed
    ? t("Đang chiếm {size} MB trên máy", { size: a.size_mb ?? a.disk_mb })
    : t("Tải về khoảng {download} MB · chiếm khoảng {disk} MB trên máy", { download: a.download_mb, disk: a.disk_mb });
}

function SizeLine({ a }: { a: AddonStatus }) {
  return <p className="mt-1.5 text-[12px] text-fg-3">{sizeText(a)}</p>;
}

/** Bộ xếp hạng lại đã cài mà chưa bật: lối tắt sang Cài đặt → Đọc hiểu nguồn. */
function RerankLink({ a }: { a: AddonStatus }) {
  const [, setParams] = useSearchParams();
  const location = useLocation();
  if (a.kind !== "rerank" || !a.installed || a.rerank_on || a.busy) return null;
  return (
    <button
      type="button"
      onClick={() => setParams({ tab: "embedding" }, { replace: true, state: location.state })}
      className="mt-1.5 inline-flex cursor-pointer items-center gap-1 text-[12px] font-medium text-accent-text hover:underline"
    >
      {t("Bật ở Đọc hiểu nguồn")} <ArrowRight className="size-3" aria-hidden />
    </button>
  );
}

/** Tên sổ tay để liệt kê trong hộp hỏi lại: tối đa 3 tên. */
function notebookNames(titles: string[]): string {
  const names = titles.map((x) => nbTitle(x) || t(UNTITLED_NOTEBOOK));
  return names.length <= 3 ? names.join(", ") : `${names.slice(0, 3).join(", ")}, …`;
}

function AddonActions({ a }: { a: AddonStatus }) {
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
    const size = a.size_mb ?? a.disk_mb;
    const users = a.used_by ?? [];
    // Bộ đang được dùng: nói rõ ai đang dùng và chuyện gì xảy ra sau khi gỡ (không mất dữ liệu).
    const message = a.kind === "look"
      ? t("Logo trở lại hình mặc định. Cài lại lúc nào cũng được.")
      : a.rerank_on
      ? t(
          "Lấy lại khoảng {size} MB. Xếp hạng lại đang dùng bộ này: gỡ xong, kết quả tìm giữ thứ tự cũ cho tới khi bạn cài lại hoặc chọn bộ khác ở Đọc hiểu nguồn.",
          { size },
        )
      : users.length > 0
        ? t(
            "Lấy lại khoảng {size} MB. {n} sổ tay đang dùng bộ này: {names}. Các sổ tay đó sẽ tạm dùng bộ đọc hiểu khác (hoặc tìm theo từ khoá); phần AI đã đọc vẫn được giữ, cài lại là dùng tiếp ngay.",
            { size, n: users.length, names: notebookNames(users) },
          )
        : t("Lấy lại khoảng {size} MB. Không sổ tay nào đang dùng bộ này; cài lại lúc nào cũng được.", { size });
    const ok = await askConfirm({
      title: t("Gỡ {name}?", { name: a.title }),
      message,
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

  return (
    // Nhãn trạng thái và nút cùng một hàng, canh giữa theo chiều dọc. Điện thoại: cả hàng nằm dưới phần chữ.
    <div className="flex shrink-0 flex-wrap items-center justify-end gap-2 max-sm:w-full">
      {a.busy !== null ? (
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
  );
}

/** Tiến độ khi đang cài / gỡ, gợi ý theo tài liệu, lỗi. */
function AddonNotes({ a }: { a: AddonStatus }) {
  const busy = a.busy !== null;
  const pct = a.progress != null ? Math.round(a.progress * 100) : null;
  return (
    <>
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
    </>
  );
}
