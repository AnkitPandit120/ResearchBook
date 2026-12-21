import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BrainCircuit, Check, ChevronUp, Loader2, PackagePlus, Settings2, TriangleAlert } from "lucide-react";
import { api } from "../../api/client";
import { keys, useIndexStatus } from "../../api/hooks";
import type { EmbeddingOption, IndexStatus } from "../../api/types";
import { t } from "../../i18n";
import { formatUsd } from "../../lib/cost";
import { formatPrice, formatTokens } from "../../lib/models";
import { Popover } from "../common/Popover";
import { ProviderLogo } from "../common/ProviderLogo";
import { useSettingsFrom } from "../common/SettingsLink";
import { InlineError } from "../common/Status";
import { askConfirm, toast } from "../common/ui";

/**
 * Dòng trạng thái cuối khung Nguồn: AI đã "đọc hiểu" (mã hoá RAG) nguồn tới đâu, bằng bộ đọc hiểu nào.
 * Bấm vào để đổi bộ đọc hiểu của sổ tay: mỗi bộ giữ phần đã đọc, đổi qua lại không phải đọc lại; trong lúc
 * bộ mới đọc, AI tạm tìm bằng bộ đã đọc xong.
 */
export function IndexBadge({ notebookId }: { notebookId: string }) {
  const st = useIndexStatus(notebookId).data;
  if (!st) return null;
  const info = indexText(st);
  if (!info) return null;
  // Đang đọc mà gặp lỗi (key bị từ chối, mất mạng...): app đang chờ để thử lại, không phải "đang chạy".
  const stalled = st.phase === "indexing" && !!st.message;
  const busy = (st.phase === "downloading" || st.phase === "indexing") && !stalled;
  const pct =
    st.phase === "downloading"
      ? st.download_total ? Math.floor((st.downloaded / st.download_total) * 100) : 0
      : st.total ? Math.floor((st.embedded / st.total) * 100) : 0;
  const tone = stalled
    ? "text-warn"
    : st.phase === "ready" ? "text-ok" : st.phase === "error" || st.phase === "off" ? "text-fg-3" : "text-accent-text";
  // Lỗi khi đọc (key bị từ chối...) hoặc bộ đã chọn không dùng được: hiện rõ, không chỉ ở chú giải.
  const notice = st.message && (st.phase === "indexing" || st.phase === "ready" || st.phase === "off") ? st.message : null;

  return (
    <div className="border-t border-line">
      <Popover
        side="top"
        role="dialog"
        triggerClassName="w-full"
        trigger={(open, toggle) => (
          <button
            type="button"
            onClick={toggle}
            aria-haspopup="dialog"
            aria-expanded={open}
            title={t("{hint} Bấm để đổi bộ đọc hiểu.", { hint: info.hint })}
            className={`group block w-full cursor-pointer px-3.5 py-2 text-left transition hover:bg-subtle/50 ${open ? "bg-subtle/50" : ""}`}
          >
            <span role="status" aria-live="polite" className={`flex items-center gap-2 text-[11.5px] ${tone}`}>
              {busy ? (
                <Loader2 className="size-3.5 shrink-0 animate-spin" />
              ) : stalled ? (
                <TriangleAlert className="size-3.5 shrink-0" />
              ) : (
                <BrainCircuit className="size-3.5 shrink-0" />
              )}
              <span className="min-w-0 flex-1 truncate">{stalled ? t("AI tạm dừng đọc hiểu nguồn") : info.text}</span>
              {(busy || stalled) && <span className="shrink-0 tabular-nums">{pct}%</span>}
              <ChevronUp
                className={`size-3.5 shrink-0 text-fg-3 transition-transform ${open ? "" : "rotate-180"} opacity-70 group-hover:opacity-100`}
                aria-hidden
              />
            </span>
            {st.label && (
              <span className="mt-0.5 block truncate pl-[22px] text-[10.5px] text-fg-3">
                {st.label}
                {st.search_label && ` · ${t("tạm tìm bằng {name}", { name: st.search_label })}`}
              </span>
            )}
            {(busy || stalled) && (
              <span className="mt-1.5 block h-1 overflow-hidden rounded-full bg-muted">
                <span
                  className={`block h-full rounded-full transition-[width] duration-500 ${stalled ? "bg-warn" : "bg-accent"}`}
                  style={{ width: `${Math.max(pct, 2)}%` }}
                />
              </span>
            )}
            {notice && (
              <span className="mt-1.5 flex items-start gap-1.5 text-[10.5px] leading-snug text-warn">
                <TriangleAlert className="mt-px size-3 shrink-0" aria-hidden />
                <span className="line-clamp-2">{notice}</span>
              </span>
            )}
          </button>
        )}
      >
        {(close) => <EmbeddingMenu notebookId={notebookId} close={close} />}
      </Popover>
    </div>
  );
}

/** Chữ hiển thị theo góc nhìn người dùng: AI đã "đọc hiểu" nguồn tới đâu, không nói thuật ngữ kỹ thuật. */
function indexText(st: IndexStatus): { text: string; hint: string } | null {
  const local = st.provider === "local" || st.provider === "onnx";
  switch (st.phase) {
    case "ready":
      return {
        text: t("AI đã đọc hiểu xong nguồn"),
        hint: t("Bạn có thể hỏi bằng lời của mình (không cần đúng từ trong tài liệu), AI vẫn tìm ra đúng đoạn liên quan."),
      };
    case "indexing":
      return {
        text: t("AI đang đọc hiểu nguồn…"),
        hint: st.search_label
          ? t("Vẫn hỏi được ngay: trong lúc đọc, AI tạm tìm bằng {name} (đã đọc xong).", { name: st.search_label })
          : `${t("Vẫn hỏi được ngay. Khi đọc xong, AI hiểu câu hỏi tốt hơn (kể cả khi bạn hỏi bằng lời của mình).")}${
              local ? ` ${t("Chạy trên máy bạn, miễn phí.")}` : ""
            }`,
      };
    case "downloading":
      return {
        text: t("Đang chuẩn bị bộ đọc hiểu (chỉ lần đầu)…"),
        hint: t("Tải một lần khoảng 130 MB. Trong lúc chờ, AI vẫn tìm theo từ khoá như bình thường."),
      };
    case "error":
      return {
        text: t("Chưa chuẩn bị được bộ đọc hiểu"),
        hint: st.message ?? t("Kiểm tra kết nối mạng. AI vẫn tìm theo từ khoá và sẽ tự thử lại sau."),
      };
    default:
      return st.message ? { text: t("Đang tìm theo từ khoá"), hint: st.message } : null;
  }
}

// ------------------------------------------------------------------ bảng chọn bộ đọc hiểu

function EmbeddingMenu({ notebookId, close }: { notebookId: string; close: () => void }) {
  const qc = useQueryClient();
  const settingsFrom = useSettingsFrom();
  const opts = useQuery({ queryKey: keys.embeddings(notebookId), queryFn: () => api.embeddingOptions(notebookId) });
  const [pending, setPending] = useState<string | null>(null);

  const choose = async (o: EmbeddingOption) => {
    if (o.selected) {
      close();
      return;
    }
    const unread = o.total > 0 && o.embedded < o.total;
    const paid = unread && (o.estimated_cost == null ? o.pending_tokens > 0 : o.estimated_cost > 0);
    if (paid) {
      close();
      const tokens = formatTokens(o.pending_tokens);
      const first =
        o.estimated_cost != null
          ? t("AI sẽ đọc khoảng {tokens} token còn thiếu, ước tính {cost}.", { tokens, cost: formatUsd(o.estimated_cost) })
          : t("AI sẽ đọc khoảng {tokens} token còn thiếu (chưa rõ giá).", { tokens });
      const ok = await askConfirm({
        title: t("Đổi sang {name}?", { name: o.label }),
        message: `${first} ${t(
          "Trong lúc đọc, AI vẫn tìm bằng bộ đã đọc xong. Phần bộ hiện tại đã đọc được giữ lại: đổi về sau không tốn gì.",
        )}`,
        confirmLabel: t("Đổi và đọc"),
      });
      if (!ok) return;
    }
    setPending(o.id);
    try {
      const st = await api.setNotebookEmbedding(notebookId, o.id);
      qc.setQueryData(keys.indexStatus(notebookId), st);
      void qc.invalidateQueries({ queryKey: keys.embeddings(notebookId) });
      toast(
        unread
          ? t("Đã đổi sang {name}. AI đang đọc nguồn ở nền.", { name: o.label })
          : t("Đã đổi sang {name}, không phải đọc lại.", { name: o.label }),
      );
      close();
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setPending(null);
    }
  };

  const list = opts.data ?? [];
  const usable = list.filter((o) => o.available);
  // Hãng còn thiếu key: gom lại một dòng dẫn sang Cài đặt cho gọn.
  const needKey = [...new Set(list.filter((o) => !o.available && o.needs_key).map((o) => providerName(o.provider)))];
  // Bộ chạy trên máy chưa cài: hiện kèm dung lượng, bấm thì sang Cài đặt → Bộ cài (không bao giờ tự tải).
  const missing = list.filter((o) => !o.available && o.addon);
  // Nên đổi sang bản E5 đa ngôn ngữ vì sổ tay có tài liệu chữ nước ngoài.
  const localNote = list.find((o) => o.provider === "local" && o.available && o.hint)?.hint;

  return (
    <div className="w-[20rem] max-w-[calc(100vw-2rem)]">
      <div className="px-2.5 pb-1.5 pt-1">
        <div className="text-[12.5px] font-semibold text-fg">{t("Bộ đọc hiểu của sổ tay")}</div>
        <p className="mt-0.5 text-[11px] leading-snug text-fg-3">
          {t("Mỗi bộ giữ phần đã đọc: đổi qua lại không phải đọc lại, chỉ nguồn mới thêm mới phải đọc.")}
        </p>
      </div>

      {opts.isPending ? (
        <div className="flex justify-center py-5 text-fg-3" role="status" aria-label={t("Đang tải")}>
          <Loader2 className="size-4 animate-spin text-accent-text" />
        </div>
      ) : opts.isError ? (
        <InlineError message={opts.error.message} onRetry={() => opts.refetch()} className="mx-1" />
      ) : (
        <div role="radiogroup" aria-label={t("Bộ đọc hiểu của sổ tay")} className="space-y-0.5">
          {usable.map((o) => (
            <button
              key={o.id}
              type="button"
              role="radio"
              aria-checked={o.selected}
              disabled={pending !== null}
              onClick={() => void choose(o)}
              className={`flex w-full cursor-pointer items-start gap-2 rounded-lg px-2.5 py-1.5 text-left transition disabled:cursor-wait ${
                o.selected ? "bg-accent-soft/70" : "hover:bg-subtle"
              }`}
            >
              <span className="mt-px">
                <ProviderLogo id={o.provider} label={o.label} size="sm" decorative />
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-center gap-1.5">
                  <span className={`truncate text-[13px] text-fg ${o.selected ? "font-semibold" : "font-medium"}`}>{o.label}</span>
                  {pending === o.id ? (
                    <Loader2 className="size-3.5 shrink-0 animate-spin text-accent-text" aria-hidden />
                  ) : (
                    o.selected && <Check className="size-3.5 shrink-0 text-accent-text" aria-hidden />
                  )}
                  {o.is_default && (
                    <span className="shrink-0 rounded bg-muted/80 px-1 py-px text-[9.5px] font-semibold uppercase tracking-wide text-fg-3">
                      {t("Mặc định")}
                    </span>
                  )}
                </span>
                <span className={`block text-[11px] leading-snug tabular-nums ${statusTone(o)}`}>
                  {o.provider === "onnx" && o.hint ? o.hint : statusText(o)}
                </span>
              </span>
            </button>
          ))}
          {usable.length === 0 && (
            <p className="px-2.5 py-2 text-xs text-fg-3">{t("Chưa có bộ đọc hiểu nào dùng được. Thêm key trong Cài đặt.")}</p>
          )}
        </div>
      )}

      {missing.length > 0 && (
        <div className="mt-1.5 border-t border-line pt-1.5">
          <div className="px-2.5 pb-0.5 text-[10.5px] font-medium uppercase tracking-wide text-fg-3">{t("Chạy trên máy, chưa cài")}</div>
          {missing.map((o) => (
            <Link
              key={o.id}
              to="/settings?tab=addons"
              state={settingsFrom}
              onClick={close}
              className="flex w-full items-start gap-2 rounded-lg px-2.5 py-1.5 text-left transition hover:bg-subtle"
            >
              <span className="mt-px opacity-70">
                <ProviderLogo id={o.provider} label={o.label} size="sm" decorative />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px] font-medium text-fg-2">{o.label}</span>
                <span className="block text-[11px] leading-snug text-fg-3">{o.reason}</span>
              </span>
              <PackagePlus className="mt-0.5 size-3.5 shrink-0 text-accent-text" aria-hidden />
            </Link>
          ))}
        </div>
      )}

      <div className="mt-1.5 space-y-0.5 border-t border-line pt-1.5">
        {localNote && (
          <Link
            to="/settings?tab=addons"
            state={settingsFrom}
            onClick={close}
            className="block rounded-lg px-2.5 py-1 text-[11px] leading-snug text-accent-text transition hover:bg-subtle"
          >
            {localNote}
          </Link>
        )}
        <Link
          to="/settings?tab=embedding"
          state={settingsFrom}
          onClick={close}
          className="flex w-full items-start gap-2 rounded-lg px-2.5 py-1.5 text-xs text-fg-2 transition hover:bg-subtle hover:text-fg"
        >
          <Settings2 className="mt-px size-3.5 shrink-0 text-fg-3" />
          <span className="min-w-0">
            {t("Quản lý bộ đọc hiểu")}
            {needKey.length > 0 && (
              <span className="block text-[11px] text-fg-3">{t("Thêm key để dùng {names}", { names: joinNames(needKey) })}</span>
            )}
          </span>
        </Link>
      </div>
    </div>
  );
}

function statusText(o: EmbeddingOption): string {
  const pct = o.total ? Math.floor((o.embedded / o.total) * 100) : 0;
  const done = o.total > 0 && o.embedded >= o.total;
  const tail = o.searching ? ` · ${t("đang tạm dùng để tìm")}` : "";
  if (o.selected) return (done || !o.total ? t("Đang dùng · đã đọc xong") : t("Đang dùng · đang đọc {pct}%", { pct })) + tail;
  if (!o.total) return priceText(o);
  if (done) return t("Đã đọc xong · đổi qua không tốn gì") + tail;
  const cost = costText(o);
  if (o.embedded > 0)
    return t("Đã đọc {done}/{n} nguồn · đọc nốt {cost}", { done: o.sources_done, n: o.sources_total, cost }) + tail;
  return t("Chưa đọc · {cost}", { cost });
}

function statusTone(o: EmbeddingOption): string {
  const done = !o.total || o.embedded >= o.total;
  if (o.selected) return done ? "text-ok" : "text-accent-text";
  return o.total > 0 && done ? "text-ok" : "text-fg-3";
}

function costText(o: EmbeddingOption): string {
  if (o.estimated_cost == null) return t("chưa rõ giá");
  if (o.estimated_cost === 0) return t("miễn phí");
  return `≈ ${formatUsd(o.estimated_cost)}`;
}

function priceText(o: EmbeddingOption): string {
  if (o.price_per_m == null || o.price_per_m === 0) return t("Miễn phí");
  return t("{price} / 1 triệu token", { price: formatPrice(o.price_per_m) });
}

const PROVIDER_NAMES: Record<string, string> = {
  gemini: "Gemini",
  openai: "OpenAI",
  openrouter: "OpenRouter",
  voyage: "Voyage AI",
  cohere: "Cohere",
  jina: "Jina AI",
};

function providerName(id: string): string {
  return PROVIDER_NAMES[id] ?? id;
}

function joinNames(names: string[]): string {
  return names.length <= 3 ? names.join(", ") : `${names.slice(0, 3).join(", ")}…`;
}
