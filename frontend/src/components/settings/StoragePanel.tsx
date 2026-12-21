import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, ChevronDown, HardDrive, Loader2, Sparkles, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import { keys } from "../../api/hooks";
import type { CleanupKey, StorageCategoryKey, StorageInfo } from "../../api/types";
import { ErrorState, Spinner } from "../common/Status";
import { Button, Dialog, askConfirm, toast } from "../common/ui";
import { fmtNum, t, tr } from "../../i18n";
import { nbTitle } from "../../lib/notebookTitle";
import { useRemoteView } from "../remote/RemoteLoginGate";
import { Switch } from "./UsageBackupPanel";

const STORAGE_KEY = ["storage"] as const;

// Màu theo LOẠI (không theo thứ hạng): một loại luôn một màu, kể cả khi loại khác bằng 0 và bị ẩn.
const SERIES: Record<StorageCategoryKey, string> = {
  originals: "var(--rb-series-1)",
  content: "var(--rb-series-2)",
  vectors: "var(--rb-series-3)",
  models: "var(--rb-series-4)",
  audio: "var(--rb-series-5)",
  backups: "var(--rb-series-6)",
  temp: "var(--rb-series-7)",
  other: "var(--rb-series-8)",
};

export function fmtBytes(n: number): string {
  if (n <= 0) return "0 MB";
  if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`;
  if (n >= 1024 ** 3) return `${fmtNum(n / 1024 ** 3, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} GB`;
  return `${fmtNum(n / (1024 * 1024), { minimumFractionDigits: 1, maximumFractionDigits: 1 })} MB`;
}

const pct = (part: number, whole: number) =>
  fmtNum(whole > 0 ? part / whole : 0, { style: "percent", maximumFractionDigits: 0 });

/** Tab "Lưu trữ" trong trang Cài đặt: ResearchBook chiếm bao nhiêu trên máy, phân tích, dọn dẹp. */
export function StoragePanel() {
  const remoteView = useRemoteView();
  const qc = useQueryClient();
  const info = useQuery({ queryKey: STORAGE_KEY, queryFn: api.storage });
  const [analysis, setAnalysis] = useState(false);
  const [cleaning, setCleaning] = useState(false);

  const refresh = async () => {
    await qc.invalidateQueries({ queryKey: STORAGE_KEY });
    await qc.invalidateQueries({ queryKey: keys.notebooks }); // cờ "còn file gốc" của các nguồn cũng đổi
  };

  if (info.isPending) return <Spinner />;
  if (info.isError) return <ErrorState message={info.error.message} onRetry={() => info.refetch()} />;
  const data = info.data;
  // "Khác" (cấu hình, chứng chỉ...) thường chỉ vài KB: dưới 1 MB thì không đáng hiện.
  const shown = data.categories.filter((c) => c.bytes >= (c.key === "other" ? 1024 * 1024 : 1024));
  const cleanable = data.cleanup.filter((c) => c.recommended).reduce((s, c) => s + c.bytes, 0);

  return (
    <div className="space-y-6">
      <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-1">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-medium text-fg-2">
              <HardDrive className="size-4 text-accent-text" /> {t("Dung lượng đang sử dụng")}
            </h2>
            <div className="mt-1 text-5xl font-semibold tracking-tight text-fg">{fmtBytes(data.total_bytes)}</div>
          </div>
          {data.disk.total_bytes > 0 && (
            <p className="pb-1 text-xs text-fg-3">{t("Ổ đĩa còn trống {size}", { size: fmtBytes(data.disk.free_bytes) })}</p>
          )}
        </div>

        {/* Thanh mảnh chia phần: tên và dung lượng nằm ở danh sách ngay dưới (mỗi dòng có ô màu tương ứng). */}
        <div
          className="mt-5 flex h-2 w-full gap-[2px] overflow-hidden rounded-full bg-muted"
          role="img"
          aria-label={shown.map((c) => `${c.label} ${fmtBytes(c.bytes)}`).join(", ")}
        >
          {shown.map((c) => (
            <div
              key={c.key}
              title={`${c.label}: ${fmtBytes(c.bytes)} (${pct(c.bytes, data.total_bytes)})`}
              className="h-full min-w-[3px] first:rounded-l-full last:rounded-r-full"
              style={{ flexGrow: c.bytes, flexBasis: 0, background: SERIES[c.key] }}
            />
          ))}
        </div>

        <ul className="mt-4 divide-y divide-line/70">
          {shown.map((c) => (
            <li key={c.key} className="flex items-center gap-3 py-2.5">
              <span aria-hidden className="size-2.5 shrink-0 rounded-[3px]" style={{ background: SERIES[c.key] }} />
              <div className="min-w-0 flex-1">
                <div className="text-sm text-fg">{c.label}</div>
                <div className="truncate text-xs text-fg-3">{c.hint}</div>
              </div>
              <span className="shrink-0 text-xs tabular-nums text-fg-3">{pct(c.bytes, data.total_bytes)}</span>
              <span className="w-20 shrink-0 text-right text-sm font-medium tabular-nums text-fg">{fmtBytes(c.bytes)}</span>
            </li>
          ))}
        </ul>

        <div className="mt-4 flex flex-wrap gap-2.5">
          <Button onClick={() => setAnalysis((v) => !v)} aria-expanded={analysis}>
            <BarChart3 className="size-4" /> {t("Phân tích dung lượng")}
            <ChevronDown className={`size-3.5 transition-transform ${analysis ? "rotate-180" : ""}`} />
          </Button>
          {!remoteView && (
            <Button variant="primary" onClick={() => setCleaning(true)}>
              <Sparkles className="size-4" /> {t("Dọn dẹp")}{cleanable > 0 ? ` · ${fmtBytes(cleanable)}` : ""}
            </Button>
          )}
        </div>
        <p className="mt-3 text-xs text-fg-3">
          {tr("Thư mục dữ liệu: {path}", {
            path: <code className="rounded bg-subtle px-1 py-0.5 font-mono text-[11px] text-fg-2">{data.data_dir}</code>,
          })}
        </p>
      </section>

      {!remoteView && <Options data={data} />}
      {analysis && <Analysis data={data} remoteView={remoteView} onChanged={refresh} />}
      <CleanupDialog open={cleaning} data={data} onClose={() => setCleaning(false)} onDone={refresh} />
    </div>
  );
}

/** Dòng của "Mô hình AI local": mỗi bộ chạy trên máy đã có một dòng; phần lẻ còn lại (>= 1 MB) gộp dòng "Khác". */
function modelRows(models: StorageInfo["models"]): { id: string; label: string; bytes: number }[] {
  const items = models.items ?? [];
  if (!items.length) return [{ id: "models", label: t("Mô hình đọc hiểu"), bytes: models.models_bytes }];
  const rest = models.models_bytes - items.reduce((sum, m) => sum + m.bytes, 0);
  return rest >= 1024 * 1024 ? [...items, { id: "rest", label: t("Khác"), bytes: rest }] : items;
}

function Options({ data }: { data: StorageInfo }) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState<"keep" | "compact" | null>(null);
  const vc = data.vector_compaction;
  const save = async (which: "keep" | "compact", call: () => Promise<StorageInfo>) => {
    setBusy(which);
    try {
      qc.setQueryData(STORAGE_KEY, await call());
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(null);
    }
  };
  const vectorNote = vc.compact
    ? t("Đang tiết kiệm khoảng {size}. Tắt thì database to thêm chừng đó.", { size: fmtBytes(vc.half_bytes) })
    : vc.saving_if_on > 0
      ? t("Bật lên sẽ tiết kiệm khoảng {size}.", { size: fmtBytes(vc.saving_if_on) })
      : t("Chưa có dữ liệu đọc hiểu nào để nén.");

  return (
    <section className="rb-card divide-y divide-line rounded-2xl border border-line bg-surface px-5 sm:px-6">
      <div className="flex items-start gap-3 py-5">
        <div className="min-w-0 flex-1">
          <label htmlFor="keep-originals" className="cursor-pointer font-serif text-[17px] font-medium text-fg">
            {t("Giữ file gốc sau khi xử lý")}
          </label>
          <p className="mt-1 text-sm leading-relaxed text-fg-2">
            {t("Tắt thì file PDF, Word… được xoá ngay khi xử lý xong. Nội dung, trích dẫn và số trang vẫn giữ nguyên.")}
          </p>
        </div>
        <Switch
          id="keep-originals"
          checked={data.keep_originals}
          onChange={(v) => busy === null && void save("keep", () => api.setKeepOriginals(v))}
        />
      </div>

      <div className="flex items-start gap-3 py-5">
        <div className="min-w-0 flex-1">
          <label htmlFor="compact-vectors" className="cursor-pointer font-serif text-[17px] font-medium text-fg">
            {t("Nén dữ liệu đọc hiểu")}
          </label>
          <p className="mt-1 text-sm leading-relaxed text-fg-2">
            {t("Dữ liệu đọc hiểu (embedding) chỉ còn một nửa dung lượng, kết quả tìm gần như không đổi.")} {vectorNote}
          </p>
          <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-[13px] leading-relaxed">
            <dt className="font-medium text-fg">{t("Nên bật")}</dt>
            <dd className="text-fg-2">{t("Khi sổ tay có hàng nghìn trang tài liệu hoặc ổ đĩa sắp đầy.")}</dd>
            <dt className="font-medium text-fg">{t("Không cần")}</dt>
            <dd className="text-fg-2">{t("Khi tài liệu còn ít: chỉ bớt được vài MB.")}</dd>
            <dt className="font-medium text-fg">{t("Đánh đổi")}</dt>
            <dd className="text-fg-2">
              {t("Vài kết quả sát điểm nhau có thể đổi chỗ. Tắt đi là về dạng lưu cũ ngay, không tốn phí đọc lại.")}
            </dd>
          </dl>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {busy === "compact" && <Loader2 className="size-4 animate-spin text-fg-3" aria-label={t("Đang chuyển đổi")} />}
          <Switch
            id="compact-vectors"
            checked={vc.compact}
            onChange={(v) => busy === null && void save("compact", () => api.setCompactVectors(v))}
          />
        </div>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ phân tích

function Analysis({ data, remoteView, onChanged }: { data: StorageInfo; remoteView: boolean; onChanged: () => Promise<void> }) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState<string | null>(null);
  const db = data.database;
  const index = Math.max(db.content_bytes - db.text_bytes - db.chunks_bytes, 0);

  const freeNotebook = async (id: string, title: string, count: number, bytes: number) => {
    const ok = await askConfirm({
      title: t("Bỏ file gốc của \"{title}\"?", { title }),
      message: t("Xoá {n} file gốc ({size}). Nội dung, trích dẫn và số trang vẫn giữ nguyên.", {
        n: count,
        size: fmtBytes(bytes),
      }),
      confirmLabel: t("Giải phóng {size}", { size: fmtBytes(bytes) }),
      danger: true,
    });
    if (!ok) return;
    setBusy(id);
    try {
      const r = await api.freeOriginals(id);
      toast(t("Đã giải phóng {size}", { size: fmtBytes(r.freed_bytes) }));
      await onChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(null);
    }
  };

  const dropVectors = async (key: string, label: string, bytes: number) => {
    const ok = await askConfirm({
      title: t("Xoá dữ liệu đọc hiểu của {name}?", { name: label }),
      message: t("Giải phóng {size}. Sau này chọn lại bộ này thì phải đọc lại nguồn từ đầu.", { size: fmtBytes(bytes) }),
      confirmLabel: t("Xoá"),
      danger: true,
    });
    if (!ok) return;
    setBusy(key);
    try {
      await api.deleteEmbeddingStorage(key);
      await api.storageCleanup(["database"]).catch(() => undefined); // trả chỗ trống cho ổ đĩa
      toast(t("Đã xoá"));
      await onChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(null);
    }
  };

  const dbRows = [
    { label: t("Chữ đã trích của các nguồn"), bytes: db.text_bytes },
    { label: t("Các đoạn (bản hiển thị và bản bỏ dấu để tìm)"), bytes: db.chunks_bytes },
    { label: t("Chỉ mục tìm kiếm, chat, ghi chú"), bytes: index },
    { label: t("Dữ liệu đọc hiểu (embedding)"), bytes: db.vectors_bytes },
    { label: t("Chỗ trống (nén database để lấy lại)"), bytes: db.free_bytes },
  ];

  return (
    <section className="rb-card space-y-6 rounded-2xl border border-line bg-surface p-5 sm:p-6">
      <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
        <BarChart3 className="size-5 text-accent-text" /> {t("Phân tích dung lượng")}
      </h2>

      <div>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-fg-3">{t("Theo notebook")}</h3>
        {data.notebooks.length === 0 ? (
          <p className="text-sm text-fg-3">{t("Chưa có notebook nào chiếm dung lượng.")}</p>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-line">
            <table className="w-full min-w-[560px] text-sm">
              <thead>
                <tr className="border-b border-line text-left text-xs text-fg-3">
                  <th className="px-3.5 py-2 font-medium">{t("Notebook")}</th>
                  <th className="px-2 py-2 text-right font-medium">{t("File gốc")}</th>
                  <th className="px-2 py-2 text-right font-medium">{t("Nội dung")}</th>
                  <th className="px-2 py-2 text-right font-medium">{t("Embedding")}</th>
                  <th className="px-2 py-2 text-right font-medium">{t("Tổng")}</th>
                  {!remoteView && <th className="px-3.5 py-2" />}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.notebooks.map((n) => (
                  <tr key={n.notebook_id}>
                    <td className="max-w-[220px] truncate px-3.5 py-2 text-fg" title={nbTitle(n.title)}>
                      {n.emoji ? `${n.emoji} ` : ""}
                      {nbTitle(n.title)}
                    </td>
                    <td className="px-2 py-2 text-right tabular-nums text-fg-2">
                      {n.files ? `${fmtBytes(n.original_bytes)}` : "—"}
                    </td>
                    <td className="px-2 py-2 text-right tabular-nums text-fg-2">{fmtBytes(n.data_bytes)}</td>
                    <td className="px-2 py-2 text-right tabular-nums text-fg-2">
                      {n.vectors_bytes ? fmtBytes(n.vectors_bytes) : "—"}
                    </td>
                    <td className="px-2 py-2 text-right font-medium tabular-nums text-fg">{fmtBytes(n.total_bytes)}</td>
                    {!remoteView && (
                      <td className="px-3.5 py-1.5 text-right">
                        {n.freeable_count > 0 && (
                          <Button
                            size="sm"
                            disabled={busy !== null}
                            onClick={() => void freeNotebook(n.notebook_id, nbTitle(n.title), n.freeable_count, n.freeable_bytes)}
                            title={t("Bỏ {n} file gốc đã xử lý xong", { n: fmtNum(n.freeable_count) })}
                          >
                            {busy === n.notebook_id && <Loader2 className="size-3.5 animate-spin" />} {t("Bỏ file gốc")}
                          </Button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-2 text-xs text-fg-3">{t("Phần nội dung và embedding là ước tính theo độ dài dữ liệu.")}</p>
      </div>

      <div>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-fg-3">
          {t("Bên trong database · {size}", { size: fmtBytes(db.file_bytes) })}
        </h3>
        <ul className="divide-y divide-line rounded-xl border border-line text-sm">
          {dbRows.map((r) => (
            <li key={r.label} className="flex items-center gap-2 px-3.5 py-2.5">
              <span className="min-w-0 flex-1 text-fg-2">{r.label}</span>
              <span className="shrink-0 tabular-nums text-xs text-fg-3">{pct(r.bytes, db.file_bytes)}</span>
              <span className="w-20 shrink-0 text-right tabular-nums text-fg">{fmtBytes(r.bytes)}</span>
            </li>
          ))}
        </ul>
      </div>

      {data.embeddings.length > 0 && (
        <div>
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-fg-3">{t("Dữ liệu đọc hiểu theo bộ")}</h3>
          <ul className="divide-y divide-line rounded-xl border border-line text-sm">
            {data.embeddings.map((e) => (
              <li key={e.key} className="flex items-center gap-2 px-3.5 py-2.5">
                <div className="min-w-0 flex-1">
                  <div className="truncate text-fg">{e.label}</div>
                  <div className="text-xs text-fg-3">
                    {t("{n} đoạn", { n: fmtNum(e.chunks) })} · {t("{n} sổ tay", { n: fmtNum(e.notebooks) })}
                  </div>
                </div>
                <span className="shrink-0 tabular-nums text-fg">{fmtBytes(e.bytes)}</span>
                {e.in_use > 0 || e.kept ? (
                  <span className="shrink-0 rounded-md bg-subtle px-1.5 py-px text-[11px] text-fg-2">{t("Đang dùng")}</span>
                ) : (
                  !remoteView && (
                    <Button size="sm" disabled={busy !== null} onClick={() => void dropVectors(e.key, e.label, e.bytes)}>
                      {busy === e.key ? <Loader2 className="size-3.5 animate-spin" /> : <Trash2 className="size-3.5" />} {t("Xoá")}
                    </Button>
                  )
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {data.models.models_bytes + data.models.libraries_bytes > 0 && (
        <div>
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-fg-3">{t("Mô hình AI local")}</h3>
          <ul className="divide-y divide-line rounded-xl border border-line text-sm">
            {/* Từng bộ chạy trên máy đã có (E5 Small, BGE-M3, Granite, bộ xếp hạng lại); phần lẻ còn lại gộp một dòng. */}
            {modelRows(data.models).map((m) => (
              <li key={m.id} className="flex items-center gap-2 px-3.5 py-2.5">
                <span className="min-w-0 flex-1 truncate text-fg-2">{m.label}</span>
                <span className="tabular-nums text-fg">{fmtBytes(m.bytes)}</span>
              </li>
            ))}
            <li className="flex items-center gap-2 px-3.5 py-2.5">
              <span className="min-w-0 flex-1 text-fg-2">{t("Thư viện chạy mô hình")}</span>
              <span className="tabular-nums text-fg">{fmtBytes(data.models.libraries_bytes)}</span>
            </li>
          </ul>
          <p className="mt-2 text-xs text-fg-3">
            {tr("Gỡ ở <link>Cài đặt → Bộ cài</link>.", {
              link: (c) => (
                <button
                  type="button"
                  className="cursor-pointer text-accent-text underline-offset-2 hover:underline"
                  onClick={() => navigate("/settings?tab=addons", { replace: true })}
                >
                  {c}
                </button>
              ),
            })}
          </p>
        </div>
      )}
    </section>
  );
}

// ------------------------------------------------------------------ dọn dẹp

function CleanupDialog({
  open,
  data,
  onClose,
  onDone,
}: {
  open: boolean;
  data: StorageInfo;
  onClose: () => void;
  onDone: () => Promise<void>;
}) {
  const items = data.cleanup;
  const [picked, setPicked] = useState<Set<CleanupKey> | null>(null);
  const [busy, setBusy] = useState(false);
  // Mỗi lần mở: chọn sẵn các mục không mất gì (và có thứ để dọn).
  const sel = picked ?? new Set(items.filter((i) => i.recommended && (i.bytes > 0 || i.count > 0)).map((i) => i.key));
  const total = items
    .filter((i) => sel.has(i.key) && !(i.key === "old_backups" && sel.has("all_backups")))
    .reduce((s, i) => s + i.bytes, 0);

  const close = () => {
    if (busy) return;
    setPicked(null);
    onClose();
  };

  const toggle = (key: CleanupKey) => {
    const next = new Set(sel);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    setPicked(next);
  };

  const run = async () => {
    setBusy(true);
    try {
      const r = await api.storageCleanup([...sel]);
      const errors = r.results.filter((x) => x.error);
      toast(t("Đã dọn {size}", { size: fmtBytes(r.freed_bytes) }));
      for (const e of errors) toast(e.error!, "error");
      await onDone();
      setPicked(null);
      onClose();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={close}
      title={t("Dọn dẹp")}
      footer={
        <>
          <Button onClick={close} disabled={busy}>
            {t("Huỷ")}
          </Button>
          <Button variant="primary" onClick={() => void run()} disabled={busy || sel.size === 0}>
            {busy ? <Loader2 className="size-4 animate-spin" /> : <Sparkles className="size-4" />}
            {total > 0 ? t("Dọn dẹp ~{size}", { size: fmtBytes(total) }) : t("Dọn dẹp")}
          </Button>
        </>
      }
    >
      <p className="mb-3 text-sm text-fg-2">{t("Các mục chọn sẵn không làm mất gì. Mục còn lại có cái giá, đọc kỹ trước khi chọn.")}</p>
      <ul className="space-y-2">
        {items.map((i) => {
          // "Tất cả bản sao lưu" đã bao gồm "bản sao lưu cũ".
          const covered = i.key === "old_backups" && sel.has("all_backups");
          const empty = (i.bytes === 0 && i.count === 0 && i.key !== "database") || covered;
          return (
            <li key={i.key}>
              <label
                className={`flex gap-3 rounded-xl border p-3 transition ${
                  sel.has(i.key) ? "border-accent/50 bg-accent-soft/40" : "border-line"
                } ${empty ? "opacity-55" : "cursor-pointer hover:bg-subtle/50"}`}
              >
                <input
                  type="checkbox"
                  className="rb-checkbox mt-0.5"
                  checked={sel.has(i.key) || covered}
                  disabled={empty || busy}
                  onChange={() => toggle(i.key)}
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="text-sm font-medium text-fg">{i.label}</span>
                    <span className="shrink-0 text-xs tabular-nums text-fg-2">
                      {covered ? "" : empty ? t("Không có") : i.bytes > 0 ? fmtBytes(i.bytes) : ""}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs leading-relaxed text-fg-3">{i.description}</p>
                </div>
              </label>
            </li>
          );
        })}
      </ul>
    </Dialog>
  );
}
