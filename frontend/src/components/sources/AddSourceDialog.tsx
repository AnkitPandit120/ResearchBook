import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ClipboardPaste, FileUp, Link2, Loader2, Upload } from "lucide-react";
import { api } from "../../api/client";
import { keys } from "../../api/hooks";
import type { Source } from "../../api/types";
import { t } from "../../i18n";
import { askConfirm, Button, Dialog, toast } from "../common/ui";
import { findUrlDuplicate, splitDuplicateFiles } from "./duplicates";

type Tab = "file" | "text" | "url";

/** Tải tệp lên làm nguồn (dùng chung cho hộp thoại và kéo thả vào trang notebook). Trả về thông báo; lỗi thì ném. */
export async function uploadSourceFiles(
  qc: ReturnType<typeof useQueryClient>,
  notebookId: string,
  files: File[],
): Promise<string> {
  const r = await api.uploadSources(notebookId, files);
  await qc.invalidateQueries({ queryKey: keys.sources(notebookId) });
  await qc.invalidateQueries({ queryKey: keys.notebook(notebookId) });
  if (r.rejected.length) throw new Error(r.rejected.map((x) => `${x.filename}: ${x.error}`).join("\n"));
  return r.created.length === 1
    ? t("Đã thêm \"{title}\"", { title: r.created[0].title })
    : t("Đã thêm {n} nguồn", { n: r.created.length });
}

export async function keepNewFiles(
  qc: ReturnType<typeof useQueryClient>,
  notebookId: string,
  files: File[],
): Promise<File[]> {
  const { fresh, dupes } = splitDuplicateFiles(files, qc.getQueryData<Source[]>(keys.sources(notebookId)));
  if (!dupes.length) return files;
  const message =
    dupes.length === 1
      ? t("\"{name}\" có vẻ đã có trong notebook này (nguồn \"{title}\"). Vẫn thêm lần nữa?", {
          name: dupes[0].file.name,
          title: dupes[0].source.title,
        })
      : t("{n} tệp có vẻ đã có trong notebook này: {names}. Vẫn thêm lần nữa?", {
          n: dupes.length,
          names: dupes.map((d) => d.file.name).join(", "),
        });
  const again = await askConfirm({
    title: t("Tệp đã có trong notebook"),
    message,
    confirmLabel: t("Vẫn thêm"),
    cancelLabel: fresh.length ? t("Bỏ qua tệp trùng") : t("Huỷ"),
  });
  return again ? files : fresh;
}
const ACCEPT =
  ".pdf,.docx,.pptx,.xlsx,.epub,.html,.htm,.odt,.ods,.odp,.txt,.md,.markdown,.png,.jpg,.jpeg,.webp,.mp3,.m4a,.wav,.ogg,.oga,.opus,.flac,.aac,.mp4,.m4v,.mov,.webm,.mpeg,.mpg";

export default function AddSourceDialog({
  notebookId,
  open,
  onClose,
}: {
  notebookId: string;
  open: boolean;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [tab, setTab] = useState<Tab>("file");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [dragging, setDragging] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const done = async (message: string) => {
    await qc.invalidateQueries({ queryKey: keys.sources(notebookId) });
    await qc.invalidateQueries({ queryKey: keys.notebook(notebookId) });
    toast(message);
    setText("");
    setTitle("");
    setUrl("");
    setError(null);
    onClose();
  };

  const run = async (fn: () => Promise<string>) => {
    setBusy(true);
    setError(null);
    try {
      await done(await fn());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const upload = async (files: File[]) => {
    if (!files.length) return;
    const keep = await keepNewFiles(qc, notebookId, files);
    if (keep.length) void run(() => uploadSourceFiles(qc, notebookId, keep));
  };

  const addUrl = async () => {
    const dupe = findUrlDuplicate(url, qc.getQueryData<Source[]>(keys.sources(notebookId)));
    if (
      dupe &&
      !(await askConfirm({
        title: t("Trang đã có trong notebook"),
        message: t("Link này đã có trong notebook (nguồn \"{title}\"). Vẫn thêm lần nữa?", { title: dupe.title }),
        confirmLabel: t("Vẫn thêm"),
      }))
    )
      return;
    void run(async () => {
      await api.addUrlSource(notebookId, url);
      return t("Đang tải trang web…");
    });
  };

  const tabs: { key: Tab; label: string; icon: typeof FileUp }[] = [
    { key: "file", label: t("Tải tệp"), icon: FileUp },
    { key: "text", label: t("Dán văn bản"), icon: ClipboardPaste },
    { key: "url", label: t("Trang web"), icon: Link2 },
  ];

  return (
    <Dialog open={open} onClose={onClose} title={t("Thêm nguồn tài liệu")}>
      <div
        onDragEnter={(e) => e.stopPropagation()}
        onDragOver={(e) => e.stopPropagation()}
        onDragLeave={(e) => e.stopPropagation()}
        onDrop={(e) => {
          e.preventDefault();
          e.stopPropagation();
        }}
      >
      <div className="mb-4 flex gap-1 rounded-xl border border-line bg-subtle/75 p-1" role="tablist">
        {tabs.map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            onClick={() => {
              setTab(key);
              setError(null);
            }}
            className={`flex flex-1 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-2 py-1.5 text-sm transition sm:px-3 ${
              tab === key
                ? "bg-raised font-medium text-fg shadow-[0_1px_2px_rgba(25,24,21,0.06)]"
                : "text-fg-2 hover:text-fg"
            }`}
          >
            <Icon className={`size-4 ${tab === key ? "text-accent-text" : ""}`} /> {label}
          </button>
        ))}
      </div>

      {tab === "file" && (
        <div
          onDragEnter={(e) => {
            e.stopPropagation();
            setDragging(true);
          }}
          onDragOver={(e) => {
            e.preventDefault();
            e.stopPropagation();
            setDragging(true);
          }}
          onDragLeave={(e) => {
            e.stopPropagation();
            setDragging(false);
          }}
          onDrop={(e) => {
            e.preventDefault();
            e.stopPropagation();
            setDragging(false);
            void upload(Array.from(e.dataTransfer.files));
          }}
          onClick={() => fileRef.current?.click()}
          className={`flex cursor-pointer flex-col items-center justify-center gap-2.5 rounded-2xl border border-dashed px-5 py-10 text-center transition ${
            dragging
              ? "border-accent bg-accent-soft/55"
              : "border-line-strong/85 bg-subtle/35 hover:border-accent/60 hover:bg-subtle/65"
          }`}
        >
          <span className="flex size-11 items-center justify-center rounded-xl border border-accent/25 bg-accent-soft text-accent-text">
            <Upload className="size-5" />
          </span>
          <p className="text-sm font-medium text-fg">{t("Kéo thả tệp vào đây hoặc bấm để chọn")}</p>
          <p className="text-xs text-fg-2">
            {t("PDF, Word, PowerPoint, Excel, EPUB, HTML, ODT/ODS/ODP, TXT, MD, ảnh (PNG/JPG/WebP) · tối đa 50 MB mỗi tệp")}
          </p>
          <p className="max-w-sm text-[11px] leading-relaxed text-fg-3">
            {t("PDF scan và ảnh chụp tài liệu được AI đọc chữ (tính phí theo model có \"vision\"; xem chi phí ở trang Chi phí).")}
          </p>
          <p className="max-w-sm text-[11px] leading-relaxed text-fg-3">
            {t("Âm thanh (MP3, M4A, WAV…) và video (MP4, MOV, WebM) được Google Gemini chép lời kèm mốc thời gian, tối đa {mb} MB mỗi tệp. Cần API key Gemini, tính phí theo model Gemini rẻ nhất.", { mb: 300 })}
          </p>
          <input
            ref={fileRef}
            type="file"
            multiple
            accept={ACCEPT}
            className="hidden"
            onChange={(e) => {
              void upload(Array.from(e.target.files ?? []));
              e.target.value = "";
            }}
          />
        </div>
      )}

      {tab === "text" && (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void run(async () => {
              const s = await api.addTextSource(notebookId, { text, title: title.trim() || null });
              return t("Đã thêm \"{title}\"", { title: s.title });
            });
          }}
        >
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder={t("Tiêu đề (không bắt buộc)")}
            maxLength={200}
            className="w-full rounded-xl border border-line-strong/75 bg-surface px-3.5 py-2 text-sm text-fg outline-none transition focus:border-accent focus:ring-3 focus:ring-accent-soft"
          />
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={t("Dán nội dung vào đây…")}
            rows={10}
            className="w-full resize-y rounded-xl border border-line-strong/75 bg-surface px-3.5 py-2.5 text-sm leading-relaxed text-fg outline-none transition focus:border-accent focus:ring-3 focus:ring-accent-soft"
          />
          <div className="flex justify-end">
            <Button type="submit" variant="primary" disabled={busy || !text.trim()}>
              {t("Thêm nguồn")}
            </Button>
          </div>
        </form>
      )}

      {tab === "url" && (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void addUrl();
          }}
        >
          <input
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder={t("https://… hoặc link YouTube")}
            inputMode="url"
            className="w-full rounded-xl border border-line-strong/75 bg-surface px-3.5 py-2 text-sm text-fg outline-none transition focus:border-accent focus:ring-3 focus:ring-accent-soft"
          />
          <p className="text-xs leading-relaxed text-fg-3">
            {t("Lấy nội dung chính của trang, bỏ menu và quảng cáo.")}{" "}
            {t("Link YouTube: lấy phụ đề của video (kèm mốc thời gian), không cần API key.")}{" "}
            {t("Trang cần đăng nhập hoặc chặn công cụ tự động thì hãy sao chép nội dung và dùng \"Dán văn bản\".")}
          </p>
          <div className="flex justify-end">
            <Button type="submit" variant="primary" disabled={busy || !url.trim()}>
              {t("Thêm nguồn")}
            </Button>
          </div>
        </form>
      )}

      {busy && (
        <p className="mt-3 flex items-center gap-2 text-sm text-fg-2">
          <Loader2 className="size-4 animate-spin text-accent-text" /> {t("Đang gửi…")}
        </p>
      )}
      {error && (
        <p className="mt-3 whitespace-pre-line rounded-xl border border-danger-line bg-danger-soft px-3.5 py-2.5 text-sm text-danger">
          {error}
        </p>
      )}
      </div>
    </Dialog>
  );
}
