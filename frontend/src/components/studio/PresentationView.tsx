import { useEffect, useMemo, useState } from "react";
import {
  ChevronRight,
  Download,
  ExternalLink,
  Loader2,
  MessageSquareText,
  Palette,
  Presentation,
  Wand2,
  X,
} from "lucide-react";
import { api } from "../../api/client";
import { useNotebook } from "../../api/hooks";
import type { Citation, DeckThemeId, Note } from "../../api/types";
import { N, t } from "../../i18n";
import { AnswerMarkdown } from "../chat/MessageView";
import { CitationChip } from "../chat/CitationChip";
import { Popover } from "../common/Popover";
import { Button, toast } from "../common/ui";
import { DECK_THEME_IDS, DECK_THEME_LABELS, deckTheme } from "./deckTheme";
import { deckLayouts, parsePresentation, stripCites } from "./presentation";
import { ContentSlide, CoverSlide } from "./SlidePreview";
import { ThemeSwatch } from "./ThemePicker";

/**
 * Xem trước Bản trình bày (Studio → Bản trình bày): từng slide được vẽ đúng giao diện (theme) và bố cục như tệp .pptx
 * (SlidePreview.tsx), dưới mỗi slide là các trích dẫn [n] bấm được và ghi chú thuyết trình thu gọn được. Đổi giao diện
 * ngay tại đây trước khi tải về (Tuỳ chỉnh: nhập mô tả, AI thiết kế lại màu / phông). Tải về chỉ dạng .pptx.
 * Định dạng ghi chú: presentation.ts. Ghi chú không đúng dạng thì hiện như văn bản thường.
 */

/**
 * "Mở bằng…": sửa tiếp bản trình bày trên Google Slides hoặc Canva. Hai dịch vụ đều nhận tệp .pptx nhưng không đọc
 * được tệp nằm trên máy này, nên nút tải tệp về rồi mở trang của dịch vụ ở tab mới, kèm hướng dẫn tải lên (Google
 * Slides: biểu tượng thư mục → Tải lên, tự chuyển sang định dạng Slides; Canva: kéo tệp vào trang chủ hoặc Tạo thiết
 * kế → Nhập tệp).
 */
type OpenWithApp = "google" | "canva";
const OPEN_WITH: Record<OpenWithApp, { name: string; url: string; hint: string; steps: string }> = {
  google: {
    name: "Google Slides",
    url: "https://docs.google.com/presentation/",
    hint: N("Tải tệp .pptx rồi mở Google Slides để sửa tiếp"),
    steps: N(
      "Đã tải tệp PowerPoint về máy. Ở tab Google Slides vừa mở, bấm biểu tượng thư mục (Mở bộ chọn tệp) → Tải lên rồi chọn tệp vừa tải.",
    ),
  },
  canva: {
    name: "Canva",
    url: "https://www.canva.com/",
    hint: N("Tải tệp .pptx rồi mở Canva để sửa tiếp"),
    steps: N("Đã tải tệp PowerPoint về máy. Ở tab Canva vừa mở, kéo tệp vừa tải vào trang chủ, hoặc bấm Tạo thiết kế → Nhập tệp."),
  },
};

function OpenWith({ onPick }: { onPick: (app: OpenWithApp) => void }) {
  return (
    <Popover
      align="left"
      side="bottom"
      trigger={(open, toggle) => (
        <Button size="sm" variant="ghost" onClick={toggle} aria-haspopup="menu" aria-expanded={open}>
          <ExternalLink className="size-3.5" /> {t("Mở bằng…")}
        </Button>
      )}
    >
      {(close) => (
        <div className="w-72" role="menu">
          {(Object.keys(OPEN_WITH) as OpenWithApp[]).map((app) => (
            <button
              key={app}
              type="button"
              role="menuitem"
              onClick={() => {
                close();
                onPick(app);
              }}
              className="flex w-full cursor-pointer flex-col items-start rounded-lg px-2.5 py-1.5 text-left transition hover:bg-subtle"
            >
              <span className="text-[13px] font-medium text-fg">{OPEN_WITH[app].name}</span>
              <span className="text-[11px] leading-snug text-fg-3">{t(OPEN_WITH[app].hint)}</span>
            </button>
          ))}
        </div>
      )}
    </Popover>
  );
}

/** Ngày trên trang bìa, cùng kiểu với tệp .pptx (pptx_export._date_label). */
function dateLabel(iso: string, lang: string | undefined): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const dd = String(d.getDate()).padStart(2, "0");
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  if (lang === "en") return new Intl.DateTimeFormat("en-US", { dateStyle: "long" }).format(d);
  if (lang === "zh") return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`;
  if (lang === "de") return `${d.getDate()}.${mm}.${d.getFullYear()}`;
  return `${dd}/${mm}/${d.getFullYear()}`;
}

export function PresentationView({
  note,
  content,
  citations,
  onCite,
  onDownload,
  onChanged,
  expanded = false,
}: {
  note: Note;
  /** Nội dung đang hiện (có thể khác note.content khi người dùng vừa sửa mà chưa lưu). */
  content: string;
  citations: Citation[] | null;
  onCite?: (c: Citation) => void;
  onDownload: () => void;
  /** Giao diện đã đổi trên máy chủ: tải lại ghi chú. */
  onChanged: () => void;
  expanded?: boolean;
}) {
  const deck = useMemo(() => parsePresentation(content), [content]);
  const layouts = useMemo(() => (deck ? deckLayouts(deck.slides) : []), [deck]);
  const notebook = useNotebook(note.notebook_id);
  const [notesOpen, setNotesOpen] = useState(false);
  const choice = note.meta?.deck_theme;
  const theme = deckTheme(choice);
  const [picking, setPicking] = useState(false);
  const [openedIn, setOpenedIn] = useState<OpenWithApp | null>(null);

  if (!deck) return <AnswerMarkdown content={content} citations={citations} onCite={onCite} />;
  const hasNotes = deck.slides.some((s) => s.notes);
  const deckTitle = deck.title || note.title.split(" · ")[0];
  const subtitle = [notebook.data?.title, dateLabel(note.created_at, note.meta?.lang)].filter((x): x is string => !!x);
  const byN = new Map((citations ?? []).map((c) => [c.n, c]));
  const current = (choice?.id ?? "clean") as DeckThemeId;

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-line bg-subtle/40 p-3.5">
        <div className="flex items-start gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-accent/20 bg-accent-soft/85 text-accent-text">
            <Presentation className="size-4" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-medium uppercase tracking-wider text-fg-3">
              {t("Bản trình bày · {n} slide", { n: deck.slides.length })} · {current === "custom" && theme.name ? theme.name : t(DECK_THEME_LABELS[current].label)}
            </p>
            <h3 className="mt-0.5 break-words font-serif text-[18px] font-medium leading-snug text-fg">
              {stripCites(deckTitle)[0].replace(/\*\*|__|`/g, "")}
            </h3>
          </div>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button size="sm" variant="primary" onClick={onDownload}>
            <Download className="size-3.5" /> {t("Tải về PowerPoint (.pptx)")}
          </Button>
          <OpenWith
            onPick={(app) => {
              // Dịch vụ web không đọc được tệp trên máy này: tải tệp về rồi mở trang của dịch vụ để người dùng tải lên.
              onDownload();
              window.open(OPEN_WITH[app].url, "_blank", "noopener,noreferrer");
              setOpenedIn(app);
            }}
          />
          <Button size="sm" variant="ghost" onClick={() => setPicking((v) => !v)} aria-expanded={picking}>
            <Palette className="size-3.5" /> {t("Đổi giao diện")}
          </Button>
          {hasNotes && (
            <Button size="sm" variant="ghost" onClick={() => setNotesOpen((v) => !v)} aria-pressed={notesOpen}>
              <MessageSquareText className="size-3.5" />
              {notesOpen ? t("Ẩn mọi ghi chú thuyết trình") : t("Hiện mọi ghi chú thuyết trình")}
            </Button>
          )}
        </div>
        {openedIn && (
          <div className="mt-3 flex items-start gap-2.5 rounded-xl border border-line bg-surface px-3.5 py-3 text-[12.5px] leading-relaxed text-fg-2">
            <ExternalLink className="mt-0.5 size-3.5 shrink-0 text-accent-text" aria-hidden />
            <div className="min-w-0 flex-1">
              <p>{t(OPEN_WITH[openedIn].steps)}</p>
              <p className="mt-0.5 text-fg-3">{t("Phông chữ mà dịch vụ đó không có sẽ được thay bằng phông gần giống.")}</p>
            </div>
            <button
              type="button"
              onClick={() => setOpenedIn(null)}
              aria-label={t("Đóng")}
              className="-mr-1 -mt-0.5 inline-flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-md text-fg-3 transition hover:bg-subtle hover:text-fg"
            >
              <X className="size-3.5" />
            </button>
          </div>
        )}
        {picking && <ThemeSwitcher note={note} onChanged={onChanged} />}
        {choice?.id === "custom" && choice.fallback && (
          <p className="mt-2.5 text-xs leading-relaxed text-warn">
            {t("AI chưa thiết kế được giao diện theo mô tả, đang dùng giao diện gần nhất. Bấm Đổi giao diện để thử lại.")}
          </p>
        )}
      </div>

      <ol className={`grid items-start gap-3 ${expanded ? "lg:grid-cols-2" : ""}`} aria-label={t("Các slide")}>
        <li className="min-w-0">
          <CoverSlide th={theme} title={deckTitle} subtitle={subtitle} label={t("Trang bìa")} />
          {deck.subtitle && (
            <div className="mt-1.5 px-1 [&_.prose-chat]:text-[12.5px] [&_.prose-chat]:leading-relaxed [&_.prose-chat]:text-fg-3">
              <AnswerMarkdown content={deck.subtitle} citations={citations} onCite={onCite} />
            </div>
          )}
        </li>
        {deck.slides.map((s, i) => {
          const l = layouts[i];
          return (
            <li key={s.n} className="min-w-0">
              <ContentSlide
                th={theme}
                layout={l.layout}
                title={stripCites(s.title)[0]}
                items={l.items}
                kicker={l.section ? stripCites(l.section)[0] : ""}
                number={s.n + 1}
                sectionNo={l.sectionNo}
                deckTitle={deckTitle}
                label={t("Slide {n}/{total}", { n: s.n, total: deck.slides.length })}
              />
              <SlideFooter
                n={s.n}
                notes={s.notes}
                cited={[...new Set([...stripCites(s.title)[1], ...l.cited])].map((n) => byN.get(n)).filter((c): c is Citation => !!c)}
                notesOpen={notesOpen}
                citations={citations}
                onCite={onCite}
              />
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function SlideFooter({ n, notes, cited, notesOpen, citations, onCite }: {
  n: number;
  notes: string;
  cited: Citation[];
  notesOpen: boolean;
  citations: Citation[] | null;
  onCite?: (c: Citation) => void;
}) {
  const [open, setOpen] = useState(notesOpen);
  // Nút "Hiện / Ẩn mọi ghi chú thuyết trình" áp cho mọi slide; sau đó vẫn mở / đóng từng slide được.
  useEffect(() => setOpen(notesOpen), [notesOpen]);
  if (!notes && !cited.length) return null;
  return (
    <div className="mt-1.5 px-0.5">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {notes && (
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            className="-ml-1 inline-flex cursor-pointer items-center gap-1 rounded-md px-1 py-0.5 text-[11.5px] font-medium text-fg-2 transition hover:bg-subtle hover:text-fg"
          >
            <ChevronRight className={`size-3.5 text-fg-3 transition-transform ${open ? "rotate-90" : ""}`} aria-hidden />
            {t("Ghi chú thuyết trình")}
          </button>
        )}
        {cited.length > 0 && (
          <span className="inline-flex flex-wrap items-center gap-1" aria-label={t("Nguồn của slide {n}", { n })}>
            {cited.map((c) => (
              <CitationChip key={c.n} c={c} onOpen={onCite} />
            ))}
          </span>
        )}
      </div>
      {open && notes && (
        <div className="mt-1 rounded-lg bg-subtle/50 px-3 py-2 [&_.prose-chat]:text-[13px] [&_.prose-chat]:leading-relaxed [&_.prose-chat]:text-fg-2">
          <AnswerMarkdown content={notes} citations={citations} onCite={onCite} />
        </div>
      )}
    </div>
  );
}

/** Đổi giao diện của bản trình bày đã tạo: 4 mẫu (đổi ngay) hoặc Tuỳ chỉnh (AI thiết kế theo mô tả). */
function ThemeSwitcher({ note, onChanged }: { note: Note; onChanged: () => void }) {
  const choice = note.meta?.deck_theme;
  const [selected, setSelected] = useState<DeckThemeId>(choice?.id ?? "clean");
  const [prompt, setPrompt] = useState(choice?.prompt ?? "");
  const [busy, setBusy] = useState<DeckThemeId | null>(null);

  const save = async (theme: DeckThemeId) => {
    setBusy(theme);
    try {
      await api.setDeckTheme(note.id, { theme, prompt: theme === "custom" ? prompt.trim() : null });
      onChanged();
      toast(theme === "custom" ? t("Đã thiết kế giao diện theo mô tả") : t("Đã đổi giao diện slide"));
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="mt-3 border-t border-line/70 pt-3">
      <div role="radiogroup" aria-label={t("Giao diện slide")} className="grid grid-cols-3 gap-2 sm:grid-cols-5">
        {DECK_THEME_IDS.map((id) => (
          <ThemeSwatch
            key={id}
            id={id}
            selected={selected === id}
            busy={busy === id}
            onSelect={() => {
              setSelected(id);
              if (id !== "custom" && id !== choice?.id) void save(id);
            }}
          />
        ))}
      </div>
      {selected === "custom" && (
        <div className="mt-2.5 flex flex-col gap-2 sm:flex-row sm:items-start">
          <textarea
            rows={2}
            maxLength={600}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder={t("Ví dụ: Tông xanh navy và vàng đồng, sang trọng, cho buổi bảo vệ luận văn.")}
            aria-label={t("Mô tả giao diện")}
            className="min-h-[3.25rem] flex-1 resize-y rounded-xl border border-line-strong/75 bg-surface px-3 py-2 text-[13px] leading-relaxed text-fg outline-none transition focus:border-accent focus:ring-3 focus:ring-accent-soft"
          />
          <Button
            size="sm"
            variant="primary"
            disabled={!prompt.trim() || busy !== null}
            onClick={() => void save("custom")}
          >
            {busy === "custom" ? <Loader2 className="size-3.5 animate-spin" /> : <Wand2 className="size-3.5" />}
            {t("Thiết kế")}
          </Button>
        </div>
      )}
    </div>
  );
}
