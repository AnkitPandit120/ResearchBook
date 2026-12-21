import { Loader2, Wand2 } from "lucide-react";
import type { DeckThemeBase, DeckThemeId } from "../../api/types";
import { t } from "../../i18n";
import { DECK_PRESETS, DECK_THEME_IDS, DECK_THEME_LABELS, coverBackground, css } from "./deckTheme";

/**
 * Chọn giao diện Bản trình bày: ô xem nhanh (trang bìa thu nhỏ đúng màu) cho 4 mẫu + ô Tuỳ chỉnh. Dùng ở hộp thoại tạo
 * bản trình bày (ThemePickerField) và ở bản xem trước để đổi giao diện (PresentationView).
 */

function MiniCover({ id }: { id: DeckThemeBase }) {
  const th = DECK_PRESETS[id];
  const clean = th.base === "clean";
  return (
    <span aria-hidden className="relative block aspect-video w-full overflow-hidden rounded-[7px]" style={{ background: coverBackground(th) }}>
      {clean && <span className="absolute inset-y-0 right-0 w-[34%]" style={{ background: css(th.accent) }} />}
      {th.base === "midnight" && (
        <span className="absolute -right-[18%] -top-[45%] size-[80%] rounded-full" style={{ background: css(th.accent, 0.22) }} />
      )}
      {th.base === "vivid" && (
        <span className="absolute -right-[12%] -top-[30%] size-[70%] rounded-full" style={{ background: "rgba(255,255,255,0.14)" }} />
      )}
      {th.base === "editorial" && (
        <span className="absolute inset-x-[8%] top-[12%] h-[3px]" style={{ background: css(th.title) }} />
      )}
      <span className="absolute left-[8%] top-[24%] h-[3px] w-[10%] rounded-full" style={{ background: css(clean ? th.accent : th.base === "vivid" ? "FFFFFF" : th.accent) }} />
      <span className="absolute left-[8%] top-[40%] h-[9%] w-[46%] rounded-[2px]" style={{ background: css(th.cover_title, 0.92) }} />
      <span className="absolute left-[8%] top-[55%] h-[9%] w-[34%] rounded-[2px]" style={{ background: css(th.cover_title, 0.92) }} />
      <span className="absolute left-[8%] top-[72%] h-[5%] w-[24%] rounded-[2px]" style={{ background: css(th.cover_text, 0.8) }} />
    </span>
  );
}

export function ThemeSwatch({ id, selected, busy = false, onSelect }: {
  id: DeckThemeId;
  selected: boolean;
  busy?: boolean;
  onSelect: () => void;
}) {
  const { label, hint } = DECK_THEME_LABELS[id];
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      title={t(hint)}
      onClick={onSelect}
      className={`group flex min-w-0 cursor-pointer flex-col gap-1.5 rounded-xl border p-1.5 text-left transition ${
        selected ? "border-accent bg-accent-soft/55 ring-2 ring-accent/25" : "border-line hover:border-line-strong hover:bg-subtle/50"
      }`}
    >
      {id === "custom" ? (
        <span aria-hidden className="flex aspect-video w-full items-center justify-center rounded-[7px] border border-dashed border-line-strong bg-subtle/60 text-accent-text">
          <Wand2 className="size-4" />
        </span>
      ) : (
        <MiniCover id={id} />
      )}
      <span className={`flex items-center gap-1 truncate px-0.5 text-[12px] font-medium ${selected ? "text-accent-text" : "text-fg"}`}>
        {busy && <Loader2 className="size-3 shrink-0 animate-spin" />}
        <span className="truncate">{t(label)}</span>
      </span>
    </button>
  );
}

/** Ô chọn giao diện trong hộp thoại tạo Bản trình bày. */
export function ThemePickerField({ theme, onTheme, prompt, onPrompt, error }: {
  theme: DeckThemeId;
  onTheme: (id: DeckThemeId) => void;
  prompt: string;
  onPrompt: (v: string) => void;
  error?: string | null;
}) {
  return (
    <div className="space-y-2">
      <div role="radiogroup" aria-label={t("Giao diện slide")} className="grid grid-cols-3 gap-2 sm:grid-cols-5">
        {DECK_THEME_IDS.map((id) => (
          <ThemeSwatch key={id} id={id} selected={theme === id} onSelect={() => onTheme(id)} />
        ))}
      </div>
      <p className="px-0.5 text-xs leading-relaxed text-fg-3">{t(DECK_THEME_LABELS[theme].hint)}</p>
      {theme === "custom" && (
        <>
          <textarea
            id="studio-theme-prompt"
            rows={2}
            maxLength={600}
            value={prompt}
            onChange={(e) => onPrompt(e.target.value)}
            placeholder={t("Ví dụ: Tông xanh navy và vàng đồng, sang trọng, cho buổi bảo vệ luận văn.")}
            aria-label={t("Mô tả giao diện")}
            aria-invalid={!!error}
            className="w-full resize-y rounded-xl border border-line-strong/75 bg-surface px-3 py-2 text-[13px] leading-relaxed text-fg outline-none transition focus:border-accent focus:ring-3 focus:ring-accent-soft aria-[invalid=true]:border-danger"
          />
          {error && <p className="px-0.5 text-xs text-danger">{error}</p>}
        </>
      )}
    </div>
  );
}
