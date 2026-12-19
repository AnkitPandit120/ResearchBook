import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  ChevronDown,
  CircleCheck,
  CircleDashed,
  CirclePause,
  ExternalLink,
  Eye,
  EyeOff,
  KeyRound,
  List,
  Loader2,
  Lock,
  Pencil,
  Play,
  Plus,
  RotateCcw,
  Sparkles,
  Trash2,
  TriangleAlert,
  Wand2,
  X,
} from "lucide-react";
import { api } from "../../api/client";
import { keys } from "../../api/hooks";
import type {
  AIConfig,
  CustomKind,
  CustomProviderTestResult,
  ModelOption,
  ProviderSettings,
  ReasoningLevel,
  RemoteModelsResponse,
} from "../../api/types";
import { N, fmtNum, t, tr } from "../../i18n";
import { formatPrice, formatTokens, LEVEL_LABEL } from "../../lib/models";
import { ProviderLogo } from "../common/ProviderLogo";
import { ErrorState, Spinner } from "../common/Status";
import { Button, Dialog, askConfirm, toast } from "../common/ui";

export const AI_CONFIG_KEY = ["settings", "ai"] as const;

/** Tab "AI & API key": nhập key trên web, tick các model hiện trong notebook, thêm model tuỳ chỉnh. */
export function AIProvidersPanel() {
  const config = useQuery({ queryKey: AI_CONFIG_KEY, queryFn: api.aiConfig });
  const [adding, setAdding] = useState<CustomKind | null>(null);

  if (config.isPending) return <Spinner />;
  if (config.isError) return <ErrorState message={config.error.message} onRetry={() => config.refetch()} />;

  const { providers, errors } = config.data;
  // Tách hãng chính chủ và cổng bên thứ 3 (Custom Provider) để dễ phân biệt.
  const official = providers.filter((p) => !p.custom_kind && p.has_key);
  const custom = providers.filter((p) => p.custom_kind);
  const others = providers.filter((p) => !p.custom_kind && !p.has_key);

  return (
    <div className="space-y-6">
      <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
        <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
          <KeyRound className="size-5 text-accent-text" /> {t("Nhà cung cấp AI")}
        </h2>
        <p className="mt-1.5 text-sm leading-relaxed text-fg-2">
          {tr(
            "Kết nối ResearchBook với dịch vụ AI bạn đang dùng. Mở một nhà cung cấp bên dưới, bấm <b>Lấy key</b> để tạo API key trên trang của hãng rồi dán vào đây. Chỉ cần một nhà cung cấp là đủ để bắt đầu.",
            { b: (c) => <strong className="font-medium text-fg">{c}</strong> },
          )}
        </p>
        <ul className="mt-3 space-y-1.5 text-[13px] leading-relaxed text-fg-2">
          <li className="flex items-start gap-2">
            <Sparkles className="mt-0.5 size-3.5 shrink-0 text-accent-text" aria-hidden />
            <span>
              {tr("Tick <b>một hoặc nhiều model</b> của mỗi nhà cung cấp để hiện trong ô chọn model của notebook.", {
                b: (c) => <strong className="font-medium text-fg">{c}</strong>,
              })}
            </span>
          </li>
          <li className="flex items-start gap-2">
            <Lock className="mt-0.5 size-3.5 shrink-0 text-fg-3" aria-hidden />
            <span>{t("Key chỉ lưu trên máy tính này; sau khi lưu, ứng dụng chỉ hiện 4 ký tự cuối.")}</span>
          </li>
        </ul>
        {errors.length > 0 && (
          <div className="mt-3 rounded-xl border border-warn-line bg-warn-soft px-3.5 py-2.5 text-xs leading-relaxed text-warn" role="alert">
            <div className="mb-0.5 font-medium">{t("Danh sách model có lỗi:")}</div>
            {errors.map((e) => (
              <div key={e}>• {e}</div>
            ))}
          </div>
        )}
        <div className="mt-4 flex flex-col gap-3 border-t border-line pt-4 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-[12.5px] leading-relaxed text-fg-3">
            {t("Dùng cổng API bên thứ 3 (gọi được GPT, Claude, Gemini… qua một key)? Thêm nhà cung cấp tuỳ chỉnh:")}
          </p>
          <div className="flex shrink-0 flex-wrap gap-2">
            <Button variant="primary" size="sm" onClick={() => setAdding("anthropic")}>
              <Plus className="size-3.5" /> {t("Add {name}", { name: "Anthropic Compatible" })}
            </Button>
            <Button size="sm" onClick={() => setAdding("openai")}>
              <Plus className="size-3.5" /> {t("Add {name}", { name: "OpenAI Compatible" })}
            </Button>
          </div>
        </div>
      </section>

      <ProviderGroup
        title={t("Đang dùng · Chính chủ ({count})", { count: official.length })}
        hint={t("Kết nối thẳng tới hãng AI bằng API key của hãng.")}
        providers={official}
        max={config.data.max_custom}
      />
      <ProviderGroup
        title={t("Đang dùng · Custom Provider ({count})", { count: custom.length })}
        hint={t("Cổng API bên thứ 3 bạn tự thêm (Anthropic / OpenAI Compatible).")}
        providers={custom}
        max={config.data.max_custom}
      />
      <ProviderGroup
        title={official.length || custom.length ? t("Thêm nhà cung cấp khác") : t("Chọn nhà cung cấp để bắt đầu")}
        providers={others}
        max={config.data.max_custom}
      />

      {adding && <CustomProviderDialog kind={adding} onClose={() => setAdding(null)} />}
    </div>
  );
}

function ProviderGroup({
  title,
  hint,
  providers,
  max,
}: {
  title: string;
  hint?: string;
  providers: ProviderSettings[];
  max: number;
}) {
  if (!providers.length) return null;
  return (
    <section>
      <div className="mb-2.5 px-1">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-3">{title}</h3>
        {hint && <p className="mt-0.5 text-[12px] text-fg-3">{hint}</p>}
      </div>
      <div className="space-y-2.5">
        {providers.map((p) => (
          <ProviderCard key={p.id} p={p} maxCustom={max} />
        ))}
      </div>
    </section>
  );
}

/** Cập nhật cache sau khi đổi cấu hình một hãng; bộ chọn model của notebook cũng tải lại. */
function useApplyProvider() {
  const qc = useQueryClient();
  return (p: ProviderSettings | null | undefined) => {
    if (p) {
      qc.setQueryData<AIConfig>(AI_CONFIG_KEY, (cur) => {
        if (!cur) return cur;
        const exists = cur.providers.some((x) => x.id === p.id);
        // Nhà cung cấp tuỳ chỉnh vừa thêm: chèn vào danh sách luôn (không đợi tải lại).
        const providers = exists ? cur.providers.map((x) => (x.id === p.id ? p : x)) : [...cur.providers, p];
        return { ...cur, providers };
      });
    }
    void qc.invalidateQueries({ queryKey: AI_CONFIG_KEY });
    void qc.invalidateQueries({ queryKey: keys.models });
  };
}

function ProviderCard({ p, maxCustom }: { p: ProviderSettings; maxCustom: number }) {
  const [open, setOpen] = useState(false);
  const pickedIds = p.selected_models?.length ? p.selected_models : p.selected_model ? [p.selected_model] : [];
  const picked = p.models.filter((m) => pickedIds.includes(m.id));
  const enabled = p.enabled !== false;
  const status = !enabled && p.has_key
    ? { icon: CirclePause, text: t("Đang tắt"), cls: "text-fg-3" }
    : p.from_system
      ? { icon: Lock, text: t("Đặt từ Windows"), cls: "text-fg-2" }
      : p.available
        ? { icon: CircleCheck, text: t("Đã có key"), cls: "text-ok" }
        : p.has_key && p.needs_endpoint && !p.endpoint
          ? { icon: TriangleAlert, text: t("Thiếu endpoint"), cls: "text-warn" }
          : p.has_key
          ? { icon: TriangleAlert, text: t("Chưa dùng được"), cls: "text-warn" }
          : { icon: CircleDashed, text: t("Chưa có key"), cls: "text-fg-3" };
  const StatusIcon = status.icon;

  return (
    <div className={`rb-card overflow-hidden rounded-2xl border bg-surface transition ${open ? "border-line-strong" : "border-line"}`}>
      <div className="flex items-center">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className={`flex min-w-0 flex-1 cursor-pointer items-center gap-3 py-3.5 pl-4 pr-2 text-left transition hover:bg-subtle/40 sm:pl-5 ${
          p.has_key && !enabled ? "opacity-60" : ""
        }`}
      >
        <ProviderLogo id={p.id} label={p.label} kind={p.custom_kind} />
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-1.5">
            <span className="truncate text-[14.5px] font-medium text-fg">{p.label}</span>
            {p.custom_kind && <Tag>{p.custom_kind === "anthropic" ? "Anthropic API" : "OpenAI API"}</Tag>}
          </span>
          <span className="mt-0.5 block truncate text-xs text-fg-3">
            {p.has_key && picked.length
              ? picked.length > 2
                ? t("Trong notebook: {names} và {n} model khác", {
                    names: picked.slice(0, 2).map((m) => m.label).join(", "),
                    n: picked.length - 2,
                  })
                : t("Trong notebook: {names}", { names: picked.map((m) => m.label).join(", ") })
              : p.custom_kind
                ? t("Chưa có model - mở ra để nhập model")
                : t("{n} model sẵn có", { n: p.models.length })}
          </span>
        </span>
        <span className={`hidden shrink-0 items-center gap-1.5 text-xs font-medium sm:inline-flex ${status.cls}`}>
          <StatusIcon className="size-3.5" aria-hidden /> {status.text}
          {p.key_hint && <span className="font-mono text-[11px] font-normal text-fg-3">{p.key_hint}</span>}
        </span>
        <ChevronDown className={`size-4 shrink-0 text-fg-3 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {/* Công tắc bật/tắt tạm (giữ key): chỉ có khi đã có key. Nằm ngoài nút mở thẻ. */}
      {p.has_key && <EnableSwitch p={p} />}
      </div>

      {open && (
        <div className="space-y-5 border-t border-line px-4 pb-5 pt-4 sm:px-5">
          {p.note && (
            <p className="flex items-start gap-2 rounded-xl border border-warn-line bg-warn-soft px-3 py-2 text-xs text-warn">
              <TriangleAlert className="mt-px size-3.5 shrink-0" /> {p.note}
            </p>
          )}
          {p.has_key && !enabled && (
            <p className="flex items-start gap-2 rounded-xl border border-line bg-subtle/60 px-3 py-2 text-xs text-fg-2">
              <CirclePause className="mt-px size-3.5 shrink-0 text-fg-3" />
              <span>
                {tr(
                  "{name} đang <b>tắt tạm</b>: key vẫn được giữ, nhưng model của hãng không hiện trong notebook và không được gọi. Gạt công tắc ở trên để bật lại.",
                  { name: p.label, b: (c) => <b className="font-medium text-fg">{c}</b> },
                )}
              </span>
            </p>
          )}
          {p.custom_kind ? <CustomProviderInfo p={p} /> : <KeySection p={p} />}
          {p.needs_endpoint && <EndpointSection p={p} />}
          {p.models.length > 0 && <ModelSection p={p} />}
          {p.custom_kind && <ImportModelsSection p={p} maxCustom={maxCustom} />}
          <CustomModelSection p={p} maxCustom={maxCustom} />
          {!!p.hidden_models && <RestoreHidden p={p} />}
        </div>
      )}
    </div>
  );
}

/** Công tắc bật/tắt tạm một nhà cung cấp đã có key (key vẫn được giữ nguyên). */
function EnableSwitch({ p }: { p: ProviderSettings }) {
  const apply = useApplyProvider();
  const [busy, setBusy] = useState(false);
  const enabled = p.enabled !== false;
  const toggle = async () => {
    setBusy(true);
    try {
      apply(await api.setProviderEnabled(p.id, !enabled));
      toast(enabled ? t("Đã tắt tạm {name} (key vẫn được giữ)", { name: p.label }) : t("Đã bật lại {name}", { name: p.label }));
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };
  const label = enabled ? t("Tắt tạm {name} (giữ key)", { name: p.label }) : t("Bật lại {name}", { name: p.label });
  return (
    <div className="flex shrink-0 items-center self-stretch border-l border-line pl-3 pr-4 sm:pr-5">
      <button
        type="button"
        role="switch"
        aria-checked={enabled}
        aria-label={label}
        title={label}
        disabled={busy}
        onClick={() => void toggle()}
        className={`relative inline-flex h-5 w-9 shrink-0 cursor-pointer items-center rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-wait disabled:opacity-60 ${
          enabled ? "bg-ok" : "bg-muted"
        }`}
      >
        <span
          aria-hidden
          className={`inline-block size-4 rounded-full bg-raised shadow-[0_1px_2px_rgba(25,24,21,0.25)] transition-transform duration-150 ${
            enabled ? "translate-x-[18px]" : "translate-x-0.5"
          }`}
        />
      </button>
    </div>
  );
}

// ------------------------------------------------------------------ key

function KeySection({ p }: { p: ProviderSettings }) {
  const apply = useApplyProvider();
  const [value, setValue] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState<"save" | "delete" | null>(null);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!value.trim()) return;
    setBusy("save");
    setResult(null);
    try {
      const r = await api.setKey(p.id, value.trim());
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
      message: t("Model của {name} sẽ không dùng được nữa cho tới khi bạn nhập key mới.", { name: p.label }),
      confirmLabel: t("Xoá key"),
      danger: true,
    });
    if (!ok) return;
    setBusy("delete");
    try {
      const r = await api.deleteKey(p.id);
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
        <label htmlFor={`key-${p.id}`} className="text-xs font-medium text-fg-2">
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
          {t("Key{hint} được đặt sẵn trong cài đặt của Windows trên máy này nên không sửa hay xoá ở đây được.", {
            hint: p.key_hint ? ` ${p.key_hint}` : "",
          })}
        </p>
      ) : (
        <form onSubmit={save} className="flex flex-col gap-2 sm:flex-row">
          <div className="relative min-w-0 flex-1">
            <input
              id={`key-${p.id}`}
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
              {busy === "save" ? <Loader2 className="size-4 animate-spin" /> : <Check className="size-4" />}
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

// ------------------------------------------------------------------ endpoint riêng (Microsoft Foundry)

function EndpointSection({ p }: { p: ProviderSettings }) {
  const apply = useApplyProvider();
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState<"save" | "delete" | null>(null);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  const send = async (endpoint: string, kind: "save" | "delete") => {
    setBusy(kind);
    setResult(null);
    try {
      const r = await api.setEndpoint(p.id, endpoint);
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

  const save = (e: FormEvent) => {
    e.preventDefault();
    if (value.trim()) void send(value.trim(), "save");
  };

  return (
    <div>
      <label htmlFor={`endpoint-${p.id}`} className="mb-1.5 block text-xs font-medium text-fg-2">
        Endpoint
      </label>
      {p.endpoint_from_system ? (
        <p className="rounded-xl border border-line bg-subtle/50 px-3 py-2.5 text-xs leading-relaxed text-fg-2">
          {tr("Endpoint {endpoint} được đặt sẵn trong cài đặt của Windows trên máy này nên không sửa ở đây được.", {
            endpoint: <span className="font-mono">{p.endpoint}</span>,
          })}
        </p>
      ) : (
        <form onSubmit={save} className="flex flex-col gap-2 sm:flex-row">
          <input
            id={`endpoint-${p.id}`}
            type="url"
            inputMode="url"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            autoComplete="off"
            spellCheck={false}
            placeholder={
              p.endpoint
                ? t("{endpoint} · dán endpoint mới để thay", { endpoint: p.endpoint })
                : t("https://ten-resource.services.ai.azure.com")
            }
            className="h-9 min-w-0 flex-1 rounded-xl border border-line-strong/80 bg-raised px-3 font-mono text-[12.5px] text-fg outline-none transition placeholder:font-sans placeholder:text-fg-3 focus:border-accent focus:ring-3 focus:ring-accent-soft"
          />
          <div className="flex gap-2">
            <Button type="submit" variant="primary" disabled={!value.trim() || busy !== null} className="flex-1 sm:flex-none">
              {busy === "save" && <Loader2 className="size-4 animate-spin" />}
              {t("Lưu endpoint")}
            </Button>
            {p.endpoint && (
              <Button
                variant="ghost"
                onClick={() => void send("", "delete")}
                disabled={busy !== null}
                aria-label={t("Xoá endpoint")}
                title={t("Xoá endpoint")}
              >
                {busy === "delete" ? <Loader2 className="size-4 animate-spin" /> : <Trash2 className="size-4" />}
              </Button>
            )}
          </div>
        </form>
      )}
      <p className="mt-1.5 text-[11.5px] leading-relaxed text-fg-3">
        {tr(
          "Lấy ở Microsoft Foundry → resource của bạn → <b>Keys and Endpoint</b> (dạng https://ten-resource.services.ai.azure.com). Dán cả đường dẫn có /mai/v1 cũng được.",
          { b: (c) => <span className="font-medium text-fg-2">{c}</span> },
        )}
      </p>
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

// ------------------------------------------------------------------ model hiện trong notebook (tick nhiều)

function ModelSection({ p }: { p: ProviderSettings }) {
  const apply = useApplyProvider();
  const [pending, setPending] = useState<string | null>(null);
  const [test, setTest] = useState<{ running: boolean; ok?: boolean; text?: string }>({ running: false });
  const pickedIds = p.selected_models?.length ? p.selected_models : p.selected_model ? [p.selected_model] : [];

  const toggle = async (m: ModelOption) => {
    const on = pickedIds.includes(m.id);
    if (on && pickedIds.length === 1) {
      toast(t("Cần giữ ít nhất một model. Tick model khác trước rồi bỏ model này."), "error");
      return;
    }
    setPending(m.id);
    try {
      apply(await api.pickModel(p.id, m.id, !on));
      setTest({ running: false });
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setPending(null);
    }
  };

  const runTest = async () => {
    setTest({ running: true });
    try {
      const r = await api.testModel(p.id, p.selected_model);
      const secs = fmtNum(r.elapsed_ms / 1000, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
      setTest({ running: false, ok: r.ok, text: r.ok ? t("{message} ({secs} giây)", { message: r.message, secs }) : r.message });
    } catch (err) {
      setTest({ running: false, ok: false, text: (err as Error).message });
    }
  };

  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-fg-2">
          {tr("Model hiện trong notebook <hint>· tick được nhiều model</hint>", {
            hint: (c) => <span className="font-normal text-fg-3">{c}</span>,
          })}
        </span>
        {p.available && (
          <button
            type="button"
            onClick={runTest}
            disabled={test.running}
            title={t("Gửi một câu rất ngắn tới model đầu tiên đã tick để chắc chắn key và model chạy được (tốn vài chục token)")}
            className="inline-flex cursor-pointer items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium text-accent-text transition hover:bg-accent-soft disabled:opacity-60"
          >
            {test.running ? <Loader2 className="size-3 animate-spin" /> : <Play className="size-3" />} {t("Chạy thử")}
          </button>
        )}
      </div>

      <div role="group" aria-label={t("Model của {name} hiện trong notebook", { name: p.label })} className="overflow-hidden rounded-xl border border-line">
        {p.models.map((m, i) => {
          const active = pickedIds.includes(m.id);
          return (
            <div
              key={m.id}
              className={`flex items-center gap-1 transition ${i > 0 ? "border-t border-line" : ""} ${
                active ? "bg-accent-soft/55" : "hover:bg-subtle/50"
              }`}
            >
              <button
                type="button"
                role="checkbox"
                aria-checked={active}
                onClick={() => void toggle(m)}
                disabled={pending !== null}
                className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 px-3 py-2 text-left disabled:cursor-wait"
              >
                <span
                  aria-hidden
                  className={`flex size-4 shrink-0 items-center justify-center rounded-[5px] border-[1.5px] transition ${
                    active ? "border-accent bg-accent" : "border-line-strong"
                  }`}
                >
                  {pending === m.id ? (
                    <Loader2 className="size-2.5 animate-spin text-accent-fg" />
                  ) : (
                    active && <Check className="size-3 text-accent-fg" strokeWidth={3} />
                  )}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-1.5">
                    <span className={`truncate text-[13px] text-fg ${active ? "font-semibold" : "font-medium"}`}>{m.label}</span>
                    {m.custom && <Tag>{t("Tuỳ chỉnh")}</Tag>}
                    {m.unchecked && (
                      <span title={t("Thêm khi chưa có key nên chưa kiểm tra tên với hãng. Có key rồi hãy bấm Chạy thử.")}>
                        <Tag>{t("Chưa kiểm tra")}</Tag>
                      </span>
                    )}
                    {m.cheap && !m.custom && <Tag>{t("Rẻ")}</Tag>}
                  </span>
                  <span className="block truncate text-[11px] tabular-nums text-fg-3" title={m.price_note ?? undefined}>
                    {modelMeta(m)}
                  </span>
                </span>
              </button>
              <DeleteModel p={p} m={m} />
            </div>
          );
        })}
      </div>

      {test.text && (
        <p role="status" className={`mt-2 flex items-start gap-1.5 text-xs ${test.ok ? "text-ok" : "text-danger"}`}>
          {test.ok ? <CircleCheck className="mt-px size-3.5 shrink-0" /> : <TriangleAlert className="mt-px size-3.5 shrink-0" />}
          {test.text}
        </p>
      )}
      {!p.has_key && (
        <p className="mt-2 text-xs text-fg-3">
          {t("Thêm key ở trên để dùng các model này. Model tuỳ chỉnh thêm trước khi có key sẽ được kiểm tra khi bạn bấm Chạy thử.")}
        </p>
      )}
    </div>
  );
}

function Tag({ children }: { children: string }) {
  return (
    <span className="shrink-0 rounded bg-muted/80 px-1 py-px text-[9.5px] font-semibold uppercase tracking-wide text-fg-3">
      {children}
    </span>
  );
}

function modelMeta(m: ModelOption): string {
  const levels = m.reasoning_levels.length
    ? `${t(LEVEL_LABEL[m.reasoning_levels[0]])} → ${t(LEVEL_LABEL[m.reasoning_levels[m.reasoning_levels.length - 1]])}`
    : t("Không suy luận");
  return [
    m.price
      ? m.price.input === 0 && m.price.output === 0
        ? t("Miễn phí")
        : t("{input} / {output} mỗi 1M", { input: formatPrice(m.price.input), output: formatPrice(m.price.output) })
      : "",
    m.context_window ? t("{size} token", { size: formatTokens(m.context_window) }) : "",
    levels,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** Nút thùng rác cạnh mỗi model: model tuỳ chỉnh bị xoá hẳn; model có sẵn được ẩn (khôi phục được). */
function DeleteModel({ p, m }: { p: ProviderSettings; m: ModelOption }) {
  const apply = useApplyProvider();
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      disabled={busy}
      onClick={async () => {
        const ok = await askConfirm({
          title: t("Xoá model này?"),
          message: m.custom
            ? t("\"{model}\" sẽ bị xoá khỏi danh sách của {provider}.", { model: m.label, provider: p.label })
            : t("\"{model}\" sẽ bị ẩn khỏi danh sách của {provider}. Bạn có thể khôi phục lại bất cứ lúc nào.", {
                model: m.label,
                provider: p.label,
              }),
          confirmLabel: t("Xoá model"),
          danger: true,
        });
        if (!ok) return;
        setBusy(true);
        try {
          apply(await api.deleteModel(p.id, m.id));
        } catch (err) {
          toast((err as Error).message, "error");
        } finally {
          setBusy(false);
        }
      }}
      aria-label={t("Xoá model {name}", { name: m.label })}
      title={t("Xoá model")}
      className="mr-2 shrink-0 cursor-pointer rounded-md p-1.5 text-fg-3 opacity-60 transition hover:bg-danger-soft hover:text-danger hover:opacity-100 focus-visible:opacity-100"
    >
      {busy ? <Loader2 className="size-3.5 animate-spin" /> : <Trash2 className="size-3.5" />}
    </button>
  );
}

function RestoreHidden({ p }: { p: ProviderSettings }) {
  const apply = useApplyProvider();
  const [busy, setBusy] = useState(false);
  return (
    <div className="flex items-center justify-between gap-2 rounded-lg bg-subtle/50 px-3 py-2 text-xs text-fg-3">
      <span>{t("Đã xoá {n} model có sẵn của {name}.", { n: p.hidden_models, name: p.label })}</span>
      <button
        type="button"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          try {
            apply(await api.restoreModels(p.id));
          } catch (err) {
            toast((err as Error).message, "error");
          } finally {
            setBusy(false);
          }
        }}
        className="inline-flex shrink-0 cursor-pointer items-center gap-1 font-medium text-accent-text hover:underline disabled:opacity-60"
      >
        {busy ? <Loader2 className="size-3 animate-spin" /> : <RotateCcw className="size-3" />} {t("Khôi phục")}
      </button>
    </div>
  );
}

// ------------------------------------------------------------------ nhà cung cấp tuỳ chỉnh (cổng API bên thứ 3)

const KIND_INFO: Record<CustomKind, { title: string; hint: string; urlExample: string; modelExample: string }> = {
  anthropic: {
    title: "Anthropic Compatible",
    hint: N("Cổng dùng chuẩn API của Claude (Anthropic)."),
    urlExample: "https://api.example.com/anthropic",
    modelExample: "claude-sonnet-5-5",
  },
  openai: {
    title: "OpenAI Compatible",
    hint: N("Cổng dùng chuẩn API của OpenAI. Phần lớn cổng bên thứ 3 dùng chuẩn này."),
    urlExample: "https://api.example.com/v1",
    modelExample: "gpt-4o-mini",
  },
};

/** Hộp thoại thêm / sửa nhà cung cấp tuỳ chỉnh: Tên, Base URL, API key + nút Kiểm tra kết nối. */
function CustomProviderDialog({
  kind,
  existing,
  onClose,
}: {
  kind: CustomKind;
  existing?: ProviderSettings;
  onClose: () => void;
}) {
  const apply = useApplyProvider();
  const info = KIND_INFO[kind];
  const [label, setLabel] = useState(existing?.label ?? "");
  const [baseUrl, setBaseUrl] = useState(existing?.base_url ?? "");
  const [apiKey, setApiKey] = useState("");
  const [testModel, setTestModel] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [busy, setBusy] = useState<"test" | "save" | null>(null);
  const [result, setResult] = useState<CustomProviderTestResult | null>(null);

  const input = { kind, label: label.trim(), base_url: baseUrl.trim(), api_key: apiKey.trim(), test_model: testModel.trim() || null };
  const canTest = !!input.base_url && (!!input.api_key || !!existing);
  const canSave = !!input.label && canTest;
  // Đổi thông tin kết nối thì kết quả kiểm tra cũ không còn đúng.
  const reset = () => setResult(null);

  const runTest = async () => {
    setBusy("test");
    try {
      const r = await api.testCustomProvider({ ...input, provider_id: existing?.id });
      setResult(r);
      if (r.ok && r.tested_model && !testModel) setTestModel(r.tested_model);
    } catch (err) {
      setResult({ ok: false, message: (err as Error).message, models: [], tested_model: null });
    } finally {
      setBusy(null);
    }
  };

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!canSave) return;
    setBusy("save");
    try {
      const p = existing
        ? await api.updateCustomProvider(existing.id, input)
        : await api.createCustomProvider(input);
      apply(p);
      toast(
        existing
          ? t("Đã cập nhật \"{name}\"", { name: p.label })
          : t("Đã thêm \"{name}\". Mở thẻ để nhập thêm model.", { name: p.label }),
      );
      onClose();
    } catch (err) {
      setResult({ ok: false, message: (err as Error).message, models: [], tested_model: null });
    } finally {
      setBusy(null);
    }
  };

  const field = "h-9 w-full rounded-lg border border-line-strong/80 bg-raised px-3 text-[13px] text-fg outline-none transition placeholder:text-fg-3 focus:border-accent focus:ring-3 focus:ring-accent-soft";

  return (
    <Dialog
      open
      onClose={onClose}
      title={existing ? t("Sửa {name}", { name: existing.label }) : t("Thêm {name}", { name: info.title })}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={busy !== null}>
            {t("Huỷ")}
          </Button>
          <Button onClick={runTest} disabled={!canTest || busy !== null}>
            {busy === "test" ? <Loader2 className="size-4 animate-spin" /> : <Play className="size-4" />} {t("Kiểm tra kết nối")}
          </Button>
          <Button variant="primary" type="submit" form="custom-provider-form" disabled={!canSave || busy !== null}>
            {busy === "save" ? <Loader2 className="size-4 animate-spin" /> : <Check className="size-4" />}
            {existing ? t("Lưu") : t("Thêm")}
          </Button>
        </>
      }
    >
      <form id="custom-provider-form" onSubmit={save} className="space-y-3.5">
        <p className="text-[12.5px] leading-relaxed text-fg-2">{t(info.hint)}</p>
        <Field label={t("Tên hiển thị")} htmlFor="cp-label">
          <input id="cp-label" value={label} onChange={(e) => setLabel(e.target.value)} maxLength={60}
            placeholder={t("Ví dụ: Cổng API công ty")} className={field} autoFocus={!existing} />
        </Field>
        <Field label="Base URL" htmlFor="cp-url">
          <input id="cp-url" value={baseUrl} onChange={(e) => { setBaseUrl(e.target.value); reset(); }}
            placeholder={info.urlExample} spellCheck={false} autoComplete="off" className={`${field} font-mono text-[12.5px]`} />
        </Field>
        <Field label={existing ? t("API key (để trống = giữ key cũ)") : t("API key")} htmlFor="cp-key">
          <div className="relative">
            <input id="cp-key" type={showKey ? "text" : "password"} value={apiKey}
              onChange={(e) => { setApiKey(e.target.value); reset(); }}
              placeholder={existing?.key_hint ? t("Đã lưu {hint}", { hint: existing.key_hint }) : t("Dán API key của cổng")}
              autoComplete="off" spellCheck={false} className={`${field} pr-9 font-mono text-[12.5px]`} />
            <button type="button" onClick={() => setShowKey((v) => !v)} aria-label={showKey ? t("Ẩn key") : t("Hiện key")}
              className="absolute right-1.5 top-1/2 -translate-y-1/2 cursor-pointer rounded-md p-1 text-fg-3 hover:bg-subtle hover:text-fg">
              {showKey ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
            </button>
          </div>
        </Field>
        <Field label={t("Model để thử (tuỳ chọn)")} htmlFor="cp-model">
          <input id="cp-model" value={testModel} onChange={(e) => { setTestModel(e.target.value); reset(); }}
            placeholder={t("Để trống = tự lấy model đầu tiên của cổng, vd. {example}", { example: info.modelExample })}
            spellCheck={false} autoComplete="off" className={`${field} font-mono text-[12.5px]`} />
        </Field>

        {result && (
          <div role="status" className={`rounded-xl border px-3.5 py-2.5 text-[12.5px] leading-relaxed ${
            result.ok ? "border-ok/30 bg-ok-soft text-ok" : "border-danger-line bg-danger-soft text-danger"}`}>
            <div className="flex items-start gap-2">
              {result.ok ? <CircleCheck className="mt-px size-4 shrink-0" /> : <TriangleAlert className="mt-px size-4 shrink-0" />}
              <span>{result.message}</span>
            </div>
            {result.models.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1">
                {result.models.slice(0, 24).map((m) => (
                  <button key={m} type="button" onClick={() => { setTestModel(m); setResult(null); }}
                    className="cursor-pointer rounded-md border border-line bg-raised px-1.5 py-0.5 font-mono text-[11px] text-fg-2 hover:border-accent hover:text-fg">
                    {m}
                  </button>
                ))}
                {result.models.length > 24 && <span className="px-1 text-[11px] text-fg-3">+{result.models.length - 24}</span>}
              </div>
            )}
          </div>
        )}
        <p className="text-[11.5px] leading-relaxed text-fg-3">
          {t("ResearchBook kiểm tra kết nối trước khi lưu. Nhà cung cấp tuỳ chỉnh không có mức suy luận. Key chỉ lưu trên máy này.")}
        </p>
      </form>
    </Dialog>
  );
}

/** Thông tin kết nối của nhà cung cấp tuỳ chỉnh + nút Sửa / Xoá. */
function CustomProviderInfo({ p }: { p: ProviderSettings }) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);

  const remove = async () => {
    const ok = await askConfirm({
      title: t("Xoá \"{name}\"?", { name: p.label }),
      message: t("Nhà cung cấp này cùng các model và API key đã lưu sẽ bị xoá khỏi ResearchBook."),
      confirmLabel: t("Xoá nhà cung cấp"),
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    try {
      await api.deleteCustomProvider(p.id);
      void qc.invalidateQueries({ queryKey: AI_CONFIG_KEY });
      void qc.invalidateQueries({ queryKey: keys.models });
      toast(t("Đã xoá \"{name}\"", { name: p.label }));
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl border border-line bg-subtle/35 px-3.5 py-3">
      <dl className="grid gap-x-3 gap-y-1 text-[12.5px] sm:grid-cols-[6.5rem_1fr]">
        <dt className="text-fg-3">{t("Loại API")}</dt>
        <dd className="text-fg">{p.custom_kind === "anthropic" ? "Anthropic Compatible" : "OpenAI Compatible"}</dd>
        <dt className="text-fg-3">Base URL</dt>
        <dd className="truncate font-mono text-[12px] text-fg" title={p.base_url ?? ""}>{p.base_url}</dd>
        <dt className="text-fg-3">{t("API key")}</dt>
        <dd className="font-mono text-[12px] text-fg">{p.key_hint ?? t("chưa có")}</dd>
      </dl>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button size="sm" onClick={() => setEditing(true)}>
          <Pencil className="size-3.5" /> {t("Sửa kết nối")}
        </Button>
        <Button size="sm" variant="ghost" onClick={remove} disabled={busy} className="text-danger hover:bg-danger-soft hover:text-danger">
          {busy ? <Loader2 className="size-3.5 animate-spin" /> : <Trash2 className="size-3.5" />} {t("Xoá nhà cung cấp")}
        </Button>
      </div>
      {editing && <CustomProviderDialog kind={p.custom_kind!} existing={p} onClose={() => setEditing(false)} />}
    </div>
  );
}

/** Nhập model từ danh sách của cổng: chọn từng model, hoặc để ResearchBook tự chọn tối đa 10. */
function ImportModelsSection({ p, maxCustom }: { p: ProviderSettings; maxCustom: number }) {
  const apply = useApplyProvider();
  const [list, setList] = useState<{ loading: boolean; models?: string[]; error?: string }>({ loading: false });
  const [picked, setPicked] = useState<string[]>([]);
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const have = new Set(p.models.map((m) => m.model));
  const room = Math.max(0, maxCustom - p.models.length);

  const load = async () => {
    setList({ loading: true });
    try {
      const r = await api.listRemoteModels(p.id);
      setList(r.ok ? { loading: false, models: r.models.map((m) => m.model) } : { loading: false, error: r.error ?? "" });
    } catch (err) {
      setList({ loading: false, error: (err as Error).message });
    }
  };

  const runImport = async (models: string[]) => {
    setBusy(true);
    try {
      const r = await api.importModels(p.id, models);
      apply(r.provider);
      setPicked([]);
      toast(
        r.added.length ? t("Đã nhập {n} model", { n: r.added.length }) : t("Không có model mới nào được nhập"),
        r.added.length ? "ok" : "error",
      );
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  const q = filter.trim().toLowerCase();
  const shown = (list.models ?? []).filter((m) => !q || m.toLowerCase().includes(q));

  return (
    <div>
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-medium text-fg-2">
          {t("Nhập model từ cổng ({used}/{max})", { used: p.models.length, max: maxCustom })}
        </span>
        <div className="flex gap-2">
          <Button size="sm" onClick={() => void runImport([])} disabled={busy || room === 0}
            title={t("Tự chọn tối đa 10 model chat phổ biến (bỏ qua model nhúng, ảnh, giọng nói)")}>
            {busy ? <Loader2 className="size-3.5 animate-spin" /> : <Wand2 className="size-3.5 text-accent-text" />} {t("Tự nhập")}
          </Button>
          {!list.models && (
            <Button size="sm" variant="ghost" onClick={load} disabled={list.loading}>
              {list.loading ? <Loader2 className="size-3.5 animate-spin" /> : <List className="size-3.5" />} {t("Chọn từ danh sách")}
            </Button>
          )}
        </div>
      </div>
      {list.error && (
        <p className="text-xs text-danger">{t("{error} Bạn vẫn có thể thêm model bằng tên ở dưới.", { error: list.error })}</p>
      )}
      {list.models && (
        <div className="rounded-xl border border-line bg-raised p-2">
          <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder={t("Lọc trong {n} model…", { n: list.models.length })}
            aria-label={t("Lọc danh sách model")}
            className="mb-1.5 h-7 w-full rounded-md border border-line bg-surface px-2 text-xs text-fg outline-none placeholder:text-fg-3 focus:border-accent" />
          <ul className="max-h-48 space-y-px overflow-y-auto">
            {shown.slice(0, 300).map((m) => {
              const added = have.has(m);
              const on = picked.includes(m);
              return (
                <li key={m}>
                  <label className={`flex items-center gap-2 rounded px-1.5 py-1 text-left transition ${added ? "opacity-50" : "cursor-pointer hover:bg-subtle"}`}>
                    <input type="checkbox" className="rb-checkbox" checked={added || on} disabled={added || (!on && picked.length >= room)}
                      onChange={(e) => setPicked((cur) => (e.target.checked ? [...cur, m] : cur.filter((x) => x !== m)))} />
                    <span className="truncate font-mono text-[11.5px] text-fg-2">{m}</span>
                    {added && <span className="ml-auto shrink-0 text-[10px] text-fg-3">{t("Đã có")}</span>}
                  </label>
                </li>
              );
            })}
          </ul>
          <div className="mt-2 flex items-center justify-between gap-2">
            <span className="text-[11px] text-fg-3">{t("Đã chọn {picked}/{max}", { picked: picked.length, max: room })}</span>
            <Button size="sm" variant="primary" disabled={!picked.length || busy} onClick={() => void runImport(picked)}>
              <Plus className="size-3.5" /> {picked.length ? t("Nhập {n} model", { n: picked.length }) : t("Nhập model")}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ model tuỳ chỉnh

const LEVEL_PRESETS: { key: string; label: string; levels: ReasoningLevel[] | null }[] = [
  { key: "auto", label: N("Tự nhận biết"), levels: null },
  { key: "all", label: N("Tức thì → Cao"), levels: ["off", "low", "medium", "high"] },
  { key: "on", label: N("Thấp → Cao (không tắt được)"), levels: ["low", "medium", "high"] },
  { key: "none", label: N("Không suy luận"), levels: [] },
];

function CustomModelSection({ p, maxCustom }: { p: ProviderSettings; maxCustom: number }) {
  const apply = useApplyProvider();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [label, setLabel] = useState("");
  const [preset, setPreset] = useState("auto");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isCustom = !!p.custom_kind;
  const count = p.models.filter((m) => m.custom).length;
  const full = count >= maxCustom;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const levels = isCustom ? [] : (LEVEL_PRESETS.find((x) => x.key === preset)?.levels ?? null);
      apply(await api.addCustomModel(p.id, { model: name.trim(), label: label.trim() || null, reasoning_levels: levels }));
      toast(t("Đã thêm \"{name}\" vào các model hiện trong notebook", { name: name.trim() }));
      setName("");
      setLabel("");
      setPreset("auto");
      setOpen(false);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!open) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-fg-3">
          {isCustom
            ? t("Cổng không liệt kê model bạn cần? Thêm theo đúng tên model, ResearchBook sẽ chạy thử.")
            : count > 0
              ? t("Không thấy model cần dùng? Thêm theo đúng tên model của {name} ({used}/{max}).", {
                  name: p.label,
                  used: count,
                  max: maxCustom,
                })
              : t("Không thấy model cần dùng? Thêm theo đúng tên model của {name}.", { name: p.label })}
        </p>
        <Button
          size="sm"
          onClick={() => setOpen(true)}
          disabled={full || (isCustom && !p.has_key)}
          title={
            full
              ? t("Đã đủ {n} model tuỳ chỉnh", { n: maxCustom })
              : isCustom && !p.has_key
                ? t("Cần nhập API key của cổng trước để chạy thử model")
                : undefined
          }
        >
          <Plus className="size-3.5 text-accent-text" /> {isCustom ? t("Thêm model theo tên") : t("Model tuỳ chỉnh")}
        </Button>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-3 rounded-xl border border-line bg-subtle/35 p-3.5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-fg">{t("Thêm model tuỳ chỉnh")}</span>
        <button type="button" onClick={() => setOpen(false)} aria-label={t("Đóng")} className="cursor-pointer rounded-md p-1 text-fg-3 hover:bg-muted hover:text-fg">
          <X className="size-3.5" />
        </button>
      </div>
      <div className="grid gap-2.5 sm:grid-cols-2">
        <Field label={t("Tên model (đúng như của hãng)")} htmlFor={`cm-${p.id}`}>
          <input
            id={`cm-${p.id}`}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={t(PLACEHOLDER[p.id] ?? N("ten-model"))}
            spellCheck={false}
            autoComplete="off"
            className="h-9 w-full rounded-lg border border-line-strong/80 bg-raised px-3 font-mono text-[12.5px] text-fg outline-none placeholder:text-fg-3 focus:border-accent focus:ring-3 focus:ring-accent-soft"
          />
        </Field>
        <Field label={t("Tên hiển thị (tuỳ chọn)")} htmlFor={`cl-${p.id}`}>
          <input
            id={`cl-${p.id}`}
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            maxLength={120}
            placeholder={t("Để trống = lấy tên của hãng")}
            className="h-9 w-full rounded-lg border border-line-strong/80 bg-raised px-3 text-[13px] text-fg outline-none placeholder:text-fg-3 focus:border-accent focus:ring-3 focus:ring-accent-soft"
          />
        </Field>
      </div>
      {!isCustom && p.available && <RemotePicker provider={p} onPick={(name) => setName(name)} />}
      {!isCustom && (
        <Field label={t("Mức suy luận")} htmlFor={`cr-${p.id}`}>
          <select
            id={`cr-${p.id}`}
            value={preset}
            onChange={(e) => setPreset(e.target.value)}
            className="h-9 w-full cursor-pointer rounded-lg border border-line-strong/80 bg-raised px-2.5 text-[13px] text-fg outline-none focus:border-accent focus:ring-3 focus:ring-accent-soft sm:w-auto"
          >
            {LEVEL_PRESETS.map((x) => (
              <option key={x.key} value={x.key}>
                {t(x.label)}
              </option>
            ))}
          </select>
        </Field>
      )}
      {error && (
        <p role="alert" className="flex items-start gap-1.5 text-xs text-danger">
          <TriangleAlert className="mt-px size-3.5 shrink-0" /> {error}
        </p>
      )}
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] leading-snug text-fg-3">
          {isCustom
            ? t("ResearchBook chạy thử model này qua cổng (vài token) để chắc chắn dùng được trước khi lưu.")
            : p.available
              ? t("ResearchBook hỏi {name} để chắc chắn tên model có thật trước khi lưu.", { name: p.label })
              : t("Chưa có key nên chưa kiểm tra được tên với {name}: hãy gõ đúng tên. Có key rồi bấm \"Chạy thử\" để kiểm tra.", {
                  name: p.label,
                })}
        </span>
        <Button type="submit" size="sm" variant="primary" disabled={!name.trim() || busy}>
          {busy ? <Loader2 className="size-3.5 animate-spin" /> : <Plus className="size-3.5" />}
          {busy ? t("Đang kiểm tra…") : t("Thêm")}
        </Button>
      </div>
    </form>
  );
}

/** Hỏi hãng danh sách model đang có; bấm một tên để điền vào ô (tránh gõ sai tên). */
function RemotePicker({ provider, onPick }: { provider: ProviderSettings; onPick: (name: string) => void }) {
  const [state, setState] = useState<{ loading: boolean; data?: RemoteModelsResponse }>({ loading: false });
  const [filter, setFilter] = useState("");

  const load = async () => {
    setState({ loading: true });
    try {
      setState({ loading: false, data: await api.listRemoteModels(provider.id) });
    } catch (err) {
      setState({ loading: false, data: { provider: provider.id, ok: false, error: (err as Error).message, models: [] } });
    }
  };

  if (!state.data) {
    return (
      <button
        type="button"
        onClick={load}
        disabled={state.loading}
        className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-accent-text hover:underline disabled:opacity-60"
      >
        {state.loading ? <Loader2 className="size-3 animate-spin" /> : <List className="size-3" />}
        {state.loading ? t("Đang hỏi nhà cung cấp…") : t("Xem model hiện có ở {name}", { name: provider.label })}
      </button>
    );
  }
  const { data } = state;
  const q = filter.trim().toLowerCase();
  const shown = data.models.filter((m) => !q || m.model.toLowerCase().includes(q) || m.label.toLowerCase().includes(q));
  return (
    <div className="rounded-lg border border-line bg-raised p-2">
      {!data.ok ? (
        <p className="text-xs text-danger">{data.error}</p>
      ) : data.models.length === 0 ? (
        <p className="text-xs text-fg-3">{t("Không có model nào.")}</p>
      ) : (
        <>
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder={t("Lọc trong {n} model…", { n: data.models.length })}
            aria-label={t("Lọc danh sách model")}
            className="mb-1.5 h-7 w-full rounded-md border border-line bg-surface px-2 text-xs text-fg outline-none placeholder:text-fg-3 focus:border-accent"
          />
          <ul className="max-h-44 space-y-px overflow-y-auto">
            {shown.slice(0, 200).map((m) => (
              <li key={m.model}>
                <button
                  type="button"
                  onClick={() => onPick(m.model)}
                  disabled={m.in_registry}
                  title={m.in_registry ? t("Đã có") : m.label}
                  className="flex w-full cursor-pointer items-center justify-between gap-2 rounded px-1.5 py-1 text-left transition hover:bg-subtle disabled:cursor-default disabled:opacity-50 disabled:hover:bg-transparent"
                >
                  <span className="truncate font-mono text-[11px] text-fg-2">{m.model}</span>
                  <span className="shrink-0 text-[10px] text-fg-3">
                    {m.in_registry ? t("Đã có") : m.context_window ? formatTokens(m.context_window) : ""}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

const PLACEHOLDER: Record<string, string> = {
  gemini: "gemini-4-hydrogen",
  openai: "gpt-6.2-sol",
  anthropic: "claude-sonnet-5-5",
  deepseek: "deepseek-flash",
  xai: "grok-4.7",
  openrouter: N("hãng/tên-model, vd. qwen/qwen3.8-max"),
  groq: "openai/gpt-oss-120b",
  kimi: "kimi-k3.1-pro",
  qwen: "qwen3.8-flash",
  zai: "glm-5.3",
  minimax: "MiniMax-M3.1-Flash",
  meta: "muse-spark-1.3",
  commandcode: "deepseek/deepseek-v4.1-flash",
  mai: N("tên deployment, vd. MAI-Code-2-Flash"),
  perplexity: N("hãng/tên-model, vd. perplexity/glm-5.3"),
  mistral: "mistral-small-latest",
};

function Field({ label, htmlFor, children }: { label: string; htmlFor: string; children: React.ReactNode }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1 block text-[11.5px] font-medium text-fg-2">
        {label}
      </label>
      {children}
    </div>
  );
}
