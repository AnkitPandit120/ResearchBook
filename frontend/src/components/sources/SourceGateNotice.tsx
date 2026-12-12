import { Loader2, Lock } from "lucide-react";
import type { SourceGate } from "../../api/hooks";
import { vi } from "../../i18n/vi";

/** Thông báo khoá chat/Studio khi chưa có nguồn đang bật nào dùng được. */
export function SourceGateNotice({
  gate,
  onOpenSources,
  sourcesOpen,
  className = "",
}: {
  gate: SourceGate;
  onOpenSources?: () => void;
  /** Cột Nguồn đang mở trên màn hình rộng: ẩn nút "Mở cột Nguồn" ở đó. */
  sourcesOpen?: boolean;
  className?: string;
}) {
  if (gate.ready || !gate.reason) return null;
  const Icon = gate.processing ? Loader2 : Lock;
  return (
    <div
      role="status"
      className={`flex items-center gap-2 rounded-xl border border-line bg-subtle/60 px-3 py-2 text-xs leading-snug text-fg-2 ${className}`}
    >
      <Icon className={`size-3.5 shrink-0 text-fg-3 ${gate.processing ? "animate-spin" : ""}`} aria-hidden />
      <span className="min-w-0 flex-1">{gate.reason}</span>
      {onOpenSources && (
        <button
          type="button"
          onClick={onOpenSources}
          className={`shrink-0 cursor-pointer rounded-md px-1.5 py-0.5 font-medium text-accent-text transition hover:bg-accent-soft ${
            sourcesOpen ? "lg:hidden" : ""
          }`}
        >
          {vi.sourceGate.open}
        </button>
      )}
    </div>
  );
}
