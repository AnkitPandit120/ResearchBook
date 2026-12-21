import { Fragment, memo, useEffect, useMemo, useRef, type ReactNode } from "react";
import { ArrowLeft, Loader2, Wand2 } from "lucide-react";
import { useSourceContent } from "../../api/hooks";
import type { PageStart } from "../../api/types";
import { t } from "../../i18n";
import { IconButton } from "../common/ui";
import { EV_TEMPLATE_ON_SOURCE, fire } from "../../lib/shortcuts";
import { SourceIcon } from "./SourceIcon";
import { parseBlocks, wrapMarks, type Block, type Piece } from "./sourceFormat";

export interface Highlight {
  sourceId: string;
  start: number;
  end: number;
  pageLabel?: string | null;
  key: number; // đổi mỗi lần bấm để cuộn lại kể cả khi cùng đoạn
}

/**
 * Xem toàn văn một nguồn với định dạng thật (tiêu đề, đậm, nghiêng, gạch chân, danh sách,
 * bảng); PDF có vạch phân trang theo số trang gốc; tô sáng đoạn được trích dẫn.
 */
export default function SourceViewer({
  sourceId,
  highlight,
  onBack,
}: {
  sourceId: string;
  highlight: Highlight | null;
  onBack: () => void;
}) {
  const content = useSourceContent(sourceId);
  const bodyRef = useRef<HTMLDivElement>(null);
  const hl = highlight && highlight.sourceId === sourceId ? highlight : null;
  const text = content.data?.text ?? "";
  const pages = content.data?.pages ?? [];

  // Tách khối một lần cho mỗi văn bản (nguồn dài vài trăm nghìn ký tự).
  const blocks = useMemo(() => parseBlocks(text), [text]);

  const hlStart = hl ? Math.max(0, Math.min(hl.start, text.length)) : -1;
  const hlEnd = hl ? Math.max(hlStart, Math.min(hl.end, text.length)) : -1;

  useEffect(() => {
    if (!hl || !content.data) return;
    const id = requestAnimationFrame(() => {
      bodyRef.current?.querySelector("mark")?.scrollIntoView({ block: "center", behavior: "smooth" });
    });
    return () => cancelAnimationFrame(id);
  }, [hl, hl?.key, content.data]);

  const hlPage = useMemo(() => {
    if (!hl) return null;
    if (hl.pageLabel) return hl.pageLabel;
    const first = [...pages].reverse().find((p) => p.offset <= hl.start);
    const last = [...pages].reverse().find((p) => p.offset < hl.end);
    if (!first) return null;
    return last && last.label !== first.label ? `${first.label}–${last.label}` : first.label;
  }, [hl, pages]);

  // Vạch "Trang x" đặt trước khối chứa vị trí bắt đầu trang.
  const pageAt = useMemo(() => {
    const map = new Map<number, PageStart>();
    if (!pages.length || !blocks.length) return map;
    let bi = 0;
    for (const p of [...pages].sort((a, b) => a.offset - b.offset)) {
      while (bi + 1 < blocks.length && blocks[bi + 1].start <= p.offset) bi++;
      const idx = blocks[bi].start >= p.offset || bi + 1 >= blocks.length ? bi : bi + 1;
      if (!map.has(idx)) map.set(idx, p);
    }
    return map;
  }, [pages, blocks]);

  const src = content.data?.source;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center gap-2 border-b border-line px-2.5 py-2">
        <IconButton label={t("Quay lại danh sách nguồn")} onClick={onBack}>
          <ArrowLeft className="size-4" />
        </IconButton>
        {src && <SourceIcon type={src.type} url={src.url} />}
        <div className="min-w-0 flex-1">
          <div className="truncate text-[13px] font-medium text-fg">{src?.title ?? "…"}</div>
          <div className="truncate text-[11px] text-fg-3">
            {hlPage
              ? t("Đoạn trích dẫn: tr. {page}", { page: hlPage })
              : src?.page_count
                ? t("{n} trang", { n: src.page_count })
                : ""}
          </div>
        </div>
        {src && src.status === "ready" && (
          <IconButton
            label={t("Chạy mẫu prompt trên nguồn này")}
            onClick={() => fire(EV_TEMPLATE_ON_SOURCE, { id: src.id, title: src.title })}
          >
            <Wand2 className="size-4" />
          </IconButton>
        )}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3.5 sm:px-5">
        {content.isPending ? (
          <div className="flex justify-center py-10 text-fg-3">
            <Loader2 className="size-5 animate-spin text-accent-text" />
          </div>
        ) : content.isError ? (
          <p className="text-sm text-danger">{content.error.message}</p>
        ) : (
          <div ref={bodyRef} className="rb-reader mx-auto max-w-[52rem] break-words text-[14.5px] leading-[1.8] text-fg">
            {blocks.map((b, i) => {
              const page = pageAt.get(i);
              const touches = hlEnd > hlStart && blockEnd(b) > hlStart && b.start < hlEnd;
              return (
                <Fragment key={b.start}>
                  {page && <PageMarker page={page} first={i === 0} />}
                  <SourceBlock
                    block={b}
                    text={text}
                    hlStart={touches ? hlStart : -1}
                    hlEnd={touches ? hlEnd : -1}
                    hlKey={touches ? hl!.key : 0}
                  />
                </Fragment>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

function blockEnd(b: Block): number {
  const all = b.cells ? b.cells.flat() : b.pieces;
  return all.length ? all[all.length - 1].end : b.start;
}

/** Một khối; chỉ vẽ lại khi khối này dính tới đoạn tô sáng (nguồn dài vẫn mượt). */
const SourceBlock = memo(function SourceBlock({
  block,
  text,
  hlStart,
  hlEnd,
  hlKey,
}: {
  block: Block;
  text: string;
  hlStart: number;
  hlEnd: number;
  hlKey: number;
}) {
  const inline = (pieces: Piece[]) => renderPieces(pieces, text, hlStart, hlEnd, hlKey);
  switch (block.kind) {
    case "hr":
      return (
        <div className="my-6 flex justify-center gap-3 text-fg-3/70" aria-hidden>
          <span>✦</span>
          <span>✦</span>
          <span>✦</span>
        </div>
      );
    case "h1":
      return <h3 className="mb-2 mt-6 font-serif text-[1.22em] font-semibold leading-snug text-fg first:mt-0">{inline(block.pieces)}</h3>;
    case "h2":
      return <h4 className="mb-2 mt-5 font-serif text-[1.1em] font-semibold leading-snug text-fg first:mt-0">{inline(block.pieces)}</h4>;
    case "h3":
      return <h5 className="mb-1.5 mt-4 font-serif text-[1.02em] font-semibold leading-snug text-fg first:mt-0">{inline(block.pieces)}</h5>;
    case "li":
      return (
        <div className="mb-1.5 flex gap-2.5 pl-1">
          <span className="mt-[0.72em] size-1.5 shrink-0 rounded-full bg-fg-3/70" aria-hidden />
          <span className="min-w-0">{inline(block.pieces)}</span>
        </div>
      );
    case "row":
      return (
        <div className="-mx-1 my-px flex overflow-x-auto font-sans text-[13px] leading-snug">
          {block.cells!.map((cell, ci) => (
            <div key={ci} className="min-w-[7rem] flex-1 border border-line/80 bg-subtle/35 px-2.5 py-1.5 text-fg-2">
              {inline(cell)}
            </div>
          ))}
        </div>
      );
    default:
      return <p className="mb-3.5 whitespace-pre-wrap">{inline(block.pieces)}</p>;
  }
});

/** Vẽ các khúc chữ có định dạng; phần nằm trong [hlStart, hlEnd) được tô sáng. */
function renderPieces(pieces: Piece[], text: string, hlStart: number, hlEnd: number, hlKey: number): ReactNode[] {
  const out: ReactNode[] = [];
  pieces.forEach((p, i) => {
    const cuts = [p.start, p.end];
    if (hlEnd > hlStart) {
      if (hlStart > p.start && hlStart < p.end) cuts.splice(1, 0, hlStart);
      if (hlEnd > p.start && hlEnd < p.end) cuts.splice(cuts.length - 1, 0, hlEnd);
    }
    for (let k = 0; k < cuts.length - 1; k++) {
      const s = cuts[k];
      const e = cuts[k + 1];
      if (e <= s) continue;
      let node: ReactNode = text.slice(s, e);
      if (hlEnd > hlStart && s >= hlStart && e <= hlEnd) {
        // key đổi mỗi lần bấm trích dẫn -> hiệu ứng tô sáng chạy lại kể cả khi cùng đoạn.
        node = (
          <mark key={`m${hlKey}`} className="rb-highlight text-fg">
            {node}
          </mark>
        );
      }
      out.push(wrapMarks(node, p.marks, `${i}-${k}`));
    }
  });
  return out;
}

function PageMarker({ page, first }: { page: PageStart; first: boolean }) {
  return (
    <div
      className={`flex select-none items-center gap-2 font-sans text-[10px] font-medium uppercase tracking-wider text-fg-3 ${
        first ? "mb-3" : "my-5"
      }`}
      aria-label={t("Trang {label}", { label: page.label })}
    >
      <span className="h-px flex-1 bg-line" />
      {t("Trang {label}", { label: page.label })}
      {page.label !== String(page.page) && (
        <span className="normal-case tracking-normal opacity-70">{t("(tờ {page})", { page: page.page })}</span>
      )}
      <span className="h-px flex-1 bg-line" />
    </div>
  );
}
