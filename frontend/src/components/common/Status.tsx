import { AlertTriangle, Loader2 } from "lucide-react";
import { vi } from "../../i18n/vi";
import { Button } from "./ui";

export function Spinner({ label = vi.common.loading }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2.5 py-16 text-sm text-fg-3" role="status">
      <Loader2 className="size-4 animate-spin text-accent-text" aria-hidden />
      <span>{label}</span>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="rb-card mx-auto flex max-w-md flex-col items-center gap-3 rounded-2xl border border-line bg-surface px-6 py-10 text-center" role="alert">
      <div className="flex size-10 items-center justify-center rounded-xl border border-warn-line bg-warn-soft text-warn">
        <AlertTriangle className="size-5" aria-hidden />
      </div>
      <p className="text-sm leading-relaxed text-fg-2">{message}</p>
      {onRetry && (
        <Button onClick={onRetry}>
          {vi.errors.retry}
        </Button>
      )}
    </div>
  );
}

/** Lỗi nhỏ gọn trong một cột (không chiếm cả màn hình), có nút thử lại. */
export function InlineError({ message, onRetry, className = "" }: { message: string; onRetry?: () => void; className?: string }) {
  return (
    <div className={`flex flex-col items-center gap-2.5 px-4 py-8 text-center ${className}`} role="alert">
      <div className="flex size-8 items-center justify-center rounded-lg border border-warn-line bg-warn-soft text-warn">
        <AlertTriangle className="size-4" aria-hidden />
      </div>
      <p className="text-sm leading-relaxed text-fg-2">{message}</p>
      {onRetry && (
        <Button size="sm" onClick={onRetry}>
          {vi.errors.retry}
        </Button>
      )}
    </div>
  );
}
