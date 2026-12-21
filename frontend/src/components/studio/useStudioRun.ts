import { useCallback, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ApiError, api } from "../../api/client";
import { keys } from "../../api/hooks";
import { addSessionCost } from "../../lib/cost";
import { postSSE } from "../../api/sse";
import { t } from "../../i18n";
import { CARD_COUNT, QUIZ_COUNT } from "./markers";
import { slideCounter } from "./presentation";
import type { Alternative, Citation, ReasoningLevel, StudioEvent, StudioOptions, StudioTaskKey, Usage } from "../../api/types";

export interface StudioRun {
  /** Mã riêng mỗi lần chạy (thanh tiến trình bắt đầu lại từ đầu, không trượt từ lần trước). */
  runId: number;
  task: StudioTaskKey;
  title: string;
  options: StudioOptions;
  modelLabel: string | null;
  reasoning: ReasoningLevel | null;
  strategy: "single" | "map_reduce" | null;
  parts: number;
  stage: "connecting" | "map" | "reduce" | "design" | "write" | "audio" | "encode";
  progress: { done: number; total: number; message: string } | null;
  /**
   * Số câu (Bài kiểm tra) / thẻ (Thẻ ghi nhớ) / slide (Bản trình bày) AI đã soạn xong - chỉ đếm để hiện tiến trình,
   * KHÔNG giữ nội dung (không spoil).
   */
  quizDone: number;
  citations: Citation[] | null;
  usage: (Usage & { calls?: number }) | null;
  status: "running" | "done" | "error" | "stopped";
  noteId: string | null;
  error: { code: string; message: string; retry: boolean; alternatives: Alternative[] } | null;
}

/** Chạy một tác vụ Studio qua SSE; mỗi lúc chỉ một tác vụ. */
export function useStudioRun(notebookId: string) {
  const qc = useQueryClient();
  const [run, setRun] = useState<StudioRun | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const start = useCallback(
    async (
      task: StudioTaskKey,
      title: string,
      model: string | null,
      reasoning: ReasoningLevel | null,
      options: StudioOptions = {},
    ) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      const patch = (p: Partial<StudioRun>) => setRun((cur) => (cur ? { ...cur, ...p } : cur));
      setRun({
        runId: Date.now(), task, title, options, modelLabel: null, reasoning, strategy: null, parts: 0, stage: "connecting",
        progress: null, quizDone: 0, citations: null, usage: null, status: "running", noteId: null, error: null,
      });
      // Chỉ giữ đoạn cuối để đếm tiêu đề "### Câu N." / "### Question N." / "### Card N"... vừa viết xong; nội dung
      // không bao giờ hiện lên giao diện.
      let tail = "";
      let quizDone = 0;
      const countSlides = task === "presentation" ? slideCounter() : null;
      try {
        const body = {
          model,
          reasoning_level: reasoning,
          topic: options.topic || null,
          count: options.count ?? null,
          ...(task === "custom" ? { template_id: options.template_id ?? null } : {}),
          ...(options.source_ids?.length ? { source_ids: options.source_ids } : {}),
          ...(task === "report" && options.length ? { length: options.length } : {}),
          ...(task === "presentation" && options.theme
            ? { theme: options.theme, theme_prompt: options.theme === "custom" ? options.theme_prompt ?? null : null }
            : {}),
          ...(task === "audio"
            ? {
                minutes: options.minutes ?? 5,
                audio_style: options.audio_style ?? "dialogue",
                voices: options.voices ?? null,
                tts_model: options.tts_model ?? null,
              }
            : {}),
        };
        for await (const ev of postSSE<StudioEvent>(api.studioUrl(notebookId, task), body, controller.signal)) {
          switch (ev.type) {
            case "start":
              patch({ modelLabel: ev.model_label, reasoning: ev.reasoning_level, strategy: ev.strategy, parts: ev.parts });
              break;
            case "progress":
              patch({ stage: ev.stage, progress: { done: ev.done, total: ev.total, message: ev.message } });
              break;
            case "token":
              if (task === "quiz" || task === "flashcards") {
                tail = (tail + ev.text).slice(-4000);
                // Tiêu đề trong bài AI viết (mọi ngôn ngữ đầu ra), không phải chữ hiển thị.
                const heading = new RegExp(task === "quiz" ? QUIZ_COUNT : CARD_COUNT);
                const nums = [...tail.matchAll(heading)].map((m) => Number(m[1]));
                // Đang viết câu N -> đã xong N-1 câu.
                const done = nums.length ? Math.max(...nums) - 1 : 0;
                if (done > quizDone) {
                  quizDone = done;
                  patch({ quizDone });
                }
              } else if (countSlides) {
                // Đang viết slide N -> đã xong N-1 slide.
                const done = Math.max(0, countSlides(ev.text) - 1);
                if (done > quizDone) {
                  quizDone = done;
                  patch({ quizDone });
                }
              }
              break;
            case "citations":
              patch({ citations: ev.citations });
              break;
            case "usage": {
              const { type: _t, ...usage } = ev;
              addSessionCost(usage.cost_usd);
              patch({ usage });
              break;
            }
            case "done":
              patch({ status: "done", noteId: ev.note_id, quizDone: options.count ?? quizDone });
              void qc.invalidateQueries({ queryKey: keys.budget });
              void qc.invalidateQueries({ queryKey: ["usage"] });
              break;
            case "error":
              patch({
                status: "error",
                error: { code: ev.code, message: ev.message, retry: ev.retry_with_other_model, alternatives: ev.alternatives ?? [] },
              });
              break;
          }
        }
        if (controller.signal.aborted) patch({ status: "stopped" });
      } catch (e) {
        const message = e instanceof ApiError ? e.message : t("Đã xảy ra lỗi.");
        patch({ status: "error", error: { code: "request", message, retry: false, alternatives: [] } });
      } finally {
        if (abortRef.current === controller) abortRef.current = null;
        await qc.invalidateQueries({ queryKey: keys.notes(notebookId) });
      }
    },
    [notebookId, qc],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);
  const clear = useCallback(() => setRun(null), []);
  return { run, start, stop, clear, busy: run?.status === "running" };
}
