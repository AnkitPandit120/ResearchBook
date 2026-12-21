import { useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Loader2, LockKeyhole, Search, SearchX } from "lucide-react";
import { api } from "../../api/client";
import type { GlobalSearchHit } from "../../api/types";
import { t } from "../../i18n";
import { fold } from "../../lib/fold";
import { nbTitle } from "../../lib/notebookTitle";
import { InlineError } from "../common/Status";
import { Button, Dialog } from "../common/ui";
import { SourceIcon } from "../sources/SourceIcon";
import { AskPanel } from "./AskPanel";

const SNIPPET_CHARS = 320;
const MIN_TERM = 2;

function terms(query: string): string[] {
  return [...new Set(fold(query).split(/[^\p{L}\p{N}]+/u).filter((w) => w.length >= MIN_TERM))];
}

function snippet(content: string, words: string[]): string {
  const text = content.normalize("NFC").replace(/\s+/g, " ").trim();
  if (text.length <= SNIPPET_CHARS) return text;
  const folded = fold(text);
  const at = words.map((w) => folded.indexOf(w)).filter((i) => i >= 0).sort((a, b) => a - b)[0] ?? 0;
  const start = Math.max(0, at - Math.floor(SNIPPET_CHARS / 3));
  const end = Math.min(text.length, start + SNIPPET_CHARS);
  return `${start > 0 ? "…" : ""}${text.slice(start, end)}${end < text.length ? "…" : ""}`;
}

function highlight(text: string, words: string[]): ReactNode[] {
  if (!words.length) return [text];
  const folded = fold(text);
  const marks: [number, number][] = [];
  for (const w of words) {
    let i = folded.indexOf(w);
    while (i >= 0) {
      marks.push([i, i + w.length]);
      i = folded.indexOf(w, i + w.length);
    }
  }
  marks.sort((a, b) => a[0] - b[0]);
  const out: ReactNode[] = [];
  let pos = 0;
  for (const [s, e] of marks) {
    if (s < pos) continue;
    if (s > pos) out.push(text.slice(pos, s));
    out.push(
      <mark key={s} className="rounded-sm bg-accent-soft px-0.5 text-fg">
        {text.slice(s, e)}
      </mark>,
    );
    pos = e;
  }
  if (pos < text.length) out.push(text.slice(pos));
  return out;
}

function groupByNotebook(hits: GlobalSearchHit[]) {
  const groups = new Map<string, { id: string; title: string; emoji: string | null; hits: GlobalSearchHit[] }>();
  for (const h of hits) {
    const g = groups.get(h.notebook_id) ?? { id: h.notebook_id, title: h.notebook_title, emoji: h.notebook_emoji, hits: [] };
    g.hits.push(h);
    groups.set(h.notebook_id, g);
  }
  return [...groups.values()];
}

export function GlobalSearchDialog({ initialQuery = "", onClose }: { initialQuery?: string; onClose: () => void }) {
  const navigate = useNavigate();
  const [input, setInput] = useState(initialQuery);
  const [query, setQuery] = useState(initialQuery.trim());
  const search = useQuery({
    queryKey: ["global-search", query],
    queryFn: () => api.searchAll(query),
    enabled: !!query,
    staleTime: 30_000,
  });
  const words = terms(query);
  const data = search.data;

  const open = (h: GlobalSearchHit) => {
    onClose();
    navigate(`/notebook/${encodeURIComponent(h.notebook_id)}?chunk=${h.chunk_id}`);
  };

  return (
    <Dialog open wide onClose={onClose} title={t("Tìm trong mọi notebook")}>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(input.trim());
        }}
      >
        <div className="relative min-w-0 flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-fg-3" aria-hidden />
          <input
            autoFocus
            type="search"
            value={input}
            maxLength={4000}
            onChange={(e) => setInput(e.target.value)}
            placeholder={t("Từ khoá hoặc câu hỏi, ví dụ: phương pháp chọn mẫu")}
            aria-label={t("Nội dung cần tìm")}
            className="h-10 w-full rounded-xl border border-line-strong/75 bg-surface pl-9 pr-3 text-sm text-fg outline-none transition placeholder:text-fg-3 focus:border-accent focus:ring-3 focus:ring-accent-soft"
          />
        </div>
        <Button type="submit" variant="primary" className="h-10" disabled={!input.trim() || search.isFetching}>
          {search.isFetching ? <Loader2 className="size-4 animate-spin" /> : <Search className="size-4" />}
          {t("Tìm")}
        </Button>
      </form>
      <p className="mt-2 text-[11px] leading-relaxed text-fg-3">
        {t("Tìm theo từ khoá (không cần gõ dấu) và theo ý nghĩa nếu đã cài bộ đọc hiểu trên máy. Chạy hoàn toàn trên máy, không gửi gì cho hãng AI, không tốn phí.")}
      </p>
      {query && (
        <AskPanel
          question={query}
          onOpen={(c) => {
            onClose();
            navigate(`/notebook/${encodeURIComponent(c.notebook_id)}?chunk=${c.chunk_id}`);
          }}
        />
      )}

      <div className="mt-4">
        {!query ? null : search.isPending ? (
          <div className="flex justify-center py-10" role="status" aria-label={t("Đang tìm")}>
            <Loader2 className="size-5 animate-spin text-accent-text" />
          </div>
        ) : search.isError ? (
          <InlineError message={search.error.message} onRetry={() => search.refetch()} />
        ) : data && data.results.length === 0 ? (
          <div className="flex flex-col items-center gap-2 py-10 text-center" role="status">
            <SearchX className="size-6 text-fg-3" aria-hidden />
            <p className="text-sm text-fg-2">{t("Không tìm thấy đoạn nào khớp “{query}”.", { query })}</p>
            <p className="text-xs text-fg-3">{t("Thử từ khoá khác, ngắn hơn, hoặc bằng ngôn ngữ của tài liệu.")}</p>
          </div>
        ) : data ? (
          <div className="space-y-4">
            <p className="text-xs text-fg-3" role="status">
              {t("{n} đoạn khớp trong {notebooks} notebook", {
                n: data.results.length,
                notebooks: groupByNotebook(data.results).length,
              })}
            </p>
            {groupByNotebook(data.results).map((g) => (
              <section key={g.id} aria-label={nbTitle(g.title)}>
                <h3 className="mb-1.5 flex items-center gap-2 text-[13px] font-semibold text-fg">
                  <span className="text-base leading-none" aria-hidden>
                    {g.emoji || <BookOpen className="size-4 text-fg-3" />}
                  </span>
                  <span className="truncate">{nbTitle(g.title)}</span>
                  <span className="shrink-0 text-[11px] font-normal text-fg-3">{t("{n} đoạn", { n: g.hits.length })}</span>
                </h3>
                <ul className="space-y-1.5">
                  {g.hits.map((h) => (
                    <li key={h.chunk_id}>
                      <button
                        type="button"
                        onClick={() => open(h)}
                        className="w-full cursor-pointer rounded-xl border border-line bg-raised/60 px-3 py-2.5 text-left transition hover:border-accent/55 hover:bg-accent-soft/25"
                      >
                        <span className="flex min-w-0 items-center gap-1.5 text-[12px] text-fg-2">
                          <SourceIcon type={h.source_type} url={h.source_url} className="size-3.5" />
                          <span className="truncate font-medium">{h.source_title}</span>
                          {h.page_label && (
                            <span className="shrink-0 text-fg-3">· {t("tr. {page}", { page: h.page_label })}</span>
                          )}
                          {h.heading && <span className="min-w-0 truncate text-fg-3">· {h.heading}</span>}
                        </span>
                        <span className="mt-1 block text-[13px] leading-relaxed text-fg">
                          {highlight(snippet(h.content, words), words)}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        ) : null}
        {data && data.locked_skipped > 0 && (
          <p className="mt-4 flex items-center gap-1.5 text-[11px] text-fg-3">
            <LockKeyhole className="size-3" aria-hidden />
            {t("Bỏ qua {n} notebook có mật khẩu. Mở notebook đó để tìm bên trong.", { n: data.locked_skipped })}
          </p>
        )}
      </div>
    </Dialog>
  );
}
