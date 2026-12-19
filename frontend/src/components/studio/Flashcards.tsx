import { useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, LayoutList, RotateCcw, Shuffle, SquareStack } from "lucide-react";
import type { Citation } from "../../api/types";
import { t } from "../../i18n";
import { AnswerMarkdown } from "../chat/MessageView";
import { Button } from "../common/ui";
import { CARD_SIDES, CARD_SPLIT } from "./markers";

/**
 * Thẻ ghi nhớ (Studio → Thẻ ghi nhớ). Ghi chú có dạng (nhãn theo ngôn ngữ đầu ra - "### Card 1" / "**Question:**" /
 * "**Answer:**", "### Fiche 1" / "**Réponse :**"...: xem markers.ts):
 *   ### Thẻ 1
 *   **Hỏi:** <mặt trước>
 *   **Đáp:** <mặt sau [số]>
 * Học từng thẻ: bấm thẻ (hoặc phím cách / Enter) để lật, ← → để chuyển thẻ, Trộn thẻ để đổi thứ tự. "Xem tất cả" hiện
 * mọi thẻ dạng danh sách (để in / ôn nhanh). Ghi chú không đúng dạng thì hiện như văn bản thường.
 */

export interface Flashcard {
  n: number;
  front: string;
  back: string;
}

export function parseFlashcards(content: string): Flashcard[] {
  const blocks = content.replace(/\r\n/g, "\n").split(CARD_SPLIT);
  const cards: Flashcard[] = [];
  for (let i = 1; i < blocks.length; i += 2) {
    const body = blocks[i + 1] ?? "";
    const m = body.match(CARD_SIDES);
    if (m && m[1].trim() && m[2].trim()) cards.push({ n: Number(blocks[i]), front: m[1].trim(), back: m[2].trim() });
  }
  return cards;
}

export function FlashcardsView({
  content,
  citations,
  onCite,
}: {
  content: string;
  citations: Citation[] | null;
  onCite?: (c: Citation) => void;
}) {
  const cards = useMemo(() => parseFlashcards(content), [content]);
  const [order, setOrder] = useState<number[]>(() => cards.map((_, i) => i));
  const [pos, setPos] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [list, setList] = useState(false);

  useEffect(() => {
    setOrder(cards.map((_, i) => i));
    setPos(0);
    setFlipped(false);
  }, [cards]);

  if (!cards.length) return <AnswerMarkdown content={content} citations={citations} onCite={onCite} />;
  const card = cards[order[pos] ?? 0];
  const go = (d: number) => {
    setPos((p) => (p + d + cards.length) % cards.length);
    setFlipped(false);
  };
  const shuffle = () => {
    const next = cards.map((_, i) => i);
    for (let i = next.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [next[i], next[j]] = [next[j], next[i]];
    }
    setOrder(next);
    setPos(0);
    setFlipped(false);
  };

  if (list) {
    return (
      <div>
        <div className="mb-3 flex items-center justify-between">
          <span className="text-xs text-fg-3">{t("{n} thẻ", { n: cards.length })}</span>
          <Button size="sm" variant="ghost" onClick={() => setList(false)}>
            <SquareStack className="size-3.5" /> {t("Học từng thẻ")}
          </Button>
        </div>
        <ol className="space-y-2.5">
          {cards.map((c) => (
            <li key={c.n} className="rounded-xl border border-line bg-surface px-3.5 py-3">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-fg-3">{t("Thẻ {num}", { num: c.n })}</div>
              <div className="mt-1 font-medium text-fg">
                <AnswerMarkdown content={c.front} citations={citations} onCite={onCite} />
              </div>
              <div className="mt-1.5 border-t border-line/70 pt-1.5 text-fg-2">
                <AnswerMarkdown content={c.back} citations={citations} onCite={onCite} />
              </div>
            </li>
          ))}
        </ol>
      </div>
    );
  }

  return (
    <div
      className="outline-none"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.target !== e.currentTarget) return;
        if (e.key === "ArrowRight") go(1);
        else if (e.key === "ArrowLeft") go(-1);
        else if (e.key === " " || e.key === "Enter") {
          e.preventDefault();
          setFlipped((f) => !f);
        } else return;
      }}
      aria-label={t("Thẻ ghi nhớ: phím cách để lật, mũi tên trái / phải để chuyển thẻ")}
    >
      <div className="mb-2.5 flex items-center justify-between gap-2">
        <span className="text-xs tabular-nums text-fg-3">
          {t("Thẻ {num}/{total}", { num: pos + 1, total: cards.length })}
        </span>
        <div className="flex gap-1">
          <Button size="sm" variant="ghost" onClick={shuffle} title={t("Trộn thứ tự thẻ")}>
            <Shuffle className="size-3.5" /> {t("Trộn")}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setList(true)} title={t("Xem mọi thẻ dạng danh sách")}>
            <LayoutList className="size-3.5" /> {t("Xem tất cả")}
          </Button>
        </div>
      </div>
      <div
        role="button"
        tabIndex={-1}
        onClick={(e) => {
          // Bấm vào số trích dẫn thì mở nguồn, không lật thẻ.
          if ((e.target as HTMLElement).closest("button")) return;
          setFlipped((f) => !f);
        }}
        aria-label={flipped ? t("Mặt sau (bấm để xem mặt trước)") : t("Mặt trước (bấm để lật)")}
        className={`flex min-h-56 w-full cursor-pointer select-none flex-col justify-center rounded-2xl border px-5 py-6 text-left transition ${
          flipped ? "border-accent/40 bg-accent-soft/40" : "border-line-strong/70 bg-surface hover:border-accent/50"
        }`}
      >
        <span className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-fg-3">
          {flipped ? t("Đáp") : t("Hỏi")}
        </span>
        <div className={flipped ? "text-fg" : "font-serif text-[18px] leading-snug text-fg"}>
          <AnswerMarkdown content={flipped ? card.back : card.front} citations={citations} onCite={onCite} />
        </div>
        {!flipped && <span className="mt-4 text-xs text-fg-3">{t("Bấm thẻ hoặc phím cách để lật")}</span>}
      </div>
      <div className="mt-3 flex items-center justify-between">
        <Button size="sm" onClick={() => go(-1)} aria-label={t("Thẻ trước")}>
          <ChevronLeft className="size-4" /> {t("Trước")}
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setFlipped((f) => !f)}>
          <RotateCcw className="size-3.5" /> {t("Lật thẻ")}
        </Button>
        <Button size="sm" variant="primary" onClick={() => go(1)} aria-label={t("Thẻ sau")}>
          {t("Sau")} <ChevronRight className="size-4" />
        </Button>
      </div>
    </div>
  );
}
