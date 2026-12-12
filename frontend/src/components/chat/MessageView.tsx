import { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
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
  Loader2,
  RotateCcw,
  Square,
  TriangleAlert,
} from "lucide-react";
import type { Alternative, Citation } from "../../api/types";
import { vi } from "../../i18n/vi";
import { SourceIcon } from "../sources/SourceIcon";
import { CitationChip } from "./CitationChip";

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
        <span>{active ? vi.chat.thinking : vi.chat.thought}</span>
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

const CITE_RE = /\[(\s*\d{1,3}(?:\s*(?:[,;]|[-–])\s*\d{1,3})*\s*)\](?!\()/g;

/** Đổi [1][2] trong markdown thành link #cite-n và thu khoảng trắng thừa trước dấu câu. */
function linkCitations(markdown: string, valid: Set<number>, dropMissing: boolean): string {
  const linked = markdown.replace(CITE_RE, (whole, inner: string) => {
    const nums: number[] = [];
    for (const part of inner.split(/[,;]/)) {
      const range = part.trim().match(/^(\d+)\s*[-–]\s*(\d+)$/);
      if (range) {
        const [a, b] = [Number(range[1]), Number(range[2])];
        for (let n = a; n <= b && n - a <= 20; n++) nums.push(n);
      } else if (part.trim()) nums.push(Number(part.trim()));
    }
    const ok = nums.filter((n) => valid.has(n));
    if (!ok.length) return valid.size || dropMissing ? "" : whole;
    return ok.map((n) => `[${n}](#cite-${n})`).join("");
  });
  // Xoá khoảng trắng thừa nằm giữa chip trích dẫn và dấu chấm/phẩy/ngoặc đóng ngay sau đó.
  return linked.replace(/(\(#cite-\d+\))\s+([.,;:!?)\]])/g, "$1$2");
}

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
    () => linkCitations(content, new Set(byN.keys()), citations !== null),
    [content, byN, citations],
  );
  return (
    <div className="prose-chat text-[15px] leading-[1.78] text-fg sm:text-[15.5px]">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => {
            const m = href?.match(/^#cite-(\d+)$/);
            if (m) {
              const c = byN.get(Number(m[1]));
              if (c) return <CitationChip c={c} onOpen={onCite} />;
              return null;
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
            Nguồn
          </span>
          <span className="h-3 w-px shrink-0 bg-line-strong/70" aria-hidden />
          <span className="min-w-0 truncate text-fg-2" title={summaryNames}>
            {summaryNames}
          </span>
          <span className="shrink-0 rounded-md bg-raised/90 px-1.5 py-px text-[11px] font-medium tabular-nums text-fg-3">
            {totalCites}
          </span>
          <span className="inline-flex shrink-0 items-center gap-0.5 text-[11px] font-medium text-accent-text">
            Mở rộng <ChevronDown className="size-3.5 transition-transform group-hover:translate-y-px" />
          </span>
        </button>
      ) : (
        <div className="rounded-xl border border-line bg-subtle/35 p-2.5">
          <div className="mb-2 flex items-center justify-between gap-2 px-0.5">
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-fg">
              <BookOpen className="size-3.5 text-accent-text" aria-hidden />
              Nguồn tham chiếu
              <span className="font-normal text-fg-3">
                ({groups.length} tài liệu · {totalCites} trích dẫn)
              </span>
            </span>
            <button
              type="button"
              onClick={() => setExpanded(false)}
              aria-expanded={true}
              className="inline-flex cursor-pointer items-center gap-0.5 rounded-lg px-2 py-0.5 text-[11px] font-medium text-fg-2 transition hover:bg-subtle hover:text-fg"
            >
              Thu gọn <ChevronDown className="size-3.5 rotate-180" />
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
                  title={`Mở "${g.title}"`}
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

export function StoppedNotice({ status }: { status: string }) {
  if (status !== "stopped") return null;
  return (
    <p className="mt-1.5 inline-flex items-center gap-1 text-xs text-fg-3">
      <Square className="size-3" /> {vi.chat.stopped}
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
            <span className="text-xs text-danger">{vi.chat.retryOther}:</span>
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
            {vi.chat.retrySame}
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
        {copied ? vi.chat.copied : vi.chat.copy}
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
          {noteId ? vi.chat.savedNote : vi.chat.saveNote}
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
