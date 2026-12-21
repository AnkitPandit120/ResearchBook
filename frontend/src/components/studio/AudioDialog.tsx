import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Lightbulb, Mic, Users } from "lucide-react";
import { api } from "../../api/client";
import type { StudioOptions, StudioTaskKey } from "../../api/types";
import { t } from "../../i18n";
import { Spinner } from "../common/Status";
import { Button, Dialog } from "../common/ui";
import { Field, INPUT_CLASS } from "../notebook/PasswordInput";
import { OutputLangNote, useStudioLang } from "./OutputLang";
import { SourcePickField, useSourcePick } from "./SourcePicker";

/**
 * Hộp thoại Tóm tắt âm thanh (kiểu podcast): hỏi yêu cầu trước khi tạo - nội dung muốn nghe, độ dài 2 / 5 / 10 phút,
 * kiểu (trò chuyện 2 người / một người đọc), giọng, model đọc của Gemini - và ước tính tiền đọc giọng.
 * Kịch bản viết theo Ngôn ngữ trả lời của notebook; tên hai người dẫn theo ngôn ngữ đó (Minh / Lan, James / Emma,
 * Hugo / Léa, 小明 / 小雅, Carlos / Lucía, Jonas / Lena) - giọng chọn theo VAI (khoá "Minh" = người dẫn nam, "Lan" = người giải
 * thích nữ) nên không đổi. Nút "Nguồn" thu hẹp nguồn cho riêng lần tạo này (SourcePicker.tsx).
 */
export function AudioDialog({
  notebookId,
  onClose,
  onRun,
}: {
  notebookId: string;
  onClose: () => void;
  onRun: (task: StudioTaskKey, label: string, options: StudioOptions) => void;
}) {
  const opts = useQuery({ queryKey: ["studio-audio"], queryFn: api.audioOptions, staleTime: 30_000 });
  const outLang = useStudioLang(notebookId);
  const pick = useSourcePick(notebookId);
  const host = (role: "Minh" | "Lan") => outLang.data?.hosts[role] ?? role;
  const [topic, setTopic] = useState("");
  const [minutes, setMinutes] = useState(5);
  const [style, setStyle] = useState<"dialogue" | "narration">("dialogue");
  const [model, setModel] = useState<string | null>(null);
  const [voices, setVoices] = useState<Record<string, string>>({});

  const data = opts.data;
  const modelId = model ?? data?.default_model ?? "";
  const voice = (role: string) => voices[role] ?? data?.default_voices[role] ?? "";
  const est = data?.models.find((m) => m.id === modelId)?.estimates[String(minutes)];

  const submit = () => {
    if (!data?.available || pick.problem || pick.loading) return;
    const chosen: Record<string, string> =
      style === "dialogue" ? { Minh: voice("Minh"), Lan: voice("Lan") } : { narrator: voice("narrator") };
    onRun("audio", t("Tóm tắt âm thanh {n} phút", { n: minutes }), {
      topic: topic.trim() || null,
      minutes,
      audio_style: style,
      voices: chosen,
      tts_model: modelId,
      source_ids: pick.payload,
    });
    onClose();
  };

  const seg = (on: boolean) =>
    `flex-1 cursor-pointer rounded-lg px-3 py-1.5 text-[13px] font-medium transition ${
      on ? "bg-surface text-fg shadow-sm" : "text-fg-3 hover:text-fg"
    }`;
  const select = `${INPUT_CLASS} h-9 py-0`;

  return (
    <Dialog
      open
      onClose={onClose}
      title={t("Tóm tắt âm thanh")}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t("Huỷ")}
          </Button>
          <Button variant="primary" onClick={submit} disabled={!data?.available || !!pick.problem || pick.loading}>
            {t("Tạo")}
          </Button>
        </>
      }
    >
      {opts.isPending ? (
        <Spinner />
      ) : opts.isError || !data ? (
        <p className="text-sm text-danger">{opts.error?.message ?? t("Không tải được tuỳ chọn.")}</p>
      ) : (
        <div className="space-y-4">
          {!data.available && (
            <p className="rounded-xl border border-warn-line bg-warn-soft px-3 py-2.5 text-sm text-warn">
              {data.reason}{" "}
              <Link to="/settings" className="font-medium underline">
                {t("Mở Cài đặt")}
              </Link>
            </p>
          )}

          <SourcePickField notebookId={notebookId} pick={pick} />

          <Field label={t("Bạn muốn nghe gì")} htmlFor="audio-topic" optional hint={t("Để trống: tóm tắt toàn bộ nguồn đã chọn.")}>
            <textarea
              id="audio-topic"
              rows={3}
              maxLength={1000}
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder={t("Ví dụ: Giải thích chương 2 cho người mới bắt đầu, nhấn mạnh các ví dụ thực tế.")}
              className={`${INPUT_CLASS} resize-y py-2.5 leading-relaxed`}
            />
          </Field>
          {outLang.data && (
            <div className="-mt-2">
              <OutputLangNote info={outLang.data} />
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t("Độ dài")} htmlFor="audio-length">
              <div id="audio-length" role="radiogroup" className="flex gap-1 rounded-xl bg-subtle p-1">
                {data.lengths.map((n) => (
                  <button key={n} type="button" role="radio" aria-checked={minutes === n} onClick={() => setMinutes(n)} className={seg(minutes === n)}>
                    {t("{n} phút", { n })}
                  </button>
                ))}
              </div>
            </Field>
            <Field label={t("Kiểu")} htmlFor="audio-style">
              <div id="audio-style" role="radiogroup" className="flex gap-1 rounded-xl bg-subtle p-1">
                <button type="button" role="radio" aria-checked={style === "dialogue"} onClick={() => setStyle("dialogue")} className={seg(style === "dialogue")}>
                  <Users className="mr-1 inline size-3.5" /> {t("2 người")}
                </button>
                <button type="button" role="radio" aria-checked={style === "narration"} onClick={() => setStyle("narration")} className={seg(style === "narration")}>
                  <Mic className="mr-1 inline size-3.5" /> {t("1 người")}
                </button>
              </div>
            </Field>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            {(style === "dialogue"
              ? [
                  ["Minh", t("Giọng {name} (dẫn dắt)", { name: host("Minh") })],
                  ["Lan", t("Giọng {name} (giải thích)", { name: host("Lan") })],
                ]
              : [["narrator", t("Giọng đọc")]]
            ).map(
              ([role, label]) => (
                <Field key={role} label={label} htmlFor={`voice-${role}`}>
                  <select
                    id={`voice-${role}`}
                    value={voice(role)}
                    onChange={(e) => setVoices((v) => ({ ...v, [role]: e.target.value }))}
                    className={select}
                  >
                    {data.voices.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.id} · {v.label}
                      </option>
                    ))}
                  </select>
                </Field>
              ),
            )}
          </div>

          <Field label={t("Model đọc giọng (Google Gemini)")} htmlFor="audio-model">
            <div id="audio-model" role="radiogroup" className="grid gap-2 sm:grid-cols-2">
              {data.models.map((m) => {
                const on = m.id === modelId;
                return (
                  <button
                    key={m.id}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    onClick={() => setModel(m.id)}
                    className={`flex cursor-pointer flex-col items-start rounded-xl border px-3 py-2 text-left transition ${
                      on ? "border-accent bg-accent-soft/60" : "border-line hover:border-line-strong hover:bg-subtle/50"
                    }`}
                  >
                    <span className={`text-[13px] font-medium ${on ? "text-accent-text" : "text-fg"}`}>{m.label}</span>
                    <span className="text-[11.5px] text-fg-3">
                      {m.hint} · ~${m.estimates[String(minutes)].toFixed(3)} / {t("{n} phút", { n: minutes })}
                    </span>
                  </button>
                );
              })}
            </div>
          </Field>

          <div className="rounded-xl border border-line bg-subtle/45 px-3.5 py-3">
            <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-fg-2">
              <Lightbulb className="size-3.5 text-accent-text" /> {t("Cách hoạt động")}
            </p>
            <ul className="space-y-1 text-xs leading-relaxed text-fg-3">
              <li>• {t("AI viết kịch bản nói từ các nguồn đã chọn, rồi Gemini đọc thành giọng nói (thường 1-3 phút).")}</li>
              <li>
                • {t("Tiền đọc giọng ước tính ~${cost}, chưa gồm phần AI viết kịch bản.", { cost: est?.toFixed(3) ?? "?" })}{" "}
                {data.price_note}
              </li>
              <li>• {t("Kết quả là tệp MP3 nghe ngay trong ghi chú, tải về được; kịch bản hiện bên dưới, có trích dẫn.")}</li>
            </ul>
          </div>
        </div>
      )}
    </Dialog>
  );
}
