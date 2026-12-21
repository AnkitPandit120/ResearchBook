import { useState } from "react";
import { BookOpenCheck, HelpCircle, Lightbulb, Minus, Plus } from "lucide-react";
import type { DeckThemeId, ReportLength, StudioOptions, StudioTaskKey } from "../../api/types";
import { N, fmtNum, t } from "../../i18n";
import { Button, Dialog } from "../common/ui";
import { Field, INPUT_CLASS } from "../notebook/PasswordInput";
import { OutputLangNote, useStudioLang } from "./OutputLang";
import { SourcePickField, useSourcePick } from "./SourcePicker";
import { ThemePickerField } from "./ThemePicker";

/**
 * Hộp thoại hỏi yêu cầu trước khi chạy MỌI tác vụ Studio (không tác vụ nào chạy ngay khi bấm ô - notebook nhiều nguồn
 * thì chạy nhầm rất tốn token):
 * - "summary"      (Tóm tắt nguồn)    : yêu cầu (tuỳ chọn).
 * - "review"       (Ôn tập & Câu hỏi) : chọn Câu hỏi thường gặp hoặc Hướng dẫn ôn tập + mô tả chủ đề (tuỳ chọn).
 * - "report"       (Báo cáo)          : yêu cầu (BẮT BUỘC - AI cần biết viết báo cáo về cái gì) + độ dài Ngắn hơn /
 *                                        Mặc định / Dài hơn.
 * - "presentation" (Bản trình bày)    : số slide 5-20 + yêu cầu (BẮT BUỘC) + giao diện slide (4 mẫu hoặc Tuỳ chỉnh: mô tả
 *                                        để AI thiết kế màu / phông).
 * - "quiz"         (Bài kiểm tra)     : số câu 5-50 + mô tả chủ đề (tuỳ chọn).
 * - "mindmap"      (Sơ đồ tư duy)     : mô tả chủ đề (BẮT BUỘC).
 * - "flashcards"   (Thẻ ghi nhớ)      : số thẻ 5-50 + yêu cầu (tuỳ chọn).
 * Mọi hộp thoại có nút "Nguồn" để thu hẹp nguồn cho riêng lần chạy này (SourcePicker.tsx).
 * Mức suy luận do Studio tự chọn theo tác vụ nên hộp thoại không hỏi; thay vào đó là hướng dẫn ngắn.
 * Dòng nhỏ cuối hộp thoại cho biết kết quả viết bằng tiếng gì (theo Ngôn ngữ trả lời của notebook).
 */

export type StudioDialogKind = "summary" | "review" | "report" | "presentation" | "quiz" | "mindmap" | "flashcards";

export const QUIZ_MIN = 5;
export const QUIZ_MAX = 50;
export const SLIDES_MIN = 5;
export const SLIDES_MAX = 20;

interface CountConfig {
  label: string;
  range: string;
  clamped: string;
  less: string;
  more: string;
  def: number;
  min: number;
  max: number;
}

/** Ô số lượng: Bài kiểm tra (câu) và Thẻ ghi nhớ (thẻ) 5-50, Bản trình bày (slide) 5-20. */
const COUNTS: Partial<Record<StudioDialogKind, CountConfig>> = {
  quiz: {
    label: N("Số câu hỏi"),
    range: N("Từ {min} đến {max} câu."),
    clamped: N("Chỉ từ {min} đến {max} câu - sẽ dùng {n} câu."),
    less: N("Bớt 1 câu"),
    more: N("Thêm 1 câu"),
    def: 10,
    min: QUIZ_MIN,
    max: QUIZ_MAX,
  },
  flashcards: {
    label: N("Số thẻ"),
    range: N("Từ {min} đến {max} thẻ."),
    clamped: N("Chỉ từ {min} đến {max} thẻ - sẽ dùng {n} thẻ."),
    less: N("Bớt 1 thẻ"),
    more: N("Thêm 1 thẻ"),
    def: 20,
    min: QUIZ_MIN,
    max: QUIZ_MAX,
  },
  presentation: {
    label: N("Số slide"),
    range: N("Từ {min} đến {max} slide."),
    clamped: N("Chỉ từ {min} đến {max} slide - sẽ dùng {n} slide."),
    less: N("Bớt 1 slide"),
    more: N("Thêm 1 slide"),
    def: 10,
    min: SLIDES_MIN,
    max: SLIDES_MAX,
  },
};
const TOPIC_MAX = 1000;

const REVIEW_CHOICES: { key: StudioTaskKey; label: string; hint: string; icon: typeof HelpCircle }[] = [
  { key: "faq", label: N("Câu hỏi thường gặp"), hint: N("8-12 câu hỏi kèm câu trả lời ngắn"), icon: HelpCircle },
  { key: "study_guide", label: N("Hướng dẫn ôn tập"), hint: N("Mục tiêu, thuật ngữ, câu hỏi ôn & đáp án"), icon: BookOpenCheck },
];

const TITLES: Record<StudioDialogKind, string> = {
  summary: N("Tóm tắt nguồn"),
  review: N("Ôn tập & Câu hỏi"),
  report: N("Báo cáo"),
  presentation: N("Bản trình bày"),
  quiz: N("Bài kiểm tra trắc nghiệm"),
  mindmap: N("Sơ đồ tư duy"),
  flashcards: N("Thẻ ghi nhớ"),
};

/** Ô yêu cầu: bắt buộc với Sơ đồ tư duy, Báo cáo, Bản trình bày (lỗi + gợi ý riêng); còn lại tuỳ chọn. */
const REQUIRED: Partial<Record<StudioDialogKind, { error: string; hint: string }>> = {
  mindmap: {
    error: N("Hãy mô tả chủ đề để AI biết cần vẽ sơ đồ về điều gì."),
    hint: N("Mô tả rõ chủ đề / phạm vi để AI hình dung và vẽ sơ đồ bám sát."),
  },
  report: {
    error: N("Hãy nhập yêu cầu để AI biết cần viết báo cáo về điều gì."),
    hint: N("Nêu chủ đề, mục đích và người đọc để AI dựng bố cục báo cáo phù hợp."),
  },
  presentation: {
    error: N("Hãy nhập yêu cầu để AI biết cần làm slide về điều gì."),
    hint: N("Nêu chủ đề, người nghe và thời lượng để AI chia slide hợp lý."),
  },
};

/** Nhãn ô yêu cầu: "Mô tả chủ đề" (tác vụ xoay quanh một chủ đề) hoặc "Yêu cầu" (dặn AI làm gì). */
const TOPIC_LABEL: Record<StudioDialogKind, string> = {
  summary: N("Yêu cầu"),
  review: N("Mô tả chủ đề"),
  report: N("Yêu cầu"),
  presentation: N("Yêu cầu"),
  quiz: N("Mô tả chủ đề"),
  mindmap: N("Mô tả chủ đề"),
  flashcards: N("Yêu cầu"),
};

const PLACEHOLDERS: Record<StudioDialogKind, string> = {
  summary: N("Ví dụ: Tóm tắt các luận điểm chính và số liệu quan trọng, viết ngắn gọn cho người mới."),
  review: N("Ví dụ: Chương 3 - Lạm phát. Tập trung khái niệm và công thức, mức độ ôn thi cuối kỳ."),
  report: N("Ví dụ: Báo cáo về tác động của lạm phát tới hộ gia đình: bối cảnh, phân tích số liệu, rủi ro và khuyến nghị."),
  presentation: N("Ví dụ: Thuyết trình 10 phút cho cả lớp về nguyên nhân và hậu quả của lạm phát, lời lẽ dễ hiểu."),
  quiz: N("Ví dụ: Nhân vật và các sự kiện chính ở phần 2, độ khó trung bình - khó."),
  mindmap: N("Ví dụ: Mối quan hệ giữa các nhân vật chính và vai trò của họ trong cốt truyện."),
  flashcards: N("Ví dụ: Các thuật ngữ và định nghĩa ở chương 1-2, câu hỏi ngắn kiểu ôn thi."),
};

const SAVED_AS_TEXT = N("Kết quả lưu vào Ghi chú đã lưu, sửa và tải về .md, .txt hoặc .docx được.");

/** Độ dài Báo cáo (số từ khớp backend studio/prompts.py REPORT_WORDS). */
const REPORT_LENGTHS: { key: ReportLength; label: string; hint: string; min: number; max: number }[] = [
  { key: "short", label: N("Ngắn hơn"), hint: N("Khoảng {min}–{max} từ, chỉ giữ ý chính."), min: 500, max: 900 },
  { key: "default", label: N("Mặc định"), hint: N("Khoảng {min}–{max} từ, đủ chi tiết."), min: 1200, max: 2200 },
  { key: "long", label: N("Dài hơn"), hint: N("Khoảng {min}–{max} từ, phân tích kỹ từng phần."), min: 2800, max: 4500 },
];

/** Hướng dẫn ngắn cách dùng từng chức năng (thay cho thông báo về mức suy luận). */
const GUIDES: Record<StudioDialogKind, string[]> = {
  summary: [
    N("AI tóm tắt ý chính của các nguồn đã chọn, mỗi ý có trích dẫn [n]."),
    N("Notebook nhiều nguồn: bấm Nguồn ở trên để bỏ bớt nguồn không cần, đỡ tốn token."),
    SAVED_AS_TEXT,
  ],
  review: [
    N("Câu hỏi thường gặp: các câu hỏi người đọc hay thắc mắc, kèm câu trả lời ngắn có trích dẫn."),
    N("Hướng dẫn ôn tập: mục tiêu, thuật ngữ, câu hỏi ôn và đáp án gợi ý."),
    SAVED_AS_TEXT,
  ],
  report: [
    N("AI viết báo cáo chi tiết: tiêu đề, các phần có đề mục rõ ràng, kết luận, có trích dẫn [n]."),
    N("Báo cáo dài nên tốn hạn mức hơn tóm tắt; bỏ bớt nguồn không liên quan để tiết kiệm token."),
    SAVED_AS_TEXT,
  ],
  presentation: [
    N("AI chọn bố cục hợp với từng slide (ý chính, thẻ so sánh, con số, các bước, thông điệp) và viết ghi chú cho người thuyết trình."),
    N("Chọn một giao diện có sẵn, hoặc Tuỳ chỉnh rồi mô tả màu sắc, phong cách, người xem để AI thiết kế theo."),
    N("Xem trước và đổi giao diện ngay trong ghi chú, rồi tải về PowerPoint (.pptx). Càng nhiều slide càng tốn hạn mức."),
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
  const pick = useSourcePick(notebookId);
  const [choice, setChoice] = useState<StudioTaskKey>("faq");
  const [topic, setTopic] = useState("");
  // Ô số lượng: cho gõ tự do (kể cả xoá trống), rời ô / bấm Tạo thì tự đưa về trong khoảng.
  const countCfg = COUNTS[kind];
  const countDefault = countCfg?.def ?? 10;
  const [countText, setCountText] = useState(String(countDefault));
  const [tried, setTried] = useState(false);
  const [length, setLength] = useState<ReportLength>("default");
  const [theme, setTheme] = useState<DeckThemeId>("clean");
  const [themePrompt, setThemePrompt] = useState("");

  const required = REQUIRED[kind];
  const topicError = required && !topic.trim() ? t(required.error) : null;
  const themeError =
    kind === "presentation" && theme === "custom" && !themePrompt.trim()
      ? t("Hãy mô tả giao diện bạn muốn (màu sắc, phong cách, người xem…).")
      : null;
  const clampCount = (n: number) => (countCfg ? Math.min(countCfg.max, Math.max(countCfg.min, Math.round(n))) : n);
  const typed = Number(countText);
  const count = Number.isFinite(typed) && countText.trim() !== "" ? clampCount(typed) : countDefault;
  const outOfRange = countText.trim() !== "" && Number.isFinite(typed) && clampCount(typed) !== typed;

  const setCount = (n: number) => setCountText(String(clampCount(n)));

  const submit = () => {
    setTried(true);
    if (topicError || themeError || pick.problem || pick.loading) return;
    const options: StudioOptions = { topic: topic.trim() || null, source_ids: pick.payload };
    if (countCfg) setCountText(String(count));
    if (kind === "quiz") onRun("quiz", t("Bài kiểm tra {n} câu", { n: count }), { ...options, count });
    else if (kind === "flashcards") onRun("flashcards", t("Thẻ ghi nhớ {n} thẻ", { n: count }), { ...options, count });
    else if (kind === "presentation")
      onRun("presentation", t("Bản trình bày {n} slide", { n: count }), {
        ...options,
        count,
        theme,
        theme_prompt: theme === "custom" ? themePrompt.trim() : null,
      });
    else if (kind === "report") onRun("report", t(TITLES.report), { ...options, length });
    else if (kind === "review") {
      const c = REVIEW_CHOICES.find((x) => x.key === choice)!;
      onRun(c.key, t(c.label), options);
    } else onRun(kind, t(TITLES[kind]), options);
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
          <Button variant="primary" type="submit" form="studio-task-form" disabled={!!pick.problem || pick.loading}>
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
        <SourcePickField notebookId={notebookId} pick={pick} />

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
            htmlFor="studio-count"
            hint={
              outOfRange
                ? t(countCfg.clamped, { min: countCfg.min, max: countCfg.max, n: count })
                : t(countCfg.range, { min: countCfg.min, max: countCfg.max })
            }
          >
            <div className="inline-flex items-stretch overflow-hidden rounded-xl border border-line-strong/75 bg-surface focus-within:border-accent focus-within:ring-3 focus-within:ring-accent-soft">
              <button
                type="button"
                onClick={() => setCount(count - 1)}
                disabled={count <= countCfg.min}
                aria-label={t(countCfg.less)}
                className="inline-flex w-10 cursor-pointer items-center justify-center text-fg-2 transition hover:bg-subtle hover:text-fg disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Minus className="size-4" />
              </button>
              <input
                id="studio-count"
                type="text"
                inputMode="numeric"
                autoComplete="off"
                value={countText}
                onChange={(e) => {
                  // Chỉ nhận chữ số, tối đa 2 chữ số (không thể gõ quá 99); giá trị ngoài khoảng được đưa về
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
                aria-valuemin={countCfg.min}
                aria-valuemax={countCfg.max}
                aria-valuenow={count}
                role="spinbutton"
                className="w-14 border-x border-line bg-transparent text-center text-[15px] font-semibold tabular-nums text-fg outline-none"
              />
              <button
                type="button"
                onClick={() => setCount(count + 1)}
                disabled={count >= countCfg.max}
                aria-label={t(countCfg.more)}
                className="inline-flex w-10 cursor-pointer items-center justify-center text-fg-2 transition hover:bg-subtle hover:text-fg disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Plus className="size-4" />
              </button>
            </div>
          </Field>
        )}

        <Field
          label={t(TOPIC_LABEL[kind])}
          htmlFor="studio-topic"
          optional={!required}
          error={tried ? topicError : null}
          hint={
            required
              ? t(required.hint)
              : kind === "summary"
                ? t("AI sẽ tóm tắt theo yêu cầu này. Để trống: tóm tắt ý chính của toàn bộ nguồn đã chọn.")
                : t("AI sẽ bám sát chủ đề này và đưa ra định hướng phù hợp. Để trống: dùng toàn bộ nguồn đã chọn.")
          }
        >
          <textarea
            id="studio-topic"
            autoFocus={!!required}
            rows={kind === "report" ? 4 : 3}
            maxLength={TOPIC_MAX}
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder={t(PLACEHOLDERS[kind])}
            className={`${INPUT_CLASS} resize-y py-2.5 leading-relaxed`}
            aria-invalid={tried && !!topicError}
          />
        </Field>

        {kind === "report" && (
          <div className="space-y-1.5">
            <p id="studio-length-label" className="text-[13px] font-medium text-fg">
              {t("Độ dài")}
            </p>
            <div
              role="radiogroup"
              aria-labelledby="studio-length-label"
              className="grid grid-cols-3 gap-0.5 rounded-xl border border-line bg-subtle/60 p-0.5"
            >
              {REPORT_LENGTHS.map((l) => {
                const on = length === l.key;
                return (
                  <button
                    key={l.key}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    onClick={() => setLength(l.key)}
                    className={`cursor-pointer rounded-[10px] px-2 py-1.5 text-[13px] font-medium transition ${
                      on ? "bg-surface text-fg shadow-sm ring-1 ring-line" : "text-fg-2 hover:text-fg"
                    }`}
                  >
                    {t(l.label)}
                  </button>
                );
              })}
            </div>
            <p className="text-xs leading-relaxed text-fg-3">
              {(() => {
                const l = REPORT_LENGTHS.find((x) => x.key === length)!;
                return t(l.hint, { min: fmtNum(l.min), max: fmtNum(l.max) });
              })()}
            </p>
          </div>
        )}

        {kind === "presentation" && (
          <div className="space-y-1.5">
            <p className="text-[13px] font-medium text-fg">{t("Giao diện slide")}</p>
            <ThemePickerField
              theme={theme}
              onTheme={setTheme}
              prompt={themePrompt}
              onPrompt={setThemePrompt}
              error={tried ? themeError : null}
            />
          </div>
        )}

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
