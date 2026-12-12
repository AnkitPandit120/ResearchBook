import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Loader2, LockOpen, ShieldCheck } from "lucide-react";
import { api } from "../../api/client";
import { keys, useUpdateNotebook } from "../../api/hooks";
import type { Notebook } from "../../api/types";
import { forgetToken, saveToken } from "../../lib/unlock";
import { Button, Dialog, toast } from "../common/ui";
import { lockNotebookNow } from "./lock";
import { Field, INPUT_CLASS, MIN_PASSWORD, PasswordInput } from "./PasswordInput";

/**
 * Đặt / đổi / gỡ mật khẩu notebook.
 * - Chưa có mật khẩu (đặt lần đầu): chỉ một ô mật khẩu (có nút con mắt để xem lại).
 * - Đã có: nhập mật khẩu hiện có, mật khẩu mới, xác nhận mật khẩu mới. Hoặc chuyển sang "Gỡ mật khẩu"
 *   (chỉ cần mật khẩu hiện có).
 * lockAfter: đặt từ trang danh sách (đang ở NGOÀI notebook) -> khoá luôn, mở ra phải nhập mật khẩu.
 */
export function PasswordDialog({ nb, onClose, lockAfter = false }: { nb: Notebook; onClose: () => void; lockAfter?: boolean }) {
  const qc = useQueryClient();
  const has = nb.has_password;
  const [mode, setMode] = useState<"change" | "remove">("change");
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const removing = has && mode === "remove";
  const currentError = has && !current ? "Hãy nhập mật khẩu hiện có." : null;
  const nextError = removing
    ? null
    : !next
      ? "Hãy nhập mật khẩu mới."
      : !next.trim()
        ? "Mật khẩu không được chỉ toàn khoảng trắng."
        : next.length < MIN_PASSWORD
          ? `Mật khẩu cần ít nhất ${MIN_PASSWORD} ký tự.`
          : has && next === current
            ? "Mật khẩu mới đang trùng mật khẩu hiện có."
            : null;
  // Chỉ ĐỔI mật khẩu mới cần xác nhận; đặt lần đầu thì không.
  const confirmError = !has || removing || !next ? null : confirm !== next ? "Hai lần nhập mật khẩu mới chưa khớp." : null;

  const submit = async () => {
    setTried(true);
    setError(null);
    if (currentError || nextError || confirmError || busy) return;
    setBusy(true);
    try {
      const r = await api.setNotebookPassword(nb.id, {
        current_password: has ? current : null,
        new_password: removing ? null : next,
      });
      if (r.unlock_token) saveToken(nb.id, r.unlock_token);
      else forgetToken(nb.id);
      if (lockAfter && r.has_password) {
        await lockNotebookNow(qc, nb.id);
        toast(`Đã đặt mật khẩu cho "${nb.title}". Notebook đã khoá, mở ra sẽ cần mật khẩu.`);
        onClose();
        return;
      }
      qc.setQueryData<Notebook>(keys.notebook(nb.id), (old) =>
        old ? { ...old, has_password: r.has_password, locked: false } : old,
      );
      void qc.invalidateQueries({ queryKey: keys.notebooks, exact: true });
      toast(removing ? "Đã gỡ mật khẩu. Notebook không còn bị khoá." : has ? "Đã đổi mật khẩu." : "Đã đặt mật khẩu cho notebook.");
      onClose();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  const title = !has ? "Đặt mật khẩu" : removing ? "Gỡ mật khẩu" : "Đổi mật khẩu";

  return (
    <Dialog
      open
      onClose={() => !busy && onClose()}
      title={title}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Huỷ
          </Button>
          <Button variant={removing ? "danger" : "primary"} type="submit" form="nb-password-form" disabled={busy}>
            {busy ? <Loader2 className="size-4 animate-spin" /> : removing ? <LockOpen className="size-4" /> : null}
            {removing ? "Gỡ mật khẩu" : "Lưu mật khẩu"}
          </Button>
        </>
      }
    >
      <form
        id="nb-password-form"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
        className="space-y-4"
      >
        <p className="flex items-start gap-2.5 text-[13px] leading-relaxed text-fg-2">
          <ShieldCheck className="mt-0.5 size-4 shrink-0 text-accent-text" />
          <span>
            {removing
              ? "Gỡ mật khẩu thì ai mở ResearchBook trên máy này cũng xem được notebook."
              : "Có mật khẩu, notebook tự khoá mỗi khi bạn rời đi; mở lại phải nhập đúng mật khẩu."}
          </span>
        </p>

        {has && (
          <div role="tablist" aria-label="Thao tác" className="inline-flex gap-0.5 rounded-xl border border-line bg-subtle/75 p-0.5">
            {(
              [
                ["change", "Đổi mật khẩu"],
                ["remove", "Gỡ mật khẩu"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={mode === key}
                onClick={() => {
                  setMode(key);
                  setTried(false);
                  setError(null);
                }}
                className={`cursor-pointer rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  mode === key ? "bg-raised text-fg shadow-[0_1px_2px_rgba(25,24,21,0.08)]" : "text-fg-3 hover:text-fg-2"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        )}

        {has && (
          <Field label="Mật khẩu hiện có" htmlFor="pw-current" error={tried ? currentError : null}>
            <PasswordInput
              id="pw-current"
              autoFocus
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
              autoComplete="current-password"
              aria-invalid={tried && !!currentError}
            />
          </Field>
        )}

        {!removing && !has && (
          <Field
            label="Mật khẩu"
            htmlFor="pw-new"
            error={tried ? nextError : null}
            hint="Hãy nhớ kỹ mật khẩu (bấm biểu tượng con mắt để xem lại): quên thì không mở lại được notebook trên giao diện."
          >
            <PasswordInput
              id="pw-new"
              autoFocus
              value={next}
              onChange={(e) => setNext(e.target.value)}
              autoComplete="new-password"
              placeholder={`Ít nhất ${MIN_PASSWORD} ký tự`}
              aria-invalid={tried && !!nextError}
            />
          </Field>
        )}

        {!removing && has && (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Mật khẩu mới" htmlFor="pw-new" error={tried ? nextError : null}>
              <PasswordInput
                id="pw-new"
                value={next}
                onChange={(e) => setNext(e.target.value)}
                autoComplete="new-password"
                placeholder={`Ít nhất ${MIN_PASSWORD} ký tự`}
                aria-invalid={tried && !!nextError}
              />
            </Field>
            <Field label="Xác nhận mật khẩu mới" htmlFor="pw-confirm" error={tried ? confirmError : null}>
              <PasswordInput
                id="pw-confirm"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                autoComplete="new-password"
                aria-invalid={tried && !!confirmError}
              />
            </Field>
          </div>
        )}

        {error && (
          <p role="alert" className="rounded-xl border border-danger-line bg-danger-soft px-3.5 py-2.5 text-sm text-danger">
            {error}
          </p>
        )}
      </form>
    </Dialog>
  );
}

/** Sửa mô tả notebook (hiện ở khung Trò chuyện khi chưa hỏi gì). */
export function DescriptionDialog({ nb, onClose }: { nb: Notebook; onClose: () => void }) {
  const update = useUpdateNotebook();
  const [text, setText] = useState(nb.description ?? "");
  const dirty = text.trim() !== (nb.description ?? "");

  const save = () => {
    if (!dirty) return onClose();
    update.mutate(
      { id: nb.id, description: text.trim() || null },
      {
        onSuccess: () => {
          toast(text.trim() ? "Đã lưu mô tả." : "Đã xoá mô tả.");
          onClose();
        },
      },
    );
  };

  return (
    <Dialog
      open
      onClose={() => !update.isPending && onClose()}
      title="Mô tả notebook"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={update.isPending}>
            Huỷ
          </Button>
          <Button variant="primary" onClick={save} disabled={update.isPending || !dirty}>
            {update.isPending && <Loader2 className="size-4 animate-spin" />} Lưu
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <Field
          label="Mô tả"
          htmlFor="nb-desc-edit"
          hint="Hiện ở đầu khung Trò chuyện, dưới tên notebook. Viết **chữ** để in đậm. Để trống để xoá mô tả."
          error={update.isError ? update.error.message : null}
        >
          <textarea
            id="nb-desc-edit"
            autoFocus
            rows={5}
            maxLength={2000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Ví dụ: Tài liệu ôn tập học kỳ 2 - chương Lạm phát và Chính sách tiền tệ."
            className={`${INPUT_CLASS} resize-y py-2.5 leading-relaxed`}
          />
        </Field>
        <p className="text-right text-[11px] tabular-nums text-fg-3">{text.length.toLocaleString("vi-VN")} / 2.000</p>
      </div>
    </Dialog>
  );
}
