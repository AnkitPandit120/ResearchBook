import { useEffect, useState } from "react";
import type { BudgetStatus } from "../../api/types";
import { locale, t } from "../../i18n";
import { formatUsd } from "../../lib/cost";
import { formatTokens } from "../../lib/models";

/**
 * Thanh hạn mức sử dụng (0 - 100%): xanh < 60%, vàng 60 - 89%, đỏ từ 90%.
 * Dùng chung cho Cài đặt → Chi phí & sao lưu và menu "Tuỳ chỉnh → Hạn mức sử dụng" của notebook.
 *
 * "Hôm nay" đặt lại lúc 0:00 giờ Việt Nam (GMT+7); "Tháng này" luôn tính từ ngày 1 và đặt lại lúc 0:00
 * ngày 1 tháng sau. Thời điểm đặt lại do máy chủ tính (day_resets_at / month_resets_at).
 */

export type QuotaTone = "ok" | "warn" | "danger";

export function quotaTone(ratio: number): QuotaTone {
  return ratio >= 0.9 ? "danger" : ratio >= 0.6 ? "warn" : "ok";
}

const TONE = {
  ok: { bar: "bg-ok", text: "text-ok" },
  warn: { bar: "bg-warn", text: "text-warn" },
  danger: { bar: "bg-danger", text: "text-danger" },
} as const;

/** Thời gian còn lại tới mốc (ms) -> "05:12:09" hoặc "12 ngày 05:12". */
export function formatCountdown(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const d = Math.floor(s / 86_400);
  const hh = String(Math.floor((s % 86_400) / 3600)).padStart(2, "0");
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return d > 0 ? t("{n} ngày {time}", { n: d, time: `${hh}:${mm}` }) : `${hh}:${mm}:${ss}`;
}

/** Giờ hiện tại, cập nhật mỗi giây (chỉ khi component đang hiện). */
export function useNow(active = true): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  return now;
}

/** Hết mốc đặt lại (vd. qua 0:00) thì gọi onReset một lần để tải lại số liệu mới. */
export function useResetWatcher(budget: BudgetStatus | undefined, now: number, onReset: () => void) {
  const next = Math.min(
    budget?.day_resets_at ? Date.parse(budget.day_resets_at) : Infinity,
    budget?.month_resets_at ? Date.parse(budget.month_resets_at) : Infinity,
  );
  const due = Number.isFinite(next) && now >= next;
  useEffect(() => {
    if (due) onReset();
  }, [due]); // chỉ chạy lại khi vừa qua mốc
}

export interface QuotaBarProps {
  label: string;
  used: number;
  limit: number;
  unit: "usd" | "tokens";
  resetsAt?: string | null;
  now: number;
  /** "lg" cho trang Cài đặt, "sm" cho menu của notebook. */
  size?: "sm" | "lg";
}

const fmt = (v: number, unit: "usd" | "tokens") =>
  unit === "usd" ? formatUsd(v) || "$0" : t("{size} token", { size: formatTokens(Math.round(v)) });

export function QuotaBar({ label, used, limit, unit, resetsAt, now, size = "sm" }: QuotaBarProps) {
  const on = limit > 0;
  const ratio = on ? used / limit : 0;
  const pct = Math.min(100, Math.floor(ratio * 100));
  const tone = TONE[quotaTone(ratio)];
  const reset = resetsAt ? Date.parse(resetsAt) - now : null;
  const lg = size === "lg";
  return (
    <div className={lg ? "rounded-xl border border-line/80 bg-subtle/45 p-3.5" : ""}>
      <div className={`flex items-baseline justify-between gap-2 ${lg ? "text-sm" : "text-[12.5px]"}`}>
        <span className="text-fg-2">{label}</span>
        <span className="min-w-0 truncate text-right">
          <span className={`tabular-nums text-fg ${lg ? "font-serif text-xl font-medium" : "font-medium"}`}>
            {fmt(used, unit)}
          </span>
          <span className="text-xs text-fg-3"> {on ? `/ ${fmt(limit, unit)}` : t("· không giới hạn")}</span>
        </span>
      </div>
      {on && (
        <>
          <div
            className={`overflow-hidden rounded-full bg-muted ${lg ? "mt-2.5 h-1.5" : "mt-1.5 h-1.5"}`}
            role="meter"
            aria-valuenow={pct}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label={`${label}: ${pct}%`}
          >
            <div
              className={`h-full rounded-full transition-[width,background-color] duration-500 ${tone.bar}`}
              style={{ width: `${Math.max(pct, used > 0 ? 2 : 0)}%` }}
            />
          </div>
          <div className="mt-1 flex items-center justify-between gap-2 text-[11px] tabular-nums">
            <span className={`font-semibold ${tone.text}`}>{pct}%</span>
            {reset != null && (
              <span className="text-fg-3" title={t("Đặt lại lúc {time}", { time: new Date(Date.parse(resetsAt!)).toLocaleString(locale()) })}>
                {t("Đặt lại sau {time}", { time: formatCountdown(reset) })}
              </span>
            )}
          </div>
        </>
      )}
    </div>
  );
}

/** Có hạn mức nào đang bật không (USD của hãng chính chủ hoặc token của Custom Provider). */
export function hasAnyQuota(b: BudgetStatus): boolean {
  return b.daily_limit > 0 || b.monthly_limit > 0 || (b.token_daily_limit ?? 0) > 0 || (b.token_monthly_limit ?? 0) > 0;
}

/** Nhóm thanh quota: "Chính chủ (USD)" và "Custom Provider (token)", mỗi nhóm hôm nay + tháng này. */
export function QuotaGroups({ budget, now, size = "sm" }: { budget: BudgetStatus; now: number; size?: "sm" | "lg" }) {
  const usdOn = budget.daily_limit > 0 || budget.monthly_limit > 0;
  const tokOn = (budget.token_daily_limit ?? 0) > 0 || (budget.token_monthly_limit ?? 0) > 0;
  const groups = [
    usdOn && {
      key: "usd",
      title: t("Nhà cung cấp tích hợp sẵn · USD"),
      rows: [
        budget.daily_limit > 0 && { label: t("Hôm nay"), used: budget.today_usd, limit: budget.daily_limit, resets: budget.day_resets_at },
        budget.monthly_limit > 0 && { label: t("Tháng này"), used: budget.month_usd, limit: budget.monthly_limit, resets: budget.month_resets_at },
      ],
      unit: "usd" as const,
    },
    tokOn && {
      key: "tokens",
      title: t("Custom Provider · token"),
      rows: [
        (budget.token_daily_limit ?? 0) > 0 && {
          label: t("Hôm nay"),
          used: budget.today_tokens ?? 0,
          limit: budget.token_daily_limit ?? 0,
          resets: budget.day_resets_at,
        },
        (budget.token_monthly_limit ?? 0) > 0 && {
          label: t("Tháng này"),
          used: budget.month_tokens ?? 0,
          limit: budget.token_monthly_limit ?? 0,
          resets: budget.month_resets_at,
        },
      ],
      unit: "tokens" as const,
    },
  ].filter(Boolean) as {
    key: string;
    title: string;
    unit: "usd" | "tokens";
    rows: (false | { label: string; used: number; limit: number; resets?: string | null })[];
  }[];

  return (
    <div className="space-y-3">
      {groups.map((g) => (
        <div key={g.key}>
          <div className="mb-1.5 text-[10.5px] font-semibold uppercase tracking-wider text-fg-3">{g.title}</div>
          <div className="space-y-2.5">
            {g.rows.filter(Boolean).map((r) => {
              const row = r as { label: string; used: number; limit: number; resets?: string | null };
              return (
                <QuotaBar
                  key={row.label}
                  label={row.label}
                  used={row.used}
                  limit={row.limit}
                  unit={g.unit}
                  resetsAt={row.resets}
                  now={now}
                  size={size}
                />
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}
