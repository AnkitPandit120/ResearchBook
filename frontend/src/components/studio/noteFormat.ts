/**
 * Thanh định dạng của ô sửa ghi chú: bật / tắt in đậm, in nghiêng, gạch chân, gạch ngang cho đoạn đang chọn.
 * Ghi chú lưu dạng Markdown: **đậm**, *nghiêng*, <u>gạch chân</u>, ~~gạch ngang~~ - giao diện hiển thị được
 * (lib/inlineTags.ts) và bản tải về .md / .docx giữ nguyên hiệu ứng (backend/app/studio/mdblocks.py).
 *
 * Hàm thuần để test bằng node --test (tests/noteFormat.test.mjs).
 */

export type InlineFormat = "bold" | "italic" | "underline" | "strike";

const MARKS: Record<InlineFormat, [string, string]> = {
  bold: ["**", "**"],
  italic: ["*", "*"],
  underline: ["<u>", "</u>"],
  strike: ["~~", "~~"],
};

/** Một lần thay chữ: đoạn [from, to) của ô nhập được thay bằng insert, rồi chọn [selStart, selEnd). */
export interface FormatEdit {
  from: number;
  to: number;
  insert: string;
  selStart: number;
  selEnd: number;
}

/** Số dấu "*" liền nhau ngay trước vị trí i (về bên trái) / ngay sau vị trí i (về bên phải). */
const starsBefore = (text: string, i: number) => {
  let n = 0;
  while (i - n - 1 >= 0 && text[i - n - 1] === "*") n++;
  return n;
};
const starsAfter = (text: string, i: number) => {
  let n = 0;
  while (i + n < text.length && text[i + n] === "*") n++;
  return n;
};

/** Đoạn [start, end) đang nằm giữa cặp dấu của định dạng này -> số ký tự dấu mỗi bên (0 = không). */
function around(text: string, start: number, end: number, kind: InlineFormat): [number, number] {
  const [open, close] = MARKS[kind];
  if (kind === "bold" || kind === "italic") {
    const left = starsBefore(text, start);
    const right = starsAfter(text, end);
    if (kind === "bold" && left >= 2 && right >= 2) return [2, 2];
    // In nghiêng: một dấu, hoặc ba dấu (đậm + nghiêng) - bỏ một dấu mỗi bên. "**chữ**" không phải in nghiêng.
    if (kind === "italic" && left % 2 === 1 && right % 2 === 1) return [1, 1];
    return [0, 0];
  }
  return text.slice(start - open.length, start) === open && text.slice(end, end + close.length) === close
    ? [open.length, close.length]
    : [0, 0];
}

const PREFIX = /^(\s*(?:[-*+•]\s+|\d{1,3}[.)]\s+|>\s?|#{1,6}\s+)?)/;

/** Bọc một dòng: giữ đầu dòng Markdown (gạch đầu dòng, số, "> ", "#") và khoảng trắng ở ngoài dấu. */
function wrapLine(line: string, open: string, close: string, atLineStart: boolean): string {
  const prefix = atLineStart ? (line.match(PREFIX)?.[1] ?? "") : "";
  const rest = line.slice(prefix.length);
  const body = rest.trim();
  if (!body) return line;
  const lead = rest.slice(0, rest.indexOf(body));
  const trail = rest.slice(lead.length + body.length);
  return `${prefix}${lead}${open}${body}${close}${trail}`;
}

/** Bật / tắt một định dạng cho đoạn đang chọn [start, end) trong text. */
export function toggleFormat(text: string, start: number, end: number, kind: InlineFormat): FormatEdit {
  const [open, close] = MARKS[kind];
  if (end < start) [start, end] = [end, start];
  // Đoạn chọn đã được bọc (dấu nằm ngay ngoài đoạn chọn) -> gỡ dấu.
  const [l, r] = around(text, start, end, kind);
  if (l && start !== end) {
    const inner = text.slice(start, end);
    return { from: start - l, to: end + r, insert: inner, selStart: start - l, selEnd: start - l + inner.length };
  }
  const sel = text.slice(start, end);
  // Đoạn chọn gồm cả dấu ("**chữ**") -> gỡ dấu.
  if (sel.length > open.length + close.length && sel.startsWith(open) && sel.endsWith(close)) {
    const inner = sel.slice(open.length, sel.length - close.length);
    const plainItalic = kind !== "italic" || !sel.startsWith("**") || sel.startsWith("***");
    if (plainItalic) return { from: start, to: end, insert: inner, selStart: start, selEnd: start + inner.length };
  }
  // Chưa chọn gì: chèn cặp dấu, đặt con trỏ ở giữa để gõ tiếp.
  if (start === end) {
    return { from: start, to: end, insert: open + close, selStart: start + open.length, selEnd: start + open.length };
  }
  // Bọc từng dòng (Markdown không cho định dạng vắt qua nhiều dòng / nhiều gạch đầu dòng).
  const atStart = start === 0 || text[start - 1] === "\n";
  const insert = sel
    .split("\n")
    .map((line, i) => wrapLine(line, open, close, i > 0 || atStart))
    .join("\n");
  return { from: start, to: end, insert, selStart: start, selEnd: start + insert.length };
}

/** Phím tắt -> định dạng: Ctrl/⌘ + B / I / U, Ctrl/⌘ + Shift + X (gạch ngang). */
export function shortcutFormat(e: { key: string; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean; altKey: boolean }):
  InlineFormat | null {
  if (!(e.ctrlKey || e.metaKey) || e.altKey) return null;
  const key = e.key.toLowerCase();
  if (e.shiftKey) return key === "x" ? "strike" : null;
  return key === "b" ? "bold" : key === "i" ? "italic" : key === "u" ? "underline" : null;
}
