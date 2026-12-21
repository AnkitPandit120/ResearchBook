// node --experimental-strip-types --test tests/presentation.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { cardGroups, deckLayouts, parsePresentation, slideCounter, slideItems, slideLayout, splitLead, statParts, stepGroups, stripCites } from "../src/components/studio/presentation.ts";

const DECK = [
  "# Lạm phát và hộ gia đình",
  "Bài trình bày 10 phút",
  "",
  "## Lạm phát là gì?",
  "- Giá cả chung tăng liên tục [1]",
  "  - Đo bằng CPI [2]",
  "- Khác với giá một mặt hàng tăng",
  "> Mở đầu bằng ví dụ giá xăng.",
  "> Nhấn mạnh CPI.",
  "",
  "## Nguyên nhân",
  "* Cầu kéo [3]",
  "1. Chi phí đẩy",
  "Đoạn văn thường trong slide.",
  "",
  "## Kết luận",
].join("\r\n");

test("deck title, subtitle, slides, top-level bullets and speaker notes", () => {
  const deck = parsePresentation(DECK);
  assert.ok(deck);
  assert.equal(deck.title, "Lạm phát và hộ gia đình");
  assert.equal(deck.subtitle, "Bài trình bày 10 phút");
  assert.deepEqual(
    deck.slides.map((s) => [s.n, s.title]),
    [
      [1, "Lạm phát là gì?"],
      [2, "Nguyên nhân"],
      [3, "Kết luận"],
    ],
  );
  const [one, two, three] = deck.slides;
  assert.deepEqual(one.bullets, ["Giá cả chung tăng liên tục [1]", "Khác với giá một mặt hàng tăng"]);
  assert.equal(one.body, "- Giá cả chung tăng liên tục [1]\n  - Đo bằng CPI [2]\n- Khác với giá một mặt hàng tăng");
  assert.equal(one.notes, "Mở đầu bằng ví dụ giá xăng.\nNhấn mạnh CPI.");
  assert.deepEqual(two.bullets, ["Cầu kéo [3]", "Chi phí đẩy"]);
  assert.ok(two.body.endsWith("Đoạn văn thường trong slide."));
  assert.equal(two.notes, "");
  assert.equal(three.body, "");
  assert.deepEqual(three.bullets, []);
});

test("tolerates a ```markdown fence, --- separators, ### inside a slide and a missing deck title", () => {
  const deck = parsePresentation(
    ["```markdown", "## Slide A", "- x", "---", "### Sub", "- y", "## Slide B ##", "> note", "```"].join("\n"),
  );
  assert.ok(deck);
  assert.equal(deck.title, "");
  assert.equal(deck.subtitle, "");
  assert.deepEqual(deck.slides.map((s) => s.title), ["Slide A", "Slide B"]);
  assert.equal(deck.slides[0].body, "- x\n### Sub\n- y");
  assert.equal(deck.slides[1].notes, "note");
});

test("notes without slide headings are not a deck", () => {
  assert.equal(parsePresentation("# Title\n\nJust a paragraph.\n- a bullet"), null);
  assert.equal(parsePresentation(""), null);
});

test("the streaming slide counter counts each ## heading once, across chunk boundaries", () => {
  const count = slideCounter();
  const chunks = ["# Deck\n", "#", "# One\n- a\n#", "## not a slide\n## Tw", "o\n- b\n", "## Three"];
  const seen = chunks.map((c) => count(c));
  assert.deepEqual(seen, [0, 0, 1, 2, 2, 3]);
  assert.equal(count("\n"), 3);
});

// Cùng bộ slide với backend/tests/test_studio_deck_design.py (LAYOUT_DECK): bố cục phải giống bản .pptx.
const LAYOUT_DECK = [
  "# Một bản trình bày đủ kiểu",
  "",
  "## Mở đầu",
  "- Ý một [1]",
  "- **Ý hai**: giải thích [1]",
  "- Ý ba",
  "",
  "## Phần một",
  "",
  "## Hai phía",
  "### Ưu điểm",
  "Nhanh và rẻ [1]",
  "### Nhược điểm",
  "- Khó bảo trì",
  "- Tốn tài nguyên",
  "",
  "## Con số",
  "- **62%** người dùng hài lòng [1]",
  "- **x3** tốc độ so với trước",
  "",
  "## Quy trình",
  "1. **Thu thập** — gom dữ liệu [1]",
  "2. **Xử lý** — làm sạch",
  "3. **Báo cáo** — trình bày kết quả",
  "",
  "## Phần hai",
  "",
  "## Thông điệp",
  "\"Đo được thì mới cải thiện được.\" — Một nhà quản lý [1]",
  "",
  "## Kết luận",
  "- Ý cuối [1]",
].join("\n");

test("slide layouts follow the structure exactly like the .pptx export", () => {
  const deck = parsePresentation(LAYOUT_DECK);
  const layouts = deckLayouts(deck.slides);
  assert.deepEqual(layouts.map((l) => l.layout),
    ["bullets", "section", "cards", "stats", "steps", "section", "statement", "split"]);
  assert.deepEqual(layouts.map((l) => l.sectionNo), [0, 1, 1, 1, 1, 2, 2, 2]);
  assert.deepEqual(layouts.map((l) => l.section), ["", "", "Phần một", "Phần một", "Phần một", "", "Phần hai", "Phần hai"]);
  assert.deepEqual(layouts[0].cited, [1, 1]);
  assert.equal(layouts[0].items[1].text, "**Ý hai**: giải thích");
  assert.deepEqual(cardGroups(layouts[2].items).map(([h, b]) => [h, b.length]), [["Ưu điểm", 1], ["Nhược điểm", 2]]);
  assert.deepEqual(statParts(layouts[3].items[0].text), ["62%", "người dùng hài lòng"]);
  assert.deepEqual(stepGroups(layouts[4].items).map(([t]) => splitLead(t)[0]), ["Thu thập", "Xử lý", "Báo cáo"]);
  // Một trang chuyển phần: không ghi tên phần phía trên tiêu đề.
  const single = deckLayouts(parsePresentation("# T\n## A\n- x\n## Phần\n## B\n- y").slides);
  assert.deepEqual(single.map((l) => l.section), ["", "", ""]);
});

test("fallbacks to bullets and citation stripping", () => {
  const items = (body) => slideItems(body).items;
  assert.equal(slideLayout(items("- **Không có số** chữ\n- **Cũng không** chữ")), "bullets");
  assert.equal(slideLayout(items("### Một thẻ\nchữ")), "bullets");
  assert.equal(slideLayout(items("1. a\n2. b")), "bullets");
  assert.equal(slideLayout(items("Một câu thông điệp [2]")), "statement");
  assert.equal(slideLayout([]), "section");
  assert.deepEqual(stripCites("Ý [1, 3-4] tiếp [2]."), ["Ý tiếp.", [1, 3, 4, 2]]);
  assert.deepEqual(items("- a\n    - b\n1) c").map((i) => [i.text, i.level, i.bullet, i.marker]),
    [["a", 0, true, ""], ["b", 1, true, ""], ["c", 0, false, "1)"]]);
});
