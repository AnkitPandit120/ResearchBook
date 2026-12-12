import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AlertCircle, BrainCircuit, FileText, Loader2, MoreVertical, Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import { keys, useIndexStatus, useSources } from "../../api/hooks";
import type { IndexStatus, Source } from "../../api/types";
import { Popover } from "../common/Popover";
import { InlineError } from "../common/Status";
import { TitleEditor } from "../common/TitleEditor";
import { Button, PanelToggleButton, askConfirm, toast } from "../common/ui";
import AddSourceDialog from "./AddSourceDialog";
import { SourceIcon } from "./SourceIcon";
import SourceViewer, { type Highlight } from "./SourceViewer";

const TYPE_LABEL: Record<string, string> = {
  pdf: "PDF",
  docx: "Word",
  pptx: "Slide",
  xlsx: "Excel",
  txt: "Tệp chữ",
  md: "Markdown",
  text: "Văn bản",
  url: "Web",
  image: "Ảnh",
};

export default function SourcesPanel({
  notebookId,
  viewing,
  highlight,
  onView,
  onCollapse,
}: {
  notebookId: string;
  viewing: string | null;
  highlight: Highlight | null;
  onView: (sourceId: string | null) => void;
  onCollapse?: () => void;
}) {
  const qc = useQueryClient();
  const sources = useSources(notebookId);
  const [adding, setAdding] = useState(false);

  const refresh = () => qc.invalidateQueries({ queryKey: keys.sources(notebookId) });
  const setEnabled = (src: Source, enabled: boolean) => {
    void qc.cancelQueries({ queryKey: keys.sources(notebookId) });
    qc.setQueryData<Source[]>(keys.sources(notebookId), (cur) =>
      cur?.map((s) => (s.id === src.id ? { ...s, enabled } : s)),
    );
    api.updateSource(src.id, { enabled }).catch((e) => toast((e as Error).message, "error")).finally(refresh);
  };

  if (viewing) {
    return <SourceViewer sourceId={viewing} highlight={highlight} onBack={() => onView(null)} />;
  }

  const list = sources.data ?? [];
  const ready = list.filter((s) => s.status === "ready");
  const allOn = ready.length > 0 && ready.every((s) => s.enabled);
  const someOn = ready.some((s) => s.enabled);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-10 items-center justify-between border-b border-line px-3.5 max-lg:hidden">
        <h2 className="flex items-center gap-2 text-[13px] font-semibold tracking-tight text-fg-2">
          <FileText className="size-3.5 text-accent-text" /> Nguồn
        </h2>
        <div className="flex items-center gap-1.5">
          {list.length > 0 && (
            <span className="rounded-md bg-subtle px-1.5 py-0.5 text-[11px] font-medium tabular-nums text-fg-3">
              {list.filter((s) => s.enabled).length}/{list.length}
            </span>
          )}
          {onCollapse && (
            <PanelToggleButton side="left" label="Thu gọn bảng điều khiển nguồn" onClick={onCollapse} />
          )}
        </div>
      </div>

      <div className="px-3 pt-3">
        <Button size="sm" className="h-8.5 w-full rounded-xl text-[13px]" onClick={() => setAdding(true)}>
          <Plus className="size-3.5 text-accent-text" /> Thêm nguồn
        </Button>
        {list.length > 0 && (
          <p className="mt-2 text-center text-[11px] text-fg-3 lg:hidden">
            {list.filter((s) => s.enabled).length}/{list.length} nguồn đang dùng khi chat
          </p>
        )}
      </div>

      {ready.length > 1 && (
        <div className="mx-3 mt-2.5 border-b border-line/70 pb-1.5">
          <label className="flex cursor-pointer items-center justify-between rounded-lg px-2.5 py-1 text-xs text-fg-3 transition hover:bg-subtle hover:text-fg-2">
            <span>Chọn tất cả nguồn</span>
            <input
              type="checkbox"
              checked={allOn}
              ref={(el) => {
                if (el) el.indeterminate = someOn && !allOn;
              }}
              onChange={async (e) => {
                await api.setSourcesEnabled(notebookId, e.target.checked);
                await refresh();
              }}
              className="rb-checkbox"
            />
          </label>
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto px-3 py-2">
        {sources.isPending ? (
          <div className="flex justify-center py-8 text-fg-3" role="status" aria-label="Đang tải nguồn">
            <Loader2 className="size-5 animate-spin text-accent-text" />
          </div>
        ) : sources.isError ? (
          <InlineError message={`Không tải được danh sách nguồn. ${sources.error.message}`} onRetry={() => sources.refetch()} />
        ) : list.length === 0 ? (
          <div className="mt-1 rounded-xl border border-dashed border-line bg-subtle/25 px-4 py-9 text-center text-xs leading-relaxed text-fg-3">
            <FileText className="mx-auto mb-2.5 size-7 text-fg-3/65" />
            Chưa có nguồn nào. Thêm PDF, tài liệu Word, văn bản hoặc trang web để bắt đầu.
          </div>
        ) : (
          <ul className="space-y-0.5">
            {list.map((s) => (
              <SourceRow key={s.id} s={s} onToggle={setEnabled} onOpen={() => onView(s.id)} onChanged={refresh} />
            ))}
          </ul>
        )}
      </div>

      {ready.length > 0 && <IndexBadge notebookId={notebookId} />}

      <AddSourceDialog notebookId={notebookId} open={adding} onClose={() => setAdding(false)} />
    </div>
  );
}

/**
 * Trạng thái "mã hoá" nguồn (RAG): mỗi đoạn được đổi thành vector ý nghĩa để AI tìm đúng đoạn liên
 * quan kể cả khi câu hỏi không trùng từ nào với tài liệu. Chạy trên máy, miễn phí.
 */
function IndexBadge({ notebookId }: { notebookId: string }) {
  const st = useIndexStatus(notebookId).data;
  if (!st) return null;
  const info = indexText(st);
  if (!info) return null;
  const busy = st.phase === "downloading" || st.phase === "indexing";
  const pct =
    st.phase === "downloading"
      ? st.download_total ? Math.floor((st.downloaded / st.download_total) * 100) : 0
      : st.total ? Math.floor((st.embedded / st.total) * 100) : 0;
  const tone = st.phase === "ready" ? "text-ok" : st.phase === "error" || st.phase === "off" ? "text-fg-3" : "text-accent-text";
  return (
    <div
      className="border-t border-line px-3.5 py-2"
      title={info.hint}
      role="status"
      aria-live="polite"
    >
      <div className={`flex items-center gap-2 text-[11.5px] ${tone}`}>
        {busy ? <Loader2 className="size-3.5 shrink-0 animate-spin" /> : <BrainCircuit className="size-3.5 shrink-0" />}
        <span className="min-w-0 flex-1 truncate">{info.text}</span>
        {busy && <span className="shrink-0 tabular-nums">{pct}%</span>}
      </div>
      {busy && (
        <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-muted">
          <div className="h-full rounded-full bg-accent transition-[width] duration-500" style={{ width: `${Math.max(pct, 2)}%` }} />
        </div>
      )}
    </div>
  );
}

/** Chữ hiển thị theo góc nhìn người dùng: AI đã "đọc hiểu" nguồn tới đâu, không nói thuật ngữ kỹ thuật. */
function indexText(st: IndexStatus): { text: string; hint: string } | null {
  switch (st.phase) {
    case "ready":
      return {
        text: "AI đã đọc hiểu xong nguồn",
        hint: "Bạn có thể hỏi bằng lời của mình (không cần đúng từ trong tài liệu), AI vẫn tìm ra đúng đoạn liên quan.",
      };
    case "indexing":
      return {
        text: "AI đang đọc hiểu nguồn…",
        hint: "Vẫn hỏi được ngay. Khi đọc xong, AI hiểu câu hỏi tốt hơn (kể cả khi bạn hỏi bằng lời của mình). Chạy trên máy bạn, miễn phí.",
      };
    case "downloading":
      return {
        text: "Đang chuẩn bị bộ đọc hiểu (chỉ lần đầu)…",
        hint: "Tải một lần khoảng 130 MB. Trong lúc chờ, AI vẫn tìm theo từ khoá như bình thường.",
      };
    case "error":
      return {
        text: "Chưa chuẩn bị được bộ đọc hiểu",
        hint: st.message ?? "Kiểm tra kết nối mạng. AI vẫn tìm theo từ khoá và sẽ tự thử lại sau.",
      };
    default:
      return st.message ? { text: "Đang tìm theo từ khoá", hint: st.message } : null;
  }
}

function SourceRow({
  s,
  onToggle,
  onOpen,
  onChanged,
}: {
  s: Source;
  onToggle: (s: Source, enabled: boolean) => void;
  onOpen: () => void;
  onChanged: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [checked, setChecked] = useState(s.enabled);
  useEffect(() => setChecked(s.enabled), [s.enabled]);
  const processing = s.status === "processing" || s.status === "pending";
  const failed = s.status === "error";

  return (
    <li className="group rounded-xl transition-colors hover:bg-subtle/70">
      <div className="flex items-center gap-2.5 px-2.5 py-2">
        {processing ? (
          <Loader2 className="size-4 shrink-0 animate-spin text-accent-text" aria-label="Đang xử lý" />
        ) : failed ? (
          <AlertCircle className="size-4 shrink-0 text-danger" aria-label="Lỗi" />
        ) : (
          <SourceIcon type={s.type} />
        )}
        <div className="min-w-0 flex-1">
          {editing ? (
            <TitleEditor
              initial={s.title}
              className="text-[13px]"
              onCancel={() => setEditing(false)}
              onSave={async (title) => {
                setEditing(false);
                await api.updateSource(s.id, { title }).catch((e) => toast((e as Error).message, "error"));
                onChanged();
              }}
            />
          ) : (
            <button
              type="button"
              onClick={onOpen}
              disabled={s.status !== "ready"}
              title={s.title}
              className={`block w-full cursor-pointer truncate text-left text-[13px] font-medium transition disabled:cursor-default ${
                checked ? "text-fg" : "text-fg-2"
              }`}
            >
              {s.title}
            </button>
          )}
          <div className="truncate text-[11px] text-fg-3">
            {processing
              ? s.type === "image" || s.type === "pdf"
                ? "Đang xử lý (có thể cần AI đọc chữ)…"
                : "Đang xử lý…"
              : failed
                ? "Lỗi xử lý"
                : describe(s)}
          </div>
        </div>
        <Popover
          align="right"
          side="bottom"
          trigger={(open, toggle) => (
            <button
              type="button"
              onClick={toggle}
              aria-label="Tuỳ chọn nguồn"
              className={`cursor-pointer rounded-lg p-1 text-fg-3 transition hover:bg-muted hover:text-fg ${
                open ? "bg-muted text-fg" : "opacity-0 group-hover:opacity-100 focus:opacity-100"
              }`}
            >
              <MoreVertical className="size-3.5" />
            </button>
          )}
        >
          {(close) => (
            <div className="w-40">
              <MenuItem icon={Pencil} label="Đổi tên" onClick={() => { close(); setEditing(true); }} />
              {failed && (
                <MenuItem
                  icon={RotateCcw}
                  label="Xử lý lại"
                  onClick={async () => {
                    close();
                    await api.reprocessSource(s.id).catch((e) => toast((e as Error).message, "error"));
                    onChanged();
                  }}
                />
              )}
              <MenuItem
                icon={Trash2}
                label="Xoá"
                danger
                onClick={async () => {
                  close();
                  const ok = await askConfirm({
                    title: "Xoá nguồn tài liệu?",
                    message: `Nguồn "${s.title}" sẽ bị gỡ vĩnh viễn khỏi notebook này.`,
                    confirmLabel: "Xoá nguồn",
                    danger: true,
                  });
                  if (!ok) return;
                  await api.deleteSource(s.id).catch((e) => toast((e as Error).message, "error"));
                  onChanged();
                }}
              />
            </div>
          )}
        </Popover>
        <input
          type="checkbox"
          checked={checked}
          disabled={s.status !== "ready"}
          onChange={(e) => {
            setChecked(e.target.checked);
            onToggle(s, e.target.checked);
          }}
          aria-label={`Dùng nguồn "${s.title}" khi chat`}
          title={s.status === "ready" ? (s.enabled ? "Đang dùng khi chat" : "Không dùng khi chat") : "Nguồn chưa sẵn sàng"}
          className="rb-checkbox shrink-0"
        />
      </div>
      {failed && s.error && <p className="px-9 pb-2 text-[11px] leading-snug text-danger">{s.error}</p>}
    </li>
  );
}

function MenuItem({
  icon: Icon,
  label,
  onClick,
  danger,
}: {
  icon: typeof Pencil;
  label: string;
  onClick: () => void;
  danger?: boolean;
}) {
  return (
    <button
      type="button"
      role="menuitem"
      onClick={onClick}
      className={`flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-[13px] transition ${
        danger ? "text-danger hover:bg-danger-soft" : "text-fg hover:bg-subtle"
      }`}
    >
      <Icon className="size-3.5" /> {label}
    </button>
  );
}

function describe(s: Source): string {
  const parts: string[] = [];
  if (s.type === "url" && s.url) {
    try {
      parts.push(new URL(s.url).hostname.replace(/^www\./, ""));
    } catch {
      parts.push("Web");
    }
  } else if (TYPE_LABEL[s.type]) {
    parts.push(TYPE_LABEL[s.type]);
  }
  if (s.page_count) parts.push(s.type === "pptx" ? `${s.page_count} slide` : `${s.page_count} trang`);
  if (s.ocr_model) parts.push("OCR");
  return parts.join(" · ") || "Sẵn sàng";
}
