import { Check, ChevronDown } from "lucide-react";
import { Flag } from "../../i18n/flags";
import { LANGS, langInfo, setLang, t, useLang, type Lang } from "../../i18n";
import { Popover } from "./Popover";
import { toast } from "./ui";

/**
 * Chọn ngôn ngữ giao diện: nút cờ ở thanh trên cùng, bấm mở menu 6 ngôn ngữ (tên viết bằng chính
 * ngôn ngữ đó để người nước ngoài nhận ra). Mặc định theo trình duyệt; lựa chọn lưu trong trình duyệt.
 */
export function LanguagePicker({ align = "right" }: { align?: "left" | "right" }) {
  const lang = useLang();
  const current = langInfo(lang);
  // Luôn kèm chữ "Language" để người không đọc được tiếng Việt vẫn tìm ra nút này.
  const label = lang === "en" ? "Language" : `${t("Ngôn ngữ")} · Language`;

  const choose = async (code: Lang) => {
    try {
      await setLang(code);
    } catch {
      toast(t("Không tải được bản dịch. Hãy tải lại trang rồi thử lại."), "error");
    }
  };

  return (
    <Popover
      align={align}
      side="bottom"
      trigger={(open, toggle) => (
        <button
          type="button"
          onClick={toggle}
          aria-haspopup="menu"
          aria-expanded={open}
          aria-label={`${label}: ${current.name}`}
          title={`${label}: ${current.name}`}
          className={`inline-flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-xl border px-2 text-fg-2 transition ${
            open
              ? "border-line-strong bg-subtle text-fg"
              : "border-line bg-surface/80 hover:border-line-strong hover:bg-subtle hover:text-fg"
          }`}
        >
          <Flag lang={lang} />
          <ChevronDown className={`size-3 text-fg-3 transition-transform max-sm:hidden ${open ? "rotate-180" : ""}`} />
        </button>
      )}
    >
      {(close) => (
        <div className="w-48" role="none">
          <div className="px-2.5 pb-1 pt-1 text-[10.5px] font-semibold uppercase tracking-wider text-fg-3">{label}</div>
          {LANGS.map(({ code, name }) => {
            const on = lang === code;
            return (
              <button
                key={code}
                type="button"
                role="menuitemradio"
                aria-checked={on}
                lang={code}
                onClick={() => {
                  close();
                  void choose(code);
                }}
                className={`flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-left text-[13px] transition ${
                  on ? "bg-accent-soft/60 font-medium text-fg" : "text-fg-2 hover:bg-subtle hover:text-fg"
                }`}
              >
                <Flag lang={code} />
                <span className="flex-1">{name}</span>
                {on && <Check className="size-3.5 text-accent-text" />}
              </button>
            );
          })}
        </div>
      )}
    </Popover>
  );
}
