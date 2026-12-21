import { useRef } from "react";
import { Bold, Italic, Strikethrough, Underline } from "lucide-react";
import { N, t } from "../../i18n";
import { shortcutFormat, toggleFormat, type InlineFormat } from "./noteFormat";

/**
 * Ô sửa nội dung ghi chú (Studio → ghi chú → Sửa nội dung) có thanh định dạng: in đậm, in nghiêng, gạch chân, gạch
 * ngang (bấm nút hoặc Ctrl + B / I / U, Ctrl + Shift + X). Chữ lưu dạng Markdown (noteFormat.ts), hiển thị trong ghi chú
 * và giữ nguyên khi tải về .md / .docx.
 * Sửa chữ bằng execCommand("insertText") để Ctrl + Z hoàn tác được như gõ tay; trình duyệt không hỗ trợ thì đặt giá trị
 * mới qua onChange.
 */

const BUTTONS: { kind: InlineFormat; icon: typeof Bold; label: string; keys: string }[] = [
  { kind: "bold", icon: Bold, label: N("In đậm"), keys: "Ctrl+B" },
  { kind: "italic", icon: Italic, label: N("In nghiêng"), keys: "Ctrl+I" },
  { kind: "underline", icon: Underline, label: N("Gạch chân"), keys: "Ctrl+U" },
  { kind: "strike", icon: Strikethrough, label: N("Gạch ngang"), keys: "Ctrl+Shift+X" },
];

export function MarkdownEditor({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);

  const apply = (kind: InlineFormat) => {
    const el = ref.current;
    if (!el) return;
    const edit = toggleFormat(el.value, el.selectionStart, el.selectionEnd, kind);
    el.focus();
    el.setSelectionRange(edit.from, edit.to);
    let done = false;
    try {
      done = document.execCommand("insertText", false, edit.insert);
    } catch {
      done = false;
    }
    if (!done || el.value.slice(edit.from, edit.from + edit.insert.length) !== edit.insert) {
      onChange(el.value.slice(0, edit.from) + edit.insert + el.value.slice(edit.to));
    }
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(edit.selStart, edit.selEnd);
    });
  };

  return (
    <div className="flex h-full min-h-64 flex-col overflow-hidden rounded-xl border border-line-strong/75 bg-raised transition focus-within:border-accent focus-within:ring-3 focus-within:ring-accent-soft">
      <div role="toolbar" aria-label={t("Định dạng chữ")} className="flex items-center gap-0.5 border-b border-line/80 px-1.5 py-1">
        {BUTTONS.map(({ kind, icon: Icon, label, keys }) => (
          <button
            key={kind}
            type="button"
            title={`${t(label)} (${keys})`}
            aria-label={t(label)}
            // Giữ đoạn đang chọn trong ô nhập khi bấm nút.
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => apply(kind)}
            className="inline-flex size-7 cursor-pointer items-center justify-center rounded-md text-fg-2 transition hover:bg-subtle hover:text-fg"
          >
            <Icon className="size-[15px]" strokeWidth={kind === "bold" ? 2.6 : 2} />
          </button>
        ))}
      </div>
      <textarea
        ref={ref}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          const kind = shortcutFormat(e);
          if (kind) {
            e.preventDefault();
            apply(kind);
          }
        }}
        autoFocus
        placeholder={placeholder}
        className="min-h-0 w-full flex-1 resize-none bg-transparent p-3.5 text-sm leading-relaxed text-fg outline-none"
      />
    </div>
  );
}
