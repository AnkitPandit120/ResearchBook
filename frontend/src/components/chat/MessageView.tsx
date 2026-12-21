import { linkCitations } from "../../lib/citations";
import { remarkInlineTags } from "../../lib/inlineTags";
import { isValidElement, useMemo, useState, type ReactElement, type ReactNode } from "react";
import ReactMarkdown, { type Options } from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  BookOpen,
  BookmarkCheck,
  BookmarkPlus,
  Brain,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  CornerDownRight,
  Languages,
  Loader2,
  RotateCcw,
  Square,
  TriangleAlert,
} from "lucide-react";
import type { Alternative, Citation } from "../../api/types";
import { t } from "../../i18n";
import { SourceIcon } from "../sources/SourceIcon";
import { CitationChip, CitationGroupChip } from "./CitationChip";
import { MermaidBlock } from "./MermaidBlock";

const MERMAID_FENCE = /```mermaid[^\n]*\n[\s\S]*?(?:\n```|$)/g;

function outsideMermaid(markdown: string, fn: (part: string) => string): string {
  let out = "";
  let last = 0;
  for (const m of markdown.matchAll(MERMAID_FENCE)) {
    out += fn(markdown.slice(last, m.index)) + m[0];
    last = m.index + m[0].length;
  }
  return out + fn(markdown.slice(last));
}

function mermaidCode(children: ReactNode): string | null {
  const child = Array.isArray(children) ? children[0] : children;
  if (!isValidElement(child)) return null;
  const props = (child as ReactElement<{ className?: string; children?: ReactNode }>).props;
  if (!/\blanguage-mermaid\b/.test(props.className ?? "")) return null;
  return String(props.children ?? "").replace(/\n$/, "");
}

// ------------------------------------------------------------------ khối suy luận

export function ThinkingBlock({ text, active }: { text: string; active: boolean }) {
  const [open, setOpen] = useState(false);
  if (!text && !active) return null;
  return (
    <div className="mb-3 rounded-xl border border-line bg-subtle/45 text-sm">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full cursor-pointer items-center gap-1.5 px-3 py-2 text-left text-xs font-medium text-fg-2 transition hover:text-fg"
      >
        <ChevronRight className={`size-3.5 text-fg-3 transition-transform ${open ? "rotate-90" : ""}`} />
        {active ? <Loader2 className="size-3.5 animate-spin text-think" /> : <Brain className="size-3.5 text-think" />}
        <span>{active ? t("Đang suy nghĩ…") : t("Phần suy luận")}</span>
      </button>
      {open && text && (
        <div className="max-h-[28rem] overflow-y-auto border-t border-line/80 px-3.5 py-3">
          <ThinkingMarkdown text={text} />
        </div>
      )}
    </div>
  );
}

/**
 * Phần suy luận của model là Markdown (tiêu đề **in đậm** cho từng bước, gạch đầu dòng...):
 * hiển thị có định dạng nhưng nhỏ và trầm hơn câu trả lời để không lấn át nội dung chính.
 * Không đổi [n] thành chip trích dẫn (suy luận chưa phải câu trả lời cuối).
 */
function ThinkingMarkdown({ text }: { text: string }) {
  return (
    <div className="prose-thinking font-sans text-[12.5px] leading-relaxed text-fg-2">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noreferrer noopener" className="text-accent-text underline">
              {children}
            </a>
          ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}

// ------------------------------------------------------------------ câu trả lời có [n]

/**
 * GFM (bảng, ~~gạch ngang~~; "~" đơn không tính để "10~20" không bị gạch) + <u>gạch chân</u> / <s>gạch ngang</s> mà thanh
 * định dạng của ghi chú viết ra - giống cách bản tải về .docx / .pptx đọc.
 */
const ANSWER_PLUGINS: NonNullable<Options["remarkPlugins"]> = [[remarkGfm, { singleTilde: false }], remarkInlineTags];

export function AnswerMarkdown({
  content,
  citations,
  onCite,
}: {
  content: string;
  citations: Citation[] | null;
  onCite?: (c: Citation) => void;
}) {
  const byN = useMemo(() => new Map((citations ?? []).map((c) => [c.n, c])), [citations]);
  const text = useMemo(
    () => outsideMermaid(content, (part) => linkCitations(part, new Set(byN.keys()), citations !== null)),
    [content, byN, citations],
  );
  const openFence = ((text.match(/^```/gm) ?? []).length & 1) === 1;
  return (
    <div className="prose-chat text-[15px] leading-[1.78] text-fg sm:text-[15.5px]">
      <ReactMarkdown
        remarkPlugins={ANSWER_PLUGINS}
        components={{
          pre: ({ children, node }) => {
            const code = mermaidCode(children);
            if (code === null) return <pre>{children}</pre>;
            const atEnd = (node?.position?.end.offset ?? 0) >= text.length;
            return <MermaidBlock code={code} streaming={openFence && atEnd} />;
          },
          a: ({ href, children }) => {
            const m = href?.match(/^#cite-(\d+)$/);
            if (m) {
              const c = byN.get(Number(m[1]));
              if (c) return <CitationChip c={c} onOpen={onCite} />;
              return null;
            }
            const g = href?.match(/^#cites-([\d.]+)$/);
            if (g) {
              const items = g[1].split(".").map((n) => byN.get(Number(n))).filter((c): c is Citation => !!c);
              return items.length ? <CitationGroupChip items={items} onOpen={onCite} /> : null;
            }
            return (
              <a href={href} target="_blank" rel="noreferrer noopener" className="text-accent-text underline">
                {children}
              </a>
            );
          },
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}

// ------------------------------------------------------------------ nguồn trích dẫn gộp gọn

interface CitationGroup {
  key: string;
  title: string;
  type: string;
  items: Citation[];
}

export function CitationList({ citations, onCite }: { citations: Citation[]; onCite?: (c: Citation) => void }) {
  const [expanded, setExpanded] = useState(false);

  const groups = useMemo<CitationGroup[]>(() => {
    const map = new Map<string, CitationGroup>();
    for (const c of citations) {
      const key = c.source_id || c.source_title;
      let g = map.get(key);
      if (!g) {
        g = { key, title: c.source_title, type: c.source_type, items: [] };
        map.set(key, g);
      }
      if (!g.items.some((x) => x.n === c.n)) g.items.push(c);
    }
    for (const g of map.values()) g.items.sort((a, b) => a.n - b.n);
    return [...map.values()];
  }, [citations]);

  if (!groups.length) return null;

  const totalCites = groups.reduce((s, g) => s + g.items.length, 0);
  const summaryNames = groups.map((g) => g.title).join(", ");

  return (
    <div className="mt-3 font-sans">
      {!expanded ? (
        <button
          type="button"
          onClick={() => setExpanded(true)}
          aria-expanded={false}
          className="group inline-flex max-w-full cursor-pointer items-center gap-2 rounded-xl border border-line bg-subtle/45 px-2.5 py-1.5 text-left text-xs transition hover:border-line-strong hover:bg-subtle/80"
        >
          <span className="inline-flex shrink-0 items-center gap-1 font-medium text-fg">
            <BookOpen className="size-3.5 text-accent-text" aria-hidden />
            {t("Nguồn")}
          </span>
          <span className="h-3 w-px shrink-0 bg-line-strong/70" aria-hidden />
          <span className="min-w-0 truncate text-fg-2" title={summaryNames}>
            {summaryNames}
          </span>
          <span className="shrink-0 rounded-md bg-raised/90 px-1.5 py-px text-[11px] font-medium tabular-nums text-fg-3">
            {totalCites}
          </span>
          <span className="inline-flex shrink-0 items-center gap-0.5 text-[11px] font-medium text-accent-text">
            {t("Mở rộng")} <ChevronDown className="size-3.5 transition-transform group-hover:translate-y-px" />
          </span>
        </button>
      ) : (
        <div className="rounded-xl border border-line bg-subtle/35 p-2.5">
          <div className="mb-2 flex items-center justify-between gap-2 px-0.5">
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-fg">
              <BookOpen className="size-3.5 text-accent-text" aria-hidden />
              {t("Nguồn tham chiếu")}
              <span className="font-normal text-fg-3">
                ({t("{n} tài liệu", { n: groups.length })} · {t("{n} trích dẫn", { n: totalCites })})
              </span>
            </span>
            <button
              type="button"
              onClick={() => setExpanded(false)}
              aria-expanded={true}
              className="inline-flex cursor-pointer items-center gap-0.5 rounded-lg px-2 py-0.5 text-[11px] font-medium text-fg-2 transition hover:bg-subtle hover:text-fg"
            >
              {t("Thu gọn")} <ChevronDown className="size-3.5 rotate-180" />
            </button>
          </div>
          <div className="space-y-1.5">
            {groups.map((g) => (
              <div
                key={g.key}
                className="flex flex-wrap items-center gap-x-2 gap-y-1.5 rounded-lg border border-line/80 bg-raised/85 px-2.5 py-1.5 text-xs"
              >
                <button
                  type="button"
                  onClick={() => onCite?.(g.items[0])}
                  title={t('Mở "{title}"', { title: g.title })}
                  className="inline-flex max-w-full cursor-pointer items-center gap-1.5 font-medium text-fg transition hover:text-accent-text"
                >
                  <SourceIcon type={g.type} className="size-3.5" />
                  <span className="truncate">{g.title}</span>
                </button>
                <div className="flex flex-wrap items-center gap-1">
                  {g.items.map((c) => (
                    <CitationChip key={c.n} c={c} onOpen={onCite} inList />
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ trạng thái dừng

/** Câu hỏi khác ngôn ngữ tài liệu: máy chủ đã dịch câu hỏi để tìm kèm (minh bạch, một dòng nhỏ). */
export function TranslatedQueryNote({ query }: { query: unknown }) {
  if (typeof query !== "string" || !query.trim()) return null;
  return (
    <p
      className="mt-2 flex items-start gap-1.5 text-[11px] text-fg-3"
      title={t("Câu hỏi khác ngôn ngữ với tài liệu nên đã được dịch sang ngôn ngữ của tài liệu để tìm đúng đoạn liên quan")}
    >
      <Languages className="mt-px size-3 shrink-0" aria-hidden />
      <span className="min-w-0 break-words">{t("Đã tìm kèm bản dịch câu hỏi: “{query}”", { query: query.trim() })}</span>
    </p>
  );
}

export function StoppedNotice({ status }: { status: string }) {
  if (status !== "stopped") return null;
  return (
    <p className="mt-1.5 inline-flex items-center gap-1 text-xs text-fg-3">
      <Square className="size-3" /> {t("Đã dừng")}
    </p>
  );
}

// ------------------------------------------------------------------ lỗi + thử lại bằng model khác

export function ErrorBox({
  message,
  alternatives,
  canRetry,
  onRetry,
}: {
  message: string;
  alternatives: Alternative[];
  canRetry: boolean;
  onRetry?: (modelId: string | null) => void;
}) {
  return (
    <div className="mt-2.5 rounded-xl border border-danger-line bg-danger-soft px-3.5 py-2.5 text-sm text-danger" role="alert">
      <div className="flex items-start gap-2">
        <TriangleAlert className="mt-0.5 size-4 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5 pl-6">
          {canRetry && alternatives.length > 0 && (
            <span className="text-xs text-danger">{t("Thử lại bằng model khác:")}</span>
          )}
          {canRetry &&
            alternatives.map((a) => (
              <button
                key={a.id}
                type="button"
                onClick={() => onRetry(a.id)}
                className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-danger-line bg-raised px-2.5 py-1 text-xs font-medium text-danger transition hover:brightness-95"
              >
                <RotateCcw className="size-3" /> {a.label}
              </button>
            ))}
          <button
            type="button"
            onClick={() => onRetry(null)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-danger hover:underline"
          >
            {t("Thử lại")}
          </button>
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ hành động & gợi ý

/** Bỏ dấu trích dẫn [n] khi sao chép ra ngoài (không còn bấm được). */
export function plainForCopy(content: string): string {
  return content.replace(/\s?\[(\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*)\](?!\()/g, "").trim();
}

export function AnswerActions({
  content,
  noteId,
  onSaveNote,
}: {
  content: string;
  noteId: string | null;
  onSaveNote?: () => Promise<void> | void;
}) {
  const [copied, setCopied] = useState(false);
  const [saving, setSaving] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(plainForCopy(content));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      /* trình duyệt chặn clipboard */
    }
  };
  return (
    <div className="mt-2 flex items-center gap-1">
      <button
        type="button"
        onClick={copy}
        className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-2 py-1 text-xs text-fg-3 transition hover:bg-subtle hover:text-fg"
      >
        {copied ? <Check className="size-3.5 text-ok" /> : <Copy className="size-3.5" />}
        {copied ? t("Đã chép") : t("Sao chép")}
      </button>
      {onSaveNote && (
        <button
          type="button"
          disabled={saving}
          onClick={async () => {
            setSaving(true);
            try {
              await onSaveNote();
            } finally {
              setSaving(false);
            }
          }}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-2 py-1 text-xs text-fg-3 transition hover:bg-subtle hover:text-fg disabled:opacity-50"
        >
          {noteId ? <BookmarkCheck className="size-3.5 text-accent-text" /> : <BookmarkPlus className="size-3.5" />}
          {noteId ? t("Đã lưu ghi chú") : t("Lưu vào ghi chú")}
        </button>
      )}
    </div>
  );
}

export function Suggestions({ questions, onAsk, disabled }: { questions: string[]; onAsk: (q: string) => void; disabled?: boolean }) {
  if (!questions.length) return null;
  return (
    <div className="mt-3.5 flex flex-col items-start gap-1.5">
      {questions.map((q) => (
        <button
          key={q}
          type="button"
          disabled={disabled}
          onClick={() => onAsk(q)}
          className="group inline-flex max-w-full cursor-pointer items-center gap-2 rounded-xl border border-line bg-raised/70 px-3 py-1.5 text-left text-[13px] text-fg-2 transition hover:border-accent/55 hover:bg-subtle/70 hover:text-fg disabled:opacity-50"
        >
          <CornerDownRight className="size-3.5 shrink-0 text-fg-3 transition group-hover:text-accent-text" />
          <span className="truncate">{q}</span>
        </button>
      ))}
    </div>
  );
}
