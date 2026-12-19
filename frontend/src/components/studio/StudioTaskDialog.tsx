import { useState } from "react";
import { BookOpenCheck, HelpCircle, Lightbulb, Minus, Plus } from "lucide-react";
import type { StudioOptions, StudioTaskKey } from "../../api/types";
import { N, t } from "../../i18n";
import { Button, Dialog } from "../common/ui";
import { Field, INPUT_CLASS } from "../notebook/PasswordInput";
import { OutputLangNote, useStudioLang } from "./OutputLang";

/**
 * Hộp thoại trước khi chạy các tác vụ Studio cần thêm thông tin:
 * - "review" (Ôn tập & Câu hỏi): chọn Câu hỏi thường gặp hoặc Hướng dẫn ôn tập + mô tả chủ đề (tuỳ chọn).
 * - "quiz"   (Bài kiểm tra)     : số câu 5-50 (tự chặn trong khoảng) + mô tả chủ đề (tuỳ chọn).
 * - "mindmap"(Sơ đồ tư duy)     : mô tả chủ đề (BẮT BUỘC - AI cần biết vẽ về cái gì).
 * Mức suy luận do Studio tự chọn theo tác vụ nên hộp thoại không hỏi; thay vào đó là hướng dẫn ngắn.
 * Dòng nhỏ cuối hộp thoại cho biết kết quả viết bằng tiếng gì (theo Ngôn ngữ trả lời của notebook).
 */

export type StudioDialogKind = "review" | "quiz" | "mindmap" | "flashcards";

export const QUIZ_MIN = 5;
export const QUIZ_MAX = 50;
/** Ô số lượng: Bài kiểm tra (câu) và Thẻ ghi nhớ (thẻ), cùng khoảng 5-50. */
const COUNTS: Partial<
  Record<StudioDialogKind, { label: string; range: string; clamped: string; less: string; more: string; def: number }>
> = {
  quiz: {
    label: N("Số câu hỏi"),
    range: N("Từ {min} đến {max} câu."),
    clamped: N("Chỉ từ {min} đến {max} câu - sẽ dùng {n} câu."),
    less: N("Bớt 1 câu"),
    more: N("Thêm 1 câu"),
    def: 10,
  },
  flashcards: {
    label: N("Số thẻ"),
    range: N("Từ {min} đến {max} thẻ."),
    clamped: N("Chỉ từ {min} đến {max} thẻ - sẽ dùng {n} thẻ."),
    less: N("Bớt 1 thẻ"),
    more: N("Thêm 1 thẻ"),
    def: 20,
  },
};
const TOPIC_MAX = 1000;

const REVIEW_CHOICES: { key: StudioTaskKey; label: string; hint: string; icon: typeof HelpCircle }[] = [
  { key: "faq", label: N("Câu hỏi thường gặp"), hint: N("8-12 câu hỏi kèm câu trả lời ngắn"), icon: HelpCircle },
  { key: "study_guide", label: N("Hướng dẫn ôn tập"), hint: N("Mục tiêu, thuật ngữ, câu hỏi ôn & đáp án"), icon: BookOpenCheck },
];

const TITLES: Record<StudioDialogKind, string> = {
  review: N("Ôn tập & Câu hỏi"),
  quiz: N("Bài kiểm tra trắc nghiệm"),
  mindmap: N("Sơ đồ tư duy"),
  flashcards: N("Thẻ ghi nhớ"),
};

const PLACEHOLDERS: Record<StudioDialogKind, string> = {
  review: N("Ví dụ: Chương 3 - Lạm phát. Tập trung khái niệm và công thức, mức độ ôn thi cuối kỳ."),
  quiz: N("Ví dụ: Nhân vật và các sự kiện chính ở phần 2, độ khó trung bình - khó."),
  mindmap: N("Ví dụ: Mối quan hệ giữa các nhân vật chính và vai trò của họ trong cốt truyện."),
  flashcards: N("Ví dụ: Các thuật ngữ và định nghĩa ở chương 1-2, câu hỏi ngắn kiểu ôn thi."),
};

/** Hướng dẫn ngắn cách dùng từng chức năng (thay cho thông báo về mức suy luận). */
const GUIDES: Record<StudioDialogKind, string[]> = {
  review: [
    N("Câu hỏi thường gặp: các câu hỏi người đọc hay thắc mắc, kèm câu trả lời ngắn có trích dẫn."),
    N("Hướng dẫn ôn tập: mục tiêu, thuật ngữ, câu hỏi ôn và đáp án gợi ý."),
    N("Kết quả lưu vào Ghi chú đã lưu, sửa và tải về .md được."),
  ],
  quiz: [
    N("Mỗi câu 4 đáp án A, B, C, D, chỉ một đáp án đúng."),
    N("Mở ghi chú để làm bài: chọn đáp án, bấm Nộp bài để chấm điểm và xem giải thích."),
    N("Bấm Làm lại để làm lần nữa. Càng nhiều câu càng tốn hạn mức."),
  ],
  flashcards: [
    N("Mỗi thẻ một ý: mặt trước là câu hỏi / thuật ngữ, mặt sau là câu trả lời ngắn có trích dẫn."),
    N("Mở ghi chú để học: bấm thẻ hoặc phím cách để lật, phím ← → để chuyển thẻ, Trộn để đổi thứ tự."),
    N("Càng nhiều thẻ càng tốn hạn mức."),
  ],
  mindmap: [
    N("AI vẽ sơ đồ nhánh từ nguồn, xoay quanh chủ đề bạn mô tả."),
    N("Bấm chấm tròn để thu / mở nhánh, kéo để di chuyển, cuộn hoặc dùng nút − / + để phóng to, thu nhỏ."),
    N("Bấm ⤢ trên ghi chú để xem sơ đồ to ngang khung trò chuyện."),
  ],
};

const clampCount = (n: number) => Math.min(QUIZ_MAX, Math.max(QUIZ_MIN, Math.round(n)));

export function StudioTaskDialog({
  notebookId,
  kind,
  onClose,
  onRun,
}: {
  notebookId: string;
  kind: StudioDialogKind;
  onClose: () => void;
  onRun: (task: StudioTaskKey, label: string, options: StudioOptions) => void;
}) {
  const outLang = useStudioLang(notebookId);
  const [choice, setChoice] = useState<StudioTaskKey>("faq");
  const [topic, setTopic] = useState("");
  // Ô số câu: cho gõ tự do (kể cả xoá trống), rời ô / bấm Tạo thì tự đưa về 5-50.
  const countCfg = COUNTS[kind];
  const countDefault = countCfg?.def ?? 10;
  const [countText, setCountText] = useState(String(countDefault));
  const [tried, setTried] = useState(false);

  const needTopic = kind === "mindmap";
  const topicError = needTopic && !topic.trim() ? t("Hãy mô tả chủ đề để AI biết cần vẽ sơ đồ về điều gì.") : null;
  const typed = Number(countText);
  const count = Number.isFinite(typed) && countText.trim() !== "" ? clampCount(typed) : countDefault;
  const outOfRange = countText.trim() !== "" && Number.isFinite(typed) && clampCount(typed) !== typed;

  const setCount = (n: number) => setCountText(String(clampCount(n)));

  const submit = () => {
    setTried(true);
    if (topicError) return;
    const options: StudioOptions = { topic: topic.trim() || null };
    if (kind === "quiz") {
      setCountText(String(count));
      onRun("quiz", t("Bài kiểm tra {n} câu", { n: count }), { ...options, count });
    } else if (kind === "flashcards") {
      setCountText(String(count));
      onRun("flashcards", t("Thẻ ghi nhớ {n} thẻ", { n: count }), { ...options, count });
    } else if (kind === "mindmap") {
      onRun("mindmap", t("Sơ đồ tư duy"), options);
    } else {
      const c = REVIEW_CHOICES.find((x) => x.key === choice)!;
      onRun(c.key, t(c.label), options);
    }
    onClose();
  };

  return (
    <Dialog
      open
      onClose={onClose}
      title={t(TITLES[kind])}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t("Huỷ")}
          </Button>
          <Button variant="primary" type="submit" form="studio-task-form">
            {t("Tạo")}
          </Button>
        </>
      }
    >
      <form
        id="studio-task-form"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
        className="space-y-4"
      >
        {kind === "review" && (
          <div role="radiogroup" aria-label={t("Loại nội dung")} className="grid gap-2 sm:grid-cols-2">
            {REVIEW_CHOICES.map(({ key, label, hint, icon: Icon }) => {
              const on = choice === key;
              return (
                <button
                  key={key}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  onClick={() => setChoice(key)}
                  className={`flex cursor-pointer flex-col items-start gap-1 rounded-xl border px-3 py-2.5 text-left transition-colors ${
                    on ? "border-accent bg-accent-soft/60" : "border-line hover:border-line-strong hover:bg-subtle/50"
                  }`}
                >
                  <span className={`flex items-center gap-1.5 text-[13px] font-medium ${on ? "text-accent-text" : "text-fg"}`}>
                    <Icon className="size-3.5" /> {t(label)}
                  </span>
                  <span className="text-[11.5px] leading-snug text-fg-3">{t(hint)}</span>
                </button>
              );
            })}
          </div>
        )}

        {countCfg && (
          <Field
            label={t(countCfg.label)}
            htmlFor="quiz-count"
            hint={
              outOfRange
                ? t(countCfg.clamped, { min: QUIZ_MIN, max: QUIZ_MAX, n: count })
                : t(countCfg.range, { min: QUIZ_MIN, max: QUIZ_MAX })
            }
          >
            <div className="inline-flex items-stretch overflow-hidden rounded-xl border border-line-strong/75 bg-surface focus-within:border-accent focus-within:ring-3 focus-within:ring-accent-soft">
              <button
                type="button"
                onClick={() => setCount(count - 1)}
                disabled={count <= QUIZ_MIN}
                aria-label={t(countCfg.less)}
                className="inline-flex w-10 cursor-pointer items-center justify-center text-fg-2 transition hover:bg-subtle hover:text-fg disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Minus className="size-4" />
              </button>
              <input
                id="quiz-count"
                type="text"
                inputMode="numeric"
                autoComplete="off"
                value={countText}
                onChange={(e) => {
                  // Chỉ nhận chữ số, tối đa 2 chữ số (không thể gõ quá 99); giá trị ngoài 5-50 được đưa về
                  // trong khoảng ngay khi rời ô hoặc bấm Tạo.
                  const digits = e.target.value.replace(/\D/g, "").slice(0, 2);
                  setCountText(digits);
                }}
                onBlur={() => setCountText(String(count))}
                onKeyDown={(e) => {
                  if (e.key === "ArrowUp") {
                    e.preventDefault();
                    setCount(count + 1);
                  } else if (e.key === "ArrowDown") {
                    e.preventDefault();
                    setCount(count - 1);
                  }
                }}
                aria-valuemin={QUIZ_MIN}
                aria-valuemax={QUIZ_MAX}
                aria-valuenow={count}
                role="spinbutton"
                className="w-14 border-x border-line bg-transparent text-center text-[15px] font-semibold tabular-nums text-fg outline-none"
              />
              <button
                type="button"
                onClick={() => setCount(count + 1)}
                disabled={count >= QUIZ_MAX}
                aria-label={t(countCfg.more)}
                className="inline-flex w-10 cursor-pointer items-center justify-center text-fg-2 transition hover:bg-subtle hover:text-fg disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Plus className="size-4" />
              </button>
            </div>
          </Field>
        )}

        <Field
          label={kind === "flashcards" ? t("Yêu cầu") : t("Mô tả chủ đề")}
          htmlFor="studio-topic"
          optional={!needTopic}
          error={tried ? topicError : null}
          hint={
            needTopic
              ? t("Mô tả rõ chủ đề / phạm vi để AI hình dung và vẽ sơ đồ bám sát.")
              : t("AI sẽ bám sát chủ đề này và đưa ra định hướng phù hợp. Để trống: dùng toàn bộ nguồn đang bật.")
          }
        >
          <textarea
            id="studio-topic"
            autoFocus={kind === "mindmap"}
            rows={3}
            maxLength={TOPIC_MAX}
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder={t(PLACEHOLDERS[kind])}
            className={`${INPUT_CLASS} resize-y py-2.5 leading-relaxed`}
            aria-invalid={tried && !!topicError}
          />
        </Field>

        <div className="rounded-xl border border-line bg-subtle/45 px-3.5 py-3">
          <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-fg-2">
            <Lightbulb className="size-3.5 text-accent-text" /> {t("Cách dùng")}
          </p>
          <ul className="space-y-1 text-xs leading-relaxed text-fg-3">
            {GUIDES[kind].map((g) => (
              <li key={g} className="flex gap-1.5">
                <span aria-hidden className="text-fg-3/70">
                  •
                </span>
                <span>{t(g)}</span>
              </li>
            ))}
          </ul>
        </div>

        <OutputLangNote info={outLang.data} />
      </form>
    </Dialog>
  );
}

