import { forwardRef, useState, type InputHTMLAttributes } from "react";
import { Eye, EyeOff } from "lucide-react";
import { t } from "../../i18n";

export const INPUT_CLASS =
  "w-full rounded-xl border border-line-strong/75 bg-surface px-3.5 py-2 text-sm text-fg outline-none transition placeholder:text-fg-3 focus:border-accent focus:ring-3 focus:ring-accent-soft aria-[invalid=true]:border-danger aria-[invalid=true]:focus:ring-danger-soft";

/** Ô mật khẩu có nút hiện / ẩn. */
export const PasswordInput = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function PasswordInput(
  { className = "", ...rest },
  ref,
) {
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <input
        ref={ref}
        type={show ? "text" : "password"}
        spellCheck={false}
        autoCapitalize="off"
        maxLength={128}
        {...rest}
        className={`${INPUT_CLASS} pr-10 ${className}`}
      />
      <button
        type="button"
        onClick={() => setShow((v) => !v)}
        aria-label={show ? t("Ẩn mật khẩu") : t("Hiện mật khẩu")}
        title={show ? t("Ẩn mật khẩu") : t("Hiện mật khẩu")}
        className="absolute right-1.5 top-1/2 inline-flex size-7 -translate-y-1/2 cursor-pointer items-center justify-center rounded-lg text-fg-3 transition hover:bg-subtle hover:text-fg"
      >
        {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
      </button>
    </div>
  );
});

/** Nhãn + ô nhập + lỗi / gợi ý bên dưới. */
export function Field({
  label,
  htmlFor,
  hint,
  error,
  optional,
  children,
}: {
  label: string;
  htmlFor: string;
  hint?: React.ReactNode;
  error?: string | null;
  optional?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="flex items-baseline gap-1.5 text-[13px] font-medium text-fg">
        {label}
        {optional && <span className="text-[11.5px] font-normal text-fg-3">{t("(không bắt buộc)")}</span>}
      </label>
      {children}
      {error ? (
        <p id={`${htmlFor}-error`} role="alert" className="text-xs text-danger">
          {error}
        </p>
      ) : hint ? (
        <p className="text-xs leading-relaxed text-fg-3">{hint}</p>
      ) : null}
    </div>
  );
}

export const MIN_PASSWORD = 4;
