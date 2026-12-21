import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import {
  AlignLeft,
  Check,
  ChevronDown,
  FileDown,
  Gauge,
  KeyRound,
  Languages,
  LockKeyhole,
  SlidersHorizontal,
  Trash2,
  Type,
} from "lucide-react";
import { api } from "../../api/client";
import { keys, useBudget, useDeleteNotebook } from "../../api/hooks";
import type { BudgetStatus, Notebook } from "../../api/types";
import { t } from "../../i18n";
import { nbTitle } from "../../lib/notebookTitle";
import { FONT_OPTIONS, useFont } from "../../lib/font";
import { useTheme } from "../../lib/theme";
import { Popover } from "./Popover";
import { QuotaGroups, hasAnyQuota, quotaTone, useNow, useResetWatcher } from "./QuotaBars";
import { useSettingsFrom } from "./SettingsLink";
import { THEME_OPTIONS } from "./ThemeToggle";
import { askConfirm, toast } from "./ui";
import { lockNotebookNow } from "../notebook/lock";
import {
  ANSWER_LANGS,
  AnswerLangDialog,
  AnswerLangIcon,
  DescriptionDialog,
  PasswordDialog,
} from "../notebook/NotebookSettingsDialogs";

/**
 * Nút "Tuỳ chỉnh" trên thanh đầu trang notebook: gom Mô tả, Mật khẩu (đặt / đổi / gỡ, khoá ngay), Ngôn ngữ
 * trả lời, Xuất .zip, Hạn mức sử dụng (khi đã bật hạn mức ngày/tháng), giao diện Sáng/Tối/Thiết bị, Font chữ và Xoá
 * notebook (có hộp xác nhận) vào một menu cho gọn.
 */
export function NotebookMenu({ nb }: { nb: Notebook }) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const remove = useDeleteNotebook();
  const [theme, setTheme] = useTheme();
  const [dialog, setDialog] = useState<"password" | "description" | "answerLang" | null>(null);

  const lockNow = async () => {
    navigate("/");
    await lockNotebookNow(qc, nb.id);
    toast(t("Đã khoá “{title}”", { title: nbTitle(nb.title) }));
  };

  const exportZip = () => {
    const a = document.createElement("a");
    a.href = api.notebookExportUrl(nb.id);
    a.download = "";
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  const deleteNotebook = async () => {
    const ok = await askConfirm({
      title: t("Xoá notebook này?"),
      message: t("“{title}” cùng toàn bộ {n} nguồn, cuộc trò chuyện và ghi chú bên trong sẽ bị xoá vĩnh viễn, không khôi phục được. Muốn giữ bản sao, hãy “Xuất .zip” trước.", { title: nbTitle(nb.title), n: nb.source_count }),
      confirmLabel: t("Xoá vĩnh viễn"),
      danger: true,
    });
    if (!ok) return;
    remove.mutate(nb.id, {
      onSuccess: () => {
        toast(t("Đã xoá “{title}”", { title: nbTitle(nb.title) }));
        navigate("/", { replace: true });
      },
      onError: (e) => toast(e.message, "error"),
    });
  };

  const item =
    "flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] text-fg transition hover:bg-subtle";

  return (
    <>
    <Popover
      align="right"
      side="bottom"
      trigger={(open, toggle) => (
        <button
          type="button"
          onClick={toggle}
          aria-haspopup="menu"
          aria-expanded={open}
          title={t("Tuỳ chỉnh: mô tả, mật khẩu, xuất .zip, hạn mức sử dụng, giao diện, font chữ, xoá notebook")}
          className={`inline-flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-xl border px-2.5 text-xs font-medium transition ${
            open
              ? "border-line-strong bg-subtle text-fg"
              : "border-line bg-surface/85 text-fg-2 hover:border-line-strong hover:bg-subtle hover:text-fg"
          }`}
        >
          <SlidersHorizontal className="size-3.5 text-accent-text" />
          <span className="max-sm:hidden">{t("Tuỳ chỉnh||menu notebook")}</span>
        </button>
      )}
    >
      {(close) => (
        <div className="w-72">
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              close();
              setDialog("description");
            }}
            className={item}
          >
            <AlignLeft className="size-4 text-fg-3" />
            <span className="flex-1">{t("Mô tả notebook")}</span>
            <span className="text-xs text-fg-3">{nb.description ? t("Sửa") : t("Thêm")}</span>
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              close();
              setDialog("password");
            }}
            className={item}
          >
            <KeyRound className="size-4 text-fg-3" />
            <span className="flex-1">{nb.has_password ? t("Đổi / gỡ mật khẩu") : t("Đặt mật khẩu")}</span>
            {nb.has_password && (
              <span className="rounded-md bg-ok-soft px-1.5 py-0.5 text-[10.5px] font-semibold text-ok">{t("Đang bật")}</span>
            )}
          </button>
          {nb.has_password && (
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                close();
                void lockNow();
              }}
              title={t("Khoá lại ngay và về trang đầu; mở lại phải nhập mật khẩu")}
              className={item}
            >
              <LockKeyhole className="size-4 text-fg-3" /> {t("Khoá ngay")}
            </button>
          )}
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              close();
              setDialog("answerLang");
            }}
            className={item}
          >
            <Languages className="size-4 text-fg-3" />
            <span className="flex-1">{t("Ngôn ngữ trả lời")}</span>
            <span className="flex items-center gap-1.5 text-xs text-fg-3">
              {(nb.answer_lang ?? "auto") !== "auto" && <AnswerLangIcon lang={nb.answer_lang ?? "auto"} className="h-3 w-[18px]" />}
              {t(ANSWER_LANGS.find((o) => o.key === (nb.answer_lang ?? "auto"))?.label ?? ANSWER_LANGS[0].label)}
            </span>
          </button>
          <div className="my-1 border-t border-line" />
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              close();
              exportZip();
            }}
            title={t("Nguồn, chat, ghi chú; nhập lại ở Cài đặt → Chi phí & sao lưu")}
            className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] text-fg transition hover:bg-subtle"
          >
            <FileDown className="size-4 text-fg-3" /> {t("Xuất .zip")}
          </button>

          <UsageQuotaSection onNavigate={close} />

          <div className="my-1 border-t border-line" />
          <div className="px-2.5 pb-1 pt-1.5 text-[10.5px] font-semibold uppercase tracking-wider text-fg-3">{t("Giao diện")}</div>
          {THEME_OPTIONS.map(({ key, label, title, icon: Icon }) => {
            const on = theme === key;
            return (
              <button
                key={key}
                type="button"
                role="menuitemradio"
                aria-checked={on}
                onClick={() => setTheme(key)}
                title={t(title)}
                className={`flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-left text-[13px] transition ${
                  on ? "bg-accent-soft/60 font-medium text-fg" : "text-fg-2 hover:bg-subtle hover:text-fg"
                }`}
              >
                <Icon className={`size-4 ${on ? "text-accent-text" : "text-fg-3"}`} />
                <span className="flex-1">{t(label)}</span>
                {on && <Check className="size-3.5 text-accent-text" />}
              </button>
            );
          })}

          <FontSection />

          <div className="my-1 border-t border-line" />
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              close();
              void deleteNotebook();
            }}
            disabled={remove.isPending}
            className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] text-danger transition hover:bg-danger-soft disabled:opacity-50"
          >
            <Trash2 className="size-4" /> {t("Xoá notebook")}
          </button>
        </div>
      )}
    </Popover>
    {dialog === "password" && <PasswordDialog nb={nb} onClose={() => setDialog(null)} />}
    {dialog === "description" && <DescriptionDialog nb={nb} onClose={() => setDialog(null)} />}
    {dialog === "answerLang" && <AnswerLangDialog nb={nb} onClose={() => setDialog(null)} />}
    </>
  );
}

/** Mức dùng cao nhất trong các hạn mức đang bật (để tô màu biểu tượng khi thu gọn). */
function maxRatio(b: BudgetStatus): number {
  const r: number[] = [];
  if (b.daily_limit > 0) r.push(b.today_usd / b.daily_limit);
  if (b.monthly_limit > 0) r.push(b.month_usd / b.monthly_limit);
  if ((b.token_daily_limit ?? 0) > 0) r.push((b.today_tokens ?? 0) / (b.token_daily_limit ?? 1));
  if ((b.token_monthly_limit ?? 0) > 0) r.push((b.month_tokens ?? 0) / (b.token_monthly_limit ?? 1));
  return Math.max(0, ...r);
}

const TONE_TEXT = { ok: "text-ok", warn: "text-warn", danger: "text-danger" } as const;

/**
 * "Hạn mức sử dụng": chỉ hiện khi đã bật hạn mức ngày hoặc tháng (USD hoặc token). Bấm để mở/thu
 * thanh quota 0 - 100% (xanh - vàng - đỏ) kèm đồng hồ đếm ngược tới lúc đặt lại.
 */
function UsageQuotaSection({ onNavigate }: { onNavigate: () => void }) {
  const qc = useQueryClient();
  const budget = useBudget();
  const settingsFrom = useSettingsFrom();
  const [open, setOpen] = useState(true);
  const now = useNow(open);
  useResetWatcher(budget.data, now, () => void qc.invalidateQueries({ queryKey: keys.budget }));

  const b = budget.data;
  if (!b || !hasAnyQuota(b)) return null;
  const ratio = maxRatio(b);
  const pct = Math.min(100, Math.floor(ratio * 100));
  const tone = TONE_TEXT[quotaTone(ratio)];

  return (
    <>
      <div className="my-1 border-t border-line" />
      <button
        type="button"
        aria-expanded={open}
        aria-controls="nb-usage-quota"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] text-fg transition hover:bg-subtle"
      >
        <Gauge className={`size-4 ${tone}`} />
        <span className="flex-1">{t("Hạn mức sử dụng")}</span>
        <span className={`text-xs font-semibold tabular-nums ${tone}`}>{pct}%</span>
        <ChevronDown className={`size-3.5 text-fg-3 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div id="nb-usage-quota" className="px-2.5 pb-2 pt-1">
          <QuotaGroups budget={b} now={now} />
          <Link
            to="/settings?tab=usage"
            state={settingsFrom}
            onClick={onNavigate}
            className="mt-2.5 inline-block text-xs font-medium text-accent-text hover:underline"
          >
            {t("Đổi hạn mức trong Cài đặt")}
          </Link>
        </div>
      )}
    </>
  );
}

/**
 * "Font chữ": thu gọn thành một dòng (hiện font đang dùng), bấm để mở 6 lựa chọn. Mỗi lựa chọn hiện
 * mẫu chữ có dấu tiếng Việt bằng chính font đó để dễ so sánh.
 */
function FontSection() {
  const [font, setFont] = useFont();
  const [open, setOpen] = useState(false);
  const current = FONT_OPTIONS.find((o) => o.key === font) ?? FONT_OPTIONS[0];
  return (
    <>
      <div className="my-1 border-t border-line" />
      <button
        type="button"
        aria-expanded={open}
        aria-controls="nb-font-options"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] text-fg transition hover:bg-subtle"
      >
        <Type className="size-4 text-fg-3" />
        <span className="flex-1">{t("Font chữ")}</span>
        <span className="max-w-[7.5rem] truncate text-xs text-fg-3">{t(current.label)}</span>
        <ChevronDown className={`size-3.5 text-fg-3 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div id="nb-font-options" role="radiogroup" aria-label={t("Font chữ")} className="space-y-0.5 pb-1">
          {FONT_OPTIONS.map((o) => {
            const on = font === o.key;
            return (
              <button
                key={o.key}
                type="button"
                role="menuitemradio"
                aria-checked={on}
                onClick={() => setFont(o.key)}
                title={t(o.hint)}
                className={`flex w-full cursor-pointer items-start gap-2.5 rounded-lg px-2.5 py-1.5 text-left transition ${
                  on ? "bg-accent-soft/60" : "hover:bg-subtle"
                }`}
              >
                <span className="min-w-0 flex-1">
                  <span className={`block text-[13px] ${on ? "font-medium text-fg" : "text-fg-2"}`}>{t(o.label)}</span>
                  <span className="block truncate text-[12.5px] text-fg-3" style={{ fontFamily: o.sample }}>
                    {t("Tiếng Việt: Ổ bánh mì đặc ruột")}
                  </span>
                </span>
                {on && <Check className="mt-0.5 size-3.5 shrink-0 text-accent-text" />}
              </button>
            );
          })}
        </div>
      )}
    </>
  );
}
