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

// ------------------------------------------------------------------ bố cục từng slide (giống bản .pptx)

/** Một dòng nội dung của slide: gạch đầu dòng / ý đánh số / tên thẻ "### " / dòng chữ thường. */
export interface SlideItem {
  /** Markdown trong dòng, đã bỏ trích dẫn [n]. */
  text: string;
  level: number;
  bullet: boolean;
  /** Dòng "### " (tên thẻ). */
  head: boolean;
  /** Ý đánh số: "1." / "2)" (text không gồm số). */
  marker: string;
}

export type SlideLayout = "section" | "cards" | "stats" | "steps" | "statement" | "bullets";

const ITEM_BULLET = /^(\s*)[-*+•]\s+(.*)$/;
const ITEM_NUMBER = /^(\s*)(\d{1,3}[.)])\s+(.*)$/;
const ITEM_HEAD = /^\s{0,3}#{3,6}\s+(.*?)\s*#*\s*$/;
const CITES = /\s*\[\s*\d{1,3}(?:\s*(?:[,;]|[-–])\s*\d{1,3})*\s*\](?!\()/g;
const LEAD = /^\s*\*\*([^*\n]{1,90}?)\*\*\s*(?:[:：—–-]\s*)?(.*)$/;

/** Bỏ trích dẫn [n] khỏi chữ trên slide (bản .pptx gom nguồn vào trang cuối) -> [chữ, các số đã trích]. */
export function stripCites(text: string): [string, number[]] {
  const nums: number[] = [];
  const clean = text.replace(CITES, (m) => {
    for (const part of m.matchAll(/(\d{1,3})\s*[-–]\s*(\d{1,3})|(\d{1,3})/g)) {
      if (part[3]) nums.push(Number(part[3]));
      else for (let n = Number(part[1]); n <= Number(part[2]) && n - Number(part[1]) <= 20; n++) nums.push(n);
    }
    return "";
  });
  return [clean.replace(/\s+/g, " ").trim(), nums];
}

/** Nội dung slide (body của parsePresentation) -> các dòng, theo cùng quy tắc với backend pptx_export.parse_deck. */
export function slideItems(body: string): { items: SlideItem[]; cited: number[] } {
  const items: SlideItem[] = [];
  const cited: number[] = [];
  let stack: number[] = [];
  const push = (raw: string, item: Omit<SlideItem, "text">) => {
    const [text, nums] = stripCites(raw);
    cited.push(...nums);
    if (text) items.push({ text, ...item });
  };
  for (const raw of body.split("\n")) {
    const line = raw.replace(/\s+$/, "");
    if (!line.trim() || RULE.test(line) || FENCE.test(line)) {
      stack = [];
      continue;
    }
    const h = line.match(ITEM_HEAD);
    if (h) {
      stack = [];
      push(h[1], { level: 0, bullet: false, head: true, marker: "" });
      continue;
    }
    const b = line.match(ITEM_BULLET);
    const n = b ? null : line.match(ITEM_NUMBER);
    if (b || n) {
      const indent = (b ?? n)![1].replace(/\t/g, "    ").length;
      while (stack.length && stack[stack.length - 1] > indent) stack.pop();
      if (!stack.length || stack[stack.length - 1] < indent) stack.push(indent);
      push(b ? b[2] : n![3], { level: Math.min(stack.length - 1, 2), bullet: !!b, head: false, marker: n ? n[2] : "" });
      continue;
    }
    stack = [];
    push(line.trim(), { level: 0, bullet: false, head: false, marker: "" });
  }
  return { items, cited };
}

/** "**Ý chính**: giải thích" -> ["Ý chính", "giải thích"]; không có phần in đậm đầu dòng -> [null, chữ]. */
export function splitLead(md: string): [string | null, string] {
  const m = md.match(LEAD);
  return m ? [m[1].trim(), m[2].trim()] : [null, md];
}

const plainText = (md: string) => md.replace(/\*\*|__|`|~~|<\/?(?:u|ins|s|del|strike)>/gi, "").replace(/\*/g, "");

/** "**62%** ý nghĩa" -> ["62%", "ý nghĩa"]: con số ngắn (có chữ số) in đậm ở đầu + phần giải thích. */
export function statParts(md: string): [string, string] | null {
  const [lead, rest] = splitLead(md);
  return lead && rest && plainText(lead).length <= 14 && /\d/.test(lead) ? [lead, rest] : null;
}

/** Các thẻ: [tên thẻ, các dòng bên dưới]. */
export function cardGroups(items: SlideItem[]): [string, SlideItem[]][] {
  const groups: [string, SlideItem[]][] = [];
  for (const it of items) {
    if (it.head) groups.push([it.text, []]);
    else if (groups.length) groups[groups.length - 1][1].push(it);
  }
  return groups;
}

/** Các bước: ý đánh số cấp ngoài cùng + các dòng ngay sau nó. */
export function stepGroups(items: SlideItem[]): [string, SlideItem[]][] {
  const groups: [string, SlideItem[]][] = [];
  for (const it of items) {
    if (it.level === 0 && it.marker) groups.push([it.text, []]);
    else if (groups.length) groups[groups.length - 1][1].push(it);
  }
  return groups;
}

/** Bố cục của slide theo cấu trúc - GIỐNG slide_layout() ở backend/app/studio/pptx_export.py. */
export function slideLayout(items: SlideItem[]): SlideLayout {
  if (!items.length) return "section";
  const heads = items.filter((i) => i.head);
  if (items[0].head && heads.length >= 2 && heads.length <= 4 && cardGroups(items).every(([, body]) => body.length))
    return "cards";
  if (!heads.length && items.length >= 2 && items.length <= 4 && items.every((i) => i.level === 0 && i.bullet && statParts(i.text)))
    return "stats";
  const top = items.filter((i) => i.level === 0);
  if (!heads.length && top.length >= 3 && top.length <= 6 && top.every((i) => i.marker) && items[0].marker) return "steps";
  if (items.length === 1 && !items[0].bullet && !items[0].head && !items[0].marker) return "statement";
  return "bullets";
}

/**
 * Bố cục từng slide của cả bộ: như slideLayout, cộng hai quy tắc của bản .pptx - trang gạch đầu dòng thứ 2, 4, 6...
 * ít ý (<= 5) thì tiêu đề nằm cột trái ("split"); tên phần chỉ ghi phía trên tiêu đề khi có từ hai trang chuyển phần.
 */
export function deckLayouts(slides: Slide[]): { layout: SlideLayout | "split"; items: SlideItem[]; cited: number[];
  section: string; sectionNo: number }[] {
  const parsed = slides.map((s) => ({ ...slideItems(s.body), title: s.title }));
  const labelled = parsed.filter((p) => !p.items.length).length >= 2;
  let bullets = 0;
  let section = "";
  let sectionNo = 0;
  return parsed.map((p) => {
    let layout: SlideLayout | "split" = slideLayout(p.items);
    if (layout === "section") {
      sectionNo += 1;
      section = labelled ? p.title : "";
      return { layout, items: p.items, cited: p.cited, section: "", sectionNo };
    }
    if (layout === "bullets") {
      bullets += 1;
      const chars = p.items.reduce((n, i) => n + plainText(i.text).length, 0);
      if (bullets % 2 === 0 && p.items.length <= 5 && plainText(p.title).length <= 70 && chars <= 600) layout = "split";
    }
    return { layout, items: p.items, cited: p.cited, section, sectionNo };
  });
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
