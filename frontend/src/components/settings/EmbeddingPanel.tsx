import { useState, type FormEvent } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  BrainCircuit,
  ChevronDown,
  CircleCheck,
  CircleDashed,
  CirclePause,
  Database,
  ExternalLink,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  PackagePlus,
  Repeat,
  Sparkles,
  Trash2,
  TriangleAlert,
} from "lucide-react";
import { api } from "../../api/client";
import type { EmbeddingProviderSettings, EmbeddingSettings, EmbeddingStorageItem } from "../../api/types";
import { fmtNum, t, tr } from "../../i18n";
import { formatPrice } from "../../lib/models";
import { ProviderLogo } from "../common/ProviderLogo";
import { ErrorState, InlineError, Spinner } from "../common/Status";
import { Button, askConfirm, toast } from "../common/ui";

export const EMBEDDING_SETTINGS_KEY = ["settings", "embedding"] as const;
const STORAGE_KEY = ["settings", "embedding", "storage"] as const;

/**
 * Đổi key / bộ mặc định / cài hoặc gỡ bộ chạy trên máy: tải lại Cài đặt, danh sách dữ liệu đã lưu và trạng thái đọc
 * hiểu của các sổ tay.
 */
export function refreshEmbedding(qc: QueryClient) {
  void qc.invalidateQueries({ queryKey: EMBEDDING_SETTINGS_KEY });
  void qc.invalidateQueries({
    predicate: (q) => q.queryKey[0] === "notebooks" && (q.queryKey[2] === "index-status" || q.queryKey[2] === "embeddings"),
  });
}

/**
 * Tab "Đọc hiểu nguồn": hãng embedding và key, bộ gán sẵn cho sổ tay mới, dữ liệu đọc hiểu đã lưu.
 * Mỗi sổ tay tự chọn bộ của mình ở dòng trạng thái cuối khung Nguồn.
 */
export function EmbeddingPanel() {
  const config = useQuery({ queryKey: EMBEDDING_SETTINGS_KEY, queryFn: api.embeddingSettings });

  if (config.isPending) return <Spinner />;
  if (config.isError) return <ErrorState message={config.error.message} onRetry={() => config.refetch()} />;

  const data = config.data;
  const own = data.providers.filter((p) => !p.shared);
  const shared = data.providers.filter((p) => p.shared);

  return (
    <div className="space-y-6">
      <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
        <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
          <BrainCircuit className="size-5 text-accent-text" /> {t("Đọc hiểu nguồn")}
        </h2>
        <p className="mt-1.5 text-sm leading-relaxed text-fg-2">
          {tr(
            "Bộ đọc hiểu giúp AI tìm đúng đoạn liên quan theo <b>ý nghĩa</b>, kể cả khi bạn hỏi bằng lời của mình. Bộ chạy ngay trên máy miễn phí, tài liệu không rời khỏi máy (tải ở tab Bộ cài). Bộ của các hãng AI hiểu nghĩa tốt hơn với tài liệu dài, chỉ tốn một ít phí khi đọc lần đầu.",
            { b: (c) => <strong className="font-medium text-fg">{c}</strong> },
          )}
        </p>
        <ul className="mt-3 space-y-1.5 text-[13px] leading-relaxed text-fg-2">
          <li className="flex items-start gap-2">
            <Sparkles className="mt-0.5 size-3.5 shrink-0 text-accent-text" aria-hidden />
            <span>
              {tr("Mỗi sổ tay tự chọn bộ của mình: bấm dòng <b>AI đã đọc hiểu…</b> ở cuối khung Nguồn.", {
                b: (c) => <strong className="font-medium text-fg">{c}</strong>,
              })}
            </span>
          </li>
          <li className="flex items-start gap-2">
            <Repeat className="mt-0.5 size-3.5 shrink-0 text-accent-text" aria-hidden />
            <span>
              {t("Đổi qua lại không phải đọc lại: mỗi bộ giữ phần đã đọc, chỉ nguồn mới thêm (hoặc tải lên lại) mới phải đọc.")}
            </span>
          </li>
          <li className="flex items-start gap-2">
            <Lock className="mt-0.5 size-3.5 shrink-0 text-fg-3" aria-hidden />
            <span>{t("Key chỉ lưu trên máy tính này; sau khi lưu, ứng dụng chỉ hiện 4 ký tự cuối.")}</span>
          </li>
        </ul>
      </section>

      <NewNotebookChoice data={data} />
      <RerankChoice data={data} />

      <ProviderGroup
        title={t("Chỉ dùng để đọc hiểu")}
        hint={t("Dán key của hãng vào đây để dùng bộ đọc hiểu của hãng đó.")}
        providers={own}
      />
      <ProviderGroup
        title={t("Dùng chung key với phần trò chuyện")}
        hint={t("Có key ở tab AI & API key là dùng được ngay, không cần nhập lại.")}
        providers={shared}
      />

      <StorageSection />
    </div>
  );
}

// ------------------------------------------------------------------ bộ cho sổ tay mới

function NewNotebookChoice({ data }: { data: EmbeddingSettings }) {
  const qc = useQueryClient();
  const [pending, setPending] = useState<string | null>(null);
  const current = data.new_notebooks;
  const available = data.choices.filter((c) => c.available && c.id !== "local");
  const defaultLabel =
    data.default === "local" || !data.default
      ? data.local.label
      : (data.choices.find((c) => c.id === data.default)?.label ?? data.default);
  // Bộ đã chọn trước đó nhưng nay không dùng được (xoá key...): vẫn hiện để người dùng thấy và đổi.
  const stale = current && current !== "local" && !available.some((c) => c.id === current)
    ? data.choices.find((c) => c.id === current)
    : undefined;

  const rows: { id: string | null; label: string; meta: string; provider: string; disabled?: string | null }[] = [
    {
      id: null,
      label: t("Bộ mặc định"),
      // Bộ chạy trên máy (E5 Small, hoặc BGE-M3 / Granite khi chưa cài E5): miễn phí.
      meta: `${defaultLabel}${data.default === "local" || data.default?.startsWith("onnx:") ? ` · ${t("miễn phí")}` : ""}`,
      provider: data.default?.split(":")[0] ?? "local",
    },
    ...(data.local_available && data.default !== "local"
      ? [{ id: "local", label: data.local.label, meta: t("Miễn phí · tài liệu không rời khỏi máy"), provider: "local" }]
      : []),
    ...available.map((c) => ({
      id: c.id,
      label: c.label,
      meta: c.provider === "onnx" ? t("Miễn phí · tài liệu không rời khỏi máy") : priceText(c.price_per_m),
      provider: c.provider,
    })),
    ...(stale ? [{ id: stale.id, label: stale.label, meta: priceText(stale.price_per_m), provider: stale.provider, disabled: stale.reason }] : []),
  ];

  const select = async (id: string | null) => {
    if (id === current) return;
    setPending(id ?? "default");
    try {
      qc.setQueryData(EMBEDDING_SETTINGS_KEY, await api.setNewNotebookEmbedding(id));
      toast(t("Đã lưu. Sổ tay tạo sau này sẽ dùng bộ đọc hiểu này."));
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setPending(null);
    }
  };

  return (
    <section>
      <div className="mb-2.5 px-1">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-3">{t("Bộ đọc hiểu cho sổ tay mới")}</h3>
        <p className="mt-0.5 text-[12px] text-fg-3">
          {t("Chỉ áp dụng cho sổ tay tạo sau này; sổ tay đã có giữ nguyên bộ của nó (không tự đọc lại, không phát sinh phí).")}
        </p>
      </div>
      <div role="radiogroup" aria-label={t("Bộ đọc hiểu cho sổ tay mới")} className="rb-card overflow-hidden rounded-2xl border border-line bg-surface">
        {rows.map((r, i) => {
          const active = r.id === current;
          const busy = pending === (r.id ?? "default");
          return (
            <button
              key={r.id ?? "default"}
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => void select(r.id)}
              disabled={pending !== null || (!!r.disabled && !active)}
              title={r.disabled ?? undefined}
              className={`flex w-full cursor-pointer items-center gap-3 px-4 py-2.5 text-left transition disabled:cursor-default sm:px-5 ${
                i > 0 ? "border-t border-line" : ""
              } ${active ? "bg-accent-soft/55" : "hover:bg-subtle/50"}`}
            >
              <span
                aria-hidden
                className={`flex size-4 shrink-0 items-center justify-center rounded-full border-[1.5px] transition ${
                  active ? "border-accent bg-accent" : "border-line-strong"
                }`}
              >
                {busy ? (
                  <Loader2 className="size-2.5 animate-spin text-accent-fg" />
                ) : (
                  active && <span className="size-1.5 rounded-full bg-accent-fg" />
                )}
              </span>
              <ProviderLogo id={r.provider} label={r.label} size="sm" decorative />
              <span className="min-w-0 flex-1">
                <span className={`block truncate text-[13px] text-fg ${active ? "font-semibold" : "font-medium"}`}>{r.label}</span>
                <span className={`block truncate text-[11px] ${r.disabled ? "text-warn" : "text-fg-3"}`}>
                  {r.disabled ?? r.meta}
                </span>
              </span>
            </button>
          );
        })}
      </div>
      <NotInstalled items={data.choices.filter((c) => !c.available && c.addon && c.id !== current)} />
      {available.length === 0 && (
        <p className="mt-2 px-1 text-xs text-fg-3">{t("Thêm key của một hãng bên dưới để có thêm lựa chọn.")}</p>
      )}
    </section>
  );
}

/**
 * Bộ chạy trên máy chưa cài: hiện kèm dung lượng tải (lý do từ máy chủ) và lối tắt sang tab Bộ cài. Không bao giờ tự
 * tải: chỉ cài khi người dùng bấm ở Bộ cài.
 */
function NotInstalled({ items }: { items: { id: string; label: string; provider: string; reason: string | null }[] }) {
  const [, setParams] = useSearchParams();
  const location = useLocation();
  if (!items.length) return null;
  return (
    <div className="mt-2 overflow-hidden rounded-2xl border border-dashed border-line">
      <p className="px-4 pt-2.5 text-[11px] font-medium uppercase tracking-wide text-fg-3 sm:px-5">{t("Chạy trên máy, chưa cài")}</p>
      {items.map((c) => (
        <div key={c.id} className="flex items-center gap-3 px-4 py-2 sm:px-5">
          <ProviderLogo id={c.provider} label={c.label} size="sm" decorative />
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[13px] font-medium text-fg-2">{c.label}</span>
            {c.reason && <span className="block text-[11px] leading-snug text-fg-3">{c.reason}</span>}
          </span>
          <Button size="sm" className="shrink-0" onClick={() => setParams({ tab: "addons" }, { replace: true, state: location.state })}>
            <PackagePlus className="size-3.5" aria-hidden /> {t("Mở Bộ cài")}
          </Button>
        </div>
      ))}
    </div>
  );
}

function priceText(price: number | null): string {
  if (price == null) return t("Miễn phí");
  if (price === 0) return t("Miễn phí");
  return t("{price} / 1 triệu token", { price: formatPrice(price) });
}

// ------------------------------------------------------------------ xếp hạng lại

/** Ước tính chi phí mỗi câu hỏi: ~30 đoạn × ~750 token được đọc lại. */
const RERANK_TOKENS_PER_QUESTION = 22_000;

function RerankChoice({ data }: { data: EmbeddingSettings }) {
  const qc = useQueryClient();
  const [pending, setPending] = useState<string | null>(null);
  const current = data.rerank;
  const available = data.rerank_choices.filter((c) => c.available);
  const stale = current && !available.some((c) => c.id === current)
    ? data.rerank_choices.find((c) => c.id === current)
    : undefined;

  const rows: { id: string | null; label: string; meta: string; provider: string; disabled?: string | null }[] = [
    { id: null, label: t("Tắt||không dùng"), meta: t("Dùng thứ tự tìm được, không tốn thêm phí"), provider: "local" },
    ...available.map((c) => ({ id: c.id, label: c.label, meta: rerankMeta(c.price_per_m, c.note), provider: c.provider })),
    ...(stale ? [{ id: stale.id, label: stale.label, meta: "", provider: stale.provider, disabled: stale.reason }] : []),
  ];

  const select = async (id: string | null) => {
    if (id === current) return;
    setPending(id ?? "off");
    try {
      const r = await api.setRerank(id);
      if (r.settings) qc.setQueryData(EMBEDDING_SETTINGS_KEY, r.settings);
      toast(r.message, r.ok ? undefined : "error");
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setPending(null);
    }
  };

  return (
    <section>
      <div className="mb-2.5 px-1">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-3">{t("Xếp hạng lại kết quả tìm")}</h3>
        <p className="mt-0.5 text-[12px] text-fg-3">
          {t("Với tài liệu dài, AI đọc lại các đoạn tìm được cùng câu hỏi và đưa đoạn sát ý nhất lên đầu. Áp dụng cho mọi sổ tay.")}
        </p>
      </div>
      <div role="radiogroup" aria-label={t("Xếp hạng lại kết quả tìm")} className="rb-card overflow-hidden rounded-2xl border border-line bg-surface">
        {rows.map((r, i) => {
          const active = r.id === current;
          const busy = pending === (r.id ?? "off");
          return (
            <button
              key={r.id ?? "off"}
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => void select(r.id)}
              disabled={pending !== null || (!!r.disabled && !active)}
              title={r.disabled ?? undefined}
              className={`flex w-full cursor-pointer items-center gap-3 px-4 py-2.5 text-left transition disabled:cursor-default sm:px-5 ${
                i > 0 ? "border-t border-line" : ""
              } ${active ? "bg-accent-soft/55" : "hover:bg-subtle/50"}`}
            >
              <span
                aria-hidden
                className={`flex size-4 shrink-0 items-center justify-center rounded-full border-[1.5px] transition ${
                  active ? "border-accent bg-accent" : "border-line-strong"
                }`}
              >
                {busy ? (
                  <Loader2 className="size-2.5 animate-spin text-accent-fg" />
                ) : (
                  active && <span className="size-1.5 rounded-full bg-accent-fg" />
                )}
              </span>
              {r.id ? (
                <ProviderLogo id={r.provider} label={r.label} size="sm" decorative />
              ) : (
                <span aria-hidden className="flex size-6 shrink-0 items-center justify-center">
                  <CirclePause className="size-4 text-fg-3" />
                </span>
              )}
              <span className="min-w-0 flex-1">
                <span className={`block truncate text-[13px] text-fg ${active ? "font-semibold" : "font-medium"}`}>{r.label}</span>
                <span className={`block text-[11px] ${r.disabled ? "text-warn" : "text-fg-3"}`}>{r.disabled ?? r.meta}</span>
              </span>
            </button>
          );
        })}
      </div>
      <NotInstalled items={data.rerank_choices.filter((c) => !c.available && c.addon && c.id !== current)} />
      {available.length === 0 && (
        <p className="mt-2 px-1 text-xs text-fg-3">{t("Thêm key Voyage AI, Cohere hoặc Jina AI bên dưới để bật.")}</p>
      )}
    </section>
  );
}

function rerankMeta(price: number | null, note: string): string {
  const each = price ? (price * RERANK_TOKENS_PER_QUESTION) / 1e6 : 0;
  const cost = each ? ` · ${t("~{cost} mỗi câu hỏi", { cost: `$${each < 0.01 ? each.toFixed(4) : each.toFixed(3)}` })}` : "";
  return `${priceText(price)}${cost}${note ? ` · ${note}` : ""}`;
}

// ------------------------------------------------------------------ hãng

function ProviderGroup({ title, hint, providers }: { title: string; hint: string; providers: EmbeddingProviderSettings[] }) {
  if (!providers.length) return null;
  return (
    <section>
      <div className="mb-2.5 px-1">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-3">{title}</h3>
        <p className="mt-0.5 text-[12px] text-fg-3">{hint}</p>
      </div>
      <div className="space-y-2.5">
        {providers.map((p) => (
          <ProviderCard key={p.id} p={p} />
        ))}
      </div>
    </section>
  );
}

function ProviderCard({ p }: { p: EmbeddingProviderSettings }) {
  const [open, setOpen] = useState(false);
  const status = p.shared && p.has_key && !p.enabled
    ? { icon: CirclePause, text: t("Đang tắt"), cls: "text-fg-3" }
    : p.from_system && p.has_key
      ? { icon: Lock, text: t("Đặt từ Windows"), cls: "text-fg-2" }
      : p.has_key
        ? { icon: CircleCheck, text: t("Đã có key"), cls: "text-ok" }
        : { icon: CircleDashed, text: t("Chưa có key"), cls: "text-fg-3" };
  const StatusIcon = status.icon;
  const prices = p.models.map((m) => m.price_per_m).filter((v): v is number => v != null);
  const cheapest = prices.length ? Math.min(...prices) : null;
  const summary = `${t("{n} model", { n: p.models.length })}${
    cheapest == null
      ? ""
      : cheapest === 0
        ? ` · ${t("có model miễn phí")}`
        : ` · ${t("từ {price} / 1 triệu token", { price: formatPrice(cheapest) })}`
  }`;

  return (
    <div className={`rb-card overflow-hidden rounded-2xl border bg-surface transition ${open ? "border-line-strong" : "border-line"}`}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className={`flex w-full cursor-pointer items-center gap-3 px-4 py-3.5 text-left transition hover:bg-subtle/40 sm:px-5 ${
          p.shared && p.has_key && !p.enabled ? "opacity-60" : ""
        }`}
      >
        <ProviderLogo id={p.id} label={p.label} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[14.5px] font-medium text-fg">{p.label}</span>
          <span className="mt-0.5 block truncate text-xs text-fg-3">{summary}</span>
        </span>
        <span className={`hidden shrink-0 items-center gap-1.5 text-xs font-medium sm:inline-flex ${status.cls}`}>
          <StatusIcon className="size-3.5" aria-hidden /> {status.text}
          {p.key_hint && <span className="font-mono text-[11px] font-normal text-fg-3">{p.key_hint}</span>}
        </span>
        <ChevronDown className={`size-4 shrink-0 text-fg-3 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {open && (
        <div className="space-y-5 border-t border-line px-4 pb-5 pt-4 sm:px-5">
          {p.note && (
            <p className="flex items-start gap-2 rounded-xl border border-warn-line bg-warn-soft px-3 py-2 text-xs leading-relaxed text-warn">
              <TriangleAlert className="mt-px size-3.5 shrink-0" /> {p.note}
            </p>
          )}
          {p.shared ? <SharedKeyInfo p={p} /> : <KeySection p={p} />}
          <ModelList p={p} />
        </div>
      )}
    </div>
  );
}

/** Hãng dùng chung key với phần trò chuyện: chỉ báo trạng thái và dẫn sang tab AI & API key. */
function SharedKeyInfo({ p }: { p: EmbeddingProviderSettings }) {
  const [, setParams] = useSearchParams();
  const location = useLocation();
  const text = !p.has_key
    ? t("Chưa có key của {name}. Nhập ở tab AI & API key là dùng được cho cả trò chuyện lẫn đọc hiểu.", { name: p.label })
    : !p.enabled
      ? t("{name} đang được tắt tạm ở tab AI & API key nên chưa dùng để đọc hiểu được. Bật lại ở đó là dùng được.", {
          name: p.label,
        })
      : t("Đang dùng key {hint} của {name} ở tab AI & API key.", { hint: p.key_hint ?? "", name: p.label });
  return (
    <div className="flex flex-col gap-2.5 rounded-xl border border-line bg-subtle/50 px-3.5 py-3 sm:flex-row sm:items-center">
      <p className="min-w-0 flex-1 text-xs leading-relaxed text-fg-2">{text}</p>
      <Button
        size="sm"
        className="shrink-0"
        onClick={() => setParams({}, { replace: true, state: location.state })}
      >
        {t("Mở AI & API key")} <ArrowRight className="size-3.5" />
      </Button>
    </div>
  );
}

function KeySection({ p }: { p: EmbeddingProviderSettings }) {
  const qc = useQueryClient();
  const [value, setValue] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState<"save" | "delete" | null>(null);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  const apply = (next: EmbeddingProviderSettings | null) => {
    if (next) {
      qc.setQueryData<EmbeddingSettings>(EMBEDDING_SETTINGS_KEY, (cur) =>
        cur ? { ...cur, providers: cur.providers.map((x) => (x.id === next.id ? next : x)) } : cur,
      );
    }
    refreshEmbedding(qc);
  };

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!value.trim()) return;
    setBusy("save");
    setResult(null);
    try {
      const r = await api.setEmbeddingKey(p.id, value.trim());
      setResult({ ok: r.ok, text: r.message });
      if (r.ok) {
        setValue("");
        apply(r.provider);
      }
    } catch (err) {
      setResult({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(null);
    }
  };

  const remove = async () => {
    const ok = await askConfirm({
      title: t("Xoá key của {name}?", { name: p.label }),
      message: t("Sổ tay đang dùng {name} sẽ tạm dùng bộ mặc định cho tới khi bạn nhập key mới. Phần đã đọc vẫn được giữ.", {
        name: p.label,
      }),
      confirmLabel: t("Xoá key"),
      danger: true,
    });
    if (!ok) return;
    setBusy("delete");
    try {
      const r = await api.deleteEmbeddingKey(p.id);
      apply(r.provider);
      setResult({ ok: true, text: r.message });
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <label htmlFor={`embed-key-${p.id}`} className="text-xs font-medium text-fg-2">
          {t("API key")}
        </label>
        {p.key_url && (
          <a
            href={p.key_url}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-1 text-xs font-medium text-accent-text hover:underline"
          >
            {t("Lấy key")} <ExternalLink className="size-3" />
          </a>
        )}
      </div>

      {p.from_system ? (
        <p className="rounded-xl border border-line bg-subtle/50 px-3 py-2.5 text-xs leading-relaxed text-fg-2">
          {p.key_hint
            ? t("Key {hint} được đặt sẵn trong cài đặt của Windows trên máy này nên không sửa hay xoá ở đây được.", {
                hint: p.key_hint,
              })
            : t("Key được đặt sẵn trong cài đặt của Windows trên máy này nên không sửa hay xoá ở đây được.")}
        </p>
      ) : (
        <form onSubmit={save} className="flex flex-col gap-2 sm:flex-row">
          <div className="relative min-w-0 flex-1">
            <input
              id={`embed-key-${p.id}`}
              type={show ? "text" : "password"}
              value={value}
              onChange={(e) => setValue(e.target.value)}
              autoComplete="off"
              spellCheck={false}
              placeholder={p.has_key ? t("Đã lưu {hint} · dán key mới để thay", { hint: p.key_hint ?? "" }) : t("Dán API key vào đây")}
              className="h-9 w-full rounded-xl border border-line-strong/80 bg-raised pl-3 pr-9 font-mono text-[12.5px] text-fg outline-none transition placeholder:font-sans placeholder:text-fg-3 focus:border-accent focus:ring-3 focus:ring-accent-soft"
            />
            <button
              type="button"
              onClick={() => setShow((v) => !v)}
              aria-label={show ? t("Ẩn key") : t("Hiện key")}
              title={show ? t("Ẩn key") : t("Hiện key")}
              className="absolute right-1.5 top-1/2 -translate-y-1/2 cursor-pointer rounded-md p-1 text-fg-3 transition hover:bg-subtle hover:text-fg"
            >
              {show ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
            </button>
          </div>
          <div className="flex gap-2">
            <Button type="submit" variant="primary" disabled={!value.trim() || busy !== null} className="flex-1 sm:flex-none">
              {busy === "save" && <Loader2 className="size-4 animate-spin" />}
              {busy === "save" ? t("Đang kiểm tra…") : t("Lưu key")}
            </Button>
            {p.has_key && (
              <Button variant="ghost" onClick={remove} disabled={busy !== null} aria-label={t("Xoá key")} title={t("Xoá key")}>
                {busy === "delete" ? <Loader2 className="size-4 animate-spin" /> : <Trash2 className="size-4" />}
              </Button>
            )}
          </div>
        </form>
      )}

      {result && (
        <p
          role="status"
          className={`mt-2 flex items-start gap-1.5 text-xs leading-relaxed ${result.ok ? "text-ok" : "text-danger"}`}
        >
          {result.ok ? <CircleCheck className="mt-px size-3.5 shrink-0" /> : <TriangleAlert className="mt-px size-3.5 shrink-0" />}
          {result.text}
        </p>
      )}
    </div>
  );
}

function ModelList({ p }: { p: EmbeddingProviderSettings }) {
  return (
    <div>
      <span className="mb-1.5 block text-xs font-medium text-fg-2">{t("Model đọc hiểu")}</span>
      <ul className="overflow-hidden rounded-xl border border-line">
        {p.models.map((m, i) => (
          <li key={m.id} className={`px-3 py-2 ${i > 0 ? "border-t border-line" : ""}`}>
            <span className="block truncate text-[13px] font-medium text-fg">{m.label}</span>
            <span className="block text-[11px] tabular-nums text-fg-3">
              {[priceText(m.price_per_m), m.max_tokens ? t("đọc tối đa {size} token mỗi đoạn", { size: contextText(m.max_tokens) }) : ""]
                .filter(Boolean)
                .join(" · ")}
            </span>
            {m.note && <span className="mt-0.5 block text-[11px] leading-relaxed text-fg-2">{m.note}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

// ------------------------------------------------------------------ dữ liệu đã lưu

function StorageSection() {
  const qc = useQueryClient();
  const storage = useQuery({ queryKey: STORAGE_KEY, queryFn: api.embeddingStorage });
  const [deleting, setDeleting] = useState<string | null>(null);

  const remove = async (item: EmbeddingStorageItem) => {
    const ok = await askConfirm({
      title: t("Xoá dữ liệu đọc hiểu của {name}?", { name: item.label }),
      message:
        item.provider === "local" || item.provider === "onnx"
          ? t("Giải phóng {size} trên máy. Sau này chọn lại bộ này thì AI phải đọc lại các nguồn từ đầu.", {
              size: formatBytes(item.bytes),
            })
          : t("Giải phóng {size} trên máy. Sau này chọn lại bộ này thì AI phải đọc lại các nguồn từ đầu (tốn phí lại).", {
              size: formatBytes(item.bytes),
            }),
      confirmLabel: t("Xoá dữ liệu"),
      danger: true,
    });
    if (!ok) return;
    setDeleting(item.key);
    try {
      qc.setQueryData(STORAGE_KEY, await api.deleteEmbeddingStorage(item.key));
      refreshEmbedding(qc);
      toast(t("Đã xoá dữ liệu đọc hiểu của {name}", { name: item.label }));
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setDeleting(null);
    }
  };

  return (
    <section>
      <div className="mb-2.5 px-1">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-3">{t("Dữ liệu đọc hiểu đã lưu")}</h3>
        <p className="mt-0.5 text-[12px] leading-relaxed text-fg-3">
          {t("Mỗi bộ giữ phần đã đọc để đổi qua lại không phải đọc lại. Bộ không còn sổ tay nào dùng thì xoá được để giải phóng chỗ.")}
        </p>
      </div>
      {storage.isPending ? (
        <Spinner />
      ) : storage.isError ? (
        <InlineError message={storage.error.message} onRetry={() => storage.refetch()} />
      ) : storage.data.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-line bg-subtle/25 px-4 py-6 text-center text-xs text-fg-3">
          <Database className="mx-auto mb-2 size-5 text-fg-3/70" />
          {t("Chưa có dữ liệu. Thêm nguồn vào một sổ tay, AI sẽ tự đọc hiểu.")}
        </div>
      ) : (
        <ul className="rb-card overflow-hidden rounded-2xl border border-line bg-surface">
          {storage.data.map((item, i) => (
            <li key={item.key} className={`flex items-center gap-3 px-4 py-2.5 sm:px-5 ${i > 0 ? "border-t border-line" : ""}`}>
              <ProviderLogo id={item.provider} label={item.label} size="sm" decorative />
              <span className="min-w-0 flex-1">
                <span className="flex items-center gap-1.5">
                  <span className="truncate text-[13px] font-medium text-fg">{item.label}</span>
                  {item.in_use > 0 && (
                    <span className="shrink-0 rounded bg-ok-soft px-1 py-px text-[9.5px] font-semibold uppercase tracking-wide text-ok">
                      {t("Đang dùng")}
                    </span>
                  )}
                </span>
                <span className="block truncate text-[11px] tabular-nums text-fg-3">
                  {t("{n} đoạn", { n: fmtNum(item.chunks) })} · {formatBytes(item.bytes)} · {t("{n} sổ tay", { n: item.notebooks })}
                </span>
              </span>
              {/* Bộ sổ tay đang dùng không có nút xoá (xoá rồi phải đọc lại từ đầu, có thể tốn phí). */}
              {item.in_use === 0 && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => void remove(item)}
                  disabled={deleting !== null}
                  aria-label={t("Xoá dữ liệu đọc hiểu của {name}", { name: item.label })}
                  title={t("Xoá dữ liệu đọc hiểu của bộ này")}
                >
                  {deleting === item.key ? <Loader2 className="size-4 animate-spin" /> : <Trash2 className="size-4" />}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Độ dài đọc tối đa: 32.768 -> "32K", 8.192 -> "8K", 128.000 -> "128K" (làm tròn xuống như cách hãng ghi). */
function contextText(n: number): string {
  return n >= 1000 ? `${Math.floor(n / 1000)}K` : String(n);
}

function formatBytes(n: number): string {
  if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`;
  return `${fmtNum(n / (1024 * 1024), { minimumFractionDigits: 1, maximumFractionDigits: 1 })} MB`;
}
