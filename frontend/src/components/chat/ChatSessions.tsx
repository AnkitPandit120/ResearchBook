import { useState } from "react";
import { Check, ChevronDown, History, MessageSquarePlus, Pencil, Trash2, X } from "lucide-react";
import type { ChatSession } from "../../api/types";
import { fmtDate, t } from "../../i18n";
import { Popover } from "../common/Popover";

interface Props {
  sessions: ChatSession[];
  activeId: string | null;
  disabled?: boolean;
  onSelect: (id: string) => void;
  onNew: () => void;
  onRename: (id: string, title: string) => Promise<void>;
  onDelete: (session: ChatSession) => Promise<void>;
}

export function sessionLabel(s: ChatSession | null | undefined): string {
  return s?.title?.trim() || t("Cuộc trò chuyện mới");
}

export function ChatSessionMenu({ sessions, activeId, disabled, onSelect, onNew, onRename, onDelete }: Props) {
  const active = sessions.find((s) => s.id === activeId) ?? null;
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  const saveRename = async (id: string) => {
    const title = draft.trim();
    if (!title) return setEditing(null);
    await onRename(id, title);
    setEditing(null);
  };

  return (
    <Popover
      align="right"
      side="bottom"
      trigger={(open, toggle) => (
        <button
          type="button"
          onClick={toggle}
          disabled={disabled}
          aria-haspopup="menu"
          aria-expanded={open}
          title={t("Các cuộc trò chuyện của notebook này")}
          className={`inline-flex h-7 max-w-[15rem] cursor-pointer items-center gap-1.5 rounded-lg border px-2 text-xs font-medium transition disabled:opacity-40 ${
            open ? "border-line-strong bg-subtle text-fg" : "border-line text-fg-2 hover:border-line-strong hover:bg-subtle hover:text-fg"
          }`}
        >
          <History className="size-3.5 shrink-0 text-accent-text" />
          <span className="truncate">{sessionLabel(active)}</span>
          {sessions.length > 1 && <span className="shrink-0 text-fg-3">{sessions.length}</span>}
          <ChevronDown className="size-3 shrink-0 text-fg-3" />
        </button>
      )}
    >
      {(close) => (
        <div className="w-80">
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              close();
              onNew();
            }}
            className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] font-medium text-accent-text transition hover:bg-subtle"
          >
            <MessageSquarePlus className="size-4" /> {t("Cuộc trò chuyện mới")}
          </button>
          {sessions.length > 0 && <div className="my-1 border-t border-line" />}
          {sessions.length === 0 && (
            <p className="px-2.5 py-2 text-xs text-fg-3">{t("Chưa có cuộc trò chuyện nào.")}</p>
          )}
          {sessions.map((s) =>
            editing === s.id ? (
              <div key={s.id} className="flex items-center gap-1 rounded-lg bg-subtle px-1.5 py-1">
                <input
                  autoFocus
                  value={draft}
                  maxLength={200}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                      e.preventDefault();
                      void saveRename(s.id);
                    }
                  }}
                  aria-label={t("Tên cuộc trò chuyện")}
                  className="min-w-0 flex-1 rounded-md border border-line bg-raised px-2 py-1 text-[13px] text-fg outline-none focus:border-accent"
                />
                <button
                  type="button"
                  onClick={() => void saveRename(s.id)}
                  title={t("Lưu")}
                  aria-label={t("Lưu")}
                  className="cursor-pointer rounded-md p-1 text-fg-3 hover:bg-raised hover:text-fg"
                >
                  <Check className="size-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setEditing(null)}
                  title={t("Huỷ")}
                  aria-label={t("Huỷ")}
                  className="cursor-pointer rounded-md p-1 text-fg-3 hover:bg-raised hover:text-fg"
                >
                  <X className="size-3.5" />
                </button>
              </div>
            ) : (
              <div
                key={s.id}
                className={`group/session flex items-center gap-1 rounded-lg pr-1 transition hover:bg-subtle ${
                  s.id === activeId ? "bg-subtle" : ""
                }`}
              >
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    close();
                    onSelect(s.id);
                  }}
                  className="min-w-0 flex-1 cursor-pointer px-2.5 py-1.5 text-left"
                >
                  <span className={`block truncate text-[13px] ${s.id === activeId ? "font-semibold text-fg" : "text-fg"}`}>
                    {sessionLabel(s)}
                  </span>
                  <span className="block text-[11px] text-fg-3">
                    {fmtDate(s.updated_at, { dateStyle: "medium", timeStyle: "short" })} ·{" "}
                    {t("{n} tin nhắn", { n: s.message_count })}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDraft(s.title ?? "");
                    setEditing(s.id);
                  }}
                  title={t("Đổi tên")}
                  aria-label={t("Đổi tên")}
                  className="cursor-pointer rounded-md p-1 text-fg-3 opacity-0 transition hover:bg-raised hover:text-fg focus-visible:opacity-100 group-hover/session:opacity-100 max-sm:opacity-100"
                >
                  <Pencil className="size-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    close();
                    void onDelete(s);
                  }}
                  title={t("Xoá cuộc trò chuyện||xoá hẳn phiên")}
                  aria-label={t("Xoá cuộc trò chuyện||xoá hẳn phiên")}
                  className="cursor-pointer rounded-md p-1 text-fg-3 opacity-0 transition hover:bg-raised hover:text-danger focus-visible:opacity-100 group-hover/session:opacity-100 max-sm:opacity-100"
                >
                  <Trash2 className="size-3.5" />
                </button>
              </div>
            ),
          )}
        </div>
      )}
    </Popover>
  );
}
