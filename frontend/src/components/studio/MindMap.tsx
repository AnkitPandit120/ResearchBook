import { MATH_BEFORE } from "../../lib/citations";
import { useEffect, useMemo, useRef } from "react";
import type { IPureNode } from "markmap-common";
import { Markmap } from "markmap-view";
import { Minus, Plus, Scan } from "lucide-react";
import type { Citation } from "../../api/types";
import { t } from "../../i18n";

/**
 * Sơ đồ tư duy (kiểu Obsidian / Markmap) vẽ từ dàn ý Markdown AI viết: "# trung tâm", "## nhánh",
 * gạch đầu dòng lồng nhau. Vẽ bằng SVG ngay trên máy (thư viện markmap-view, không gọi mạng, không
 * tạo ảnh). Bấm nút tròn để thu / mở nhánh, kéo để di chuyển, cuộn để phóng to / thu nhỏ.
 *
 * Nội dung nút là CHỮ THƯỜNG (đã escape), chỉ giữ **in đậm** - không chèn HTML từ AI.
 */

interface Line {
  depth: number;
  text: string;
}

const CITE = /\s*\[(\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*)\](?!\()/g;

function escapeHtml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

/** Chữ của một nút -> HTML an toàn: escape, **đậm**, [n] thành số nhỏ. */
function nodeHtml(raw: string): string {
  const cites: string[] = [];
  const text = raw.replace(CITE, (whole: string, nums: string, offset: number, all: string) => {
    if (MATH_BEFORE.test(all.slice(Math.max(0, offset - 16), offset))) return whole; // "miền [18, 60]": giữ chữ
    cites.push(nums.replace(/\s+/g, ""));
    return "";
  });
  let html = escapeHtml(text.replace(/[`_]/g, "").trim());
  html = html.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*/g, "");
  if (cites.length) html += ` <sup class="rb-mm-cite">${escapeHtml(cites.join(","))}</sup>`;
  return html;
}

/** Dàn ý Markdown -> cây nút cho markmap. Không có "# trung tâm" thì lấy `fallbackRoot`. */
export function parseMindMap(markdown: string, fallbackRoot: string): IPureNode {
  const lines: Line[] = [];
  let listBase: number | null = null; // thụt lề của gạch đầu dòng đầu tiên dưới tiêu đề hiện tại
  let headingDepth = 1; // cấp của tiêu đề gần nhất (# = 1, ## = 2...)
  for (const rawLine of markdown.replace(/\r\n/g, "\n").split("\n")) {
    if (!rawLine.trim() || /^\s*```/.test(rawLine)) continue;
    const heading = rawLine.match(/^(#{1,6})\s+(.*)$/);
    if (heading) {
      headingDepth = heading[1].length;
      lines.push({ depth: headingDepth, text: heading[2] });
      listBase = null;
      continue;
    }
    const item = rawLine.match(/^(\s*)(?:[-*+]|\d{1,2}[.)])\s+(.*)$/);
    if (item) {
      const indent = item[1].replace(/\t/g, "  ").length;
      if (listBase === null) listBase = indent;
      lines.push({ depth: headingDepth + 1 + Math.max(0, Math.round((indent - listBase) / 2)), text: item[2] });
      continue;
    }
    // Dòng chữ thường (AI viết lố): gắn làm con của dòng trước.
    const prev = lines[lines.length - 1];
    if (prev) lines.push({ depth: prev.depth + 1, text: rawLine.trim() });
  }

  const hasRoot = lines.length > 0 && lines[0].depth === 1 && lines.filter((l) => l.depth === 1).length === 1;
  const root: IPureNode = { content: nodeHtml(hasRoot ? lines[0].text : fallbackRoot), children: [] };
  const stack: { depth: number; node: IPureNode }[] = [{ depth: hasRoot ? 1 : 0, node: root }];
  for (const line of hasRoot ? lines.slice(1) : lines) {
    const node: IPureNode = { content: nodeHtml(line.text), children: [] };
    while (stack.length > 1 && stack[stack.length - 1].depth >= line.depth) stack.pop();
    stack[stack.length - 1].node.children.push(node);
    stack.push({ depth: line.depth, node });
  }
  return root;
}

/** Bảng màu nhánh hợp tông ResearchBook (trầm, dễ đọc ở cả nền sáng lẫn tối). */
const BRANCH_COLORS = ["#c6613f", "#3d8a65", "#b07d3a", "#7b5c96", "#4a78b5", "#b0524a", "#3a8f9c", "#8a6f3d"];

export function MindMap({
  content,
  title,
  height = 420,
}: {
  content: string;
  title: string;
  citations?: Citation[] | null;
  height?: number | string;
}) {
  const svgRef = useRef<SVGSVGElement>(null);
  const mmRef = useRef<Markmap | null>(null);
  const data = useMemo(() => parseMindMap(content, title), [content, title]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const branchOf = new Map<string, number>();
    const mm = Markmap.create(
      svg,
      {
        autoFit: true,
        duration: 300,
        initialExpandLevel: 3,
        maxWidth: 260,
        paddingX: 10,
        spacingHorizontal: 72,
        spacingVertical: 8,
        fitRatio: 0.94,
        color: (node) => {
          // Mỗi nhánh chính một màu, nhánh con cùng màu với nhánh cha.
          const path = node.state?.path?.split(".") ?? [];
          const key = path.length > 1 ? path[1] : path[0] ?? "0";
          if (!branchOf.has(key)) branchOf.set(key, branchOf.size);
          return path.length <= 1 ? "#8a8578" : BRANCH_COLORS[branchOf.get(key)! % BRANCH_COLORS.length];
        },
      },
      data,
    );
    mmRef.current = mm;
    return () => {
      mm.destroy();
      mmRef.current = null;
    };
  }, [data]);

  // Khung đổi kích thước (thu / mở rộng ghi chú, kéo cột): vừa khung lại.
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    let timer = 0;
    const ro = new ResizeObserver(() => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => void mmRef.current?.fit(), 120);
    });
    ro.observe(svg);
    return () => {
      window.clearTimeout(timer);
      ro.disconnect();
    };
  }, []);

  return (
    <div className="rb-mindmap relative overflow-hidden rounded-xl border border-line bg-surface" style={{ height }}>
      <svg ref={svgRef} className="block size-full" aria-label={t("Sơ đồ tư duy: {title}", { title })} role="img" />
      <div className="absolute bottom-2 right-2 flex items-center gap-0.5 rounded-lg border border-line bg-raised/90 p-0.5 shadow-sm backdrop-blur">
        <MapButton label={t("Thu nhỏ")} onClick={() => void mmRef.current?.rescale(0.8)}>
          <Minus className="size-3.5" />
        </MapButton>
        <MapButton label={t("Vừa khung")} onClick={() => void mmRef.current?.fit()}>
          <Scan className="size-3.5" />
        </MapButton>
        <MapButton label={t("Phóng to")} onClick={() => void mmRef.current?.rescale(1.25)}>
          <Plus className="size-3.5" />
        </MapButton>
      </div>
    </div>
  );
}

function MapButton({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="inline-flex size-7 cursor-pointer items-center justify-center rounded-md text-fg-2 transition hover:bg-subtle hover:text-fg"
    >
      {children}
    </button>
  );
}
