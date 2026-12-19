import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2, Lock, Shuffle } from "lucide-react";
import { useCreateNotebook } from "../../api/hooks";
import { saveToken } from "../../lib/unlock";
import { t } from "../../i18n";
import { UNTITLED_NOTEBOOK } from "../../lib/notebookTitle";
import { EmojiPicker } from "../common/EmojiPicker";
import { Popover } from "../common/Popover";
import { Button, Dialog } from "../common/ui";
import { Field, INPUT_CLASS, MIN_PASSWORD, PasswordInput } from "./PasswordInput";

export const RANDOM_EMOJIS = ["📒", "📘", "📗", "📕", "📙", "🧪", "🏛️", "🌏", "💡", "🧠", "⚖️", "🩺", "💻", "🎓", "📊", "🎨"];
const DESCRIPTION_MAX = 2000;

export function randomEmoji(except?: string): string {
  const pool = RANDOM_EMOJIS.filter((e) => e !== except);
  return pool[Math.floor(Math.random() * pool.length)];
}

/**
 * Hộp thoại "Tạo notebook": Tên, Biểu tượng, Mô tả, Mật khẩu - tất cả đều không bắt buộc.
 * Bỏ trống hết rồi bấm Tạo = notebook mặc định như trước (tên tự đặt theo nguồn đầu tiên).
 */
export function CreateNotebookDialog({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const create = useCreateNotebook();
  const [title, setTitle] = useState("");
  const [emoji, setEmoji] = useState(() => randomEmoji());
  const [description, setDescription] = useState("");
  const [password, setPassword] = useState("");
  const [tried, setTried] = useState(false);

  const pwError =
    password && password.trim().length === 0
      ? t("Mật khẩu không được chỉ toàn khoảng trắng.")
      : password && password.length < MIN_PASSWORD
        ? t("Mật khẩu cần ít nhất {n} ký tự.", { n: MIN_PASSWORD })
        : null;

  const submit = () => {
    setTried(true);
    if (pwError || create.isPending) return;
    create.mutate(
      {
        title: title.trim() || UNTITLED_NOTEBOOK, // tên mặc định máy chủ so khớp (tự đặt tên), không dịch
        emoji,
        description: description.trim() || null,
        password: password || null,
      },
      {
        onSuccess: (nb) => {
          if (nb.unlock_token) saveToken(nb.id, nb.unlock_token);
          onClose();
          navigate(`/notebook/${nb.id}`);
        },
      },
    );
  };

  return (
    <Dialog
      open
      onClose={() => !create.isPending && onClose()}
      title={t("Tạo notebook mới")}
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={create.isPending}>
            {t("Huỷ")}
          </Button>
          <Button variant="primary" type="submit" form="create-notebook" disabled={create.isPending}>
            {create.isPending && <Loader2 className="size-4 animate-spin" />} {t("Tạo notebook")}
          </Button>
        </>
      }
    >
      <form
        id="create-notebook"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
        className="space-y-4"
      >
        <p className="text-[13px] leading-relaxed text-fg-3">
          {t(
            "Mọi ô đều không bắt buộc. Bỏ trống thì notebook vẫn được tạo bình thường, tên sẽ tự đặt theo nguồn đầu tiên bạn thêm vào.",
          )}
        </p>

        <div className="flex items-end gap-3">
          <div className="space-y-1.5">
            <span className="block text-[13px] font-medium text-fg">{t("Biểu tượng")}</span>
            <EmojiField value={emoji} onChange={setEmoji} />
          </div>
          <div className="min-w-0 flex-1">
            <Field label={t("Tên notebook")} htmlFor="nb-title" optional>
              <input
                id="nb-title"
                autoFocus
                value={title}
                maxLength={200}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={t("Ví dụ: Ôn thi Kinh tế vĩ mô")}
                className={`${INPUT_CLASS} h-[42px]`}
              />
            </Field>
          </div>
        </div>

        <Field
          label={t("Mô tả")}
          htmlFor="nb-description"
          optional
          hint={t("Hiện ở đầu khung Trò chuyện - ghi notebook này dùng để làm gì, ví dụ chủ đề, môn học, mục tiêu.")}
        >
          <textarea
            id="nb-description"
            value={description}
            maxLength={DESCRIPTION_MAX}
            rows={3}
            onChange={(e) => setDescription(e.target.value)}
            placeholder={t("Ví dụ: Tài liệu ôn tập học kỳ 2 - chương Lạm phát và Chính sách tiền tệ.")}
            className={`${INPUT_CLASS} resize-y py-2.5 leading-relaxed`}
          />
        </Field>

        <div className="rounded-xl border border-line bg-subtle/40 p-3.5">
          <div className="mb-3 flex items-start gap-2.5">
            <span className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg bg-accent-soft text-accent-text">
              <Lock className="size-3.5" />
            </span>
            <div>
              <p className="text-[13px] font-medium text-fg">
                {t("Mật khẩu")} <span className="text-[11.5px] font-normal text-fg-3">{t("(không bắt buộc)")}</span>
              </p>
              <p className="text-xs leading-relaxed text-fg-3">
                {t("Notebook tự khoá mỗi khi bạn rời đi; mở lại phải nhập mật khẩu. Đổi hoặc gỡ được sau trong Tuỳ chỉnh.")}
              </p>
            </div>
          </div>
          <Field
            label={t("Mật khẩu")}
            htmlFor="nb-password"
            error={tried ? pwError : null}
            hint={password ? t("Hãy nhớ kỹ mật khẩu (bấm biểu tượng con mắt để xem lại): quên thì không mở lại được notebook trên giao diện.") : undefined}
          >
            <PasswordInput
              id="nb-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="new-password"
              placeholder={t("Bỏ trống nếu không cần - ít nhất {n} ký tự", { n: MIN_PASSWORD })}
              aria-invalid={tried && !!pwError}
              aria-describedby={tried && pwError ? "nb-password-error" : undefined}
            />
          </Field>
        </div>

        {create.isError && (
          <p role="alert" className="rounded-xl border border-danger-line bg-danger-soft px-3.5 py-2.5 text-sm text-danger">
            {create.error.message}
          </p>
        )}
      </form>
    </Dialog>
  );
}

/** Ô chọn biểu tượng: bấm mở bộ chọn emoji, nút nhỏ để đổi ngẫu nhiên. */
function EmojiField({ value, onChange }: { value: string; onChange: (e: string) => void }) {
  return (
    <div className="flex items-center gap-1">
      <Popover
        side="bottom"
        align="left"
        role="dialog"
        trigger={(open, toggle) => (
          <button
            type="button"
            onClick={toggle}
            aria-haspopup="dialog"
            aria-expanded={open}
            aria-label={t("Chọn biểu tượng (hiện tại: {value})", { value })}
            title={t("Chọn biểu tượng")}
            className={`font-emoji flex size-[42px] cursor-pointer items-center justify-center rounded-xl border border-line-strong/75 bg-surface text-[22px] leading-none transition hover:bg-subtle ${
              open ? "border-accent ring-3 ring-accent-soft" : ""
            }`}
          >
            {value}
          </button>
        )}
      >
        {(close) => (
          <EmojiPicker
            value={value}
            onPick={(e) => {
              onChange(e);
              close();
            }}
          />
        )}
      </Popover>
      <button
        type="button"
        onClick={() => onChange(randomEmoji(value))}
        aria-label={t("Biểu tượng ngẫu nhiên")}
        title={t("Biểu tượng ngẫu nhiên")}
        className="inline-flex size-7 cursor-pointer items-center justify-center rounded-lg text-fg-3 transition hover:bg-subtle hover:text-fg"
      >
        <Shuffle className="size-3.5" />
      </button>
    </div>
  );
}
