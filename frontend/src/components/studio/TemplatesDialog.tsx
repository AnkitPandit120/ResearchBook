import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Loader2, Pencil, Play, Plus, Trash2, Wand2, Zap } from "lucide-react";
import { api } from "../../api/client";
import { keys } from "../../api/hooks";
import type { PromptTemplate, StudioOptions, StudioTaskKey } from "../../api/types";
import { t } from "../../i18n";
import { InlineError } from "../common/Status";
import { Button, Dialog, IconButton, askConfirm, toast } from "../common/ui";
import { Field, INPUT_CLASS } from "../notebook/PasswordInput";
import { OutputLangNote, useStudioLang } from "./OutputLang";
import { SourcePickField, useSourcePick } from "./SourcePicker";

const TEMPLATES_KEY = ["prompt-templates"] as const;
const NAME_MAX = 120;
const DESCRIPTION_MAX = 300;
const PROMPT_MAX = 8000;
const TOPIC_MAX = 1000;

interface Draft {
  id: string | null;
  name: string;
  description: string;
  prompt: string;
}

export function TemplatesDialog({
  notebookId,
  source = null,
  onClose,
  onRun,
}: {
  notebookId: string;
  source?: { id: string; title: string } | null;
  onClose: () => void;
  onRun: (task: StudioTaskKey, label: string, options: StudioOptions) => void;
}) {
  const qc = useQueryClient();
  const templates = useQuery({ queryKey: TEMPLATES_KEY, queryFn: api.listPromptTemplates });
  const lang = useStudioLang(notebookId);
  // Chạy trên một nguồn (menu ⋮ của nguồn): mặc định chỉ nguồn đó và luôn gửi kèm mã nguồn (nguồn có thể đang tắt).
  const pick = useSourcePick(notebookId, source?.id ?? null);
  const [selected, setSelected] = useState<string | null>(null);
  const [topic, setTopic] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);

  const list = templates.data ?? [];
  const mine = list.filter((x) => !x.builtin);
  const builtin = list.filter((x) => x.builtin);
  const current = list.find((x) => x.id === selected) ?? null;

  const refresh = () => qc.invalidateQueries({ queryKey: TEMPLATES_KEY });

  const save = async () => {
    if (!draft) return;
    if (!draft.name.trim()) return toast(t("Hãy đặt tên cho mẫu."), "error");
    if (!draft.prompt.trim()) return toast(t("Hãy viết yêu cầu cho AI trong mẫu."), "error");
    setSaving(true);
    try {
      const body = { name: draft.name, description: draft.description, prompt: draft.prompt };
      const saved = draft.id ? await api.updatePromptTemplate(draft.id, body) : await api.createPromptTemplate(body);
      await refresh();
      setSelected(saved.id);
      setDraft(null);
      toast(t("Đã lưu mẫu"));
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (tpl: PromptTemplate) => {
    const ok = await askConfirm({
      title: t("Xoá mẫu?"),
      message: t("Xoá mẫu “{name}”? Các ghi chú đã tạo từ mẫu này vẫn được giữ.", { name: tpl.name }),
      confirmLabel: t("Xoá mẫu"),
      danger: true,
    });
    if (!ok) return;
    try {
      await api.deletePromptTemplate(tpl.id);
      if (selected === tpl.id) setSelected(null);
      await refresh();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const run = () => {
    if (!current || pick.problem || pick.loading) return;
    onRun("custom", current.name, {
      template_id: current.id,
      topic: topic.trim() || null,
      source_ids: pick.payload,
    });
    onClose();
  };

  if (draft) {
    return (
      <Dialog
        open
        wide
        onClose={() => setDraft(null)}
        title={draft.id ? t("Sửa mẫu") : t("Tạo mẫu mới")}
        footer={
          <>
            <Button variant="ghost" onClick={() => setDraft(null)} disabled={saving}>
              {t("Huỷ")}
            </Button>
            <Button variant="primary" onClick={save} disabled={saving}>
              {saving && <Loader2 className="size-3.5 animate-spin" />} {t("Lưu mẫu")}
            </Button>
          </>
        }
      >
        <div className="space-y-3.5">
          <Field label={t("Tên mẫu")} htmlFor="tpl-name">
            <input
              id="tpl-name"
              autoFocus
              value={draft.name}
              maxLength={NAME_MAX}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              placeholder={t("Ví dụ: Tóm tắt cho buổi họp")}
              className={INPUT_CLASS}
            />
          </Field>
          <Field label={t("Mô tả ngắn")} htmlFor="tpl-desc" optional>
            <input
              id="tpl-desc"
              value={draft.description}
              maxLength={DESCRIPTION_MAX}
              onChange={(e) => setDraft({ ...draft, description: e.target.value })}
              placeholder={t("Một dòng để nhớ mẫu này làm gì")}
              className={INPUT_CLASS}
            />
          </Field>
          <Field
            label={t("Yêu cầu cho AI")}
            htmlFor="tpl-prompt"
            hint={t("Viết như đang dặn một trợ lý: cần làm gì, trình bày theo mục nào, dài bao nhiêu. AI chỉ dựa vào các nguồn đang bật và tự ghi trích dẫn [n].")}
          >
            <textarea
              id="tpl-prompt"
              value={draft.prompt}
              maxLength={PROMPT_MAX}
              rows={12}
              onChange={(e) => setDraft({ ...draft, prompt: e.target.value })}
              placeholder={t("Ví dụ: Liệt kê các quyết định chính, người chịu trách nhiệm và thời hạn, trình bày thành bảng.")}
              className={`${INPUT_CLASS} resize-y font-mono text-[13px] leading-relaxed`}
            />
          </Field>
          <p className="text-right text-[11px] text-fg-3">
            {draft.prompt.length}/{PROMPT_MAX}
          </p>
        </div>
      </Dialog>
    );
  }

  return (
    <Dialog
      open
      wide
      onClose={onClose}
      title={source ? t("Chạy mẫu trên “{title}”", { title: source.title }) : t("Mẫu prompt")}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t("Đóng")}
          </Button>
          <Button variant="primary" onClick={run} disabled={!current || !!pick.problem || pick.loading}>
            <Play className="size-3.5" /> {t("Chạy mẫu")}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <p className="text-xs leading-relaxed text-fg-3">
          {source
            ? t("Chọn một mẫu để chạy riêng trên nguồn này, kể cả khi nguồn đang tắt. Kết quả được lưu thành ghi chú có trích dẫn.")
            : t("Lưu những yêu cầu bạn hay dùng thành mẫu rồi chạy lại trên bất kỳ notebook nào. Kết quả được lưu thành ghi chú, có trích dẫn như các tác vụ Studio khác.")}
        </p>
        {!source && templates.data && <AutoRun notebookId={notebookId} templates={templates.data} />}

        {templates.isPending ? (
          <div className="flex justify-center py-6" role="status" aria-label={t("Đang tải mẫu")}>
            <Loader2 className="size-5 animate-spin text-accent-text" />
          </div>
        ) : templates.isError ? (
          <InlineError
            message={t("Không tải được danh sách mẫu. {error}", { error: templates.error.message })}
            onRetry={() => templates.refetch()}
          />
        ) : (
          <>
            <Section
              title={t("Mẫu của bạn")}
              action={
                <Button
                  size="sm"
                  variant="ghost"
                  className="h-7 px-2 text-xs"
                  onClick={() => setDraft({ id: null, name: "", description: "", prompt: "" })}
                >
                  <Plus className="size-3.5 text-accent-text" /> {t("Tạo mẫu")}
                </Button>
              }
            >
              {mine.length === 0 ? (
                <p className="rounded-xl border border-dashed border-line bg-subtle/25 px-3.5 py-4 text-center text-xs text-fg-3">
                  {t("Chưa có mẫu nào. Bấm Tạo mẫu, hoặc sao chép một mẫu có sẵn bên dưới để sửa theo ý mình.")}
                </p>
              ) : (
                mine.map((tpl) => (
                  <TemplateRow
                    key={tpl.id}
                    tpl={tpl}
                    active={tpl.id === selected}
                    onSelect={() => setSelected(tpl.id)}
                    onEdit={() => setDraft({ id: tpl.id, name: tpl.name, description: tpl.description, prompt: tpl.prompt })}
                    onDelete={() => void remove(tpl)}
                  />
                ))
              )}
            </Section>
            <Section title={t("Mẫu có sẵn")}>
              {builtin.map((tpl) => (
                <TemplateRow
                  key={tpl.id}
                  tpl={tpl}
                  active={tpl.id === selected}
                  onSelect={() => setSelected(tpl.id)}
                  onCopy={() =>
                    setDraft({
                      id: null,
                      name: t("{name} (bản sao)", { name: tpl.name }),
                      description: tpl.description,
                      prompt: tpl.prompt,
                    })
                  }
                />
              ))}
            </Section>
          </>
        )}

        {current && (
          <div className="space-y-3 rounded-xl border border-line bg-subtle/30 p-3">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-fg-3">{t("Yêu cầu của mẫu")}</p>
            <pre className="max-h-40 overflow-y-auto whitespace-pre-wrap break-words font-mono text-[12px] leading-relaxed text-fg-2">
              {current.prompt}
            </pre>
            <SourcePickField notebookId={notebookId} pick={pick} />
            <Field label={t("Tập trung vào")} htmlFor="tpl-topic" optional>
              <input
                id="tpl-topic"
                value={topic}
                maxLength={TOPIC_MAX}
                onChange={(e) => setTopic(e.target.value)}
                placeholder={t("Ví dụ: chỉ chương 2, hoặc phần nói về chi phí")}
                className={INPUT_CLASS}
              />
            </Field>
            <OutputLangNote info={lang.data} />
          </div>
        )}
      </div>
    </Dialog>
  );
}

function AutoRun({ notebookId, templates }: { notebookId: string; templates: PromptTemplate[] }) {
  const qc = useQueryClient();
  const auto = useQuery({ queryKey: keys.autoTemplate(notebookId), queryFn: () => api.getAutoTemplate(notebookId) });
  const [saving, setSaving] = useState(false);
  const change = async (id: string) => {
    setSaving(true);
    try {
      const next = await api.setAutoTemplate(notebookId, id || null);
      qc.setQueryData(keys.autoTemplate(notebookId), next);
      toast(next.template_name ? t("Nguồn mới sẽ tự chạy mẫu “{name}”", { name: next.template_name }) : t("Đã tắt tự chạy mẫu"));
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };
  return (
    <div className="rounded-xl border border-line bg-subtle/30 px-3 py-2.5">
      <label htmlFor="tpl-auto" className="flex flex-wrap items-center gap-2 text-[13px] font-medium text-fg">
        <Zap className="size-3.5 text-accent-text" aria-hidden />
        {t("Tự chạy với mỗi nguồn mới")}
        <select
          id="tpl-auto"
          value={auto.data?.template_id ?? ""}
          disabled={saving || auto.isPending}
          onChange={(e) => void change(e.target.value)}
          className="ml-auto min-w-0 max-w-full rounded-lg border border-line-strong/75 bg-surface px-2 py-1 text-[13px] font-normal text-fg outline-none focus:border-accent"
        >
          <option value="">{t("Tắt")}</option>
          {templates.map((tpl) => (
            <option key={tpl.id} value={tpl.id}>
              {tpl.name}
            </option>
          ))}
        </select>
      </label>
      <p className="mt-1 text-[11px] leading-relaxed text-fg-3">
        {t("Mỗi nguồn thêm vào notebook này sẽ được chạy mẫu đã chọn ngay khi đọc xong, bằng model Studio của notebook, và lưu thành một ghi chú riêng. Mỗi nguồn tốn thêm một lượt gọi AI.")}
      </p>
    </div>
  );
}

function Section({ title, action, children }: { title: string; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section>
      <div className="mb-1.5 flex items-center justify-between px-0.5">
        <h3 className="text-[11px] font-semibold uppercase tracking-wider text-fg-3">{title}</h3>
        {action}
      </div>
      <div className="space-y-1">{children}</div>
    </section>
  );
}

function TemplateRow({
  tpl,
  active,
  onSelect,
  onEdit,
  onDelete,
  onCopy,
}: {
  tpl: PromptTemplate;
  active: boolean;
  onSelect: () => void;
  onEdit?: () => void;
  onDelete?: () => void;
  onCopy?: () => void;
}) {
  return (
    <div
      className={`flex items-center gap-1 rounded-xl border pr-1 transition ${
        active ? "border-accent/60 bg-accent-soft/40" : "border-line bg-raised/60 hover:border-line-strong"
      }`}
    >
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={active}
        className="flex min-w-0 flex-1 cursor-pointer items-start gap-2.5 px-3 py-2 text-left"
      >
        <Wand2 className="mt-0.5 size-3.5 shrink-0 text-accent-text" />
        <span className="min-w-0">
          <span className="block truncate text-[13px] font-medium text-fg">{tpl.name}</span>
          {tpl.description && <span className="line-clamp-2 block text-[11px] text-fg-3">{tpl.description}</span>}
        </span>
      </button>
      {onCopy && (
        <IconButton label={t("Sao chép để sửa")} onClick={onCopy}>
          <Copy className="size-3.5" />
        </IconButton>
      )}
      {onEdit && (
        <IconButton label={t("Sửa mẫu")} onClick={onEdit}>
          <Pencil className="size-3.5" />
        </IconButton>
      )}
      {onDelete && (
        <IconButton label={t("Xoá mẫu")} onClick={onDelete} className="hover:text-danger">
          <Trash2 className="size-3.5" />
        </IconButton>
      )}
    </div>
  );
}
