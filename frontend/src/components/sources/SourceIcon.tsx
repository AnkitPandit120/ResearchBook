import { FileSpreadsheet, FileText, FileType2, Globe, Image, Presentation, StickyNote, Type } from "lucide-react";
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
};

export function SourceIcon({ type, className = "size-4" }: { type: SourceType | string; className?: string }) {
  const s = STYLES[type] ?? STYLES.txt;
  const Icon = s.icon;
  return <Icon className={`${className} shrink-0 ${s.cls}`} aria-label={t(s.label)} />;
}
