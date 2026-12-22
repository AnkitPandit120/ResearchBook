import { useEffect, type ReactNode } from "react";
import { Maximize2, X } from "lucide-react";
import { t } from "../../../i18n";

/** Khung ảnh minh hoạ động và chế độ xem to, dùng chung cho Cài đặt → Giới thiệu và Cài đặt → MCP. */

/**
 * Ảnh minh hoạ động của một bước. Cả khung là nút "xem to" (nút phủ lên trên, không lồng trong nút) để người
 * dùng không tưởng nhầm các nút vẽ trong ảnh là nút thật. alt, caption: chữ đã dịch.
 */
export function GuideFigure({
  alt,
  caption,
  narrow,
  onZoom,
  children,
}: {
  alt: string;
  caption: string;
  narrow?: boolean;
  onZoom: () => void;
  children: ReactNode;
}) {
  return (
    <figure className={narrow ? "md:w-full md:max-w-[22rem] md:justify-self-center" : ""}>
      <div className="group relative overflow-hidden rounded-xl border border-line shadow-[0_1px_3px_rgba(25,24,21,0.08)] transition hover:border-line-strong hover:shadow-[0_4px_14px_rgba(25,24,21,0.12)]">
        {children}
        <button
          type="button"
          onClick={onZoom}
          aria-label={t("Xem to ảnh: {name}", { name: alt })}
          className="absolute inset-0 cursor-zoom-in rounded-xl focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent"
        >
          <span className="absolute right-2 top-2 flex size-7 items-center justify-center rounded-lg border border-line bg-raised/90 text-fg-2 opacity-0 shadow-sm transition group-hover:opacity-100 group-focus-within:opacity-100">
            <Maximize2 className="size-3.5" aria-hidden />
          </span>
        </button>
      </div>
      <figcaption className="mt-1.5 text-center text-xs text-fg-3">{caption}</figcaption>
    </figure>
  );
}

/** Xem to (ảnh hoặc ảnh minh hoạ động): bấm ra ngoài, nút X hoặc phím Esc để đóng. */
export function Lightbox({ label, onClose, children }: { label: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [onClose]);
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={label}
      onClick={onClose}
      className="fixed inset-0 z-[90] flex items-center justify-center bg-black/75 p-3 backdrop-blur-[2px] sm:p-8"
    >
      <button
        type="button"
        onClick={onClose}
        aria-label={t("Đóng")}
        className="absolute right-3 top-3 inline-flex size-9 cursor-pointer items-center justify-center rounded-full bg-white/15 text-white transition hover:bg-white/25"
      >
        <X className="size-5" />
      </button>
      {children}
    </div>
  );
}

/** Ảnh minh hoạ động phóng to vừa màn hình (giữ tỉ lệ rộng / cao của khung, vẽ lại nên vẫn sắc nét). */
export function ZoomScene({ ratio, children }: { ratio: number; children: ReactNode }) {
  return (
    <div
      onClick={(e) => e.stopPropagation()}
      className="overflow-hidden rounded-xl border border-line shadow-2xl"
      style={{ width: `min(100%, 60rem, calc((100dvh - 4rem) * ${ratio}))` }}
    >
      {children}
    </div>
  );
}
