import {
  BookOpen,
  Clapperboard,
  FileCode2,
  FileSpreadsheet,
  FileText,
  FileType2,
  Globe,
  Image,
  Music,
  Presentation,
  StickyNote,
  TvMinimalPlay,
  Type,
} from "lucide-react";
import type { SourceType } from "../../api/types";
import { N, t } from "../../i18n";

const STYLES: Record<string, { icon: typeof FileText; cls: string; label: string }> = {
  pdf: { icon: FileType2, cls: "text-danger", label: "PDF" },
  docx: { icon: FileText, cls: "text-accent-text", label: "Word" },
  txt: { icon: Type, cls: "text-fg-2", label: N("Văn bản") },
  md: { icon: Type, cls: "text-fg-2", label: "Markdown" },
  text: { icon: StickyNote, cls: "text-warn", label: N("Văn bản dán") },
  url: { icon: Globe, cls: "text-ok", label: N("Trang web") },
  pptx: { icon: Presentation, cls: "text-warn", label: "PowerPoint" },
  xlsx: { icon: FileSpreadsheet, cls: "text-ok", label: "Excel" },
  image: { icon: Image, cls: "text-think", label: N("Ảnh") },
  audio: { icon: Music, cls: "text-think", label: N("Âm thanh") },
  video: { icon: Clapperboard, cls: "text-danger", label: "Video" },
  youtube: { icon: TvMinimalPlay, cls: "text-danger", label: "YouTube" },
  epub: { icon: BookOpen, cls: "text-accent-text", label: "EPUB" },
  html: { icon: FileCode2, cls: "text-ok", label: "HTML" },
  // OpenDocument (LibreOffice): cùng biểu tượng / màu với Word, Excel, PowerPoint.
  odt: { icon: FileText, cls: "text-accent-text", label: "OpenDocument (.odt)" },
  ods: { icon: FileSpreadsheet, cls: "text-ok", label: "OpenDocument (.ods)" },
  odp: { icon: Presentation, cls: "text-warn", label: "OpenDocument (.odp)" },
};

const YOUTUBE_HOST = /^(?:[a-z0-9-]+\.)?(?:youtube\.com|youtube-nocookie\.com|youtu\.be)$/i;

export function isYouTubeUrl(url: string | null | undefined): boolean {
  if (!url) return false;
  try {
    return YOUTUBE_HOST.test(new URL(url).hostname);
  } catch {
    return false;
  }
}

export function SourceIcon({
  type,
  url,
  className = "size-4",
}: {
  type: SourceType | string;
  url?: string | null;
  className?: string;
}) {
  const s = (type === "url" && isYouTubeUrl(url) ? STYLES.youtube : STYLES[type]) ?? STYLES.txt;
  const Icon = s.icon;
  return <Icon className={`${className} shrink-0 ${s.cls}`} aria-label={t(s.label)} />;
}
