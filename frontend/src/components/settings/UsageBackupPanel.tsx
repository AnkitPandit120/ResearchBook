import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Check, Download, FileUp, Loader2, PiggyBank, Trash2, TriangleAlert } from "lucide-react";
import { api } from "../../api/client";
import { keys } from "../../api/hooks";
import type { BudgetStatus, UsageRange, UsageSummary } from "../../api/types";
import { ProviderLogo } from "../common/ProviderLogo";
import { QuotaGroups, hasAnyQuota, useNow, useResetWatcher } from "../common/QuotaBars";
import { ErrorState, Spinner } from "../common/Status";
import { Button, askConfirm, toast } from "../common/ui";
import { N, fmtNum, t, tr } from "../../i18n";
import { formatUsd } from "../../lib/cost";
import { nbTitle } from "../../lib/notebookTitle";
import { useRemoteView } from "../remote/RemoteLoginGate";

const KIND_LABEL: Record<string, string> = {
  chat: N("Chat"),
  studio: N("Studio"),
  ocr: N("Đọc chữ (OCR)"),
  embedding: N("Tìm theo ý nghĩa"),
  ask: N("Hỏi AI mọi notebook"),
  transcribe: N("Chép lời âm thanh"),
};

const RANGES: { key: UsageRange; label: string }[] = [
  { key: "24h", label: N("24 giờ") },
  { key: 7, label: N("7 ngày") },
  { key: 30, label: N("30 ngày") },
  { key: 90, label: N("90 ngày") },
];
const BUDGET_KEY = keys.budget;
const usageKey = (range: UsageRange) => ["usage", range] as const;
const USAGE_STALE = 30_000;

/** Tab "Chi phí & sao lưu" trong trang Cài đặt. */
export function UsageBackupPanel() {
  const remoteView = useRemoteView();
  const qc = useQueryClient();
  const [range, setRange] = useState<UsageRange>(30);
  // Giữ dữ liệu cũ trên màn hình trong lúc tải khoảng mới: không nháy trắng, không nhảy trang.
  const usage = useQuery({
    queryKey: usageKey(range),
    queryFn: () => api.usage(range),
    placeholderData: keepPreviousData,
    staleTime: USAGE_STALE,
  });
  const budget = useQuery({ queryKey: BUDGET_KEY, queryFn: api.budget, staleTime: USAGE_STALE });

  // Có dữ liệu khoảng đang xem rồi thì tải sẵn các khoảng còn lại: bấm chuyển là hiện ngay
  // (dữ liệu còn mới thì prefetchQuery không gọi lại máy chủ).
  const ready = !!usage.data;
  useEffect(() => {
    if (!ready) return;
    for (const r of RANGES) {
      void qc.prefetchQuery({ queryKey: usageKey(r.key), queryFn: () => api.usage(r.key), staleTime: USAGE_STALE });
    }
  }, [ready, qc]);

  return (
    <div className="space-y-6">
      {budget.isPending ? (
        <Spinner />
      ) : budget.isError ? (
        <ErrorState message={budget.error.message} onRetry={() => budget.refetch()} />
      ) : (
        <BudgetCard budget={budget.data} />
      )}
      {usage.isPending ? (
        <Spinner />
      ) : usage.isError ? (
        <ErrorState message={usage.error.message} onRetry={() => usage.refetch()} />
      ) : (
        <UsageSection
          data={usage.data}
          range={range}
          onRange={setRange}
          loading={usage.isPlaceholderData}
        />
      )}
      {!remoteView && <BackupSection />}
    </div>
  );
}

// ------------------------------------------------------------------ ngân sách (đặt trên web)

function BudgetCard({ budget }: { budget: BudgetStatus }) {
  const qc = useQueryClient();
  const now = useNow();
  // Qua 0:00 (GMT+7) hoặc sang tháng mới: tải lại số liệu đã đặt lại.
  useResetWatcher(budget, now, () => void qc.invalidateQueries({ queryKey: BUDGET_KEY }));
  const alerts = [
    budget.message && { text: budget.message, over: budget.over },
    budget.tokens_message && { text: budget.tokens_message, over: !!budget.tokens_over },
  ].filter(Boolean) as { text: string; over: boolean }[];
  return (
    <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
      <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
        <PiggyBank className="size-5 text-accent-text" /> {t("Ngân sách API")}
      </h2>
      {hasAnyQuota(budget) ? (
        <div className="mt-4">
          <QuotaGroups budget={budget} now={now} size="lg" />
        </div>
      ) : (
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <Meter label={t("Hôm nay")} used={budget.today_usd} limit={0} />
          <Meter label={t("Tháng này")} used={budget.month_usd} limit={0} />
        </div>
      )}
      {alerts.map((a) => (
        <p
          key={a.text}
          className={`mt-3 flex items-start gap-2 rounded-xl border px-3.5 py-2.5 text-sm ${
            a.over ? "border-danger-line bg-danger-soft text-danger" : "border-warn-line bg-warn-soft text-warn"
          }`}
          role="alert"
        >
          <TriangleAlert className="mt-0.5 size-4 shrink-0" /> {a.text}
        </p>
      ))}
      {/* key: dựng lại form từ giá trị đã lưu mỗi khi hạn mức đã lưu thay đổi. */}
      <BudgetForm
        key={`${budget.daily_limit}|${budget.monthly_limit}|${budget.action}|${budget.token_daily_limit}|${budget.token_monthly_limit}`}
        budget={budget}
      />
    </section>
  );
}

interface Draft {
  dailyOn: boolean;
  daily: string;
  monthlyOn: boolean;
  monthly: string;
  tokDailyOn: boolean;
  tokDaily: string;
  tokMonthlyOn: boolean;
  tokMonthly: string;
  action: "block" | "warn";
}

function toDraft(b: BudgetStatus): Draft {
  const td = b.token_daily_limit ?? 0;
  const tm = b.token_monthly_limit ?? 0;
  return {
    dailyOn: b.daily_limit > 0,
    daily: b.daily_limit > 0 ? String(b.daily_limit) : "1",
    monthlyOn: b.monthly_limit > 0,
    monthly: b.monthly_limit > 0 ? String(b.monthly_limit) : "10",
    tokDailyOn: td > 0,
    tokDaily: groupDigits(String(td > 0 ? td : 1_000_000)),
    tokMonthlyOn: tm > 0,
    tokMonthly: groupDigits(String(tm > 0 ? tm : 20_000_000)),
    action: b.action,
  };
}

function parseUsd(v: string): number | null {
  const n = Number(v.replace(",", ".").trim());
  return Number.isFinite(n) && n > 0 && n <= 100_000 ? n : null;
}

/** "1.500.000" / "1500000" -> 1500000 (số nguyên token, tối đa 1.000 tỷ). */
function parseTokens(v: string): number | null {
  const digits = v.replace(/[^\d]/g, "");
  if (!digits) return null;
  const n = Number(digits);
  return Number.isSafeInteger(n) && n >= 1 && n <= 1_000_000_000_000 ? n : null;
}

/** Thêm dấu phân cách hàng nghìn theo ngôn ngữ khi gõ: 1500000 -> "1.500.000" / "1,500,000" / "1 500 000". */
function groupDigits(v: string): string {
  const digits = v.replace(/[^\d]/g, "").replace(/^0+(?=\d)/, "");
  const sep = fmtNum(1_000_000).replace(/\d/g, "").charAt(0) || ".";
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, sep);
}

function BudgetForm({ budget }: { budget: BudgetStatus }) {
  const qc = useQueryClient();
  const saved = toDraft(budget);
  const [draft, setDraft] = useState<Draft>(saved);
  const [saving, setSaving] = useState(false);

  const daily = draft.dailyOn ? parseUsd(draft.daily) : null;
  const monthly = draft.monthlyOn ? parseUsd(draft.monthly) : null;
  const tokDaily = draft.tokDailyOn ? parseTokens(draft.tokDaily) : null;
  const tokMonthly = draft.tokMonthlyOn ? parseTokens(draft.tokMonthly) : null;
  const invalid =
    (draft.dailyOn && daily === null) ||
    (draft.monthlyOn && monthly === null) ||
    (draft.tokDailyOn && tokDaily === null) ||
    (draft.tokMonthlyOn && tokMonthly === null);
  const anyOn = draft.dailyOn || draft.monthlyOn || draft.tokDailyOn || draft.tokMonthlyOn;
  const dirty =
    draft.dailyOn !== saved.dailyOn ||
    draft.monthlyOn !== saved.monthlyOn ||
    draft.tokDailyOn !== saved.tokDailyOn ||
    draft.tokMonthlyOn !== saved.tokMonthlyOn ||
    (draft.dailyOn && daily !== budget.daily_limit) ||
    (draft.monthlyOn && monthly !== budget.monthly_limit) ||
    (draft.tokDailyOn && tokDaily !== (budget.token_daily_limit ?? 0)) ||
    (draft.tokMonthlyOn && tokMonthly !== (budget.token_monthly_limit ?? 0)) ||
    (anyOn && draft.action !== saved.action);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (invalid || !dirty) return;
    setSaving(true);
    try {
      const st = await api.updateBudget({
        daily_limit: daily,
        monthly_limit: monthly,
        action: draft.action,
        token_daily_limit: tokDaily,
        token_monthly_limit: tokMonthly,
      });
      qc.setQueryData(BUDGET_KEY, st);
      void qc.invalidateQueries({ queryKey: ["usage"] });
      toast(anyOn ? t("Đã lưu hạn mức chi tiêu") : t("Đã tắt hạn mức chi tiêu"));
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };

  const set = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch }));

  return (
    <form onSubmit={save} className="mt-5 border-t border-line pt-5">
      {/* Hai nhóm hạn mức đặt cạnh nhau (màn hẹp: xếp chồng): công tắc và ô số luôn gần nhau, không bị kéo ra hai mép
          thẻ khi trang Cài đặt rộng. */}
      <div className="grid gap-3 lg:grid-cols-2">
        <LimitGroup
          title={t("Nhà cung cấp tích hợp sẵn · theo USD")}
          hint={t("Ước tính theo bảng giá của từng model, cộng chung mọi nhà cung cấp tích hợp sẵn.")}
        >
          <LimitRow
            id="budget-daily"
            label={t("Giới hạn mỗi ngày")}
            on={draft.dailyOn}
            value={draft.daily}
            invalid={draft.dailyOn && daily === null}
            onToggle={(on) => set({ dailyOn: on })}
            onValue={(v) => set({ daily: v })}
          />
          <LimitRow
            id="budget-monthly"
            label={t("Giới hạn mỗi tháng")}
            on={draft.monthlyOn}
            value={draft.monthly}
            invalid={draft.monthlyOn && monthly === null}
            onToggle={(on) => set({ monthlyOn: on })}
            onValue={(v) => set({ monthly: v })}
          />
        </LimitGroup>
        <LimitGroup
          title={t("Custom Provider · theo token")}
          hint={t("Cổng API bên thứ 3 không có bảng giá nên giới hạn theo tổng token vào + ra (cộng chung mọi Custom Provider).")}
        >
          <LimitRow
            id="budget-tok-daily"
            label={t("Giới hạn token mỗi ngày")}
            unit="tokens"
            on={draft.tokDailyOn}
            value={draft.tokDaily}
            invalid={draft.tokDailyOn && tokDaily === null}
            onToggle={(on) => set({ tokDailyOn: on })}
            onValue={(v) => set({ tokDaily: groupDigits(v) })}
          />
          <LimitRow
            id="budget-tok-monthly"
            label={t("Giới hạn token mỗi tháng")}
            unit="tokens"
            on={draft.tokMonthlyOn}
            value={draft.tokMonthly}
            invalid={draft.tokMonthlyOn && tokMonthly === null}
            onToggle={(on) => set({ tokMonthlyOn: on })}
            onValue={(v) => set({ tokMonthly: groupDigits(v) })}
          />
        </LimitGroup>
      </div>

      {/* Chân: ghi chú cách tính bên trái; cách xử lý khi vượt hạn mức + nút Lưu bên phải. */}
      <div className="mt-4 grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_auto] lg:gap-8">
        <p className="text-xs leading-relaxed text-fg-3">
          {t(
            "\"Mỗi ngày\" tính từ 0:00 tới 23:59 giờ Việt Nam (GMT+7). \"Mỗi tháng\" luôn tính từ ngày 1 của tháng, kể cả khi bạn bật hạn mức giữa tháng. Số tiền là ước tính theo giá của từng model (OpenRouter và xAI dùng số tiền thật hãng báo về); chốt chặn chắc chắn nhất vẫn là giới hạn chi tiêu trên trang của hãng.",
          )}
        </p>
        <div className="flex flex-col items-stretch gap-3 lg:items-end">
          <div className={`flex flex-wrap items-center justify-between gap-x-3 gap-y-2 transition-opacity ${anyOn ? "" : "opacity-45"}`}>
            <span className="text-sm text-fg-2">{t("Khi vượt hạn mức")}</span>
            <div role="radiogroup" aria-label={t("Khi vượt hạn mức")} className="inline-flex gap-0.5 rounded-xl border border-line bg-subtle/75 p-0.5 text-xs">
              {(
                [
                  { key: "block", label: t("Dừng gọi AI") },
                  { key: "warn", label: t("Chỉ cảnh báo") },
                ] as const
              ).map((o) => (
                <button
                  key={o.key}
                  type="button"
                  role="radio"
                  aria-checked={draft.action === o.key}
                  disabled={!anyOn}
                  onClick={() => set({ action: o.key })}
                  className={`cursor-pointer rounded-lg px-3 py-1 transition disabled:cursor-default ${
                    draft.action === o.key
                      ? "bg-raised font-medium text-fg shadow-[0_1px_2px_rgba(25,24,21,0.06)]"
                      : "text-fg-2 hover:text-fg"
                  }`}
                >
                  {o.label}
                </button>
              ))}
            </div>
          </div>
          {dirty && (
            <div className="flex shrink-0 justify-end gap-2">
              <Button size="sm" variant="ghost" onClick={() => setDraft(saved)} disabled={saving}>
                {t("Huỷ")}
              </Button>
              <Button size="sm" variant="primary" type="submit" disabled={saving || invalid}>
                {saving ? <Loader2 className="size-3.5 animate-spin" /> : <Check className="size-3.5" />} {t("Lưu")}
              </Button>
            </div>
          )}
        </div>
      </div>
    </form>
  );
}

/** Một nhóm hạn mức (theo USD / theo token): tiêu đề nhỏ, một câu giải thích, các dòng công tắc + ô số. */
function LimitGroup({ title, hint, children }: { title: string; hint: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-line bg-subtle/35 p-4">
      <div>
        <div className="text-[10.5px] font-semibold uppercase tracking-wider text-fg-3">{title}</div>
        <p className="mt-0.5 text-xs leading-relaxed text-fg-3">{hint}</p>
      </div>
      {/* mt-auto: hai ô cạnh nhau có câu giải thích dài ngắn khác nhau thì các dòng công tắc vẫn thẳng hàng. */}
      <div className="mt-auto space-y-2.5">{children}</div>
    </div>
  );
}

function LimitRow({
  id,
  label,
  unit = "usd",
  on,
  value,
  invalid,
  onToggle,
  onValue,
}: {
  id: string;
  label: string;
  unit?: "usd" | "tokens";
  on: boolean;
  value: string;
  invalid: boolean;
  onToggle: (on: boolean) => void;
  onValue: (v: string) => void;
}) {
  const tokens = unit === "tokens";
  const inputRef = useRef<HTMLInputElement>(null);
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <label htmlFor={`${id}-switch`} className="flex cursor-pointer items-center gap-2.5 text-sm text-fg-2">
        <Switch
          id={`${id}-switch`}
          checked={on}
          onChange={(next) => {
            onToggle(next);
            if (next) setTimeout(() => inputRef.current?.select(), 0);
          }}
        />
        {label}
      </label>
      <div className={`relative transition-opacity ${tokens ? "w-44" : "w-32"} ${on ? "" : "opacity-45"}`}>
        {!tokens && (
          <span className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-sm text-fg-3">$</span>
        )}
        <input
          ref={inputRef}
          id={id}
          type="text"
          inputMode={tokens ? "numeric" : "decimal"}
          value={value}
          disabled={!on}
          onChange={(e) => onValue(e.target.value.replace(tokens ? /[^\d.]/g : /[^\d.,]/g, ""))}
          aria-label={`${label} (${tokens ? "token" : "USD"})`}
          aria-invalid={invalid}
          className={`h-8 w-full rounded-lg border bg-raised text-right text-sm tabular-nums text-fg outline-none transition disabled:cursor-not-allowed focus:ring-3 ${
            tokens ? "pl-2.5 pr-14" : "pl-6 pr-2.5"
          } ${
            invalid ? "border-danger focus:ring-danger-soft" : "border-line-strong/80 focus:border-accent focus:ring-accent-soft"
          }`}
        />
        {tokens && (
          <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-xs text-fg-3">token</span>
        )}
      </div>
    </div>
  );
}

export function Switch({ id, checked, onChange }: { id: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <button
      id={id}
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-5 w-9 shrink-0 cursor-pointer items-center rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
        checked ? "bg-accent" : "bg-muted"
      }`}
    >
      <span
        aria-hidden
        className={`inline-block size-4 rounded-full bg-raised shadow-[0_1px_2px_rgba(25,24,21,0.25)] transition-transform duration-150 ${
          checked ? "translate-x-[18px]" : "translate-x-0.5"
        }`}
      />
    </button>
  );
}

function Meter({ label, used, limit }: { label: string; used: number; limit: number }) {
  const ratio = limit > 0 ? Math.min(used / limit, 1) : 0;
  const color = ratio >= 1 ? "bg-danger" : ratio >= 0.8 ? "bg-warn" : "bg-accent";
  return (
    <div className="rounded-xl border border-line/80 bg-subtle/45 p-3.5">
      <div className="flex items-baseline justify-between text-sm">
        <span className="text-fg-2">{label}</span>
        <span>
          <span className="font-serif text-xl font-medium tabular-nums text-fg">{formatUsd(used) || "$0"}</span>
          <span className="text-xs text-fg-3"> {limit > 0 ? `/ $${limit}` : `· ${t("không giới hạn")}`}</span>
        </span>
      </div>
      {limit > 0 && (
        <div
          className="mt-2.5 h-1.5 overflow-hidden rounded-full bg-muted"
          role="meter"
          aria-valuenow={Math.round(ratio * 100)}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={label}
        >
          <div className={`h-full rounded-full transition-all ${color}`} style={{ width: `${Math.max(ratio * 100, 2)}%` }} />
        </div>
      )}
    </div>
  );
}

function UsageSection({
  data,
  range,
  onRange,
  loading,
}: {
  data: UsageSummary;
  range: UsageRange;
  onRange: (r: UsageRange) => void;
  loading: boolean;
}) {
  const qc = useQueryClient();
  const hourly = !!data.hours;
  const total = data.by_day.reduce((s, d) => s + (d.cost_usd ?? 0), 0);
  const calls = data.by_day.reduce((s, d) => s + d.calls, 0);
  const unpriced = data.by_model.reduce((s, m) => s + (m.unpriced_calls ?? 0), 0);
  const noCalls = hourly
    ? t("Chưa có lần gọi AI nào trong 24 giờ qua.")
    : t("Chưa có lần gọi AI nào trong {n} ngày qua.", { n: data.days });
  return (
    <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6" aria-busy={loading}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
          {t("Chi phí ước tính")}
          {loading && <Loader2 className="size-4 animate-spin text-fg-3" aria-label={t("Đang tải")} />}
        </h2>
        <div className="flex gap-0.5 rounded-xl border border-line bg-subtle/75 p-0.5 text-xs" role="tablist" aria-label={t("Khoảng thời gian")}>
          {RANGES.map((r) => (
            <button
              key={r.key}
              type="button"
              role="tab"
              aria-selected={range === r.key}
              onClick={() => onRange(r.key)}
              onMouseEnter={() =>
                void qc.prefetchQuery({ queryKey: usageKey(r.key), queryFn: () => api.usage(r.key), staleTime: USAGE_STALE })
              }
              className={`cursor-pointer rounded-lg px-3 py-1 transition ${
                range === r.key
                  ? "bg-raised font-medium text-fg shadow-[0_1px_2px_rgba(25,24,21,0.06)]"
                  : "text-fg-2 hover:text-fg"
              }`}
            >
              {t(r.label)}
            </button>
          ))}
        </div>
      </div>
      <div className={`transition-opacity duration-150 ${loading ? "opacity-60" : ""}`}>
      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Stat label={t("Tổng (USD)")} value={formatUsd(total) || "$0"} />
        <Stat label={t("Số lần gọi AI")} value={fmtNum(calls)} />
        <Stat
          label={hourly ? t("Trung bình / giờ") : t("Trung bình / ngày")}
          value={formatUsd(total / Math.max(hourly ? data.hours! : data.days, 1)) || "$0"}
        />
      </div>
      {calls === 0 ? (
        <p className="mt-5 rounded-xl border border-dashed border-line bg-subtle/25 py-8 text-center text-sm text-fg-3">
          {noCalls}
        </p>
      ) : (
        <>
          <CostChart data={data} />
          <div className="mt-6 grid gap-6 lg:grid-cols-2">
            <ModelUsageList rows={data.by_model} />
            <div className="space-y-6">
              <Table
                title={t("Theo loại")}
                head={[t("Loại"), t("Lần"), "USD"]}
                rows={data.by_kind.map((k) => [t(KIND_LABEL[k.kind] ?? k.kind), fmtNum(k.calls), formatUsd(k.cost_usd) || "—"])}
              />
              <Table
                title={t("Theo notebook")}
                head={[t("Notebook"), t("Lần"), "USD"]}
                rows={data.by_notebook.map((n) => [
                  n.deleted ? (
                    <span className="inline-flex items-center gap-1.5 italic text-fg-3">
                      <Trash2 className="size-3.5 shrink-0" aria-hidden /> {t("Không rõ/Đã xóa")}
                    </span>
                  ) : (
                    nbTitle(n.title) ?? ""
                  ),
                  fmtNum(n.calls),
                  formatUsd(n.cost_usd) || "—",
                ])}
                titles={data.by_notebook.map((n) =>
                  n.deleted
                    ? t("Tổng chi phí của các notebook đã xoá và các lần gọi không thuộc notebook nào (vd. nút Chạy thử trong Cài đặt)")
                    : (nbTitle(n.title) ?? ""),
                )}
                rowClassNames={data.by_notebook.map((n) => (n.deleted ? "bg-subtle/30" : undefined))}
              />
            </div>
          </div>
          {unpriced > 0 && (
            <p className="mt-4 text-xs text-warn">
              {t("{n} lần gọi dùng model chưa có bảng giá (thường là model tuỳ chỉnh) nên không được tính tiền ở đây.", { n: unpriced })}
            </p>
          )}
        </>
      )}
      </div>
    </section>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-line/80 bg-subtle/45 px-3.5 py-2.5">
      <div className="text-xs text-fg-3">{label}</div>
      <div className="mt-0.5 font-serif text-xl font-medium tabular-nums text-fg">{value}</div>
    </div>
  );
}

/** 957799 -> "958K", 1250000 -> "1.25M" (đủ đọc trong bảng hẹp; số chính xác ở tooltip). */
function compactTokens(n: number): string {
  if (n >= 1_000_000) return `${+(n / 1_000_000).toFixed(2)}M`;
  if (n >= 10_000) return `${Math.round(n / 1_000)}K`;
  return fmtNum(n);
}

const pad = (n: number) => String(n).padStart(2, "0");
const dayKey = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

/** Các cột của biểu đồ: theo giờ (24 giờ) hoặc theo ngày, kể cả mốc không có lần gọi nào. */
function buckets(data: UsageSummary) {
  if (data.hours) {
    const byHour = new Map(data.by_day.map((r) => [r.hour, r]));
    const start = new Date(`${data.since.replace(" ", "T")}:00:00`);
    return Array.from({ length: data.hours }, (_, i) => {
      const d = new Date(start);
      d.setHours(start.getHours() + i);
      const key = `${dayKey(d)} ${pad(d.getHours())}`;
      const row = byHour.get(key);
      return { key, label: `${pad(d.getHours())}:00`, title: `${pad(d.getHours())}:00 ${d.getDate()}/${d.getMonth() + 1}`, cost: row?.cost_usd ?? 0, calls: row?.calls ?? 0 };
    });
  }
  const byDay = new Map(data.by_day.map((r) => [r.day, r]));
  const start = new Date(`${data.since}T00:00:00`);
  return Array.from({ length: data.days }, (_, i) => {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    const key = dayKey(d);
    const row = byDay.get(key);
    const label = `${d.getDate()}/${d.getMonth() + 1}`;
    return { key, label, title: label, cost: row?.cost_usd ?? 0, calls: row?.calls ?? 0 };
  });
}

/** Cột chi phí theo giờ / ngày (tự vẽ, không dùng thư viện biểu đồ). */
function CostChart({ data }: { data: UsageSummary }) {
  const all = buckets(data);
  const max = Math.max(...all.map((d) => d.cost), 0.000001);
  const mid = all[Math.floor(all.length / 2)];
  return (
    <figure className="mt-6">
      <figcaption className="mb-2 text-xs text-fg-3">
        {data.hours
          ? t("Chi phí theo giờ (rê chuột để xem chi tiết)")
          : t("Chi phí theo ngày (rê chuột để xem chi tiết)")}
      </figcaption>
      <div className="flex h-32 items-end gap-[2px] rounded-xl border border-line bg-subtle/35 px-2 pt-3">
        {all.map((d) => (
          <div
            key={d.key}
            className="group relative flex h-full flex-1 items-end"
            title={`${nbTitle(d.title)}: ${formatUsd(d.cost) || "$0"} · ${t("{n} lần", { n: d.calls })}`}
          >
            <div
              className="w-full rounded-t-[3px] bg-accent/80 transition-[height,background-color] duration-300 group-hover:bg-accent"
              style={{ height: d.cost ? `${Math.max((d.cost / max) * 100, 3)}%` : d.calls ? "2px" : "0" }}
            />
          </div>
        ))}
      </div>
      <div className="mt-1.5 flex justify-between font-mono text-[10px] text-fg-3">
        <span>{all[0]?.label}</span>
        {data.hours && <span>{mid?.label}</span>}
        <span>{data.hours ? t("Bây giờ") : all[all.length - 1]?.label}</span>
      </div>
    </figure>
  );
}

type ModelUsage = UsageSummary["by_model"][number];

/**
 * "Theo model": mỗi dòng có logo hãng, tên model dễ đọc + tên nhà cung cấp, chi phí bên phải,
 * số lần gọi / token ở dòng dưới và thanh tỉ lệ so với model tốn nhất. Xếp theo chi phí giảm dần;
 * model chưa có giá ở cuối.
 */
function ModelUsageList({ rows }: { rows: ModelUsage[] }) {
  // Dòng "Không rõ/Đã xóa" (model đã ngừng, gộp sẵn ở máy chủ) luôn ở cuối.
  const sorted = [...rows].sort(
    (a, b) => Number(!!a.unknown) - Number(!!b.unknown) || (b.cost_usd ?? -1) - (a.cost_usd ?? -1) || b.calls - a.calls,
  );
  const maxCost = Math.max(...sorted.map((m) => m.cost_usd ?? 0), 0);
  return (
    <div>
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-fg-3">{t("Theo model")}</h3>
      {sorted.length === 0 ? (
        <p className="text-sm text-fg-3">{t("Không có dữ liệu.")}</p>
      ) : (
        // Khung cao cố định, cuộn bên trong: nhiều model không kéo dài cả trang.
        <ul className="max-h-[25.5rem] divide-y divide-line overflow-y-auto overscroll-contain rounded-xl border border-line">
          {sorted.map((m) => {
            const priced = m.cost_usd != null;
            const cost = priced ? formatUsd(m.cost_usd) : t("Chưa có giá");
            const share = priced && maxCost > 0 ? (m.cost_usd ?? 0) / maxCost : 0;
            const inTok = m.input_tokens ?? 0;
            const outTok = m.output_tokens ?? 0;
            return (
              <li
                key={m.unknown ? "unknown" : `${m.provider ?? ""}|${m.model_id ?? ""}`}
                className="flex items-start gap-3 px-3.5 py-2.5 transition-colors hover:bg-subtle/40"
                title={m.model_id ?? undefined}
              >
                <span className="mt-0.5">
                  {m.unknown ? (
                    <span className="inline-flex size-5 items-center justify-center rounded-md bg-subtle text-fg-3">
                      <Trash2 className="size-3.5" aria-hidden />
                    </span>
                  ) : (
                    <ProviderLogo id={m.provider ?? ""} label={m.provider_label} kind={m.provider_kind} size="sm" decorative />
                  )}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-3">
                    <span className={`truncate text-[13px] font-medium ${m.unknown ? "italic text-fg-2" : "text-fg"}`}>
                      {m.label}
                    </span>
                    <span className={`shrink-0 text-[13px] tabular-nums ${priced ? "font-semibold text-fg" : "text-fg-3"}`}>
                      {cost}
                    </span>
                  </div>
                  <div className="mt-0.5 flex items-baseline justify-between gap-3 text-[11.5px] text-fg-3">
                    <span className="truncate">{m.provider_label}</span>
                    <span
                      className="shrink-0 tabular-nums"
                      title={t("{input} token vào, {output} token ra", { input: fmtNum(inTok), output: fmtNum(outTok) })}
                    >
                      {t("{n} lần · {input} / {output} token", {
                        n: fmtNum(m.calls),
                        input: compactTokens(inTok),
                        output: compactTokens(outTok),
                      })}
                    </span>
                  </div>
                  {priced && (
                    <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-subtle" aria-hidden>
                      <div
                        className="h-full rounded-full bg-accent/75 transition-[width] duration-300"
                        style={{ width: `${share > 0 ? Math.max(share * 100, 2) : 0}%` }}
                      />
                    </div>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function Table({
  title,
  head,
  rows,
  titles,
  rowClassNames,
}: {
  title: string;
  head: string[];
  rows: ReactNode[][];
  /** Tooltip cho cột đầu. */
  titles?: string[];
  rowClassNames?: (string | undefined)[];
}) {
  return (
    <div>
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-fg-3">{title}</h3>
      {rows.length === 0 ? (
        <p className="text-sm text-fg-3">{t("Không có dữ liệu.")}</p>
      ) : (
        <div className="overflow-hidden rounded-xl border border-line">
          <table className="w-full table-fixed text-left text-xs">
            <thead className="bg-subtle/75 text-fg-2">
              <tr>
                {head.map((h, i) => (
                  <th
                    key={h}
                    className={`whitespace-nowrap px-3 py-2 font-medium ${i > 0 ? "text-right" : ""} ${
                      i === 0 ? "w-auto" : i === 1 ? "w-[3.25rem]" : i === head.length - 1 ? "w-[5.75rem]" : "w-[6.25rem]"
                    }`}
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i} className={`border-t border-line transition-colors hover:bg-subtle/40 ${rowClassNames?.[i] ?? ""}`}>
                  {r.map((c, j) => (
                    <td
                      key={j}
                      className={`px-3 py-2 ${
                        j > 0
                          ? "whitespace-nowrap text-right tabular-nums text-fg-2"
                          : "truncate text-fg"
                      }`}
                      title={j === 0 && titles ? titles[i] : typeof c === "string" ? c : undefined}
                    >
                      {c}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function BackupSection() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const backups = useQuery({ queryKey: ["backups"], queryFn: api.listBackups });
  const [busy, setBusy] = useState<"backup" | "import" | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const backup = async () => {
    setBusy("backup");
    try {
      const r = await api.createBackup();
      toast(t("Đã sao lưu: {name}", { name: r.name }));
      await backups.refetch();
      window.location.href = api.backupUrl(r.name);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(null);
    }
  };

  const importFile = async (file: File | undefined) => {
    if (!file) return;
    setBusy("import");
    try {
      const r = await api.importNotebook(file);
      await qc.invalidateQueries({ queryKey: keys.notebooks });
      toast(t("Đã nhập notebook"));
      navigate(`/notebook/${r.notebook_id}`);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(null);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const fmtSize = (n: number) =>
    `${fmtNum(n / 1024 / 1024, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} MB`;

  const remove = async (name?: string) => {
    const all = name === undefined;
    const count = backups.data?.backups.length ?? 0;
    const ok = await askConfirm({
      title: all ? t("Xoá cả {n} bản sao lưu?", { n: count }) : t("Xoá bản sao lưu này?"),
      message: all
        ? t("Lỡ hỏng dữ liệu hay cập nhật lỗi thì sẽ không còn bản nào để khôi phục. Muốn giữ thì tải về máy trước.")
        : t("Xoá \"{name}\". Muốn giữ thì tải về máy trước.", { name }),
      confirmLabel: all ? t("Xoá tất cả") : t("Xoá"),
      danger: true,
    });
    if (!ok) return;
    try {
      const r = all ? await api.deleteAllBackups() : await api.deleteBackup(name);
      toast(t("Đã xoá, giải phóng {size}", { size: fmtSize(r.freed_bytes) }));
      qc.setQueryData(["backups"], (old: { folder: string } | undefined) => old && { ...old, backups: r.backups });
      void qc.invalidateQueries({ queryKey: ["storage"] });
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <section className="rb-card rounded-2xl border border-line bg-surface p-5 sm:p-6">
      <h2 className="flex items-center gap-2 font-serif text-[19px] font-medium tracking-tight text-fg">
        <Archive className="size-5 text-accent-text" /> {t("Sao lưu")}
      </h2>
      <p className="mt-1.5 text-sm leading-relaxed text-fg-2">
        {tr(
          "Sao lưu toàn bộ dữ liệu (mọi notebook, nguồn, chat, ghi chú, file đã tải lên) thành một file .zip. Muốn chuyển một notebook sang máy khác: mở notebook, bấm <b>Tuỳ chỉnh → Xuất .zip</b> (góc trên bên phải), rồi nhập file .zip đó ở đây trên máy kia.",
          { b: (c) => <b className="font-medium text-fg">{c}</b> },
        )}
      </p>
      <div className="mt-4 flex flex-wrap gap-2.5">
        <Button variant="primary" onClick={backup} disabled={busy !== null}>
          {busy === "backup" ? <Loader2 className="size-4 animate-spin" /> : <Download className="size-4" />} {t("Sao lưu ngay")}
        </Button>
        <Button onClick={() => fileRef.current?.click()} disabled={busy !== null}>
          {busy === "import" ? <Loader2 className="size-4 animate-spin" /> : <FileUp className="size-4" />} {t("Nhập notebook (.zip)")}
        </Button>
        <input ref={fileRef} type="file" accept=".zip" className="hidden" onChange={(e) => void importFile(e.target.files?.[0])} />
      </div>
      {backups.data && backups.data.backups.length > 0 && (
        <div className="mt-5">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-fg-3">{t("Bản sao lưu gần đây")}</h3>
            <button
              type="button"
              onClick={() => void remove()}
              className="cursor-pointer rounded-lg px-2 py-1 text-xs font-medium text-fg-3 transition hover:bg-danger-soft hover:text-danger"
            >
              {t("Xoá tất cả")}
            </button>
          </div>
          <ul className="divide-y divide-line rounded-xl border border-line text-sm">
            {backups.data.backups.map((b) => (
              <li key={b.name} className="flex items-center gap-2 px-3.5 py-2.5 transition-colors hover:bg-subtle/40">
                <span className="min-w-0 flex-1 truncate font-mono text-xs text-fg" title={b.name}>{b.name}</span>
                {b.auto && (
                  <span
                    className="shrink-0 rounded-md bg-subtle px-1.5 py-px text-[11px] text-fg-2"
                    title={t("Tự sao lưu dữ liệu ngay trước khi chạy bản mới")}
                  >
                    {b.to_version ? t("Trước bản {version}", { version: b.to_version }) : t("Tự động")}
                  </span>
                )}
                <span className="shrink-0 tabular-nums text-xs text-fg-3">{fmtSize(b.size_bytes)}</span>
                <a
                  href={api.backupUrl(b.name)}
                  className="shrink-0 rounded-lg p-1.5 text-fg-3 transition hover:bg-subtle hover:text-fg"
                  aria-label={t("Tải {name}", { name: b.name })}
                  title={t("Tải về")}
                >
                  <Download className="size-4" />
                </a>
                <button
                  type="button"
                  onClick={() => void remove(b.name)}
                  className="shrink-0 cursor-pointer rounded-lg p-1.5 text-fg-3 transition hover:bg-danger-soft hover:text-danger"
                  aria-label={t("Xoá {name}", { name: b.name })}
                  title={t("Xoá")}
                >
                  <Trash2 className="size-4" />
                </button>
              </li>
            ))}
          </ul>
          <p className="mt-2.5 text-xs text-fg-3">
            {tr(
              "Giữ 10 bản bấm tay gần nhất và 3 bản tự sao lưu trước mỗi lần cập nhật (bản tự động chỉ gồm dữ liệu sổ tay, không gồm file đã tải lên). Bản sao lưu nằm ở {folder}. Muốn khôi phục: tắt ResearchBook, đổi tên thư mục dữ liệu cũ, giải nén bản sao lưu vào một thư mục dữ liệu mới cùng tên, rồi mở lại ResearchBook.",
              { folder: <code className="rounded bg-subtle px-1 py-0.5 font-mono text-[11px] text-fg-2">{backups.data.folder}</code> },
            )}
          </p>
        </div>
      )}
      {backups.isError && (
        <p className="mt-3 text-sm text-danger">
          {t("Không tải được danh sách sao lưu: {error}", { error: backups.error.message })}
        </p>
      )}
    </section>
  );
}
