import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Check, CircleCheck, ExternalLink, Eye, EyeOff, Loader2, TriangleAlert } from "lucide-react";
import { api } from "../../api/client";
import { keys } from "../../api/hooks";
import type { AIConfig, ProviderSettings } from "../../api/types";
import { N, t } from "../../i18n";
import { LanguagePicker } from "../common/LanguagePicker";
import { providerGroups } from "../../lib/providerGroups";
import { ProviderLogo } from "../common/ProviderLogo";
import { Spinner } from "../common/Status";
import { Button, Dialog, toast } from "../common/ui";
import { AddonList, useAddons } from "../settings/AddonsPanel";
import { AI_CONFIG_KEY } from "../settings/AIProvidersPanel";

/**
 * Hướng dẫn lần đầu (trang danh sách notebook): 1) chọn hãng AI + dán key, 2) tick model hiện khi chat,
 * 3) tuỳ chọn cài bộ đọc hiểu chạy trên máy. Hiện khi chưa hãng nào dùng được; đóng hay bấm Xong đều tính là
 * đã xong (không hiện lại). Mở lại được ở Cài đặt → Giới thiệu.
 */

/** Hãng nên gợi ý trước cho người mới, kèm ghi chú ngắn. */
const SUGGESTED: Record<string, string> = {
  gemini: N("Có gói miễn phí"),
  openai: "",
  anthropic: "",
  deepseek: N("Rất rẻ"),
  openrouter: N("Một key, nhiều hãng"),
};

const STEPS = [N("API key"), N("Model"), N("Bộ đọc hiểu")] as const;

export function WelcomeWizard({ open, onDone }: { open: boolean; onDone: (createNotebook: boolean) => void }) {
  const qc = useQueryClient();
  const [step, setStep] = useState(0);
  const [providerId, setProviderId] = useState<string | null>(null);
  const config = useQuery({ queryKey: AI_CONFIG_KEY, queryFn: api.aiConfig, enabled: open });

  const providers = (config.data?.providers ?? []).filter((p) => !p.custom_kind);
  const chosen = providers.find((p) => p.id === providerId) ?? null;
  const ready = providers.filter((p) => p.available);

  const finish = async (createNotebook: boolean) => {
    try {
      await api.finishOnboarding();
    } catch {
      /* không lưu được: lần sau hỏi lại, không chặn người dùng */
    }
    void qc.invalidateQueries({ queryKey: ["onboarding"] });
    void qc.invalidateQueries({ queryKey: keys.models });
    onDone(createNotebook);
  };

  const apply = (p: ProviderSettings | null | undefined) => {
    if (p) {
      qc.setQueryData<AIConfig>(AI_CONFIG_KEY, (cur) =>
        cur ? { ...cur, providers: cur.providers.map((x) => (x.id === p.id ? p : x)) } : cur,
      );
    }
    void qc.invalidateQueries({ queryKey: keys.models });
  };

  const canNext = step === 0 ? !!chosen?.available || (!chosen && ready.length > 0) : true;
  const next = () => {
    if (step === 0 && !chosen && ready.length) setProviderId(ready[0].id);
    setStep((s) => Math.min(s + 1, STEPS.length - 1));
  };

  return (
    <Dialog
      open={open}
      onClose={() => void finish(false)}
      title={t("Chào mừng đến với ResearchBook")}
      wide
      footer={
        <div className="flex w-full flex-wrap items-center gap-2">
          {step > 0 ? (
            <Button variant="ghost" onClick={() => setStep((s) => s - 1)}>
              <ArrowLeft className="size-4" /> {t("Quay lại")}
            </Button>
          ) : (
            <Button variant="ghost" onClick={() => void finish(false)}>
              {t("Để sau")}
            </Button>
          )}
          <span className="flex-1" />
          {step < STEPS.length - 1 ? (
            <Button variant="primary" onClick={next} disabled={!canNext}>
              {t("Tiếp")} <ArrowRight className="size-4" />
            </Button>
          ) : (
            <>
              <Button onClick={() => void finish(false)}>{t("Xong")}</Button>
              <Button variant="primary" onClick={() => void finish(true)}>
                {t("Tạo notebook đầu tiên")}
              </Button>
            </>
          )}
        </div>
      }
    >
      {/* Hàng bước + nút chọn ngôn ngữ: nút cờ trên thanh đầu trang nằm sau hộp thoại, người nước ngoài đổi ngôn ngữ ở đây. */}
      <div className="mb-5 flex items-center gap-3">
        <ol className="flex min-w-0 flex-1 flex-wrap items-center gap-2 text-xs" aria-label={t("Các bước")}>
          {STEPS.map((s, i) => (
            <li key={s} className="flex items-center gap-2" aria-current={i === step ? "step" : undefined}>
              {i > 0 && <span aria-hidden className="h-px w-5 bg-line sm:w-8" />}
              <span
                className={`flex size-5 items-center justify-center rounded-full text-[11px] font-semibold tabular-nums ${
                  i < step ? "bg-ok text-white" : i === step ? "bg-accent text-accent-fg" : "bg-subtle text-fg-3"
                }`}
              >
                {i < step ? <Check className="size-3" strokeWidth={3} /> : i + 1}
              </span>
              <span className={i === step ? "font-medium text-fg" : "text-fg-3"}>{t(s)}</span>
            </li>
          ))}
        </ol>
        <LanguagePicker />
      </div>

      {config.isPending ? (
        <Spinner />
      ) : config.isError ? (
        <p className="text-sm text-danger">{config.error.message}</p>
      ) : step === 0 ? (
        <KeyStep providers={providers} chosen={chosen} onChoose={setProviderId} apply={apply} onSaved={() => setStep(1)} />
      ) : step === 1 ? (
        <ModelStep p={chosen ?? ready[0] ?? null} apply={apply} />
      ) : (
        <ReaderStep />
      )}
    </Dialog>
  );
}

// ------------------------------------------------------------------ bước 1: hãng + key

function KeyStep({
  providers,
  chosen,
  onChoose,
  apply,
  onSaved,
}: {
  providers: ProviderSettings[];
  chosen: ProviderSettings | null;
  onChoose: (id: string) => void;
  apply: (p: ProviderSettings | null | undefined) => void;
  onSaved: () => void;
}) {
  const ordered = [
    ...Object.keys(SUGGESTED).flatMap((id) => providers.filter((p) => p.id === id)),
    ...providers.filter((p) => !(p.id in SUGGESTED)),
  ];
  const [more, setMore] = useState(false);
  const shown = more || (chosen && !(chosen.id in SUGGESTED)) ? ordered : ordered.filter((p) => p.id in SUGGESTED);

  return (
    <div>
      <p className="text-sm leading-relaxed text-fg-2">
        {t(
          "ResearchBook dùng AI của các hãng để trả lời câu hỏi về tài liệu của bạn. Chọn một hãng rồi dán API key; key chỉ lưu trên máy này. Có thể thêm hãng khác sau ở Cài đặt → AI & API key.",
        )}
      </p>
      {providerGroups(shown, (p) => p.id, (p) => !!p.custom_kind).map((group) => (
        <div key={group.id} className="mt-4">
          <h3 className="mb-1.5 text-xs font-semibold text-fg-3">{group.title}</h3>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {group.items.map((p) => {
              const active = chosen?.id === p.id;
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => onChoose(p.id)}
                  aria-pressed={active}
                  className={`flex min-w-0 cursor-pointer items-center gap-2.5 rounded-xl border px-3 py-2.5 text-left transition ${
                    active ? "border-accent bg-accent-soft/55" : "border-line hover:border-line-strong hover:bg-subtle/50"
                  }`}
                >
                  <ProviderLogo id={p.id} label={p.label} decorative />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[13px] font-medium text-fg">{p.label}</span>
                    <span className="block truncate text-[11px] text-fg-3">
                      {p.available
                        ? t("Đã có key")
                        : SUGGESTED[p.id]
                          ? t(SUGGESTED[p.id])
                          : t("{n} model", { n: p.models.length })}
                    </span>
                  </span>
                  {p.available && <CircleCheck className="size-4 shrink-0 text-ok" aria-label={t("Đã có key")} />}
                </button>
              );
            })}
          </div>
        </div>
      ))}
      {!more && shown.length < ordered.length && (
        <button
          type="button"
          onClick={() => setMore(true)}
          className="mt-2 cursor-pointer text-xs font-medium text-accent-text hover:underline"
        >
          {t("Xem thêm {n} hãng khác", { n: ordered.length - shown.length })}
        </button>
      )}
      {chosen && <KeyForm key={chosen.id} p={chosen} apply={apply} onSaved={onSaved} />}
    </div>
  );
}

function KeyForm({
  p,
  apply,
  onSaved,
}: {
  p: ProviderSettings;
  apply: (p: ProviderSettings | null | undefined) => void;
  onSaved: () => void;
}) {
  const [value, setValue] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!value.trim()) return;
    setBusy(true);
    setResult(null);
    try {
      const r = await api.setKey(p.id, value.trim());
      setResult({ ok: r.ok, text: r.message });
      if (r.ok) {
        setValue("");
        apply(r.provider);
        if (r.provider?.available) onSaved();
      }
    } catch (err) {
      setResult({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-5 rounded-xl border border-line bg-surface p-4">
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <label htmlFor={`welcome-key-${p.id}`} className="text-xs font-medium text-fg-2">
          {t("API key của {name}", { name: p.label })}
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
        <p className="text-xs leading-relaxed text-fg-2">
          {t("Key của {name} đã được đặt sẵn trên máy này. Bấm Tiếp.", { name: p.label })}
        </p>
      ) : (
        <form onSubmit={save} className="flex flex-col gap-2 sm:flex-row">
          <div className="relative min-w-0 flex-1">
            <input
              id={`welcome-key-${p.id}`}
              type={show ? "text" : "password"}
              value={value}
              onChange={(e) => setValue(e.target.value)}
              autoComplete="off"
              spellCheck={false}
              autoFocus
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
          <Button type="submit" variant="primary" disabled={!value.trim() || busy}>
            {busy ? <Loader2 className="size-4 animate-spin" /> : <Check className="size-4" />}
            {busy ? t("Đang kiểm tra…") : t("Lưu key")}
          </Button>
        </form>
      )}
      {result && (
        <p role="status" className={`mt-2 flex items-start gap-1.5 text-xs leading-relaxed ${result.ok ? "text-ok" : "text-danger"}`}>
          {result.ok ? <CircleCheck className="mt-px size-3.5 shrink-0" /> : <TriangleAlert className="mt-px size-3.5 shrink-0" />}
          {result.text}
        </p>
      )}
      <p className="mt-2.5 text-[11.5px] leading-relaxed text-fg-3">
        {t("Nên đặt giới hạn chi tiêu ngay trong trang quản lý của hãng. Chi phí hiện trong ResearchBook chỉ là ước tính.")}
      </p>
    </div>
  );
}

// ------------------------------------------------------------------ bước 2: model

function ModelStep({ p, apply }: { p: ProviderSettings | null; apply: (p: ProviderSettings | null | undefined) => void }) {
  const [pending, setPending] = useState<string | null>(null);
  if (!p) return <p className="text-sm text-fg-2">{t("Hãy quay lại bước trước để thêm API key.")}</p>;
  const pickedIds = p.selected_models?.length ? p.selected_models : p.selected_model ? [p.selected_model] : [];

  const toggle = async (id: string) => {
    const on = pickedIds.includes(id);
    if (on && pickedIds.length === 1) {
      toast(t("Cần giữ ít nhất một model."), "error");
      return;
    }
    setPending(id);
    try {
      apply(await api.pickModel(p.id, id, !on));
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setPending(null);
    }
  };

  return (
    <div>
      <p className="text-sm leading-relaxed text-fg-2">
        {t(
          "Tick các model của {name} muốn dùng khi hỏi đáp. Model đã tick hiện trong ô chọn model của mỗi notebook; đổi sau ở Cài đặt → AI & API key.",
          { name: p.label },
        )}
      </p>
      <div role="group" aria-label={t("Model của {name}", { name: p.label })} className="mt-4 overflow-hidden rounded-xl border border-line">
        {p.models.map((m, i) => {
          const active = pickedIds.includes(m.id);
          return (
            <button
              key={m.id}
              type="button"
              role="checkbox"
              aria-checked={active}
              onClick={() => void toggle(m.id)}
              disabled={pending !== null}
              className={`flex w-full cursor-pointer items-center gap-3 px-3 py-2.5 text-left transition disabled:cursor-wait ${
                i > 0 ? "border-t border-line" : ""
              } ${active ? "bg-accent-soft/55" : "hover:bg-subtle/50"}`}
            >
              <span
                aria-hidden
                className={`flex size-4 shrink-0 items-center justify-center rounded-[5px] border-[1.5px] ${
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
                <span className={`block truncate text-[13px] text-fg ${active ? "font-semibold" : "font-medium"}`}>{m.label}</span>
                {m.price_note && <span className="block truncate text-[11px] text-fg-3">{m.price_note}</span>}
              </span>
              {m.cheap && <span className="shrink-0 rounded-md bg-subtle px-1.5 py-px text-[11px] text-fg-2">{t("Rẻ")}</span>}
            </button>
          );
        })}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ bước 3: bộ đọc hiểu trên máy (tuỳ chọn)

function ReaderStep() {
  // Lần đầu chỉ gợi ý E5 Small (nhẹ, đủ cho hầu hết tài liệu); BGE-M3, Granite, bộ xếp hạng lại ở Cài đặt → Bộ cài.
  const list = useAddons();
  return (
    <div>
      <p className="text-sm leading-relaxed text-fg-2">
        {t(
          "Không bắt buộc. Bộ đọc hiểu giúp AI tìm đúng đoạn theo ý nghĩa, không chỉ theo từ khoá (hỏi “kinh đô” vẫn ra đoạn viết “thủ đô”). Chạy ngay trên máy, miễn phí. Chỉ cần một trong hai bộ; tài liệu chỉ có tiếng Việt, tiếng Anh và tiếng Pháp thì chọn bộ Cơ bản cho nhẹ.",
        )}
      </p>
      <div className="mt-4 space-y-2.5">
        {list.isPending ? (
          <Spinner />
        ) : list.isError ? (
          <p className="text-sm text-danger">{list.error.message}</p>
        ) : (
          <AddonList addons={list.data.filter((a) => a.group === "e5")} />
        )}
      </div>
      <p className="mt-3 text-xs text-fg-3">{t("Có thể cài hoặc gỡ sau ở Cài đặt → Bộ cài. Đang tải vẫn bấm Xong được.")}</p>
    </div>
  );
}
