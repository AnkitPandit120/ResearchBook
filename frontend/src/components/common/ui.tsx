import { forwardRef, useEffect, useLayoutEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { AlertCircle, CheckCircle2, PanelLeft, PanelRight, X } from "lucide-react";
import { t } from "../../i18n";

// ------------------------------------------------------------------ nút

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary:
    "border border-transparent bg-accent text-accent-fg shadow-[0_1px_2px_rgba(25,24,21,0.14),inset_0_1px_0_rgba(255,255,255,0.16)] hover:bg-accent-hover active:translate-y-px",
  secondary:
    "border border-line-strong/80 bg-raised text-fg shadow-[0_1px_2px_rgba(25,24,21,0.04)] hover:border-line-strong hover:bg-subtle active:translate-y-px",
  ghost: "border border-transparent text-fg-2 hover:bg-subtle hover:text-fg",
  danger: "border border-danger-line bg-danger-soft text-danger hover:brightness-95 active:translate-y-px",
};

export const Button = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md" }
>(function Button({ variant = "secondary", size = "md", className = "", ...rest }, ref) {
  const sz = size === "sm" ? "h-8 px-3 text-xs rounded-lg" : "h-9 px-3.5 text-[13.5px] rounded-xl";
  return (
    <button
      ref={ref}
      type="button"
      {...rest}
      className={`inline-flex cursor-pointer items-center justify-center gap-1.5 font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:pointer-events-none disabled:opacity-50 ${sz} ${VARIANTS[variant]} ${className}`}
    />
  );
});

export function IconButton({
  label,
  className = "",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      {...rest}
      className={`inline-flex cursor-pointer items-center justify-center rounded-lg p-1.5 text-fg-3 transition hover:bg-subtle hover:text-fg focus-visible:outline-2 focus-visible:outline-accent disabled:pointer-events-none disabled:opacity-40 ${className}`}
    />
  );
}

/**
 * Nút đóng/mở bảng bên (Studio / Nguồn) kèm chú giải nổi tức thì như mẫu NotebookLM.
 * Vẽ chú giải bằng portal để không bị cắt bởi overflow-hidden khi cột thu nhỏ thành thanh dọc.
 */
export function PanelToggleButton({
  side,
  label,
  onClick,
}: {
  side: "left" | "right";
  label: string;
  onClick: () => void;
}) {
  const Icon = side === "right" ? PanelRight : PanelLeft;
  const btnRef = useRef<HTMLButtonElement>(null);
  const tipRef = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);

  useLayoutEffect(() => {
    if (!hover || !btnRef.current) return;
    const place = () => {
      if (!btnRef.current) return;
      const r = btnRef.current.getBoundingClientRect();
      const w = tipRef.current?.offsetWidth ?? 180;
      const rawLeft = side === "right" ? r.right - w : r.left;
      const left = Math.min(Math.max(8, rawLeft), window.innerWidth - w - 8);
      const top = r.bottom + 6;
      setPos({ left, top });
    };
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [hover, side, label]);

  return (
    <>
      <button
        ref={btnRef}
        type="button"
        aria-label={label}
        onClick={() => {
          setHover(false);
          onClick();
        }}
        onMouseEnter={() => setHover(true)}
        onMouseLeave={() => setHover(false)}
        onFocus={() => setHover(true)}
        onBlur={() => setHover(false)}
        className="inline-flex size-7 cursor-pointer items-center justify-center rounded-lg text-fg-3 transition hover:bg-subtle hover:text-fg focus-visible:outline-2 focus-visible:outline-accent"
      >
        <Icon className="size-4" />
      </button>
      {hover &&
        createPortal(
          <div
            ref={tipRef}
            role="tooltip"
            style={{ left: pos?.left ?? -9999, top: pos?.top ?? -9999 }}
            className="rb-pop pointer-events-none fixed z-[70] max-w-[13.5rem] rounded-xl bg-fg px-3 py-2 text-left text-xs font-medium leading-snug text-surface shadow-lg"
          >
            {label}
          </div>,
          document.body,
        )}
    </>
  );
}

// ------------------------------------------------------------------ hộp thoại

export function Dialog({
  open,
  onClose,
  title,
  children,
  footer,
  wide,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  // onClose thường là hàm viết thẳng trong JSX (mỗi lần render một hàm mới). KHÔNG đưa nó vào phụ thuộc
  // của effect bên dưới: nếu không, mỗi phím gõ (render lại) sẽ chạy lại effect -> trả focus về ô
  // trước đó (con trỏ "nhảy" sang ô khác) và focus lại liên tục làm bộ gõ tiếng Việt bị khựng.
  const onCloseRef = useRef(onClose);
  const backdropDown = useRef(false);
  useLayoutEffect(() => {
    onCloseRef.current = onClose;
  });
  // Chỉ chạy khi mở / đóng: lắng nghe Esc, focus vào hộp thoại, đóng thì trả focus về chỗ cũ.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onCloseRef.current();
    document.addEventListener("keydown", onKey);
    const prev = document.activeElement as HTMLElement | null;
    // Ô nhập có autoFocus bên trong đã nhận focus thì giữ nguyên, không giành về khung hộp thoại.
    if (!ref.current?.contains(document.activeElement)) ref.current?.focus();
    return () => {
      document.removeEventListener("keydown", onKey);
      prev?.focus?.();
    };
  }, [open]);
  if (!open) return null;
  // Vẽ qua portal trên document.body: hộp thoại mở từ trong một cột (vd. khung Trò chuyện) vẫn phủ đúng
  // toàn màn hình. Nền tối KHÔNG làm mờ (backdrop-blur): trên máy yếu, làm mờ cả màn hình khiến gõ chữ
  // trong hộp thoại bị giật.
  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-0 sm:items-center sm:p-4 dark:bg-black/70"
      // Chỉ đóng khi bấm VÀ thả chuột ở nền tối (bôi đen chữ trong ô nhập rồi kéo ra ngoài không đóng
      // hộp thoại, không mất chữ đang gõ).
      onMouseDown={(e) => {
        backdropDown.current = e.target === e.currentTarget;
      }}
      onMouseUp={(e) => {
        if (backdropDown.current && e.target === e.currentTarget) onClose();
        backdropDown.current = false;
      }}
    >
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        className={`rb-float rb-pop flex max-h-[92vh] w-full flex-col rounded-t-2xl border border-line bg-raised outline-none sm:rounded-2xl ${wide ? "sm:max-w-3xl" : "sm:max-w-lg"}`}
      >
        <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
          <h2 className="font-serif text-[18px] font-medium tracking-tight text-fg">{title}</h2>
          <IconButton label={t("Đóng")} onClick={onClose}>
            <X className="size-4" />
          </IconButton>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-line bg-subtle/30 px-5 py-3">{footer}</div>}
      </div>
    </div>,
    document.body,
  );
}

// ------------------------------------------------------------------ hộp thoại xác nhận (thay window.confirm)

export interface ConfirmOptions {
  title: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
}

type ConfirmHandler = (opts: ConfirmOptions) => Promise<boolean>;
let openConfirmModal: ConfirmHandler = (opts) => Promise.resolve(window.confirm(opts.message));

export function askConfirm(opts: ConfirmOptions): Promise<boolean> {
  return openConfirmModal(opts);
}

export function ConfirmHost() {
  const [req, setReq] = useState<(ConfirmOptions & { resolve: (ok: boolean) => void }) | null>(null);
  const confirmBtnRef = useRef<HTMLButtonElement>(null);
  const cancelBtnRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    openConfirmModal = (opts) =>
      new Promise<boolean>((resolve) => {
        setReq({ ...opts, resolve });
      });
    return () => {
      openConfirmModal = (opts) => Promise.resolve(window.confirm(opts.message));
    };
  }, []);

  useEffect(() => {
    if (!req) return;
    const prev = document.activeElement as HTMLElement | null;
    // Thao tác nguy hiểm (xoá): con trỏ ở nút Huỷ để lỡ nhấn Enter cũng không xoá nhầm.
    (req.danger ? cancelBtnRef : confirmBtnRef).current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        req.resolve(false);
        setReq(null);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      prev?.focus?.();
    };
  }, [req]);

  if (!req) return null;

  const finish = (ok: boolean) => {
    req.resolve(ok);
    setReq(null);
  };

  return (
    <div
      className="fixed inset-0 z-[75] flex items-end justify-center bg-black/45 p-0 backdrop-blur-[2px] sm:items-center sm:p-4 dark:bg-black/65"
      onMouseDown={() => finish(false)}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="rb-confirm-title"
        aria-describedby="rb-confirm-desc"
        onMouseDown={(e) => e.stopPropagation()}
        className="rb-float rb-pop w-full rounded-t-2xl border border-line bg-raised p-5 outline-none sm:max-w-[26rem] sm:rounded-2xl"
      >
        <h2 id="rb-confirm-title" className="font-serif text-[18px] font-medium tracking-tight text-fg">
          {req.title}
        </h2>
        <p id="rb-confirm-desc" className="mt-2 text-sm leading-relaxed text-fg-2">
          {req.message}
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <Button ref={cancelBtnRef} variant="secondary" onClick={() => finish(false)}>
            {req.cancelLabel ?? t("Huỷ")}
          </Button>
          <Button
            ref={confirmBtnRef}
            variant={req.danger ? "danger" : "primary"}
            onClick={() => finish(true)}
          >
            {req.confirmLabel ?? t("Xác nhận")}
          </Button>
        </div>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ thông báo nhỏ (toast)

type ToastFn = (message: string, kind?: "ok" | "error") => void;
let pushToast: ToastFn = () => {};
export const toast: ToastFn = (m, k) => pushToast(m, k);

export function Toaster() {
  const [items, setItems] = useStateList();
  useEffect(() => {
    pushToast = (message, kind = "ok") => {
      const id = Math.random().toString(36).slice(2);
      setItems((cur) => [...cur.slice(-2), { id, message, kind }]);
      window.setTimeout(() => setItems((cur) => cur.filter((x) => x.id !== id)), 3200);
    };
    return () => {
      pushToast = () => {};
    };
  }, [setItems]);
  return (
    <div
      className="pointer-events-none fixed inset-x-0 bottom-24 z-[60] flex flex-col items-center gap-2 px-4 sm:bottom-28"
      aria-live="polite"
    >
      {items.map((item) => (
        <div
          key={item.id}
          className={`rb-float rb-pop pointer-events-auto flex items-center gap-2 rounded-xl border px-4 py-2.5 text-sm font-medium ${
            item.kind === "error"
              ? "border-danger-line bg-danger-soft text-danger"
              : "border-line-strong/80 bg-raised text-fg"
          }`}
        >
          {item.kind === "error" ? (
            <AlertCircle className="size-4 shrink-0 text-danger" />
          ) : (
            <CheckCircle2 className="size-4 shrink-0 text-ok" />
          )}
          <span>{item.message}</span>
        </div>
      ))}
    </div>
  );
}

function useStateList() {
  return useState<{ id: string; message: string; kind: "ok" | "error" }[]>([]);
}
