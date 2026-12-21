import { useEffect, useMemo, useState } from "react";
import { ChevronRight, Download, MessageSquareText, Presentation } from "lucide-react";
import type { Citation } from "../../api/types";
import { t } from "../../i18n";
import { AnswerMarkdown } from "../chat/MessageView";
import { Button } from "../common/ui";
import { parsePresentation, type Slide } from "./presentation";

/**
 * Xem trước Bản trình bày (Studio → Bản trình bày): tiêu đề bộ slide, từng slide là một thẻ đánh số (tiêu đề + gạch
 * đầu dòng, trích dẫn [n] bấm được như ghi chú khác), ghi chú thuyết trình thu gọn được. Tải về chỉ dạng .pptx.
 * Định dạng ghi chú: presentation.ts. Ghi chú không đúng dạng thì hiện như văn bản thường.
 */

/** Chữ nhỏ hơn câu trả lời chat một chút cho vừa thẻ slide (ghi đè cỡ chữ của .prose-chat bên trong). */
const SLIDE_TEXT = "[&_.prose-chat]:text-[14px] [&_.prose-chat]:leading-relaxed";

/** Tiêu đề hiển thị dạng chữ thường: bỏ dấu nhấn Markdown (**, __, `) mà AI đôi khi thêm vào. */
const plainTitle = (s: string) => s.replace(/\*\*|__|`/g, "").trim();

export function PresentationView({
  content,
  title,
  citations,
  onCite,
  onDownload,
  expanded = false,
}: {
  content: string;
  /** Tên ghi chú: dùng khi bài không có dòng "# Tiêu đề". */
  title: string;
  citations: Citation[] | null;
  onCite?: (c: Citation) => void;
  onDownload: () => void;
  expanded?: boolean;
}) {
  const deck = useMemo(() => parsePresentation(content), [content]);
  const [notesOpen, setNotesOpen] = useState(false);

  if (!deck) return <AnswerMarkdown content={content} citations={citations} onCite={onCite} />;
  const hasNotes = deck.slides.some((s) => s.notes);

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-line bg-subtle/40 p-3.5">
        <div className="flex items-start gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-accent/20 bg-accent-soft/85 text-accent-text">
            <Presentation className="size-4" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-medium uppercase tracking-wider text-fg-3">
              {t("Bản trình bày · {n} slide", { n: deck.slides.length })}
            </p>
            <h3 className="mt-0.5 break-words font-serif text-[18px] font-medium leading-snug text-fg">
              {plainTitle(deck.title) || title}
            </h3>
            {deck.subtitle && (
              <div className="mt-1 [&_.prose-chat]:text-[13.5px] [&_.prose-chat]:leading-relaxed [&_.prose-chat]:text-fg-2">
                <AnswerMarkdown content={deck.subtitle} citations={citations} onCite={onCite} />
              </div>
            )}
          </div>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button size="sm" variant="primary" onClick={onDownload}>
            <Download className="size-3.5" /> {t("Tải về PowerPoint (.pptx)")}
          </Button>
          {hasNotes && (
            <Button size="sm" variant="ghost" onClick={() => setNotesOpen((v) => !v)} aria-pressed={notesOpen}>
              <MessageSquareText className="size-3.5" />
              {notesOpen ? t("Ẩn mọi ghi chú thuyết trình") : t("Hiện mọi ghi chú thuyết trình")}
            </Button>
          )}
        </div>
      </div>

      <ol className={`grid items-start gap-2.5 ${expanded ? "lg:grid-cols-2" : ""}`} aria-label={t("Các slide")}>
        {deck.slides.map((s) => (
          <SlideCard key={s.n} slide={s} total={deck.slides.length} notesOpen={notesOpen} citations={citations} onCite={onCite} />
        ))}
      </ol>
    </div>
  );
}

function SlideCard({
  slide,
  total,
  notesOpen,
  citations,
  onCite,
}: {
  slide: Slide;
  total: number;
  notesOpen: boolean;
  citations: Citation[] | null;
  onCite?: (c: Citation) => void;
}) {
  const [open, setOpen] = useState(notesOpen);
  // Nút "Hiện / Ẩn mọi ghi chú thuyết trình" áp cho mọi slide; sau đó vẫn mở / đóng từng slide được.
  useEffect(() => setOpen(notesOpen), [notesOpen]);

  return (
    <li className="min-w-0 overflow-hidden rounded-xl border border-line bg-raised shadow-sm">
      <div className="flex items-start gap-2.5 border-b border-line/70 bg-subtle/45 px-3.5 py-2.5">
        <span
          className="mt-0.5 flex h-5 min-w-5 shrink-0 items-center justify-center rounded-md bg-accent px-1 text-[11px] font-semibold tabular-nums text-accent-fg"
          aria-label={t("Slide {n}/{total}", { n: slide.n, total })}
        >
          {slide.n}
        </span>
        <h4 className="min-w-0 flex-1 break-words font-serif text-[15.5px] font-medium leading-snug text-fg">
          {plainTitle(slide.title)}
        </h4>
      </div>
      <div className={`px-3.5 py-3 ${SLIDE_TEXT}`}>
        {slide.body ? (
          <AnswerMarkdown content={slide.body} citations={citations} onCite={onCite} />
        ) : (
          <p className="text-xs text-fg-3">{t("(Slide chỉ có tiêu đề)")}</p>
        )}
      </div>
      {slide.notes && (
        <div className="border-t border-line/70">
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            className="flex w-full cursor-pointer items-center gap-1.5 px-3.5 py-2 text-left text-xs font-medium text-fg-2 transition hover:bg-subtle/60 hover:text-fg"
          >
            <ChevronRight className={`size-3.5 text-fg-3 transition-transform ${open ? "rotate-90" : ""}`} aria-hidden />
            <MessageSquareText className="size-3.5 text-accent-text" aria-hidden />
            {t("Ghi chú thuyết trình")}
          </button>
          {open && (
            <div className="bg-subtle/30 px-3.5 pb-3 pt-1 [&_.prose-chat]:text-[13px] [&_.prose-chat]:leading-relaxed [&_.prose-chat]:text-fg-2">
              <AnswerMarkdown content={slide.notes} citations={citations} onCite={onCite} />
            </div>
          )}
        </div>
      )}
    </li>
  );
}
