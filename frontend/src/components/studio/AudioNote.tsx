import { useState } from "react";
import { Download, Loader2, RotateCcw, TriangleAlert } from "lucide-react";
import { api } from "../../api/client";
import type { Citation, Note } from "../../api/types";
import { fmtNum, t } from "../../i18n";
import { AnswerMarkdown } from "../chat/MessageView";
import { Button, askConfirm, toast } from "../common/ui";
import { SPEAKER } from "./markers";

/**
 * Ghi chú Tóm tắt âm thanh: trình phát (tua được), tải MP3, "Đọc lại" (lần trước lỗi hoặc muốn nghe lại bản mới)
 * và kịch bản bên dưới (tên người nói in đậm, trích dẫn bấm được).
 */

function mmss(sec: number): string {
  const s = Math.round(sec);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function AudioNoteView({
  note,
  onCite,
  onChanged,
}: {
  note: Note;
  onCite?: (c: Citation) => void;
  onChanged: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const audio = note.meta?.audio;
  const error = note.meta?.audio_error;
  // Đổi tệp (Đọc lại) thì đổi src để trình duyệt không phát bản cũ trong bộ nhớ đệm.
  const src = `${api.noteAudioUrl(note.id)}${api.noteAudioUrl(note.id).includes("?") ? "&" : "?"}v=${encodeURIComponent(note.updated_at)}`;

  const redo = async () => {
    const ok = await askConfirm({
      title: t("Đọc lại thành giọng nói?"),
      message: t(
        "Gemini đọc lại kịch bản này thành giọng nói (thay tệp âm thanh hiện có). Tốn tiền đọc giọng như lần tạo; phần kịch bản không phải viết lại.",
      ),
      confirmLabel: t("Đọc lại"),
    });
    if (!ok) return;
    setBusy(true);
    try {
      await api.redoNoteAudio(note.id);
      toast(t("Đã đọc xong"));
      onChanged();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  };

  // Hiện kịch bản: mỗi lượt lời một đoạn, "Minh: ..." / "Emma: ..." / "Léa : ..." -> "**Minh:** ..." cho dễ theo dõi.
  const transcript = note.content
    .split(/\n+/)
    .map((line) => line.trim().replace(SPEAKER, (_m, who: string) => `**${who}:** `))
    .filter(Boolean)
    .join("\n\n");

  return (
    <div>
      <div className="mb-4 rounded-2xl border border-line bg-surface p-3.5">
        {audio ? (
          <>
            <audio controls preload="metadata" src={src} className="w-full" />
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-fg-3">
              <span>
                {mmss(audio.seconds)} ·{" "}
                {fmtNum(audio.bytes / 1024 / 1024, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} MB · MP3 64 kbps
              </span>
              <span className="flex gap-1.5">
                <a
                  href={api.noteAudioUrl(note.id, true)}
                  className="inline-flex h-7 items-center gap-1 rounded-lg px-2 font-medium text-fg-2 transition hover:bg-subtle hover:text-fg"
                >
                  <Download className="size-3.5" /> {t("Tải MP3")}
                </a>
                <Button size="sm" variant="ghost" onClick={() => void redo()} disabled={busy}>
                  {busy ? <Loader2 className="size-3.5 animate-spin" /> : <RotateCcw className="size-3.5" />} {t("Đọc lại")}
                </Button>
              </span>
            </div>
          </>
        ) : (
          <div className="flex flex-wrap items-start gap-2 text-sm">
            <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warn" />
            <p className="min-w-0 flex-1 text-fg-2">
              {error
                ? t("Chưa đọc được thành giọng nói: {error}", { error })
                : t("Ghi chú này chưa có âm thanh.")}{" "}
              {t("Kịch bản vẫn được giữ bên dưới.")}
            </p>
            <Button size="sm" variant="primary" onClick={() => void redo()} disabled={busy}>
              {busy ? <Loader2 className="size-3.5 animate-spin" /> : <RotateCcw className="size-3.5" />}
              {busy ? t("Đang đọc…") : t("Đọc thành giọng nói")}
            </Button>
          </div>
        )}
        {busy && <p className="mt-2 text-xs text-fg-3">{t("Đang đọc thành giọng nói, có thể mất 1-3 phút…")}</p>}
      </div>
      <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-fg-3">{t("Kịch bản")}</h3>
      <AnswerMarkdown content={transcript} citations={note.citations} onCite={onCite} />
    </div>
  );
}
