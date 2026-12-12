import { Fragment, type ReactNode } from "react";

/**
 * Hiển thị văn bản nguồn (đã lưu dạng Markdown nhẹ) thành chữ có định dạng thật:
 * tiêu đề "#", gạch đầu dòng "- ", **đậm**, *nghiêng*, ***đậm nghiêng***, <u>gạch chân</u>,
 * ~~gạch ngang~~, bảng "| a | b |" và dòng phân cách "* * *".
 *
 * Khác với thư viện Markdown, hàm này GIỮ NGUYÊN vị trí từng ký tự của văn bản gốc: mỗi
 * khúc chữ nhìn thấy biết mình nằm ở [start, end) nào, nên tô sáng đoạn trích dẫn (theo
 * char_start/char_end do backend trả về) và vạch phân trang vẫn đặt đúng chỗ.
 */

export type Mark = "b" | "i" | "u" | "s";

/** Một khúc chữ nhìn thấy, ánh xạ về đúng vị trí trong văn bản gốc. */
export interface Piece {
  start: number;
  end: number;
  marks: Mark[];
}

export type BlockKind = "p" | "h1" | "h2" | "h3" | "li" | "row" | "hr";

export interface Block {
  kind: BlockKind;
  start: number; // vị trí bắt đầu dòng trong văn bản gốc (để chèn vạch trang)
  pieces: Piece[];
  cells?: Piece[][]; // kind = "row"
}

const MARKERS: { open: string; close: string; mark: Mark }[] = [
  { open: "<u>", close: "</u>", mark: "u" },
  { open: "~~", close: "~~", mark: "s" },
  { open: "***", close: "***", mark: "b" }, // đậm + nghiêng (thêm "i" bên dưới)
  { open: "**", close: "**", mark: "b" },
  { open: "*", close: "*", mark: "i" },
];

/** Tách định dạng trong một dòng [from, to) của văn bản gốc thành các khúc chữ. */
export function parseInline(text: string, from: number, to: number, base: Mark[] = []): Piece[] {
  const out: Piece[] = [];
  let i = from;
  let plainStart = from;
  const flush = (end: number) => {
    if (end > plainStart) out.push({ start: plainStart, end, marks: base });
  };
  while (i < to) {
    let matched = false;
    for (const m of MARKERS) {
      if (!text.startsWith(m.open, i)) continue;
      const innerStart = i + m.open.length;
      // Dấu mở phải dính chữ (không phải "* * *" hay dấu sao đứng một mình).
      if (innerStart >= to || /\s/.test(text[innerStart])) continue;
      const close = findClose(text, m.close, innerStart, to);
      if (close < 0) continue;
      flush(i);
      const marks = m.open === "***" ? [...base, "b", "i"] as Mark[] : [...base, m.mark];
      out.push(...parseInline(text, innerStart, close, marks));
      i = close + m.close.length;
      plainStart = i;
      matched = true;
      break;
    }
    if (!matched) i++;
  }
  flush(to);
  return out;
}

function findClose(text: string, close: string, from: number, to: number): number {
  let j = text.indexOf(close, from);
  while (j >= 0 && j + close.length <= to) {
    // Dấu đóng phải dính chữ phía trước; với "*" thì không được là một phần của "**".
    const prevOk = !/\s/.test(text[j - 1]);
    const isPartOfLonger = close === "*" && (text[j + 1] === "*" || text[j - 1] === "*");
    if (prevOk && !isPartOfLonger && j > from) return j;
    j = text.indexOf(close, j + 1);
  }
  return -1;
}

const HR = /^\s*(\*\s*){3,}$|^\s*(-\s*){3,}$|^\s*(_\s*){3,}$/;
const TABLE_SEPARATOR = /^\s*\|[\s:|-]+\|\s*$/;

/**
 * Chia văn bản gốc thành các khối (đoạn, tiêu đề, gạch đầu dòng, hàng bảng, dòng phân cách).
 * Các dòng thường liền nhau (vd. từng dòng của một trang PDF) gộp thành MỘT đoạn, giữ nguyên
 * chỗ xuống dòng; đoạn mới bắt đầu sau một dòng trống.
 */
export function parseBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  let pos = 0;
  let prevWasBlank = true;
  while (pos <= text.length) {
    const nl = text.indexOf("\n", pos);
    const end = nl < 0 ? text.length : nl;
    const line = text.slice(pos, end);
    if (!line.trim()) {
      prevWasBlank = true;
    } else if (!TABLE_SEPARATOR.test(line)) {
      const block = lineBlock(text, line, pos, end);
      const last = blocks[blocks.length - 1];
      if (block.kind === "p" && last?.kind === "p" && !prevWasBlank) {
        // Nối vào đoạn trước: giữ ký tự xuống dòng giữa hai dòng (vị trí pos - 1).
        last.pieces.push({ start: pos - 1, end: pos, marks: [] }, ...block.pieces);
      } else {
        blocks.push(block);
      }
      prevWasBlank = false;
    }
    if (nl < 0) break;
    pos = nl + 1;
  }
  return blocks;
}

function lineBlock(text: string, line: string, start: number, end: number): Block {
  if (HR.test(line)) return { kind: "hr", start, pieces: [] };
  const h = /^(#{1,6})\s+/.exec(line);
  if (h) {
    const level = h[1].length;
    const kind: BlockKind = level === 1 ? "h1" : level === 2 ? "h2" : "h3";
    return { kind, start, pieces: parseInline(text, start + h[0].length, end) };
  }
  const li = /^\s*[-•*]\s+/.exec(line);
  if (li) return { kind: "li", start, pieces: parseInline(text, start + li[0].length, end) };
  if (/^\s*\|.*\|\s*$/.test(line)) {
    const cells: Piece[][] = [];
    let c = text.indexOf("|", start) + 1;
    while (c < end) {
      const next = text.indexOf("|", c);
      if (next < 0 || next > end) break;
      const cell = text.slice(c, next);
      if (!/^\s*:?-{3,}:?\s*$/.test(cell)) {
        const lead = cell.length - cell.trimStart().length;
        const trail = cell.length - cell.trimEnd().length;
        cells.push(parseInline(text, c + lead, next - trail));
      }
      c = next + 1;
    }
    if (cells.length) return { kind: "row", start, pieces: [], cells };
  }
  return { kind: "p", start, pieces: parseInline(text, start, end) };
}

/** Một đoạn trích ngắn (vd. ô xem nhanh trích dẫn) có định dạng, bỏ dấu "#" / "- " đầu dòng. */
export function InlineFormatted({ text }: { text: string }) {
  const clean = text.replace(/(^|\n)\s*(#{1,6}|[-•])\s+/g, "$1");
  return <>{parseInline(clean, 0, clean.length).map((p, i) => wrapMarks(clean.slice(p.start, p.end), p.marks, i))}</>;
}

/** Bọc một khúc chữ bằng các thẻ định dạng tương ứng. */
export function wrapMarks(node: ReactNode, marks: Mark[], key: string | number): ReactNode {
  let out = node;
  for (const m of marks) {
    if (m === "b") out = <strong className="font-semibold text-fg">{out}</strong>;
    else if (m === "i") out = <em className="italic">{out}</em>;
    else if (m === "u") out = <u className="decoration-fg-3/70 underline-offset-[3px]">{out}</u>;
    else if (m === "s") out = <s className="decoration-fg-3">{out}</s>;
  }
  return <Fragment key={key}>{out}</Fragment>;
}
