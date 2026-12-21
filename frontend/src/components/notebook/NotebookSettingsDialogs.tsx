import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown, Info, Languages, Loader2, LockOpen, ShieldCheck } from "lucide-react";
import { api } from "../../api/client";
import { keys, useSetAnswerLang, useUpdateNotebook } from "../../api/hooks";
import type { AnswerLang, Notebook } from "../../api/types";
import { forgetToken, saveToken } from "../../lib/unlock";
import { N, fmtNum, t } from "../../i18n";
import { Flag } from "../../i18n/flags";
import { Popover } from "../common/Popover";
import { nbTitle } from "../../lib/notebookTitle";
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
  const currentError = has && !current ? t("Hãy nhập mật khẩu hiện có.") : null;
  const nextError = removing
    ? null
    : !next
      ? t("Hãy nhập mật khẩu mới.")
      : !next.trim()
        ? t("Mật khẩu không được chỉ toàn khoảng trắng.")
        : next.length < MIN_PASSWORD
          ? t("Mật khẩu cần ít nhất {n} ký tự.", { n: MIN_PASSWORD })
          : has && next === current
            ? t("Mật khẩu mới đang trùng mật khẩu hiện có.")
            : null;
  // Chỉ ĐỔI mật khẩu mới cần xác nhận; đặt lần đầu thì không.
  const confirmError = !has || removing || !next ? null : confirm !== next ? t("Hai lần nhập mật khẩu mới chưa khớp.") : null;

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
        toast(t("Đã đặt mật khẩu cho \"{title}\". Notebook đã khoá, mở ra sẽ cần mật khẩu.", { title: nbTitle(nb.title) }));
        onClose();
        return;
      }
      qc.setQueryData<Notebook>(keys.notebook(nb.id), (old) =>
        old ? { ...old, has_password: r.has_password, locked: false } : old,
      );
      void qc.invalidateQueries({ queryKey: keys.notebooks, exact: true });
      toast(
        removing
          ? t("Đã gỡ mật khẩu. Notebook không còn bị khoá.")
          : has
            ? t("Đã đổi mật khẩu.")
            : t("Đã đặt mật khẩu cho notebook."),
      );
      onClose();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  const title = !has ? t("Đặt mật khẩu") : removing ? t("Gỡ mật khẩu") : t("Đổi mật khẩu");

  return (
    <Dialog
      open
      onClose={() => !busy && onClose()}
      title={title}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            {t("Huỷ")}
          </Button>
          <Button variant={removing ? "danger" : "primary"} type="submit" form="nb-password-form" disabled={busy}>
            {busy ? <Loader2 className="size-4 animate-spin" /> : removing ? <LockOpen className="size-4" /> : null}
            {removing ? t("Gỡ mật khẩu") : t("Lưu mật khẩu")}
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
              ? t("Gỡ mật khẩu thì ai mở ResearchBook trên máy này cũng xem được notebook.")
              : t("Có mật khẩu, notebook tự khoá mỗi khi bạn rời đi; mở lại phải nhập đúng mật khẩu.")}
          </span>
        </p>

        {has && (
          <div role="tablist" aria-label={t("Thao tác")} className="inline-flex gap-0.5 rounded-xl border border-line bg-subtle/75 p-0.5">
            {(
              [
                ["change", t("Đổi mật khẩu")],
                ["remove", t("Gỡ mật khẩu")],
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
          <Field label={t("Mật khẩu hiện có")} htmlFor="pw-current" error={tried ? currentError : null}>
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
            label={t("Mật khẩu")}
            htmlFor="pw-new"
            error={tried ? nextError : null}
            hint={t("Hãy nhớ kỹ mật khẩu (bấm biểu tượng con mắt để xem lại): quên thì không mở lại được notebook trên giao diện.")}
          >
            <PasswordInput
              id="pw-new"
              autoFocus
              value={next}
              onChange={(e) => setNext(e.target.value)}
              autoComplete="new-password"
              placeholder={t("Ít nhất {n} ký tự", { n: MIN_PASSWORD })}
              aria-invalid={tried && !!nextError}
            />
          </Field>
        )}

        {!removing && has && (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("Mật khẩu mới")} htmlFor="pw-new" error={tried ? nextError : null}>
              <PasswordInput
                id="pw-new"
                value={next}
                onChange={(e) => setNext(e.target.value)}
                autoComplete="new-password"
                placeholder={t("Ít nhất {n} ký tự", { n: MIN_PASSWORD })}
                aria-invalid={tried && !!nextError}
              />
            </Field>
            <Field label={t("Xác nhận mật khẩu mới")} htmlFor="pw-confirm" error={tried ? confirmError : null}>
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
          toast(text.trim() ? t("Đã lưu mô tả.") : t("Đã xoá mô tả."));
          onClose();
        },
      },
    );
  };

  return (
    <Dialog
      open
      onClose={() => !update.isPending && onClose()}
      title={t("Mô tả notebook")}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={update.isPending}>
            {t("Huỷ")}
          </Button>
          <Button variant="primary" onClick={save} disabled={update.isPending || !dirty}>
            {update.isPending && <Loader2 className="size-4 animate-spin" />} {t("Lưu")}
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <Field
          label={t("Mô tả")}
          htmlFor="nb-desc-edit"
          hint={t("Hiện ở đầu khung Trò chuyện, dưới tên notebook. Viết **chữ** để in đậm. Để trống để xoá mô tả.")}
          error={update.isError ? update.error.message : null}
        >
          <textarea
            id="nb-desc-edit"
            autoFocus
            rows={5}
            maxLength={2000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={t("Ví dụ: Tài liệu ôn tập học kỳ 2 - chương Lạm phát và Chính sách tiền tệ.")}
            className={`${INPUT_CLASS} resize-y py-2.5 leading-relaxed`}
          />
        </Field>
        <p className="text-right text-[11px] tabular-nums text-fg-3">{fmtNum(text.length)} / {fmtNum(2000)}</p>
      </div>
    </Dialog>
  );
}

// ------------------------------------------------------------------ ngôn ngữ trả lời

export const ANSWER_LANGS: { key: AnswerLang; label: string; hint: string }[] = [
  { key: "auto", label: N("Mặc định"), hint: N("Hỏi bằng tiếng nào, AI trả lời bằng tiếng đó.") },
  { key: "vi", label: N("Tiếng Việt"), hint: N("AI luôn trả lời bằng tiếng Việt, dù bạn hỏi bằng tiếng nào.") },
  { key: "en", label: N("Tiếng Anh"), hint: N("AI luôn trả lời bằng tiếng Anh, dù bạn hỏi bằng tiếng nào.") },
  { key: "fr", label: N("Tiếng Pháp"), hint: N("AI luôn trả lời bằng tiếng Pháp, dù bạn hỏi bằng tiếng nào.") },
  { key: "zh", label: N("Tiếng Trung"), hint: N("AI luôn trả lời bằng tiếng Trung (giản thể), dù bạn hỏi bằng tiếng nào.") },
  {
    key: "es",
    label: N("Tiếng Tây Ban Nha"),
    hint: N("AI luôn trả lời bằng tiếng Tây Ban Nha, dù bạn hỏi bằng tiếng nào."),
  },
  { key: "de", label: N("Tiếng Đức"), hint: N("AI luôn trả lời bằng tiếng Đức, dù bạn hỏi bằng tiếng nào.") },
];

/** Biểu tượng của một lựa chọn: cờ cho ngôn ngữ cố định, biểu tượng "dịch" cho Mặc định. */
export function AnswerLangIcon({ lang, className = "" }: { lang: AnswerLang; className?: string }) {
  return lang === "auto" ? (
    <Languages className={`size-4 shrink-0 text-fg-3 ${className}`} />
  ) : (
    <Flag lang={lang} className={`h-3.5 w-5 ${className}`} />
  );
}

/** Menu Tuỳ chỉnh → Ngôn ngữ trả lời: chọn trong ô thả xuống rồi Lưu (áp dụng cho chat, câu hỏi gợi ý và Studio). */
export function AnswerLangDialog({ nb, onClose }: { nb: Notebook; onClose: () => void }) {
  const setLang = useSetAnswerLang();
  const saved = nb.answer_lang ?? "auto";
  const [value, setValue] = useState<AnswerLang>(saved);
  const current = ANSWER_LANGS.find((o) => o.key === value) ?? ANSWER_LANGS[0];
  const info = t(
    "Áp dụng cho trò chuyện, câu hỏi gợi ý và Studio. Hỏi khác ngôn ngữ tài liệu thì AI tự dịch câu hỏi để tìm đúng đoạn.",
  );

  const save = () => {
    if (value === saved) return onClose();
    setLang.mutate(
      { id: nb.id, lang: value },
      {
        onSuccess: () => {
          toast(t("Đã lưu ngôn ngữ trả lời."));
          onClose();
        },
      },
    );
  };

  return (
    <Dialog
      open
      onClose={() => !setLang.isPending && onClose()}
      title={t("Ngôn ngữ trả lời")}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={setLang.isPending}>
            {t("Huỷ")}
          </Button>
          <Button variant="primary" onClick={save} disabled={setLang.isPending || value === saved}>
            {setLang.isPending && <Loader2 className="size-4 animate-spin" />} {t("Lưu")}
          </Button>
        </>
      }
    >
      <div className="space-y-1.5">
        <div className="flex items-center gap-1.5 text-[13px] font-medium text-fg" id="answer-lang-label">
          {t("Chọn ngôn ngữ AI dùng để trả lời")}
          <span title={info} aria-label={info} role="img" className="inline-flex cursor-help text-fg-3 hover:text-fg-2">
            <Info className="size-3.5" />
          </span>
        </div>
        <Popover
          side="bottom"
          matchWidth
          className="block"
          triggerClassName="block w-full"
          trigger={(open, toggle) => (
            <button
              type="button"
              onClick={toggle}
              aria-haspopup="listbox"
              aria-expanded={open}
              aria-labelledby="answer-lang-label"
              className={`${INPUT_CLASS} flex cursor-pointer items-center gap-2.5 text-left ${open ? "border-accent ring-3 ring-accent-soft" : ""}`}
            >
              <AnswerLangIcon lang={value} />
              <span className="flex-1 truncate">{t(current.label)}</span>
              <ChevronDown className={`size-4 text-fg-3 transition-transform ${open ? "rotate-180" : ""}`} />
            </button>
          )}
        >
          {(close) => (
            <div role="listbox" aria-labelledby="answer-lang-label">
              {ANSWER_LANGS.map((o) => {
                const on = o.key === value;
                return (
                  <button
                    key={o.key}
                    type="button"
                    role="option"
                    aria-selected={on}
                    onClick={() => {
                      setValue(o.key);
                      close();
                    }}
                    className={`flex w-full cursor-pointer items-start gap-2.5 rounded-lg px-2.5 py-2 text-left transition ${
                      on ? "bg-accent-soft/60" : "hover:bg-subtle"
                    }`}
                  >
                    <AnswerLangIcon lang={o.key} className="mt-0.5" />
                    <span className="min-w-0 flex-1">
                      <span className={`block text-[13px] ${on ? "font-medium text-fg" : "text-fg"}`}>{t(o.label)}</span>
                      <span className="block text-xs leading-snug text-fg-3">{t(o.hint)}</span>
                    </span>
                    {on && <Check className="mt-0.5 size-3.5 shrink-0 text-accent-text" />}
                  </button>
                );
              })}
            </div>
          )}
        </Popover>
        {setLang.isError ? (
          <p role="alert" className="text-xs text-danger">{setLang.error.message}</p>
        ) : (
          <p className="text-xs leading-relaxed text-fg-3">{t(current.hint)}</p>
        )}
      </div>
    </Dialog>
  );
}
