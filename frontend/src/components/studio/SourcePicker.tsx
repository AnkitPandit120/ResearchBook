import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Folder, Library, Search, X } from "lucide-react";
import { api } from "../../api/client";
import { keys, useSources } from "../../api/hooks";
import type { Source } from "../../api/types";
import { locale, t } from "../../i18n";
import { fold } from "../../lib/fold";
import { Popover } from "../common/Popover";
import { SourceIcon } from "../sources/SourceIcon";
import { sortSources, type SortKey } from "../sources/sortSources";
import {
  MAX_PICK,
  defaultPick,
  enabledIds,
  groupByFolder,
  pickPayload,
  pickProblem,
  readyOnly,
  resolvePick,
  sameIds,
  togglePick,
} from "./sourcePick";

/**
 * Nút "Nguồn" trong hộp thoại Studio / Mẫu prompt: thu hẹp nguồn cho RIÊNG lần tạo này (vd. notebook 7 nguồn, bỏ tích
 * 2 nguồn -> AI chỉ đọc 5 nguồn còn lại). Không đổi nguồn đang bật ở cột Nguồn. Logic chọn: sourcePick.ts.
 */

export interface SourcePick {
  /** Nguồn chọn được (đã xử lý xong), theo thứ tự của máy chủ. */
  ready: Source[];
  selected: string[];
  setSelected: (ids: string[]) => void;
  /** Mặc định: nguồn đang bật ở cột Nguồn (hoặc nguồn cố định khi chạy mẫu trên một nguồn). */
  defaults: string[];
  /** Lựa chọn khác mặc định. */
  narrowed: boolean;
  /** Mặc định là một nguồn cố định (chạy mẫu trên một nguồn), không phải các nguồn đang bật. */
  fixed: boolean;
  /** Gửi kèm lần chạy (`source_ids`); null = không gửi, máy chủ dùng các nguồn đang bật. */
  payload: string[] | null;
  /** Lý do chưa tạo được (đã dịch), null = hợp lệ. */
  problem: string | null;
  loading: boolean;
}

export function useSourcePick(notebookId: string, onlyId: string | null = null): SourcePick {
  const sources = useSources(notebookId);
  const ready = useMemo(() => readyOnly(sources.data ?? []), [sources.data]);
  const defaults = useMemo(() => defaultPick(ready, onlyId), [ready, onlyId]);
  const [chosen, setChosen] = useState<string[] | null>(null);
  const selected = useMemo(() => resolvePick(ready, chosen, defaults), [ready, chosen, defaults]);
  const payload = pickPayload(selected, enabledIds(ready), !!onlyId);
  const loading = sources.isPending;
  const problem = loading ? null : pickProblem(selected, payload);
  return {
    ready,
    selected,
    setSelected: setChosen,
    defaults,
    narrowed: !sameIds(selected, defaults),
    fixed: !!onlyId,
    payload,
    problem:
      problem === "empty"
        ? t("Chọn ít nhất 1 nguồn để tạo.")
        : problem === "too_many"
          ? t("Mỗi lần tạo dùng tối đa {max} nguồn. Bỏ bớt nguồn rồi thử lại.", { max: MAX_PICK })
          : null,
    loading,
  };
}

/** Thứ tự sắp xếp đang chọn ở cột Nguồn (để danh sách ở đây trông giống bên đó). */
function sourcesSort(): SortKey {
  try {
    return (localStorage.getItem("rb-sources-sort") as SortKey | null) || "added";
  } catch {
    return "added";
  }
}

export function SourcePickField({ notebookId, pick }: { notebookId: string; pick: SourcePick }) {
  const { selected, narrowed, fixed, problem, loading } = pick;
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="text-[13px] font-medium text-fg">{t("Nguồn")}</span>
        <Popover
          side="bottom"
          align="left"
          role="dialog"
          className="w-[min(22rem,calc(100vw-20px))]"
          trigger={(open, toggle) => (
            <button
              type="button"
              onClick={toggle}
              disabled={loading}
              aria-expanded={open}
              aria-haspopup="dialog"
              title={t("Chọn nguồn dùng cho lần tạo này")}
              className={`inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-full border pl-2.5 pr-1.5 text-[12.5px] font-medium transition disabled:cursor-wait disabled:opacity-60 ${
                problem
                  ? "border-danger-line bg-danger-soft text-danger"
                  : narrowed || open
                    ? "border-accent/60 bg-accent-soft/60 text-accent-text"
                    : "border-line-strong/75 bg-surface text-fg-2 hover:border-accent/55 hover:text-fg"
              }`}
            >
              <Library className="size-3.5" aria-hidden />
              <span className="tabular-nums">{t("{n} nguồn", { n: selected.length })}</span>
              <ChevronRight className={`size-3.5 transition-transform ${open ? "rotate-90" : ""}`} aria-hidden />
            </button>
          )}
        >
          {(close) => <PickList notebookId={notebookId} pick={pick} onDone={close} />}
        </Popover>
        <span className="text-[11.5px] text-fg-3">
          {narrowed || fixed ? t("Chỉ áp dụng cho lần tạo này") : t("Theo các nguồn đang bật")}
        </span>
      </div>
      {problem && (
        <p role="alert" className="text-xs text-danger">
          {problem}
        </p>
      )}
    </div>
  );
}

const textButton =
  "cursor-pointer rounded-md px-1.5 py-0.5 text-[11.5px] font-medium text-accent-text transition hover:bg-accent-soft/60 disabled:cursor-default disabled:text-fg-3 disabled:hover:bg-transparent";

function PickList({ notebookId, pick, onDone }: { notebookId: string; pick: SourcePick; onDone: () => void }) {
  const { ready, selected, setSelected, defaults } = pick;
  const folders = useQuery({ queryKey: keys.folders(notebookId), queryFn: () => api.listFolders(notebookId) });
  const [query, setQuery] = useState("");
  const q = fold(query.trim());
  const uiLocale = locale();
  const shown = useMemo(
    () => sortSources(q ? ready.filter((s) => fold(s.title).includes(q)) : ready, sourcesSort(), uiLocale),
    [ready, q, uiLocale],
  );
  const groups = useMemo(() => groupByFolder(shown, folders.data ?? []), [shown, folders.data]);
  const on = new Set(selected);
  const allIds = ready.map((s) => s.id);
  const set = (ids: string[], value: boolean) => setSelected(togglePick(ready, selected, ids, value));

  return (
    <div className="text-[13px]">
      <div className="sticky top-0 z-10 -mx-1.5 -mt-1.5 space-y-2 border-b border-line bg-raised px-3 pb-2 pt-2.5">
        <div className="flex items-baseline justify-between gap-2">
          <p className="font-semibold text-fg">{t("Nguồn cho lần tạo này")}</p>
          <span className="shrink-0 text-[11.5px] tabular-nums text-fg-3">
            {selected.length}/{ready.length}
          </span>
        </div>
        {ready.length > 6 && (
          <label className="relative block">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-fg-3" aria-hidden />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t("Tìm nguồn…")}
              aria-label={t("Tìm nguồn")}
              className="h-8 w-full rounded-lg border border-line-strong/75 bg-surface pl-8 pr-7 text-[13px] text-fg outline-none transition placeholder:text-fg-3 focus:border-accent"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery("")}
                aria-label={t("Xoá tìm kiếm")}
                className="absolute right-1.5 top-1/2 -translate-y-1/2 cursor-pointer rounded p-0.5 text-fg-3 hover:text-fg"
              >
                <X className="size-3" />
              </button>
            )}
          </label>
        )}
        <div className="-ml-1.5 flex flex-wrap items-center gap-x-1 gap-y-0.5">
          <button type="button" className={textButton} disabled={selected.length === ready.length} onClick={() => setSelected(allIds)}>
            {t("Chọn tất cả")}
          </button>
          <button type="button" className={textButton} disabled={!selected.length} onClick={() => setSelected([])}>
            {t("Bỏ chọn tất cả")}
          </button>
          {!sameIds(defaults, allIds) && (
            <button type="button" className={textButton} disabled={sameIds(selected, defaults)} onClick={() => setSelected(defaults)}>
              {t("Như ban đầu")}
            </button>
          )}
        </div>
      </div>

      <div className="py-1.5">
        {!ready.length ? (
          <p className="px-2 py-4 text-center text-xs text-fg-3">{t("Chưa có nguồn nào đọc xong.")}</p>
        ) : !shown.length ? (
          <p className="px-2 py-4 text-center text-xs text-fg-3">{t("Không có nguồn nào khớp “{query}”.", { query: query.trim() })}</p>
        ) : (
          groups.map(({ folder, items }) => {
            const ids = items.map((s) => s.id);
            const count = ids.filter((id) => on.has(id)).length;
            const showHeader = groups.length > 1 || folder !== null;
            const name = folder ? folder.name : t("Chưa xếp thư mục");
            return (
              <div key={folder?.id ?? "__unfiled__"} className="mb-1 last:mb-0">
                {showHeader && (
                  <label className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1 text-[11.5px] font-semibold text-fg-2 transition hover:bg-subtle">
                    <input
                      type="checkbox"
                      checked={count === ids.length}
                      ref={(el) => {
                        if (el) el.indeterminate = count > 0 && count < ids.length;
                      }}
                      onChange={(e) => set(ids, e.target.checked)}
                      aria-label={t("Chọn mọi nguồn trong “{name}”", { name })}
                      className="rb-checkbox shrink-0"
                    />
                    <Folder className="size-3.5 shrink-0 text-fg-3" aria-hidden />
                    <span className="min-w-0 flex-1 truncate">{name}</span>
                    <span className="shrink-0 font-normal tabular-nums text-fg-3">
                      {count}/{ids.length}
                    </span>
                  </label>
                )}
                <ul className={showHeader ? "pl-3" : ""}>
                  {items.map((s) => (
                    <li key={`${folder?.id ?? ""}:${s.id}`}>
                      <label className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 transition hover:bg-subtle">
                        <input
                          type="checkbox"
                          checked={on.has(s.id)}
                          onChange={(e) => set([s.id], e.target.checked)}
                          className="rb-checkbox shrink-0"
                        />
                        <SourceIcon type={s.type} url={s.url} className="size-3.5" />
                        <span className="min-w-0 flex-1 truncate text-fg" title={s.title}>
                          {s.title}
                        </span>
                        {!s.enabled && (
                          <span
                            className="shrink-0 rounded-md bg-muted px-1.5 py-px text-[10.5px] text-fg-3"
                            title={t("Nguồn này đang tắt ở cột Nguồn")}
                          >
                            {t("Đang tắt")}
                          </span>
                        )}
                      </label>
                    </li>
                  ))}
                </ul>
              </div>
            );
          })
        )}
      </div>

      <div className="sticky bottom-0 -mx-1.5 -mb-1.5 flex items-center gap-2 border-t border-line bg-raised px-3 py-2">
        <p className="min-w-0 flex-1 text-[11px] leading-snug text-fg-3">
          {t("Bỏ tích chỉ áp dụng cho lần tạo này, cột Nguồn không đổi.")}
        </p>
        <button
          type="button"
          onClick={onDone}
          className="shrink-0 cursor-pointer rounded-lg bg-accent px-3 py-1 text-xs font-medium text-accent-fg transition hover:brightness-105"
        >
          {t("Xong")}
        </button>
      </div>
    </div>
  );
}
