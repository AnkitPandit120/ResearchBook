import { fromMarkdown } from "mdast-util-from-markdown";

/** Ngay trước ngoặc là ký hiệu / từ chỉ khoảng giá trị ("x ∈ [0, 1]", "miền [18, 60]"): ký hiệu toán, không phải
 * trích dẫn. Cùng quy tắc với backend (app/chat/citations.py). */
export const MATH_BEFORE = /(?:[∈=≤≥<>]|(?:^|[^\p{L}])(?:khoảng|đoạn|miền|interval|range))\s*$/iu;

const CITE_RE = /\[(\s*\d{1,3}(?:\s*(?:[,;]|[-–])\s*\d{1,3})*\s*)\](?!\()/g;
const COPY_CITE_RE = new RegExp(`[ \\t]?${CITE_RE.source}`, "g");
// Trích dẫn đã nhận ra, đánh dấu tạm giữa hai ký tự điều khiển (không bao giờ có trong câu trả lời).
const OPEN = "\u0001";
const CLOSE = "\u0002";
// Chuỗi trích dẫn liền nhau: chỉ cách bởi khoảng trắng, dấu phẩy / chấm phẩy / gạch nối, "và" / "and" / "&".
const RUN_RE = new RegExp(
  `${OPEN}[\\d.]+${CLOSE}(?:\\s*(?:[,;&]|[-–—]|và|and)?\\s*${OPEN}[\\d.]+${CLOSE})+`, // i18n-ignore: regex đọc câu trả lời của AI
  "giu",
);
const ONE_RE = new RegExp(`${OPEN}([\\d.]+)${CLOSE}`, "g");
/** Từ chừng này trích dẫn liền nhau trở lên thì gộp thành một chip gọn (bấm để xem từng cái). */
export const GROUP_MIN = 4;
const MAX_RANGE = 60;

interface MarkdownNode {
  type: string;
  position?: { start: { offset?: number }; end: { offset?: number } };
  children?: MarkdownNode[];
}

function outsideCode(markdown: string, transform: (part: string) => string): string {
  let result = "";
  let offset = 0;
  function visit(node: MarkdownNode) {
    if (node.type === "code" || node.type === "inlineCode") {
      const start = node.position?.start.offset;
      const end = node.position?.end.offset;
      if (start !== undefined && end !== undefined) {
        result += transform(markdown.slice(offset, start)) + markdown.slice(start, end);
        offset = end;
      }
      return;
    }
    node.children?.forEach(visit);
  }
  visit(fromMarkdown(markdown));
  return result + transform(markdown.slice(offset));
}

function parseInner(inner: string): number[] {
  const nums: number[] = [];
  for (const part of inner.split(/[,;]/)) {
    const range = part.trim().match(/^(\d+)\s*[-–]\s*(\d+)$/);
    if (range) {
      const [a, b] = [Number(range[1]), Number(range[2])];
      for (let n = a; n <= b && n - a <= MAX_RANGE; n++) nums.push(n);
    } else if (part.trim()) nums.push(Number(part.trim()));
  }
  return nums;
}

/** [1,2,3,7,9,10,11] -> [[1,2,3],[7],[9,10,11]]: các dãy số liên tiếp. */
export function rangeSegments(nums: number[]): number[][] {
  const out: number[][] = [];
  for (const n of nums) {
    const last = out[out.length - 1];
    if (last && n === last[last.length - 1] + 1) last.push(n);
    else out.push([n]);
  }
  return out;
}

/** Một dãy: [5] -> "5", [5,6] -> "5, 6", [5,6,7] -> "5–7". */
export function formatSegment(seg: number[]): string {
  return seg.length >= 3 ? `${seg[0]}–${seg[seg.length - 1]}` : seg.join(", ");
}

/** [1,2,3,7,9,10,11] -> "1–3, 7, 9–11". */
export function compressRanges(nums: number[]): string {
  return rangeSegments(nums).map(formatSegment).join(", ");
}

/**
 * Đổi [1][2] trong markdown thành link: một trích dẫn -> "#cite-n"; chuỗi từ GROUP_MIN trích dẫn liền nhau trở lên
 * (vd. "[67], [68], … [99]" hay "[46]–[55]") -> MỘT link "#cites-67.68…99" để hiện thành một chip gọn.
 *
 * Cụm nhiều số ([a, b], [a-b]) chỉ là trích dẫn khi mọi số đều là nguồn có thật; không thì giữ nguyên chữ (vd. khoảng
 * tuổi [18, 60]). Trích dẫn tới nguồn không có thì bỏ (dropMissing hoặc đã biết danh sách nguồn) và dọn dấu thừa
 * để lại ("****" khi trích dẫn nằm trong chữ đậm, "()").
 */
export function linkCitations(markdown: string, valid: Set<number>, dropMissing: boolean): string {
  return outsideCode(markdown, (part) => linkProse(part, valid, dropMissing));
}

export function plainForCopy(markdown: string, valid: Set<number>, dropMissing: boolean): string {
  return outsideCode(markdown, (part) => markCitations(part, valid, dropMissing, true));
}

function markCitations(text: string, valid: Set<number>, dropMissing: boolean, forCopy: boolean): string {
  return text.replace(forCopy ? COPY_CITE_RE : CITE_RE, (whole, inner: string, offset: number, all: string) => {
    if (MATH_BEFORE.test(all.slice(Math.max(0, offset - 16), offset))) return whole;
    const group = (inner.match(/\d{1,3}/g) ?? []).length > 1;
    const nums = parseInner(inner);
    const ok = nums.filter((n) => valid.has(n));
    if (group && ok.length !== nums.length) return whole; // không phải trích dẫn: giữ nguyên chữ
    if (!ok.length) return valid.size || dropMissing ? "" : whole;
    return forCopy ? "" : `${OPEN}${ok.join(".")}${CLOSE}`;
  });
}

function linkProse(markdown: string, valid: Set<number>, dropMissing: boolean): string {
  let text = markCitations(markdown, valid, dropMissing, false);
  text = text.replace(/(^|[^*])\*\*\*\*(?!\*)/g, "$1").replace(/\(\s*\)/g, "");

  // Gộp chuỗi liền nhau. "[46]–[55]" (đúng hai trích dẫn nối bằng gạch) = từ 46 tới 55.
  text = text.replace(RUN_RE, (run) => {
    const parts = [...run.matchAll(ONE_RE)].map((m) => m[1].split(".").map(Number));
    let nums = parts.flat();
    if (parts.length === 2 && parts[0].length === 1 && parts[1].length === 1 && /[-–—]/.test(run.replace(ONE_RE, ""))) {
      const [a, b] = [parts[0][0], parts[1][0]];
      const span = Array.from({ length: b - a + 1 }, (_, i) => a + i);
      if (b > a && b - a <= MAX_RANGE && span.every((n) => valid.has(n))) nums = span;
    }
    nums = [...new Set(nums)].sort((x, y) => x - y);
    return `${OPEN}${nums.join(".")}${CLOSE}`;
  });

  text = text.replace(ONE_RE, (_m, list: string) => {
    const nums = list.split(".").map(Number);
    if (nums.length >= GROUP_MIN) return `[${compressRanges(nums)}](#cites-${nums.join(".")})`;
    return nums.map((n) => `[${n}](#cite-${n})`).join("");
  });
  // Xoá khoảng trắng thừa nằm giữa chip trích dẫn và dấu chấm/phẩy/ngoặc đóng ngay sau đó.
  return text.replace(/(\(#cites?-[\d.]+\))\s+([.,;:!?)\]])/g, "$1$2");
}
