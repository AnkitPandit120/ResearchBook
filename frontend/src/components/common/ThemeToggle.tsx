import { Check, ChevronDown, Monitor, Moon, Sun } from "lucide-react";
import { useTheme, type ThemeChoice } from "../../lib/theme";
import { N, t } from "../../i18n";
import { Popover } from "./Popover";

export const THEME_OPTIONS: { key: ThemeChoice; label: string; title: string; icon: typeof Sun }[] = [
  { key: "light", label: N("Sáng"), title: N("Giao diện sáng (giấy ngà)"), icon: Sun },
  { key: "dark", label: N("Tối"), title: N("Giao diện tối (than ấm)"), icon: Moon },
  { key: "system", label: N("Thiết bị"), title: N("Theo giao diện của thiết bị (tự đổi khi thiết bị đổi sáng/tối)"), icon: Monitor },
];

/**
 * Chọn giao diện gọn trong một nút: bấm mở menu Sáng / Tối / Thiết bị.
 * "Thiết bị" = theo cài đặt sáng/tối của hệ điều hành và tự đổi theo.
 */
export function ThemeToggle() {
  const [choice, setChoice] = useTheme();
  const current = THEME_OPTIONS.find((o) => o.key === choice) ?? THEME_OPTIONS[2];
  const CurrentIcon = current.icon;

  return (
    <Popover
      align="right"
      side="bottom"
      trigger={(open, toggle) => (
        <button
          type="button"
          onClick={toggle}
          aria-haspopup="menu"
          aria-expanded={open}
          aria-label={t("Giao diện: {name}", { name: t(current.label) })}
          title={t("Giao diện: {name}", { name: t(current.label) })}
          className={`inline-flex h-8 shrink-0 cursor-pointer items-center gap-1 rounded-xl border px-2 text-fg-2 transition ${
            open
              ? "border-line-strong bg-subtle text-fg"
              : "border-line bg-surface/80 hover:border-line-strong hover:bg-subtle hover:text-fg"
          }`}
        >
          <CurrentIcon className="size-4 text-accent-text" />
          <ChevronDown className={`size-3 text-fg-3 transition-transform max-sm:hidden ${open ? "rotate-180" : ""}`} />
        </button>
      )}
    >
      {(close) => (
        <div className="w-44" role="none">
          <div className="px-2.5 pb-1 pt-1 text-[10.5px] font-semibold uppercase tracking-wider text-fg-3">{t("Giao diện")}</div>
          {THEME_OPTIONS.map(({ key, label, title, icon: Icon }) => {
            const on = choice === key;
            return (
              <button
                key={key}
                type="button"
                role="menuitemradio"
                aria-checked={on}
                title={t(title)}
                onClick={() => {
                  setChoice(key);
                  close();
                }}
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
        </div>
      )}
    </Popover>
  );
}
