// node --experimental-strip-types --test tests/presentation.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { parsePresentation, slideCounter } from "../src/components/studio/presentation.ts";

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
