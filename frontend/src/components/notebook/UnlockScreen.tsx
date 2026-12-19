import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Loader2, LockKeyhole, LockOpen } from "lucide-react";
import { ApiError, api } from "../../api/client";
import type { Notebook } from "../../api/types";
import { saveToken } from "../../lib/unlock";
import { t } from "../../i18n";
import { nbTitle } from "../../lib/notebookTitle";
import { Button } from "../common/ui";
import { PasswordInput } from "./PasswordInput";

/** Màn hình nhập mật khẩu khi mở notebook đang khoá. */
export function UnlockScreen({ nb, onUnlocked }: { nb: Notebook; onUnlocked: () => void }) {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!password || busy) return;
    setBusy(true);
    setError(null);
    try {
      const r = await api.unlockNotebook(nb.id, password);
      saveToken(nb.id, r.token);
      onUnlocked();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? t("Notebook này không còn mật khẩu.") :(e as Error).message);
      if (e instanceof ApiError && e.status === 409) onUnlocked();
      setPassword("");
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-0 flex-1 items-center justify-center overflow-y-auto bg-canvas px-4 py-10">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
        className="rb-card w-full max-w-sm rounded-2xl border border-line bg-surface px-6 pb-6 pt-7 text-center"
      >
        <div className="relative mx-auto w-fit">
          <span className="font-emoji flex size-16 items-center justify-center rounded-2xl border border-line bg-subtle/70 text-[32px] leading-none">
            {nb.emoji || "📒"}
          </span>
          <span className="absolute -bottom-1.5 -right-1.5 flex size-7 items-center justify-center rounded-full border-2 border-surface bg-accent text-accent-fg">
            <LockKeyhole className="size-3.5" />
          </span>
        </div>
        <h1 className="mt-4 line-clamp-2 font-serif text-[21px] font-medium leading-snug tracking-tight text-fg">{nbTitle(nb.title)}</h1>
        <p className="mt-1 text-[13px] text-fg-3">{t("Notebook này được bảo vệ. Nhập mật khẩu để mở.")}</p>

        <div className="mt-5 text-left">
          <label htmlFor="unlock-password" className="sr-only">
            {t("Mật khẩu")}
          </label>
          <PasswordInput
            id="unlock-password"
            autoFocus
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              setError(null);
            }}
            autoComplete="current-password"
            placeholder={t("Mật khẩu")}
            aria-invalid={!!error}
            aria-describedby={error ? "unlock-error" : undefined}
          />
          {error && (
            <p id="unlock-error" role="alert" className="mt-1.5 text-xs text-danger">
              {error}
            </p>
          )}
        </div>

        <Button variant="primary" type="submit" disabled={!password || busy} className="mt-4 w-full">
          {busy ? <Loader2 className="size-4 animate-spin" /> : <LockOpen className="size-4" />} {t("Mở khoá")}
        </Button>
        <Link
          to="/"
          className="mt-3 inline-flex items-center gap-1.5 text-xs font-medium text-fg-3 transition hover:text-fg"
        >
          <ArrowLeft className="size-3.5" /> {t("Về danh sách")}
        </Link>
      </form>
    </div>
  );
}
