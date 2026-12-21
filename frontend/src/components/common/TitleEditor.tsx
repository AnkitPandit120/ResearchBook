import { useEffect, useRef, useState } from "react";
import { t } from "../../i18n";

interface Props {
  initial: string;
  onSave: (title: string) => void;
  onCancel: () => void;
  className?: string;
}

/** Ô nhập đổi tên: Enter để lưu, Esc để huỷ, bấm ra ngoài cũng lưu. */
export function TitleEditor({ initial, onSave, onCancel, className = "" }: Props) {
  const [value, setValue] = useState(initial);
  const ref = useRef<HTMLInputElement>(null);
  const done = useRef(false);

  useEffect(() => {
    ref.current?.focus();
    ref.current?.select();
  }, []);

  const commit = () => {
    if (done.current) return;
    done.current = true;
    const title = value.trim();
    if (title && title !== initial) onSave(title);
    else onCancel();
  };

  return (
    <input
      ref={ref}
      value={value}
      maxLength={200}
      aria-label={t("Tên notebook")}
      placeholder={t("Tên notebook")}
      onChange={(e) => setValue(e.target.value)}
      onBlur={commit}
      onClick={(e) => e.stopPropagation()}
      onKeyDown={(e) => {
        if (e.nativeEvent.isComposing || e.keyCode === 229) return;
        if (e.key === "Enter") {
          e.preventDefault();
          commit();
        } else if (e.key === "Escape") {
          done.current = true;
          onCancel();
        }
      }}
      className={`w-full rounded-lg border border-accent/80 bg-raised px-2.5 py-1 text-fg outline-none ring-2 ring-accent-soft ${className}`}
    />
  );
}
