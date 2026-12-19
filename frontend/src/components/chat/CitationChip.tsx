import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowUpRight } from "lucide-react";
import type { Citation } from "../../api/types";
import { compressRanges, formatSegment, rangeSegments } from "../../lib/citations";
import { t } from "../../i18n";
import { SourceIcon } from "../sources/SourceIcon";
import { InlineFormatted } from "../sources/sourceFormat";

const OPEN_DELAY = 160;
const CLOSE_DELAY = 130;
const CARD_W = 340;
const GAP = 8;

/**
 * Chip [n] trong câu trả lời hoặc hộp Nguồn. Rê chuột (hoặc focus bằng bàn phím) hiện thẻ xem
 * trước đoạn trích; bấm thì mở nguồn ở cột trái và tô sáng đoạn gốc.
 */
export function CitationChip({
  c,
  onOpen,
  inList = false,
}: {
  c: Citation;
  onOpen?: (c: Citation) => void;
  /** Hiển thị trong danh sách Nguồn bên dưới câu trả lời (không đẩy lên như chỉ số trên). */
  inList?: boolean;
}) {
  const ref = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  const show = useCallback(() => {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setOpen(true), OPEN_DELAY);
  }, []);
  const hide = useCallback(() => {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setOpen(false), CLOSE_DELAY);
  }, []);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const page = c.page_label ? t("tr. {page}", { page: c.page_label }) : null;
  const posCls = inList
    ? "h-5 min-w-[1.35rem] rounded-md px-1.5 text-[11px]"
    : "ml-[2px] mr-0 h-[1.08rem] min-w-[1.12rem] -translate-y-[1.5px] rounded-[4px] px-1 align-middle text-[10px]";

  return (
    <>
      <button
        ref={ref}
        type="button"
        onClick={() => {
          setOpen(false);
          onOpen?.(c);
        }}
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
        onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
        aria-label={
          page
            ? t("Trích dẫn {num}: {title}, {page}", { num: c.n, title: c.source_title, page })
            : t("Trích dẫn {num}: {title}", { num: c.n, title: c.source_title })
        }
        aria-describedby={open ? `cite-pop-${c.n}-${c.chunk_id}` : undefined}
        className={`inline-flex cursor-pointer items-center justify-center border border-accent/25 bg-accent-soft/85 font-sans font-semibold leading-none tabular-nums text-accent-text transition hover:border-accent hover:bg-accent hover:text-accent-fg focus-visible:outline-2 focus-visible:outline-accent ${posCls}`}
      >
        {inList && page ? `${c.n} · ${page}` : c.n}
      </button>
      {open && ref.current && (
        <CitationCard
          id={`cite-pop-${c.n}-${c.chunk_id}`}
          anchor={ref.current}
          c={c}
          page={page}
          onEnter={show}
          onLeave={hide}
          onOpen={() => {
            setOpen(false);
            onOpen?.(c);
          }}
        />
      )}
    </>
  );
}

/**
 * Chuỗi dài trích dẫn liền nhau (vd. 67, 68, … 99) gộp thành MỘT chip gọn "67–99" cho dễ đọc. Bấm thì bung ra từng chip
 * (rê chuột xem trước, bấm mở nguồn như bình thường).
 */
export function CitationGroupChip({ items, onOpen }: { items: Citation[]; onOpen?: (c: Citation) => void }) {
  const [expanded, setExpanded] = useState(false);
  if (expanded) {
    return (
      <>
        {items.map((c) => (
          <CitationChip key={c.n} c={c} onOpen={onOpen} />
        ))}
      </>
    );
  }
  const sources = new Set(items.map((c) => c.source_title)).size;
  const nums = items.map((c) => c.n);
  const label = compressRanges(nums);
  const first = rangeSegments(nums)[0];
  // Nhãn dài (nhiều dãy rời) thì chỉ hiện dãy đầu + số còn lại: "3–9 +5".
  const short = label.length > 14 ? `${formatSegment(first)} +${nums.length - first.length}` : label;
  const title =
    sources > 1
      ? t("{n} trích dẫn từ {sources} tài liệu. Bấm để xem từng đoạn.", { n: items.length, sources })
      : t("{n} trích dẫn. Bấm để xem từng đoạn.", { n: items.length });
  return (
    <button
      type="button"
      onClick={() => setExpanded(true)}
      title={title}
      aria-label={title}
      className="ml-[2px] inline-flex h-[1.08rem] -translate-y-[1.5px] cursor-pointer items-center justify-center gap-0.5 rounded-[4px] border border-accent/25 bg-accent-soft/85 px-1 align-middle font-sans text-[10px] font-semibold leading-none tabular-nums text-accent-text transition hover:border-accent hover:bg-accent hover:text-accent-fg focus-visible:outline-2 focus-visible:outline-accent"
    >
      {short}
    </button>
  );
}

function CitationCard({
  id,
  anchor,
  c,
  page,
  onEnter,
  onLeave,
  onOpen,
}: {
  id: string;
  anchor: HTMLElement;
  c: Citation;
  page: string | null;
  onEnter: () => void;
  onLeave: () => void;
  onOpen: () => void;
}) {
  const cardRef = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);

  useLayoutEffect(() => {
    const place = () => {
      const a = anchor.getBoundingClientRect();
      const h = cardRef.current?.offsetHeight ?? 160;
      const w = Math.min(CARD_W, window.innerWidth - 2 * GAP);
      const left = Math.min(Math.max(GAP, a.left + a.width / 2 - w / 2), window.innerWidth - w - GAP);
      const above = a.top - h - GAP;
      const top = above >= GAP ? above : Math.min(a.bottom + GAP, window.innerHeight - h - GAP);
      setPos({ left, top });
    };
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  }, [anchor]);

  return createPortal(
    <div
      ref={cardRef}
      id={id}
      role="tooltip"
      onMouseEnter={onEnter}
      onMouseLeave={onLeave}
      style={{ left: pos?.left ?? -9999, top: pos?.top ?? -9999, width: Math.min(CARD_W, window.innerWidth - 2 * GAP) }}
      className="rb-float rb-pop fixed z-[70] rounded-xl border border-line-strong/70 bg-raised p-3.5 text-left"
    >
      <div className="mb-2 flex items-center gap-1.5 text-xs">
        <span className="flex size-4.5 shrink-0 items-center justify-center rounded-[5px] bg-accent font-sans text-[10px] font-semibold tabular-nums text-accent-fg">
          {c.n}
        </span>
        <SourceIcon type={c.source_type} className="size-3.5" />
        <span className="min-w-0 flex-1 truncate font-medium text-fg">{c.source_title}</span>
        {page && <span className="shrink-0 rounded-md bg-subtle px-1.5 py-0.5 text-[10px] font-medium text-fg-2">{page}</span>}
      </div>
      {c.heading && <div className="mb-1.5 truncate text-[11px] text-fg-3">§ {c.heading}</div>}
      <blockquote className="rb-reader line-clamp-6 border-l-2 border-accent/45 pl-2.5 text-[13.5px] leading-relaxed text-fg-2">
        <InlineFormatted text={c.quote} />
      </blockquote>
      <button
        type="button"
        onClick={onOpen}
        className="mt-2.5 inline-flex cursor-pointer items-center gap-1 text-xs font-medium text-accent-text hover:underline"
      >
        {t("Mở trong nguồn")} <ArrowUpRight className="size-3" />
      </button>
    </div>,
    document.body,
  );
}
