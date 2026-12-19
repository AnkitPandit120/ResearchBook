import { useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  BookOpenCheck,
  Check,
  Info,
  Loader2,
  MessageSquareText,
  PenLine,
  SlidersHorizontal,
  TriangleAlert,
} from "lucide-react";
import { ApiError, STALE_SERVER_MESSAGE, api } from "../../api/client";
import { keys, useChatConfig } from "../../api/hooks";
import type { ChatConfig, ChatLength, ChatStyle } from "../../api/types";
import { N, fmtNum, t, tr } from "../../i18n";
import { Button, Dialog, toast } from "../common/ui";

/** Chỉ dẫn tuỳ chỉnh: tối đa 10.000 từ (khớp với kiểm tra ở backend). */
const MAX_WORDS = 10_000;
const MAX_CHARS = 120_000;

function countWords(text: string): number {
  const m = text.match(/\S+/g);
  return m ? m.length : 0;
}

/** Cắt văn bản tại hết từ thứ `limit`, giữ nguyên xuống dòng / định dạng. */
function clipWords(text: string, limit = MAX_WORDS): string {
  text = text.slice(0, MAX_CHARS);
  const re = /\S+/g;
  let i = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    if (++i === limit) return text.slice(0, m.index + m[0].length);
  }
  return text;
}

const fmt = (n: number) => fmtNum(n);

const STYLES: { key: ChatStyle; label: string; hint: string; icon: typeof MessageSquareText }[] = [
  { key: "default", label: N("Mặc định"), hint: N("Trả lời chính xác, có dẫn chứng từ tài liệu"), icon: MessageSquareText },
  { key: "learning", label: N("Hướng dẫn học tập"), hint: N("Giảng giải dễ hiểu, kèm câu hỏi ôn tập"), icon: BookOpenCheck },
  { key: "custom", label: N("Tuỳ chỉnh"), hint: N("Bạn tự đặt vai trò và giọng văn cho AI"), icon: PenLine },
];

const LENGTHS: { key: ChatLength; label: string; hint: string }[] = [
  { key: "short", label: N("Ngắn hơn"), hint: N("Khoảng 80–150 từ, vào thẳng ý chính.") },
  { key: "default", label: N("Vừa"), hint: N("Hỏi nhanh thì vài câu, cần giải thích thì khoảng 250–600 từ.") },
  { key: "long", label: N("Dài hơn"), hint: N("Khoảng 700–1.500 từ, viết kỹ từng ý.") },
  { key: "adaptive", label: N("Linh hoạt"), hint: N("AI tự chọn độ dài: hỏi nhanh thì trả lời gọn, cần phân tích thì viết đầy đủ.") },
];

const PLACEHOLDER = N(
  "Ví dụ: Bạn là giáo viên lịch sử. Giải thích ngắn gọn, dễ hiểu cho học sinh lớp 10, dùng ví dụ đời thường, kết thúc bằng một câu hỏi gợi mở.",
);

/** Nút "Tuỳ chỉnh" cạnh "Xoá cuộc trò chuyện": mở hộp thoại cấu hình phong cách & độ dài. */
export function ChatConfigButton({ notebookId, disabled }: { notebookId: string; disabled?: boolean }) {
  const [open, setOpen] = useState(false);
  const config = useChatConfig(notebookId);
  const active = !!config.data && (config.data.style !== "default" || config.data.length !== "default");
  const label = active
    ? t("Tuỳ chỉnh cuộc trò chuyện ({summary})", { summary: summary(config.data!) })
    : t("Tuỳ chỉnh cuộc trò chuyện");
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        disabled={disabled}
        title={label}
        aria-label={label}
        className={`relative cursor-pointer rounded-lg p-1.5 transition hover:bg-subtle hover:text-fg disabled:opacity-40 ${
          active ? "text-accent-text" : "text-fg-3"
        }`}
      >
        <SlidersHorizontal className="size-3.5" />
        {active && <span className="absolute right-1 top-1 size-1.5 rounded-full bg-accent" aria-hidden />}
      </button>
      {open &&
        (config.data ? (
          <ChatConfigDialog notebookId={notebookId} initial={config.data} onClose={() => setOpen(false)} />
        ) : (
          // Chưa tải xong hoặc tải lỗi: vẫn mở hộp thoại và nói rõ chuyện gì đang xảy ra.
          <Dialog
            open
            onClose={() => setOpen(false)}
            title={t("Tuỳ chỉnh cuộc trò chuyện")}
            footer={
              <Button variant="ghost" onClick={() => setOpen(false)}>
                {t("Đóng")}
              </Button>
            }
          >
            {config.isError ? (
              <div role="alert" className="flex items-start gap-2.5 rounded-xl border border-warn-line bg-warn-soft px-3.5 py-3 text-sm text-warn">
                <TriangleAlert className="mt-0.5 size-4 shrink-0" />
                <div className="space-y-2">
                  <p>
                    {config.error instanceof ApiError && config.error.status === 404
                      ? t(STALE_SERVER_MESSAGE)
                      : t("Không tải được cấu hình cuộc trò chuyện. {error}", { error: config.error.message })}
                  </p>
                  <Button size="sm" onClick={() => void config.refetch()} disabled={config.isFetching}>
                    {config.isFetching ? <Loader2 className="size-3.5 animate-spin" /> : null} {t("Thử lại")}
                  </Button>
                </div>
              </div>
            ) : (
              <div className="flex justify-center py-8" role="status" aria-label={t("Đang tải")}>
                <Loader2 className="size-5 animate-spin text-accent-text" />
              </div>
            )}
          </Dialog>
        ))}
    </>
  );
}

function summary(c: ChatConfig): string {
  const parts: string[] = [];
  if (c.style !== "default") parts.push(t(STYLES.find((s) => s.key === c.style)!.label));
  if (c.length !== "default") parts.push(t(LENGTHS.find((l) => l.key === c.length)!.label));
  return parts.join(", ");
}

function ChatConfigDialog({
  notebookId,
  initial,
  onClose,
}: {
  notebookId: string;
  initial: ChatConfig;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [draft, setDraft] = useState<ChatConfig>(initial);
  const [saving, setSaving] = useState(false);
  const customEmpty = draft.style === "custom" && !draft.custom_prompt.trim();
  const dirty =
    draft.style !== initial.style ||
    draft.length !== initial.length ||
    draft.custom_prompt.trim() !== initial.custom_prompt.trim();

  const save = async () => {
    if (customEmpty) return;
    setSaving(true);
    try {
      const saved = await api.updateChatConfig(notebookId, draft);
      qc.setQueryData(keys.chatConfig(notebookId), saved);
      toast(t("Đã lưu cấu hình cuộc trò chuyện"));
      onClose();
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog
      open
      onClose={onClose}
      title={t("Tuỳ chỉnh cuộc trò chuyện")}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={saving}>
            {t("Huỷ")}
          </Button>
          <Button variant="primary" onClick={save} disabled={saving || customEmpty || !dirty}>
            {saving && <Loader2 className="size-4 animate-spin" />} {t("Lưu")}
          </Button>
        </>
      }
    >
      <p className="text-sm leading-relaxed text-fg-2">
        {t(
          "Chọn cách AI trả lời bạn trong notebook này. Dù chọn kiểu nào, AI vẫn chỉ dựa vào các nguồn bạn đang bật và ghi số trích dẫn để bạn bấm vào kiểm tra lại đoạn gốc.",
        )}
      </p>

      <Section title={t("Kiểu trả lời")}>
        <div role="radiogroup" aria-label={t("Kiểu trả lời")} className="grid gap-2 sm:grid-cols-3">
          {STYLES.map(({ key, label, hint, icon: Icon }) => {
            const on = draft.style === key;
            return (
              <button
                key={key}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => setDraft((d) => (d.style === key ? d : { ...d, style: key }))}
                className={`flex h-full cursor-pointer flex-col items-start gap-1 rounded-xl border px-3 py-2.5 text-left transition-colors duration-100 ${
                  on ? "border-accent bg-accent-soft/60" : "border-line hover:border-line-strong hover:bg-subtle/50"
                }`}
              >
                <span className={`flex items-center gap-1.5 text-[13px] font-medium ${on ? "text-accent-text" : "text-fg"}`}>
                  <Icon className="size-3.5" /> {t(label)}
                </span>
                <span className="text-[11.5px] leading-snug text-fg-3">{t(hint)}</span>
              </button>
            );
          })}
        </div>

        {/* Cùng một chiều cao cho cả 3 kiểu: đổi kiểu không làm hộp thoại co giãn / nhảy vị trí. */}
        <div className="mt-3 h-[11.25rem]">
          {draft.style === "custom" ? (
            <div className="flex h-full flex-col">
              <textarea
                value={draft.custom_prompt}
                onChange={(e) => {
                  const value = e.target.value;
                  // Dán/gõ vượt 10.000 từ: cắt về đúng 10.000 từ và báo cho người dùng biết.
                  const clipped = countWords(value) > MAX_WORDS ? clipWords(value) : value.slice(0, MAX_CHARS);
                  if (clipped !== value)
                    toast(t("Chỉ dẫn tuỳ chỉnh tối đa {max} từ, phần thừa đã bị cắt bớt.", { max: fmt(MAX_WORDS) }), "error");
                  setDraft((d) => ({ ...d, custom_prompt: clipped }));
                }}
                rows={5}
                placeholder={t(PLACEHOLDER)}
                aria-label={t("Hướng dẫn riêng cho AI")}
                aria-invalid={customEmpty}
                className="block min-h-0 w-full flex-1 resize-none rounded-xl border border-line-strong/80 bg-raised px-3.5 py-2.5 text-[13.5px] leading-relaxed text-fg outline-none transition-colors placeholder:text-fg-3 focus:border-accent focus:ring-3 focus:ring-accent-soft"
              />
              <div className="mt-1 flex shrink-0 items-center justify-between gap-3 text-[11px] text-fg-3">
                <span className="min-w-0">{t("Gợi ý: AI là ai, xưng hô ra sao, viết cho ai, trình bày thế nào.")}</span>
                <WordCounter words={countWords(draft.custom_prompt)} />
              </div>
            </div>
          ) : (
            <ModeDetail style={draft.style} />
          )}
        </div>
      </Section>

      <Section
        title={t("Độ dài câu trả lời")}
        info={t(
          "Câu trả lời dài hay ngắn do mục này quyết định. Mức suy luận (cạnh nút gửi) chỉ giúp AI nghĩ kỹ hơn, không làm câu trả lời dài ra.",
        )}
      >
        <div role="radiogroup" aria-label={t("Độ dài câu trả lời")} className="inline-flex gap-0.5 rounded-xl border border-line bg-subtle/75 p-0.5">
          {LENGTHS.map(({ key, label }) => {
            const on = draft.length === key;
            return (
              <button
                key={key}
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => setDraft((d) => ({ ...d, length: key }))}
                className={`inline-flex cursor-pointer items-center gap-1 rounded-lg px-3.5 py-1.5 text-[13px] transition ${
                  on ? "bg-raised font-medium text-fg shadow-[0_1px_2px_rgba(25,24,21,0.06)]" : "text-fg-2 hover:text-fg"
                }`}
              >
                {on && <Check className="size-3.5 text-accent-text" />} {t(label)}
              </button>
            );
          })}
        </div>
        <p className="mt-2 text-[12.5px] leading-relaxed text-fg-2">{t(LENGTHS.find((l) => l.key === draft.length)?.hint ?? "")}</p>
        {draft.style === "custom" && draft.length !== "adaptive" && (
          <p className="mt-1 text-[12px] leading-relaxed text-fg-3">
            {tr("Muốn AI theo lời dặn độ dài trong chỉ dẫn của bạn? Chọn <b>Linh hoạt</b>.", {
              b: (c) => <b className="font-medium text-fg-2">{c}</b>,
            })}
          </p>
        )}
      </Section>

      <p className="mt-5 text-[12px] text-fg-3">{t("Áp dụng từ câu hỏi tiếp theo.")}</p>
    </Dialog>
  );
}

function WordCounter({ words }: { words: number }) {
  const ratio = words / MAX_WORDS;
  const tone = ratio >= 1 ? "font-medium text-danger" : ratio >= 0.9 ? "text-warn" : "";
  return (
    <span className={`shrink-0 tabular-nums ${tone}`} aria-live="polite" title={t("Giới hạn tính theo số từ")}>
      {t("{words}/{max} từ", { words: fmt(words), max: fmt(MAX_WORDS) })}
    </span>
  );
}

function Section({ title, info, children }: { title: string; info?: string; children: ReactNode }) {
  return (
    <div className="mt-5">
      <h3 className="mb-2 flex items-center gap-1.5 text-[12.5px] font-semibold text-fg">
        {title}
        {info && (
          <span title={info} aria-label={info} role="img" className="inline-flex cursor-help text-fg-3 hover:text-fg-2">
            <Info className="size-3.5" />
          </span>
        )}
      </h3>
      {children}
    </div>
  );
}

const MODE_DETAILS: Record<Exclude<ChatStyle, "custom">, { title: string; points: string[] }> = {
  default: {
    title: N("AI trả lời như một nhà nghiên cứu"),
    points: [
      N("Trả lời thẳng vào câu hỏi trước, sau đó mới đưa dẫn chứng."),
      N("Mỗi ý quan trọng đều kèm số trích dẫn để bạn kiểm tra lại tài liệu gốc."),
      N("Nói rõ khi tài liệu không đề cập, hoặc khi các nguồn nói khác nhau."),
    ],
  },
  learning: {
    title: N("Phù hợp khi ôn bài hoặc học kiến thức mới"),
    points: [
      N("Giải thích từng bước, từ ý chính tới chi tiết; định nghĩa thuật ngữ khó."),
      N("Cuối mỗi câu trả lời có phần Ghi nhớ và một câu hỏi để bạn tự kiểm tra."),
      N("Trả lời câu tự kiểm tra ở lượt sau, AI sẽ nhận xét đúng/sai dựa trên tài liệu."),
    ],
  },
};

/** Mô tả ngắn kiểu trả lời đang chọn (Mặc định / Hướng dẫn học tập). */
function ModeDetail({ style }: { style: Exclude<ChatStyle, "custom"> }) {
  const d = MODE_DETAILS[style];
  return (
    <div className="h-full overflow-y-auto rounded-xl border border-line bg-subtle/40 px-3.5 py-3">
      <p className="text-[12.5px] font-medium text-fg">{t(d.title)}</p>
      <ul className="mt-2 space-y-1.5">
        {d.points.map((p) => (
          <li key={p} className="flex items-start gap-2 text-[12.5px] leading-relaxed text-fg-2">
            <Check className="mt-[3px] size-3.5 shrink-0 text-accent-text" aria-hidden />
            {t(p)}
          </li>
        ))}
      </ul>
    </div>
  );
}
