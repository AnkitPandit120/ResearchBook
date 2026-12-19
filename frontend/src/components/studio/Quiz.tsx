import { useMemo, useState } from "react";
import { Check, RotateCcw, X } from "lucide-react";
import type { Citation } from "../../api/types";
import { t, tr } from "../../i18n";
import { AnswerMarkdown } from "../chat/MessageView";
import { Button } from "../common/ui";
import { QUIZ_ANSWER, QUIZ_EXPLAIN, QUIZ_SPLIT } from "./markers";

/**
 * Bài kiểm tra trắc nghiệm do AI soạn (ghi chú loại "quiz"). AI viết theo định dạng cố định (nhãn theo ngôn ngữ
 * đầu ra - "### Question 1." / "**Answer:**", "**Réponse :**"...: xem markers.ts):
 *
 *   ### Câu 1. <câu hỏi>
 *   A. ... / B. ... / C. ... / D. ...
 *   **Đáp án:** B
 *   **Giải thích:** ... [3]
 *
 * Giao diện đọc định dạng đó để người dùng LÀM BÀI: chọn đáp án từng câu, bấm "Nộp bài" để chấm
 * điểm, xem đáp án đúng + giải thích (trích dẫn bấm được). Đọc không được (AI viết sai định dạng):
 * hiện nguyên văn như ghi chú thường.
 */

export interface QuizQuestion {
  n: number;
  question: string;
  options: { key: "A" | "B" | "C" | "D"; text: string }[];
  answer: "A" | "B" | "C" | "D" | null;
  explanation: string;
}

const KEYS = ["A", "B", "C", "D"] as const;

export function parseQuiz(markdown: string): QuizQuestion[] {
  const blocks = markdown.replace(/\r\n/g, "\n").split(QUIZ_SPLIT);
  const out: QuizQuestion[] = [];
  // split có nhóm bắt: [trước, số, nội dung, số, nội dung...]
  for (let i = 1; i < blocks.length; i += 2) {
    const n = Number(blocks[i]);
    const body = blocks[i + 1] ?? "";
    const lines = body.split("\n");
    const qLines: string[] = [];
    const options: QuizQuestion["options"] = [];
    let answer: QuizQuestion["answer"] = null;
    const explain: string[] = [];
    let mode: "q" | "opt" | "exp" = "q";
    for (const raw of lines) {
      const line = raw.trim();
      if (!line) continue;
      // Dòng đầu tiên luôn là nội dung câu hỏi (kể cả khi mở đầu bằng "Giải thích…", "Explanation…").
      const first = mode === "q" && !qLines.length;
      // Tiếng Trung có thể viết "A．" / "A、" / "A：" (dấu toàn khổ).
      const opt = line.match(/^(?:[-*]\s*)?\*{0,2}([ABCD])\*{0,2}\s*[.)\]:．、：）]\s*(.+)$/);
      const ans = first ? null : line.match(QUIZ_ANSWER);
      const exp = first ? null : line.match(QUIZ_EXPLAIN);
      if (ans) {
        answer = ans[1].toUpperCase() as QuizQuestion["answer"];
        mode = "exp";
      } else if (exp) {
        if (exp[1]) explain.push(exp[1]);
        mode = "exp";
      } else if (opt && mode !== "exp" && options.length < 4 && opt[1] === KEYS[options.length]) {
        options.push({ key: opt[1] as QuizQuestion["options"][number]["key"], text: opt[2].trim() });
        mode = "opt";
      } else if (mode === "q") {
        qLines.push(line);
      } else if (mode === "exp") {
        explain.push(line);
      } else if (options.length) {
        options[options.length - 1].text += " " + line;
      }
    }
    if (qLines.length && options.length === 4) {
      out.push({ n: Number.isFinite(n) ? n : out.length + 1, question: qLines.join(" "), options, answer, explanation: explain.join("\n") });
    }
  }
  return out;
}

export function QuizView({
  content,
  citations,
  onCite,
}: {
  content: string;
  citations?: Citation[] | null;
  onCite?: (c: Citation) => void;
}) {
  const questions = useMemo(() => parseQuiz(content), [content]);
  const [picked, setPicked] = useState<Record<number, string>>({});
  const [submitted, setSubmitted] = useState(false);

  if (!questions.length) {
    return <AnswerMarkdown content={content} citations={citations ?? null} onCite={onCite} />;
  }
  const answered = Object.keys(picked).length;
  const score = questions.filter((q) => q.answer && picked[q.n] === q.answer).length;
  const pct = Math.round((score / questions.length) * 100);

  return (
    <div className="space-y-4">
      <div className="sticky top-0 z-[1] -mx-1 flex flex-wrap items-center gap-x-2 gap-y-1 rounded-xl border border-line bg-raised/95 px-3 py-2 text-[13px] backdrop-blur">
        {submitted ? (
          <>
            <span className={`font-semibold ${pct >= 80 ? "text-ok" : pct >= 50 ? "text-warn" : "text-danger"}`}>
              {t("{score}/{total} câu đúng ({pct}%)", { score, total: questions.length, pct })}
            </span>
            <span className="text-fg-3">
              {pct === 100
                ? t("Xuất sắc! 🎉")
                : pct >= 80
                  ? t("Rất tốt!")
                  : pct >= 50
                    ? t("Khá ổn, ôn thêm chút nữa.")
                    : t("Cần ôn lại nhé.")}
            </span>
          </>
        ) : (
          <span className="text-fg-2">
            {tr("Đã trả lời <b>{answered}</b>/{total} câu", {
              answered,
              total: questions.length,
              b: (c) => <b className="text-fg">{c}</b>,
            })}
          </span>
        )}
        <span className="ml-auto flex shrink-0 gap-1.5 whitespace-nowrap">
          {submitted ? (
            <Button
              size="sm"
              onClick={() => {
                setPicked({});
                setSubmitted(false);
              }}
            >
              <RotateCcw className="size-3.5" /> {t("Làm lại")}
            </Button>
          ) : (
            <Button size="sm" variant="primary" disabled={!answered} onClick={() => setSubmitted(true)}>
              {t("Nộp bài")}
            </Button>
          )}
        </span>
      </div>

      <ol className="space-y-4">
        {questions.map((q) => {
          const mine = picked[q.n];
          return (
            <li key={q.n} className="rounded-xl border border-line bg-surface p-3.5">
              <p className="rb-reader text-[15px] font-medium leading-relaxed text-fg">
                <span className="mr-1.5 text-accent-text">{t("Câu {num}.", { num: q.n })}</span>
                {q.question}
              </p>
              <div role="radiogroup" aria-label={t("Câu {num}", { num: q.n })} className="mt-2.5 grid gap-1.5">
                {q.options.map((o) => {
                  const isMine = mine === o.key;
                  const isRight = submitted && q.answer === o.key;
                  const isWrong = submitted && isMine && q.answer !== o.key;
                  return (
                    <button
                      key={o.key}
                      type="button"
                      role="radio"
                      aria-checked={isMine}
                      disabled={submitted}
                      onClick={() => setPicked((p) => ({ ...p, [q.n]: o.key }))}
                      className={`flex w-full items-start gap-2.5 rounded-lg border px-3 py-2 text-left text-[14px] leading-snug transition ${
                        isRight
                          ? "border-ok/60 bg-ok-soft text-fg"
                          : isWrong
                            ? "border-danger-line bg-danger-soft text-fg"
                            : isMine
                              ? "border-accent bg-accent-soft/60 text-fg"
                              : "border-line text-fg-2 enabled:cursor-pointer enabled:hover:border-line-strong enabled:hover:bg-subtle/60"
                      }`}
                    >
                      <span
                        className={`flex size-5 shrink-0 items-center justify-center rounded-full border text-[11px] font-semibold ${
                          isRight
                            ? "border-ok bg-ok text-white"
                            : isWrong
                              ? "border-danger bg-danger text-white"
                              : isMine
                                ? "border-accent bg-accent text-accent-fg"
                                : "border-line-strong text-fg-3"
                        }`}
                      >
                        {isRight ? <Check className="size-3" /> : isWrong ? <X className="size-3" /> : o.key}
                      </span>
                      <span className="min-w-0 flex-1">{o.text}</span>
                    </button>
                  );
                })}
              </div>
              {submitted && (q.explanation || !q.answer) && (
                <div className="mt-2.5 rounded-lg bg-subtle/60 px-3 py-2 text-[13px] text-fg-2">
                  {!q.answer ? (
                    <span className="text-warn">{t("AI không ghi đáp án cho câu này.")}</span>
                  ) : (
                    <>
                      <span className="font-semibold text-fg">{t("Đáp án {answer}.", { answer: q.answer })} </span>
                      <AnswerMarkdown content={q.explanation} citations={citations ?? null} onCite={onCite} />
                    </>
                  )}
                </div>
              )}
              {submitted && !mine && q.answer && (
                <p className="mt-1.5 text-xs text-warn">{t("Bạn chưa chọn câu này.")}</p>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
