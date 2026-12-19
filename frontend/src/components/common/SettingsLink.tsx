import { Link, useLocation } from "react-router-dom";
import { Settings } from "lucide-react";
import { t } from "../../i18n";

/** Trạng thái gửi kèm khi mở Cài đặt: nút quay lại đưa về đúng trang vừa mở (notebook hoặc trang đầu). */
export function useSettingsFrom(): { from: string } {
  const location = useLocation();
  return { from: location.pathname + location.search };
}

/** Nút bánh răng mở trang Cài đặt (AI & API key, Chi phí & sao lưu). */
export function SettingsLink() {
  const state = useSettingsFrom();
  return (
    <Link
      to="/settings"
      state={state}
      aria-label={t("Cài đặt")}
      title={t("Cài đặt: API key, model, chi phí & sao lưu")}
      className="group inline-flex size-8 shrink-0 items-center justify-center rounded-xl border border-line bg-surface/80 text-fg-2 transition hover:border-line-strong hover:bg-subtle hover:text-fg"
    >
      <Settings className="size-4 transition-transform duration-300 group-hover:rotate-45" />
    </Link>
  );
}
