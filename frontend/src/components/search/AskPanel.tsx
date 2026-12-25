import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Loader2, Search, Sparkles, Square } from "lucide-react";
import { ApiError } from "../../api/client";
import { keys, useModels } from "../../api/hooks";
import { postSSE } from "../../api/sse";
import type { Alternative, AskCitation, AskEvent, Citation } from "../../api/types";
import { t } from "../../i18n";
import { resolveModel } from "../../lib/models";
import { nbTitle } from "../../lib/notebookTitle";
import { ModelPicker } from "../ai/ModelPicker";
import { AnswerActions, AnswerMarkdown, CitationList, ErrorBox, ThinkingBlock } from "../chat/MessageView";
import { Button } from "../common/ui";

const MODEL_KEY = "rb.askModel";

type Status = "idle" | "planning" | "searching" | "answering" | "done" | "empty" | "error" | "stopped";

interface AskState {
  status: Status;
  queries: string[];
  sources: AskCitation[];
  notebooks: number;
  thinking: string;
  content: string;
  citations: AskCitation[] | null;
  error: { message: string; retry: boolean; alternatives: Alternative[] } | null;
}

const INITIAL: AskState = {
  status: "idle",
  queries: [],
  sources: [],
  notebooks: 0,
  thinking: "",
  content: "",
  citations: null,
  error: null,
};

export function AskPanel({ question, onOpen }: { question: string; onOpen: (c: AskCitation) => void }) {
  const qc = useQueryClient();
  const models = useModels();
  const [modelId, setModelId] = useState<string | null>(() => localStorage.getItem(MODEL_KEY));
  const model = resolveModel(models.data, modelId);
  const [state, setState] = useState<AskState>(INITIAL);
  const [asked, setAsked] = useState("");
  const abort = useRef<AbortController | null>(null);

  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => {
    if (question !== asked) {
      abort.current?.abort();
      setState(INITIAL);
    }
  }, [question, asked]);

  const patch = (p: Partial<AskState>) => setState((s) => ({ ...s, ...p }));

  const run = useCallback(
    async (useModel: string | null) => {
      abort.current?.abort();
      const controller = new AbortController();
      abort.current = controller;
      setAsked(question);
      setState({ ...INITIAL, status: "planning" });
      let content = "";
      let thinking = "";
      try {
        for await (const ev of postSSE<AskEvent>(
          "/api/ask",
          { question, model: useModel ?? model?.id ?? null },
          controller.signal,
        )) {
          switch (ev.type) {
            case "plan":
              patch({ status: "searching", queries: ev.queries });
              break;
            case "sources":
              patch({ status: "answering", sources: ev.sources, notebooks: ev.notebooks_searched });
              break;
            case "thinking":
              thinking += ev.text;
              patch({ thinking });
              break;
            case "token":
              content += ev.text;
              patch({ content });
              break;
            case "citations":
              patch({ citations: ev.citations });
              break;
            case "done":
              patch({ status: ev.status === "no_sources" ? "empty" : "done" });
              void qc.invalidateQueries({ queryKey: keys.budget });
              void qc.invalidateQueries({ queryKey: ["usage"] });
              break;
            case "error":
              patch({
                status: "error",
                error: { message: ev.message, retry: ev.retry_with_other_model, alternatives: ev.alternatives ?? [] },
              });
              break;
          }
        }
        if (controller.signal.aborted) setState((s) => (s.status === "done" ? s : { ...s, status: "stopped" }));
      } catch (e) {
        patch({
          status: "error",
          error: { message: e instanceof ApiError ? e.message : t("Đã xảy ra lỗi."), retry: false, alternatives: [] },
        });
      }
    },
    [question, model?.id, qc],
  );

  const busy = state.status === "planning" || state.status === "searching" || state.status === "answering";
  const byN = new Map((state.citations ?? state.sources).map((c) => [c.n, c]));
  const openCitation = (c: Citation) => {
    const full = byN.get(c.n);
    if (full) onOpen(full);
  };

  return (
    <section
      aria-label={t("Hỏi AI trên mọi notebook")}
      className="mt-3 rounded-2xl border border-accent/25 bg-accent-soft/20 px-3.5 py-3"
    >
      <div className="flex flex-wrap items-center gap-2">
        <Sparkles className="size-4 text-accent-text" aria-hidden />
        <span className="text-sm font-medium text-fg">{t("Hỏi AI trên mọi notebook")}</span>
        <div className="ml-auto flex items-center gap-1.5">
          {models.data && (
            <ModelPicker
              data={models.data}
              value={model}
              onChange={(m) => {
                setModelId(m.id);
                localStorage.setItem(MODEL_KEY, m.id);
              }}
              disabled={busy}
              side="bottom"
            />
          )}
          {busy ? (
            <Button size="sm" onClick={() => abort.current?.abort()}>
              <Square className="size-3.5" /> {t("Dừng")}
            </Button>
          ) : (
            <Button size="sm" variant="primary" disabled={!question || !models.data?.models.length} onClick={() => void run(null)}>
              <Sparkles className="size-3.5" />
              {state.status === "idle" ? t("Hỏi AI") : t("Hỏi lại")}
            </Button>
          )}
        </div>
      </div>
      {state.status === "idle" && (
        <p className="mt-1.5 text-[11px] leading-relaxed text-fg-3">
          {t("AI tách câu hỏi thành vài lượt tìm, đọc các đoạn liên quan nhất ở mọi notebook (trừ notebook có mật khẩu) rồi viết câu trả lời có trích dẫn. Các đoạn tìm được được gửi cho hãng AI và tính phí theo model đã chọn.")}
        </p>
      )}

      {state.queries.length > 0 && (
        <p className="mt-2 flex flex-wrap items-center gap-1 text-[11px] text-fg-3">
          <Search className="size-3" aria-hidden />
          {t("Đã tìm:")}
          {state.queries.map((q) => (
            <span key={q} className="rounded-md border border-line bg-raised px-1.5 py-0.5 text-fg-2">
              {q}
            </span>
          ))}
        </p>
      )}
      {state.status === "planning" && <Progress label={t("Đang lên kế hoạch tìm kiếm…")} />}
      {state.status === "searching" && <Progress label={t("Đang tìm trong các notebook…")} />}
      {state.status === "answering" && !state.content && (
        <Progress
          label={t("Đang đọc {n} đoạn từ {notebooks} notebook…", {
            n: state.sources.length,
            notebooks: new Set(state.sources.map((s) => s.notebook_id)).size,
          })}
        />
      )}
      {state.status === "empty" && (
        <p className="mt-2 text-sm text-fg-2">
          {t("Không tìm thấy đoạn nào liên quan trong {n} notebook. Thử hỏi cụ thể hơn hoặc dùng từ ngữ của tài liệu.", {
            n: state.notebooks,
          })}
        </p>
      )}
      {state.thinking && <ThinkingBlock text={state.thinking} active={state.status === "answering" && !state.content} />}
      {state.content && (
        <div className="mt-2">
          <AnswerMarkdown content={state.content} citations={state.citations} onCite={openCitation} />
          {state.citations && state.citations.length > 0 && (
            <>
              <CitationList citations={state.citations} onCite={openCitation} />
              <NotebookList citations={state.citations} />
            </>
          )}
          {state.status === "done" && (
            <AnswerActions content={state.content} citations={state.citations} noteId={null} />
          )}
        </div>
      )}
      {state.status === "stopped" && <p className="mt-2 text-xs text-fg-3">{t("Đã dừng.")}</p>}
      {state.error && (
        <ErrorBox
          message={state.error.message}
          alternatives={state.error.alternatives}
          canRetry={state.error.retry}
          onRetry={(id) => {
            if (id) {
              setModelId(id);
              localStorage.setItem(MODEL_KEY, id);
            }
            void run(id);
          }}
        />
      )}
    </section>
  );
}

function Progress({ label }: { label: string }) {
  return (
    <p className="mt-2 flex items-center gap-2 text-sm text-fg-2" role="status">
      <Loader2 className="size-4 animate-spin text-accent-text" /> {label}
    </p>
  );
}

function NotebookList({ citations }: { citations: AskCitation[] }) {
  const names = [...new Map(citations.map((c) => [c.notebook_id, c.notebook_title])).values()];
  return (
    <p className="mt-1.5 text-[11px] text-fg-3">
      {t("Từ notebook: {names}", { names: names.map((n) => nbTitle(n)).join(", ") })}
    </p>
  );
}
