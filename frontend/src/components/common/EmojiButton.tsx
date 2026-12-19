import type { MouseEvent } from "react";
import { EmojiPicker } from "./EmojiPicker";
import { Popover } from "./Popover";
import { t } from "../../i18n";

/**
 * Ô emoji của notebook: bấm để mở bộ chọn emoji đầy đủ (trang danh sách và trong notebook).
 * Bấm vào ô không mở notebook (chặn sự kiện lan ra thẻ / dòng).
 */
export function EmojiButton({
  value,
  onChange,
  className,
  title = t("Đổi biểu tượng"),
  side = "bottom",
  align = "left",
}: {
  value: string | null | undefined;
  onChange: (emoji: string) => void;
  className: string;
  title?: string;
  side?: "top" | "bottom";
  align?: "left" | "right";
}) {
  const stop = (e: MouseEvent) => e.stopPropagation();
  return (
    <div onClick={stop} onKeyDown={(e) => e.stopPropagation()} className="shrink-0">
      <Popover
        side={side}
        align={align}
        role="dialog"
        trigger={(open, toggle) => (
          <button
            type="button"
            onClick={toggle}
            aria-haspopup="dialog"
            aria-expanded={open}
            aria-label={t("{title} (hiện tại: {emoji})", { title, emoji: value || "📒" })}
            title={title}
            className={`font-emoji cursor-pointer transition hover:border-line-strong hover:bg-subtle focus-visible:outline-2 focus-visible:outline-accent ${
              open ? "ring-2 ring-accent/40" : ""
            } ${className}`}
          >
            {value || "📒"}
          </button>
        )}
      >
        {(close) => (
          <EmojiPicker
            value={value}
            onPick={(e) => {
              close();
              if (e !== value) onChange(e);
            }}
          />
        )}
      </Popover>
    </div>
  );
}
