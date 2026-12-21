/**
 * Đọc ghi chú Bản trình bày (Studio → Bản trình bày). Máy chủ lưu dạng Markdown (cũng là nguồn để xuất .pptx):
 *
 *   # Tiêu đề bộ slide
 *   (dòng phụ đề - không bắt buộc)
 *   ## Tiêu đề slide 1
 *   - Gạch đầu dòng, có thể kèm trích dẫn [1]
 *     - Ý con (thụt lề)
 *   > Ghi chú cho người thuyết trình (mỗi dòng bắt đầu bằng "> ")
 *   ## Tiêu đề slide 2
 *   ...
 *
 * Bộ đọc dễ tính: bỏ qua khung ```markdown bao ngoài và dòng phân cách "---"; dòng thường trong slide giữ nguyên như
 * đoạn văn. Không có slide "## " nào -> null (giao diện hiện như ghi chú Markdown thường).
 *
 * Chỉ hàm thuần để test bằng node --test (tests/presentation.test.mjs).
 */

export interface Slide {
  /** Số thứ tự slide, từ 1. */
  n: number;
  title: string;
  /** Nội dung slide (gạch đầu dòng, đoạn văn) dạng Markdown, đã bỏ các dòng ghi chú thuyết trình. */
  body: string;
  /** Chữ của các gạch đầu dòng cấp ngoài cùng (không gồm dấu "- "). */
  bullets: string[];
  /** Ghi chú cho người thuyết trình (đã bỏ "> "), nhiều dòng nối bằng "\n". */
  notes: string;
}

export interface Deck {
  title: string;
  subtitle: string;
  slides: Slide[];
}

const DECK_TITLE = /^#\s+(.+?)\s*#*\s*$/;
const SLIDE_TITLE = /^##\s+(.+?)\s*#*\s*$/;
const NOTE = /^\s{0,3}>\s?(.*)$/;
const TOP_BULLET = /^\s{0,1}(?:[-*+•]|\d+[.)])\s+(.*)$/;
const RULE = /^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$/;
const FENCE = /^\s*```/;

/** Bỏ khung ```markdown … ``` nếu AI bọc cả bài trong một khối mã. */
function unwrapFence(lines: string[]): string[] {
  const first = lines.findIndex((l) => l.trim() !== "");
  if (first < 0 || !FENCE.test(lines[first])) return lines;
  let last = lines.length - 1;
  while (last > first && lines[last].trim() === "") last--;
  return FENCE.test(lines[last]) && last > first ? lines.slice(first + 1, last) : lines.slice(first + 1);
}

/** Gộp các dòng trống liên tiếp, bỏ dòng trống ở đầu / cuối. */
function tidy(lines: string[]): string {
  const out: string[] = [];
  for (const l of lines) {
    if (l.trim() === "" && (out.length === 0 || out[out.length - 1].trim() === "")) continue;
    out.push(l.replace(/\s+$/, ""));
  }
  while (out.length && out[out.length - 1].trim() === "") out.pop();
  return out.join("\n");
}

export function parsePresentation(content: string): Deck | null {
  const lines = unwrapFence(content.replace(/\r\n?/g, "\n").split("\n"));
  let title = "";
  const intro: string[] = [];
  const slides: { title: string; body: string[]; notes: string[] }[] = [];

  for (const line of lines) {
    if (RULE.test(line)) continue;
    const s = line.match(SLIDE_TITLE);
    if (s) {
      slides.push({ title: s[1].trim(), body: [], notes: [] });
      continue;
    }
    const d = line.match(DECK_TITLE);
    if (d && !slides.length && !title) {
      title = d[1].trim();
      continue;
    }
    const cur = slides[slides.length - 1];
    const note = line.match(NOTE);
    if (!cur) {
      if (!note) intro.push(line);
      continue;
    }
    if (note) cur.notes.push(note[1]);
    else cur.body.push(line);
  }

  if (!slides.length) return null;
  return {
    title,
    subtitle: tidy(intro.filter((l) => !FENCE.test(l))),
    slides: slides.map((sl, i) => ({
      n: i + 1,
      title: sl.title,
      body: tidy(sl.body),
      bullets: sl.body.map((l) => l.match(TOP_BULLET)?.[1]?.trim()).filter((b): b is string => !!b),
      notes: tidy(sl.notes),
    })),
  };
}

/**
 * Đếm slide khi bản trình bày đang được viết (thanh tiến trình): nhận từng mẩu chữ của luồng, chỉ xét các dòng đã
 * trọn vẹn nên không giữ cả bài trong bộ nhớ. Trả về số tiêu đề "## " đã thấy.
 */
export function slideCounter(): (chunk: string) => number {
  let pending = "";
  let count = 0;
  return (chunk: string) => {
    pending += chunk;
    const parts = pending.split("\n");
    pending = parts.pop() ?? "";
    for (const line of parts) if (SLIDE_TITLE.test(line)) count++;
    // Dòng đang viết dở đã đủ "## Tiêu đề" thì tính tạm (khi dòng đó trọn vẹn sẽ vào `count`, không bị đếm hai lần).
    return count + (SLIDE_TITLE.test(pending) ? 1 : 0);
  };
}
